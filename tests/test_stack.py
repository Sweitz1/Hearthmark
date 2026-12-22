import json
import threading
from http.server import HTTPServer

from hearthmark import fashion, sewing, stack
from tests.test_devices import FakeOllama


def _home(tmp_path, monkeypatch):
    monkeypatch.setattr(stack, "CONFIG", str(tmp_path / "hm" / "settings.json"))
    monkeypatch.setenv("TAXSUITE_CONFIG", str(tmp_path / "tax"))
    monkeypatch.setattr(stack, "installed", lambda a: a.key == "ffmpeg")


def test_editions_and_sizes(tmp_path, monkeypatch):
    _home(tmp_path, monkeypatch)
    assert stack.suggested_edition(59) == "light" and stack.suggested_edition(118) == "full"
    missing, model, mb, notes = stack.plan("light", models=[])
    assert model == "lfm3:1.7b" and "ffmpeg" not in [a.key for a in missing]
    assert all("light" in a.editions for a in missing)
    # the model is already there (Tax Suite pulled it): nothing to download for it
    (tmp_path / "tax").mkdir()
    (tmp_path / "tax" / "settings.json").write_text(json.dumps(
        {"edition": "full", "ollama_model": "llama3.2:3b", "assistant_model": "qwen3.5:4b"}))
    tax = stack.taxsuite_info()
    assert tax == {"edition": "full", "models": ["llama3.2:3b", "qwen3.5:4b"]}
    missing2, model2, mb2, notes2 = stack.plan("full", models=["qwen3.5:4b"], tax=tax)
    assert model2 is None and "Tax Suite uses it too" in notes2[0]
    rows = stack.compare_rows()
    for ed, tax_gb, apps, alone, both, shared in rows:
        assert shared and both == round(tax_gb + apps, 1)
    assert "Both on one Pi" in stack.compare_text()


def test_setup_asks_first_and_records_edition(tmp_path, monkeypatch):
    _home(tmp_path, monkeypatch)
    monkeypatch.setattr(stack, "ollama_models", lambda *a, **k: ["llama3.2:1b"])
    ran, said = [], []
    assert stack.setup("light", ask=lambda q: "no", run=ran.append, out=said.append, rel=("debian", "13")) == 1
    assert ran == [] and stack.edition() == ""
    calls = []
    assert stack.setup("light", ask=lambda q: "yes", run=lambda c: calls.append(c) or 0, out=said.append, rel=("debian", "13")) == 0
    assert calls[0][:4] == ["sudo", "apt-get", "install", "-y"] and "ffmpeg" not in calls[0]
    assert calls[1] == ["ollama", "pull", "lfm3:1.7b"]
    assert stack.edition() == "light" and stack.assistant_model() == "lfm3:1.7b"
    # apt failing stops everything else
    monkeypatch.setattr(stack, "CONFIG", str(tmp_path / "hm2" / "settings.json"))
    calls = []
    assert stack.setup("light", yes=True, run=lambda c: calls.append(c) or 100, out=said.append, rel=("debian", "13")) == 1
    assert len(calls) == 1 and stack.edition() == ""


def test_fashion_rules():
    pat = sewing.new_pattern("S", "skirt")
    a, steps, src = fashion.ask("How much ease should a velvet top have?", pat, use_ai=False)
    assert steps == [] and "Ease" in a and src == "Fdesigner Studio's sewing notes"
    a, steps, src = fashion.ask("A-line, 12 cm flare in chiffon, add a 15 g per metre hem chain, show me a twirl",
                                pat, use_ai=False)
    assert [s.action for s in steps] == ["option", "fabric", "hem", "move"]
    for s in steps:
        fashion.apply(pat, s)
    assert pat["options"]["flare"] == 120
    assert pat["motion"]["fabric"]["key"] == "chiffon" and pat["motion"]["hem"]["grams_per_m"] == 15
    # 3 inches converts; silly values are clamped; unknown actions dropped
    steps = fashion.clean([{"action": "option", "args": {"key": "flare", "value": 3, "unit": "in"}},
                           {"action": "hem", "args": {"kind": "chain", "grams_per_m": 5000}},
                           {"action": "delete_files", "args": {}}], pat)
    assert abs(steps[0].args["value"] - 76.2) < 0.1
    assert steps[1].args["grams_per_m"] <= 200
    assert steps[2].action == "" and steps[2].label.startswith("Not sure")


