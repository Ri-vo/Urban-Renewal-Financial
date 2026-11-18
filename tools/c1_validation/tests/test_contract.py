import json
from copy import deepcopy
from decimal import Decimal as D, localcontext
from pathlib import Path
import unittest

from domain.quantity.c1_engine import calculate, mock_finance, PlanSession, ContractError, VersionConflict

ROOT = Path(__file__).resolve().parents[1]


def fixture(name):
    return json.loads((ROOT / 'fixtures' / (name + '.json')).read_text(encoding='utf-8-sig'))


class ContractTests(unittest.TestCase):
    def setUp(self):
        data = fixture('synthetic_a')
        self.p, self.s = data['plan'], data['scenario']

    def finance(self, p=None, s=None):
        scenario = deepcopy(s or self.s)
        plan = p or self.p
        scenario.update(site_id=plan['site_id'], plan_id=plan['plan_id'])
        return mock_finance(calculate(plan), scenario)

    def test_synthetic_a_fixed_oracle(self):
        q = calculate(self.p)
        expected = dict(general_sale_units='100', private_m2='6000', supply_m2='9000',
                        far_counted_gfa_m2='20000', total_gfa_m2='29000',
                        bcr_percent='25', mathematical_far_percent='200')
        for key, value in expected.items():
            self.assertEqual(q['values'][key], D(value), key)
        f = self.finance()
        self.assertEqual(f['gross_sales_krw'], 70_000_000_000)
        self.assertEqual(f['direct_construction_cost_krw'], 58_000_000_000)
        self.assertEqual(f['cash_flow'][0]['closing_krw'], -22_000_000_000)
        self.assertEqual(f['cash_flow'][1]['closing_krw'], 12_000_000_000)

    def test_synthetic_b_fixed_oracle(self):
        self.p['products'][0]['units'] = 110
        self.p['areas']['below_grade_gfa_m2'] = '9000'
        self.s['price_rows'][0]['units'] = 110
        q = calculate(self.p)['values']
        self.assertEqual(q['private_m2'], D(6600))
        self.assertEqual(q['supply_m2'], D(9900))
        self.assertEqual(q['far_counted_gfa_m2'], D(20900))
        self.assertEqual(q['total_gfa_m2'], D(30900))
        self.assertEqual(q['mathematical_far_percent'], D(209))
        f = self.finance()
        self.assertEqual(f['gross_sales_krw'], 76_000_000_000)
        self.assertEqual(f['direct_construction_cost_krw'], 61_800_000_000)
        self.assertEqual(f['cash_flow'][-1]['closing_krw'], 14_200_000_000)

    def test_independent_integer_scaled_gocheok_oracle(self):
        real = fixture('gocheok_notice')
        q = calculate(real['plan'])
        # Separate arithmetic representation: integer ten-thousandths, no calculator helpers.
        def scaled(text):
            whole, _, frac = text.partition('.')
            return int(whole)*10000 + int(frac.ljust(4, '0'))
        for key in ('private_m2', 'common_m2', 'supply_m2', 'other_common_m2', 'contract_m2'):
            independent = sum(scaled(row[key])*row['units'] for row in real['plan']['products'])
            self.assertEqual(q['values'][key]*10000, independent)
            self.assertEqual(q['values'][key], D(real['expected'][key]))
        self.assertEqual(q['values']['general_sale_units'], 576)
        self.assertEqual(q['values']['total_units'], 983)
        self.assertIsNone(q['values']['total_gfa_m2'])
        self.assertIsNone(q['values']['far_counted_gfa_m2'])
        self.assertEqual(q['legal_status'], 'needs_expert')

    def test_gocheok_33_price_rows_quantity_join(self):
        real = fixture('gocheok_notice')
        self.s['price_rows'] = real['price_rows']
        f = self.finance(real['plan'])
        independent = sum(row['units']*row['price_krw'] for row in real['price_rows'])
        self.assertEqual(len(real['price_rows']), 33)
        self.assertEqual(independent, 584_993_500_000)
        self.assertEqual(f['general_sale_revenue_krw'], independent)
        self.assertIsNone(f['gross_sales_krw'])  # unknown commercial/other revenue
        self.assertIsNone(f['direct_construction_cost_krw'])
        self.assertIsNone(f['cash_flow'])

    def test_separate_permit_bcr_no_far_reverse_engineering(self):
        p = fixture('gocheok_permit')['plan']
        q = calculate(p)
        self.assertEqual(q['values']['bcr_percent'].quantize(D('.01')), D('20.25'))
        self.assertEqual(q['values']['total_gfa_m2'], D('147240.4031'))
        for key in ('mathematical_far_percent', 'far_counted_gfa_m2', 'general_sale_units', 'construction_basis_area_m2'):
            self.assertIsNone(q['values'][key], key)

    def test_units_only_propagation(self):
        a = calculate(self.p)['values']
        self.p['products'][0]['units'] += 10
        self.s['price_rows'][0]['units'] += 10
        b = calculate(self.p)['values']
        self.assertEqual(b['supply_m2']-a['supply_m2'], 900)
        self.assertEqual(b['total_gfa_m2']-a['total_gfa_m2'], 900)
        self.assertEqual(b['below_grade_gfa_m2'], a['below_grade_gfa_m2'])
        f = self.finance()
        self.assertEqual(f['gross_sales_krw'], 76_000_000_000)
        self.assertEqual(f['direct_construction_cost_krw'], 59_800_000_000)

    def test_basement_only_propagation(self):
        a = calculate(self.p)['values']
        self.p['areas']['below_grade_gfa_m2'] = '9000'
        b = calculate(self.p)['values']
        for key in ('general_sale_units', 'far_counted_gfa_m2', 'mathematical_far_percent'):
            self.assertEqual(a[key], b[key])
        self.assertEqual(b['total_gfa_m2']-a['total_gfa_m2'], 1000)
        self.assertEqual(self.finance()['gross_sales_krw'], 70_000_000_000)
        self.assertEqual(self.finance()['direct_construction_cost_krw'], 60_000_000_000)

    def test_site_and_footprint_only_change_ratios(self):
        original = calculate(self.p)['values']
        self.p['areas']['legal_site_area_m2'] = '20000'
        self.p['areas']['building_footprint_m2'] = '3000'
        q = calculate(self.p)['values']
        self.assertEqual(q['bcr_percent'], 15)
        self.assertEqual(q['mathematical_far_percent'], 100)
        for key in ('total_gfa_m2', 'general_sale_units', 'supply_m2'):
            self.assertEqual(q[key], original[key])
        self.assertEqual(self.finance()['gross_sales_krw'], 70_000_000_000)

    def test_use_mix_and_type_composition(self):
        self.p['products'][0]['units'] = 90
        second = deepcopy(self.p['products'][0])
        second.update(type_id='S80', units=10, private_m2='80', supply_m2='110', contract_m2='110')
        self.p['products'].append(second)
        q = calculate(self.p)['values']
        self.assertEqual(q['general_sale_units'], 100)
        self.assertEqual(q['private_m2'], 6200)
        self.assertEqual(q['supply_m2'], 9200)
        self.p['areas']['commercial_far_m2'] = '3000'
        self.s['price_rows'][0]['units'] = 90
        self.s['price_rows'].append(dict(row_id='two', type_id='S80', units=10, price_krw=800000000))
        self.assertEqual(self.finance()['gross_sales_krw'], 77_000_000_000)

    def test_price_and_schedule_do_not_change_quantities(self):
        q = calculate(self.p)
        self.s['price_rows'][0]['price_krw'] = 700_000_000
        self.s['receipt_weights'] = ['0.5', '0.5']
        f = self.finance()
        self.assertEqual(calculate(self.p), q)
        self.assertEqual(f['gross_sales_krw'], 80_000_000_000)
        self.assertEqual(f['cash_flow'][0]['receipt_krw'], 40_000_000_000)

    def test_cost_and_payment_schedule_independence(self):
        q = calculate(self.p)
        self.s['construction_rate_krw_m2'] = '3000000'
        self.s['payment_weights'] = ['0.25', '0.75']
        f = self.finance()
        self.assertEqual(calculate(self.p), q)
        self.assertEqual(f['gross_sales_krw'], 70_000_000_000)
        self.assertEqual(f['direct_construction_cost_krw'], 87_000_000_000)
        self.assertEqual(f['cash_flow'][0]['payment_krw'], 21_750_000_000)

    def test_cash_conservation_and_nonzero_opening(self):
        self.s['opening_cash_krw'] = 123
        f = self.finance()
        cf = f['cash_flow']
        self.assertEqual(sum(r['receipt_krw'] for r in cf), f['gross_sales_krw'])
        self.assertEqual(sum(r['payment_krw'] for r in cf), f['direct_construction_cost_krw'])
        for i, row in enumerate(cf):
            self.assertEqual(row['closing_krw'], row['opening_krw']+row['receipt_krw']-row['payment_krw'])
            if i:
                self.assertEqual(row['opening_krw'], cf[i-1]['closing_krw'])
        self.assertEqual(cf[-1]['closing_krw'], 12_000_000_123)

    def test_rounding_residual_never_negative(self):
        self.p['products'][0]['units'] = 1
        self.s['price_rows'][0].update(units=1, price_krw=1)
        self.s['commercial_price_krw_m2'] = '0'
        self.s['construction_rate_krw_m2'] = '0'
        self.s.update(periods=['2026-11', '2026-12', '2027-01'],
                      receipt_weights=['0.5', '0.5', '0'], payment_weights=['0', '0', '1'])
        cf = self.finance()['cash_flow']
        self.assertEqual([r['receipt_krw'] for r in cf], [1, 0, 0])

    def test_unknown_area_dependency_is_not_zero(self):
        for field in ('below_grade_gfa_m2', 'commercial_far_m2', 'legal_site_area_m2'):
            with self.subTest(field=field):
                p = deepcopy(self.p)
                p['areas'][field] = None
                q = calculate(p)
                self.assertIsNone(q['values'][field])
                self.assertIn(field, q['issues'])
        self.p['areas']['below_grade_gfa_m2'] = None
        self.assertIsNone(self.finance()['direct_construction_cost_krw'])
        self.assertEqual(self.finance()['gross_sales_krw'], 70_000_000_000)

    def test_unknown_products_and_units(self):
        for unknown in (None, 'units'):
            p = deepcopy(self.p)
            if unknown is None:
                p['products'] = None
            else:
                p['products'][0]['units'] = None
            q = calculate(p)
            self.assertIsNone(q['values']['general_sale_units'])
            self.assertIsNone(q['values']['supply_m2'])

    def test_missing_product_area(self):
        self.p['products'][0]['private_m2'] = None
        q = calculate(self.p)
        self.assertIsNone(q['values']['private_m2'])
        self.assertEqual(q['values']['supply_m2'], 9000)  # separately supplied source column

    def test_missing_finance_dependencies(self):
        for field in ('price_rows', 'construction_rate_krw_m2', 'periods', 'receipt_weights', 'payment_weights', 'opening_cash_krw'):
            with self.subTest(field=field):
                s = deepcopy(self.s)
                s[field] = None
                f = self.finance(s=s)
                self.assertIsNone(f['cash_flow'])
                self.assertIn('cash_flow', f['issues'])

    def test_construction_basis_must_be_selected(self):
        self.p['construction_basis'] = None
        self.assertIsNone(self.finance()['direct_construction_cost_krw'])
        self.p.update(construction_basis='explicit', construction_basis_area_m2='100')
        self.assertEqual(self.finance()['direct_construction_cost_krw'], 200_000_000)

    def test_invalid_numbers(self):
        for invalid in ('-1', 'NaN', 'Infinity', 'junk', True, 1.5, '1e100', '0.000000001'):
            with self.subTest(invalid=invalid):
                p = deepcopy(self.p)
                p['areas']['below_grade_gfa_m2'] = invalid
                with self.assertRaises(ContractError):
                    calculate(p)

    def test_invalid_integer_quantities(self):
        for invalid in (-1, 1.5, True, '10'):
            p = deepcopy(self.p)
            p['products'][0]['units'] = invalid
            with self.subTest(invalid=invalid), self.assertRaises(ContractError):
                calculate(p)

    def test_invalid_site_and_footprint(self):
        for site, footprint in [('0', '1'), ('100', '101'), ('-1', '0')]:
            p = deepcopy(self.p)
            p['areas'].update(legal_site_area_m2=site, building_footprint_m2=footprint)
            with self.subTest(site=site), self.assertRaises(ContractError):
                calculate(p)

    def test_product_conservation_failures(self):
        for key in ('supply_m2', 'contract_m2'):
            p = deepcopy(self.p)
            p['products'][0][key] = '99'
            with self.subTest(key=key), self.assertRaises(ContractError):
                calculate(p)

    def test_unit_allocation_conservation(self):
        p = fixture('gocheok_notice')['plan']
        for key in ('total', 'general', 'categories'):
            invalid = deepcopy(p)
            if key == 'total':
                invalid['total_units'] += 1
            elif key == 'general':
                invalid['products'][0]['units'] += 1
            else:
                invalid['allocations']['reserved'] = 6  # already within 259; cannot double count
            with self.subTest(key=key), self.assertRaises(ContractError):
                calculate(invalid)

    def test_duplicate_types(self):
        self.p['products'].append(deepcopy(self.p['products'][0]))
        with self.assertRaises(ContractError):
            calculate(self.p)

    def test_mixed_units_versions_dates_rejected(self):
        for field, value in [('area_unit', 'pyeong'), ('source_version', 'other'), ('reference_date', '2025-08-14')]:
            p = deepcopy(self.p)
            if field == 'area_unit':
                p[field] = value
            else:
                p['products'][0][field] = value
            with self.subTest(field=field), self.assertRaises(ContractError):
                calculate(p)

    def test_missing_identity_and_evidence(self):
        for field in ('site_id', 'plan_id', 'source_version', 'version', 'evidence_ids', 'reference_date'):
            p = deepcopy(self.p)
            p.pop(field)
            with self.subTest(field=field), self.assertRaises(ContractError):
                calculate(p)

    def test_invalid_date_and_partition(self):
        for key, value in [('reference_date', '2026-02-30'), ('area_partition', 'automatically_legal'), ('evidence_status', 'verified_legal')]:
            p = deepcopy(self.p)
            p[key] = value
            with self.subTest(key=key), self.assertRaises(ContractError):
                calculate(p)

    def test_no_gfa_reverse_far_and_observation_conflicts(self):
        self.p['areas']['observed_total_gfa_m2'] = '1'
        with self.assertRaises(ContractError):
            calculate(self.p)
        self.p['area_partition'] = 'unknown'
        q = calculate(self.p)
        self.assertEqual(q['values']['total_gfa_m2'], 1)
        self.assertIsNone(q['values']['far_counted_gfa_m2'])

    def test_finance_invalid_price_joins(self):
        for failure in ('duplicate', 'missing', 'unknown', 'units', 'negative_price'):
            s = deepcopy(self.s)
            if failure == 'duplicate':
                s['price_rows'] *= 2
            elif failure == 'missing':
                s['price_rows'] = []
            elif failure == 'unknown':
                s['price_rows'][0]['type_id'] = 'does-not-exist'
            elif failure == 'units':
                s['price_rows'][0]['units'] = 99
            else:
                s['price_rows'][0]['price_krw'] = -1
            with self.subTest(failure=failure), self.assertRaises(ContractError):
                self.finance(s=s)

    def test_invalid_finance_schedules_and_currency(self):
        cases = [('currency', 'USD'), ('receipt_weights', ['0.1', '0.8']),
                 ('payment_weights', ['-0.1', '1.1']), ('periods', ['2026-11', '2026-11']),
                 ('periods', ['2026-12', '2026-11']), ('periods', ['2026-13']),
                 ('receipt_weights', ['1']), ('version', 0)]
        for field, value in cases:
            s = deepcopy(self.s)
            s[field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ContractError):
                self.finance(s=s)

    def test_finance_version_conflict(self):
        self.s['plan_version'] = 2
        with self.assertRaises(VersionConflict):
            self.finance()

    def test_cross_site_or_plan_same_version_rejected(self):
        for field in ('site_id', 'plan_id'):
            s = deepcopy(self.s)
            s[field] = 'another'
            with self.subTest(field=field), self.assertRaises(VersionConflict):
                mock_finance(calculate(self.p), s)

    def test_unknown_fields_and_malformed_shapes_rejected(self):
        for change in ({'unknown_edit': 1}, {'areas': []}, {'products': [None]}):
            p = deepcopy(self.p)
            p.update(change)
            with self.subTest(change=change), self.assertRaises(ContractError):
                calculate(p)

    def test_precision_not_ambient_context(self):
        real = fixture('gocheok_notice')['plan']
        with localcontext() as ctx:
            ctx.prec = 6
            self.assertEqual(calculate(real)['values']['supply_m2'], D('51160.3827'))

    def test_no_implicit_legal_certification(self):
        self.assertEqual(calculate(self.p)['legal_status'], 'needs_expert')
        self.p['area_partition'] = 'documented_partition'
        self.assertEqual(calculate(self.p)['legal_status'], 'needs_expert')


