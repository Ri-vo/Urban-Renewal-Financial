"""Pure P35 condition evaluation over a validated DEV1 calculation result.

This module does not validate a session binding or make a credit decision. Callers
must obtain the result from the server-owned, current X1 baseline before use.
"""
import re


METRICS = {
    'project_profit': dict(unit='KRW', scope='project', period='modeled_horizon',
                           source='economics.project_profit', p33=True,
                           definition='Declared-scope revenue less costs, interest and fees'),
    'closing_cash': dict(unit='KRW', scope='project', period='end_of_horizon',
                         source='closing_cash', p33=True,
                         definition='Cash balance at the end of the modeled horizon'),
    'maximum_cash_deficit': dict(unit='KRW', scope='project', period='modeled_horizon',
                                 source='maximum_cash_deficit', p33=True,
                                 definition='Largest monthly unfunded cash shortfall'),
    'closing_debt': dict(unit='KRW', scope='project', period='end_of_horizon',
                         source='closing_debt', p33=False,
                         definition='Outstanding loan principal at the end of the modeled horizon'),
    'duration': dict(unit='month', scope='project', period='modeled_horizon',
                     source='periods', p33=False,
                     definition='Number of modeled monthly periods'),
}
_INTEGER = re.compile(r'-?(?:0|[1-9][0-9]{0,15})\Z')


def _number(value):
    if not isinstance(value, str) or not _INTEGER.fullmatch(value):
        raise ValueError('invalid_threshold')
    return int(value)


def evaluate(result, conditions):
    """Evaluate conditions with integer arithmetic, returning no aggregate verdict.

    Each condition has id, metric, unit, scope, required and one or both of
    lower/upper. Each bound is {value: integer string, inclusive: bool}.
    Invalid or unsupported inputs are unknown, never met.
    """
    if not isinstance(conditions, list) or len(conditions) > 100:
        raise ValueError('invalid_conditions')
    return [_condition(result, item) for item in conditions]


def _condition(result, item):
    if not isinstance(item, dict):
        return dict(status='unknown', reason='invalid_condition')
    answer = dict(id=item.get('id'), metric=item.get('metric'), required=item.get('required'),
                  scope=item.get('scope'), applicable=item.get('applicable', True),
                  unit=item.get('unit'), actual=None, lower=item.get('lower'),
                  upper=item.get('upper'), gaps=None, status='unknown', reason=None)
    spec = METRICS.get(item.get('metric')) if isinstance(item.get('metric'), str) else None
    if spec is None:
        answer['reason'] = 'unsupported_metric'
        return answer
    answer['evidence'] = dict(spec, status='scenario_only')
    if item.get('scope') != spec['scope'] or item.get('unit') != spec['unit']:
        answer['reason'] = 'incompatible_scope_or_unit'
        return answer
    if (type(item.get('required')) is not bool or type(item.get('applicable', True)) is not bool
            or set(item) - {'id', 'metric', 'unit', 'scope', 'required', 'applicable', 'lower', 'upper'}):
        answer['reason'] = 'invalid_condition'
        return answer
    bounds = {}
    try:
        for side in ('lower', 'upper'):
            if side in item:
                bound = item[side]
                if not isinstance(bound, dict) or set(bound) != {'value', 'inclusive'} or type(bound['inclusive']) is not bool:
                    raise ValueError('invalid_bound')
                bounds[side] = (_number(bound['value']), bound['inclusive'])
        if not bounds or ('lower' in bounds and 'upper' in bounds and bounds['lower'][0] > bounds['upper'][0]):
            raise ValueError('invalid_bounds')
    except (KeyError, ValueError):
        answer['reason'] = 'invalid_bounds'
        return answer
    if item.get('applicable', True) is False:
        answer.update(status='not_applicable', reason='user_marked_not_applicable')
        return answer
    if not isinstance(result, dict) or result.get('status') != 'calculated':
        answer['reason'] = 'run_unavailable'
        return answer
    if result.get('currency') != 'KRW' or result.get('period_unit') != 'month':
        answer['reason'] = 'incompatible_run'
        return answer
    name = item['metric']
    if name == 'project_profit':
        economics = result.get('economics')
        value = economics.get('project_profit') if isinstance(economics, dict) and economics.get('scope') == 'declared_complete' else None
    elif name == 'duration':
        periods = result.get('periods')
        value = len(periods) if isinstance(periods, list) and periods else None
    else:
        value = result.get(name)
    if type(value) is not int:
        answer['reason'] = 'metric_unavailable'
        return answer
    answer['actual'] = str(value)
    answer['gaps'] = {side: str(value - bound[0]) for side, bound in bounds.items()}
    met = all((value >= threshold if inclusive else value > threshold) if side == 'lower'
              else (value <= threshold if inclusive else value < threshold)
              for side, (threshold, inclusive) in bounds.items())
    answer.update(status='met' if met else 'not_met', reason='condition_met' if met else 'condition_not_met')
    return answer
