"""Prespecified price diagnostics and complex-level resale proxy."""
import hashlib
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree


def paired_relationships(frame):
    """Equal weight to each supported district / area band / contract quarter."""
    data = frame.assign(quarter=frame.month.dt.asfreq("Q"))
    keys = ["region", "district", "band", "quarter", "cohort"]
    cells = data.groupby(keys).unit.agg(["size", "median"]).reset_index()
    cells = cells[cells["size"] >= 3]
    base = cells[cells.cohort.eq(0)].set_index(keys[:-1])["median"]
    cells["ratio"] = cells["median"] / cells.set_index(keys[:-1]).index.map(base)
    matched = cells.dropna(subset=["ratio"])
    age = matched.groupby(["region", "cohort"]).agg(
        cells=("ratio", "size"), districts=("district", "nunique"),
        transactions=("size", "sum"), ratio=("ratio", "median"))
    size = data.assign(size=pd.cut(data.area, [0, 40, 60, 85, 102, np.inf], labels=False))
    keys = ["region", "district", "quarter", "cohort", "size"]
    return age, size


def area_relationships(data):
    data = data.rename(columns={"size": "size_class"})
    keys = ["region", "district", "quarter", "cohort", "size_class"]
    cells = data.groupby(keys).unit.agg(["count", "median"]).reset_index()
    cells = cells[cells["count"] >= 3]
    base = cells[cells.size_class.eq(2)].set_index(keys[:-1])["median"]
    cells["ratio"] = cells["median"] / cells.set_index(keys[:-1]).index.map(base)
    return cells.dropna(subset=["ratio"]).groupby(["region", "size_class"]).agg(
        cells=("ratio", "size"), districts=("district", "nunique"),
        transactions=("count", "sum"), ratio=("ratio", "median"))


def summarize(errors):
    if not len(errors):
        return dict(n=0, mdape=None, mape=None, bias=None, p90=None, over=None, under=None)
    absolute = errors.abs()
    return dict(n=len(errors), mdape=absolute.median(), mape=absolute.mean(),
                bias=errors.median(), p90=absolute.quantile(.9),
                over=errors.gt(0).mean(), under=errors.lt(0).mean())


def error_table(data, key):
    supported = data.dropna(subset=["prediction"]).copy()
    supported["error"] = 100 * (supported.prediction / supported.actual - 1)
    rows = []
    for method in data.method.unique():
        original = data[data.method.eq(method)]
        group = supported[supported.method.eq(method)]
        for scope in ["full", "common_baseline_pair"]:
            baseline_method = "Geo_admin" if method.startswith("Geo_") else "M0"
            common = set(supported[supported.method.eq(baseline_method)][key])
            sample = group if scope == "full" else group[group[key].isin(common)]
            paired = supported[supported.method.eq(baseline_method) & supported[key].isin(sample[key])]
            for region in ["전국", *sorted(data.region.unique())]:
                selected = sample if region == "전국" else sample[sample.region.eq(region)]
                baseline = paired if region == "전국" else paired[paired.region.eq(region)]
                denominator = len(original) if region == "전국" else original.region.eq(region).sum()
                rows.append(dict(method=method, region=region, scope=scope, total=denominator,
                                 **summarize(selected.error),
                                 paired_baseline_mdape=baseline.error.abs().median() if scope != "full" else None))
    return pd.DataFrame(rows)


def held_out(complex_id):
    return hashlib.sha256(complex_id.encode()).digest()[0] % 5 == 0


def fit_age(data):
    """Matched cell medians plus log-linear age indicators and log(area) with cell fixed effects."""
    data = data.copy()
    data["cell"] = data.district + ":" + data.band.astype(str) + ":" + data.month.astype(str)
    data["log_unit"], data["log_area"] = np.log(data.unit), np.log(data.area)
    median = {}
    hedonic = {}
    for region, local in data.groupby("region"):
        by_age = local.groupby(["cell", "cohort"]).unit.agg(["count", "median"]).reset_index()
        by_age = by_age[by_age["count"] >= 3]
        base = by_age[by_age.cohort.eq(0)].set_index("cell")["median"]
        by_age["ratio"] = by_age["cell"].map(base) / by_age["median"]
        factors = by_age.dropna(subset=["ratio"]).groupby("cohort").ratio.agg(["count", "median"])
        if not set(range(4)) <= set(factors[factors["count"] >= 10].index):
            continue
        median[region] = factors["median"].to_dict()
        features = pd.DataFrame({f"age{i}": local.cohort.eq(i).astype(float) for i in range(1, 6)}, index=local.index)
        features["log_area"], features["log_unit"] = local.log_area, local.log_unit
        centered = features - features.groupby(local.cell).transform("mean")
        x, y = centered.iloc[:, :-1].to_numpy(), centered.log_unit.to_numpy()
        coef, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
        if rank == x.shape[1]:
            hedonic[region] = [float(v) for v in coef]
    return median, hedonic


