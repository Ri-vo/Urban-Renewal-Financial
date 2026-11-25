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
        project['changes'].append(dict(id=ident(), project_id=project['id'], entity=entity, field=field,
            previous=deepcopy(previous), new=deepcopy(new), baseline_version=project['baseline_version'],
            forecast_version=project['forecast_version'], reason=reason, evidence=evidence,
            impacts=deepcopy(impacts or []), timestamp=now()))

    @staticmethod
    def version(project, key, expected):
        if type(expected) is not int or expected != project[key]:
            raise ManagementError('version_conflict', 409)

    @staticmethod
    def view(p):
        result = deepcopy(p)
        result.pop('changes')
        result['calculations'] = {key: {'id': key, 'binding': item['binding'],
            'status': 'current' if item['binding']['baseline_version'] == p['baseline_version'] and item['binding']['forecast_version'] == p['forecast_version'] else 'stale'}
            for key, item in p['calculations'].items()}
        return result

    def history(self, project_id):
        with self.repository.transaction() as state:
            return deepcopy(self.project(state, project_id)['changes'])

    def register(self, body):
        required = ('proposal_id','site','plan_ref','scenario_ref','source_snapshot','provenance','management_start_date','baseline')
        fields(body, required, ('owner',))
        if not all(text(body[k]) for k in ('proposal_id','plan_ref','scenario_ref')) or not all(isinstance(body[k], dict) and body[k] for k in ('site','source_snapshot','provenance','baseline')):
            raise ManagementError('invalid_input')
        if body.get('owner') is not None and not text(body['owner']):
            raise ManagementError('invalid_input')
        day(body['management_start_date'])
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
            state['projects'][p['id']] = p
            state['proposals'][body['proposal_id']] = p['id']
            self.change(p,'project','registration',None,body,'registration')
            return self.view(p), True

    def get(self, project_id):
        with self.repository.transaction() as state:
            return self.view(self.project(state, project_id))

    def listing(self, proposal_id=None):
        with self.repository.transaction() as state:
            values = state['projects'].values()
            return [self.view(p) for p in values if proposal_id is None or p['registration']['proposal_id'] == proposal_id]

    def baseline(self, project_id, version):
        with self.repository.transaction() as state:
            p = self.project(state, project_id)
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
            item.update(id=rid, created_at=old['created_at'] if old else now(), updated_at=now())
            p['risks'][rid] = item
            p['forecast_version'] += 1
            self.change(p,'risk:'+rid,'record',old,item,body['reason'],body['resolution_evidence'])
            return deepcopy(item)

    def actual(self, project_id, body):
        fields(body,('expected_version','month','values','reason'),('evidence',))
        if not isinstance(body['month'],str) or not text(body['reason']) or not isinstance(body['values'],dict) or not body['values'] or (body.get('evidence') is not None and not text(body['evidence'])):
            raise ManagementError('invalid_input')
        try:
            if datetime.strptime(body['month'],'%Y-%m').strftime('%Y-%m') != body['month']:
                raise ValueError()
        except ValueError:
            raise ManagementError('invalid_month') from None
        for value in body['values'].values():
            if not isinstance(value,dict) or set(value) != {'status','value'} or value['status'] not in ('missing','confirmed','unsupported'):
                raise ManagementError('invalid_actual')
            if value['status'] == 'confirmed':
                if type(value['value']) is not int or value['value'] < 0:
                    raise ManagementError('invalid_actual')
            elif value['value'] is not None:
                raise ManagementError('invalid_actual')
        with self.repository.transaction() as state:
            p = self.project(state,project_id)
            self.version(p,'forecast_version',body['expected_version'])
            old = p['actuals'].get(body['month'])
            item = dict(month=body['month'],values=deepcopy(body['values']),evidence=body.get('evidence'))
            p['actuals'][body['month']] = item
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
                if (token['site_id'] != registration['site'].get('id') or
                    token['plan_id'] != registration['plan_ref'] or
                    token['scenario_id'] != registration['scenario_ref'] or
                    not matches_registered_source(registration, request['plan'], token['source_version'])):
                    raise ManagementError('finance_binding_mismatch', 409)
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
        with self.repository.transaction() as state:
            p = self.project(state,project_id)
            item = p['calculations'].get(calculation_id)
            if item is None:
                raise ManagementError('not_found',404)
            if not historical and (item['binding']['project_id'] != project_id or item['binding']['baseline_version'] != p['baseline_version'] or item['binding']['forecast_version'] != p['forecast_version']):
                raise ManagementError('stale_result',409)
            return deepcopy(item)
