"""C1 proposed arithmetic contract. Not a permitting or production Finance model."""
from copy import deepcopy
from datetime import date
from decimal import Decimal, InvalidOperation, localcontext, ROUND_HALF_UP
import hashlib
import json
import re

MODEL = "c1-proposal-1"
AREA_FIELDS = ("legal_site_area_m2", "building_footprint_m2", "other_residential_far_m2",
               "commercial_far_m2", "above_grade_excluded_m2", "below_grade_gfa_m2", "observed_total_gfa_m2",
               "observed_far_gfa_m2", "assumed_bcr_percent", "assumed_far_percent", "assumed_far_gfa_m2",
               "assumed_total_gfa_m2")
PRODUCT_AREAS = ("private_m2", "common_m2", "supply_m2", "other_common_m2", "contract_m2")


class ContractError(ValueError):
    """Invalid input, distinct from unknown dependencies."""


class VersionConflict(ContractError):
    pass


def number(value, field, *, integer=False, positive=False):
    # JSON floats/bools are rejected, preserving the source's exact decimal text.
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise ContractError(f"{field}: use decimal text or integer")
    try:
        n = Decimal(value)
    except InvalidOperation as exc:
        raise ContractError(f"{field}: invalid number") from exc
    if not n.is_finite() or n < 0 or (positive and n == 0):
        raise ContractError(f"{field}: invalid range")
    if len(n.as_tuple().digits) > 24 or abs(n.as_tuple().exponent) > 8:
        raise ContractError(f"{field}: unsupported precision")
    if integer and n != n.to_integral_value():
        raise ContractError(f"{field}: integer required")
    return n


def count(value, field):
    if value is not None and type(value) is not int:
        raise ContractError(f"{field}: JSON integer required")
    return number(value, field, integer=True)


def identity(obj, keys):
    for key in keys:
        if not isinstance(obj.get(key), str) or not obj[key].strip():
            raise ContractError(f"{key}: nonempty text required")


def shape(obj, allowed, field):
    if not isinstance(obj, dict) or set(obj) - set(allowed):
        raise ContractError(f"{field}: object with supported fields required")


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"),
                                     default=str, allow_nan=False).encode()).hexdigest()


def complete_sum(values):
    return None if any(v is None for v in values) else sum(values, Decimal(0))


def calculate(plan):
    """Return exact Decimal values, null+reason for incomplete dependency paths."""
    with localcontext() as ctx:
        ctx.prec = 80
        return _calculate(plan)


