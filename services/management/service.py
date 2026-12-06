"""Backend-independent management operations; all source assertions are unverified."""
from copy import deepcopy
from datetime import date, datetime, timezone
from hashlib import sha256
import json
import re
import uuid

from domain.finance import dev1_model
from services.x1_consumer import session as x1_session
from services.x1_consumer.finance_input import reason as semantic_reason
from .comparison import ledger_index, monthly_comparison, valid_amount, valid_basis
from .finance_comparison import finance_comparison
from .pf_schedule import EVENTS, schedule_view


class ManagementError(Exception):
    def __init__(self, code, status=400):
        super().__init__(code)
        self.code, self.status = code, status


def now():
    return datetime.now(timezone.utc).isoformat()


def ident():
    return uuid.uuid4().hex


def text(value):
    return isinstance(value, str) and bool(value.strip())


def json_value(value):
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    except (TypeError, ValueError):
        raise ManagementError('invalid_input') from None


def day(value, nullable=False):
    if value is None and nullable:
        return
    if not isinstance(value, str):
        raise ManagementError('invalid_date')
    try:
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError()
    except ValueError:
        raise ManagementError('invalid_date') from None


def fields(body, required, optional=()):
    if not isinstance(body, dict) or not set(required) <= body.keys() or body.keys() - (set(required) | set(optional)):
        raise ManagementError('invalid_input')
    json_value(body)

def matches_registered_source(registration, plan, source_version):
    source = registration['source_snapshot']
    observed = source.get('source_version')
    if not text(observed):
        return False
    if source_version == observed:
        return True
    proof = registration['provenance'].get('judgment_evidence')
    snapshot = source.get('snapshot_id')
    return (
        source_version == 'assumed-plan@' + observed
        and plan.get('evidence_status') == 'assumed'
        and isinstance(snapshot, str) and re.fullmatch(r'[a-f0-9]{64}', snapshot) is not None
        and isinstance(proof, dict) and proof.get('mode') == 'recorded'
        and proof.get('siteId') == registration['site'].get('id')
        and proof.get('sourceVersion') == observed and proof.get('snapshot') == snapshot
    )


def validate_monthly_ledger(snapshot):
    try:
        ledger_index(snapshot)
    except ValueError as error:
        raise ManagementError(str(error)) from None


def validate_finance_evidence(project, request):
    from services.review_ui.pf_adoption import validate_calculation_bound
    from services.review_ui.atlas_parcels import InventoryUnavailable
    from services.x1_consumer.sessions import SessionError

    captured = project.get('registration_decision') or {}
    try:
        validate_calculation_bound({'revision': 0, 'request': request, 'claim_boundary': {
            'verified_site_identity': captured.get('verified_site_identity'),
            'reviewed_project_binding': captured.get('reviewed_project_binding')}})
    except SessionError as error:
        raise ManagementError(error.code, 409) from None
    except InventoryUnavailable:
        raise ManagementError('pf_evidence_database_unavailable', 503) from None


