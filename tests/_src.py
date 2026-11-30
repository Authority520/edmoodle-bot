"""Imported first by every test module: puts src/ on sys.path (tests run with `python3 -m unittest discover -s tests`)."""
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
