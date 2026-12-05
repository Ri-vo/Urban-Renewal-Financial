"""Request-local reuse must not cache quantities across financial requests."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from domain.finance import dev1_model
from services.x1_consumer.finance_input import convert_legacy_request


class QuantityReuseTests(unittest.TestCase):
    def test_calculation_reuses_c1_but_changed_plan_is_recomputed(self):
        path = Path(__file__).resolve().parents[1] / 'urban-renewal-data/fixtures/dev1/synthetic_financed.json'
        request = convert_legacy_request(json.loads(path.read_text(encoding='utf-8')))
        token = dev1_model.binding(request)
        original = dev1_model.c1.calculate
        with patch.object(dev1_model.c1, 'calculate', wraps=original) as calculate:
            result = dev1_model.calculate(request, token)
            self.assertEqual(result['status'], 'calculated')
            self.assertEqual(calculate.call_count, 1)
            changed = deepcopy(request)
            changed['plan']['areas']['below_grade_gfa_m2'] = '9000'
            stale = dev1_model.calculate(changed, token)
            self.assertEqual(stale['status'], 'stale')
            self.assertEqual(calculate.call_count, 2)
            self.assertNotEqual(stale['binding']['quantity_hash'], token['quantity_hash'])


if __name__ == '__main__':
    unittest.main()