class ManagementService:
    def __init__(self, repository):
        self.repository = repository

    @staticmethod
    def project(state, project_id):
        try:
            return state['projects'][project_id]
        except (KeyError, TypeError):
            raise ManagementError('not_found', 404) from None

    @staticmethod
    def change(project, entity, field, previous, new, reason, evidence=None, impacts=None):
        change_id = ident()
        project['changes'].append(dict(id=change_id, project_id=project['id'], entity=entity, field=field,
            previous=deepcopy(previous), new=deepcopy(new), baseline_version=project['baseline_version'],
            forecast_version=project['forecast_version'], reason=reason, evidence=evidence,
            impacts=deepcopy(impacts or []), timestamp=now()))
        return change_id

    @staticmethod
    def version(project, key, expected):
        if type(expected) is not int or expected != project[key]:
            raise ManagementError('version_conflict', 409)

    @staticmethod
    def view(p):
        result = deepcopy(p)
        result.pop('changes')
        result.pop('actual_comparison', None)
        result.pop('forecast_baseline_version', None)
        result.pop('pf_schedule', None)
        result.pop('registration_decision', None)
        result['calculations'] = {key: {'id': key, 'binding': item['binding'],
            'status': 'current' if (item['binding']['baseline_version'] == p['baseline_version']
                                    and item['binding']['forecast_version'] == p['forecast_version']
                                    and not dev1_model.is_legacy_pre_simplification_result(
                                        item.get('result'), item.get('input'))) else 'stale'}
            for key, item in p['calculations'].items()}
        return result

    def history(self, project_id):
        with self.repository.read(project_id, history=True) as state:
            return deepcopy(self.project(state, project_id)['changes'])

    def register(self, body, *, resolve_session=None):
        required = ('proposal_id','site','plan_ref','scenario_ref','source_snapshot','provenance','management_start_date','baseline')
        fields(body, required, ('owner', 'decision_reference'))
        if not all(text(body[k]) for k in ('proposal_id','plan_ref','scenario_ref')) or not all(isinstance(body[k], dict) and body[k] for k in ('site','source_snapshot','provenance','baseline')):
            raise ManagementError('invalid_input')
        if body.get('owner') is not None and not text(body['owner']):
            raise ManagementError('invalid_input')
        day(body['management_start_date'])
        validate_monthly_ledger(body['baseline'])
        with self.repository.transaction() as state:
            existing = state['proposals'].get(body['proposal_id'])
            if existing:
                p = self.project(state, existing)
                if p['registration'] != body:
                    raise ManagementError('proposal_conflict', 409)
                return self.view(p), False
            p = dict(id=ident(), registration=deepcopy(body), baseline_version=1, forecast_version=1,
                     baselines=[dict(version=1, snapshot=deepcopy(body['baseline']), reason='registration', timestamp=now())],
                     forecast=deepcopy(body['baseline']), milestones={}, risks={}, actuals={}, calculations={}, changes=[])
            if 'decision_reference' in body:
                snapshot = self.capture_decision(p, body['decision_reference'], resolve_session)
                reference = (snapshot['session_id'], snapshot['event_version'])
                for project in state['projects'].values():
                    prior = project.get('registration_decision')
                    if prior and (prior['session_id'], prior['event_version']) == reference:
                        raise ManagementError('decision_reference_conflict', 409)
                p['registration_decision'] = snapshot
            state['projects'][p['id']] = p
            state['proposals'][body['proposal_id']] = p['id']
            self.change(p,'project','registration',None,body,'registration')
            return self.view(p), True

    @staticmethod
    def capture_decision(project, reference, resolve_session):
        fields(reference, ('decision', 'note', 'session_id', 'event_version', 'input_hash'))
        version = reference['event_version']
        if (
            not text(reference['decision']) or not text(reference['note'])
            or type(version) is not int or not 0 <= version < 2**53
            or not isinstance(reference['session_id'], str)
            or not re.fullmatch(r'[a-f0-9]{32}', reference['session_id'])
            or not isinstance(reference['input_hash'], str)
            or not re.fullmatch(r'[a-f0-9]{64}', reference['input_hash'])
        ):
            raise ManagementError('invalid_decision_reference')
        if resolve_session is None:
            raise ManagementError('decision_session_unavailable', 503)
        envelope = resolve_session(reference['session_id'])
        view = envelope['view']
        result = view.get('result') or {}
        binding = result.get('binding') or {}
        registration = project['registration']
        source = registration['source_snapshot']
        baseline = project['baselines'][0]
        request = view.get('request')
        if (
            envelope['session_id'] != reference['session_id'] or envelope['event_version'] != version
            or view.get('calculation_state') != 'current'
            or (result.get('status') != 'calculated' and not (
                result.get('status') == 'blocked_missing_inputs' and result.get('scoped_metrics')))
            or binding.get('input_hash') != reference['input_hash']
            or binding.get('site_id') != registration['site'].get('id')
            or binding.get('plan_id') != registration['plan_ref']
            or binding.get('scenario_id') != registration['scenario_ref']
            or not text(source.get('snapshot_id')) or source['snapshot_id'] != view.get('snapshot_id')
            or not text(source.get('source_version')) or source['source_version'] != view['source'].get('source_version')
            or not isinstance(request, dict)
            or json_value(request) != json_value(baseline['snapshot'].get('finance_input'))
            or json_value(request) != json_value(result.get('input_snapshot'))
            or any(key in baseline['snapshot'] and baseline['snapshot'][key] != reference[key]
                   for key in ('decision', 'note'))
        ):
            raise ManagementError('decision_reference_conflict', 409)
        claims = view.get('claim_boundary') or {}
        return deepcopy(dict(
            **reference, id=ident(), project_id=project['id'], baseline_version=1,
            registered_at=baseline['timestamp'], site=registration['site'], plan_ref=registration['plan_ref'],
            scenario_ref=registration['scenario_ref'], source_snapshot=source,
            calculation_binding=binding, result=result,
            verified_site_identity=claims.get('verified_site_identity'),
            **({'reviewed_project_binding': claims['reviewed_project_binding']} if 'reviewed_project_binding' in claims else {}),
        ))

    def registration_decision(self, project_id):
        with self.repository.read(project_id) as state:
            snapshot = self.project(state, project_id).get('registration_decision')
            if snapshot is None:
                return dict(status='unsupported', snapshot=None, reason='registration_decision_not_captured')
            return dict(status='captured', snapshot=deepcopy(snapshot), reason=None)

    def get(self, project_id):
        with self.repository.read(project_id) as state:
            return self.view(self.project(state, project_id))

    def financial_comparison(self, project_id):
        with self.repository.read(project_id) as state:
            project = self.project(state, project_id)
            return dict(monthly_comparison(project), finance=finance_comparison(project, json_value))

    def pf_schedule(self, project_id):
        with self.repository.read(project_id) as state:
            return schedule_view(self.project(state, project_id))

    def revise_pf_schedule(self, project_id, body):
        fields(body, ('expected_version', 'event', 'date', 'reason'))
        event = body['event']
        if event not in EVENTS or not text(body['reason']):
            raise ManagementError('invalid_input')
        day(body['date'], nullable=True)
        with self.repository.transaction() as state:
            project = self.project(state, project_id)
            self.version(project, 'forecast_version', body['expected_version'])
            schedule = project.get('pf_schedule', {})
            previous = schedule.get(event)
            if previous == body['date']:
                return schedule_view(project)
            project['pf_schedule'] = schedule
            schedule[event] = body['date']
            project['forecast_version'] += 1
            diagnosis = schedule_view(project)
            risk_id = schedule.get('risk_id')
            create_risk = diagnosis['status'] == 'review_required' and risk_id is None
            if create_risk:
                risk_id = ident()
                schedule['risk_id'] = risk_id
            schedule['change_id'] = self.change(
                project, 'pf_schedule', event, previous, body['date'], body['reason'],
                impacts=[dict(type='risk', id=risk_id)] if risk_id else None,
            )
            if create_risk:
                self.record_risk(project, risk_id, None, dict(
                    cause='expected_draw_after_bridge_maturity',
                    impact='Review bridge maturity and expected main PF funding dates',
                    status='open', milestone_id=None, change_id=schedule['change_id'],
                    finance_ref=None, owner=None, due_date=None, mitigation_action=None,
                    action_status='open', resolution_evidence=None,
                ), body['reason'])
            return schedule_view(project)

    def listing(self, proposal_id=None):
        with self.repository.read(proposal_id=proposal_id) as state:
            values = state['projects'].values()
            return [self.view(p) for p in values if proposal_id is None or p['registration']['proposal_id'] == proposal_id]

    def baseline(self, project_id, version):
        with self.repository.read(project_id) as state:
            return self.baseline_view(self.project(state, project_id), version)

    @staticmethod
    def baseline_view(p, version):
        baseline = next((b for b in p['baselines'] if b['version'] == version), None)
        if baseline is None:
            raise ManagementError('not_found', 404)
        result = deepcopy(baseline)
        result['milestone_dates'] = {}
        for mid, item in p['milestones'].items():
            record = next((entry for entry in item['baseline_history'] if entry['version'] == version), None)
            if record is not None:
                result['milestone_dates'][mid] = record['date']
        return result

    def baseline_calculations(self, project_id, version):
        """Historical calculations reusable as the baseline result, newest forecast first.

        Server-side narrowing only; clients still apply their own binding checks to each item.
        """
        with self.repository.read(project_id) as state:
            p = self.project(state, project_id)
            baseline = self.baseline_view(p, version)
            finance_input = baseline['snapshot'].get('finance_input')
            candidates = [
                item for item in p['calculations'].values()
                if item['binding']['project_id'] == project_id and item['binding']['baseline_version'] == version
                and type(item['binding']['forecast_version']) is int
                and 1 <= item['binding']['forecast_version'] <= p['forecast_version']
                and finance_input is not None and item['input'] == finance_input
                and item['result'].get('status') == 'calculated'
            ]
            candidates.sort(key=lambda item: item['binding']['forecast_version'], reverse=True)
            return dict(baseline=baseline, calculations=deepcopy(candidates))

    @staticmethod
    def dependency_impacts(project, milestone_id):
        milestones = project['milestones']
        downstream = set()
        pending = [milestone_id]
        while pending:
            node = pending.pop()
            for key, item in milestones.items():
                if node in item['predecessors'] and key not in downstream:
                    downstream.add(key)
                    pending.append(key)
        risks = [(key, risk) for key, risk in project['risks'].items()
                 if risk.get('milestone_id') in downstream | {milestone_id}]
        impacts = [dict(type='milestone', id=key) for key in sorted(downstream)]
        impacts += [dict(type='risk', id=key) for key, _ in sorted(risks)]
        impacts += [dict(type='finance', id=key) for key in sorted(
            {risk['finance_ref'] for _, risk in risks if risk.get('finance_ref')})]
        return downstream, impacts

    def revise(self, project_id, body, baseline=False):
        fields(body, ('expected_version','snapshot','reason'), ('evidence','milestone_dates') if baseline else ('evidence',))
        if not isinstance(body['snapshot'], dict) or not text(body['reason']) or (body.get('evidence') is not None and not text(body['evidence'])):
            raise ManagementError('invalid_input')
        validate_monthly_ledger(body['snapshot'])
        with self.repository.transaction() as state:
            p = self.project(state, project_id)
            key = 'baseline_version' if baseline else 'forecast_version'
            self.version(p,key,body['expected_version'])
            previous = p['baselines'][-1]['snapshot'] if baseline else p['forecast']
            previous = deepcopy(previous)
            dates = body.get('milestone_dates', {})
            if baseline:
                if not isinstance(dates, dict) or set(dates) - p['milestones'].keys():
                    raise ManagementError('invalid_milestone_dates')
                for value in dates.values():
                    day(value, True)
            p[key] += 1
            if baseline:
                p['baselines'].append(dict(version=p[key], snapshot=deepcopy(body['snapshot']), reason=body['reason'], timestamp=now()))
            else:
                p['forecast'] = deepcopy(body['snapshot'])
                p['forecast_baseline_version'] = p['baseline_version']
            self.change(p, 'baseline' if baseline else 'forecast','snapshot',previous,body['snapshot'],body['reason'],body.get('evidence'))
            all_impacts = set()
            if baseline:
                for mid, item in p['milestones'].items():
                    old_date = item['baseline_date']
                    new_date = dates.get(mid, old_date)
                    item['baseline_date'] = new_date
                    item['baseline_version'] = p[key]
                    item['baseline_history'].append({'version': p[key], 'date': new_date})
                    impacts = self.dependency_impacts(p, mid)[1] if old_date != new_date else []
                    all_impacts.update((impact['type'], impact['id']) for impact in impacts)
                    self.change(p, 'milestone:'+mid, 'baseline_date', old_date, new_date, body['reason'], body.get('evidence'), impacts)
            result = self.view(p)
            if baseline:
                result['impacts'] = [dict(type=kind, id=ref) for kind, ref in sorted(all_impacts)]
                result['review_required'] = bool(all_impacts)
            return result

    def milestone(self, project_id, body, milestone_id=None):
        required = ('expected_version','name','category','baseline_date','forecast_date','actual_date','owner','status','evidence','predecessors','reason')
        fields(body,required)
        if not all(text(body[k]) for k in ('name','category','status','reason')) or not isinstance(body['predecessors'],list) or any(not text(x) for x in body['predecessors']) or len(set(body['predecessors'])) != len(body['predecessors']):
            raise ManagementError('invalid_input')
        for k in ('baseline_date','forecast_date','actual_date'):
            day(body[k], True)
        if any(body[k] is not None and not text(body[k]) for k in ('owner','evidence')):
            raise ManagementError('invalid_input')
        with self.repository.transaction() as state:
            p = self.project(state, project_id)
            self.version(p,'forecast_version',body['expected_version'])
            milestones = p['milestones']
            old = milestones.get(milestone_id) if milestone_id else None
            if milestone_id and old is None:
                raise ManagementError('not_found',404)
            mid = milestone_id or ident()
            if not old and body['baseline_date'] is not None:
                raise ManagementError('baseline_revision_required', 409)
            if old and old['baseline_date'] != body['baseline_date']:
                raise ManagementError('immutable_baseline',409)
            if mid in body['predecessors'] or any(x not in milestones for x in body['predecessors']):
                raise ManagementError('invalid_dependency')
            downstream, _ = self.dependency_impacts(p, mid)
            if downstream.intersection(body['predecessors']):
                raise ManagementError('invalid_dependency')
            item = {k:deepcopy(body[k]) for k in required if k not in ('expected_version','reason')}
            item['id'] = mid
            item['baseline_version'] = old['baseline_version'] if old else None
            item['baseline_history'] = deepcopy(old['baseline_history']) if old else []
            milestones[mid] = item
            _, impacts = self.dependency_impacts(p, mid)
            p['forecast_version'] += 1
            self.change(p,'milestone:'+mid,'record',old,item,body['reason'],body['evidence'],impacts)
            return dict(milestone=deepcopy(item), impacts=impacts, forecast_version=p['forecast_version'], review_required=bool(impacts))

    def risk(self, project_id, body, risk_id=None):
        required = ('expected_version','cause','impact','status','milestone_id','change_id','finance_ref',
                    'owner','due_date','mitigation_action','action_status','resolution_evidence','reason')
        fields(body,required)
        if not all(text(body[k]) for k in ('cause','impact','status','action_status','reason')):
            raise ManagementError('invalid_input')
        for k in ('milestone_id','change_id','finance_ref','owner','mitigation_action','resolution_evidence'):
            if body[k] is not None and not text(body[k]):
                raise ManagementError('invalid_input')
        day(body['due_date'],True)
        if body['status'] == 'closed' and not text(body['resolution_evidence']):
            raise ManagementError('resolution_evidence_required')
        with self.repository.transaction() as state:
            p = self.project(state,project_id)
            self.version(p,'forecast_version',body['expected_version'])
            old = p['risks'].get(risk_id) if risk_id else None
            if risk_id and old is None:
                raise ManagementError('not_found',404)
            if body['milestone_id'] is not None and body['milestone_id'] not in p['milestones']:
                raise ManagementError('invalid_reference')
            if body['change_id'] is not None and not any(c['id'] == body['change_id'] for c in p['changes']):
                raise ManagementError('invalid_reference')
            if body['finance_ref'] is not None and body['finance_ref'] not in p['calculations']:
                raise ManagementError('invalid_reference')
            rid = risk_id or ident()
            item = {k:deepcopy(body[k]) for k in required if k not in ('expected_version','reason')}
            p['forecast_version'] += 1
            return self.record_risk(p, rid, old, item, body['reason'])

    def record_risk(self, project, risk_id, previous, item, reason):
        timestamp = now()
        item.update(id=risk_id, created_at=previous['created_at'] if previous else timestamp, updated_at=timestamp)
        project['risks'][risk_id] = item
        self.change(project, 'risk:' + risk_id, 'record', previous, item, reason, item['resolution_evidence'])
        return deepcopy(item)

    def actual(self, project_id, body):
        fields(body,('expected_version','month','values','reason'),('evidence','comparison_basis'))
        if not isinstance(body['month'],str) or not text(body['reason']) or not isinstance(body['values'],dict) or not body['values'] or (body.get('evidence') is not None and not text(body['evidence'])):
            raise ManagementError('invalid_input')
        try:
            if datetime.strptime(body['month'],'%Y-%m').strftime('%Y-%m') != body['month']:
                raise ValueError()
        except ValueError:
            raise ManagementError('invalid_month') from None
        basis = body.get('comparison_basis', {})
        if not isinstance(basis, dict) or not basis.keys() <= body['values'].keys() or any(
            not text(account) or not valid_basis(item) for account, item in basis.items()
        ):
            raise ManagementError('invalid_comparison_basis')
        for account, value in body['values'].items():
            if not isinstance(value,dict) or set(value) != {'status','value'} or value['status'] not in ('missing','confirmed','unsupported'):
                raise ManagementError('invalid_actual')
            if value['status'] == 'confirmed':
                if (type(value['value']) is not int or value['value'] < 0
                        or (account in basis and not valid_amount(value['value']))):
                    raise ManagementError('invalid_actual')
            elif value['value'] is not None:
                raise ManagementError('invalid_actual')
        with self.repository.transaction() as state:
            p = self.project(state,project_id)
            self.version(p,'forecast_version',body['expected_version'])
            old = p['actuals'].get(body['month'])
            item = dict(month=body['month'],values=deepcopy(body['values']),evidence=body.get('evidence'))
            p['actuals'][body['month']] = item
            p.setdefault('actual_comparison', {})[body['month']] = dict(
                baseline_version=p['baseline_version'], basis=deepcopy(basis),
            )
            p['forecast_version'] += 1
            self.change(p,'actual:'+body['month'],'record',old,item,body['reason'],body.get('evidence'))
            return deepcopy(item)

    def calculate(self, project_id, body):
        fields(body, ('baseline_version', 'forecast_version', 'model', 'input'))
        if body['model'] != dev1_model.MODEL:
            raise ManagementError('unsupported_calculation', 422)
        if not isinstance(body['input'], dict):
            raise ManagementError('invalid_input')
        with self.repository.transaction() as state:
            p = self.project(state, project_id)
            self.version(p, 'baseline_version', body['baseline_version'])
            self.version(p, 'forecast_version', body['forecast_version'])
            if p['forecast'].get('finance_input') != body['input']:
                raise ManagementError('stale_result', 409)
            request = deepcopy(body['input'])
            try:
                reason = semantic_reason(request)
                if reason:
                    raise ManagementError(reason, 422)
                token = x1_session.binding(request)
                registration = p['registration']
                captured = p.get('registration_decision')
                source_matches = matches_registered_source(registration, request['plan'], token['source_version'])
                if captured:
                    source_matches = token['source_version'] == captured['calculation_binding']['source_version']
                if (token['site_id'] != registration['site'].get('id') or
                    token['plan_id'] != registration['plan_ref'] or
                    token['scenario_id'] != registration['scenario_ref'] or
                    not source_matches):
                    raise ManagementError('finance_binding_mismatch', 409)
                validate_finance_evidence(p, request)
                result = x1_session.calculate(request, token)
            except ManagementError:
                raise
            except (ValueError, TypeError, KeyError, AttributeError, IndexError):
                raise ManagementError('invalid_finance_input', 422) from None
            if result.get('status') == 'stale':
                raise ManagementError('stale_result', 409)
            binding = dict(project_id=project_id, baseline_version=p['baseline_version'],
                           forecast_version=p['forecast_version'], model_version=dev1_model.MODEL,
                           input_hash=sha256(json_value(request).encode('utf-8')).hexdigest(),
                           x1_binding=token)
            calculation = dict(id=ident(), binding=binding, input=request, result=result,
                               scope='scenario_only', actual_pf_eligibility='not_assessed',
                               distribution_eligibility='not_assessed', timestamp=now())
            p['calculations'][calculation['id']] = calculation
            self.change(p, 'calculation:'+calculation['id'], 'record', None, calculation, 'calculation')
            return deepcopy(calculation)

    def calculation(self, project_id, calculation_id, historical=False):
        with self.repository.read(project_id) as state:
            p = self.project(state,project_id)
            item = p['calculations'].get(calculation_id)
            if item is None:
                raise ManagementError('not_found',404)
            if not historical and (
                item['binding']['project_id'] != project_id
                or item['binding']['baseline_version'] != p['baseline_version']
                or item['binding']['forecast_version'] != p['forecast_version']
                or dev1_model.is_legacy_pre_simplification_result(item.get('result'), item.get('input'))
            ):
                raise ManagementError('stale_result',409)
            if not historical:
                validate_finance_evidence(p, item['input'])
            return deepcopy(item)
