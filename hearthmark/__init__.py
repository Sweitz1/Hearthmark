"""Hearthmark: a home artisan design studio for Linux."""
import os
import sys

__version__ = "0.11.0"

# Bundled MIT-licensed libraries (pyembroidery, svgelements) live in third_party/.
_HERE = os.path.dirname(os.path.abspath(__file__))
for _cand in (os.path.join(os.path.dirname(_HERE), "third_party"),
              "/usr/lib/hearthmark/third_party"):
    if os.path.isdir(_cand) and _cand not in sys.path:
        sys.path.append(_cand)
        break