def fit_time(earlier, reference):
    """Local matched-month diagnostic, pinned to the last training month."""
    columns = ["region", "district", "complex", "area"]
    cells = earlier.groupby(columns + ["month"]).unit.median()
    reference_cells = cells.xs(reference, level="month")
    matched = cells / reference_cells.reindex(cells.index.droplevel("month")).to_numpy()
    ratios = matched.dropna().groupby(["region", "month"]).agg(["size", "median"])
    factors = ratios[ratios["size"] >= 30]["median"].rdiv(1)
    return {region: group.droplevel(0).to_dict() for region, group in factors.groupby(level=0)}


def resale_proxy(frame, end, adjacency):
    # Earlier observations in evaluation complexes are excluded from all fits and comparables.
    frame = frame.dropna(subset=["complex"]).copy()
    split = frame.complex.unique()
    holdout = {c for c in split if held_out(c)}
    before = end - 3
    earlier = frame[~frame.complex.isin(holdout) & frame.month.between(before - 11, before)]
    later = frame[frame.complex.isin(holdout) & (frame.month > before) & (frame.age <= 5)].copy()
    later = later.sort_values("day").drop_duplicates(["complex", "band"], keep="last")
    factors, coefficients = fit_age(earlier)
    time_factors = fit_time(earlier, before)
    by_district = dict(tuple(earlier.groupby(["district", "band"])))
    located = earlier[earlier.x.notna()].copy()
    tree = cKDTree(located[["x", "y"]].to_numpy())
    output = []
    for i, target in enumerate(later.itertuples()):
        local = by_district.get((target.district, target.band), earlier.iloc[:0])
        samples = {method: local[local.age <= age] for method, age in
                   [("M0", 5), ("M1", 10), ("M2a", 15), ("M2b", 20)]}
        samples["M3_median_proxy"] = samples["M2b"]
        samples["M3_hedonic_proxy"] = samples["M2b"]
        samples["time_only_proxy"] = samples["M2b"]
        samples["age_time_proxy"] = samples["M2b"]
        if not np.isnan(target.x):
            point = [target.x, target.y]
            near = located.iloc[tree.query_ball_point(point, 2000)]
            near = near[near.band.eq(target.band) & near.age.le(5)]
            dist = np.hypot(near.x - target.x, near.y - target.y)
            samples["Geo_admin"] = samples["M0"][samples["M0"].x.notna()]
            for radius in (500, 1000, 2000):
                samples[f"Geo_{radius}m"] = near[dist <= radius]
            adjacent = adjacency.get(target.district)
            if adjacent is not None:
                matched = [by_district[d, target.band] for d in adjacent if (d, target.band) in by_district]
                merged = pd.concat(matched) if matched else earlier.iloc[:0]
                samples["Geo_adjacent"] = merged[merged.age.le(5) & merged.x.notna()]
        for method, sample in samples.items():
            price = None
            if len(sample) >= 3 and sample.complex.nunique() >= 3:
                unit = sample.unit
                if method in ("M3_median_proxy", "age_time_proxy"):
                    adjustment = factors.get(target.region)
                    unit = unit * sample.cohort.map(adjustment) if adjustment else pd.Series(dtype=float)
                if method == "M3_hedonic_proxy":
                    coef = coefficients.get(target.region)
                    if coef:
                        adjustment = dict(enumerate([0, *coef[:-1]]))
                        unit = unit * np.exp(-sample.cohort.map(adjustment)
                                             + coef[-1] * np.log(target.area / sample.area))
                    else:
                        unit = pd.Series(dtype=float)
                if method in ("time_only_proxy", "age_time_proxy"):
                    unit = unit * sample.month.map(time_factors.get(target.region, {}))
                if len(unit) and unit.notna().all():
                    price = float(unit.median() * target.area)
            output.append((i, target.complex, method, target.region, target.price, price))
    return pd.DataFrame(output, columns="unit_id complex method region actual prediction".split()), {
        "train_period": [str(before - 11), str(before)],
        "eval_period": [str(before + 1), str(end)],
        "train_trades": len(earlier), "train_complexes": earlier.complex.nunique(),
        "eval_trades": len(later), "eval_complexes": later.complex.nunique(),
        "eval_located": int(later.x.notna().sum()),
        "median_age_factors": factors, "hedonic_log_coefficients": coefficients,
        "matched_month_factors": {region: {str(month): value for month, value in series.items()}
                                  for region, series in time_factors.items()},
    }