def _calculate(plan):
    shape(plan, ('site_id', 'plan_id', 'version', 'source_version', 'reference_date',
                 'area_unit', 'evidence_status', 'evidence_ids', 'scope', 'products',
                 'total_units', 'allocations', 'areas', 'area_partition',
                 'construction_basis', 'construction_basis_area_m2',
                 'project_scope_type', 'max_above_ground_floors', 'max_underground_floors'), 'DevelopmentPlan')
    shape(plan.get('areas', {}), AREA_FIELDS, 'areas')
    scope_type = plan.get('project_scope_type')
    if scope_type is not None:
        if not isinstance(scope_type, str) or scope_type not in (
            'redevelopment', 'reconstruction', 'small_scale', 'urban_env_residential',
            'urban_env_non_residential', 'residential_improvement', 'non_residential', 'unknown',
        ):
            raise ContractError('project_scope_type: unsupported value')
    above_floors = count(plan.get('max_above_ground_floors'), 'max_above_ground_floors')
    if above_floors is not None and above_floors < 1:
        raise ContractError('max_above_ground_floors: positive integer required')
    count(plan.get('max_underground_floors'), 'max_underground_floors')
    identity(plan, ("site_id", "plan_id", "source_version", "reference_date"))
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", plan["reference_date"]):
        raise ContractError("reference_date: ISO date required")
    try:
        date.fromisoformat(plan["reference_date"])
    except ValueError as exc:
        raise ContractError("reference_date: invalid calendar date") from exc
    if count(plan.get("version"), "version") is None or plan["version"] < 1:
        raise ContractError("version: positive integer required")
    if plan.get("area_unit") != "m2" or plan.get("scope") != "general_sale_notice":
        raise ContractError("unsupported area unit or scope")
    if plan.get("evidence_status") not in ("observed", "assumed", "derived", "unknown"):
        raise ContractError("evidence_status required")
    if not isinstance(plan.get("evidence_ids"), list) or not plan["evidence_ids"] or any(
            not isinstance(i, str) or not i for i in plan["evidence_ids"]):
        raise ContractError("evidence_ids required")
    issues = {}
    products, seen = [], set()
    if plan.get("products") is not None and not isinstance(plan["products"], list):
        raise ContractError("products: list or null required")
    for row in plan.get("products") or []:
        shape(row, ('type_id', 'permit_type_id', 'units', 'allocation', 'source_version', 'derive_areas',
                    'reference_date', *PRODUCT_AREAS), 'product')
        identity(row, ("type_id", "permit_type_id"))
        if row["type_id"] in seen or row.get("allocation") != "general_sale":
            raise ContractError("duplicate product or unsupported allocation")
        seen.add(row["type_id"])
        if row.get("source_version", plan["source_version"]) != plan["source_version"] or row.get(
                "reference_date", plan["reference_date"]) != plan["reference_date"]:
            raise ContractError("mixed source versions/dates")
        units = count(row.get("units"), "units")
        areas = {k: number(row.get(k), k) for k in PRODUCT_AREAS}
        if 'derive_areas' in row and (row['derive_areas'] is not True or plan['evidence_status'] != 'assumed'):
            raise ContractError('derived product areas require an assumed plan')
        for target, parts in (("supply_m2", ("private_m2", "common_m2")),
                              ("contract_m2", ("supply_m2", "other_common_m2"))):
            total = complete_sum([areas[k] for k in parts])
            if row.get('derive_areas') and areas[target] is None:
                areas[target] = total
            if total is not None and areas[target] is not None and total != areas[target]:
                raise ContractError(f"{row['type_id']}: {target} conservation")
        products.append({"type_id": row["type_id"], "permit_type_id": row["permit_type_id"],
                         "units": units, **areas})
    totals = {k: complete_sum([None if p[k] is None or p["units"] is None else p[k]*p["units"]
                              for p in products]) for k in PRODUCT_AREAS}
    totals["general_sale_units"] = complete_sum([p["units"] for p in products])
    if plan.get("products") is None:
        totals = {key: None for key in totals}
    allocations = plan.get("allocations")
    total_units = count(plan.get("total_units"), "total_units")
    if allocations is not None:
        shape(allocations, ('general_sale', 'member_including_reserved', 'rental'), 'allocations')
        if set(allocations) != {"general_sale", "member_including_reserved", "rental"}:
            raise ContractError("allocation categories must be exclusive and complete")
        counts = {k: count(v, k) for k, v in allocations.items()}
        allocation_sum = complete_sum(list(counts.values()))
        if total_units is not None and allocation_sum is not None and total_units != allocation_sum:
            raise ContractError("total unit conservation")
        if counts["general_sale"] is not None and totals["general_sale_units"] is not None and (
                counts["general_sale"] != totals["general_sale_units"]):
            raise ContractError("general sale unit conservation")
        if counts["general_sale"] is not None and totals["general_sale_units"] is None:
            # An independently supplied total remains known even if its detailed mix is incomplete.
            # Known detail cannot exceed that total; do not invent the missing product quantities.
            known_product_units = sum(p["units"] for p in products if p["units"] is not None)
            if known_product_units > counts["general_sale"]:
                raise ContractError("general sale unit conservation")
            totals["general_sale_units"] = counts["general_sale"]
        totals["member_units"] = counts["member_including_reserved"]
        totals["rental_units"] = counts["rental"]
    general_sale_coverage = (
        "aggregate"
        if totals.get("general_sale_units") is not None
        and (plan.get("products") is None or any(p["units"] is None for p in products))
        else ("products" if plan.get("products") is not None else "none")
    )
    a = {k: number(plan.get("areas", {}).get(k), k,
                   positive=k == "legal_site_area_m2") for k in AREA_FIELDS}
    footprint, site = a["building_footprint_m2"], a["legal_site_area_m2"]
    observed_far = a["observed_far_gfa_m2"]
    bcr, far_ratio, far_area, total_area = (
        a["assumed_bcr_percent"], a["assumed_far_percent"], a["assumed_far_gfa_m2"], a["assumed_total_gfa_m2"]
    )
    if any(value is not None for value in (bcr, far_ratio, far_area, total_area)) and plan['evidence_status'] != 'assumed':
        raise ContractError('development area assumptions require an assumed plan')
    if bcr is not None:
        if footprint is not None or site is None or bcr > 100:
            raise ContractError('BCR requires a site area, 0–100%, and no direct footprint')
        footprint = site * bcr / 100
    if footprint is not None and site is not None and footprint > site:
        raise ContractError("footprint exceeds site")
    partition = plan.get("area_partition")
    if partition not in ("unknown", "synthetic_assumed", "documented_partition"):
        raise ContractError("unsupported area partition")
    if partition == "synthetic_assumed" and plan["evidence_status"] != "assumed":
        raise ContractError("synthetic partition must remain assumed")
    far = complete_sum([totals["supply_m2"], a["other_residential_far_m2"], a["commercial_far_m2"]])
    if partition == "unknown":
        far = None
    if far_ratio is not None:
        if far_area is not None or site is None:
            raise ContractError('FAR ratio requires a site area and no direct counted GFA')
        far_area = site * far_ratio / 100
    if observed_far is not None:
        if far_ratio is not None or far_area is not None:
            raise ContractError('direct FAR assumption conflicts with observed FAR GFA')
        known_supply = sum(p['units'] * p['supply_m2'] for p in products
                           if p['units'] is not None and p['supply_m2'] is not None)
        known = known_supply + sum(value for value in (a['other_residential_far_m2'],
                                        a['commercial_far_m2']) if value is not None)
        if known > observed_far:
            raise ContractError('known FAR components exceed observed counted GFA')
        if far is not None and far != observed_far:
            raise ContractError('observed/derived FAR GFA conservation')
    residual = None
    active_far_target = far_area if far_area is not None else observed_far
    if active_far_target is not None:
        if far_area is not None:
            known_supply = sum(p['units'] * p['supply_m2'] for p in products
                               if p['units'] is not None and p['supply_m2'] is not None)
            known = known_supply + sum(value for value in (a['other_residential_far_m2'],
                                            a['commercial_far_m2']) if value is not None)
            if known > far_area:
                raise ContractError('known FAR components exceed assumed counted GFA')
        residual = active_far_target - far if far is not None else None
        far = active_far_target
    gfa = complete_sum([far, a["above_grade_excluded_m2"], a["below_grade_gfa_m2"]])
    observed_gfa = a["observed_total_gfa_m2"]
    if total_area is not None:
        if observed_gfa is not None:
            raise ContractError('direct total GFA conflicts with observed GFA')
        known = sum(value for value in (far, a['above_grade_excluded_m2'], a['below_grade_gfa_m2']) if value is not None)
        if known > total_area or (gfa is not None and gfa != total_area):
            raise ContractError('total GFA conservation')
        gfa = total_area
    if observed_gfa is not None:
        if gfa is not None and gfa != observed_gfa:
            raise ContractError("observed/derived GFA conservation")
        gfa = observed_gfa
    totals.update({key: a[key] for key in (
        "legal_site_area_m2", "building_footprint_m2", "other_residential_far_m2",
        "commercial_far_m2", "above_grade_excluded_m2", "below_grade_gfa_m2",
        "observed_total_gfa_m2", "observed_far_gfa_m2",
    )})
    if active_far_target is not None:
        totals['unallocated_far_gfa_m2'] = residual
    totals.update(total_units=total_units, far_counted_gfa_m2=far, total_gfa_m2=gfa,
                  building_footprint_m2=footprint,
                  bcr_percent=None if site is None or footprint is None else footprint/site*100,
                  mathematical_far_percent=None if site is None or far is None else far/site*100)
    basis = plan.get("construction_basis")
    if basis not in (None, "total_gfa_m2", "explicit"):
        raise ContractError("unsupported construction basis")
    totals["construction_basis_area_m2"] = (gfa if basis == "total_gfa_m2" else
        number(plan.get("construction_basis_area_m2"), "construction_basis_area_m2")
        if basis == "explicit" else None)
    for key, value in totals.items():
        if value is None:
            issues[key] = "unknown input, incomplete classification, or unselected basis"
    return {"site_id": plan["site_id"], "plan_id": plan["plan_id"], "plan_version": plan["version"],
            "source_version": plan["source_version"], "reference_date": plan["reference_date"],
            "model_version": MODEL, "input_snapshot_hash": digest(plan), "area_unit": "m2",
            "evidence_status": plan["evidence_status"], "evidence_ids": deepcopy(plan["evidence_ids"]),
            "general_sale_coverage": general_sale_coverage,
            "legal_status": "needs_expert", "products": products, "values": totals, "issues": issues}


