"""Standard AX comparison evidence, independent from development assumptions."""
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode
from collections import defaultdict

from services.market_intelligence.geographic import area_band, parse, query, region_name
from services.review_ui.disclosure_comparison import retained_contract_history


def positive(value):
    try:
        amount = Decimal(str(value))
        return amount if amount.is_finite() and amount > 0 else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def market_comparison(region, reviewed_supply):
    # Deliberately use a single P32 capture/selection for all age cohorts and areas.
    market, market_error = {}, None
    try:
        canonical_region = region_name(region)
        if ' ' not in canonical_region:
            raise ValueError('district_missing')
        market = query(*parse(urlencode(dict(region=canonical_region, area_min=1, area_max=1000))),
                       include_regional=False, include_area_breakdown=True)
    except ValueError:
        market_error = 'district_missing_or_invalid'
    except Exception:
        market_error = 'market_retrieval_failed'
    analysis = market.get('analysis') or {}
    bands = {r['area_min_m2']: dict(r, supply=[]) for r in analysis.get('area_price_breakdown', [])}
    missing_area_models = 0
    for prototype in reviewed_supply.get('prototypes', []):
        grouped = defaultdict(list)
        for model in prototype['models']:
            area = positive(model.get('exclusive_m2'))
            if area is None:
                missing_area_models += 1
                continue
            grouped[area_band(area)].append(model)
        for band, models in sorted(grouped.items()):
            units = sum(m['general_units'] + m['special_units'] for m in models)
            prices = [int(p) for m in models if (p := positive(m.get('max_advertised_price_krw'))) is not None]
            row = bands.setdefault(band, dict(area_min_m2=band, area_max_exclusive_m2=band + 5,
                                              all_transactions=None, old=None, new=None,
                                              median_difference_krw=None, median_difference_krw_per_m2=None, median_difference_pct=None,
                                              supply=[]))
            row['supply'].append(dict(source=prototype['source'], models=models,
                                      general_units=sum(m['general_units'] for m in models),
                                      special_units=sum(m['special_units'] for m in models),
                                      public_sale_units=units, notice_public_sale_units=prototype['public_sale_units'],
                                      public_sale_share_pct=round(100 * units / prototype['public_sale_units'], 2),
                                      advertised_max_price_range_krw=[min(prices), max(prices)] if prices else None,
                                      priced_model_count=len(prices), model_count=len(models)))
    return dict(schema_version='ax409-market-1', state='partial' if bands else 'insufficient_data',
                rows=[bands[key] for key in sorted(bands)],
                market_state=analysis.get('state', 'unavailable'), market_reason=market_error,
                market_sources=market.get('sources'), filters=market.get('filters'), districts=market.get('districts'),
                period=analysis.get('period'), district_months=analysis.get('district_months'),
                sample_version=analysis.get('sample_version'), partial_coverage=analysis.get('partial_coverage'),
                cohort_basis=dict(existing='district_old_housing_reference_not_direct_identification',
                                  old_age_min=21, new_age_max=5, age_basis='contract_year_minus_build_year',
                                  minimum_transactions=3, area_band_width_m2=5, price_unit='KRW',
                                  difference_unit='KRW/exclusive_m2', scope='district'),
                supply_state=reviewed_supply.get('state') or
                    ('reference_only' if reviewed_supply.get('prototypes') else 'insufficient_data'),
                supply_sample_count=reviewed_supply.get('sample_count'),
                missing_area_models=missing_area_models,
                limitations=['P32 latest captured transaction period, not the plan reference date.',
                             'Old/new groups are district reference cohorts, not appraised before/after property values.',
                             'Differences are descriptive transaction-weighted total and unit-price medians within 5 m² bands, not adjusted for other attributes.',
                             'Notice prices are advertised maxima; supply is initial general plus special public sale, not demand.'])


