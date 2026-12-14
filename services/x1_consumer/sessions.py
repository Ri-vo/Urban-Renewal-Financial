"""Bounded in-memory command store for offline X1/B2 sessions."""
from copy import deepcopy
from threading import Event, RLock
from time import monotonic
from uuid import uuid4
from services.data_adapter.service import digest
from .pipeline import Pipeline, ScreeningSnapshotChanged


class SessionError(ValueError):
    def __init__(self, code, status=400):
        super().__init__(code)
        self.code, self.status = code, status


class SessionStore:
    """One process only. IDs and operation keys are lifecycle guards, not authentication."""
    def __init__(self, factory, *, max_sessions=128, max_commands=512, max_jobs=64):
        self.factory = factory
        self.max_sessions, self.max_commands, self.max_jobs = max_sessions, max_commands, max_jobs
        self._sessions, self._commands, self._jobs, self._events, self._risk = {}, {}, {}, {}, {}
        self._risk_grid = {}
        self._rebinds = {}
        self._ax_review = {}
        self._stress = {}
        self._lock = RLock()
        self._inflight = {}
        from .p33 import ReverseOperations
        self.reverse = ReverseOperations(self)

    def create(self, case='synthetic', *, build=None):
        with self._lock:
            if len(self._sessions) >= self.max_sessions:
                raise SessionError('session_capacity',503)
            pipeline = self.factory(case) if build is None else build()
            view = pipeline.view()
            return self._insert(pipeline, view, rebindable=build is None and case in ('synthetic', 'manual', 'illustrative'))

    def _insert(self, pipeline, view, *, rebindable=False):
        """Register a server-owned, already validated pipeline while holding _lock."""
        if len(self._sessions) >= self.max_sessions:
            raise SessionError('session_capacity', 503)
        session_id = uuid4().hex
        self._sessions[session_id] = pipeline
        self._commands[session_id], self._jobs[session_id] = {}, {}
        self._events[session_id] = 0
        self._risk[session_id], self._stress[session_id] = {}, {}
        self._risk_grid[session_id] = {}
        if rebindable:
            self._rebinds[session_id] = {}
        return dict(session_id=session_id, event_version=0, view=view)

    def rebind(self, origin_id, origin_event, operation_id, selection, build, *, development=False):
        """Create once from the confirmed input event, with no mutation of the origin."""
        if (not isinstance(origin_id, str) or type(origin_event) is not int or origin_event < 0
                or not isinstance(operation_id, str) or not operation_id.strip() or len(operation_id) > 128):
            raise SessionError('invalid_rebind_request')
        with self._lock:
            origin = self._get(origin_id)
            if development:
                # Separate server-only approval receipts from synthetic-source rebinding.
                operations = self._rebinds.setdefault(('development', origin_id), {})
            else:
                operations = self._rebinds.get(origin_id)
            if operations is None:
                raise SessionError('rebind_origin_not_synthetic', 409)
            if self._events[origin_id] != origin_event:
                raise SessionError('rebind_origin_changed', 409)
            fingerprint = digest(dict(event=origin_event, selection=selection))
            previous = operations.get(operation_id)
            if previous is not None:
                previous_fingerprint, target_id = previous
                if previous_fingerprint != fingerprint:
                    raise SessionError('operation_id_conflict', 409)
                target = self.get(target_id)
                if target['event_version'] != 0:
                    raise SessionError('rebind_target_changed', 409)
                return target
            if len(operations) >= self.max_commands:
                raise SessionError('command_capacity', 503)
            target = self.create(build=lambda: build(deepcopy(origin.request)))
            operations[operation_id] = (fingerprint, target['session_id'])
            return target

    def get(self, session_id):
        with self._lock:
            return dict(session_id=session_id,event_version=self._events.get(session_id,0),view=self._get(session_id).view())

    def check_review_binding(self, original):
        """Include sequence and calculation state, which can change before the event advances."""
        if self.get(original['session_id']) != original:
            raise SessionError('risk_baseline_changed', 409)

    def ax_review_context(self, envelope, token):
        session_id = envelope['session_id']
        with self._lock:
            self.check_review_binding(envelope)
            state = self._ax_review.get(session_id)
            if state is not None and state['binding'] != envelope:
                self._ax_review.pop(session_id)
                state = None
            if token is not None and (state is None or state['token'] != token):
                raise SessionError('ax_context_expired', 409)
            return state

    def save_ax_review_context(self, envelope, previous, state):
        session_id = envelope['session_id']
        with self._lock:
            self.check_review_binding(envelope)
            if self._ax_review.get(session_id) is not previous:
                raise SessionError('ax_context_changed', 409)
            self._ax_review[session_id] = dict(deepcopy(state), binding=deepcopy(envelope))

    def detached_review_calculation(self, original):
        """Return a Finance view from a private Pipeline, without publishing any fields."""
        from services.review_ui.atlas_parcels import InventoryUnavailable
        session_id = original['session_id']
        with self._lock:
            self.check_review_binding(original)
            pipeline = self._get(session_id)
            if pipeline.pending is not None or pipeline.flow_pending is not None:
                return None, 'canonical_calculation_pending'
            detached = pipeline._execution_snapshot()
        try:
            ticket = detached.begin()
        except SessionError as error:
            return None, error.code
        except InventoryUnavailable:
            return None, 'pf_evidence_changed_or_unavailable'
        except (ValueError, KeyError, TypeError) as error:
            return None, str(error) if isinstance(error, ValueError) else 'invalid_finance_inputs'
        self._execute(detached, ticket)
        view = detached.view()
        if view['calculation_state'] != 'current':
            error = view['calculation_error']
            return None, (error.get('code') if isinstance(error, dict) else error) or 'calculation_failed'
        return view, None

    def _get(self, session_id):
        if session_id not in self._sessions:
            raise SessionError('session_not_found',404)
        return self._sessions[session_id]

    def delete(self, session_id):
        with self._lock:
            self._get(session_id)
            for storage in (self._sessions,self._commands,self._jobs,self._events,self._risk,self._risk_grid,self._stress):
                del storage[session_id]
            self._ax_review.pop(session_id, None)
            self._rebinds.pop(session_id, None)
            self._rebinds.pop(('development', session_id), None)
            self.reverse.remove(session_id)
            if hasattr(self, 'investment_exports'):
                self.investment_exports.remove(session_id)

    def compare(self, baseline_id, alternative_id, baseline_event, alternative_event):
        from .comparison import compare
        with self._lock:
            if (not isinstance(baseline_id,str) or not isinstance(alternative_id,str)
                    or type(baseline_event) is not int or type(alternative_event) is not int
                    or baseline_event<0 or alternative_event<0):
                raise SessionError('invalid_comparison_request')
            a,b=self.get(baseline_id),self.get(alternative_id)
            if baseline_event!=a['event_version'] or alternative_event!=b['event_version']:
                raise SessionError('comparison_snapshot_conflict',409)
            return dict(comparison=compare(a['view'],b['view']),
                baseline={k:a[k] for k in ('session_id','event_version')},
                alternative={k:b[k] for k in ('session_id','event_version')})

    def risk_baseline(self, session_id):
        from .risk import baseline_reference
        with self._lock:
            envelope = self.get(session_id)
            try:
                return baseline_reference(envelope)
            except (ValueError, KeyError, TypeError, AttributeError, IndexError):
                raise SessionError('risk_baseline_not_calculable', 409) from None

    def _check_risk_baseline(self, baseline):
        if (not isinstance(baseline, dict)
                or not isinstance(baseline.get('session_id'), str)
                or type(baseline.get('event_version')) is not int
                or not isinstance(baseline.get('run_id'), str)):
            raise SessionError('invalid_risk_baseline')
        session_id = baseline['session_id']
        envelope = self.get(session_id)
        if baseline['event_version'] != envelope['event_version']:
            raise SessionError('risk_baseline_changed', 409)
        from .risk import baseline_reference
        try:
            current = baseline_reference(envelope)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError):
            raise SessionError('risk_baseline_not_calculable', 409) from None
        try:
            same_run = digest(baseline) == digest(current)
        except (TypeError, ValueError):
            raise SessionError('invalid_risk_baseline') from None
        if not same_run:
            raise SessionError('risk_baseline_changed', 409)
        return envelope

    def get_risk(self, baseline, operation_id):
        with self._lock:
            session_id = self._check_risk_baseline(baseline)['session_id']
            if not isinstance(operation_id, str) or operation_id not in self._risk[session_id]:
                raise SessionError('risk_operation_not_found', 404)
            return deepcopy(self._risk[session_id][operation_id][1])

    def _prepare_risk_analytical_view(self, view, screening_service, *, use_expanded_sale_references):
        """Fetch one evidence bundle outside self._lock and prepare the Risk-only analytical baseline."""
        if not use_expanded_sale_references:
            return view, None
        from services.market_intelligence.sale_price_benchmark import load_evidence_bundle
        from .risk import prepare_expanded_reference_baseline
        bundle = load_evidence_bundle(view['source'], view['request']['plan'])
        return prepare_expanded_reference_baseline(view, screening_service, bundle=bundle)

    def run_risk(self, baseline, operation_id, variable, values, *, goal=None, row_id=None,
                 use_expanded_sale_references=False):
        """Run one axis off a current baseline; retries are scoped to that baseline.

        ``row_id`` names the sale-price row to vary (#299); omitted, the first row stays the target.
        """
        from .risk import (
            AXES, GOALS, axis, boundary_candidate, point_value, prepare_baseline,
            run_point, target_row,
        )
        if (not isinstance(operation_id, str) or not operation_id.strip() or len(operation_id) > 128
                or not isinstance(variable, str) or variable not in AXES
                or not isinstance(values, list) or not 0 < len(values) <= self.max_jobs
                or any(type(value) not in (int, str, type(None), bool) for value in values)
                or type(use_expanded_sale_references) is not bool
                or (goal is not None and (not isinstance(goal, dict) or set(goal) != {'metric', 'target'}
                    or not isinstance(goal['metric'], str) or goal['metric'] not in GOALS
                    or type(goal['target']) is not int
                    or (goal['metric'] == 'maximum_cash_deficit' and goal['target'] < 0)))
                or (row_id is not None and (variable != 'sale_price' or not isinstance(row_id, str)
                    or not row_id.strip() or len(row_id) > 128))):
            raise SessionError('invalid_risk_request')
        baseline, values, goal = deepcopy((baseline, values, goal))
        try:
            # Requests without a row or expanded references keep their previous fingerprint.
            fingerprint = digest(dict(
                variable=variable, values=values, goal=goal,
                **({} if row_id is None else {'row_id': row_id}),
                **({'use_expanded_sale_references': True} if use_expanded_sale_references else {}),
            ))
        except (ValueError, TypeError):
            raise SessionError('invalid_risk_request') from None
        with self._lock:
            envelope = self._check_risk_baseline(baseline)
            session_id = envelope['session_id']
            groups = self._risk[session_id]
            if operation_id in groups:
                previous, reply = groups[operation_id]
                if previous != fingerprint:
                    raise SessionError('operation_id_conflict', 409)
                return deepcopy(reply)
            if len(groups) >= self.max_commands:
                raise SessionError('command_capacity', 503)
            view = envelope['view']
            baseline_context = prepare_baseline(view)
            screening_service = self._get(session_id).screening_service
            reply = dict(baseline=baseline, operation_id=operation_id, variable=variable, goal=goal,
                         row_id=row_id, target_row=target_row(view['request'], variable, row_id),
                         state='calculating', points=None, boundary_candidate=None, scope='scenario_only')
            groups[operation_id] = (fingerprint, reply)

        try:
            active_view, ref_assumptions = self._prepare_risk_analytical_view(
                view, screening_service, use_expanded_sale_references=use_expanded_sale_references,
            )
        except SessionError:
            with self._lock:
                groups.pop(operation_id, None)
            raise
        except Exception:
            with self._lock:
                groups.pop(operation_id, None)
            raise SessionError('risk_baseline_not_calculable', 409) from None
        if ref_assumptions is not None:
            baseline_context = prepare_baseline(active_view)
            reply = dict(reply, target_row=target_row(active_view['request'], variable, row_id),
                         reference_assumptions=ref_assumptions)

        points, seen = [], {}
        unit = axis(variable, active_view['request'])[1]
        for index, value in enumerate(values):
            try:
                canonical = point_value(variable, value, unit)
            except ValueError:
                canonical = None
            if canonical is not None and canonical in seen:
                points.append(dict(run_id=None, value=value, baseline_value=seen[canonical],
                                   unit=unit, state='not_calculable', reason='duplicate_point',
                                   run=None, metrics=None, monthly_deficits=None))
                continue
            run_id = digest(dict(baseline_run_id=baseline['run_id'], operation_id=operation_id, index=index))
            point = run_point(active_view, screening_service, variable, value, run_id,
                              baseline_context=baseline_context, row_id=row_id)
            if canonical is not None:
                seen[canonical] = point['baseline_value']
            points.append(point)

        with self._lock:
            self._check_risk_baseline(baseline)
            reply = dict(reply, state='finished', points=points,
                         boundary_candidate=boundary_candidate(variable, points, goal))
            groups[operation_id] = (fingerprint, reply)
            return deepcopy(reply)

    def get_risk_grid(self, baseline, operation_id):
        with self._lock:
            session_id = self._check_risk_baseline(baseline)['session_id']
            if not isinstance(operation_id, str) or operation_id not in self._risk_grid[session_id]:
                raise SessionError('risk_operation_not_found', 404)
            return deepcopy(self._risk_grid[session_id][operation_id][1])

    def run_risk_grid(self, baseline, operation_id, sale_price_pcts, construction_cost_pcts, *,
                      deadline_seconds=30.0, use_expanded_sale_references=False):
        """Run a bounded 2D sensitivity grid (sale price % x construction cost %) off a current baseline.

        ``deadline_seconds`` is a cooperative batch deadline checked before starting each cell;
        it prevents additional cells from starting after the budget elapses without forcibly
        interrupting an already-running synchronous calculation.
        PF evidence integrity is validated at both batch entry and completion via ``_check_risk_baseline``.
        """
        from .risk import (
            GRID_MAX_AXIS_POINTS, GRID_MAX_CELLS, inspect_grid_axes, parse_grid_pct,
            prepare_baseline, run_grid_cell,
        )
        if (not isinstance(operation_id, str) or not operation_id.strip() or len(operation_id) > 128
                or not isinstance(sale_price_pcts, list) or not isinstance(construction_cost_pcts, list)
                or not 0 < len(sale_price_pcts) <= GRID_MAX_AXIS_POINTS
                or not 0 < len(construction_cost_pcts) <= GRID_MAX_AXIS_POINTS
                or len(sale_price_pcts) * len(construction_cost_pcts) > min(GRID_MAX_CELLS, self.max_jobs)
                or type(use_expanded_sale_references) is not bool):
            raise SessionError('invalid_risk_request')
        try:
            parsed_sale = [parse_grid_pct(value) for value in sale_price_pcts]
            parsed_cost = [parse_grid_pct(value) for value in construction_cost_pcts]
        except ValueError:
            raise SessionError('invalid_risk_request') from None
        if (len({dec for dec, _ in parsed_sale}) != len(parsed_sale)
                or len({dec for dec, _ in parsed_cost}) != len(parsed_cost)):
            raise SessionError('invalid_risk_request')

        sale_texts = [text for _, text in parsed_sale]
        cost_texts = [text for _, text in parsed_cost]
        baseline = deepcopy(baseline)
        try:
            fingerprint = digest(dict(
                kind='grid_2d',
                sale_price_pcts=sale_texts,
                construction_cost_pcts=cost_texts,
                **({'use_expanded_sale_references': True} if use_expanded_sale_references else {}),
            ))
        except (ValueError, TypeError):
            raise SessionError('invalid_risk_request') from None

        with self._lock:
            envelope = self._check_risk_baseline(baseline)
            session_id = envelope['session_id']
            groups = self._risk_grid[session_id]
            if operation_id in groups:
                previous, reply = groups[operation_id]
                if previous != fingerprint:
                    raise SessionError('operation_id_conflict', 409)
                return deepcopy(reply)
            if len(groups) >= self.max_commands:
                raise SessionError('command_capacity', 503)
            view = envelope['view']
            baseline_context = prepare_baseline(view)
            axes_info = inspect_grid_axes(view['request'])
            screening_service = self._get(session_id).screening_service
            reply = dict(
                baseline=baseline,
                operation_id=operation_id,
                scope='scenario_only',
                sale_price_pcts=sale_texts,
                construction_cost_pcts=cost_texts,
                axes=dict(sale_price=axes_info['sale_price'], construction_cost=axes_info['construction_cost']),
                state='calculating',
                cells=None,
                elapsed_ms=None,
            )
            groups[operation_id] = (fingerprint, reply)

        started = monotonic()
        cells = []
        try:
            active_view, ref_assumptions = self._prepare_risk_analytical_view(
                view, screening_service, use_expanded_sale_references=use_expanded_sale_references,
            )
            if ref_assumptions is not None:
                baseline_context = prepare_baseline(active_view)
                axes_info = inspect_grid_axes(active_view['request'])
                reply = dict(
                    reply,
                    axes=dict(sale_price=axes_info['sale_price'], construction_cost=axes_info['construction_cost']),
                    reference_assumptions=ref_assumptions,
                )

            cost_meta = axes_info['construction_cost']
            for row_idx, (sale_dec, sale_text) in enumerate(parsed_sale):
                for col_idx, (cost_dec, cost_text) in enumerate(parsed_cost):
                    run_id = digest(dict(
                        baseline_run_id=baseline['run_id'],
                        operation_id=operation_id,
                        row=row_idx,
                        col=col_idx,
                    ))
                    def _error_cell(reason):
                        return dict(
                            sale_price_pct=sale_text, construction_cost_pct=cost_text,
                            applied_construction_value=cost_meta['baseline_value'],
                            applied_construction_unit=cost_meta['unit'],
                            is_baseline=(sale_dec == 0 and cost_dec == 0), reused_baseline=False,
                            run_id=run_id, state='error', reason=reason, run=None, metrics=None,
                        )
                    if monotonic() - started > deadline_seconds:
                        cells.append(_error_cell('calculation_timeout'))
                        continue
                    try:
                        cell = run_grid_cell(
                            active_view, screening_service, sale_dec, cost_dec, run_id,
                            baseline_context=baseline_context, axes_info=axes_info,
                        )
                    except Exception:
                        cell = _error_cell('calculation_failed')
                    cells.append(cell)

            elapsed_ms = int((monotonic() - started) * 1000)
            with self._lock:
                self._check_risk_baseline(baseline)
                reply = dict(reply, state='finished', cells=cells, elapsed_ms=elapsed_ms)
                groups[operation_id] = (fingerprint, reply)
                return deepcopy(reply)
        except Exception:
            with self._lock:
                current = self._risk_grid.get(session_id, {}).get(operation_id)
                if current is not None and current[1].get('state') == 'calculating':
                    self._risk_grid[session_id].pop(operation_id, None)
            raise

    def run_report_risk(self, session_id, view, reference, variable, value, *, row_id=None):
        """Evaluate a single detached report point without publishing a Risk operation."""
        from .risk import prepare_baseline, run_point, target_row
        if (reference['origin'] != 'detached_report' or reference['session_binding']['session_id'] != session_id
                or reference['calculation_binding'] != view['result']['binding']
                or reference['calculation_sequence'] != view['request_sequence']):
            raise SessionError('risk_baseline_changed', 409)
        with self._lock:
            screening_service = self._get(session_id).screening_service
        run_id = digest(dict(baseline=reference, variable=variable, value=value, row_id=row_id))
        point = run_point(view, screening_service, variable, value, run_id,
                          baseline_context=prepare_baseline(view), row_id=row_id)
        return dict(baseline=reference, variable=variable, row_id=row_id,
                    target_row=target_row(view['request'], variable, row_id),
                    state='finished', points=[point], scope='scenario_only')

    def run_fixed_stress(self, baseline, operation_id, terms, *, automatic=False):
        from .fixed_stress import mark_automatic, run
        # Server-only provenance flag; the existing direct API retains its contract.
        if type(automatic) is not bool:
            raise SessionError('invalid_stress_request')
        if not isinstance(operation_id, str) or not operation_id.strip() or len(operation_id) > 128:
            raise SessionError('invalid_stress_request')
        try:
            fingerprint = digest(dict(baseline=baseline, terms=terms,
                                      **({'automatic': True} if automatic else {})))
        except (TypeError, ValueError):
            raise SessionError('invalid_stress_request') from None
        with self._lock:
            envelope = self._check_risk_baseline(baseline)
            sid = envelope['session_id']
            operations = self._stress[sid]
            if operation_id in operations:
                old, reply = operations[operation_id]
                if old != fingerprint:
                    raise SessionError('operation_id_conflict', 409)
                return deepcopy(reply)
            if len(operations) >= self.max_commands:
                raise SessionError('command_capacity', 503)
            pending = dict(contract='fixed-stress-1', baseline=deepcopy(baseline),
                           operation_id=operation_id, result=dict(state='calculating', reason=None))
            operations[operation_id] = (fingerprint, pending)
        try:
            try:
                result = run(envelope['view'], terms)
            except ValueError as error:
                reasons = {'stress_confirmation_required', 'stress_dependencies_unconfirmed',
                           'risk_baseline_not_calculable', 'no_eligible_sales_cash',
                           'shared_weights_cannot_isolate_stream', 'sale_start_or_link_unverified',
                           'receipts_before_sales_start', 'sale_start_horizon_overflow',
                           'shared_weight_tail_not_zero', 'rate_precision_unrepresentable',
                           'calendar_overflow'}
                reason = str(error) if str(error) in reasons else 'invalid_stress_input'
                state = 'not_applicable' if reason == 'no_eligible_sales_cash' else 'not_calculable'
                result = dict(state=state, reason=reason, overflow=[])
            except Exception:
                result = dict(state='error', reason='calculation_failed', overflow=[])
            guidance = {
                'no_eligible_sales_cash': 'Confirm whether a sales revenue stream exists.',
                'receipt_horizon_overflow': 'Establish a fully specified baseline horizon covering delayed receipts and recalculate.',
                'sale_start_horizon_overflow': 'Establish a fully specified baseline horizon covering the delayed sales start.',
                'shared_weights_cannot_isolate_stream': 'Confirm the linked streams or provide a separately supported exact schedule.',
                'shared_weight_tail_not_zero': 'Provide a supported receipt schedule that preserves all amounts.',
                'rate_precision_unrepresentable': 'Provide an exact supported construction pricing basis.',
                'missing_construction_cost': 'Provide a valid direct construction cost basis before running cost stress.',
                'missing_sales_revenue': 'Provide valid general-sale revenue before running receipt delay stress.',
                'missing_receipt_schedule': 'Provide a complete general-sale receipt schedule before running receipt delay stress.',
                'combined_cost_shock_unavailable': 'Combined stress requires a valid direct construction cost; run delay-only stress or supply construction cost.',
                'combined_delay_shock_unavailable': 'Combined stress requires valid general-sale revenue and receipt schedule; run cost-only stress or supply sales inputs.',
                'missing_combined_stress_inputs': 'Combined stress requires valid construction cost and general-sale receipt schedule inputs.',
                'calculation_failed': 'Retry with a new operation ID after checking the current run.',
            }
            if result['state'] != 'calculated':
                result['recovery'] = guidance.get(result.get('reason'), 'Review the current assumptions and inputs.')
            if result['state'] == 'calculated':
                if automatic:
                    # Record the actual origin before returning or caching the result.
                    mark_automatic(result)
                result['run_id'] = digest(dict(baseline=baseline, operation_id=operation_id,
                                               calculation=result['run_id']))
            reply = dict(pending, result=result)
            with self._lock:
                self._check_risk_baseline(baseline)
                operations[operation_id] = (fingerprint, deepcopy(reply))
                return reply
        except Exception:
            with self._lock:
                if (sid in self._stress and operation_id in self._stress[sid]
                        and self._stress[sid][operation_id][0] == fingerprint):
                    self._stress[sid].pop(operation_id, None)
            raise

    def command(self, session_id, body, *, market_price_resolver=None, pf_resolver=None, benchmark_resolver=None,
                sale_price_benchmark_resolver=None, wait_for=None):
        body = deepcopy(body)
        if not isinstance(body, dict) or not isinstance(body.get('operation_id'), str):
            raise SessionError('invalid_command')
        try:
            fingerprint = digest(body)
        except (TypeError, ValueError):
            raise SessionError('invalid_command') from None
        identity = (session_id, body['operation_id'])
        while True:
            with self._lock:
                self._get(session_id)
                pending = self._inflight.get(identity)
                if pending is None:
                    event = Event()
                    self._inflight[identity] = (fingerprint, event)
                    break
                if pending[0] != fingerprint:
                    raise SessionError('operation_id_conflict', 409)
            (wait_for or (lambda event: event.wait()))(pending[1])
        try:
            return self._command(session_id, body, market_price_resolver=market_price_resolver,
                                 pf_resolver=pf_resolver, benchmark_resolver=benchmark_resolver,
                                 sale_price_benchmark_resolver=sale_price_benchmark_resolver)
        finally:
            with self._lock:
                self._inflight.pop(identity, None)
                event.set()

    def _command(self, session_id, body, *, market_price_resolver=None, pf_resolver=None, benchmark_resolver=None,
                 sale_price_benchmark_resolver=None):
        # Prefetch market evidence outside the global session lock when edit/restore needs it (C6).
        market_bundle = None
        if isinstance(body, dict) and body.get('operation') in ('edit', 'restore') and isinstance(body.get('request'), dict):
            prefetch = None
            with self._lock:
                pipeline = self._get(session_id)
                if type(body.get('revision')) is int and body['revision'] == pipeline.revision:
                    candidate = body['request']
                    if body['operation'] == 'edit':
                        from services.market_intelligence.sale_price_benchmark import surviving_sale_price_benchmarks
                        try:
                            _, _, auto_targets = surviving_sale_price_benchmarks(pipeline.request, candidate)
                        except (KeyError, TypeError, AttributeError):
                            auto_targets = set()
                        from services.review_ui.project_review import needs_housing_mix
                        if (auto_targets or needs_housing_mix(pipeline.response, candidate)) and isinstance(candidate.get('plan'), dict):
                            prefetch = (deepcopy(pipeline.response), deepcopy(candidate['plan']))
                    elif isinstance(candidate.get('plan'), dict):
                        from services.review_ui.project_review import needs_housing_mix
                        if (isinstance(candidate.get('sale_price_benchmarks'), dict)
                                or needs_housing_mix(pipeline.response, candidate)):
                            prefetch = (deepcopy(pipeline.response), deepcopy(candidate['plan']))
            if prefetch is not None:
                from services.market_intelligence.sale_price_benchmark import load_finance_evidence_bundle
                market_bundle = load_finance_evidence_bundle(prefetch[0], prefetch[1])

        # Resolve the optional default outside the global lock. The command's revision
        # check below still guards the exact inputs used by the detached estimate.
        automatic_cost = None
        automatic_housing = None
        if isinstance(body, dict) and body.get('operation') in ('begin', 'calculate'):
            with self._lock:
                pipeline = self._get(session_id)
                project = pipeline.response.get('project_review') or {}
                envelope = (self.get(session_id) if body.get('revision') == pipeline.revision
                            and pipeline.screening_input is not None and project.get('catalog_id')
                            and pipeline.response['state'] in ('ready', 'missing_fields', 'partial')
                            and not project.get('identity_conflict')
                            and body.get('operation_id') not in self._commands[session_id] else None)
            if envelope is not None:
                from services.review_ui.project_review import needs_housing_mix, initialize_housing_mix
                from services.market_intelligence.sale_price_benchmark import (
                    finance_expected_row_ids, load_finance_evidence_bundle, needs_finance_sale_prices, populate_finance_sale_prices,
                )
                source, request = envelope['view']['source'], envelope['view']['request']
                expected_ids = finance_expected_row_ids(request)
                if needs_housing_mix(source, request) or needs_finance_sale_prices(source, request) or expected_ids:
                    bundle = load_finance_evidence_bundle(source, request['plan'])
                    initialized = initialize_housing_mix(source, request, bundle=bundle)
                    targets = expected_ids | {row['row_id'] for row in initialized['scenario'].get('price_rows') or []
                                              if isinstance(row, dict) and row.get('price_krw') is None}
                    priced, _ = populate_finance_sale_prices(
                        source, initialized, bundle=bundle, create_missing_rows=True,
                        target_row_ids=targets if initialized['scenario'].get('price_rows') else None,
                        refresh_stale=bool(expected_ids))
                    if priced != request:
                        automatic_housing = priced
                        envelope['view']['request'] = automatic_housing
                from services.ax.expected_finance import expected_total_assumption, _automatic_total
                try:
                    automatic_cost = expected_total_assumption(envelope)
                except (ValueError, TypeError, KeyError):
                    # Never retain an old automatic estimate as a fresh value after failure.
                    existing = envelope['view']['request']['finance'].get('cost_assumption') or {}
                    if _automatic_total(existing):
                        automatic_cost = dict(mode='unknown')

        calculation = None
        with self._lock:
            pipeline=self._get(session_id)
            if not isinstance(body,dict):
                raise SessionError('invalid_command')
            operation, key=body.get('operation'), body.get('operation_id')
            fields={'edit':{'request'}, 'restore':{'request'}, 'undo':set(), 'attach_screening':{'input','rule_id','mapping'},
                    'begin':set(), 'complete':{'job_id'}, 'cancel':{'job_id'}, 'calculate':set()}
            if pf_resolver is not None:
                fields['adopt_pf'] = {'selection', 'confirmed', 'confirmation_token'}
            if market_price_resolver is not None:
                fields['adopt_market_price'] = {'selection', 'confirmed', 'confirmation_token'}
            if benchmark_resolver is not None:
                fields['adopt_construction_benchmark'] = {'action', 'params'}
            if sale_price_benchmark_resolver is not None:
                fields['refresh_sale_price_benchmarks'] = set()
                fields['adopt_sale_price_benchmark'] = {
                    'row_id', 'expected_price_krw', 'expected_benchmark_level', 'expected_source_edition',
                }
            if (not isinstance(operation,str) or operation not in fields or not isinstance(key,str) or not key.strip() or len(key)>128
                    or set(body) != {'operation','operation_id','revision'} | fields[operation]
                    or type(body.get('revision')) is not int):
                raise SessionError('invalid_command')
            try:
                fingerprint=digest(body)
            except (ValueError,TypeError):
                raise SessionError('invalid_command') from None
            previous=self._commands[session_id].get(key)
            if previous is not None:
                if previous[0] != fingerprint:
                    raise SessionError('operation_id_conflict',409)
                return deepcopy(previous[1])
            if (len(self._commands[session_id]) >= self.max_commands
                    and operation not in ('complete', 'cancel', 'undo')):
                raise SessionError('command_capacity',503)
            try:
                pipeline._check(body['revision'])
                extra={}
                if operation=='edit':
                    pipeline.edit(body['revision'],body['request'],market_bundle=market_bundle)
                    self._jobs[session_id].clear()
                elif operation=='restore':
                    pipeline.restore(body['revision'],body['request'],market_bundle=market_bundle)
                    self._jobs[session_id].clear()
                elif operation == 'adopt_pf':
                    candidate = pf_resolver(self.get(session_id), body)
                    pipeline.adopt_pf(body['revision'], candidate)
                    self._jobs[session_id].clear()
                elif operation == 'adopt_market_price':
                    candidate = market_price_resolver(self.get(session_id), body)
                    pipeline.adopt_market_price(body['revision'], candidate)
                    self._jobs[session_id].clear()
                elif operation == 'adopt_construction_benchmark':
                    next_request = benchmark_resolver(self.get(session_id), body)
                    pipeline.adopt_construction_benchmark(body['revision'], next_request)
                    self._jobs[session_id].clear()
                elif operation in ('refresh_sale_price_benchmarks', 'adopt_sale_price_benchmark'):
                    next_request = sale_price_benchmark_resolver(self.get(session_id), body)
                    if not pipeline.refresh_sale_price_benchmarks(body['revision'], next_request):
                        reply = dict(session_id=session_id, event_version=self._events[session_id],
                                     operation_id=key, view=pipeline.view())
                        self._commands[session_id][key] = (fingerprint, deepcopy(reply))
                        return deepcopy(reply)
                    self._jobs[session_id].clear()
                elif operation=='undo':
                    pipeline.undo(body['revision'])
                    self._jobs[session_id].clear()
                elif operation=='attach_screening':
                    pipeline.attach_screening(body['revision'],body['input'],body['rule_id'],body['mapping'])
                    self._jobs[session_id].clear()
                elif operation=='begin':
                    if len(self._jobs[session_id]) >= self.max_jobs:
                        raise SessionError('job_capacity',503)
                    ticket=pipeline.begin(automatic_cost=automatic_cost, automatic_housing=automatic_housing) if automatic_housing is not None else (pipeline.begin(automatic_cost=automatic_cost) if automatic_cost is not None else pipeline.begin())
                    job_id=uuid4().hex
                    self._jobs[session_id][job_id]=ticket
                    extra={'job_id':job_id}
                elif operation in ('complete','cancel'):
                    job_id=body['job_id']
                    if not isinstance(job_id,str) or job_id not in self._jobs[session_id]:
                        raise SessionError('job_not_found',409)
                    ticket=self._jobs[session_id][job_id]
                    if not pipeline.is_pending(ticket):
                        del self._jobs[session_id][job_id]
                        raise SessionError('outdated_job',409)
                    if operation=='cancel':
                        pipeline.abort(ticket,'calculation_cancelled')
                    else:
                        calculation = ticket
                    if calculation is None:
                        self._jobs[session_id].clear()
                elif operation=='calculate':
                    ticket=pipeline.begin(automatic_cost=automatic_cost, automatic_housing=automatic_housing) if automatic_housing is not None else (pipeline.begin(automatic_cost=automatic_cost) if automatic_cost is not None else pipeline.begin())
                    calculation = ticket
            except SessionError:
                raise
            except ValueError as error:
                code=str(error)
                allowed={'revision_conflict','no_undo_history','screening_attachment_required',
                         'explicit_screening_mapping_required','invalid_screening_attachment',
                         'plan_identity_not_editable','source_state_requires_explicit_refresh_or_fallback_selection',
                         'restore_requires_new_session'}
                raise SessionError(code if code in allowed or code.startswith('project_schedule_') else 'invalid_session_input',
                                   409 if code=='revision_conflict' else 422) from None
            except (KeyError,TypeError,AttributeError):
                raise SessionError('invalid_session_input',422) from None
            if calculation is not None:
                detached = pipeline._execution_snapshot()
            else:
                return self._record_command(session_id, key, fingerprint, extra)

        # Run Finance, Screening acceptance and external evidence checks on an owned
        # snapshot. Mutations, cancellation and unrelated sessions remain available.
        self._execute(detached, calculation)
        with self._lock:
            if self._get(session_id) is not pipeline or not pipeline.is_pending(calculation):
                raise SessionError('outdated_job', 409)
            # Calculation owns these output fields, never the canonical inputs
            # or the Undo history retained by the session.
            for field in ('pending', 'current', 'flow_pending', 'screening_result', 'calculation_error'):
                setattr(pipeline, field, getattr(detached, field))
            self._jobs[session_id].clear()
            return self._record_command(session_id, key, fingerprint, extra)

    def _record_command(self, session_id, key, fingerprint, extra):
        pipeline = self._get(session_id)
        self._events[session_id]+=1
        self._risk[session_id].clear()
        self._stress[session_id].clear()
        result=dict(session_id=session_id,event_version=self._events[session_id],operation_id=key,view=pipeline.view(),**extra)
        self._commands[session_id][key]=(fingerprint,deepcopy(result))
        return result

    @staticmethod
    def _execute(pipeline,ticket):
        try:
            reply=Pipeline.execute(ticket,pipeline.screening_service)
            if not pipeline.accept(reply):
                pipeline.abort(ticket,'calculation_snapshot_changed')
        except ScreeningSnapshotChanged:
            pipeline.abort(ticket,'calculation_snapshot_changed')
        except Exception:
            # Stable UI state, no raw exception or partial/previous numbers in a reply.
            pipeline.abort(ticket,'calculation_failed')
