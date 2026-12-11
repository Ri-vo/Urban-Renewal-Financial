"""Version-bound, process-local investment workbooks for the loopback Review UI."""
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import re
from threading import Event, Lock, Timer
from time import monotonic
from uuid import uuid4

from services.data_adapter.service import digest
from services.x1_consumer.client import valid_view
from services.x1_consumer.comparison import compare
from services.x1_consumer.risk import first_shortfall
from services.x1_consumer.sessions import SessionError

from .investment_projection import SECTIONS, project
from .investment_xlsx import render, WorkbookError

VERSION = 'p34-export-1'
TEMPLATE = 'p34-investment-review-ko-1'
MIME_TYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
MANDATORY = {'summary', 'assumptions', 'sources'}
BINDING = ('contract_version', 'model_version', 'quantity_model_version', 'site_id',
           'plan_id', 'plan_version', 'source_version', 'scenario_id', 'scenario_version',
           'input_hash', 'quantity_hash', 'scenario_hash')
# X1 has already removed cost-dependent totals for these semantic failures.
# Permit surviving scoped metrics only; never revive display-only/full ledgers.
PARTIAL_COST_SEMANTIC_REASONS = frozenset({
    'semantic_classification_required', 'semantic_scope_unverified',
    'finance_cost_scope_unresolved', 'finance_inclusive_cost_unsupported',
})
REFERENCE = ('session_id', 'event_version', 'revision', 'request_sequence', 'site_id',
             'site_version', 'source_snapshot', 'catalog_version', 'binding')
KEY = re.compile(r'[a-f0-9]{32}')
HASH = re.compile(r'[a-f0-9]{64}')
LIMITATIONS = [
    '가정 범위 내 분석입니다. 실현 수익, 법적 적용성, 실제 대출 승인 및 분배 가능 여부는 별도 확인이 필요합니다.',
    '월말 자금 흐름과 단일 대출을 분석합니다. 월중 유동성, 복수 대출, 약정 및 배분 순서는 미지원입니다.',
    '전체 범위로 입력된 경우에도 실제 사업 회계의 완전성은 미검증입니다.',
    '일부 자료의 사용 권리는 미확인입니다. 원문은 포함하지 않으며 별도 이용 권한을 확인해야 합니다.',
]


