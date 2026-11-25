"""Generate site-scoped research fixtures from verified extraction and explicit assumptions."""
from extract_p0 import HERE, dump, read, sha

FIXTURES = HERE/'fixtures'

def rekey(request, site, scope, version):
    key = f'p33-data-{site}-{scope}-v{version}'
    request['plan'].update(plan_id=key,version=version,source_version=key)
    request['scenario'].update(plan_id=key,scenario_id=key,plan_version=version,version=version)
    return request

def main():
    cross = read(HERE/'site_crosswalk_p0.json')
    g = rekey(read(FIXTURES/'gocheok4.scenario.v1.json'),'gocheok4','scenario',3)
    g['budget']['scope_note'] = ('Original sale notice and R5 cash timing with assumed full collection. '
        'Retains R5 assumed KRW 300bn direct costs because the amended rate lacks a verified contract area. '
        'The September 2025 booking amount is the proxy for a single synthetic draw. '
        'Limit is a tender-amount proxy, 500 bps and 2028-08 repayment are assumptions. '
        'Relocation facility and aggregate project cost are external scope checks. Partial account.')
    finance = g['finance']
    finance['loan']['limit'].update(value=220_000_000_000,status='assumed',
        note='G1 proposed procurement amount used as a scenario credit ceiling.')
    finance['loan']['terms_note'] = 'Assumed project-only facility, opening-balance interest, and R5 terminal repayment. G1 tender dates are external evidence.'
    for index, row in enumerate(finance['schedule']):
        row['debt_draw'].update(value=170_200_000_000 if row['month']=='2025-09' else 0,
            note='Synthetic single draw placed in booking reference month. No actual monthly draw ledger.')
        row['principal_repayment'].update(value=170_200_000_000 if index==39 else 0,
            note='Assumed full repayment in the last R5 scenario period.')
    gp = rekey(read(FIXTURES/'gocheok4.partial.v1.json'),'gocheok4','partial',3)
    gp['plan']['evidence_ids'] += ['Guro-2024-161','Cleanup-968091','SMG-32086338']
    s = rekey(read(FIXTURES/'sindang10.partial.v1.json'),'sindang10','partial',2)
    planning = cross['sindang10']
    s['plan'].update(total_units=planning['total'],allocations=dict(general_sale=None,
        member_including_reserved=None,rental=planning['rental']),reference_date='2026-05-28',
        evidence_ids=['Junggu-2026-21','DART-20251223800423','DART-20251223800465'])
    s['budget']['scope_note'] = ('2026-21 planning quantities with unverified member versus general-sale split. '
        'Original 2025 consortium contract, 42 months from actual commencement, remains external evidence '
        'pending design scope alignment, contract-area denominator and actual commencement.')
    files = {}
    for name,value in [('gocheok4.scenario.v3.json',g),('gocheok4.partial.v3.json',gp),('sindang10.partial.v2.json',s)]:
        path=FIXTURES/name
        dump(path,value)
        files[name]=sha(path)
    dump(HERE/'source_manifest_p0.json',dict(fixtures_lf_sha256=files,
          acquisition_logs=['acquisition_p0.json','acquisition_p0_links.json','acquisition_p0_attachments.json'],
          crosswalk='site_crosswalk_p0.json'))

if __name__=='__main__':
    main()
