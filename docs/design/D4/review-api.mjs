// Read/selection-only design harness. No Finance calculation or Live acquisition.
export const cases = ['mock', 'recorded', 'empty', 'auth_error', 'timeout', 'source_failure', 'stale', 'version_changed'];
export const axes = ['catalog', 'official_identity', 'spatial', 'administrative_edition', 'legal_applicability', 'finance_input', 'scenario'];
const states = ['ready', 'empty', 'partial', 'auth_error', 'timeout', 'malformed_response', 'missing_fields', 'stale', 'version_changed', 'source_failure', 'disabled', 'unsupported'];
const claimStates = ['eligible', 'limited', 'blocked', 'unknown', 'not_tested'];
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const string = value => typeof value === 'string' && value.length > 0;
const hash = value => typeof value === 'string' && /^[a-f0-9]{64}$/.test(value);
const sessionId = value => typeof value === 'string' && /^[a-f0-9]{32}$/.test(value);
const counter = value => Number.isSafeInteger(value) && value >= 0;
const check = (value, code = 'invalid_response') => { if (!value) throw Error(code); };

export function selectable(source) {
  return !!source && ['ready', 'partial', 'missing_fields'].includes(source.state) && !!source.records?.length;
}

export function validateSource(source) {
  check(object(source) && source.contract_version === 'b1-data-v1' && source.source === 'sites');
  check(['mock', 'recorded', 'live'].includes(source.mode) && states.includes(source.state));
  check(hash(source.snapshot_id) && string(source.source_version));
  check(object(source.freshness) && string(source.freshness.retrieval) && string(source.freshness.reference));
  check(Array.isArray(source.limitations) && source.limitations.every(item => typeof item === 'string'));
  check(source.records === null || Array.isArray(source.records));
  const ids = new Set();
  for (const site of source.records ?? []) {
    check(object(site) && string(site.site_id) && string(site.version) && object(site.fields));
    check(!ids.has(site.site_id)); ids.add(site.site_id);
    for (const field of Object.values(site.fields)) {
      check(object(field) && Object.hasOwn(field, 'value') && object(field.evidence) && string(field.evidence.status));
      for (const name of ['reference_date', 'retrieved_at', 'unit', 'spatial_scope']) {
        check(field.evidence[name] == null || typeof field.evidence[name] === 'string');
      }
    }
  }
  check(source.total_count == null || counter(source.total_count));
  return source;
}

export function validateInspection(reply, requestedCase) {
  check(object(reply) && reply.contract_version === 'review-source-1' && reply.fixture_case === requestedCase);
  check(typeof reply.simulated === 'boolean' && reply.financial_mapping_verified === false);
  const source = validateSource(reply.response), view = reply.view;
  check(object(view) && view.snapshot_id === source.snapshot_id && view.source_version === source.source_version);
  check(view.mode === source.mode && view.state === source.state && view.can_select === selectable(source));
  check((source.records === null) === (view.sites === null));
  check(Array.isArray(view.sites ?? []) && JSON.stringify((view.sites ?? []).map(s => [s.site_id, s.version])) === JSON.stringify((source.records ?? []).map(s => [s.site_id, s.version])));
  if (source.fallback != null) validateSource(source.fallback);
  check((source.fallback?.snapshot_id ?? null) === (view.fallback?.snapshot_id ?? null));
  return reply;
}

export function validateSelection(reply, expected) {
  check(object(reply) && sessionId(reply.session_id) && counter(reply.event_version));
  const view = reply.view, selection = reply.source_selection, { source, site, body, originalState } = expected;
  check(object(view) && object(selection), 'binding_mismatch');
  for (const key of Object.keys(body)) check(selection[key] === body[key], 'binding_mismatch');
  check(selection.selected_mode === source.mode && selection.original_state === originalState && selection.mapping_verified === false, 'binding_mismatch');
  check(view.snapshot_id === source.snapshot_id && view.mode === source.mode && view.source_state === source.state, 'binding_mismatch');
  check(view.mapping?.site_id === site.site_id && view.mapping.site_version === site.version && view.mapping.snapshot_id === source.snapshot_id && view.mapping.plan_site_id === site.site_id, 'binding_mismatch');
  check(view.source?.snapshot_id === source.snapshot_id && view.source.mode === source.mode && view.source.records?.length === 1 && view.source.records[0].site_id === site.site_id && view.source.records[0].version === site.version, 'binding_mismatch');
  check(view.request?.plan?.site_id === site.site_id && view.request.scenario?.site_id === site.site_id, 'binding_mismatch');
  check(view.legal_status === 'needs_expert' && view.mapping_verified === false && view.finance_is_legal_approval === false && view.actual_project_verified === false, 'unsafe_claim');
  const claim = view.claim_boundary;
  check(claim?.version === 'x1-claim-boundary-1' && claim.legal_rule_active === false && claim.legal_threshold === null, 'unsafe_claim');
  check(claim.source_snapshot === source.snapshot_id && claim.mode === source.mode && claim.source_state === source.state && claim.plan_version === view.request.plan.version, 'binding_mismatch');
  for (const key of axes) {
    const axis = claim.axes?.[key];
    check(object(axis) && claimStates.includes(axis.state) && string(axis.reason) && string(axis.scope) && string(axis.next_action));
    check(Array.isArray(axis.source) && Array.isArray(axis.as_of) && axis.as_of.every(date => typeof date === 'string'));
  }
  return reply;
}

