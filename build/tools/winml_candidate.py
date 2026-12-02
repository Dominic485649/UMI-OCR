"""Adapter for historical assembly receipts; new builds use release_component."""
from pathlib import Path
import runpy
_source = Path(__file__).resolve().parents[3] / "Umi-OCR-Plugin/build/tools/winml_candidate.py"
globals().update({k:v for k,v in runpy.run_path(str(_source)).items() if not k.startswith("__")})
