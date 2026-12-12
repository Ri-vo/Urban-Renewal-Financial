"""Bounded P33 operations over the current server-owned X1 run."""
from copy import deepcopy
from fractions import Fraction
import re
from threading import BoundedSemaphore, Event
from time import monotonic

from domain.finance import p33_underwriting as engine
from services.data_adapter.service import digest
from .finance_input import model_request
from .pipeline import Pipeline
from .project_schedule import general_sale_weights
from .sessions import SessionError

BOOL_METRICS = {'no_modeled_cash_shortfall'}


def integer(value):
    if not isinstance(value, str) or not re.fullmatch(r'-?(0|[1-9][0-9]{0,15})', value):
        raise SessionError('p33_invalid_integer')
    return int(value)


def target(item):
    if not isinstance(item, dict) or set(item) != {'metric', 'op', 'value'}:
        raise SessionError('p33_invalid_target')
    name, op, value = (item[k] for k in ('metric', 'op', 'value'))
    if not isinstance(name, str) or name not in engine.METRICS or op not in ('>=', '<='):
        raise SessionError('p33_invalid_target')
    if name in BOOL_METRICS:
        if type(value) is not bool:
            raise SessionError('p33_boolean_required')
        return name, op, value
    if name in engine.RATIO_METRICS:
        if not isinstance(value, dict) or set(value) != {'numerator', 'denominator'}:
            raise SessionError('p33_ratio_required')
        denominator = integer(value['denominator'])
        if denominator <= 0:
            raise SessionError('p33_ratio_required')
        return name, op, Fraction(integer(value['numerator']), denominator)
    return name, op, integer(value)


def exact(value):
    if isinstance(value, Fraction):
        return dict(numerator=str(value.numerator), denominator=str(value.denominator))
    return str(value) if type(value) is int else value


def model_for(view):
    request = view['request']
    model = dict(version=engine.VERSION, request=model_request(request),
                 construction_total=deepcopy(request.get('p33_construction_total')))
    if (weights := general_sale_weights(request)) is not None:
        model['general_sale_weights'] = weights
    return model



def candidate_request(model, baseline_request):
    request = deepcopy(model['request'])
    for key in ('semantic_scope', 'project_schedule'):
        if key in baseline_request:
            request[key] = deepcopy(baseline_request[key])
    if model['construction_total'] is not None:
        request['p33_construction_total'] = deepcopy(model['construction_total'])
    return request


def evaluate_candidate(model, baseline_request):
    from .session import binding, calculate
    request = candidate_request(model, baseline_request)
    return calculate(request, binding(request))


def impact(result):
    fields = ('month', 'receipts', 'payments', 'project_cf', 'financing_cf',
              'closing_cash', 'cash_deficit', 'interest_paid', 'fees_paid')
    return dict(metrics={name: exact(engine.metric(result,name)) for name in sorted(engine.METRICS)},
                periods=[{key:exact(row[key]) for key in fields} for row in (result['periods'] or [])],
                binding=result['binding'])


def preview_impact(result):
    """Compare the exact supported financial results, including total/range and partial ledgers."""
    return dict(impact(result), finance_cost_scenarios=deepcopy(result.get('finance_cost_scenarios')),
                pre_financing_summary=deepcopy(result.get('pre_financing_summary')),
                project_cash_flow=deepcopy(result.get('project_cash_flow')),
                unavailable_metrics=deepcopy(result.get('unavailable_metrics')),
                finance_cost_assumption=deepcopy(result.get('finance_cost_assumption')))


def analysis_inputs(view):
    """Describe the existing P33 calculation inputs without a run reference."""
    model = model_for(view)
    raw = model['request']
    variable = 'construction_total_krw' if model['construction_total'] is not None else 'construction_rate_krw_m2'
    value = model['construction_total']['value'] if model['construction_total'] is not None else raw['scenario']['construction_rate_krw_m2']
    variables = {variable: exact(value)}
    return dict(variables=variables, rows=[
        dict(id=row['row_id'], value=exact(row['price_krw']), units=row['units'])
        for row in raw['scenario']['price_rows'] or []], current=impact(view['result']),
        coverage=raw['budget']['coverage'], assumptions=raw['budget']['scope_note'],
        provenance=dict(revenue=raw['budget']['base_evidence']['general_sale'],
                        construction=model['construction_total'] or raw['budget']['base_evidence']['construction'],
                        interest=raw['finance']['loan'].get('annual_rate_bps')))


