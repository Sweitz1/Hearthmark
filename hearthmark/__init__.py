"""Fdesigner Studio: a fashion designer engineering studio suite for Linux (called Fdesigner Studio before 0.14)."""
import os
import sys

__version__ = "0.14.0"
APP_NAME = "Fdesigner Studio"
APP_TAGLINE = "Fashion designer engineering studio suite"

# Bundled MIT-licensed libraries (pyembroidery, svgelements) live in third_party/.
_HERE = os.path.dirname(os.path.abspath(__file__))
for _cand in (os.path.join(os.path.dirname(_HERE), "third_party"),
              "/usr/lib/fdesigner-studio/third_party", "/usr/lib/hearthmark/third_party"):
    if os.path.isdir(_cand) and _cand not in sys.path:
        sys.path.append(_cand)
        break
