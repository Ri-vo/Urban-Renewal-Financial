"""Supply normalization, candidate matching and reviewed event arithmetic."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from services.market_intelligence.supply import (
    active_supply_events,
    anchor_lot,
    candidate_rows,
    month,
    normalize_model,
    normalize_notice,
    occupancy_match,
    provider_key,
    row_diagnostics,
    supply_balance,
    units,
)
