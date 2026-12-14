"""Export completed lectures to a CSV and refresh the website index."""

import runpy
from pathlib import Path

if __name__ == "__main__":
    exporter = Path(__file__).resolve().parents[1] / "website" / "export_index.py"
    runpy.run_path(str(exporter), run_name="__main__")
