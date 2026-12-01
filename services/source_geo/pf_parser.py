"""Production adapter for the frozen R10-A table parser."""
import importlib.util
import re
import sys
from datetime import date
from functools import lru_cache
from pathlib import Path

from services.review_ui.opendart import DartError, MAX_BYTES

ROOT = Path(__file__).resolve().parents[2] / 'experiments'
AMOUNTS = {
    'loan_balance_begin': 'outstanding_opening',
    'loan_balance_prior': 'outstanding_prior',
    'completion_guarantee_limit': 'completion_guarantee_limit',
    'early_redemption_amount_begin': 'early_redemption_opening',
    'early_redemption_amount': 'early_redemption_amount',
    'loan_balance': 'outstanding_amount',
    'outstanding_current': 'outstanding_amount',
    'outstanding_prior': 'outstanding_prior',
    'commitment_amount': 'commitment_amount',
    'guarantee_limit': 'guarantee_limit',
    'guaranteed_amount': 'guaranteed_amount',
    'completion_amount': 'completion_guarantee_amount',
    'executed_amount': 'executed_amount',
}


@lru_cache(maxsize=1)
def parser():
    folder = ROOT / 'r10-a'
    sys.path.insert(0, str(folder))
    try:
        import a_grid
        spec = importlib.util.spec_from_file_location('_production_pf_v3', folder / 'a_parse_v3.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(folder))
    # Disable the named research-case exclusion in the private module instance.
    module._r12_hit = lambda *values: False
    return a_grid, module


def date_value(text):
    if not isinstance(text, str):
        return None
    match = re.fullmatch(r'(\d{2}|\d{4})[./-](\d{1,2})[./-](\d{1,2})', text.strip())
    if match:
        year, month, day = map(int, match.groups())
        try:
            return date(year + (2000 if year < 100 else 0), month, day).isoformat()
        except ValueError:
            pass
    return None


def parse_member(raw, member, meta):
    if len(raw) > MAX_BYTES:
        raise DartError('response_too_large')
    for encoding in ('utf-8-sig', 'euc-kr', 'cp949'):
        try:
            markup = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError('undecodable_pf_document')
    grid, implementation = parser()
    result = implementation.parse_document(
        grid.parse(markup), as_of=meta.get('as_of_date'),
        families=implementation.families_for(meta.get('report_nm')),
    )
    for record in result['records']:
        values = record['values']
        unit = record.get('unit')
        accepted = record['auto_use']
        borrower_table = record['family'] != 'A_guarantor_pf'
        identity = {
            'borrower': meta.get('corp_name') if borrower_table else values.get('borrower'),
            'borrower_corp_code': meta.get('corp_code') if borrower_table else None,
            'lender': values.get('lender') or values.get('creditor'),
            'tranche': values.get('tranche'),
            'loan_type': values.get('kind') or values.get('loan_type') or values.get('pf_kind'),
            'project_id': meta.get('official_project_id'),
            'execution_date': date_value(re.split(r'[~～∼]', values.get('loan_period') or '')[0].strip())
                if re.search(r'[~～∼]', values.get('loan_period') or '') else None,
            'filer': meta.get('corp_name'),
        }
        for source_field, value in values.items():
            if source_field in AMOUNTS:
                field = AMOUNTS[source_field]
                label = record.get('header_text', {}).get(source_field) or ''
                if source_field == 'loan_balance' and '실행금액' in label:
                    field = 'executed_amount'
                amount = value if isinstance(value, int) else None
                if amount is None and source_field.startswith('early_redemption') and isinstance(value, str):
                    try:
                        amount = implementation.parse_int(value)
                    except ValueError:
                        pass
                normalized = implementation.amount_krw(amount, unit)
                output_unit = 'KRW'
            elif source_field in ('loan_maturity', 'abs_maturity'):
                field = 'loan_maturity' if source_field == 'loan_maturity' else 'securities_maturity'
                if source_field == 'abs_maturity' and record.get('maturity_semantics'):
                    field = 'unspecified_maturity'
                normalized = date_value(value)
                output_unit = None
            else:
                field, normalized = source_field, value
                output_unit = 'percent' if field == 'interest_rate' else None
            line = record.get('field_lines', {}).get(source_field) or record.get('line')
            yield {
                **identity, 'field': field, 'value': normalized if accepted else None,
                'original_value': record.get('fields', {}).get(source_field, value), 'original_unit': unit if source_field in AMOUNTS else None,
                'unit': output_unit, 'source_location': f"{member}#L{line}:C{record.get('column') or ''}",
                'record_line': record.get('line'), 'table': record.get('table'),
                'column': record.get('column'), 'parser_version': implementation.PARSER_VERSION + '+production.1',
                'period': record.get('period', 'current'),
                'as_of_date': meta.get('as_of_date') if record.get('period', 'current') == 'current' else None,
                'verification_status': 'parser_auto_unverified' if accepted else 'blocked_fail_closed',
                'evidence_status': 'observed' if accepted and normalized is not None else 'unavailable',
                'reasons': record.get('block') or ([] if normalized is not None else ['missing_or_unparseable']),
                'field_semantics': record.get('maturity_semantics') if 'maturity' in field else None,
            }
    for issue in result['unparsed']:
        yield {
            'field': 'parse_issue', 'value': None, 'source_location': f"{member}#L{issue.get('line')}",
            'table': issue.get('table'), 'parser_version': implementation.PARSER_VERSION + '+production.1',
            'verification_status': 'blocked_fail_closed', 'evidence_status': 'unavailable',
            'reasons': [issue['reason']],
        }