def won(value):
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def mock_finance(quantity, scenario):
    """Explicit mock: potential gross sales and direct cost only; no PF/tax/rights."""
    with localcontext() as ctx:
        ctx.prec = 80
        return _mock_finance(quantity, scenario)


def _mock_finance(q, s):
    shape(s, ('site_id', 'plan_id', 'scenario_id', 'version', 'plan_version', 'currency',
              'price_rows', 'commercial_price_krw_m2', 'construction_rate_krw_m2',
              'periods', 'receipt_weights', 'payment_weights', 'opening_cash_krw'), 'FinancialScenario')
    identity(s, ("site_id", "plan_id", "scenario_id"))
    if any(s[key] != q[key] for key in ('site_id', 'plan_id')):
        raise VersionConflict('Finance site/plan mismatch')
    if count(s.get("version"), "scenario version") is None or s["version"] < 1:
        raise ContractError("positive scenario version required")
    if s.get("currency") != "KRW":
        raise ContractError("currency must be KRW")
    if type(s.get("plan_version")) is not int or s["plan_version"] != q["plan_version"]:
        raise VersionConflict("Finance plan version mismatch")
    rows = s.get("price_rows")
    revenue = None
    if rows is not None:
        if not isinstance(rows, list):
            raise ContractError("price_rows must be list or null")
        units_by_type = {p["type_id"]: [] for p in q["products"]}
        values, ids = [], set()
        for row in rows:
            shape(row, ('row_id', 'type_id', 'floor', 'units', 'price_krw'), 'price row')
            identity(row, ("row_id", "type_id"))
            if row["row_id"] in ids or row["type_id"] not in units_by_type:
                raise ContractError("duplicate price row or unknown type")
            ids.add(row["row_id"])
            u, price = count(row.get("units"), "price units"), count(row.get("price_krw"), "price_krw")
            units_by_type[row["type_id"]].append(u)
            values.append(None if u is None or price is None else u*price)
        for p in q["products"]:
            rows_units = complete_sum(units_by_type[p["type_id"]])
            if rows_units is not None and p["units"] is not None and rows_units != p["units"]:
                raise ContractError("price/quantity units mismatch")
        has_product_coverage = q.get("general_sale_coverage", "products" if q["products"] else "none") == "products"
        if (
            has_product_coverage
            and q["values"]["general_sale_units"] is not None
            and all(p["units"] is not None for p in q["products"])
        ):
            revenue = complete_sum(values)
    rate = number(s.get("commercial_price_krw_m2"), "commercial price")
    commercial = q["values"]["commercial_far_m2"]
    commercial_revenue = None if rate is None or commercial is None else commercial*rate
    gross = complete_sum([revenue, commercial_revenue])
    cost_rate = number(s.get("construction_rate_krw_m2"), "construction rate")
    basis = q["values"]["construction_basis_area_m2"]
    cost = None if cost_rate is None or basis is None else cost_rate*basis
    result = {"model_version": "c1-mock-finance-1", "status": "synthetic_mock_not_production",
              "site_id": q['site_id'], "plan_id": q['plan_id'],
              "quantity_snapshot_hash": q["input_snapshot_hash"], "plan_version": q["plan_version"],
              "scenario_snapshot_hash": digest(s), "general_sale_revenue_krw": None if revenue is None else won(revenue),
              "gross_sales_krw": None if gross is None else won(gross),
              "direct_construction_cost_krw": None if cost is None else won(cost),
              "cash_flow": None, "issues": {}}
    periods = s.get("periods")
    weights = []
    if periods is not None:
        if not isinstance(periods, list) or not periods or any(not isinstance(p, str) or not re.fullmatch(
                r"\d{4}-(0[1-9]|1[0-2])", p) for p in periods) or periods != sorted(set(periods)):
            raise ContractError("periods must be unique chronological YYYY-MM")
        for key in ("receipt_weights", "payment_weights"):
            raw = s.get(key)
            if raw is None:
                weights.append(None)
                continue
            if not isinstance(raw, list) or len(raw) != len(periods):
                raise ContractError("schedule length mismatch")
            w = [number(v, key) for v in raw]
            if None in w:
                weights.append(None)
            elif sum(w) != 1:
                raise ContractError("schedule weights must sum to one")
            else:
                weights.append(w)
    opening = count(s.get("opening_cash_krw"), "opening cash")
    if periods is not None and all(w is not None for w in weights) and gross is not None and cost is not None and opening is not None:
        def allocate(total, w):
            # Cumulative rounding conserves integer won without negative residuals.
            cumulative, previous, out = Decimal(0), 0, []
            for weight in w:
                cumulative += weight
                current = won(won(total)*cumulative)
                out.append(current-previous)
                previous = current
            return out
        receipts, payments = allocate(gross, weights[0]), allocate(cost, weights[1])
        balance, cf = int(opening), []
        for period, receipt, payment in zip(periods, receipts, payments):
            end = balance + receipt - payment
            cf.append({"period": period, "opening_krw": balance, "receipt_krw": receipt,
                       "payment_krw": payment, "closing_krw": end})
            balance = end
        result["cash_flow"] = cf
    for key in ("general_sale_revenue_krw", "gross_sales_krw", "direct_construction_cost_krw", "cash_flow"):
        if result[key] is None:
            result["issues"][key] = "unknown dependency; not zero"
    return result


