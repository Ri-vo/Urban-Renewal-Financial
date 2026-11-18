"""Check published input/output schema and frozen dispatch binding offline."""
import json
from pathlib import Path
import sys

from jsonschema import Draft202012Validator, FormatChecker
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from domain.finance.dev1_model import binding, calculate


def main():
    root = Path(__file__).resolve().parents[1]
    schema = json.loads((root/'contracts/dev1-v1.schema.json').read_text())
    Draft202012Validator.check_schema(schema)
    inputs = Draft202012Validator(schema, format_checker=FormatChecker())
    output_schema = dict(schema, **{'$ref': '#/$defs/result'})
    outputs = Draft202012Validator(output_schema, format_checker=FormatChecker())
    fixtures = root/'fixtures/dev1'
    expected = json.loads((fixtures/'expected_binding.json').read_text())
    for name, status in [('synthetic_financed', 'calculated'), ('zero_debt', 'calculated'),
                         ('unknown_cost', 'blocked_missing_inputs')]:
        request = json.loads((fixtures/(name+'.json')).read_text())
        inputs.validate(request)
        token = binding(request)
        result = calculate(request, token)
        outputs.validate(json.loads(json.dumps(result, default=str)))
        assert result['status'] == status, name
        if name == 'synthetic_financed':
            assert token == expected, 'published binding drift'
            request['finance']['loan']['terms_note'] += ' changed'
            stale = calculate(request, token)
            outputs.validate(stale)
            assert stale['status'] == 'stale'
    print('3 input fixtures and calculated/blocked/stale output schemas passed; binding matches.')


if __name__ == '__main__':
    main()
