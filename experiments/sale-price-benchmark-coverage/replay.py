"""Replay a pinned Market export against the shared sale-price benchmark."""
import argparse
from collections import Counter
from datetime import date
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import numpy as np
import pandas as pd

from services.market_intelligence.geographic import area_band, spatial_scope
from services.market_intelligence.market import lot_pnu
from services.market_intelligence.sale_price_benchmark import (
    MIN_COMPLEXES, MIN_TRANSACTIONS, _resolve_official, _resolve_transactions,
)
from domain.gwangju_jeonnam import active_lookup_pnu, alternate_address

AREAS = (49, 59, 74, 84, 99, 114)
AGES = (5, 10, 15, 20, 30, 999)
POLICIES = {
    "M0": (5, 12, 5, MIN_TRANSACTIONS, MIN_COMPLEXES),
    "M1": (10, 12, 5, 3, 3),
    "M2a": (15, 12, 5, 3, 3),
    "M2b": (20, 12, 5, 3, 3),
    "C1": (5, 12, 5, 3, 1),
    "C2": (5, 12, 5, 3, 2),
    "C5": (5, 12, 5, 3, 5),
    "T5": (5, 12, 5, 5, 3),
    "T10": (5, 12, 5, 10, 3),
    "A10": (5, 12, 10, 3, 3),
    "A15": (5, 12, 15, 3, 3),
    "L24": (5, 24, 5, 3, 3),
    "L36": (5, 36, 5, 3, 3),
    "M1+A10": (10, 12, 10, 3, 3),
    "M2a+A10": (15, 12, 10, 3, 3),
}


def group(code):
    return {"11": "서울", "41": "경기", "28": "인천", "26": "기타 광역시",
            "27": "기타 광역시", "29": "기타 광역시", "30": "기타 광역시",
            "31": "기타 광역시"}.get(code[:2], "비광역권")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def district_universe(path):
    with ZipFile(path) as archive:
        member, = [n for n in archive.namelist() if "/KIKcd_B." in n and not n.endswith(".xlsx")]
        text = archive.read(member).decode("cp949")
    units = {}
    for line in text.splitlines():
        parts = line.split()
        if not parts or not re.fullmatch(r"\d{5}00000", parts[0]):
            continue
        if not re.fullmatch(r"\d{8}", parts[-1]) or re.fullmatch(r"\d{8}", parts[-2]):
            continue  # Abolished records have both creation and abolition dates.
        code = parts[0][:5]
        if code.endswith("000"):
            continue
        units[code] = " ".join(parts[1:-1])
    return {code: name for code, name in units.items()
            if not any(other.startswith(name + " ") for other in units.values())}


def transaction_frame(packet, *, include_floor=False):
    # Same source validity and exact public-copy exclusion as geographic.transaction_analysis.
    candidates = [r for r in packet["trades"] if r[9] == "observed" and r[10] is False
                  and r[3] and r[4] is not None and 1 <= float(r[4]) <= 1000
                  and r[5] is not None and float(r[5]) > 0 and r[7] is not None
                  and (r[8] or {}).get("dealingGbn") == "중개거래"]
    keys = Counter((*r[3:8], tuple(sorted(r[8].items()))) for r in candidates)
    loc = {pnu: (x, y) for pnu, x, y in packet["geom"]}
    records = []
    for _, _, complex_id, day, area, price, district, year, raw, *_ in candidates:
        if keys[day, area, price, district, year, tuple(sorted(raw.items()))] != 1:
            continue
        pnu = lot_pnu(raw)
        xy = loc.get(active_lookup_pnu(pnu, packet["parcels"]) if pnu else None, (np.nan, np.nan))
        records.append((complex_id, day, float(area), float(price), district, int(day[:4]) - year,
                        raw.get("aptNm"), *xy, *([raw.get("floor")] if include_floor else [])))
    columns = "complex day area price district age name x y".split()
    frame = pd.DataFrame(records, columns=[*columns, "floor"] if include_floor else columns)
    frame["month"] = pd.PeriodIndex(frame.day.str[:7], freq="M")
    frame["band"] = frame.area.map(area_band)
    frame["unit"] = frame.price / frame.area
    frame["region"] = frame.district.map(group)
    frame["cohort"] = np.select([frame.age <= a for a in AGES[:-1]], range(5), default=5)
    return frame[frame.age >= 0].copy(), {
        "raw": len(packet["trades"]), "source_filter": len(candidates),
        "raw_missing": {field: sum(r[i] is None for r in packet["trades"])
                        for i, field in [(2, "complex"), (3, "contract_date"), (4, "exclusive_area"),
                                         (5, "price"), (7, "build_year"), (10, "cancellation_status")]},
        "duplicates": sum(n for n in keys.values() if n > 1),
        "negative_age": int((frame.age < 0).sum()),
    }


