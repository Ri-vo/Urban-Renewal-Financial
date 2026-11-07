"""Claim-scoped evidence over existing notice and BuildingHUB snapshots."""
import json
from collections import Counter
from fractions import Fraction

from buildinghub import match_parcel
from real_site import HERE, ROOT
from services.data_adapter.service import digest, field

CONTEXT = HERE / 'fixtures/administrative_context.json'
PLOTS = HERE / 'reports/administrative_plot_evidence.json'

DEFINITIONS = {
    'platArea': 'reported site area at source record grain',
    'archArea': 'reported building footprint at source record grain',
    'totArea': 'reported total gross floor area at source record grain',
    'vlRatEstmTotArea': 'reported FAR-counted gross floor area at source record grain',
    'bcRat': 'published building coverage ratio',
    'vlRat': 'published floor area ratio',
}

def read(path):
    return json.loads(path.read_text(encoding='utf8'))

def evidence(row):
    return dict(source_id=row['record_id'], operation=row['operation'], dates=row['dates'],
                **row['provenance'])

def quantity(row, key):
    provenance = row['provenance']
    unit = '%' if key in ('bcRat', 'vlRat') else 'm2'
    result = field(row['values'][key], dict(source=row['operation'], endpoint=provenance['endpoint'],
                   retrieved_at=provenance['retrieved_at'], response_sha256=provenance['response_sha256'],
                   source_version=provenance['row_sha256']), unit=unit, scope=row['level'],
                   as_of=row['dates'].get('crtnDay'), record_id=row['record_id'],
                   transform='r8b: BuildingHUB decimal observation')
    result.update(source_path=f'response.body.items.item.{key}', definition=DEFINITIONS[key],
                  rejection_reason=row['missing'].get(key))
    return result

def relationship(kind, left, right, state, method, sources, reason=None):
    return dict(relationship=kind, left_id=left, right_id=right, state=state,
                method=method, evidence=sources, reason=reason)

def identified_records(match):
    """Keep unique row identities; observations still retain every candidate."""
    candidates = match['candidates']
    counts = Counter(row['record_id'] for row in candidates)
    return {row['record_id']: row for row in candidates
            if row['record_id'] and counts[row['record_id']] == 1}

def missing_anchor_reason(event):
    if event is None or event['outcome'] not in ('empty', 'success'):
        return 'source_query_unavailable'
    if event['outcome'] == 'empty':
        return 'no_record_at_tested_anchor'
    if (event.get('pagination') or {}).get('total') != len(event['records']):
        return 'source_query_incomplete'
    return 'no_exact_cadastral_match'

def compare_quantities(left, right, *, same_version, comparable, decimal_places=None):
    """Keep exact agreement, display precision and version membership independent."""
    if left is None or right is None:
        return dict(state='blocked', reason='missing_quantity', left=left, right=right,
                    definitions=comparable,same_approval_version_verified=same_version)
    a, b = Fraction(left), Fraction(right)
    precision = None
    if decimal_places is not None:
        # Equal display at nearest rounding is possible strictly inside the half-unit.
        # Ties remain indeterminate because the authority's publication policy is unknown.
        difference = abs(a-b)
        half = Fraction(1, 2 * 10**decimal_places)
        precision = 'compatible_nearest' if difference < half else 'tie_policy_unknown' if difference == half else 'outside_nearest'
    return dict(state='compared', left=left, right=right, signed_difference=str(a-b), exact_equal=a==b,
                precision_compatibility=precision, publication_method='unknown',
                truncated_display_compatible=(0<=a-b<2*half) if decimal_places is not None else None,
                definitions=comparable, same_approval_version_verified=same_version)

