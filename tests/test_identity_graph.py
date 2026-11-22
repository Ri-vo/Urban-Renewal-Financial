import unittest
from copy import deepcopy

from services.data_adapter.service import digest
from services.review_ui.identity_graph import discover
from services.review_ui.sources import inspect

PROJECT = 'synthetic-project'
A = '1153010600101480001'
B = '1153010600101480002'
HOUSING = '70001'
PERMIT = '80001'


def row(operation, rid, parcel, **identifiers):
    return dict(operation=operation, record_id=rid, pnu=parcel, jurisdiction=parcel[:5],
                identifiers=identifiers, values=dict(archArea='10.00', totArea='25.00',
                vlRatEstmTotArea='20.00'), dates={'crtnDay': '2026-03-01'})


def page(operation, parcel, records, *, index=1, size=20, total=None, taken='2026-11-22'):
    if total is None:
        total = len(records)
    endpoint = 'https://synthetic.example/' + operation
    params = dict(sigunguCd=parcel[:5], bjdongCd=parcel[5:10], platGbCd=str(int(parcel[10])-1),
                  bun=parcel[11:15], ji=parcel[15:], pageNo=index, numOfRows=size)
    return dict(operation=operation, endpoint=endpoint, params=params,
                outcome='success' if total else 'empty',
                pagination=dict(page=index, page_size=size, total=total),
                retrieved_at=taken + 'T01:02:03+00:00', records=records,
                response_sha256=digest([operation, params, records, taken]))


def fixture():
    events = []
    overlap = row('housing_building', '11', A, mgmHsrgstPk=HOUSING, mgmDongOulnPk='11')
    for parcel, buildings in ((A, [overlap]), (B, [
            overlap, row('housing_building', '12', B, mgmHsrgstPk=HOUSING, mgmDongOulnPk='12'),
            row('housing_building', '13', B, mgmHsrgstPk=HOUSING, mgmDongOulnPk='13')])):
        events.extend([
            page('housing_plot', parcel, [row('housing_plot', HOUSING, parcel, mgmHsrgstPk=HOUSING)]),
            page('housing_approval', parcel, [row('housing_approval', HOUSING, parcel, mgmHsrgstPk=HOUSING)]),
            page('permit_plot', parcel, [row('permit_plot', '21', parcel, mgmPmsrgstPk=PERMIT,
                 mgmPlatPlcPk='21')] if parcel == A else []),
        ])
        events.extend(page('housing_building', parcel, [building], index=i, size=1,
                           total=len(buildings)) for i, building in enumerate(buildings, 1))
    events.extend([
        page('building_permit', A, [row('building_permit', PERMIT, A, mgmPmsrgstPk=PERMIT)]),
        page('permit_building', A, [row('permit_building', '31', A, mgmPmsrgstPk=PERMIT, mgmDongOulnPk='31')]),
    ])
    return events


def document(kind, identifier, **fields):
    return dict(kind=kind, document_id=identifier, project_id=PROJECT,
                authority='Synthetic district office', source_url='https://synthetic.example/' + identifier,
                locator='section 4', sha256='a' * 64, **fields)


def approval_documents(events):
    hashes = [p['response_sha256'] for p in events if p['operation'] == 'housing_building']
    return [
        document('approval_register', 'register-1', family='housing_approval', management_id=HOUSING,
                 approval_id='OFFICIAL-A', edition_id='EDITION-2', building_response_sha256=hashes),
        document('approval_register', 'register-2', family='building_permit', management_id=PERMIT,
                 approval_id='OFFICIAL-B'),
        document('approval_amendment', 'amendment-2', approval_id='OFFICIAL-A',
                 edition_id='EDITION-2', approval_date='2025-08-14'),
        document('approved_schedule', 'schedule', inventory='whole_project', approvals=[
            dict(family='housing_approval', management_id=HOUSING, approval_id='OFFICIAL-A',
                 parcels=[A, B], building_ids=['11', '12', '13']),
            dict(family='building_permit', management_id=PERMIT, approval_id='OFFICIAL-B',
                 parcels=[A], building_ids=['31']),
        ]),
    ]


