/* Pure UI boundary helpers; never calculate financial outputs in the browser. */
(function(root) {
  'use strict';
  const VERSION = 'review-ui-1';
  function current(envelope) {
    const v = envelope?.view, b = v?.result?.binding, r = v?.request;
    return !!(v && r && b && v.calculation_state === 'current' &&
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
      alternative:state.b?.view.request ?? state.restoreB,decision:state.decision,note:state.note,sourceSelection:state.sourceSelection??null});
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
      return {case:x.case,restoreA:x.baseline,restoreB:x.alternative,decision:x.decision,note:x.note,sourceSelection:s,versionChanged:x.version!==VERSION};
    } catch { return null; }
  }
  const api={VERSION,current,accept,save,restore};
  if (typeof module !== 'undefined') module.exports=api;
  else root.ReviewState=api;
})(typeof window !== 'undefined' ? window : this);
