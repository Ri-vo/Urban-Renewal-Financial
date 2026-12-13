"""Read-only nationwide ECOS rate evidence, independent of project identity."""
from calendar import monthrange
from datetime import datetime, timedelta, timezone

from .atlas_parcels import InventoryUnavailable
from .source_geo_postgres import connection, database_mode

INDICATORS = {
    'bok_base_rate': '한국은행 기준금리',
    'cd_91_day': 'CD 91일 금리',
}
NOTE = ('전국 참고금리이며 사업별 PF 약정금리가 아닙니다. 실제 조달금리는 '
        '시공사 신용등급·신용보강 조건·사업 단계 및 금융약정에 따라 달라질 수 있습니다.')
SQL = """
SELECT DISTINCT ON (o.indicator_id, o.observation_date)
       o.indicator_id, o.observation_date, o.rate_percent, o.revision,
       o.statistics_code, o.item_code, o.retrieved_at, o.snapshot_id,
       s.source_id, s.sha256, s.metadata->>'source_url'
FROM macro.interest_rate_observations o
JOIN evidence.source_snapshots s USING (snapshot_id)
WHERE o.indicator_id IN ('bok_base_rate', 'cd_91_day')
  AND o.observation_date BETWEEN %s AND %s
ORDER BY o.indicator_id, o.observation_date, o.revision DESC
"""


def months_before(day, months):
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    month += 1
    return day.replace(year=year, month=month, day=min(day.day, monthrange(year, month)[1]))


def query(*, as_of=None, connect=None):
    """Current retained revisions of actual observation days; not a historical vintage."""
    as_of = as_of or datetime.now(timezone(timedelta(hours=9))).date()
    start = months_before(as_of, 12)
    result = dict(status='unavailable', reason=None, scope='national_reference_only',
                  applied_to_finance=False, unit='annual_percent',
                  reference_date=as_of.isoformat(), period_start=start.isoformat(),
                  revision_policy='latest_retained_per_observation_date',
                  observations=[], series=[], limitations=[NOTE])
    try:
        if not database_mode():
            result['reason'] = 'macro_database_mode_unavailable'
            return result
        with (connect or connection)() as db:
            rows = db.execute(SQL, (start, as_of)).fetchall()
    except InventoryUnavailable:
        result['reason'] = 'macro_retrieval_failed'
        return result

    grouped = {key: [] for key in INDICATORS}
    for indicator, day, rate, revision, stat, item, retrieved, snapshot, source, sha, url in rows:
        grouped[indicator].append((day, rate, dict(
            observation_date=day.isoformat(), rate_percent=str(rate), revision=revision,
            statistics_code=stat, item_code=item, retrieved_at=retrieved.isoformat(),
            snapshot_id=snapshot, source_id=source, sha256=sha, source_url=url)))

    for indicator, label in INDICATORS.items():
        values = grouped[indicator]
        if not values:
            result['observations'].append(dict(indicator_id=indicator, label=label,
                status='unavailable', reason='macro_observations_unavailable',
                rate_percent=None, observation_date=None, unit='annual_percent',
                change_1m_pp=None, change_3m_pp=None))
            continue
        latest_day, latest_rate, latest = values[-1]
        row = dict(latest, indicator_id=indicator, label=label, status='reference_only',
                   unit='annual_percent', age_days=(as_of-latest_day).days,
                   first_observation_date=values[0][0].isoformat(), observation_count=len(values))
        for months in (1, 3):
            cutoff = months_before(as_of, months)
            # A stale latest observation cannot establish a change over this interval.
            prior = (next((value for value in reversed(values) if value[0] <= cutoff), None)
                     if latest_day > cutoff else None)
            row[f'change_{months}m_pp'] = str(latest_rate-prior[1]) if prior else None
            row[f'comparison_{months}m'] = prior[2] if prior else None
        result['observations'].append(row)
        result['series'].append(dict(indicator_id=indicator, label=label,
                                     observations=[value[2] for value in values]))
    count = len(result['series'])
    if not count:
        result['reason'] = 'macro_observations_unavailable'
    elif count < len(INDICATORS):
        result.update(status='partial', reason='macro_indicators_incomplete')
    elif any(row['change_1m_pp'] is None or row['change_3m_pp'] is None
             for row in result['observations']):
        result.update(status='partial', reason='macro_history_incomplete')
    else:
        result['status'] = 'available'
    return result