def contract_history(project, region, research):
    anchors = [row for row in (project.get('external_evidence') or {}).get('contracts', [])
               if row.get('relationship') in ('verified', 'supported', 'candidate')
               and row.get('status') in ('observed', 'disclosure_available')]
    try:
        district = region_name(region) if region else None
    except ValueError:
        district = None
    retained = retained_contract_history(anchors, district)
    research_by_url = defaultdict(list)
    for sample in research.get('cost', []):
        research_by_url[sample.get('source_url')].append(sample)

    def observation(row):
        obs = row.get('observation') or {}
        source = dict(edition=row.get('edition'), record_id=row.get('record_id'),
                      receipt_no=row.get('receipt_no'), source_id=row.get('source_id'),
                      source_sha256=row.get('source_sha256'), url=obs.get('public_disclosure_url'))
        matches = [s for s in research_by_url[source['url']]
                   if source['url'] and obs.get('source_sha256') == s.get('source_sha256')]
        sample = matches[0] if len(matches) == 1 else None
        return dict(source=source, classification=obs.get('classification'),
                    publication_date=row.get('publication_date'), contract_date=obs.get('contract_date'),
                    amendment_receipt_no=obs.get('amendment_receipt_no'),
                    project_name=row.get('project_name'), issuer=row.get('issuer'),
                    corp_code=obs.get('corp_code'), contracting_party=obs.get('contracting_party'),
                    disclosed_amount_krw=positive(obs.get('disclosed_amount_krw')),
                    whole_contract_krw=positive(obs.get('total_amount_krw')),
                    attributable_amount_krw=positive(obs.get('attributable_amount_krw')),
                    participation_ratio=obs.get('participation_ratio'), vat_basis=obs.get('vat_basis'),
                    contract_scope=obs.get('contract_scope'), is_latest_valid=obs.get('is_latest_valid'),
                    rate_reference=dict(nominal_krw_m2=sample.get('nominal_krw_m2'),
                                        adjusted_krw_m2=sample.get('adj_2026_10_krw_m2'),
                                        total_gfa_m2=sample.get('total_gfa_m2'), area_basis='total_gfa_m2',
                                        price_reference_date=sample.get('price_reference_date'),
                                        adjustment_reference_month=research.get('reference_month'),
                                        cci_month=sample.get('cci_month'), cci_residential=sample.get('cci_residential'),
                                        source=sample, edition=research.get('edition')) if sample else None)

    histories = []
    for entry in retained['histories']:
        chain = [observation(row) for row in entry['chain']]
        first, last = chain[0], chain[-1]
        reasons = [entry['reason']] if entry['reason'] else []
        if first['classification'] != 'initial' or len(chain) < 2:
            reasons.append('initial_and_linked_change_required')
        for before, after in zip(chain, chain[1:]):
            if (after['amendment_receipt_no'] != before['source']['receipt_no']
                    or after['classification'] not in ('corrected', 'amendment')
                    or not all(before[k] and before[k] == after[k]
                               for k in ('corp_code', 'project_name', 'contracting_party'))):
                reasons.append('contract_family_identity_unconfirmed')
            if (not before['publication_date'] or not after['publication_date']
                    or before['publication_date'] >= after['publication_date']):
                reasons.append('publication_order_unconfirmed')
        if not all(item['whole_contract_krw'] and str(item['participation_ratio']) == '1'
                   and item['vat_basis'] in ('included', 'excluded')
                   and item['contract_scope'] == 'disclosed_whole_contract' for item in chain):
            reasons.append('whole_contract_vat_or_participation_unconfirmed')
        if len({item['vat_basis'] for item in chain}) != 1:
            reasons.append('vat_basis_changed')
        delta = None
        if not reasons:
            change = last['whole_contract_krw'] - first['whole_contract_krw']
            delta = dict(amount_krw=change, percent=round(100 * change / first['whole_contract_krw'], 2),
                         basis='nominal_disclosed_whole_contract_amount_not_scope_adjusted')
        rate_delta = None
        a, b = first['rate_reference'], last['rate_reference']
        if delta is not None and a and b and positive(a['nominal_krw_m2']) and positive(b['nominal_krw_m2']):
            # No unit-price change where area denominator or scope changed/is unconfirmed.
            if (positive(a['total_gfa_m2']) == positive(b['total_gfa_m2']) and positive(a['total_gfa_m2'])
                    and a['source'].get('vat_basis') == first['vat_basis']
                    and b['source'].get('vat_basis') == last['vat_basis']):
                rate_change = Decimal(str(b['nominal_krw_m2'])) - Decimal(str(a['nominal_krw_m2']))
                rate_delta = dict(nominal_krw_m2=rate_change,
                                  percent=round(100 * rate_change / Decimal(str(a['nominal_krw_m2'])), 2),
                                  basis='same_retained_total_gfa_reference_not_scope_adjusted')
        histories.append(dict(relationship=entry['relationship'], observations=chain,
                              state='reference_only' if delta is not None else 'insufficient_data',
                              amount_change=delta, unit_rate_change=rate_delta,
                              unit_rate_reason=None if rate_delta else 'comparable_receipt_bound_rate_or_area_missing',
                              reasons=sorted(set(reasons))))
    return dict(schema_version='ax409-contract-history-1',
                state='partial' if histories else 'insufficient_data', histories=histories,
                sample_count=len(histories), comparable_count=sum(h['amount_change'] is not None for h in histories),
                regional_truncated=retained['regional_truncated'],
                limitations=['Only explicit predecessor receipt links within one retained edition.',
                             'Candidate/region references are not verified target-project contracts.',
                             'Corrections may not represent a contractual price amendment; publication and contract dates are separate.',
                             'Nominal differences do not isolate inflation or changes in work scope. No new CCI adjustment.',
                             'Publication dates refer to retained disclosures, not the plan reference date.'])
