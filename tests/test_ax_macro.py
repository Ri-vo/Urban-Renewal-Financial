"""Focused ECOS producer and report boundary tests; no external API or database writes."""
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal

from services.review_ui import macro_evidence
from services.review_ui.atlas_parcels import InventoryUnavailable


def row(indicator, day, rate, revision=1):
    codes = {'bok_base_rate': ('722Y001', '0101000'), 'cd_91_day': ('817Y002', '010502000')}
    return (indicator, date.fromisoformat(day), Decimal(rate), revision, *codes[indicator],
            datetime(2026, 12, 12, tzinfo=timezone.utc), 'snapshot-' + str(revision),
            'ecos:' + indicator, 'sha', 'https://ecos.bok.or.kr/api/')


def connect_rows(rows, calls):
    @contextmanager
    def connect():
        class DB:
            def execute(self, sql, params):
                calls.append((sql, params))
                return self

            def fetchall(self):
                return rows
        yield DB()
    return connect


def test_macro_dates_revisions_and_percentage_points(monkeypatch):
    monkeypatch.setattr(macro_evidence, 'database_mode', lambda: True)
    calls = []
    rows = [row('bok_base_rate', '2026-09-11', '2.50'),
            row('bok_base_rate', '2026-11-11', '2.75'),
            row('bok_base_rate', '2026-12-10', '2.75', 2),
            row('cd_91_day', '2026-09-11', '2.80'),
            row('cd_91_day', '2026-11-11', '2.90'),
            row('cd_91_day', '2026-12-11', '3.05')]
    result = macro_evidence.query(as_of=date(2026, 12, 12), connect=connect_rows(rows, calls))
    assert len(calls) == 1
    sql, params = calls[0]
    assert 'DISTINCT ON (o.indicator_id, o.observation_date)' in sql
    assert 'o.revision DESC' in sql
    assert params == (date(2025, 12, 12), date(2026, 12, 12))
    assert result['status'] == 'available' and not result['applied_to_finance']
    base, cd = result['observations']
    assert base['revision'] == 2 and base['age_days'] == 2
    assert base['snapshot_id'] == 'snapshot-2'
    assert base['change_3m_pp'] == '0.25'
    assert cd['change_1m_pp'] == '0.15'
    assert cd['comparison_1m']['observation_date'] == '2026-11-11'
    assert len(result['series'][0]['observations']) == 3


def test_macro_partial_empty_and_failed(monkeypatch):
    monkeypatch.setattr(macro_evidence, 'database_mode', lambda: True)
    kwargs = dict(as_of=date(2026, 12, 12))
    partial = macro_evidence.query(**kwargs, connect=connect_rows([
        row('bok_base_rate', '2026-12-10', '2.50')], []))
    assert partial['status'] == 'partial'
    assert partial['observations'][0]['change_1m_pp'] is None
    assert partial['observations'][1]['rate_percent'] is None
    empty = macro_evidence.query(**kwargs, connect=connect_rows([], []))
    assert empty['reason'] == 'macro_observations_unavailable'

    @contextmanager
    def broken():
        raise InventoryUnavailable('source_geo_unavailable')
        yield

    failed = macro_evidence.query(**kwargs, connect=broken)
    assert failed['reason'] == 'macro_retrieval_failed'
    assert failed['observations'] == []
    monkeypatch.setattr(macro_evidence, 'database_mode', lambda: False)
    assert macro_evidence.query(**kwargs, connect=broken)['reason'] == 'macro_database_mode_unavailable'


def test_month_end_cutoffs():
    assert macro_evidence.months_before(date(2024, 3, 31), 1) == date(2024, 2, 29)
    assert macro_evidence.months_before(date(2026, 3, 31), 1) == date(2026, 2, 28)



def test_stale_observation_does_not_fabricate_recent_change(monkeypatch):
    monkeypatch.setattr(macro_evidence, 'database_mode', lambda: True)
    result = macro_evidence.query(as_of=date(2026, 12, 12), connect=connect_rows([
        row('bok_base_rate', '2026-08-10', '2.50'),
        row('cd_91_day', '2026-08-10', '2.75')], []))
    assert result['status'] == 'partial'
    assert all(item['change_1m_pp'] is None and item['change_3m_pp'] is None
               for item in result['observations'])
