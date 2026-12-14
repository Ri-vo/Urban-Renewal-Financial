"""Candidate B1 -> B2 -> DEV1 consumer; legal and financial claims stay separate."""
from copy import copy, deepcopy
from services.data_adapter.service import digest
from services.screening_adapter.service import CONTRACT_VERSION
from .session import Session


class ScreeningSnapshotChanged(ValueError):
    pass


GEOGRAPHIC_METHOD = 'user_assumption_with_market_observation'


def verify_saved_evidence(view, *, pf_loader=None, market_snapshot=None, market_bundle=None):
    """저장본 복원(#317)의 대상별 근거 판정. 통과는 None, 실패는 사유 코드.

    PF는 계산 전 재검증(validate_bound)과 같은 대상 판정을, 승인 시장가격은 적용된 근거 확인
    (`verify_applied`)을, 공유 분양가 기준가는 `verify_applied_benchmark`를 쓴다.
    """
    from services.review_ui import pf_adoption
    from services.review_ui.atlas_parcels import InventoryUnavailable
    from services.market_intelligence.adoption import verify_applied
    from services.market_intelligence.sale_price_benchmark import load_evidence_bundle, verify_applied_benchmark
    from .session import _price_adoptions
    from .sessions import SessionError
    pf = {}
    for target, value in pf_adoption.bound_values(view):
        try:
            pf_adoption.validate_bound_target(view, target, value, loader=pf_loader or pf_adoption.lookup)
            pf[target] = None
        except SessionError as error:
            pf[target] = error.code
        except InventoryUnavailable:
            pf[target] = 'pf_evidence_database_unavailable'
        except (KeyError, TypeError, ValueError, AttributeError):
            pf[target] = 'pf_evidence_changed'
    prices = {}
    envelope = {'session_id': 'restore', 'event_version': 0, 'view': view}
    for row_id, record in _price_adoptions(view['request']).items():
        if not isinstance(record, dict) or record.get('row_id') != row_id:
            prices[row_id] = 'market_adoption_row_mismatch'
        elif record.get('method') == GEOGRAPHIC_METHOD:
            prices[row_id] = 'market_observation_reverification_unsupported'
        else:
            try:
                prices[row_id] = verify_applied(envelope, record, snapshot=market_snapshot)
            except InventoryUnavailable:
                prices[row_id] = 'market_snapshot_unavailable'
            except (KeyError, TypeError, ValueError, ArithmeticError):
                prices[row_id] = 'market_evidence_changed'
    benchmarks = {}
    bench_meta = view['request'].get('sale_price_benchmarks')
    bench_rows = bench_meta.get('rows') if isinstance(bench_meta, dict) and isinstance(bench_meta.get('rows'), dict) else {}
    if bench_rows:
        bundle = market_bundle if market_bundle is not None else load_evidence_bundle(view['source'], view['request']['plan'])
        for row_id, record in bench_rows.items():
            try:
                benchmarks[row_id] = verify_applied_benchmark(view['source'], view['request'], row_id, record, bundle=bundle)
            except InventoryUnavailable:
                benchmarks[row_id] = 'market_snapshot_unavailable'
            except (KeyError, TypeError, ValueError, ArithmeticError):
                benchmarks[row_id] = 'market_evidence_changed'
    return {'pf': pf, 'prices': prices, 'benchmarks': benchmarks}