export function fieldText(field) {
  if (!field || field.value == null) return '미확인 · 0 아님';
  const value = typeof field.value === 'string' ? field.value : JSON.stringify(field.value);
  return value + (field.evidence?.unit ? ' ' + field.evidence.unit : ' · 단위 미확인');
}

export function createReviewController({ send = globalThis.fetch, onChange = () => {}, timeoutMs = 10000 } = {}) {
  let generation = 0, abort = null, owned = null;
  let value = { loading: false, error: null, inspection: null, source: null, selected: null, fallback: false, session: null, uncertainCreation: false };
  const publish = patch => { value = { ...value, ...patch }; onChange(value); };
  const advance = () => { abort?.abort(); abort = new AbortController(); return ++generation; };
  async function request(path, options = {}) {
    const deadline = new AbortController();
    const cancel = () => deadline.abort();
    options.signal?.addEventListener('abort', cancel, { once: true });
    if (options.signal?.aborted) cancel();
    const timer = setTimeout(cancel, timeoutMs);
    try {
      const response = await send(path, { ...options, signal: deadline.signal, headers: { 'Content-Type': 'application/json' } });
      const body = await response.json();
      if (!response.ok) throw Error(typeof body.error === 'string' ? body.error : 'http_error');
      return body;
    } catch (error) {
      if (deadline.signal.aborted) throw Error(options.signal?.aborted ? 'cancelled' : 'transport_timeout');
      throw error;
    } finally {
      clearTimeout(timer); options.signal?.removeEventListener('abort', cancel);
    }
  }
  async function release(id) {
    if (!sessionId(id)) return;
    try { await request('/api/x1/sessions/' + id, { method: 'DELETE' }); }
    catch { /* Known destination may already be gone; never guess another ID. */ }
  }
  async function retire() { const previous = owned; owned = null; if (previous) await release(previous); }
  const api = {
    get state() { return value; },
    async inspect(caseName) {
      check(cases.includes(caseName), 'invalid_source_case');
      const token = advance(), signal = abort.signal;
      publish({ loading: true, error: null, inspection: null, source: null, selected: null, session: null, fallback: false, uncertainCreation: false });
      await retire();
      if (token !== generation) return;
      try {
        const reply = validateInspection(await request('/api/review/source?case=' + caseName, { signal }), caseName);
        if (token !== generation) return;
        publish({ loading: false, inspection: reply, source: reply.response });
      } catch (error) { if (token === generation) publish({ loading: false, error: error.message }); }
    },
    async useFallback() {
      check(selectable(value.inspection?.response.fallback), 'fallback_not_selectable');
      advance(); const source = value.inspection.response.fallback;
      publish({ source, selected: null, session: null, fallback: true, error: null, loading: false });
      await retire();
    },
    async select(id) {
      check(selectable(value.source), 'source_not_selectable');
      check(value.source.records.some(site => site.site_id === id), 'selected_site_not_found');
      advance(); publish({ selected: id, session: null, error: null, loading: false, uncertainCreation: false }); await retire();
    },
    async clearSelection() {
      advance(); publish({ selected: null, session: null, error: null, loading: false }); await retire();
    },
    async connect(confirmed) {
      check(confirmed === true, 'explicit_assumed_mapping_required');
      check(selectable(value.source) && value.selected, 'source_not_selectable');
      const { source, inspection, fallback, selected } = value;
      const site = source.records.find(item => item.site_id === selected);
      const body = { source_case: inspection.fixture_case, source_snapshot: source.snapshot_id, site_id: site.site_id, use_fallback: fallback, confirm_assumptions: true };
      const expected = { source, site, body, originalState: inspection.response.state };
      const token = advance(), signal = abort.signal;
      publish({ loading: true, session: null, error: null, uncertainCreation: false }); await retire();
      if (token !== generation) return;
      try {
        const reply = validateSelection(await request('/api/review/sessions', { method: 'POST', body: JSON.stringify(body), signal }), expected);
        if (token !== generation) { await release(reply.session_id); return; }
        owned = reply.session_id; publish({ loading: false, session: reply });
      } catch (error) { if (token === generation) publish({ loading: false, error: error.message, uncertainCreation: true }); }
    },
    async dispose() {
      advance(); publish({ loading: false, error: null, inspection: null, source: null, selected: null, session: null, fallback: false, uncertainCreation: false }); await retire();
    },
  };
  return api;
}
