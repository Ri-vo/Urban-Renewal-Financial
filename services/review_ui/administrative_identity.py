"""Provider population and independently evidenced administrative relationships."""
from decimal import Decimal, localcontext
from services.review_ui.buildinghub_history import _complete_rows, _scope
from services.screening_adapter.ratio_evidence import quantity

PARENTS = {'housing_building': 'mgmHsrgstPk', 'permit_building': 'mgmPmsrgstPk'}
METRICS = ('archArea', 'totArea', 'vlRatEstmTotArea')


def area_totals(rows):
    totals = {}
    for metric in METRICS:
        values = [quantity(row['values'].get(metric)) for row in rows]
        with localcontext() as ctx:
            ctx.prec = 50
            totals[metric] = None if None in values else format(sum(values, Decimal(0)), 'f')
    return totals


def population(pages, operation, parent_id):
    """A complete query establishes a provider result, not an official project."""
    result = dict(state='unresolved', reason='incomplete_or_invalid_pages', parent_id=parent_id,
                  operation=operation, building_ids=None, totals=None, parcels=None, provenance=[])
    if operation not in PARENTS or not parent_id or not pages:
        return result
    try:
        scope = _scope(pages[0])
        if scope[0] != operation:
            return result
        rows = _complete_rows(pages, scope)
        if rows is None:
            return result
        selected = [r for r in rows.values() if r['identifiers'].get(PARENTS[operation]) == parent_id]
        if not selected:
            return dict(result, reason='parent_not_found')
        if any(r['identifiers'].get('mgmDongOulnPk') != r['record_id'] for r in selected):
            return dict(result, state='conflicting', reason='building_identity_conflict')
        return dict(result, state='partially_verified', reason='provider_query_only',
                    building_ids=sorted(r['record_id'] for r in selected), totals=area_totals(selected),
                    parcels=sorted({r['pnu'] for r in selected}),
                    provenance=[{k: p.get(k) for k in ('endpoint', 'params', 'retrieved_at',
                                'response_sha256', 'pagination')} for p in pages])
    except (KeyError, TypeError, ValueError, ArithmeticError):
        return result


def resolve(project_id, parent_id, notice_id, links):
    """Only explicit reviewed authority edges establish cross-provider links."""
    # Legacy callers cannot confer authority with a boolean. New verified
    # relationships come from the evidence graph, not this compatibility API.
    return dict(project_id=project_id, parent_id=parent_id, notice_id=notice_id,
                project_identity='unresolved', scope='unresolved', approval_version='unresolved',
                controlling_version='unresolved', evidence=[],
                required=['authority project-to-management-ID link', 'complete official building population',
                          'authority approval-version correspondence', 'effective-date evidence'])


def reconcile(pop, relation, metric, notice_value, notice_source):
    """Exact numeric comparison retains independent scope and version states."""
    result = dict(metric=metric, source_a=pop.get('provenance'), source_b=notice_source,
                  management_id=pop.get('parent_id'), building_population=pop.get('building_ids'),
                  scope=relation['scope'], approval_version=relation['approval_version'],
                  legal_applicability='unresolved', difference=None, numeric='unresolved',
                  eligibility='unresolved')
    if metric not in METRICS or not notice_source:
        return result
    a = quantity((pop.get('totals') or {}).get(metric))
    b = quantity(notice_value)
    if a is None or b is None:
        return result
    with localcontext() as ctx:
        ctx.prec = 50
        delta = a - b
    verified = relation['scope'] == relation['approval_version'] == 'verified'
    return dict(result, value_a=str(a), value_b=str(b), difference=format(delta, 'f'),
                numeric='agreement' if delta == 0 else 'discrepancy',
                eligibility='verified_scope_version' if verified else 'provisional')
