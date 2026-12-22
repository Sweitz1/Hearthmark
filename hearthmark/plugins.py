"""Plugins: small add-ons written in Python that add exports, tools and templates.

A plugin is a folder in ~/Fdesigner/Plugins with a plugin.json and a Python file:

    plugin.json  {"name": "Border repeat", "version": "1.0", "license": "GPL-3.0-or-later",
                  "author": "...", "description": "...", "module": "plugin.py"}
    plugin.py    def register(api): api.add_tool("Repeat as a border", repeat)

The api offers:
    add_tool(title, func)              func(design) changes the design (one Undo step)
    add_export(title, ext, func)       func(design, path) writes a file
    add_template(key, title, desc, kind, func)   func() returns a Design (or a sewing pattern dict for "sew")

Plugins are off until you turn each one on, because a plugin runs with your permissions.
A broken plugin is switched off and reported; it never stops the app from starting.
"""
import importlib.util
import json
import os
import shutil
import sys
import traceback

from . import paths

HERE = os.path.dirname(os.path.abspath(__file__))
EXAMPLES = [os.path.join(HERE, "plugin_examples"), "/usr/share/fdesigner-studio/plugins"]


def folder():
    return paths.sub("Plugins")


def _settings_path():
    return os.path.join(paths.config_dir(), "plugins.json")


def enabled():
    try:
        with open(_settings_path(), encoding="utf-8") as f:
            return set(json.load(f).get("enabled", []))
    except (OSError, ValueError):
        return set()


def set_enabled(key, on):
    e = enabled()
    (e.add if on else e.discard)(key)
    os.makedirs(os.path.dirname(_settings_path()), exist_ok=True)
    with open(_settings_path(), "w", encoding="utf-8") as f:
        json.dump({"enabled": sorted(e)}, f, indent=1)


def found():
    """[(key, meta)] for every plugin folder, sorted by name."""
    out = []
    d = folder()
    if not os.path.isdir(d):
        return out
    for key in sorted(os.listdir(d)):
        p = os.path.join(d, key, "plugin.json")
        try:
            with open(p, encoding="utf-8") as f:
                meta = json.load(f)
        except (OSError, ValueError):
            continue
        meta.setdefault("name", key)
        meta["path"] = os.path.join(d, key)
        out.append((key, meta))
    return out


class Api:
    def __init__(self, key):
        self.key = key
        self.tools, self.exports, self.templates = [], [], []

    def add_tool(self, title, func):
        self.tools.append((title, func))

    def add_export(self, title, ext, func):
        self.exports.append((title, ext if ext.startswith(".") else "." + ext, func))

    def add_template(self, key, title, desc, kind, func):
        self.templates.append(("plugin:%s:%s" % (self.key, key), title, desc, kind, func))


_loaded = {}
errors = {}


def load(force=False):
    """Load every turned-on plugin once. Returns {key: Api}."""
    if _loaded and not force:
        return _loaded
    _loaded.clear()
    errors.clear()
    on = enabled()
    for key, meta in found():
        if key not in on:
            continue
        api = Api(key)
        try:
            mod_path = os.path.join(meta["path"], meta.get("module", "plugin.py"))
            spec = importlib.util.spec_from_file_location("fdesigner_plugin_" + key.replace("-", "_"), mod_path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            mod.register(api)
            _loaded[key] = api
        except Exception:  # noqa: BLE001
            errors[key] = traceback.format_exc(limit=3)
            print("Plugin %s failed and was skipped:\n%s" % (key, errors[key]), file=sys.stderr)
    return _loaded


def tools():
    return [(t, f) for api in load().values() for t, f in api.tools]


def exports():
    return [(t, e, f) for api in load().values() for t, e, f in api.exports]


def templates():
    return [t for api in load().values() for t in api.templates]


def install_examples():
    """Copy the example plugins into the Plugins folder (never over one that exists). Returns names copied."""
    copied = []
    os.makedirs(folder(), exist_ok=True)
    for src in EXAMPLES:
        if not os.path.isdir(src):
            continue
        for name in sorted(os.listdir(src)):
            dst = os.path.join(folder(), name)
            if os.path.isdir(os.path.join(src, name)) and not os.path.exists(dst):
                shutil.copytree(os.path.join(src, name), dst)
                copied.append(name)
        break
    return copied
