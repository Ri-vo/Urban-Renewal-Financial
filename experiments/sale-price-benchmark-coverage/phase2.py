"""Phase 2 replay. Uses only archived data and explicitly dated public releases."""
import argparse
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from diagnostics import held_out, summarize
from phase2_relationships import (
    AGE_LABELS, MARKETS, attach_controls, cluster_median, fit_hedonic, fit_matches,
    fit_regional, fit_time, matched,
)
from replay import (
    REVIEWED_LOCATIONS, boundary_adjacency, digest, district_universe, norm_cutoff,
    reviewed_projects, transaction_frame,
)
from services.market_intelligence.supply import canonical_name

ROOT = Path(__file__).resolve().parent
TRAIN_END = pd.Period("2026-07", "M")
AGE_MODELS = ("M0", "M1", "M2_matched", "M2_regional", "M2_hedonic",
              "M2_linear", "M2_quadratic", "M2_held_region_out")
TIME_MODELS = ("time_only_internal", "M3_internal", "index_unadjusted", "index_only", "age_only_index_sample", "M3_public")
AREA_MODELS = ("area_10", "area_15", "area_public_size", "area_hedonic")
SPATIAL_MODELS = ("geo_district", "geo_500m", "geo_1km", "geo_2km", "geo_adjacent")


def summary_table(data, controls, rng, *, sale=False):
    rows = []
    for method, arm in data.groupby("method", sort=False):
        for region, local in [("전국", arm), *arm.groupby("region")]:
            defined = local.dropna(subset=["prediction"])
            comparisons = ("geo_district",) if method.startswith("geo_") else controls
            if method in ("index_unadjusted", "index_only", "age_only_index_sample", "M3_public"):
                comparisons = (*comparisons, "index_unadjusted")
            if method == "M3_public":
                comparisons = (*comparisons, "age_only_index_sample")
            for scope in ("full", *comparisons):
                comparison = data[data.method.eq(scope)].set_index("target").prediction
                base = defined.target.map(comparison)
                sample = defined if scope == "full" else defined[base.notna()]
                error = 100 * (sample.prediction / sample.actual - 1)
                result = dict(method=method, region=region, scope=scope, total=len(local),
                              **summarize(error), independent=sample.cluster.nunique(),
                              median_ratio=(sample.prediction / sample.actual).median(),
                              comparable_trades=int(sample.n_trades.sum()),
                              median_comparable_complexes=sample.n_complexes.median())
                if scope != "full":
                    old = 100 * (sample.target.map(comparison) / sample.actual - 1)
                    delta = error.abs() - old.abs()
                    result.update(control_mdape=old.abs().median(), paired_ape_delta=delta.median())
                    clusters = [v.to_numpy() for _, v in delta.groupby(sample.cluster)]
                    if not sale and len(clusters) >= 30:
                        result["delta_ci_lo"], result["delta_ci_hi"] = cluster_median(clusters, rng)
                rows.append(result)
    return pd.DataFrame(rows)


def observe(sample, target, unit=None):
    if unit is not None:
        sample = sample[unit.notna()]
        unit = unit.loc[sample.index]
    count, complexes = len(sample), sample.complex.nunique()
    if count < 3 or complexes < 3:
        return (np.nan, count, complexes)
    price = sample.unit if unit is None else unit
    return (float(price.median() * target.area), count, complexes)


def age_multiplier(sample, national, regional, market, spec):
    if spec in ("M2_matched", "M2_regional", "M2_held_region_out"):
        local = regional.get(market, {}) if spec != "M2_matched" else {}
        coefficient = local.get(1, national.get(1, np.nan))
        if pd.isna(coefficient) and sample.cohort.eq(1).any():
            return pd.Series(np.nan, index=sample.index)
        return pd.Series(np.where(sample.cohort.eq(0), 1.0, coefficient), index=sample.index)
    coefficients = national["coefficients"]
    if spec == "M2_hedonic":
        log_factor = -coefficients["age_1"]
    else:
        # Difference of the observed cohort-average age bases, fixed at calibration.
        difference = national["age_basis_delta"]
        log_factor = -sum(coefficients[k] * v for k, v in difference.items() if k in coefficients)
    return pd.Series(np.where(sample.cohort.eq(0), 1.0, np.exp(log_factor)), index=sample.index)


