"""AIpparel add-on (experimental, PC with an NVIDIA card): ask for a garment in words, show it a
photo, or ask it to change one of your patterns, and get a real sewing pattern back.

AIpparel (Nakayama et al., CVPR 2025, Stanford; code and weights MIT) is a LLaVA-1.5-7B model taught
on 120,000 GarmentCode garments. It answers with GarmentCode sewing patterns, which Fdesigner Studio
opens like any GarmentCode file, with a "Sewing pattern" you can grade, print and plot.

What setup does (it asks first, and needs no password):
  1. uv (astral.sh) to make a separate Python 3.11, because AIpparel's libraries are older than
     Ubuntu's Python;
  2. PyTorch for CUDA 12.8 (RTX 50-series cards need it) and AIpparel's libraries, in their own folder;
  3. AIpparel's code at a fixed version, and the models from Hugging Face:
     LLaVA-1.5-7B 13.6 GB, CLIP 1.7 GB, AIpparel 27.2 GB (float32);
  4. turns AIpparel's weights into a 13.6 GB bfloat16 copy and offers to remove the 27 GB download
     (it is a download, not your work; it can be downloaded again).
About 55 GB of free space is needed while setting up and about 37 GB stays.

On an 8 GB card the language model is kept in 4-bit, so a pattern takes a few minutes. Nothing
here has been run on a real RTX 5060 yet: it is marked experimental for that reason.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

from . import paths

CODE_URL = "https://github.com/georgeNakayama/AIpparel-Code"
CODE_COMMIT = "c08e08923c638fd0cf9721d1e937cf5d2ac86933"
MODELS = [  # (folder, Hugging Face repo, files to fetch, GB)
    ("llava-v1.5-7b", "liuhaotian/llava-v1.5-7b", ["*.json", "*.bin", "tokenizer.model"], 13.6),
    ("clip-vit-large-patch14", "openai/clip-vit-large-patch14", ["*.json", "*.txt", "model.safetensors"], 1.7),
    (".", "georgeNakayama/AIpparel", ["aipparel_pretrained.pth"], 27.2),
]
TORCH = ["torch==2.8.0", "torchvision==0.23.0"]
TORCH_INDEX = "https://download.pytorch.org/whl/cu128"
LIBS = ["transformers==4.31.0", "tokenizers==0.13.3", "accelerate==0.21.0", "huggingface_hub==0.23.4",
        "bitsandbytes>=0.46", "hydra-core==1.3.2", "omegaconf==2.3.0", "numpy==1.26.4", "scipy==1.15.2",
        "opencv-python-headless==4.10.0.84", "svgpathtools==1.6.1", "CairoSVG==2.7.1", "einops==0.8.1",
        "matplotlib==3.10.1", "Pillow==11.2.1", "requests==2.32.3", "sentencepiece==0.2.0", "tqdm",
        "peft==0.12.0", "safetensors"]
NEED_FREE_GB, KEEP_GB, MIN_VRAM_MB, MIN_RAM_GB = 55, 37, 7500, 28
KINDS = [("description", "Describe it in words"), ("image", "From a photo or sketch"),
         ("occasion", "For an occasion (\u201ca summer wedding\u201d)"), ("editing", "Change one of my patterns")]


def folder():
    return os.path.join(paths.data_dir(), "aipparel")


def code_dir():
    return os.path.join(folder(), "AIpparel-Code")


def models_dir():
    return os.path.join(folder(), "models")


def python():
    return os.path.join(folder(), "env", "bin", "python")


def runner():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "aipparel_runner.py")


def weights_ready():
    m = models_dir()
    return (os.path.exists(os.path.join(m, "aipparel_bf16.pth")) or
            os.path.exists(os.path.join(m, "aipparel_pretrained.pth"))) and \
        os.path.isdir(os.path.join(m, "llava-v1.5-7b")) and os.path.isdir(os.path.join(m, "clip-vit-large-patch14"))


def installed():
    return os.path.exists(python()) and os.path.isdir(code_dir()) and weights_ready()


def ram_gb():
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) / 2 ** 20
    except OSError:
        pass
    return 0.0


def check(gpu=None, ram=None, free_gb=None):
    """[(ok, line)] of what the PC needs."""
    from . import stack
    gpu = stack.gpu_info() if gpu is None else gpu
    ram = ram_gb() if ram is None else ram
    if free_gb is None:
        os.makedirs(paths.data_dir(), exist_ok=True)
        free_gb = shutil.disk_usage(paths.data_dir()).free / 1e9
    have = 0 if installed() else NEED_FREE_GB
    return [
        (bool(gpu) and gpu[1] >= MIN_VRAM_MB, "NVIDIA card with 8 GB: %s" % ("%s, %d MB" % gpu if gpu else
                                                                         "none found (is the NVIDIA driver installed?)")),
        (ram >= MIN_RAM_GB, "Memory 32 GB: %.0f GB" % ram),
        (free_gb >= have, "Free space %d GB while setting up: %.0f GB free" % (NEED_FREE_GB, free_gb)),
    ]


def status_line():
    if installed():
        return True, "AIpparel (experimental)", "ready in %s" % folder()
    return True, "AIpparel (experimental)", "not added; fdesigner aipparel setup (PC with an NVIDIA card)"


def _uv(which=shutil.which):
    return which("uv") or (os.path.expanduser("~/.local/bin/uv") if os.path.exists(os.path.expanduser("~/.local/bin/uv")) else None)


def setup(yes=False, ask=input, run=subprocess.call, out=print, which=shutil.which, checks=None):
    """Add AIpparel. Returns 0 when it is ready. Never asks for a password."""
    rows = checks if checks is not None else check()
    for ok, line in rows:
        out(("OK   " if ok else "FIX  ") + line)
    if not all(ok for ok, _ in rows):
        out("This PC does not meet what AIpparel needs, so nothing was changed.")
        return 1
    out("AIpparel downloads about %d GB (code, PyTorch and the three models) into %s and keeps about %d GB."
        % (NEED_FREE_GB - 7, folder(), KEEP_GB))
    if not yes and ask("Go ahead? Type yes: ").strip().lower() not in ("y", "yes"):
        out("Nothing was changed.")
        return 1
    os.makedirs(models_dir(), exist_ok=True)
    uv = _uv(which)
    if not uv:
        out("Adding uv (makes the separate Python), into ~/.local/bin ...")
        if run(["sh", "-c", "curl -LsSf https://astral.sh/uv/install.sh | sh"]) != 0:
            out("Could not add uv. Check the internet connection and try again.")
            return 1
        uv = os.path.expanduser("~/.local/bin/uv")
    if not os.path.exists(python()):
        out("Making the AIpparel Python 3.11 ...")
        if run([uv, "venv", "--python", "3.11", os.path.join(folder(), "env")]) != 0:
            return 1
    out("Adding PyTorch for CUDA 12.8 (about 3 GB) ...")
    if run([uv, "pip", "install", "--python", python(), "--index-url", TORCH_INDEX] + TORCH) != 0:
        return 1
    out("Adding AIpparel's libraries ...")
    if run([uv, "pip", "install", "--python", python()] + LIBS) != 0:
        return 1
    if not os.path.isdir(os.path.join(code_dir(), ".git")):
        out("Getting AIpparel's code (version %s) ..." % CODE_COMMIT[:7])
        if run(["git", "clone", CODE_URL + ".git", code_dir()]) != 0:
            out("Could not get the code (is git installed? sudo apt install git).")
            return 1
    run(["git", "-C", code_dir(), "checkout", "-q", CODE_COMMIT])
    if not os.path.exists(os.path.join(models_dir(), "aipparel_bf16.pth")):
        for sub, repo, files, gb in MODELS:
            out("Downloading %s (%.1f GB; it can be stopped and started again) ..." % (repo, gb))
            dest = os.path.normpath(os.path.join(models_dir(), sub))
            code = ("from huggingface_hub import snapshot_download as s; s(%r, local_dir=%r, allow_patterns=%r, "
                    "local_dir_use_symlinks=False, resume_download=True)" % (repo, dest, files))
            if run([python(), "-c", code]) != 0:
                out("The download stopped. Run  fdesigner aipparel setup  again to carry on.")
                return 1
        out("Making the smaller bfloat16 copy of AIpparel's weights (about 10 minutes) ...")
        if run([python(), runner(), code_dir(), models_dir(), "-", "-", "--convert"]) != 0:
            out("The conversion failed; AIpparel will use the original 27 GB file instead.")
    big = os.path.join(models_dir(), "aipparel_pretrained.pth")
    if os.path.exists(big) and os.path.exists(os.path.join(models_dir(), "aipparel_bf16.pth")):
        if yes or ask("Remove the 27 GB original download (the smaller copy is used; it can be downloaded "
                      "again)? Type yes: ").strip().lower() in ("y", "yes"):
            os.remove(big)
            out("Removed the original download.")
    out("AIpparel is ready. In a project: New pattern > Ask AIpparel, or  fdesigner aipparel \"a wrap dress\".")
    return 0


def job_file(kind, text="", image=None, spec=None):
    if kind == "image":
        if not image:
            raise ValueError("Choose a photo or sketch.")
        item = {"type": "image", "inputs": {"image_path": os.path.abspath(image)}}
    elif kind == "editing":
        if not spec or not text:
            raise ValueError("Say what to change.")
        item = {"type": "editing", "inputs": {"spec_path": os.path.abspath(spec), "description": text}}
    else:
        if not text.strip():
            raise ValueError("Describe the garment.")
        item = {"type": kind, "inputs": {"description": text.strip()}}
    fd, path = tempfile.mkstemp(prefix="aipparel-", suffix=".json")
    with os.fdopen(fd, "w") as f:
        json.dump([item], f)
    return path


def command(job, out_dir):
    env = dict(os.environ, HF_HOME=os.path.join(models_dir(), "hf-cache"), PYTHONNOUSERSITE="1",
               TOKENIZERS_PARALLELISM="false")
    return [python(), runner(), code_dir(), models_dir(), job, out_dir], env


def generate(kind, text="", image=None, pattern=None, name=None, progress=print, popen=subprocess.Popen):
    """Ask AIpparel. Returns a list of Fdesigner Studio patterns (dicts). Raises RuntimeError on failure."""
    from . import garmentcode
    if not installed():
        raise RuntimeError("AIpparel is not added yet: run  fdesigner aipparel setup  on the PC.")
    spec = None
    work = tempfile.mkdtemp(prefix="aipparel-")
    if kind == "editing":
        spec = garmentcode.export_spec(pattern, os.path.join(work, "start_specification.json"))
    job = job_file(kind, text, image, spec)
    out_dir = os.path.join(work, "out")
    cmd, env = command(job, out_dir)
    p = popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
    results, tail = [], []
    for line in p.stdout:
        line = line.rstrip()
        tail = (tail + [line])[-15:]
        if line.startswith("STEP "):
            progress(line[5:])
        elif line.startswith("RESULT "):
            results.append(line[7:])
    if p.wait() != 0 or not results:
        raise RuntimeError("AIpparel did not make a pattern.\n" + "\n".join(tail))
    pats = []
    for i, r in enumerate(results):
        pat = garmentcode.import_file(r, name=(name or "AIpparel %s" % (text[:30] or "pattern")).strip() +
                                      ("" if i == 0 else " %d" % (i + 1)))
        pat["options"]["_ai"] = {"model": "AIpparel", "asked": text or os.path.basename(image or ""), "kind": kind}
        pats.append(pat)
    return pats