class PlanSession:
    """Single-process optimistic revisions; undo creates a new revision.

    An adapter harness, not a database concurrency or browser implementation.
    """

    def __init__(self, plan):
        calculate(plan)
        self._plan = deepcopy(plan)
        self._history = []
        self._pending = None
        self._result = None
        self._sequence = 0

    def snapshot(self):
        return deepcopy(self._plan)

    @property
    def state(self):
        return "current" if self._result is not None else "stale"

    def _check(self, expected):
        if type(expected) is not int or expected != self._plan["version"]:
            raise VersionConflict("plan revision changed")

    def edit(self, expected_version, **changes):
        self._check(expected_version)
        if set(changes) & {"version", "site_id", "plan_id"}:
            raise ContractError("identity/version is not editable")
        candidate = deepcopy(self._plan)
        candidate.update(deepcopy(changes))
        candidate["version"] += 1
        calculate(candidate)
        self._history.append(self._plan)
        self._plan = candidate
        self._pending = self._result = None
        return self.snapshot()

    def undo(self, expected_version):
        self._check(expected_version)
        if not self._history:
            raise ContractError("nothing to undo")
        candidate = deepcopy(self._history.pop())
        candidate["version"] = self._plan["version"] + 1
        self._plan = candidate
        self._pending = self._result = None
        return self.snapshot()

    def begin(self, scenario):
        q = calculate(self._plan)
        mock_finance(q, scenario)  # reject invalid request without changing state
        self._sequence += 1
        request = {"request_id": self._sequence, "quantity": q, "scenario": deepcopy(scenario)}
        self._pending = {'request_hash': digest(request), 'quantity_hash': digest(q),
                         'scenario_hash': digest(scenario)}
        self._result = None
        return request

    @staticmethod
    def execute(request):
        return {"request_hash": digest(request), "request_id": request["request_id"],
                "quantity": deepcopy(request["quantity"]),
                "finance": mock_finance(request["quantity"], request["scenario"])}

    def accept(self, response):
        if self._pending is None or response.get("request_hash") != self._pending['request_hash']:
            return False
        q = response.get("quantity", {})
        if q.get("input_snapshot_hash") != digest(self._plan) or q.get("plan_version") != self._plan["version"]:
            return False
        finance = response.get('finance', {})
        if digest(q) != self._pending['quantity_hash'] or finance.get('scenario_snapshot_hash') != self._pending['scenario_hash']:
            return False
        if finance.get('quantity_snapshot_hash') != q['input_snapshot_hash'] or any(
                finance.get(key) != q[key] for key in ('site_id', 'plan_id', 'plan_version')):
            return False
        self._result = deepcopy(response)
        self._pending = None  # duplicate responses cannot be applied again
        return True

    def result(self):
        return deepcopy(self._result)
