"""Where Fdesigner Studio keeps things.

The app was called Hearthmark before version 0.14. Anyone who already has ~/Hearthmark or
~/.config/hearthmark keeps using them, untouched; new installs use ~/Fdesigner and
~/.config/fdesigner. Nothing is ever moved or deleted.
"""
import os

NEW_HOME, OLD_HOME = "Fdesigner", "Hearthmark"
NEW_ID, OLD_ID = "fdesigner", "hearthmark"


def _pick(new, old):
    return old if os.path.isdir(old) and not os.path.isdir(new) else new


def home():
    """The folder for projects, materials, measurements and pattern books."""
    h = os.path.expanduser("~")
    return _pick(os.path.join(h, NEW_HOME), os.path.join(h, OLD_HOME))


def sub(*parts):
    return os.path.join(home(), *parts)


def config_dir():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return _pick(os.path.join(base, NEW_ID), os.path.join(base, OLD_ID))


def data_dir():
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return _pick(os.path.join(base, NEW_ID), os.path.join(base, OLD_ID))