def test_fashion_with_local_ai(tmp_path, monkeypatch):
    monkeypatch.setattr(stack, "CONFIG", str(tmp_path / "settings.json"))
    old = FakeOllama.reply
    FakeOllama.reply = {"answer": "Use 4 cm of wearing ease at the bust for velvet.",
                        "steps": [{"action": "fabric", "args": {"key": "velvet"}},
                                  {"action": "seam", "args": {"mm": 15}}]}
    srv = HTTPServer(("127.0.0.1", 0), FakeOllama)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        pat = sewing.new_pattern("T", "bodice")
        a, steps, model = fashion.ask_ai("ease for velvet?", pat, url="http://127.0.0.1:%d" % srv.server_port)
        assert "velvet" in a and model == "llama3.2:3b"
        assert [s.action for s in steps] == ["fabric", "seam"]
        sent = FakeOllama.seen[-1]
        assert sent["format"] == "json" and "Ease" in sent["messages"][0]["content"]
    finally:
        srv.shutdown()
        FakeOllama.reply = old


def test_studio_edition_on_the_pc(tmp_path, monkeypatch):
    _home(tmp_path, monkeypatch)
    assert stack.gpu_info(run=lambda c: "NVIDIA GeForce RTX 5060, 8151\n") == ("NVIDIA GeForce RTX 5060", 8151)
    assert stack.gpu_info(run=lambda c: "") is None
    assert stack.suggested_edition(1000, gpu=("RTX 5060", 8151)) == "studio"
    assert stack.suggested_edition(1000, gpu=None) == "full"
    assert stack.os_ok(("ubuntu", "26.04"))[0] and stack.os_ok(("ubuntu", "26.10"))[0]
    assert not stack.os_ok(("ubuntu", "24.04"))[0] and stack.os_ok(("debian", "13"))[0]
    monkeypatch.setattr(stack, "ollama_models", lambda *a, **k: None)
    said, calls = [], []
    run = lambda c: calls.append(c) or 0  # noqa: E731
    # no card: stops before changing anything
    assert stack.setup("studio", yes=True, run=run, out=said.append, gpu=None, rel=("ubuntu", "26.04")) == 1
    assert calls == [] and "ubuntu-drivers" in " ".join(said)
    # old Ubuntu: stops too
    assert stack.setup("light", yes=True, run=run, out=said.append, rel=("ubuntu", "24.04")) == 1 and calls == []
    # with the card and no Ollama: apt, then Ollama's installer, then the 9B model
    assert stack.setup("studio", yes=True, run=run, out=said.append, which=lambda c: None,
                       gpu=("NVIDIA GeForce RTX 5060", 8151), rel=("ubuntu", "26.10"), free=500,
                       pack=lambda p, prog: p["count"]) == 0
    assert calls[0][:3] == ["sudo", "apt-get", "install"] and "blender" in calls[0]
    assert calls[1] == ["sh", "-c", stack.OLLAMA_INSTALL]
    assert calls[2] == ["ollama", "pull", "qwen3.5:9b"]
    assert all("pip" in c or "venv" in " ".join(c) for c in calls[3:])
    assert stack.edition() == "studio"
    assert "Studio" in stack.compare_text() and 22 < stack.studio_gb() < 32


def test_pi_uses_the_pcs_ai(tmp_path, monkeypatch):
    from hearthmark import assistant
    _home(tmp_path, monkeypatch)
    assert stack.normal_url("192.168.1.20") == "http://192.168.1.20:11434"
    assert stack.normal_url("http://studio-pc:8080/") == "http://studio-pc:8080"
    assert stack.normal_url("local") == ""
    said = []
    assert stack.use_ai("192.168.1.20", out=said.append, check=lambda u: None) == 1
    assert stack.ai_url() == stack.OLLAMA
    srv = HTTPServer(("127.0.0.1", 0), FakeOllama)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = "http://127.0.0.1:%d" % srv.server_port
        assert stack.use_ai(url, out=said.append) == 0 and stack.ai_url() == url
        assert assistant.ollama_models() == ["llama3.2:1b", "llama3.2:3b"]   # follows the setting
        assert assistant.where("http://192.168.1.20:11434") == "on 192.168.1.20"
    finally:
        srv.shutdown()
    assert stack.use_ai("local", out=said.append) == 0 and stack.ai_url() == stack.OLLAMA
    # sharing on the PC asks first and can be undone
    calls = []
    run = lambda c: calls.append(c) or 0  # noqa: E731
    assert stack.share_ai(ask=lambda q: "no", run=run, out=said.append) == 1 and calls == []
    assert stack.share_ai(yes=True, run=run, out=said.append) == 0
    assert any("OLLAMA_HOST=0.0.0.0:11434" in " ".join(c) for c in calls)
    assert ["sudo", "systemctl", "restart", "ollama"] in calls
    calls.clear()
    assert stack.share_ai(stop=True, run=run, out=said.append) == 0
    assert calls[0] == ["sudo", "rm", "-f", stack.SHARE_CONF]


