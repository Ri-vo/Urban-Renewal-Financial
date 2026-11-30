const obj = (value: unknown): Record<string, unknown> => value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : {};

function canonicalArea(value: unknown): string | null {
  if (typeof value !== 'string' && typeof value !== 'number') return null;
  const raw = String(value);
  if (!/^\d+(?:\.\d+)?$/.test(raw)) return null;
  const [whole, fraction = ''] = raw.split('.');
  const normalized = whole.replace(/^0+(?=\d)/, '') + (fraction.replace(/0+$/, '') ? '.' + fraction.replace(/0+$/, '') : '');
  return normalized === '0' ? null : normalized;
}

// Identification only: this never grants eligibility or a confirmation token.
export function currentAssumptionRow(products: unknown, rows: unknown, area: unknown, housingType: unknown) {
  const target = canonicalArea(area);
  if (!target || typeof housingType !== 'string' || !housingType || !Array.isArray(products) || !Array.isArray(rows)) return null;
  const planProducts = products.map(obj);
  const priceRows = rows.map(obj);
  const matches = planProducts.filter(p => p.allocation === 'general_sale' && p.type_id === housingType && canonicalArea(p.private_m2) === target);
  if (matches.length !== 1) return null;
  const product = matches[0];
  if (typeof product.type_id !== 'string' || !product.type_id ||
      planProducts.filter(p => p.type_id === product.type_id).length !== 1) return null;
  const candidates = priceRows.filter(row => row.type_id === product.type_id);
  if (candidates.length !== 1) return null;
  const row = candidates[0];
  return typeof row.row_id === 'string' && !!row.row_id &&
    priceRows.filter(r => r.row_id === row.row_id).length === 1 &&
    typeof row.units === 'number' && Number.isSafeInteger(row.units) && row.units > 0 &&
    row.units === product.units && typeof row.price_krw === 'number' &&
    Number.isSafeInteger(row.price_krw) && row.price_krw >= 0 ? row : null;
}

