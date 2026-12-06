"""Consumer-side ordering guard for serialized session API envelopes."""
from copy import deepcopy
from .session import CONTRACT, binding, source_view
from services.screening_adapter.service import CONTRACT_VERSION as B2_CONTRACT


def valid_view(view):
    """Validate a view without retaining or modifying it."""
    try:
        if (not isinstance(view,dict) or view['contract_version']!=CONTRACT
                or type(view['revision']) is not int or view['revision']<1
                or type(view['request_sequence']) is not int or view['request_sequence']<0):
            return False
        source_view(view['source'])
        if 'claim_boundary' in view:
            from .claims import claim_boundary
            if view['claim_boundary'] != claim_boundary(view):
                return False
        if 'finance_safety' in view:
            from .finance_safety import finance_safety
            if view['finance_safety'] != finance_safety(view):
                return False
        if (view['snapshot_id']!=view['source']['snapshot_id'] or view['mode']!=view['source']['mode']
                or view['legal_status']!='needs_expert'
                or any(view[key] is not False for key in ('mapping_verified','finance_is_legal_approval','actual_project_verified'))):
            return False
        result=view['result']
        if view['calculation_state'] in ('stale','calculating','error'):
            if result is not None: return False
        elif view['calculation_state']=='current':
            from domain.finance.dev1_model import is_legacy_pre_simplification_result
            if not isinstance(result,dict) or result.get('binding')!=binding(view['request']): return False
            if is_legacy_pre_simplification_result(result, view['request']): return False
            from .finance_input import reason as semantic_reason
            if result.get('status')=='calculated' and semantic_reason(view['request']): return False
        else:
            return False
        error=view['calculation_error']
        if view['calculation_state']=='error':
            if (not isinstance(error,dict) or error.get('code') not in
                    ('calculation_failed','calculation_cancelled','calculation_snapshot_changed')
                    or error.get('retryable') is not True):
                return False
        elif error is not None:
            return False
        screening=view['screening']
        if screening is not None:
            if (screening['contract_version']!=B2_CONTRACT
                    or screening['hold']['active'] is not True or screening['hold']['legal_approval'] is not False
                    or screening['rule_scope']['active_real_rules']!=0
                    or screening['state']!=view['screening_state']):
                return False
            bound=screening['binding'];payload=view['screening_input']
            if bound is not None:
                if any(bound[k]!=payload[k] for k in ('site_id','site_version','plan_version')):
                    return False
                if bound['rule_id']!=view['rule_id'] or bound['snapshot_digest']!=screening['result']['snapshot_digest']:
                    return False
        elif view['screening_state']!='needs_data':
            return False
        return True
    except (KeyError,TypeError,ValueError,AttributeError):
        return False


class ViewConsumer:
    """Reject reordered/replayed views. Trusted transport/authentication remains separate."""
    def __init__(self, session_id):
        self.session_id = session_id
        self.event_version = -1
        self.current = None

    def accept(self, envelope):
        try:
            if not isinstance(envelope,dict) or envelope.get('session_id') != self.session_id:
                return False
            event=envelope['event_version'];view=envelope['view']
            if (type(event) is not int or event<0 or event<=self.event_version
                    or not isinstance(view,dict) or view['contract_version']!=CONTRACT
                    or type(view['revision']) is not int or view['revision']<1
                    or type(view['request_sequence']) is not int or view['request_sequence']<0):
                return False
            if not valid_view(view):
                return False
            if self.current is not None and (view['snapshot_id']!=self.current['snapshot_id']
                    or view['revision']<self.current['revision']
                    or view['request_sequence']<self.current['request_sequence']):
                return False
            self.current=deepcopy(view)
            self.event_version=event
            return True
        except (KeyError,TypeError,ValueError,AttributeError):
            return False

    def view(self):
        return deepcopy(self.current)