def _match(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _text(value, limit=250):
    return isinstance(value, str) and 0 < len(value) <= limit and bool(value.strip())


def _count(value, minimum=0):
    return type(value) is int and minimum <= value <= 2**53 - 1


def _shape(value, keys):
    return isinstance(value, dict) and set(value) == set(keys)


def _valid_reference(ref):
    if not (_shape(ref, REFERENCE) and _shape(ref['binding'], BINDING)):
        return False
    binding = ref['binding']
    return (
        _match(KEY, ref['session_id']) and _match(HASH, ref['source_snapshot'])
        and all(_count(ref[k], minimum) for k, minimum in
                [('event_version', 0), ('revision', 1), ('request_sequence', 1)])
        and all(_text(ref[k]) for k in ('site_id', 'site_version', 'catalog_version'))
        and all(_match(HASH, binding[k]) for k in ('input_hash', 'quantity_hash', 'scenario_hash'))
        and all(_count(binding[k], 1) for k in ('plan_version', 'scenario_version'))
        and all(_text(binding[k]) for k in BINDING[:-3] if k not in ('plan_version', 'scenario_version'))
    )


def validate_request(body, session_id):
    keys = ('contract_version', 'operation_id', 'scope', 'format', 'snapshot_kind',
            'target', 'sections', 'comparison', 'decision')
    if (not isinstance(body, dict) or set(body) not in (set(keys), set(keys) | {'policy_details'}) or body['contract_version'] != VERSION
            or not _match(KEY, body['operation_id']) or body['scope'] not in ('finance', 'decision_brief')
            or body['format'] != 'xlsx' or body['snapshot_kind'] not in ('current', 'historical')
            or not _valid_reference(body['target']) or body['target']['session_id'] != session_id):
        raise SessionError('invalid_export_request')
    sections = body['sections']
    if (not isinstance(sections, list) or not all(isinstance(k, str) and k in SECTIONS for k in sections)
            or len(sections) != len(set(sections)) or not MANDATORY <= set(sections)):
        raise SessionError('invalid_export_request')
    pair = body['comparison']
    if pair is not None and (not _shape(pair, ('baseline', 'pair_id'))
                            or 'comparison' not in sections or not _valid_reference(pair['baseline'])
                            or pair['baseline']['session_id'] == session_id or not _match(HASH, pair['pair_id'])):
        raise SessionError('invalid_export_request')
    decision = body['decision']
    if decision is not None and (
        not _shape(decision, ('value', 'note', 'target')) or decision['value'] not in (None, 'continue', 'revise', 'hold')
        or not isinstance(decision['note'], str) or len(decision['note']) > 2000
        or (decision['value'] is None and not decision['note'].strip())
        or not _valid_reference(decision['target']) or decision['target'] != body['target']
    ):
        raise SessionError('invalid_export_request')
    policy = body.get('policy_details')
    if policy is not None:
        if (not _shape(policy, ('profile_id', 'version', 'name', 'perspective', 'origin', 'conditions'))
                or not _match(KEY, policy['profile_id']) or not _count(policy['version'], 1)
                or not _text(policy['name'], 100) or policy['perspective'] not in ('contractor', 'developer', 'unspecified')
                or policy['origin'] not in ('user_defined', 'illustrative')
                or not isinstance(policy['conditions'], list) or not 1 <= len(policy['conditions']) <= 100
                or any(not isinstance(c, dict) or not _match(KEY, c.get('id')) for c in policy['conditions'])
                or len({c['id'] for c in policy['conditions']}) != len(policy['conditions'])):
            raise SessionError('invalid_export_request')
        from domain.finance.p35_policy import evaluate
        results = evaluate(None, policy['conditions'])
        if any(r['reason'] in ('invalid_condition', 'invalid_bounds', 'unsupported_metric', 'incompatible_scope_or_unit') for r in results):
            raise SessionError('invalid_export_request')
    return {**body, 'sections': [key for key in SECTIONS if key in sections]}


def reference(session_id, event_version, view):
    return dict(session_id=session_id, event_version=event_version, revision=view['revision'],
                request_sequence=view['request_sequence'], site_id=view['mapping']['site_id'],
                site_version=view['mapping']['site_version'], source_snapshot=view['snapshot_id'],
                catalog_version=view['source']['source_version'],
                binding={key: view['result']['binding'][key] for key in BINDING})


def _current(store, ref):
    session_id = ref['session_id']
    view = store._get(session_id).view()
    try:
        mapping, source = view['mapping'], view['source']
        request = view['request']
        plan, scenario = request['plan'], request['scenario']
        result = view['result']
        calculable = (
            (result['status'] == 'calculated' and bool(result.get('periods')))
            or (
                result['status'] == 'blocked_missing_inputs'
                and (result.get('financing_constraints') or {}).get('state') != 'violated'
                and (
                    (not result.get('semantic_reason') and bool(result.get('scoped_metrics') or result.get('project_cash_flow')))
                    or (
                        result.get('semantic_reason') in PARTIAL_COST_SEMANTIC_REASONS
                        and bool(result.get('scoped_metrics'))
                        and not result.get('project_cash_flow')
                    )
                )
            )
        )
        if (view['calculation_state'] != 'current' or not valid_view(view)
                or not calculable
                or source['state'] not in ('ready', 'partial', 'missing_fields')
                or source.get('freshness', {}).get('retrieval') in ('stale', 'expired')
                or view['source_state'] != source['state']
                or mapping['snapshot_id'] != view['snapshot_id']
                or mapping['plan_site_id'] != plan['site_id'] or scenario['site_id'] != plan['site_id']
                or scenario['plan_id'] != plan['plan_id'] or scenario['plan_version'] != plan['version']
                or sum((record['site_id'], record['version']) == (mapping['site_id'], mapping['site_version'])
                       for record in source['records'] or []) != 1
                or reference(session_id, store._events[session_id], view) != ref):
            raise ValueError
        first_shortfall(view)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):
        raise SessionError('export_run_unavailable', 409) from None
    return view


