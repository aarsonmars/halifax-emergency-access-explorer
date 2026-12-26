#!/usr/bin/env python3
"""Rebuild every processed file from data/raw (about 15 seconds)."""
import subprocess
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
for step in ("build_graph.py", "build_population.py", "analyze.py", "results.py"):
    print(f"\n== {step}", flush=True)
    subprocess.run([sys.executable, "-W", "ignore", str(here / step)], check=True, cwd=here)