def calibrate(training, rng, regional_holdout=False):
    regional, matched_rows = fit_regional(training, rng)
    age_basis = training.assign(age_sq=(training.age / 10)**2, age_lin=training.age/10)
    by_cohort = age_basis[age_basis.cohort.le(1)].groupby("cohort")[["age_lin", "age_sq"]].mean()
    basis = by_cohort.loc[1] - by_cohort.loc[0]
    fits = {}
    for spec in ("linear", "quadratic", "categorical"):
        fit = fit_hedonic(training, spec)
        if fit is not None:
            fit["age_basis_delta"] = dict(age=basis.age_lin, age_squared=basis.age_sq)
        fits[spec] = fit
    transfer = {}
    if regional_holdout:
        for region in MARKETS:
            rows = fit_matches(training[training.market.ne(region)])
            match = next((r for r in rows if r["cohort"] == 1 and r["complexes"] >= 30 and r["districts"] >= 5), None)
            if match:
                transfer[region] = {1: float(match["k"])}
    return regional, matched_rows, fits, transfer


def public_factors(index, cutoff):
    if index is None:
        return {}
    available = index[(index.published <= cutoff) & (index.month <= pd.Period(cutoff, "M"))]
    result = {}
    for province, series in available.groupby("province"):
        # Use an entire dated as-published panel, with one index basis for both terms.
        release = series[series.published.eq(series.published.max())]
        values = release.set_index("month").value.sort_index()
        if values.index.is_unique and values.gt(0).all():
            result[province] = values.iloc[-1] / values
    return result