def _freeze(store, request):
    if request['snapshot_kind'] != 'current':
        raise SessionError('export_history_unavailable', 409)
    with store._lock:
        view = _current(store, request['target'])
        pair = request['comparison']
        comparison, baseline = None, None
        reason = 'comparison_unavailable'
        if pair:
            try:
                baseline = _current(store, pair['baseline'])
                comparison = compare(baseline, view)
                reason = comparison['reason']
                if comparison['pair_id'] != pair['pair_id']:
                    if not reason:
                        reason = 'comparison_snapshot_conflict'
                    comparison = None
            except SessionError:
                reason = 'comparison_snapshot_conflict'
        projected = project(view, request, comparison, baseline, reason, LIMITATIONS)
        if policy := request.get('policy_details'):
            from domain.finance.p35_policy import evaluate
            from .investment_projection import safe_text, table
            results = evaluate(view['result'], policy['conditions'])
            details = [(r['metric'] + '\n' + r['id'], '필수' if r['required'] else '참고',
                        '\n'.join(filter(None, [
                            (('≥ ' if r['lower']['inclusive'] else '> ') + r['lower']['value']) if r['lower'] else None,
                            (('≤ ' if r['upper']['inclusive'] else '< ') + r['upper']['value']) if r['upper'] else None])),
                        f"{r['actual'] if r['actual'] is not None else '미산정'} {r['unit']}",
                        '\n'.join([r['status'], r['reason'] or '',
                            *([f"{side}: {value}" for side, value in r['gaps'].items()] if r['gaps'] else [])])) for r in results]
            projected['sheets']['summary'].extend([
                table('기업 심사 기준 · 사용자 선택 포함', ['항목', '내용'], [
                    ('프로필 ID', policy['profile_id']), ('이름', safe_text(policy['name'])),
                    ('판본', policy['version']), ('관점', {'contractor': '시공사', 'developer': '시행사', 'unspecified': '미지정'}[policy['perspective']]),
                    ('출처', '가상 예시 · 실제 기업 기준이나 업계 표준 아님' if policy['origin'] == 'illustrative' else '사용자 정의'),
                    ('한계', '가정 시나리오 조건 비교이며 금융 승인 판정이 아닙니다.')]),
                table('기업 심사 조건별 결과', ['지표', '구분', '하한·상한', '실제값·단위', '상태·충족 방향 여유'], details),
            ])
        return deepcopy(dict(projected, target=request['target'], scope=request['scope'],
                             snapshot_kind=request['snapshot_kind'], template_version=TEMPLATE))


@dataclass
class Operation:
    fingerprint: str | None
    expires_at: float
    cancel: Event
    state: str = 'running'
    manifest: dict | None = None
    data: bytes | None = None