class SessionTests(unittest.TestCase):
    def setUp(self):
        data = fixture('synthetic_a')
        self.p, self.s = data['plan'], data['scenario']
        self.session = PlanSession(self.p)

    def test_edit_stales_result_and_new_version(self):
        run = self.session.execute(self.session.begin(self.s))
        self.assertTrue(self.session.accept(run))
        self.assertEqual(self.session.state, 'current')
        areas = deepcopy(self.p['areas'])
        areas['below_grade_gfa_m2'] = '9000'
        edited = self.session.edit(1, areas=areas)
        self.assertEqual(edited['version'], 2)
        self.assertEqual(self.session.state, 'stale')
        self.assertIsNone(self.session.result())
        self.assertFalse(self.session.accept(run))

    def test_stale_response_after_edit_arrives_late(self):
        pending = self.session.begin(self.s)
        self.session.edit(1, construction_basis=None)
        self.assertFalse(self.session.accept(self.session.execute(pending)))

    def test_same_plan_scenario_change_and_out_of_order(self):
        old = self.session.begin(self.s)
        self.s['version'] = 2
        self.s['price_rows'][0]['price_krw'] = 700000000
        new = self.session.begin(self.s)
        self.assertFalse(self.session.accept(self.session.execute(old)))
        self.assertTrue(self.session.accept(self.session.execute(new)))
        self.assertEqual(self.session.result()['finance']['gross_sales_krw'], 80000000000)

    def test_repeated_request_and_duplicate_response(self):
        old = self.session.begin(self.s)
        new = self.session.begin(self.s)
        self.assertFalse(self.session.accept(self.session.execute(old)))
        response = self.session.execute(new)
        self.assertTrue(self.session.accept(response))
        self.assertFalse(self.session.accept(response))

    def test_undo_restores_numbers_with_fresh_revision(self):
        old = self.session.execute(self.session.begin(self.s))
        self.session.accept(old)
        self.session.edit(1, construction_basis=None)
        restored = self.session.undo(2)
        self.assertEqual(restored['version'], 3)
        self.assertEqual(calculate(restored)['values'], calculate(self.p)['values'])
        self.assertFalse(self.session.accept(old))
        self.s['plan_version'] = 3
        response = self.session.execute(self.session.begin(self.s))
        self.assertTrue(self.session.accept(response))
        self.assertEqual(response['finance']['gross_sales_krw'], old['finance']['gross_sales_krw'])

    def test_optimistic_conflicts_leave_snapshot_unchanged(self):
        before = self.session.snapshot()
        for operation in (lambda: self.session.edit(0, construction_basis=None),
                          lambda: self.session.undo(0), lambda: self.session.edit(True)):
            with self.assertRaises(VersionConflict):
                operation()
        self.assertEqual(self.session.snapshot(), before)

    def test_invalid_edit_and_empty_undo_are_atomic(self):
        with self.assertRaises(ContractError):
            self.session.edit(1, version=22)
        with self.assertRaises(ContractError):
            self.session.edit(1, area_unit='acres')
        with self.assertRaises(ContractError):
            self.session.undo(1)
        self.assertEqual(self.session.snapshot(), self.p)

    def test_snapshot_and_result_mutations_are_isolated(self):
        snapshot = self.session.snapshot()
        snapshot['products'][0]['units'] = 999
        self.p['areas']['below_grade_gfa_m2'] = '0'
        self.assertEqual(self.session.snapshot()['products'][0]['units'], 100)
        self.assertEqual(self.session.snapshot()['areas']['below_grade_gfa_m2'], '8000')
        request = self.session.begin(self.s)
        self.s['price_rows'][0]['price_krw'] = 1
        self.assertTrue(self.session.accept(self.session.execute(request)))
        response = self.session.result()
        response['finance']['gross_sales_krw'] = 1
        self.assertEqual(self.session.result()['finance']['gross_sales_krw'], 70000000000)

    def test_wrong_snapshot_response_rejected(self):
        response = self.session.execute(self.session.begin(self.s))
        response['quantity']['plan_version'] = 99
        self.assertFalse(self.session.accept(response))

    def test_wrong_finance_binding_rejected(self):
        request = self.session.begin(self.s)
        for field in ('scenario_snapshot_hash', 'quantity_snapshot_hash', 'site_id', 'plan_id', 'plan_version'):
            response = self.session.execute(request)
            response['finance'][field] = 'wrong'
            with self.subTest(field=field):
                self.assertFalse(self.session.accept(response))

    def test_multiple_edits_and_undo(self):
        self.session.edit(1, construction_basis=None)
        self.session.edit(2, area_partition='unknown')
        self.assertEqual(self.session.undo(3)['version'], 4)
        self.assertEqual(self.session.snapshot()['area_partition'], 'synthetic_assumed')
        self.assertEqual(self.session.undo(4)['version'], 5)
        self.assertEqual(self.session.snapshot()['construction_basis'], 'total_gfa_m2')


if __name__ == '__main__':
    unittest.main()
