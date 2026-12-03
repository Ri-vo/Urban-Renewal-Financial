"""Availability and reference use for an edition-bound project review."""


def source_ref(item, *, edition='edition', url='source_url', day='reference_date', record='document_id'):
    provenance = item.get('provenance') or {}
    observation = item.get('observation') or {}
    return {key: value for key, value in {
        'source_version': item.get(edition),
        'source_url': item.get(url) or provenance.get('source_url') or observation.get('source_url'),
        'reference_date': item.get(day) or observation.get('as_of_date') or observation.get('reference_date'),
        'source_record_id': item.get(record),
        'source_id': item.get('dataset') or item.get('source_id'),
        'relationship': (item.get('relationship') or item.get('status')) if item.get('dataset') or item.get('relationship') else None,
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
    identity_refs = [dict(catalog, source_url=project['identity_url'], source_record_id=project['official_project_id'], relationship='verified')] if binding.get('catalog_raw_digest') and project['official_project_id'] else []
    identity_refs = [{key: value for key, value in ref.items() if value} for ref in identity_refs]
    identity = assessment('observed', 'reviewed_project_link', identity_refs,
                          use='project_association', coverage='partial' if project['identification']['state'] == 'unavailable' else 'reviewed_project', count=1) if identity_refs else (
        assessment('reference', 'project_candidates_available', candidates, coverage='candidate_records') if candidates else
        assessment('unavailable' if project['identification']['state'] == 'unavailable' else 'missing',
                   'project_crosswalk_unavailable' if project['identification']['state'] == 'unavailable' else 'project_crosswalk_missing',
                   [catalog], coverage='catalog_row'))

    planning_items = [item for item in observations if item['field'] in ('development_plan', 'post_development_buildings')]
    catalog_supply = basic['fields'].get('공급 예정 세대수')
    supply_ref = [dict(catalog, source_record_id='공급 예정 세대수')] if catalog_supply else []
    spatial = retained(project['spatial'])
    spatial_refs = related('r8:', 'spatial:', 'geo:')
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
                          'dated_planning_evidence' if planning_items else 'catalog_supply_observed',
                          unavailable=packet_unavailable),
        'approval': group(observed(project['notices']), approvals if not project['notices'] else observed(external['approvals']),
                          'dated_approval_evidence', unavailable=packet_unavailable or external['approval_state'] == 'unavailable', use='inspection'),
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