def bootstrap_proxy(data):
    values = data.pivot(index=["unit_id", "complex", "actual"], columns="method", values="prediction").reset_index()
    rng = np.random.default_rng(474)
    output = {}
    for method in ("M1", "M2a", "M2b", "M3_median_proxy", "M3_hedonic_proxy",
                   "time_only_proxy", "age_time_proxy"):
        paired = values.dropna(subset=["M0", method])
        deltas = 100 * ((paired[method] / paired.actual - 1).abs() - (paired.M0 / paired.actual - 1).abs())
        clusters = [s.to_numpy() for _, s in deltas.groupby(paired.complex)]
        if len(clusters) < 30:
            continue
        boots = [np.median(np.concatenate([clusters[i] for i in rng.integers(len(clusters), size=len(clusters))]))
                 for _ in range(1000)]
        output[method] = {"complexes": len(clusters), "rows": len(paired),
                          "paired_median_ape_delta": float(deltas.median()),
                          "percentile_95": np.quantile(boots, [.025, .975]).tolist()}
    return output


def write_diagnostics(frame, end, labels, output, adjacency):
    age, size_input = paired_relationships(frame)
    sizes = area_relationships(size_input)
    age.to_csv(output / "age_relationship.csv")
    sizes.to_csv(output / "area_relationship.csv")
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.5), layout="constrained")
    for region, local in age.reset_index().groupby("region"):
        chart_region = {"서울": "Seoul", "경기": "Gyeonggi", "인천": "Incheon",
                        "기타 광역시": "Other metros", "비광역권": "Non-metro"}[region]
        axes[0].plot(local.cohort, local.ratio, "o-", label=chart_region)
        s = sizes.reset_index().query("region == @region")
        axes[1].plot(s.size_class, s.ratio, "o-")
    axes[0].set(xticks=range(6), xticklabels=["0–5", "6–10", "11–15", "16–20", "21–30", "31+"], xlabel="Age (years)")
    axes[1].set(xticks=range(5), xticklabels=["≤40", "40–60", "60–85", "85–102", ">102"], xlabel="Exclusive area (m²)")
    for ax in axes:
        ax.axhline(1, color="black", linewidth=.6)
        ax.set_ylabel("Median of matched unit-price ratios")
    axes[0].legend(fontsize=7)
    fig.savefig(output / "relationships.png", dpi=150)
    complete = labels.assign(unit_id=lambda x: x.project + ":" + x.house,
                             prediction=lambda x: x.prediction.where(x.months.eq(x.required_months) | x.method.eq("M6")))
    error_table(complete, "unit_id").to_csv(output / "notice_errors_retrospective.csv", index=False)
    ratio = complete.dropna(subset=["prediction"]).assign(
        ratio=lambda x: x.actual / x.prediction, area_class=lambda x: pd.cut(x.area.astype(float), [0, 60, 85, 102, np.inf]),
        period=lambda x: x.notice.str[:4])
    ratio.groupby(["project", "region", "method", "period", "area_class"], observed=True).agg(
        n=("ratio", "size"), median_ratio=("ratio", "median"), min_ratio=("ratio", "min"),
        max_ratio=("ratio", "max"), min_complexes=("complexes", "min"),
        max_complexes=("complexes", "max")).to_csv(output / "notice_ratios_retrospective.csv")
    complete.assign(eligible=lambda x: x.prediction.notna()).groupby(
        ["project", "region", "notice", "method"]).agg(
            types=("house", "size"), months=("months", "min"),
            requested=("required_months", "min"), eligible=("eligible", "sum")).to_csv(output / "notice_support.csv")
    proxy, metadata = resale_proxy(frame, end, adjacency)
    error_table(proxy, "unit_id").to_csv(output / "resale_proxy_errors.csv", index=False)
    metadata["bootstrap_proxy"] = bootstrap_proxy(proxy)
    (output / "resale_proxy_design.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
