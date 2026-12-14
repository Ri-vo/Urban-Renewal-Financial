"""Matched prices and fixed-effects estimates for the Phase 2 replay."""
import numpy as np
import pandas as pd


AGE_LABELS = ("0–5", "6–10", "11–15", "16–20", "21–30", "31+")
MARKETS = ("서울", "경기·인천", "기타 광역시", "비광역권")
SIZE_BOUNDS = [0, 60, 85, 102, np.inf]


def attach_controls(frame):
    frame["market"] = frame.region.replace({"경기": "경기·인천", "인천": "경기·인천"})
    floor = pd.to_numeric(frame.floor, errors="coerce")
    floor = floor.where(floor.between(-4, 123) & floor.mod(1).eq(0))
    frame["floor_group"] = pd.cut(floor, [-5, 0, 5, 10, 20, 123], labels=False)
    frame["size"] = pd.cut(frame.area, SIZE_BOUNDS, labels=False)
    frame["log_unit"] = np.log(frame.unit)
    frame["log_area"] = np.log(frame.area / 84)
    return frame


def cluster_median(groups, rng, reps=600):
    if len(groups) < 5:
        return np.nan, np.nan
    draws = [np.median(np.concatenate([groups[i] for i in rng.integers(len(groups), size=len(groups))]))
             for _ in range(reps)]
    return np.quantile(draws, [.025, .975])


def matched(frame, axis, base, controls, rng=None):
    """Require two independent complexes on each side of each same-cell comparison."""
    data = frame.dropna(subset=[axis, *controls])
    key = [*controls, axis]
    unit = data.groupby([*key, "complex"], observed=True).unit.median().reset_index()
    cell = unit.groupby(key, observed=True).unit.agg(balanced="median", complexes="size")
    cell["trade"] = data.groupby(key, observed=True).unit.median()
    cell["trades"] = data.groupby(key, observed=True).size()
    cell = cell[cell.complexes >= 2].reset_index()
    ref = cell[cell[axis].eq(base)].set_index(controls)
    output = []
    for cohort, rows in cell.groupby(axis):
        paired = rows.merge(ref.drop(columns=axis), on=controls, suffixes=("", "_ref"))
        if paired.empty:
            continue
        ratio = paired.balanced / paired.balanced_ref
        trx_ratio = paired.trade / paired.trade_ref
        pairs = paired[controls].drop_duplicates()
        actual = unit[unit[axis].eq(cohort)].merge(pairs, on=controls)
        reference = unit[unit[axis].eq(base)].merge(pairs, on=controls)
        lo, hi = (cluster_median([s.to_numpy() for _, s in ratio.groupby(paired.district)], rng)
                  if rng is not None else (np.nan, np.nan))
        output.append(dict(cohort=int(cohort), cells=len(ratio), districts=paired.district.nunique(),
                           trades=int(paired.trades.sum()), complexes=actual.complex.nunique(),
                           reference_trades=int(paired.trades_ref.sum()), reference_complexes=reference.complex.nunique(),
                           matched_ratio=ratio.median(), trx_weighted_in_cell=trx_ratio.median(),
                           q25=ratio.quantile(.25), q75=ratio.quantile(.75),
                           raw_ratio=data.loc[data[axis].eq(cohort), "unit"].median() /
                           data.loc[data[axis].eq(base), "unit"].median(),
                           k=1/ratio.median(), k_lo=1/hi, k_hi=1/lo))
    return output


def design(data, spec):
    if spec == "categorical":
        x = {f"age_{i}": data.cohort.eq(i).astype(float) for i in range(1, 6)}
    else:
        x = {"age": data.age / 10}
        if spec == "quadratic":
            x["age_squared"] = x["age"] ** 2
    x.update(log_area=data.log_area, log_area_squared=data.log_area**2)
    x.update({f"floor_{i}": data.floor_group.eq(i).astype(float) for i in (0, 2, 3, 4)})
    return pd.DataFrame(x, index=data.index)


def fit_hedonic(frame, spec):
    """Within district×month OLS, clustered by transaction complex."""
    data = frame.dropna(subset=["floor_group"])
    model = design(data, spec).assign(y=data.log_unit)
    cell = [data.district, data.month]
    within = model - model.groupby(cell).transform("mean")
    x, y = within.iloc[:, :-1].to_numpy(), within.y.to_numpy()
    coef, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
    if rank != x.shape[1]:
        return None
    errors = y - x @ coef
    bread = np.linalg.inv(x.T @ x)
    scores = pd.DataFrame(x * errors[:, None], index=data.index).groupby(data.complex).sum().to_numpy()
    g = len(scores)
    vcov = (g / (g - 1)) * bread @ (scores.T @ scores) @ bread
    return dict(coefficients=dict(zip(model.columns[:-1], coef, strict=True)),
                se=dict(zip(model.columns[:-1], np.sqrt(np.maximum(np.diag(vcov), 0)), strict=True)),
                n=len(data), complexes=g, districts=data.district.nunique(), fixed_effects=data.groupby(cell).ngroups,
                within_rmse=float(np.sqrt(np.mean(errors**2))))


def fit_matches(frame, rng=None):
    return matched(frame, "cohort", 0, ["district", "month", "band", "floor_group"], rng)


def fit_regional(frame, rng):
    coefficients, rows = {}, []
    for market, sample in [("전국", frame), *frame.groupby("market")]:
        coefficients[market] = {}
        for result in fit_matches(sample, rng):
            supported = result["complexes"] >= 30 and result["cells"] >= 20 and result["districts"] >= 5
            record = dict(result) if supported else dict(result, k=np.nan, k_lo=np.nan, k_hi=np.nan)
            rows.append(dict(region=market, supported=supported, age=AGE_LABELS[result["cohort"]], **record))
            if supported:
                coefficients[market][result["cohort"]] = float(result["k"])
    return coefficients, pd.DataFrame(rows)


def fit_time(frame, reference):
    """Calendar adjustment from matched complex×exact-area median resales, across observed months."""
    keys = ["market", "district", "complex", "area"]
    prices = frame.groupby([*keys, "month"]).unit.median()
    if reference not in prices.index.get_level_values("month"):
        return {}
    anchor = prices.xs(reference, level="month")
    ratio = anchor.reindex(prices.index.droplevel("month")).to_numpy() / prices
    rows = ratio.dropna().rename("k").reset_index()
    rows = rows.groupby(["market", "month", "complex"]).k.median().reset_index()
    summary = rows.groupby(["market", "month"]).k.agg(["median", "size"]).reset_index()
    return summary
