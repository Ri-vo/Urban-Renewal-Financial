"""Availability and reference use for an edition-bound project review."""


def source_ref(item, *, edition='edition', url='source_url', day='reference_date', record='document_id'):
    provenance = item.get('provenance') or {}
    observation = item.get('observation') or {}
    return {key: value for key, value in {
        'source_version': item.get(edition),
        'source_url': item.get(url) or provenance.get('source_url') or observation.get('source_url'),
        'reference_date': (item.get(day) or item.get('publication_date') or item.get('published_on')
                           or observation.get('as_of_date') or observation.get('reference_date')),
        'source_record_id': item.get(record),
        'source_id': item.get('dataset') or item.get('source_id'),
        'source_sha256': item.get('source_sha256') or item.get('sha256'),
        'relationship': item.get('relationship') or item.get('status'),
    }.items() if value}


def assess_project(project, binding, *, packet_unavailable=False):
    basic = project['basic_information']
    observations = project['observations']
    links = project['identification']['relationships']
    external = project['external_evidence']

    def assessment(status, reason, sources=(), *, use='inspection', coverage='record_scope', count=None):
        refs = list({tuple(ref.items()): ref for ref in sources if ref}.values())
        return dict(status=status, reason=reason, sources=refs, use=use, coverage=coverage, count=count)

    def related(*prefixes):
        return [source_ref(link, record='record_id') for link in links
                if link['status'] in ('verified', 'supported', 'candidate', 'ambiguous', 'conflicting')
                and link['dataset'].startswith(prefixes)]

    def observed(items):
        return [source_ref(item) for item in items]

    def retained(items):
        return [source_ref(item, edition='version', url='url', day='date', record='label') for item in items]

    catalog = source_ref(basic, edition='catalog_edition')
    site = assessment('observed', 'catalog_row_observed', [catalog], use='identification',
                      coverage='catalog_row', count=sum(value is not None for value in basic['fields'].values()))
    candidates = related('redevelopment:', 'r6:', 'r8:')
    identity_refs = []
    registry = project.get('registry_identity')
    if binding.get('catalog_raw_digest') and project['official_project_id'] and project['identity_url']:
        identity_refs.append(dict(catalog, source_url=project['identity_url'],
                                  source_record_id=project['official_project_id'], relationship='verified'))
    if registry:
        identity_refs.append(source_ref(registry, record='official_project_id'))
    identity_refs = [{key: value for key, value in ref.items() if value} for ref in identity_refs]
    # Both sources attest identity within their retained records. Neither attests
    # full business scope, current validity or a controlling approval.
    conflict = project.get('identity_conflict')
    if conflict:
        identity = assessment('reference', 'project_identity_conflict', identity_refs)
    elif identity_refs:
        reason = 'reviewed_project_link' if project['official_project_id'] else 'verified_registry_identity'
        identity = assessment('verified', reason, identity_refs, use='project_association',
                              coverage='source_scoped_identity', count=1)
    elif candidates:
        identity = assessment('reference', 'project_candidates_available', candidates, coverage='candidate_records')
    elif project['identification']['state'] == 'unavailable':
        identity = assessment('unavailable', 'project_crosswalk_unavailable', coverage='unchecked')
    else:
        identity = assessment('missing', 'project_crosswalk_missing', coverage='linked_records')

    planning_items = [item for item in observations if item['field'] in ('development_plan', 'post_development_buildings')]
    catalog_supply = basic['fields'].get('공급 예정 세대수')
    unresolved_zero = bool(catalog_supply and catalog_supply.isascii() and catalog_supply.isdecimal()
                           and int(catalog_supply) == 0)
    supply_ref = [dict(catalog, source_record_id='공급 예정 세대수')] if catalog_supply else []
    spatial = retained(project['spatial'])
    spatial_refs = related('r8:', 'spatial:', 'geo:')
    location = project['identification'].get('location')
    if location:
        spatial_refs.append(dict(source_ref(location, edition='source_edition', record='source_record'),
                                 relationship=location['kind'], parcel_edition=location['parcel_edition']))
    elif project.get('vicinity'):
        spatial_refs.append(dict(catalog, source_record_id=project['catalog_id'], relationship='catalog_address'))
    approvals = observed(project['notices'] + external['approvals'])
    construction_items = [item for item in observations if item['field'] in ('construction_contract', 'construction_cost_amendment')]
    construction = observed(construction_items)
    construction_refs = [source_ref(item, day='publication_date', record='record_id') for item in external['contracts']]
    finance = retained(project['finance']) + observed([item for item in observations if item['field'] in (
        'association_revenue', 'association_expenditure', 'pre_development_valuation', 'post_development_valuation',
        'official_proportional_rate', 'official_contribution')])
    pf = related('pf:')
    region = [basic['fields'].get(key) for key in ('시도', '시군구')]

    def group(primary, references, reason, *, unavailable=False, use='reference_assumption'):
        if primary:
            return assessment('observed', reason, primary + references, use=use, coverage='partial' if unavailable else 'record_scope', count=len(primary))
        if references:
            return assessment('reference', reason, references, use=use, coverage='partial' if unavailable else 'reference_records', count=len(references))
        return assessment('unavailable' if unavailable else 'missing',
                          'evidence_lookup_unavailable' if unavailable else 'no_linked_evidence', coverage='unchecked' if unavailable else 'linked_records')

    assessments = {
        'catalog': site,
        'identity': identity,
        'spatial': group(spatial, spatial_refs, 'dated_spatial_evidence', unavailable=packet_unavailable or project['identification']['state'] == 'unavailable'),
        'planning': group(observed(planning_items), supply_ref,
                          'dated_planning_evidence' if planning_items else
                          'catalog_supply_zero_unresolved' if unresolved_zero else 'catalog_supply_observed',
                          unavailable=packet_unavailable),
        'approval': group(observed(project['notices']), approvals if not project['notices'] else observed(external['approvals']),
                          'dated_approval_evidence', unavailable=packet_unavailable or external['approval_state'] == 'unavailable', use='inspection'),
        'legal': group([], [source_ref(item) for item in project['notices'] + external['approvals']
                            if item.get('relationship') not in ('candidate', 'ambiguous', 'conflicting')],
                       'legal_context_available', unavailable=packet_unavailable or external['approval_state'] == 'unavailable',
                       use='expert_review'),
        'construction': group(construction, construction_refs, 'dated_construction_evidence', unavailable=packet_unavailable or external['contract_state'] == 'unavailable'),
        'finance': group(finance, pf + construction + construction_refs, 'dated_finance_evidence',
                         unavailable=packet_unavailable or project['identification']['state'] == 'unavailable' or external['contract_state'] == 'unavailable'),
        'pf': group([], pf, 'dated_pf_evidence', unavailable=project['identification']['state'] == 'unavailable',
                    use='inspection'),
        'market': (assessment('queryable', 'catalog_geography_available', [catalog], use='geographic_analysis',
                              coverage='coverage_checked_on_query') if all(region) else
                   assessment('missing', 'market_geography_missing', coverage='catalog_row')),
    }
    if binding.get('evidence_snapshot') and identity_refs:
        identity['sources'].append({'source_version': binding['evidence_snapshot']})
    return assessments
