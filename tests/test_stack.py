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
    assert stack.setup("light", ask=lambda q: "no", run=ran.append, out=said.append) == 1
    assert ran == [] and stack.edition() == ""
    calls = []
    assert stack.setup("light", ask=lambda q: "yes", run=lambda c: calls.append(c) or 0, out=said.append) == 0
    assert calls[0][:4] == ["sudo", "apt-get", "install", "-y"] and "ffmpeg" not in calls[0]
    assert calls[1] == ["ollama", "pull", "lfm3:1.7b"]
    assert stack.edition() == "light" and stack.assistant_model() == "lfm3:1.7b"
    # apt failing stops everything else
    monkeypatch.setattr(stack, "CONFIG", str(tmp_path / "hm2" / "settings.json"))
    calls = []
    assert stack.setup("light", yes=True, run=lambda c: calls.append(c) or 100, out=said.append) == 1
    assert len(calls) == 1 and stack.edition() == ""


def test_fashion_rules():
    pat = sewing.new_pattern("S", "skirt")
    a, steps, src = fashion.ask("How much ease should a velvet top have?", pat, use_ai=False)
    assert steps == [] and "Ease" in a and src == "Hearthmark's sewing notes"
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