class ReverseOperations:
    def __init__(self, store):
        self.store = store
        self.operations = {}
        self.slots = BoundedSemaphore(2)

    def _entries(self, session_id, ref):
        entries = self.operations.setdefault(session_id, {})
        # Other baseline operations can never be read/applied after a change.
        for key, op in list(entries.items()):
            if op['ref'] != ref:
                op['cancel'].set()
                del entries[key]
        return entries

    @staticmethod
    def _compact(entries):
        retained = [op for op in entries.values() if op.get('candidate') is not None
                    and 'application' not in op and 'applying' not in op]
        for op in retained[:-32]:
            # Keep the fingerprint receipt: a retired ID cannot be reused with
            # different inputs or apply the same alternative twice.
            op.pop('candidate', None)
            op['reply'] = dict(status='failed', reason='p33_result_expired')

    def remove(self, session_id):
        for entry in self.operations.pop(session_id, {}).values():
            entry['cancel'].set()

    def baseline(self, session_id):
        with self.store._lock:
            ref = self.store.risk_baseline(session_id)
            view = self.store._check_risk_baseline(ref)['view']
        return dict(baseline=ref, **analysis_inputs(view))

    def register_ax_preview(self, baseline, key, request, result):
        """Internal only: retain a server-built AX candidate in the existing apply lifecycle."""
        session_id = baseline['session_id']
        self.identity(session_id, dict(baseline=baseline, operation_id=key))
        if (result.get('status') not in ('calculated', 'blocked_missing_inputs')
                or not (result.get('binding') or {}).get('input_hash') == digest(request)):
            raise SessionError('p33_candidate_replay_failed', 409)
        wrapped = dict(ax_request=deepcopy(request))
        candidate_hash = digest(wrapped)
        fingerprint = digest(dict(baseline=baseline, candidate_hash=candidate_hash))
        with self.store._lock:
            view = self.store._check_risk_baseline(baseline)['view']
            if request['plan'] != view['request']['plan'] or request['scenario']['periods'] != view['request']['scenario']['periods']:
                raise SessionError('ax_preview_plan_or_horizon_changed', 409)
            entries = self._entries(session_id, baseline)
            op = entries.get(key)
            if op is not None:
                if op.get('fingerprint') != fingerprint:
                    raise SessionError('operation_id_conflict', 409)
                if op['cancel'].is_set() or op.get('candidate') is None:
                    raise SessionError('p33_application_not_available', 409)
                if op['reply']['candidate'] != preview_impact(result):
                    raise SessionError('p33_candidate_replay_failed', 409)
            else:
                if len(entries) >= self.store.max_commands:
                    raise SessionError('p33_session_capacity', 503)
                reply = dict(status='preview_ready', scope='ax_conditional_preview', baseline=baseline,
                             operation_id=key, candidate_hash=candidate_hash,
                             baseline_impact=preview_impact(view['result']), candidate=preview_impact(result))
                entries[key] = dict(ref=deepcopy(baseline), fingerprint=fingerprint, cancel=Event(),
                                    candidate=wrapped, reply=reply)
                self._compact(entries)
            return dict(baseline=deepcopy(baseline), operation_id=key, candidate_hash=candidate_hash)

    def dispatch(self, session_id, action, body, *, wait_for=None):
        if action == 'run':
            return self.run(session_id, body)
        required = {'baseline','operation_id'} | ({'candidate_hash','confirmed'} if action=='apply' else set())
        if set(body) != required:
            raise SessionError('p33_invalid_request')
        ref, key = self.identity(session_id, body)
        if action == 'apply':
            return self.apply(session_id, ref, key, body, wait_for=wait_for)
        with self.store._lock:
            view = self.store._check_risk_baseline(ref)['view']
            entries = self._entries(session_id, ref)
            op = entries.get(key)
            if action == 'cancel' and op is None:
                if len(entries) >= self.store.max_commands:
                    raise SessionError('p33_session_capacity',503)
                op = entries[key] = dict(ref=deepcopy(ref), cancel=Event(), reply={'status':'cancelled'})
                op['cancel'].set()
            if op is None:
                raise SessionError('p33_operation_not_found',404)
            if op['ref'] != ref:
                raise SessionError('risk_baseline_changed',409)
            if action == 'cancel':
                if 'application' in op:
                    raise SessionError('p33_already_applied',409)
                op['cancel'].set()
                op['reply'] = {'status':'cancelled'}
            if action in ('result','cancel'):
                return deepcopy(op['reply'])

    def apply(self, session_id, ref, key, body, *, wait_for=None):
        while True:
            with self.store._lock:
                view = self.store._check_risk_baseline(ref)['view']
                op = self._entries(session_id, ref).get(key)
                if op is None:
                    raise SessionError('p33_operation_not_found', 404)
                if op['ref'] != ref:
                    raise SessionError('risk_baseline_changed', 409)
                if body['confirmed'] is not True or op['cancel'].is_set() or not op.get('candidate'):
                    raise SessionError('p33_application_not_available', 409)
                if body['candidate_hash'] != op['reply'].get('candidate_hash'):
                    raise SessionError('p33_candidate_changed', 409)
                if 'application' in op:
                    applied = self.store.get(op['application'])
                    if applied['event_version'] != 0:
                        raise SessionError('p33_alternative_changed', 409)
                    return applied
                pending = op.get('applying')
                if pending is None:
                    event = op['applying'] = Event()
                    candidate, verified = deepcopy((op['candidate'], op['reply']['candidate']))
                    service = self.store._get(session_id).screening_service
                    break
            (wait_for or (lambda value: value.wait()))(pending)
        try:
            fork, prepared = self._build_application(view, candidate, verified, service)
            with self.store._lock:
                self.store._check_risk_baseline(ref)
                if (self.operations.get(session_id, {}).get(key) is not op
                        or op['cancel'].is_set() or op.get('applying') is not event
                        or op['reply'].get('candidate_hash') != body['candidate_hash']):
                    raise SessionError('p33_application_not_available', 409)
                reply = self.store._insert(fork, prepared)
                op['application'] = reply['session_id']
                return reply
        finally:
            with self.store._lock:
                if op.get('applying') is event:
                    op.pop('applying', None)
                event.set()

    @staticmethod
    def _build_application(view, candidate, verified, service):
        ax_preview = 'ax_request' in candidate
        request = deepcopy(candidate['ax_request']) if ax_preview else candidate_request(candidate, view['request'])
        fork = Pipeline(view['source'], request, view['mapping'], service, trusted_pf=ax_preview)
        fork.attach_screening(fork.revision,view['screening_input'],view['rule_id'],view['screening_mapping'])
        if not fork.accept(Pipeline.execute(fork.begin(),service)):
            raise SessionError('p33_application_binding_failed',409)
        applied = fork.view()['result']
        actual = impact(applied) if applied['status']=='calculated' or applied.get('scoped_metrics') else None
        if ax_preview:
            if (fork.view()['request'] != request or applied.get('binding', {}).get('input_hash') != digest(request)
                    or preview_impact(applied) != verified):
                raise SessionError('p33_candidate_replay_failed',409)
        elif actual is None or any(actual[k]!=verified[k] for k in ('metrics','periods')):
            raise SessionError('p33_candidate_replay_failed',409)
        if any(abs(value)>2**53-1 for row in [applied['economics'] or applied.get('scoped_metrics', {}), *(applied['periods'] or [])]
               for value in row.values() if type(value) is int):
            raise SessionError('p33_alternative_outside_exchange_integer_range',409)
        return fork, fork.view()

    @staticmethod
    def identity(session_id, body):
        ref,key = body.get('baseline'),body.get('operation_id')
        if not isinstance(ref,dict) or ref.get('session_id')!=session_id or not isinstance(key,str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,96}',key):
            raise SessionError('p33_invalid_request')
        return ref,key

    def run(self, session_id, body):
        required = {'baseline','operation_id','variable','lower','upper','step','targets','price_row'}
        if set(body)!=required or not isinstance(body['variable'],str) or body['variable'] not in engine.DIRECTIONS or not isinstance(body['targets'],list) or not 1<=len(body['targets'])<=12:
            raise SessionError('p33_invalid_request')
        if type(body['price_row']) is not int or not 0<=body['price_row']<512:
            raise SessionError('p33_invalid_price_row')
        ref,key = self.identity(session_id,body)
        rules = [target(item) for item in body['targets']]
        bounds = [integer(body[name]) for name in ('lower','upper','step')]
        fingerprint = digest(body)
        with self.store._lock:
            view = self.store._check_risk_baseline(ref)['view']
            entries = self._entries(session_id, ref)
            if key in entries:
                op = entries[key]
                if op['ref']!=ref or op.get('fingerprint',fingerprint)!=fingerprint:
                    raise SessionError('operation_id_conflict',409)
                return deepcopy(op['reply'])
            if any(entry['reply']['status']=='running' for entry in entries.values()):
                raise SessionError('p33_session_busy',409)
            if len(entries)>=self.store.max_commands or len(view['request']['scenario']['periods'] or [])>120 or not self.slots.acquire(blocking=False):
                raise SessionError('p33_evaluation_capacity',503)
            op = entries[key] = dict(ref=deepcopy(ref),fingerprint=fingerprint,cancel=Event(),
                                     reply={'status':'running'})
        started = monotonic()

        def checkpoint():
            if op['cancel'].is_set():
                raise SessionError('p33_cancelled',409)
            if monotonic()-started > 6:
                raise SessionError('p33_budget_exhausted',503)

        try:
            model = model_for(view)
            result = (engine.search(model, body['variable'], *bounds, rules, price_row=body['price_row'], checkpoint=checkpoint,
                                    evaluator=lambda candidate: evaluate_candidate(candidate, view['request']))
                      if all(engine.metric(view['result'], name) is not None for name, _, _ in rules)
                      else dict(status='unsupported_metric', best=None, evaluations=[], regions=[]))
            chosen = result['best']
            alternative = None
            if chosen is not None:
                alternative = engine.candidate(model,body['variable'],chosen,body['price_row'])
                detail = evaluate_candidate(alternative, view['request'])
                chosen_point = next(p for p in result['evaluations'] if p['value']==chosen)
                if any(engine.metric(detail,name)!=val for name,val in chosen_point['metrics'].items()):
                    raise SessionError('p33_candidate_replay_failed',409)
                result.update(candidate=impact(detail),candidate_hash=digest(alternative))
            result['best'] = exact(chosen)
            result['regions'] = [[exact(v) for v in region] for region in result['regions']]
            for point in result['evaluations']:
                point['value'] = exact(point['value'])
                if 'metrics' in point:
                    point['metrics'] = {name:exact(val) for name,val in point['metrics'].items()}
            result.update(baseline=ref, operation_id=key, search={k:v for k,v in body.items() if k not in ('baseline','operation_id')},
                          input_envelope=model, baseline_impact=impact(view['result']), elapsed_ms=round((monotonic()-started)*1000))
            with self.store._lock:
                checkpoint()
                self.store._check_risk_baseline(ref)
                op.update(reply=result,candidate=alternative)
                if alternative is not None:
                    self._compact(entries)
                return deepcopy(result)
        except SessionError as error:
            with self.store._lock:
                op['reply'] = {'status':'cancelled' if op['cancel'].is_set() else 'failed','reason':error.code}
                if op['cancel'].is_set():
                    return deepcopy(op['reply'])
            raise
        except Exception:
            with self.store._lock:
                op['reply'] = {'status':'failed','reason':'p33_calculation_failed'}
            raise
        finally:
            self.slots.release()