class AdministrativeCrosswalk:
    def __init__(self):
        self.context = read(CONTEXT)
        self.plots = read(PLOTS)

    def valid(self, hub):
        binding = self.context['bindings']
        try:
            return (digest(hub)==binding['hub'] and digest(self.plots)==binding['plots']
                    and all(digest(read(ROOT/path))==expected for path,expected in binding['upstream'].items()))
        except (OSError, ValueError):
            return False

    def snapshot(self, site, hub):
        return digest({'site':site,'hub':digest(hub),'plots':digest(self.plots),'context':digest(self.context)})

    def view(self, site, hub):
        config = self.context['sites'][site]
        case, pnu = config['case'], config['pnu']
        events = [e for e in [*hub['events'],*self.plots] if e['case']==case]
        queries = {event['operation']: event for event in events}
        records = {operation: match_parcel(event['records'], pnu) for operation, event in queries.items()}
        official, notice = config['official_project_id'], config['notice_id']
        edges = [relationship('same_project',site,official,'verified','reviewed_authority_identity',config['identity_evidence']),
                 relationship('same_project',official,notice,'verified','authority_notice_subject',config['notice_evidence'])]
        for operation in ('housing_approval','building_permit','register_title','housing_plot','permit_plot'):
            match = records.setdefault(operation, match_parcel([], pnu))
            if not match['candidates']:
                edges.append(relationship('unresolved',official,operation,'blocked','exact_plot_query',
                    [{k:e.get(k) for k in ('operation','endpoint','response_sha256','retrieved_at','params','outcome')}
                     for e in events if e['operation']==operation], missing_anchor_reason(queries.get(operation))))
            identified = identified_records(match)
            for record in match['candidates']:
                rid = record['record_id']
                if rid not in identified:
                    edges.append(relationship('unresolved',pnu,rid,'unresolved','exact_cadastral_tuple',
                        [evidence(record),*config['anchor_evidence']], 'source_record_identity_conflict'))
                    continue
                if operation in ('housing_plot','permit_plot'):
                    continue
                edges.append(relationship('same_location',pnu,rid,'verified','exact_cadastral_tuple',
                    [evidence(record),*config['anchor_evidence']]))
                edges.append(relationship('same_project',official,rid,'unresolved','parcel_candidate',
                    [evidence(record),*config['identity_evidence']], 'authority_project_to_record_id_missing'))
                if operation!='register_title':
                    edges.append(relationship('same_approval_version',notice,rid,'unresolved','independent_edition_required',
                        [evidence(record),*config['notice_evidence']], 'authority_notice_to_record_edition_missing'))
        for op, parent_key, parent_op in (('housing_plot','mgmHsrgstPk','housing_approval'),
                                         ('permit_plot','mgmPmsrgstPk','building_permit')):
            parents = identified_records(records[parent_op])
            for plot in identified_records(records[op]).values():
                parent_id = plot['identifiers'].get(parent_key)
                if parent_id in parents:
                    edges.append(relationship('same_location',parent_id,plot['pnu'],'verified','provider_parent_id_and_plot_tuple',
                        [evidence(parents[parent_id]),evidence(plot)]))
        for event in config.get('amendments',[]):
            if event['event']!='implementation_approval':
                edges.append(relationship('related_amendment',official,event['id'],'verified','authority_event_reference',[event],
                                          'scope_effect_and_controlling_edition_unverified'))
            for record in records['housing_approval']['candidates']:
                agrees=record['dates'].get('apprvDay')==event['reference_date']
                edges.append(relationship('same_approval_version',event['id'],record['record_id'],'unresolved',
                    'date_corroboration_only' if agrees else 'administrative_event_version_unknown',
                    [event,evidence(record)],'authority_event_to_record_edition_missing'))
        children = {}
        for operation, parent_operation, key in (
            ('housing_building','housing_approval','mgmHsrgstPk'),
            ('permit_building','building_permit','mgmPmsrgstPk'),
        ):
            parents = identified_records(records[parent_operation])
            rows = [r for event in hub['events'] if event['case']==config.get('child_case') and event['operation']==operation
                    for r in event['records']]
            identified = identified_records(match_parcel(rows, pnu))
            children[operation]=[dict(child=evidence(row),parent=evidence(parents[row['identifiers'][key]]),
                                      method='provider_parent_id_and_plot_tuple') for row in identified.values()
                                 if row['identifiers'].get(key) in parents]
        return dict(state='limited',site_id=site,official_project_id=official,notice_id=notice,
                    reference_date=config['reference_date'],pnu=pnu,anchor_scope=config['anchor_scope'],
                    boundary_version=None,legal_effective_date=None,approval_version=None,
                    relationships=edges,records=records,notice_fields=config['notice_fields'],provider_children=children,
                    administrative_events=config.get('amendments',[]),
                    permit_selection='ambiguous' if len(records['building_permit']['candidates'])>1 else records['building_permit']['state'])

    def observation(self, view):
        fields = [quantity(row,key) for match in view['records'].values() for row in match['candidates']
                  for key in DEFINITIONS]
        config = self.context['sites'][view['site_id']]
        source = config['notice_evidence'][-1]
        definitions = {'lot_area_m2':'published planning lot area','listed_plot_area_m2':'dated partial parcel table area',
                       'district_area_m2':'published planning district area','site_area_m2':'published plan site area',
                       'building_footprint_m2':'published plan footprint','total_gfa_m2':'published plan total gross floor area',
                       'far_counted_gfa_m2':'published plan FAR-counted area','published_bcr_percent':'published design BCR',
                       'published_design_bcr_percent':'published design BCR','published_far_percent':'published design FAR',
                       'document_bcr_limit_percent':'published notice reference ratio'}
        for key,value in view['notice_fields'].items():
            item = field(value,dict(source='official_notice',endpoint=source['source_uri'],
                         response_sha256=source['sha256'],retrieved_at=source.get('retrieved_at'),
                         source_version=view['notice_id']),unit='%' if key.endswith('percent') else 'm2',
                         scope='dated_notice_observation',as_of=view['reference_date'],
                         record_id=view['notice_id'],transform='r8b: retained notice observation')
            item.update(source_path=config['notice_field_prefix']+key,definition=definitions[key],
                        rejection_reason='missing' if value is None else None)
            fields.append(item)
        return dict(state='observed',scope='parcel_candidates_only',plan_linked=False,fields=fields,crosswalk=view)