class Pipeline(Session):
    """Server-owned B2 service plus one explicitly mapped, copied screening snapshot."""
    def __init__(self, response, request, mapping, screening_service, *, trusted_pf=False):
        super().__init__(response, request, mapping, trusted_pf=trusted_pf)
        self.screening_service = screening_service
        self._clear_screening()

    def _clear_screening(self):
        self.screening_input = self.screening_mapping = self.rule_id = None
        self.screening_result = self.flow_pending = None

    def attach_screening(self, expected_revision, payload, rule_id, mapping):
        self._check(expected_revision)
        payload, mapping = deepcopy((payload, mapping))
        if not isinstance(rule_id, str) or not rule_id or not isinstance(payload, dict):
            raise ValueError('invalid_screening_attachment')
        expected = dict(source_site_id=self.mapping['site_id'],
            source_site_version=self.mapping['site_version'], source_snapshot=self.response['snapshot_id'],
            plan_site_id=self.request['plan']['site_id'], plan_version=self.request['plan']['version'],
            screening_site_id=payload.get('site_id'), screening_site_version=payload.get('site_version'),
            screening_plan_version=payload.get('plan_version'))
        if (not isinstance(mapping, dict) or set(mapping) != {*expected, 'basis'}
                or not isinstance(mapping['basis'], str) or not mapping['basis'].strip()
                or any(type(mapping[k]) is not type(v) or mapping[k] != v for k,v in expected.items())
                or any(not isinstance(payload.get(k), str) or not payload[k]
                       for k in ('site_id','site_version','plan_version'))):
            raise ValueError('explicit_screening_mapping_required')
        # Mapping is an assumption/attestation, never a cadastral or legal verification.
        self.screening_input, self.rule_id, self.screening_mapping = payload, rule_id, mapping
        self.revision += 1
        self.pending = self.current = self.screening_result = self.flow_pending = None
        self.calculation_error = None

    def edit(self, expected_revision, replacement, *, market_bundle=None):
        super().edit(expected_revision, replacement, market_bundle=market_bundle)
        self._clear_screening()

    def restore(self, expected_revision, saved, *, verify=None, market_bundle=None):
        checker = verify or (lambda view: verify_saved_evidence(view, market_bundle=market_bundle))
        super().restore(expected_revision, saved, verify=checker, market_bundle=market_bundle)
        self._clear_screening()

    def adopt_pf(self, expected_revision, candidate):
        super().adopt_pf(expected_revision, candidate)
        self.screening_result = self.flow_pending = None

    def adopt_market_price(self, expected_revision, candidate):
        super().adopt_market_price(expected_revision, candidate)
        self.screening_result = self.flow_pending = None

    def adopt_construction_benchmark(self, expected_revision, replacement):
        super().adopt_construction_benchmark(expected_revision, replacement)
        self._clear_screening()

    def refresh_sale_price_benchmarks(self, expected_revision, replacement):
        changed = super().refresh_sale_price_benchmarks(expected_revision, replacement)
        if changed:
            self.screening_result = self.flow_pending = None
        return changed

    def undo(self, expected_revision):
        if super().undo(expected_revision):
            self.screening_result = self.flow_pending = None
        else:
            self._clear_screening()

    def _execution_snapshot(self):
        """Owned calculation inputs, without the unused Undo history."""
        snapshot = copy(self)
        snapshot.__dict__ = deepcopy({key: value for key, value in vars(self).items()
                                      if key not in ('screening_service', 'history')})
        snapshot.screening_service = self.screening_service
        snapshot.history = []
        return snapshot

    def begin(self, *, automatic_cost=None, automatic_housing=None):
        from services.review_ui.pf_adoption import validate_calculation_bound
        validate_calculation_bound(self.view())
        if self.screening_input is None:
            raise ValueError('screening_attachment_required')
        screening_binding=self.screening_service.snapshot_binding(self.screening_input,self.rule_id)
        if automatic_housing is not None or (automatic_cost is not None and automatic_cost != self.request['finance'].get('cost_assumption')):
            # Apply server-owned defaults before binding the ticket.
            replacement = deepcopy(automatic_housing if automatic_housing is not None else self.request)
            plan_changed = replacement['plan'] != self.request['plan']
            if plan_changed:
                replacement['plan']['version'] = self.request['plan']['version'] + 1
                replacement['scenario']['plan_version'] = replacement['plan']['version']
            if automatic_cost is not None:
                replacement['finance']['cost_assumption'] = automatic_cost
            replacement['scenario']['version'] += 1
            self._record_edit(replacement, scenario_only=not plan_changed)
            if plan_changed:
                # Automatic housing composition changes the finance plan, not the
                # independently attached screening input or its source binding.
                # Rebind only the finance-plan side of the existing association.
                self.screening_mapping = dict(self.screening_mapping,
                                              plan_version=self.request['plan']['version'])
        finance_ticket = super().begin()
        # Session.begin already owns the finance ticket's input copy.
        ticket = dict(finance=finance_ticket, **deepcopy(dict(screening_input=self.screening_input,
                      rule_id=self.rule_id, screening_mapping=self.screening_mapping,
                      screening_expected_binding=screening_binding)))
        self.flow_pending = digest(ticket)
        self.screening_result = None
        return ticket

    @staticmethod
    def execute(ticket, screening_service):
        screening=screening_service.evaluate(ticket['screening_input'],ticket['rule_id'])
        if screening['binding']!=ticket['screening_expected_binding']:
            raise ScreeningSnapshotChanged('screening_snapshot_changed')
        return dict(flow_hash=digest(ticket), finance=Session.execute(ticket['finance']),screening=screening)

    def is_pending(self, ticket):
        return self.flow_pending is not None and digest(ticket)==self.flow_pending

    def abort(self, ticket, code):
        if code not in ('calculation_failed','calculation_cancelled','calculation_snapshot_changed'):
            raise ValueError('invalid_calculation_error')
        if not self.is_pending(ticket):
            return False
        self.pending = self.current = self.flow_pending = self.screening_result = None
        self.calculation_error = dict(code=code,retryable=True)
        return True

    def accept(self, reply):
        from services.review_ui.pf_adoption import validate_calculation_bound
        validate_calculation_bound(self.view())
        if (not isinstance(reply, dict) or self.flow_pending is None
                or reply.get('flow_hash') != self.flow_pending or self.screening_input is None):
            return False
        response = reply.get('screening')
        if not isinstance(response, dict) or response.get('contract_version') != CONTRACT_VERSION:
            return False
        # Recheck actual server rules/input, so forged numeric fields are never consumed.
        guarded = self.screening_service.accept(response, self.screening_input, self.rule_id)
        if guarded['state'] == 'stale' or 'invalid_response_binding' in guarded['errors']:
            return False
        finance = reply.get('finance')
        if not isinstance(finance, dict) or not super().accept(finance):
            return False
        self.screening_result = deepcopy(guarded)
        self.flow_pending = None
        return True

    def view(self):
        value = super().view()
        value.update(deepcopy(dict(screening=self.screening_result, screening_mapping=self.screening_mapping,
            screening_input=self.screening_input, rule_id=self.rule_id,
            screening_state=self.screening_result['state'] if self.screening_result else 'needs_data',
            legal_status='needs_expert', mapping_verified=False,
            finance_is_legal_approval=False, actual_project_verified=False)))
        from .claims import claim_boundary
        value['claim_boundary'] = claim_boundary(value)
        if value['result'] is not None:
            from services.review_ui.pf_adoption import validate_calculation_bound
            from services.review_ui.atlas_parcels import InventoryUnavailable
            from .sessions import SessionError
            try:
                validate_calculation_bound(value)
            except (SessionError, InventoryUnavailable):
                from .finance_safety import derive_calculation_status, finance_safety
                value.update(result=None, calculation_state='stale', calculation_error='pf_evidence_changed_or_unavailable')
                value['calculation_status'] = derive_calculation_status(value)
                value['finance_safety'] = finance_safety(value)
                value['claim_boundary'] = claim_boundary(value)
        return value
