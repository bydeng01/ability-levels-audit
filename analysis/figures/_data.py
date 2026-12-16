#!/usr/bin/env python3
"""Output directory and registered analysis output for the figures."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "analysis" / "figures"
SUMMARY = json.loads((ROOT / "analysis/out/summary.json").read_text())
