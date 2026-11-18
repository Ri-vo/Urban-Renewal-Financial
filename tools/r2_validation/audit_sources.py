from decimal import Decimal, ROUND_HALF_UP, localcontext

def reconcile_bcr(site_area, footprint, published_percent):
    """Document rounding consistency only; no legal ceiling or compliance outcome."""
    with localcontext() as ctx:
        ctx.prec = 40
        value = Decimal(footprint) / Decimal(site_area) * 100
        rounded = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return {"calculated_percent": str(value), "rounded_percent": str(rounded),
            "published_percent": published_percent,
            "rounding_consistent": rounded == Decimal(published_percent),
            "legal_outcome": "unknown"}

