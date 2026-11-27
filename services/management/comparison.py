"""Monthly comparison of explicitly scoped management records."""
from datetime import date
import re


def valid_basis(basis):
    return (
        isinstance(basis, dict)
        and basis.keys() == {'scope_id', 'unit', 'source_version', 'snapshot_id'}
        and all(isinstance(value, str) and value.strip() for value in basis.values())
        and basis['unit'] == 'KRW'
    )


def valid_amount(value):
    return type(value) is int and abs(value) < 2**53


def valid_month(value):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}', value):
        return False
    try:
        date.fromisoformat(value + '-01')
    except ValueError:
        return False
    return True


def ledger_index(snapshot):
    rows = snapshot.get('monthly_ledger', [])
    if not isinstance(rows, list):
        raise ValueError('invalid_monthly_ledger')
    index = {}
    for row in rows:
        if (
            not isinstance(row, dict)
            or row.keys() != {'month', 'account', 'value', 'comparison_basis'}
            or not valid_month(row['month'])
            or not isinstance(row['account'], str)
            or not row['account'].strip()
            or not valid_amount(row['value'])
            or not valid_basis(row['comparison_basis'])
        ):
            raise ValueError('invalid_monthly_ledger')
        key = row['month'], row['account']
        if key in index:
            raise ValueError('invalid_monthly_ledger')
        index[key] = row
    return index


def cell(status, value=None, reason=None, basis=None):
    result = dict(status=status, value=value, reason=reason)
    if basis is not None:
        result['comparison_basis'] = basis
    return result


def planned_cell(row, name, invalid_ledger):
    if invalid_ledger:
        return cell('unsupported', reason=name + '_legacy_ledger_invalid')
    if row is None:
        return cell('missing', reason=name + '_not_entered')
    return cell('confirmed', row['value'], basis=row['comparison_basis'])


def actual_cell(entry, basis):
    if entry is None or entry['status'] == 'missing':
        return cell('missing', reason='actual_not_entered', basis=basis)
    if entry['status'] == 'unsupported':
        return cell('unsupported', reason='actual_unsupported', basis=basis)
    return cell('confirmed', entry['value'], basis=basis)


def difference(baseline, other, source, matching_version):
    for operand in (baseline, other):
        if operand['status'] != 'confirmed':
            return cell(operand['status'], reason=operand['reason'])
    basis = baseline.get('comparison_basis')
    other_basis = other.get('comparison_basis')
    if basis is None or other_basis is None:
        return cell('not_calculated', reason='comparison_basis_missing')
    if not matching_version:
        return cell('not_calculated', reason='baseline_version_mismatch')
    if basis != other_basis or any(
        basis[key] != source.get(key) for key in ('source_version', 'snapshot_id')
    ):
        return cell('not_calculated', reason='comparison_basis_mismatch')
    amount = other['value'] - baseline['value']
    if not valid_amount(amount):
        return cell('unsupported', reason='amount_out_of_range')
    return cell('confirmed', amount, basis=basis)


def monthly_comparison(project):
    ledgers = {}
    invalid_ledgers = []
    for name, snapshot in (('baseline', project['baselines'][-1]['snapshot']), ('forecast', project['forecast'])):
        try:
            ledgers[name] = ledger_index(snapshot)
        except ValueError:
            # Older snapshots accepted arbitrary keys without a ledger schema.
            ledgers[name] = {}
            invalid_ledgers.append(name)
    baseline, forecast = ledgers['baseline'], ledgers['forecast']
    actuals = project['actuals']
    actual_basis = project.get('actual_comparison', {})
    keys = {(month, account) for month, item in actuals.items() for account in item['values']}
    baseline_version = project['baseline_version']
    source = project['registration']['source_snapshot']
    rows = []
    for month, account in sorted(keys | baseline.keys() | forecast.keys()):
        recorded = actuals.get(month, {})
        metadata = actual_basis.get(month, {})
        planned = planned_cell(baseline.get((month, account)), 'baseline', 'baseline' in invalid_ledgers)
        expected = planned_cell(forecast.get((month, account)), 'forecast', 'forecast' in invalid_ledgers)
        actual = actual_cell(recorded.get('values', {}).get(account), metadata.get('basis', {}).get(account))
        actual['evidence'] = recorded.get('evidence')
        rows.append(dict(
            month=month, account=account, unit='KRW', baseline=planned, actual=actual, forecast=expected,
            delta=dict(
                actual_minus_baseline=difference(
                    planned, actual, source, metadata.get('baseline_version') == baseline_version,
                ),
                forecast_minus_baseline=difference(
                    planned, expected, source, project.get('forecast_baseline_version', 1) == baseline_version,
                ),
            ),
        ))
    return dict(
        project_id=project['id'], baseline_version=baseline_version,
        forecast_version=project['forecast_version'], rows=rows,
    )
