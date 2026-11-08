/* Pure UI boundary helpers; never calculate financial outputs in the browser. */
(function(root) {
  'use strict';
  const VERSION = 'review-ui-1';
  const CLAIM_VERSION='x1-claim-boundary-1', FINANCE_SAFETY_VERSION='x1-finance-safety-1';
  const CLAIM_AXES=['catalog','official_identity','spatial','administrative_edition','legal_applicability','finance_input','scenario'];
  function boundary(envelope) {
    const v=envelope?.view,c=v?.claim_boundary;
    if (!c || c.version!==CLAIM_VERSION || c.source_snapshot!==v.snapshot_id ||
        c.plan_version!==v.request?.plan?.version || c.legal_rule_active!==false || c.legal_threshold!==null ||
        !CLAIM_AXES.every(k=>c.axes?.[k] && ['eligible','limited','blocked','unknown','not_tested'].includes(c.axes[k].state))) return null;
    return c;
  }
  function financeSupport(envelope) {
    const s=envelope?.view?.finance_safety;
    return s?.version===FINANCE_SAFETY_VERSION && s.semantic_validation==='not_assessed' &&
      ['limited','not_calculable'].includes(s.support) && typeof s.reason==='string' &&
      Array.isArray(s.unsupported) && s.unsupported.every(x=>typeof x==='string') &&
      Array.isArray(s.warnings) && s.warnings.every(x=>typeof x==='string') && typeof s.next_action==='string' &&
      s.distribution_eligibility==='not_assessed' && s.actual_pf_eligibility==='not_assessed' ? s : null;
  }
  function current(envelope) {
    const v = envelope?.view, b = v?.result?.binding, r = v?.request;
    return !!(v && r && b && v.calculation_state === 'current' &&
      (!v.claim_boundary || boundary(envelope)) && (!v.finance_safety || financeSupport(envelope)?.support==='limited') &&
      v.result.status === 'calculated' && b.plan_version === r.plan.version &&
      b.scenario_version === r.scenario.version && b.site_id === r.plan.site_id &&
      ['ready','partial','missing_fields'].includes(v.source_state));
  }
  function accept(old, reply) {
    if (!reply || typeof reply.session_id !== 'string' || !Number.isInteger(reply.event_version) || !reply.view) return false;
    return !old || (old.session_id === reply.session_id && reply.event_version > old.event_version);
  }
  function save(state) {
    // Deliberately persist inputs and review context only: no results, run or source copies.
    return JSON.stringify({version:VERSION,case:state.case,baseline:state.a?.view.request ?? state.restoreA,
      alternative:state.b?.view.request ?? state.restoreB,decision:state.decision,note:state.note,sourceSelection:state.sourceSelection??null,
      sourceSnapshot:state.sourceSnapshot});
  }
  function restore(raw) {
    try {
      const x=JSON.parse(raw);
      if (!x || !['synthetic','missing_area','gocheok_hold'].includes(x.case) ||
          typeof x.note !== 'string' || x.note.length>2000 ||
          !['','continue','revise','hold'].includes(x.decision)) return null;
      if (!x.baseline?.plan || !x.alternative?.scenario) return null;
      // Even a changed UI version preserves user inputs/notes, never historic numbers.
      const s=x.sourceSelection??null;
      if(s&&(typeof s.site_id!=='string'||typeof s.source_snapshot!=='string'||typeof s.source_case!=='string'||typeof s.use_fallback!=='boolean'||s.confirm_assumptions!==true))return null;
      if(x.sourceSnapshot!==undefined&&(typeof x.sourceSnapshot!=='string'||!/^[a-f0-9]{64}$/.test(x.sourceSnapshot)))return null;
      return {case:x.case,restoreA:x.baseline,restoreB:x.alternative,decision:x.decision,note:x.note,sourceSelection:s,
        ...(x.sourceSnapshot===undefined?{}:{sourceSnapshot:x.sourceSnapshot}),versionChanged:x.version!==VERSION};
    } catch { return null; }
  }
  const api={VERSION,CLAIM_VERSION,FINANCE_SAFETY_VERSION,CLAIM_AXES,boundary,financeSupport,current,accept,save,restore};
  // A browser bundle may contain a CommonJS module binding from another dependency.
  if (typeof window !== 'undefined') root.ReviewState=api;
  else if (typeof module !== 'undefined') module.exports=api;
})(typeof window !== 'undefined' ? window : this);