def test_studio_packs_engines_and_space(tmp_path, monkeypatch):
    _home(tmp_path, monkeypatch)
    from hearthmark import materials
    monkeypatch.setattr(materials, "folder", lambda: str(tmp_path / "Materials"))
    monkeypatch.setattr(stack, "ollama_models", lambda *a, **k: ["qwen3.5:9b"])
    monkeypatch.setattr(stack, "engine_ok", lambda m: False)
    gpu, rel = ("NVIDIA GeForce RTX 5060", 8151), ("ubuntu", "26.04")
    parts = dict(stack.studio_parts())
    assert parts["Krita"] and any(k.startswith("Materials: 100 fabrics at 4K") for k in parts)
    assert 22 <= stack.studio_gb() <= 32 and 40 <= stack.studio_gb(("fabrics-8k",)) <= 50
    # not enough room: refuses before changing anything
    said, calls = [], []
    run = lambda c: calls.append(c) or 0  # noqa: E731
    assert stack.setup("studio", yes=True, run=run, out=said.append, gpu=gpu, rel=rel, free=20) == 1
    assert calls == [] and "Not enough free space" in said[-1]
    # enough room: engines with pip into Hearthmark's own folder, then every pack (8K only when asked)
    got = []
    assert stack.setup("studio", yes=True, run=run, out=said.append, gpu=gpu, rel=rel, free=500,
                       pack=lambda p, prog: got.append(p["key"]) or p["count"]) == 0
    assert ["python3", "-m", "venv", "--system-site-packages", stack.ENGINES_DIR] in calls
    assert calls[-1][-3:] == ["trimesh", "manifold3d", "warp-lang"]
    assert got == ["fabrics-4k", "leather-4k", "metal-wood-2k"]
    assert any("CC0" in l for l in said) and any("GPL-3.0" in l for l in said)
    # a pack keeps each material's license, skips what is already there
    pack = dict(next(p for p in stack.PACKS if p["key"] == "metal-wood-2k"), count=4)
    def search(src, q, offset=0, limit=60):
        return [] if offset else [{"source": "ambientcg", "id": "%s%03d" % (q, i), "name": q, "license": "CC0",
                                   "credit": "ambientCG.com", "sizes": [("2K-JPG", 1, "")]} for i in range(limit)]
    def download(it, size):
        d = tmp_path / "Materials" / "ambientcg" / it["id"]
        d.mkdir(parents=True)
        (d / "info.json").write_text(json.dumps({"id": it["id"], "license": it["license"], "size": size}))
    assert stack.download_pack(pack, search=search, download=download) == 4
    info = json.loads((tmp_path / "Materials" / "ambientcg" / "metal000" / "info.json").read_text())
    assert info["license"] == "CC0" and info["pack"] == "metal-wood-2k"
    assert stack.pack_done(pack)
    assert stack.download_pack(pack, search=search, download=lambda *a: 1 / 0) == 4      # nothing re-downloaded


def test_scan_formats_through_trimesh(tmp_path):
    import pytest
    trimesh = pytest.importorskip("trimesh")
    import sys, os
    sys.path.insert(0, os.path.dirname(__file__))
    from bodymesh import body
    from hearthmark import scan
    v, f, truth = body()
    trimesh.Trimesh(v, f, process=False).export(str(tmp_path / "scan.glb"))
    m, got, est, notes = scan.measure_file(str(tmp_path / "scan.glb"))
    assert abs(m["bust"] - truth["bust"]) < 15 and abs(m["hip"] - truth["hip"]) < 15


def test_cloth_on_warp_matches_numpy():
    import pytest
    from hearthmark import gpu_cloth, motion
    if not gpu_cloth.warp():
        pytest.skip("warp not installed")
    pat = sewing.new_pattern("S", "skirt")
    pat["options"]["flare"] = 120
    out = {}
    for eng in ("numpy", "warp"):
        sim = motion.simulation_for(pat, motion.Setup(fabric="chiffon", motion="twirl",
                                                      weight=motion.HemWeight("chain", 15)), "draft", engine=eng)
        for _ in range(30):
            sim.step()
        out[eng] = sim.summary()
    a, b = out["numpy"], out["warp"]
    assert a["weight_g"] == b["weight_g"]
    for k in ("flare_avg_cm", "flare_max_cm", "hem_height_cm"):
        assert abs(a[k] - b[k]) < 1.0, (k, a, b)
