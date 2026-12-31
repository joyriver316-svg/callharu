"""Compatibility entry point for the standalone quality center."""
from pathlib import Path
import runpy
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if __name__ == "__main__":
    runpy.run_module("quality.diagnosis", run_name="__main__")
else:
    from quality import diagnosis
    sys.modules[__name__] = diagnosis
