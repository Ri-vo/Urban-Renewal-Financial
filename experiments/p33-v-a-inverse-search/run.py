"""Execute fixed P33-V-A batch, using RS1 point execution and DEV1 replay."""
from copy import deepcopy
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import platform
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from services.x1_consumer.factory import build_pipeline
from services.x1_consumer import risk
from services.x1_consumer.pipeline import Pipeline
from domain.finance.dev1_model import calculate, binding
from search import scan, bisect

HERE = Path(__file__).resolve().parent

class Evaluator:
    def __init__(self, case, axis, metric):
        self.p = build_pipeline(case)
        self.view = self.p.view()
        self.original = deepcopy(self.view)
        self.context = risk.prepare_baseline(self.view)
        self.axis, self.metric = axis, metric
        self.cache = {}
        self.calls = 0
        self.seconds = 0.0

    def __call__(self, x, fresh=False):
        if not fresh and x in self.cache:
            return self.cache[x]
        value = format(Decimal(x) / 1000, 'f') if self.axis == 'construction_cost' and self.case_is_synthetic else x
        start = perf_counter()
        self.calls += 1
        p = risk.run_point(self.view, self.p.screening_service, self.axis, value, f'research-{self.calls}', baseline_context=self.context)
        y = None
        if p['state'] == 'calculated':
            key = 'project_profit' if self.metric == 'margin' else self.metric
            y = p['metrics'][key]['alternative']
            if self.metric == 'margin' and y is not None:
                # Independently replay the exact changed input in DEV1 to obtain the denominator.
                req = deepcopy(self.view['request'])
                path = risk.AXES[self.axis][0]
                container = req
                for part in path[:-1]:
                    container = container[part]
                container[path[-1]] = value
                req.pop('semantic_scope', None)
                out = calculate(req, binding(req))
                econ = out.get('economics') or {}
                revenue = econ.get('revenue')
                if (out['status'] != 'calculated' or econ.get('scope') != 'declared_complete'
                    or econ.get('project_profit') != y or not isinstance(revenue, int) or revenue <= 0):
                    y = None
                else:
                    y = Fraction(y, revenue)
        self.seconds += perf_counter() - start
        assert self.view == self.original, 'baseline mutated'
        if not fresh:
            self.cache[x] = y
        return y

    @property
    def case_is_synthetic(self):
        return self.view['request']['plan']['site_id'] != 'gocheok4'


def serialize(v):
    if isinstance(v, Fraction):
        return {'numerator': v.numerator, 'denominator': v.denominator, 'approx': float(v)}
    if isinstance(v, Decimal):
        return str(v)
    raise TypeError(type(v).__name__)


def run():
    results = []
    for case in ('synthetic', 'r5_gocheok_hybrid'):
        for axis in ('sale_price', 'construction_cost', 'interest_rate'):
            for metric in ('project_profit', 'margin', 'maximum_cash_deficit'):
                e = Evaluator(case, axis, metric)
                request = e.view['request']
                if case == 'synthetic':
                    hi = {'sale_price': 20, 'construction_cost': 100, 'interest_rate': 2400}[axis]
                else:
                    hi = {'sale_price': 2 * request['scenario']['price_rows'][0]['price_krw'],
                          'construction_cost': int(Decimal(str(request['scenario']['construction_rate_krw_m2'])) * 2),
                          'interest_rate': 1000}[axis]
                a, b = e(0), e(hi)
                item = {'case': case, 'axis': axis, 'metric': metric, 'bounds_ticks': [0, hi],
                        'tick_unit': '0.001 KRW/m2' if case == 'synthetic' and axis == 'construction_cost' else risk.AXES[axis][1]}
                if a is None or b is None:
                    item.update(status='metric_unavailable', calls=e.calls, seconds=e.seconds)
                    results.append(item)
                    continue
                target = Fraction(a + b, 2)
                relation = 'le' if metric == 'maximum_cash_deficit' else 'ge'
                start_calls, start_seconds = e.calls, e.seconds
                grid = scan(e, 0, hi, 17, target, relation)
                item.update(target=target, grid=grid, grid_calls=e.calls, grid_seconds=e.seconds)
                if grid['monotone_sampled'] and len(grid['transitions']) == 1:
                    # These are conditional experiments, not proof of continuum monotonicity.
                    b_e = Evaluator(case, axis, metric)
                    item['bisection'] = bisect(b_e, 0, hi, target, relation)
                    item['bisection_calls'] = b_e.calls
                    item['bisection_seconds'] = b_e.seconds
                else:
                    item['bisection'] = {'status': 'not_applicable', 'candidate': None}
                item['status'] = 'completed'
                results.append(item)
    inputs = ['services/x1_consumer/risk.py', 'services/x1_consumer/fixtures/synthetic_financed.json',
              'services/review_ui/data/r5/baseline_input.json', 'tests/fixtures/rv3_r5/source_lock.json']
    output = {'source_revision': '61431791672ce84fc13115e93c06ccb6d3d9da4b', 'python': platform.python_version(),
              'platform': platform.platform(), 'files_sha256_lf': {p: sha256((ROOT / p).read_bytes().replace(b'\r\n', b'\n')).hexdigest() for p in inputs},
              'sindang10': 'blocked: no finance-ready bound input fixture identified', 'results': results}
    (HERE / 'results.json').write_text(json.dumps(output, indent=2, default=serialize, ensure_ascii=False) + '\n', encoding='utf-8')

if __name__ == '__main__':
    run()

