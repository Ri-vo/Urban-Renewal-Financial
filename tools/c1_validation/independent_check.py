"""Independent integer expectations: no arithmetic helpers imported from the model.

This checks implementations against another numeric representation. It is not
an independent human review or original-source transcription audit.
"""
from copy import deepcopy
from itertools import product


def check_grid(base_plan, base_scenario, quantity_calculator, finance_adapter):
    checks = []
    for units, basement, site in product((0, 1, 100, 110), (0, 8000, 9000), (10000, 20000)):
        plan, scenario = deepcopy(base_plan), deepcopy(base_scenario)
        plan['products'][0]['units'] = units
        plan['areas'].update(below_grade_gfa_m2=str(basement), legal_site_area_m2=str(site))
        scenario['price_rows'][0]['units'] = units
        quantities = quantity_calculator(plan)['values']
        finance = finance_adapter(quantity_calculator(plan), scenario)
        # Independent whole-unit oracle, expressed in integer ten-thousandths.
        supply_scaled = units * 900000
        far_scaled = supply_scaled + 110000000
        gfa_scaled = far_scaled + 10000000 + basement*10000
        assert quantities['supply_m2']*10000 == supply_scaled
        assert quantities['far_counted_gfa_m2']*10000 == far_scaled
        assert quantities['total_gfa_m2']*10000 == gfa_scaled
        assert quantities['mathematical_far_percent']*site*100 == far_scaled
        expected_sales = units*600000000 + 10000000000
        expected_cost = gfa_scaled*200
        assert finance['gross_sales_krw'] == expected_sales
        assert finance['direct_construction_cost_krw'] == expected_cost
        assert finance['cash_flow'][-1]['closing_krw'] == expected_sales-expected_cost
        checks.append({'units': units, 'basement_m2': basement, 'site_m2': site, 'passed': True})
    return checks