def evaluate(training, targets, fitted, pages, end, index=None, adjacency=None, *, core_only=False, time=True):
    regional, _, fits, transfer = fitted
    model_by_arm = dict(M2_hedonic=fits["categorical"], M2_linear=fits["linear"], M2_quadratic=fits["quadratic"])
    older = training[training.age.le(10)]
    lookup = dict(tuple(older.groupby("district")))
    by_district_band = dict(tuple(older.groupby(["district", "band"])))
    if time:
        factors = fit_time(training, end)
        internal = dict(tuple(factors[factors["size"].ge(30)].groupby("market"))) if isinstance(factors, pd.DataFrame) else {}
        scaling = {market: series.set_index("month")["median"] for market, series in internal.items()}
    else:
        factors, scaling = {}, {}
    cutoff = end.end_time.date().isoformat()
    public = public_factors(index, cutoff)
    if adjacency is not None:
        located = older[older.age.le(5) & older.x.notna()].copy()
        tree = cKDTree(located[["x", "y"]])
    output = []
    for target in targets.itertuples():
        local = lookup.get(target.district, older.iloc[:0])
        recent = local[local.month.ge(end - 11)]
        sample = recent[recent.band.eq(target.band)]
        new = sample[sample.age.le(5)]
        age = age_multiplier(sample, regional["전국"], {}, target.market, "M2_matched")
        records = {"M0": observe(new, target), "M1": observe(sample, target),
                   "M2_matched": observe(sample, target, sample.unit * age)}
        matched_arms = {"M2_regional": regional}
        if transfer:
            matched_arms["M2_held_region_out"] = transfer
        for method, instrument in matched_arms.items():
            fallback = regional["전국"] if method == "M2_regional" else {}
            multiplier = age_multiplier(sample, fallback, instrument, target.market, method)
            records[method] = observe(sample, target, sample.unit * multiplier)
        for method, fit in model_by_arm.items():
            if fit:
                multiplier = age_multiplier(sample, fit, {}, target.market, method)
                records[method] = observe(sample, target, sample.unit * multiplier)
        if time:
            month = sample.month.map(scaling.get(target.market, {}))
            records["time_only_internal"] = observe(sample, target, sample.unit * month)
            records["M3_internal"] = observe(sample, target, sample.unit * age * month)
            pub = sample.month.map(public.get(target.province, {}))
            records["index_unadjusted"] = observe(sample, target, sample.unit.where(pub.notna()))
            records["index_only"] = observe(sample, target, sample.unit * pub)
            records["age_only_index_sample"] = observe(sample, target, (sample.unit * age).where(pub.notna()))
            records["M3_public"] = observe(sample, target, sample.unit * age * pub)
        if not core_only:
            for width in (10, 15):
                records[f"area_{width}"] = observe(recent[recent.area.floordiv(width).eq(target.area // width)], target)
            records["area_public_size"] = observe(recent[recent["size"].eq(target.size)], target)
            if fits["categorical"]:
                coef = fits["categorical"]["coefficients"]
                area = np.log(target.area / 84)
                area_factor = np.exp(coef["log_area"] * (area-sample.log_area)
                                     + coef["log_area_squared"] * (area**2-sample.log_area**2))
                records["area_hedonic"] = observe(sample, target, sample.unit * age * area_factor)
            for lookback in (24, 36):
                months = set(pd.period_range(end-lookback+1, end, freq="M"))
                historic = local[local.month.isin(months) & local.band.eq(target.band)]
                records[f"lookback_{lookback}"] = (observe(historic, target) if months <= pages.get(target.district, set())
                                                    else (np.nan, 0, 0))
        if adjacency is not None and not np.isnan(target.x):
            point = (target.x, target.y)
            near = located.iloc[tree.query_ball_point(point, 2000)]
            near = near[near.band.eq(target.band) & near.month.ge(end - 11)]
            distances = np.hypot(near.x-target.x, near.y-target.y)
            records["geo_district"] = observe(new[new.x.notna()], target)
            for radius, method in [(500, "geo_500m"), (1000, "geo_1km"), (2000, "geo_2km")]:
                records[method] = observe(near[distances <= radius], target)
            if target.district in adjacency:
                parts = [by_district_band[d, target.band] for d in adjacency[target.district]
                         if (d, target.band) in by_district_band]
                adjoining = pd.concat(parts) if parts else older.iloc[:0]
                records["geo_adjacent"] = observe(adjoining[adjoining.age.le(5) & adjoining.x.notna()
                                                           & adjoining.month.ge(end-11)], target)
        for method, (price, n, complexes) in records.items():
            output.append((target.target, target.cluster, target.market, method, target.price, price, n, complexes))
    return (pd.DataFrame(output, columns="target cluster region method actual prediction n_trades n_complexes".split()),
            factors)


def notice_panel(frame, pages, districts, labels, index):
    reference = labels[labels.method.eq("M0")]
    output, exclusion_log = [], []
    for project, group in reference.groupby("project"):
        first = group.iloc[0]
        start, end = norm_cutoff(first.cutoff, 12)
        target = group.rename(columns={"house": "target", "actual": "price", "region": "market"}).copy()
        target["area"] = target.area.astype(float)
        target["band"] = target.area.floordiv(5) * 5
        target["province"] = districts[first.district].split()[0]
        target["cluster"] = project
        if set(pd.period_range(start, end, freq="M")) <= pages.get(first.district, set()):
            name_variants = {canonical_name(name) for name in REVIEWED_LOCATIONS[project][1]}
            training = frame[frame.month.between(start, end, inclusive="both")].copy()
            own_name = training.name.map(canonical_name).isin(name_variants)
            own_complexes = training.loc[own_name, "complex"].unique()
            exclusion_log.append(dict(project=project, excluded_complexes=len(own_complexes),
                                      excluded_transactions=int(training.complex.isin(own_complexes).sum()),
                                      cutoff=end.end_time.date().isoformat()))
            training = training[~training.complex.isin(own_complexes)]
            fitted = calibrate(training, None)
            pred, _ = evaluate(training, target, fitted, pages, end, index, core_only=True)
            output.append(pred.assign(target=project + ":" + pred.target))
        else:
            for method in (*AGE_MODELS, *TIME_MODELS):
                output.append(pd.DataFrame(dict(target=project + ":" + target.target, cluster=project,
                                                region=target.market, method=method, actual=target.price,
                                                prediction=np.nan, n_trades=0, n_complexes=0)))
    return pd.concat(output, ignore_index=True), exclusion_log


def charts(age, area, time, spatial, destination):
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), layout="constrained")
    names = dict(zip(MARKETS, ("Seoul", "Gyeonggi–Incheon", "Other metros", "Non-metro"), strict=True))
    for market, label in names.items():
        a = age[age.region.eq(market)].sort_values("cohort")
        axes[0, 0].plot(a.cohort, a.matched_ratio, "o-", label=label)
        axes[0, 0].plot(a.cohort, a.raw_ratio, "--", color=axes[0, 0].lines[-1].get_color(), alpha=.5)
        b = area[area.region.eq(market)].sort_values("cohort")
        axes[0, 1].plot(b.cohort, b.matched_ratio, "o-")
        temporal = time[time.market.eq(market) & time["size"].ge(30)]
        line, = axes[1, 0].plot(temporal.month.astype(str), temporal["median"].rdiv(1), "o-")
        axes[1, 0].plot(temporal.month.astype(str), temporal.raw_relative, "--", color=line.get_color(), alpha=.5)
    axes[0, 0].set(title="Age: matched (solid), raw (dashed)", xticks=range(6), xticklabels=AGE_LABELS)
    axes[0, 0].legend(fontsize=8)
    axes[0, 1].set(title="Area: matched vs 60–85 m²", xticks=range(4), xticklabels=["≤60", "60–85", "85–102", ">102"])
    axes[1, 0].set(title="Resale level: matched and raw (July 2026 = 1)")
    axes[1, 0].tick_params(axis="x", labelrotation=45, labelsize=7)
    spatial = spatial.set_index("method").reindex(SPATIAL_MODELS)
    axes[1, 1].bar(["District", "500 m", "1 km", "2 km", "Adjacent"], spatial.mdape)
    axes[1, 1].set(title="Geographic comparables: full eligible support", ylabel="MdAPE (%)")
    for ax in (axes[0, 0], axes[0, 1], axes[1, 0]):
        ax.axhline(1, color="black", linewidth=.6)
        ax.set_ylabel("Relative price")
    fig.savefig(destination, dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("market", "bundle", "districts", "adjacency", "reviewed", "output"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--index", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    sources = json.loads((ROOT / "results/inventory.json").read_bytes())
    for key in ("market", "bundle", "districts", "adjacency", "reviewed"):
        assert digest(getattr(args, key)) == sources["hashes"][key], key
    packet = json.loads(args.market.read_bytes())
    frame, _ = transaction_frame(packet, include_floor=True)
    del packet
    frame = attach_controls(frame)
    # Remove only physically implausible combinations after Phase 1 validation.
    plausible = frame.area.between(10, 350) & frame.unit.between(50_000, 500_000_000) & frame.age.le(100)
    frame = frame[plausible].copy()
    bundle = json.loads(args.bundle.read_bytes())
    districts = bundle["districts"]
    frame["province"] = frame.district.map({d: v.split()[0] for d, v in districts.items()})
    pages = {d: set(pd.PeriodIndex(ms, freq="M")) for d, ms in bundle["district_months"].items()}
    adjacency = boundary_adjacency(json.loads(args.adjacency.read_bytes()), district_universe(args.districts))
    index = None
    if args.index:
        index = pd.read_csv(args.index)
        assert index["source"].notna().all() and index.value.gt(0).all()
        index["month"] = pd.PeriodIndex(index.month, freq="M")
        assert not index.duplicated(["province", "published", "month"]).any()
    holdout = {c for c in frame.complex.unique() if held_out(c)}
    train = frame[~frame.complex.isin(holdout) & frame.month.le(TRAIN_END)].copy()
    train12 = train[train.month.ge(TRAIN_END-11)]
    evaluation = frame[frame.complex.isin(holdout) & frame.month.gt(TRAIN_END) & frame.age.le(5)]
    evaluation = evaluation.sort_values("day").drop_duplicates(["complex", "band"], keep="last").copy()
    evaluation["target"] = np.arange(len(evaluation))
    evaluation["cluster"] = evaluation.complex
    assert not set(train.complex) & set(evaluation.complex)
    rng = np.random.default_rng(477)
    fitted = calibrate(train12, rng, regional_holdout=True)
    predictions, monthly = evaluate(train, evaluation, fitted, pages, TRAIN_END, index, adjacency)
    raw_month = train.groupby(["market", "month"]).unit.median().rename("raw").reset_index()
    july = raw_month[raw_month.month.eq(TRAIN_END)].set_index("market").raw
    raw_month["raw_relative"] = raw_month.raw / raw_month.market.map(july)
    monthly = monthly.merge(raw_month, on=["market", "month"], how="left", validate="one_to_one")
    results = summary_table(predictions, ("M0", "M1"), rng)
    variant = train[train.month.lt(TRAIN_END)]
    lag_fit = calibrate(variant[variant.month.ge(TRAIN_END-12)], None)
    lagged, _ = evaluate(variant, evaluation, lag_fit, pages, TRAIN_END-1, index, core_only=True)
    lag_results = summary_table(lagged, ("M0", "M1"), rng)
    area = pd.DataFrame([dict(region=market, **row) for market, local in train12.groupby("market")
                         for row in matched(local, "size", 1, ["district", "month", "cohort", "floor_group"])])
    labels, _, _ = reviewed_projects(json.loads(args.reviewed.read_bytes())["sites"],
        json.loads((ROOT.parent / "p32-v-a-market/official_sale_notices.json").read_bytes()),
        pd.read_csv(ROOT / "hug_reference.csv"), frame, districts, pages, frame.month.max())
    notices, excluded_notice = notice_panel(frame, pages, districts, labels, index)
    sale_results = summary_table(notices, ("M0", "M1"), rng, sale=True)
    case = notices[notices.cluster.eq("choryang3")].copy()
    case["error_pct"] = 100 * (case.prediction/case.actual - 1)
    case[["target", "method", "error_pct", "n_trades", "n_complexes"]].to_csv(
        args.output / "notice_case.csv", index=False, float_format="%.8g")
    district_age = pd.DataFrame([dict(district=district, region=local.market.iloc[0], **row)
                                 for district, local in train12.groupby("district")
                                 for row in fit_matches(local)
                                 if row["cohort"] == 1 and row["cells"] >= 20 and row["complexes"] >= 10])
    district_age[["district", "region", "cells", "complexes", "reference_complexes", "matched_ratio", "q25", "q75"]].to_csv(
        args.output / "district_age.csv", index=False, float_format="%.8g")
    sample = frame.groupby("market").agg(rows=("unit", "size"), complexes=("complex", "nunique"),
                                         district_codes=("district", "nunique"), with_floor=("floor_group", "count"),
                                         with_point=("x", "count"), start=("day", "min"), end=("day", "max"))
    for name, table in [("age", fitted[1]), ("area", area), ("time", monthly),
                        ("existing_validation", results), ("lag_validation", lag_results),
                        ("notice_validation", sale_results)]:
        table.to_csv(args.output / f"{name}.csv", index=False, float_format="%.8g")
    sample.to_csv(args.output / "sample.csv")
    metadata = dict(base="1d4aa1b7e2def0ce5dff55a9c250c6e5d647c825", source_sha256=sources["hashes"],
                    count=len(frame), plausible_excluded=int((~plausible).sum()),
                    train_rows=len(train12), train_complexes=train12.complex.nunique(), target_rows=len(evaluation),
                    target_complexes=evaluation.complex.nunique(), notice_projects=notices.cluster.nunique(),
                    public_file_sha=(hashlib.sha256(args.index.read_text(encoding="utf-8-sig").encode("utf8")).hexdigest()
                                     if args.index else None),
                    hedonic=fitted[2], held_region_out=fitted[3], notice_exclusions=excluded_notice,
                    conditional_public_regions=list(public_factors(index, "2026-07-31")),
                    longest_training_months=int(TRAIN_END.ordinal - frame.month.min().ordinal + 1))
    (args.output / "design.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
                                            encoding="utf8")
    spatial = results[results.region.eq("전국") & results.scope.eq("full") & results.method.isin(SPATIAL_MODELS)]
    charts(fitted[1], area, monthly, spatial, args.output / "relationships.png")


if __name__ == "__main__":
    main()
