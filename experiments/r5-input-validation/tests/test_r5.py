"""Independent expected money/schedule checks for one bounded R5 transformation."""
from copy import deepcopy
import json
from decimal import Decimal
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import validate as v


class R5Tests(unittest.TestCase):
    def test_source_versions_and_actual_r3_field_schema(self):
        v.check_sources()
        mapping = v.crosswalk()
        self.assertEqual(mapping['actual_project'], 'not_calculable')
        self.assertEqual(sum(r.get('decision') == 'verified_observed' for r in mapping['rows']), 33)
        self.assertTrue(all(r['model_path'] is None for r in mapping['rows'] if r.get('source_file') == v.R3_FILE))

    def test_migrated_c1_inputs_still_enforce_source_locks(self):
        original = v.file_hash
        for active in v.C1_HISTORICAL_INPUTS.values():
            with self.subTest(active=active):
                def digest(path):
                    return 'changed' if path == v.ROOT / active else original(path)
                with patch.object(v, 'file_hash', side_effect=digest):
                    with self.assertRaisesRegex(ValueError, 'source_snapshot_changed:'):
                        v.check_sources()

    def test_new_hybrid_against_independent_monthly_expected_values(self):
        for rate, total_interest, closing_cash in [(500, 4875000000, 280118500000),
                                                    (700, 6825000000, 278168500000)]:
            request = v.build(rate)
            result = v.validate_request(request)
            self.assertEqual(result['status'], 'calculated')
            self.assertEqual(len(result['periods']), 40)
            self.assertEqual(result['economics']['revenue'], 584993500000)
            self.assertEqual(result['economics']['cost_before_finance'], 300000000000)
            # Tabulated directly from original payment amounts, independent of weight/allocate code.
            expected_receipts = dict.fromkeys(['2025-06', '2025-11', '2026-05', '2026-10',
                                               '2027-03', '2027-08', '2028-01'], 58499350000)
            expected_receipts['2028-08'] = 175498050000
            cash = debt = 0
            for i, row in enumerate(result['periods']):
                receipt = expected_receipts.get(row['month'], 0)
                interest = 0 if i == 0 else (125000000 if rate == 500 else 175000000)
                draw = 30000000000 if i == 0 else 0
                repay = 30000000000 if i == 39 else 0
                cash += receipt - 7500000000 - interest + draw - repay
                debt += draw - repay
                self.assertEqual(row['receipts'], receipt)
                self.assertEqual(row['payments'], 7500000000)
                self.assertEqual(row['interest_paid'], interest)
                self.assertEqual(row['closing_cash'], cash)
                self.assertEqual(row['closing_debt'], debt)
            self.assertEqual(sum(p['interest_paid'] for p in result['periods']), total_interest)
            self.assertEqual(result['closing_cash'], closing_cash)
            self.assertEqual(result['closing_debt'], 0)
            self.assertIsNone(result['economics']['project_profit'])
            self.assertFalse(result['actual_project_verified'])
            self.assertEqual(result['quantity']['legal_status'], 'needs_expert')
            v.conservation(result)

    def test_unknowns_block_instead_of_zero(self):
        for path in [('finance', 'opening_debt'), ('finance', 'opening_cash')]:
            request = v.build()
            request[path[0]][path[1]] = v.evidence(None, status='unknown')
            result = v.validate_request(request)
            self.assertEqual(result['status'], 'blocked_missing_inputs')
            self.assertIsNone(result['economics'])
            self.assertIsNone(result['periods'])
        request = v.build()
        request['budget']['costs']['other'] = None
        self.assertEqual(v.validate_request(request)['status'], 'blocked_missing_inputs')
        request = v.build()
        request['finance']['schedule'][0]['fees_paid'] = None
        self.assertEqual(v.validate_request(request)['status'], 'blocked_missing_inputs')
        request = v.build()
        request['plan']['areas']['commercial_far_m2'] = None
        self.assertEqual(v.validate_request(request)['status'], 'blocked_missing_inputs')

    def test_no_automatic_unknown_cost_or_observed_loan(self):
        for source, target in [('R3.market_median', 'scenario.price_rows'),
                               ('S04.tender_limit', 'finance.loan.limit'),
                               ('R3.parcel_sample', 'plan.areas.legal_site_area_m2')]:
            with self.assertRaisesRegex(ValueError, 'invalid_source_to_model_join'):
                v.eligible(source, target)

    def test_exact_separate_deposit_weights_are_incompatible(self):
        request = v.build()
        # Actual 10m first deposit per unit / advertised total repeats in decimal.
        # Caller cannot silently round this into a different observed receipt amount.
        first = Decimal(5760000000) / Decimal(584993500000)
        shares = request['scenario']['receipt_weights']
        shares[1], shares[2] = format(first, 'f'), format(Decimal('0.1') - first, 'f')
        with self.assertRaisesRegex(ValueError, 'unsupported precision'):
            v.binding(request)

    def test_snapshot_stale_unit_and_duplicate_price_fail(self):
        request = v.build()
        token = v.binding(request)
        request['finance']['loan']['annual_rate_bps']['value'] = 700
        self.assertEqual(v.calculate(request, token)['status'], 'stale')
        request = v.build()
        request['finance']['loan']['limit']['unit'] = 'KRW_million'
        with self.assertRaisesRegex(ValueError, 'unit_mismatch'):
            v.calculate(request, v.binding(request))
        request = v.build()
        request['scenario']['price_rows'].append(deepcopy(request['scenario']['price_rows'][0]))
        with self.assertRaises(ValueError):
            v.binding(request)

    def test_active_runtime_edition_only_adds_unit_split_to_original_evidence(self):
        """reports/ stays the original evidence; the active-runtime edition adds two quantities (#354)."""
        original, edition = v.HERE / 'reports', v.HERE / v.ACTIVE_EDITION
        names = {p.name for p in edition.iterdir()}
        # official_pdf_check.json needs the authorized PDF and is not part of the offline replay.
        self.assertEqual(names, {p.name for p in original.iterdir()} - {'official_pdf_check.json'})
        added = v.active_lock()['added_quantity_values']
        self.assertEqual(added, ['member_units', 'rental_units'])
        for name in sorted(names):
            with self.subTest(name=name):
                old, new = (original / name).read_bytes(), (edition / name).read_bytes()
                self.assertNotIn(b'\r', new)
                if not name.endswith('.json'):
                    self.assertEqual(new, old)
                    continue
                old, new = json.loads(old), json.loads(new)
                if name in ('baseline_result.json', 'rate_700bps_result.json', 'unknown_result.json'):
                    values = new['quantity']['values']
                    # Independent expectation: the Gocheok 4 dataset's recorded unit split.
                    units = v.read(v.DATA_FILE)['site']
                    self.assertEqual({key: values.pop(key) for key in added},
                                     {'member_units': str(units['member_units_including_reserved']),
                                      'rental_units': str(units['rental_units'])})
                elif name == 'validation.json':
                    self.assertEqual(new.pop('active_runtime'), v.active_lock())
                    self.assertFalse(new['engine_files_changed'])
                self.assertEqual(new, old)


if __name__ == '__main__':
    unittest.main()