class InvestmentExports:
    """Leased operations. Render outside both the session and operation locks."""

    def __init__(self, store, *, capacity=16, ttl=300, renderer=render):
        self.store, self.capacity, self.ttl, self.renderer = store, capacity, ttl, renderer
        self.operations = {}
        self.lock = Lock()

    def _prune(self):
        now = monotonic()
        for key, operation in list(self.operations.items()):
            if operation.expires_at <= now:
                operation.cancel.set()
                operation.data = None
                if operation.state != 'running':
                    del self.operations[key]

    def _reserve(self, key, fingerprint):
        with self.lock:
            self._prune()
            previous = self.operations.get(key)
            if previous:
                if previous.state == 'cancelled':
                    raise SessionError('export_cancelled', 409)
                if previous.fingerprint != fingerprint:
                    raise SessionError('operation_id_conflict', 409)
                if previous.state == 'running':
                    raise SessionError('export_in_progress', 409)
                if previous.state == 'ready':
                    return None, deepcopy(previous.manifest)
            elif len(self.operations) >= self.capacity:
                raise SessionError('export_capacity', 503)
            operation = Operation(fingerprint, monotonic() + self.ttl, Event())
            self.operations[key] = operation
            return operation, None

    def _expire(self, key, operation):
        with self.lock:
            if self.operations.get(key) is operation and operation.expires_at <= monotonic():
                del self.operations[key]

    def generate(self, session_id, body):
        request = validate_request(body, session_id)
        key = session_id, request['operation_id']
        operation, previous = self._reserve(key, digest(request))
        if previous:
            return previous
        try:
            snapshot = _freeze(self.store, request)
            encoded = json.dumps(snapshot, default=str, ensure_ascii=False, sort_keys=True, allow_nan=False)
            snapshot_hash = sha256(encoded.encode('utf-8')).hexdigest()
            export_id = uuid4().hex
            generated = datetime.now(timezone.utc).replace(microsecond=0)
            manifest = dict(
                export_id=export_id, operation_id=request['operation_id'], contract_version=VERSION,
                template_version=TEMPLATE, scope=request['scope'], snapshot_kind=request['snapshot_kind'],
                target=request['target'], run_id=digest(request['target']),
                analysis_reference_date=snapshot['reference_date'],
                snapshot_hash=snapshot_hash, sections=snapshot['sections'],
                comparison=snapshot['comparison'], rights=snapshot['rights'],
                limitations=snapshot['limitations'], generated_at=generated.isoformat(),
                filename=f'investment-review-{export_id[:12]}.xlsx', mime_type=MIME_TYPE,
            )
            data = self.renderer(snapshot, manifest, operation.cancel)
            if len(data) > 8 * 1024 * 1024:
                raise SessionError('export_size_limit', 422)
            manifest.update(size=len(data), sha256=sha256(data).hexdigest())
            with self.lock:
                if operation.cancel.is_set() or operation.expires_at <= monotonic():
                    raise SessionError('export_cancelled', 409)
                operation.data, operation.manifest = data, manifest
                operation.expires_at = monotonic() + self.ttl
                operation.state = 'ready'
                timer = Timer(self.ttl, self._expire, args=(key, operation))
                timer.daemon = True
                timer.start()
                return deepcopy(manifest)
        except WorkbookError as error:
            raise SessionError(error.code, 409 if error.code == 'export_cancelled' else 422) from None
        finally:
            with self.lock:
                if operation.state == 'running':
                    operation.state = 'cancelled' if operation.cancel.is_set() else 'failed'

    def download(self, session_id, body):
        if (not _shape(body, ('operation_id', 'export_id'))
                or not all(_match(KEY, body[key]) for key in body)):
            raise SessionError('invalid_export_request')
        with self.lock:
            self._prune()
            operation = self.operations.get((session_id, body['operation_id']))
            if not operation or operation.state != 'ready' or operation.manifest['export_id'] != body['export_id']:
                raise SessionError('export_not_available', 404)
            return deepcopy(operation.manifest), operation.data

    def cancel(self, session_id, body):
        if not _shape(body, ('operation_id',)) or not _match(KEY, body['operation_id']):
            raise SessionError('invalid_export_request')
        key = session_id, body['operation_id']
        with self.lock:
            self._prune()
            operation = self.operations.get(key)
            if operation is None:
                if len(self.operations) >= self.capacity:
                    raise SessionError('export_capacity', 503)
                operation = Operation(None, monotonic() + self.ttl, Event(), 'cancelled')
                self.operations[key] = operation
            operation.cancel.set()
            operation.data, operation.manifest = None, None
            if operation.state != 'running':
                operation.state = 'cancelled'
        return {'cancelled': True}

    def remove(self, session_id):
        """Review session release revokes the corresponding download leases."""
        with self.lock:
            for key, operation in self.operations.items():
                if key[0] == session_id:
                    operation.cancel.set()
                    operation.data, operation.manifest = None, None
                    if operation.state != 'running':
                        operation.state = 'cancelled'
