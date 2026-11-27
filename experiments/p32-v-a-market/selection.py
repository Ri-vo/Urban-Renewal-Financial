"""Synthetic selection probe only; no production contract or geocoding."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from services.market_intelligence.selection import (
    distance_m,
    select,
)
