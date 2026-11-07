"""Bind actual B1 Site evidence to an explicit DEV1 scenario in one session."""
from copy import deepcopy
from pathlib import Path
import sys

from services.data_adapter.consumer import atlas_screening_input
from services.data_adapter.service import digest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'urban-renewal-data/scripts'))
from dev1_model import binding, calculate

CONTRACT = 'x1-session-candidate-1'


def source_view(response):
    """Preserve failure/empty/fallback as separate visible states, never successful zero."""
    from services.data_adapter.service import VERSION, STATES
    if response.get('contract_version') != VERSION or response.get('state') not in STATES:
        raise ValueError('incompatible_B1_contract')
    atlas_screening_input(response)
    return deepcopy(dict(contract_version=CONTRACT, mode=response['mode'],
        state=response['state'], freshness=response['freshness'],
        snapshot_id=response['snapshot_id'], source_version=response['source_version'],
        sites=response['records'], fallback=response.get('fallback'),
        can_select=bool(response['records']) and response['state'] in ('ready','partial','missing_fields'),
        screening_state='needs_data', legal_status='needs_expert'))


class Session:
    def __init__(self, response, request, mapping):
        response, request, mapping = deepcopy((response, request, mapping))
        seam = atlas_screening_input(response)
        if len(seam['sites']) != 1:
            raise ValueError('select_exactly_one_site')
        site = seam['sites'][0]
        expected = dict(site_id=site['site_id'], site_version=site['version'],
                        snapshot_id=response['snapshot_id'], plan_site_id=request['plan']['site_id'])
        if set(mapping) != {*expected, 'basis'} or not mapping['basis'] or any(
                mapping[k] != v for k, v in expected.items()):
            raise ValueError('explicit_site_mapping_required')
        binding(request)
        self.response, self.request, self.mapping = response, request, mapping
        self.revision, self.sequence = 1, 0
        self.history, self.pending, self.current = [], None, None
        self.calculation_error = None

    def view(self):
        value = deepcopy(dict(contract_version=CONTRACT, revision=self.revision, request_sequence=self.sequence, mode=self.response['mode'],
            source_state=self.response['state'], freshness=self.response['freshness'],
            snapshot_id=self.response['snapshot_id'], mapping=self.mapping,
            source=self.response, request=self.request, result=self.current,
            calculation_state='error' if self.calculation_error else ('current' if self.current is not None else ('calculating' if self.pending else 'stale')),
            calculation_error=self.calculation_error,
            screening_state='needs_data', legal_status='needs_expert'))
        from .finance_safety import finance_safety
        value['finance_safety'] = finance_safety(value)
        return value

    def _check(self, expected):
        if type(expected) is not int or expected != self.revision:
            raise ValueError('revision_conflict')

    def edit(self, expected_revision, replacement):
        self._check(expected_revision)
        replacement = deepcopy(replacement)
        if any(replacement['plan'][k] != self.request['plan'][k] for k in ('site_id','plan_id')):
            raise ValueError('plan_identity_not_editable')
        replacement['plan']['version'] = self.request['plan']['version'] + 1
        replacement['scenario']['plan_version'] = replacement['plan']['version']
        binding(replacement)
        self.history.append(deepcopy(self.request))
        self.request = replacement
        self.revision += 1
        self.pending = self.current = None
        self.calculation_error = None

    def undo(self, expected_revision):
        self._check(expected_revision)
        if not self.history:
            raise ValueError('no_undo_history')
        previous = self.history.pop()
        previous['plan']['version'] = self.request['plan']['version'] + 1
        previous['scenario']['plan_version'] = previous['plan']['version']
        binding(previous)
        self.request = previous
        self.revision += 1
        self.pending = self.current = None
        self.calculation_error = None

    def begin(self):
        if self.response['state'] not in ('ready','missing_fields','partial'):
            raise ValueError('source_state_requires_explicit_refresh_or_fallback_selection')
        self.sequence += 1
        ticket = deepcopy(dict(sequence=self.sequence, revision=self.revision,
            source_snapshot=self.response['snapshot_id'], mapping=self.mapping,
            request=self.request, expected=binding(self.request)))
        self.pending = digest(ticket)
        self.current = None
        self.calculation_error = None
        return ticket

    @staticmethod
    def execute(ticket):
        return dict(ticket_hash=digest(ticket), sequence=ticket['sequence'],
                    revision=ticket['revision'], source_snapshot=ticket['source_snapshot'],
                    result=calculate(ticket['request'], ticket['expected']))

    def accept(self, reply):
        if self.pending is None or reply.get('ticket_hash') != self.pending:
            return False
        if (type(reply.get('sequence')) is not int or type(reply.get('revision')) is not int
                or reply.get('sequence') != self.sequence or reply.get('revision') != self.revision
                or reply.get('source_snapshot') != self.response['snapshot_id']
                or reply.get('result',{}).get('binding') != binding(self.request)):
            return False
        self.current = deepcopy(reply['result'])
        self.pending = None
        return True