def window(end, months):
    return end - months + 1, end


def norm_cutoff(day, months):
    end = pd.Period(day, freq="M")
    if day != end.end_time.date().isoformat():
        end -= 1
    return window(end, months)


def coverage_tables(frame, pages, universe, end):
    results = []
    for policy, (age, lookback, width, min_tx, min_cx) in POLICIES.items():
        start, stop = window(end, lookback)
        raw = frame[frame.month.between(start, stop)]
        eligible_age = raw[raw.age <= age]
        n_by_code = raw.groupby("district").size()
        any_age_by_band = raw.groupby(["district", raw.area.floordiv(width)]).size()
        counts_by_band = eligible_age.groupby(["district", eligible_age.area.floordiv(width)]).complex.agg(["size", "nunique"])
        for district, name in universe.items():
            months = sum(start <= m <= stop for m in pages.get(district, ()))
            for area in AREAS:
                tx, cx = counts_by_band.loc[(district, area // width)] if (district, area // width) in counts_by_band.index else (0, 0)
                if not months:
                    reason = "source_unavailable"
                elif not n_by_code.get(district, 0):
                    reason = "insufficient_transactions"
                elif not any_age_by_band.get((district, area // width), 0):
                    reason = "area_restriction"
                elif tx == 0:
                    reason = "age_restriction"
                elif tx < min_tx:
                    reason = "insufficient_transactions"
                elif cx < min_cx:
                    reason = "insufficient_complexes"
                else:
                    reason = "eligible"
                results.append((policy, district, name, group(district), area, months, tx, cx, reason))
    return pd.DataFrame(results, columns="policy district name region area months tx complexes status".split())


def evidence(cohort, area, min_tx=3, min_cx=3):
    n, cx = len(cohort), cohort.complex.nunique()
    return (float(cohort.unit.median() * area) if n >= min_tx and cx >= min_cx else None, n, cx)


def predictions(frame, pages, district, area, cutoff, exclude_names):
    rows = []
    for method, (age, lookback, width, min_tx, min_cx) in POLICIES.items():
        start, end = norm_cutoff(cutoff, lookback)
        keep = frame.month.between(start, end) & frame.area.floordiv(width).eq(int(area // width))
        sample = frame[keep & (frame.age <= age) & ~frame.name.isin(exclude_names)]
        pred, n, cx = evidence(sample, area, min_tx, min_cx)
        months = sum(start <= m <= end for m in pages.get(district, ()))
        rows.append((method, pred, n, cx, months, lookback))
    return rows


REVIEWED_LOCATIONS = {
    "gocheok4": ("서울특별시 구로구", ["고척푸르지오힐스테이트", "고척 푸르지오 힐스테이트"]),
    "cheolsan10_11": ("경기도 광명시", ["철산자이브리에르", "철산자이 브리에르"]),
    "gwacheon4": ("경기도 과천시", ["프레스티어자이"]),
    "daeyeon3": ("부산광역시 남구", ["대연디아이엘", "대연 디아이엘"]),
    "choryang3": ("부산광역시 동구", ["호반써밋 초량"]),
    "sindang10": ("서울특별시 중구", []),
    "yeouido_sibeom": ("서울특별시 영등포구", []),
    "lh_daejeon_daedong_2_1bl": ("대전광역시 동구", []),
}


def reviewed_projects(sites, pdf, hug, frame, districts, pages, end):
    by_name = {v: k for k, v in districts.items()}
    label_rows, project_rows, notice_inventory = [], [], []
    for key, entry in sites.items():
        district_name, aliases = REVIEWED_LOCATIONS[key]
        district = by_name[district_name]
        supply = entry["indicators"]["supply"]
        notices = supply.get("announcements", [])
        for notice in notices:
            notice_inventory.append((key, notice["kind"], notice["published_date"], len(notice.get("models", []))))
        initial = [n for n in notices if n["kind"] == "initial" and n["state"] == "observed"
                   and n.get("models_state") == "observed"
                   and supply.get("spatial_scope") == "reviewed_site_binding"
                   and entry["site"].get("official_ref") and n.get("published_date")]
        types = []
        if len(initial) == 1:
            notice, = initial
            types = [(m["house_type"], Decimal(m["exclusive_m2"]), m["max_advertised_price_krw"], notice["published_date"], m.get("supply_m2"))
                     for m in notice["models"] if m["state"] == "observed"
                     and m["general_units"] + m["special_units"] > 0 and m["max_advertised_price_krw"] > 0]
        elif key == "daeyeon3" and not initial:
            original = pdf[key]
            notice_inventory.append((key, "initial_pdf", original["publication_date"], len(original["models"])))
            types = [(house, Decimal(m["exclusive_m2"]), m["max_krw"], original["publication_date"], None)
                     for house, m in original["models"].items() if m["offered_units"] > 0]
        elif key == "lh_daejeon_daedong_2_1bl":
            original = pdf[key]
            notice_inventory.append((key, original["supply_kind"], original["publication_date"], len(original["models"])))
        if len({house for house, *_ in types}) != len(types):
            raise ValueError(f"Conflicting housing types for {key}")
        local = frame[frame.district.eq(district)]
        if not types:
            project_rows.append((key, district, group(district), None, None, False, False, False, "missing_housing_types"))
        for house, area, price, published, supply_area in types:
            # Thirty days uses a conservative contract-date gap. The export has no
            # historical visibility timestamp or cancellation vintage.
            cutoff = (date.fromisoformat(published) - pd.Timedelta(days=31)).isoformat()
            for method, pred, n, cx, months, required in predictions(local, pages, district, float(area), cutoff, aliases):
                label_rows.append((key, district, group(district), house, str(area), published, cutoff,
                                   price, method, pred, n, cx, months, required))
            sizes = ["le60", "le85", "le102", "gt102"]
            size = sizes[sum(area > bound for bound in (60, 85, 102))]
            entries = hug[(hug.province == district_name.split()[0]) & (hug.published < published)
                          & (hug.estimate_month >= str(pd.Period(published, freq="M") - 2))]
            vintage = entries.sort_values("published").tail(1)
            hug_price = None
            if supply_area and len(vintage):
                value = vintage.iloc[0][size]
                if pd.notna(value) and value > 0:
                    hug_price = float(Decimal(str(int(value) * 1000)) * Decimal(str(supply_area)))
            label_rows.append((key, district, group(district), house, str(area), published,
                               vintage.iloc[0].published if len(vintage) else None, price,
                               "M6", hug_price, None, None, None, None))
            official = _resolve_official(key, entry, house, area, end.end_time.date().isoformat())
            variants = predictions(local, pages, district, float(area), end.end_time.date().isoformat(), [])
            m0, m1 = variants[:2]
            project_rows.append((key, district, group(district), house, str(area), bool(official),
                                 m0[1] is not None, m1[1] is not None, "observed_types"))
    return (pd.DataFrame(label_rows, columns="project district region house area notice cutoff actual method prediction tx complexes months required_months".split()),
            pd.DataFrame(project_rows, columns="project district region house area official m0 m1 state".split()),
            notice_inventory)


def catalog_coverage(catalog, frame, pages, active_districts, universe, end):
    output = []
    by_region = {}
    for _, record in catalog:
        identity = record["identity"]
        name = f"{identity['province']} {identity['district']}"
        province = name.split()[0]
        region = next((group(code) for code, label in universe.items()
                       if label.split()[0] == province), "미상")
        by_region.setdefault((region, name), []).append(bool(record["address"]["location"].get("location")))
    for (region, name), points in by_region.items():
        _, _, codes, _, _ = spatial_scope(None, {"region": name}, None, {}, active_districts)
        local = frame[frame.district.isin(codes)]
        flags = {}
        for method in ("M0", "M1", "M2a", "M2b"):
            age, lookback, width, min_tx, min_cx = POLICIES[method]
            start, stop = window(end, lookback)
            recent = local[local.month.between(start, stop) & local.age.le(age)]
            counts = recent.groupby(recent.area.floordiv(width)).complex.agg(["size", "nunique"])
            supported = sum((area // width in counts.index
                             and counts.at[area // width, "size"] >= min_tx
                             and counts.at[area // width, "nunique"] >= min_cx) for area in AREAS)
            flags[method] = supported
        code_matched = bool(spatial_scope(None, {"region": name}, None, {}, universe)[2])
        source_available = any(any(end - 11 <= month <= end for month in pages.get(code, ())) for code in codes)
        for method, supported in flags.items():
            output.append((region, method, len(points), sum(points),
                           0 if code_matched else len(points), 0 if source_available else len(points),
                           len(points) if supported else 0, len(points) if supported == len(AREAS) else 0))
    frame = pd.DataFrame(output, columns="region method catalog_rows with_point location_unmatched source_unavailable any_proxy all_six_proxy".split())
    return pd.concat([frame.groupby(["region", "method"], as_index=False).sum(numeric_only=True),
                      frame.groupby("method", as_index=False).sum(numeric_only=True).assign(region="전국")],
                     ignore_index=True)


def parity(frame, pages, coverage, end, edition):
    from services.market_intelligence.geographic import area_price_breakdown

    start, stop = window(end, 12)
    matched = 0
    for district, rows in coverage[coverage.policy.eq("M0")].groupby("district"):
        if not pages.get(district):
            continue
        local = frame[frame.district.eq(district) & frame.month.between(start, stop)]
        records = [dict(id=i, transaction_complex_id=r.complex, day=date.fromisoformat(r.day),
                        build_year=int(r.day[:4]) - r.age, exclusive_m2=Decimal(str(r.area)),
                        price_krw=int(r.price), price_per_m2=Decimal(str(r.price)) / Decimal(str(r.area)))
                   for i, r in enumerate(local.itertuples())]
        period = [start.start_time.date().isoformat(), stop.end_time.date().isoformat()]
        bundle = dict(rows=area_price_breakdown(records), period=period, districts=[district], edition=edition)
        for row in rows.itertuples():
            result, _, _ = _resolve_transactions(bundle, row.name, Decimal(row.area), period[-1])
            assert bool(result) == (row.status == "eligible"), (district, row.area)
            if result:
                assert result["complex_count"] == row.complexes and result["transaction_count"] == row.tx
            matched += 1
    return matched


def boundary_adjacency(boundary, universe):
    adjacency = {}
    if boundary:
        names = {name: code for code, name in universe.items()}
        units = {code: names.get(f"{province} {name}".replace("세종특별자치시 세종시", "세종특별자치시"))
                 for _, code, province, name in boundary["units"]}
        adjacency = {code: [] for code in units.values() if code}
        for a, b in boundary["edges"]:
            if units.get(a) and units.get(b):
                adjacency[units[a]].append(units[b])
                adjacency[units[b]].append(units[a])
    return adjacency


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("market", "catalog", "bundle", "districts", "reviewed", "output"):
        cli.add_argument(f"--{name}", required=True, type=Path)
    cli.add_argument("--adjacency", type=Path)
    args = cli.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    read = lambda p: json.loads(p.read_bytes())
    packet = read(args.market)
    bundle = read(args.bundle)
    assert packet["edition"] == bundle["members"]["transactions"]
    pages = {}
    for code, month in packet["pages"]:
        pages.setdefault(code, set()).add(pd.Period(month, freq="M"))
    assert {k: sorted(str(m).replace("-", "") for m in v) for k, v in pages.items()} == {
        code: sorted(months) for code, months in bundle["district_months"].items() if months
    }
    frame, counts = transaction_frame(packet)
    end = max(m for months in pages.values() for m in months)
    universe = district_universe(args.districts)
    coverage = coverage_tables(frame, pages, universe, end)
    project_labels, project_types, notice_inventory = reviewed_projects(
        read(args.reviewed)["sites"],
        read(Path("experiments/p32-v-a-market/official_sale_notices.json")),
        pd.read_csv(Path(__file__).with_name("hug_reference.csv")),
        frame, bundle["districts"], pages, end,
    )
    catalog_rows = read(args.catalog)
    catalog = catalog_coverage(catalog_rows, frame, pages, bundle["districts"], universe, end)
    from diagnostics import write_diagnostics
    boundary = read(args.adjacency) if args.adjacency else None
    adjacency = boundary_adjacency(boundary, universe)
    write_diagnostics(frame, end, project_labels, args.output, adjacency)

    coverage = coverage.assign(source=coverage.months.gt(0), eligible=coverage.status.eq("eligible"))
    counts_by_policy = coverage.groupby(["policy", "region", "area"], as_index=False).agg(
        cells=("eligible", "size"), available=("source", "sum"), eligible=("eligible", "sum"))
    counts_by_district = coverage.groupby(["policy", "region", "district"]).eligible.agg(["any", "all"]).reset_index()
    counts_by_district = counts_by_district.groupby(["policy", "region"], as_index=False).agg(
        districts=("district", "size"), districts_any=("any", "sum"), districts_all=("all", "sum"))
    for fname, table in [("m0_district_coverage", coverage[coverage.policy.eq("M0")]),
                         ("coverage", counts_by_policy), ("district_sensitivity", counts_by_district),
                         ("catalog_coverage", catalog), ("reviewed_types", project_types)]:
        table.to_csv(args.output / f"{fname}.csv", index=False)
    checked = parity(frame, pages, coverage, end, packet["edition"])
    fixed_sources = {(row["source"]["source_name"], row["source"]["edition"],
                      row["source"]["reference_date"] or "") for _, row in catalog_rows
                     if not row["source"]["source_name"].startswith("busan-detail-")}
    busan_sources = {row["source"]["edition"] for _, row in catalog_rows
                     if row["source"]["source_name"].startswith("busan-detail-")}
    inventory = {
        "hashes": {key: digest(getattr(args, key)) for key in ("market", "catalog", "bundle", "districts", "reviewed")},
        "market_members": bundle["members"], "member_counts": bundle["counts"], "filtered": counts,
        "valid": len(frame), "with_coordinates": int(frame.x.notna().sum()),
        "with_complex": int(frame.complex.notna().sum()), "distinct_complex": frame.complex.nunique(),
        "valid_dates": [frame.day.min(), frame.day.max()], "end": str(end),
        "page_months": sum(map(len, pages.values())), "district_count": len(universe),
        "captured_codes_outside_universe": sorted(pages.keys() - universe.keys()),
        "captured_code_count": len(pages), "parcel_editions": packet["parcels"],
        "notice_inventory": notice_inventory, "parity_cells": checked, "policies": POLICIES,
        "catalog_sources": sorted(fixed_sources),
        "catalog_busan_distinct_detail_editions": len(busan_sources),
        "hug_reference_sha256": digest(Path(__file__).with_name("hug_reference.csv")),
    }
    if args.adjacency:
        inventory["hashes"]["adjacency"] = digest(args.adjacency)
        inventory["boundary_edition"] = boundary["edition"]
        inventory["boundary_units"] = len(boundary["units"])
        inventory["adjacency_crosswalk_units"] = len(adjacency)
        inventory["adjacency_edges"] = sum(map(len, adjacency.values())) // 2
    (args.output / "inventory.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