def resolve(events, documents=(), **options):
    return discover(PROJECT, documents, events, trusted_digests={digest(d) for d in documents}, **options)


def candidates(graph):
    return {c['parent_id']: c for c in graph['candidates']}


class GraphTests(unittest.TestCase):
    def test_multi_parcel_multi_approval_and_missing_required_page(self):
        events = fixture()
        docs = approval_documents(events)
        graph = resolve(events, docs, parcels=[A, B])
        found = candidates(graph)
        self.assertEqual(set(found), {HOUSING, PERMIT})
        self.assertEqual(found[HOUSING]['building_ids'], ['11', '12', '13'])
        self.assertEqual(found[HOUSING]['totals']['totArea'], '75.00')
        self.assertEqual(found[PERMIT]['building_ids'], ['31'])
        self.assertEqual(graph['project_population']['state'], 'verified')
        self.assertEqual(graph['project_population']['approvals'], [
            dict(family='building_permit', parent_id=PERMIT, building_ids=['31']),
            dict(family='housing_approval', parent_id=HOUSING, building_ids=['11', '12', '13']),
        ])
        link, = [e for e in graph['edges'] if e['kind'] == 'provider_parent_child' and e['right'] == '11']
        self.assertEqual((link['left'], link['outcome'], len(link['evidence'])), (HOUSING, 'verified', 2))
        self.assertTrue(any(e['kind'] == 'provider_plot_parent' and e['left'] == '21' and e['right'] == PERMIT
                            for e in graph['edges']))
        self.assertTrue(any(q['operation'] == 'permit_plot' and q['parcel'] == B and q['state'] == 'empty'
                            for q in graph['queries']))
        incomplete = [p for p in events if not (p['operation'] == 'housing_building'
                      and p['params']['ji'] == '0002' and p['params']['pageNo'] == 3)]
        graph = resolve(incomplete, docs, parcels=[A, B])
        found = candidates(graph)
        self.assertEqual(found[HOUSING]['building_ids'], ['11', '12'])
        self.assertEqual(found[HOUSING]['provider_population'], 'unresolved')
        self.assertIsNone(found[HOUSING]['totals'])
        self.assertEqual(found[PERMIT]['provider_population'], 'verified')
        self.assertEqual(graph['project_population']['state'], 'unresolved')
        self.assertTrue(any(q['operation'] == 'housing_building' and q['parcel'] == B and q['state'] == 'partial'
                            for q in graph['queries']))

    def test_two_step_edition_and_unrelated_reference(self):
        events = fixture()
        docs = approval_documents(events)
        graph = resolve(events, docs, management_id=HOUSING, family='housing_approval',
                        notice_id='amendment-2')
        edition = candidates(graph)[HOUSING]['edition']
        self.assertEqual(edition['state'], 'verified')
        self.assertEqual(edition['approval_date'], '2025-08-14')
        self.assertIsNone(edition['effective_date'])
        self.assertEqual([d['document_id'] for d in edition['evidence']], ['register-1', 'amendment-2'])
        wrong = deepcopy(docs)
        wrong[2]['approval_id'] = 'UNRELATED'
        counterexample = resolve(events, wrong, management_id=HOUSING, family='housing_approval',
                                 notice_id='amendment-2')
        edition = candidates(counterexample)[HOUSING]['edition']
        self.assertEqual(edition['reason'], 'notice_to_official_approval_reference_missing')
        self.assertEqual(candidates(counterexample)[HOUSING]['building_ids'], ['11', '12', '13'])
        self.assertFalse(any(e['kind'] == 'related_amendment' for e in counterexample['edges']))
        unpinned = discover(PROJECT, docs, events, parcels=[A, B])
        self.assertEqual(candidates(unpinned)[HOUSING]['project_identity'], 'candidate')

    def test_gocheok_discovery_uses_saved_plot_rows(self):
        history = inspect('recorded')['response']['legal_notice_evidence']['history']
        hub = history['buildinghub']
        graph = hub['identity_verification']['graph']
        housing, = [row for row in graph['candidates'] if row['family'] == 'housing_approval']
        self.assertEqual(housing['parent_id'], '1018100016747')
        self.assertEqual(len(housing['building_ids']), 29)
        self.assertEqual(housing['totals'], dict(archArea='6820.3287', totArea='147256.7401',
                                                vlRatEstmTotArea='90848.5408'))
        self.assertEqual(hub['reconciliation']['candidate_gross_delta_m2'], '16.3370')
        self.assertEqual(housing['project_identity'], 'candidate')
        self.assertEqual({e['right'] for e in graph['edges'] if e['kind'] == 'project_notice'},
                         {'2018-257', '2022-121', '2025-134', '도시개발과-8442'})
        self.assertEqual(housing['scope_reason'], 'project_to_approval_reference_missing')
        unplotted = next(q for q in graph['queries'] if q['operation'] == 'permit_building')
        self.assertEqual(unplotted['parents_without_linked_plot_or_overview'],
                         ['1000000000000001043652'])
        self.assertEqual(hub['identity_verification']['version']['reason'], 'project_to_approval_reference_missing')
        permits = {c['parent_id']: len(c['building_ids']) for c in graph['candidates']
                   if c['family'] == 'building_permit'}
        self.assertEqual(permits, {
            '1000000000000000681502': 2, '1000000000000000847541': 2,
            '1000000000000000868425': 2, '1000000000000000880269': 2,
            '1000000000000000888615': 3, '1000000000000000917354': 5,
            '1000000000000000922833': 1,
        })

    def test_conflicting_overlap_and_query_failures(self):
        events = fixture()
        overlap = next(p for p in events if p['operation'] == 'housing_building'
                       and p['params']['ji'] == '0002')
        overlap['records'][0] = deepcopy(overlap['records'][0])
        overlap['records'][0]['values']['totArea'] = '99.00'
        events.append(dict(operation='building_permit', params=overlap['params'], outcome='transport_failure'))
        graph = resolve(events, parcels=[A, B])
        housing = candidates(graph)[HOUSING]
        self.assertEqual(housing['provider_population'], 'conflicting')
        self.assertEqual(housing['building_ids'], ['12', '13'])
        self.assertEqual(len(housing['conflicting_buildings']['11']), 2)
        self.assertEqual({q['state'] for q in graph['queries'] if q['operation'] == 'building_permit'},
                         {'complete', 'failed'})

    def test_parent_changes_are_bound_to_capture_times(self):
        old = fixture()
        new = deepcopy(old)
        for p in new:
            p['retrieved_at'] = '2026-11-23T01:02:03+00:00'
        revised = next(p for p in new if p['operation'] == 'housing_building'
                       and p['params']['ji'] == '0002' and p['params']['pageNo'] == 2)
        revised['records'][0]['values']['totArea'] = '26.00'
        graph = resolve(new, parcels=[A, B], previous_events=old)
        changes = candidates(graph)[HOUSING]['changes']
        self.assertEqual(changes[1]['modified'], [dict(record_id='12', fields={'totArea': ['25.00', '26.00']})])
        self.assertEqual(changes[0]['modified'], [])

    def test_lookup_and_saved_capture_use_same_entry_point(self):
        events = fixture()
        called = []
        def lookup(operation, parcel):
            called.append((operation, parcel))
            return [p for p in events if p['operation'] == operation
                    and p['params']['ji'] == parcel[-4:]]
        replay = resolve(events, parcels=[A, B])
        lookup_graph = resolve([], parcels=[A, B], lookup=lookup)
        self.assertEqual(lookup_graph, replay)
        self.assertIn(('housing_plot', A), called)
        self.assertIn(('permit_building', A), called)

    def test_missing_project_parcels_does_not_invent_candidates(self):
        graph = discover(PROJECT, [], [])
        self.assertEqual(graph['reason'], 'verified_project_parcels_missing')
        self.assertEqual(graph['candidates'], [])
