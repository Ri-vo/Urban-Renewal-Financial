"""Single-call structured interpretation via Gemini REST."""
import json
import os
import re
from time import monotonic

import requests
from urllib3.util import Timeout

from services.x1_consumer.sessions import SessionError
from .cohort_reselection import FILTER_SCHEMA

DEFAULT_MODEL = 'gemini-3.5-flash-lite'
PROMPT = """Interpret the request for the current session only.
Choose review for an integrated bid preliminary review report (통합 수주 사전검토서)
for the current selected project, without extra conditions. Return path=review and null for floor and step.
For an integrated report with extra unsupported conditions return unsupported;
never silently discard a stated condition.
Choose preliminary for explicit development changes, diagnose for standalone risk
analysis, and comparables for evidence searches. Choose preliminary for a development
candidate, diagnose for a review of current assumptions, vulnerabilities, sensitivity,
missing evidence or reconsideration conditions, and adjust for the existing price
reverse calculation. For questions about association or member burden changes (조합 부담, 조합원 부담 변화), use diagnose for supported economic scenarios, preliminary for development changes, and never interpret a requested actual individual contribution as a modeled burden. Do not silently discard unsupported requested changes. Member-count confirmation and equal allocation require a separate structured input. Do not return an inferred count or consent; for per-member-only requests return unsupported. Diagnose is read-only. For a general diagnosis return only
path=diagnose and null for floor and step. Include goal only for an explicitly stated supported metric and
threshold: metric, op (>= or <=), value as exact KRW string or ratio object
(numerator and denominator integer strings). Do not infer a price_row_id from a
housing label; explicit row ID and sale_price_krw (KRW per dwelling) may be used
only when supplied. For an economic goal with named fixed conditions, use diagnose and retain fixed as canonical names: sale_price, construction_cost, sale_start, payment_ratios, construction_duration, construction_payment, schedule, interest_rate, finance_cost, opening_cash, general_sale_units, total_units, development_scale, housing_units. For an explicit fixed current value, use fixed_values with construction_duration (months), general_sale_units or total_units (integer); the server verifies them. Use unsupported for any other fixed value. Use diagnose for economic conditions beyond legacy adjust. A housing label or area and optional floor may be given as housing_type and floor; never infer a row ID. Use goals array for multiple AND goals; goal for one. If a specific economic search grid is explicitly given, include search_bounds keyed by sale_price_krw, construction_total_krw or construction_rate_krw_m2 with lower, upper, step as KRW strings. Do not invent or drop a range. Use allowed_variables only if the user limits them. For explicit price/cost alternatives use sale_price_krw (per dwelling), construction_total_krw or construction_rate_krw_m2 (per m2), exact KRW strings. For explicit schedule alternatives return alternatives: sale_shift with signed months (earlier negative), construction_payment with pattern uniform or mid_concentrated and optional construction_end YYYY-MM, payment_transfer only when both zero-based row indices and bps are explicit. For an explicit rate scenario use interest_rate with baseline_rate_bps, alternative_rate_bps, source_note and basis; use average_balance_assumption only if average_balance_krw, months and linked_interest_krw are explicitly provided; monthly_balance_assumption only with explicit monthly_balances entries (month, balance_krw, linked_interest_krw). Convert percent to bps (1% = 100 bps) and KRW units exactly. source_note must identify the user-stated assumption, not claim an external observation. Never infer missing balances or linked interest. If required inputs are absent, return unsupported or ambiguous rather than omit a requested change.
For a request to filter/recalculate the current eligible benchmark population, use path=comparables,
exactly one purpose (construction_cost by default or construction_duration), and cohort_filters.
This is not a Finance change or ordinary retained evidence retrieval. Fields: date_from/date_to
(YYYY-MM-DD), recent_years (integer, relative to review date), province/district (exact official
Korean name), project_type (redevelopment, reconstruction, small_scale, urban_env_residential),
contract_regime (new_2024_2026 or amended_legacy_2024_2026), gfa_min_m2/gfa_max_m2
(decimal strings), gfa_deviation_percent (decimal string, 20 means ±20%), exclude_samples
(exact retained sample IDs or unique exact project names), percentile_min/percentile_max
(decimal strings, top 25% means percentile_min="75"). Do not switch the original regime or
expand the cohort. Never omit unsupported filters (including households or contractor); return
unsupported instead. Ask for clarification if an exclusion cannot be uniquely identified.
For comparables and preliminary return purposes from construction_cost,
construction_duration, development_scale, market, and (preliminary only)
public_sale_revenue. When the user limits the scope (e.g. "개발 규모 후보만"),
return only the named purposes. For a preliminary development candidate without specific purposes select cost, duration,
development_scale and public_sale_revenue; an integrated report uses review instead. For an explicit development change
put each explicitly stated development input in conditions. When both quantities and area are stated, retain both.
For example, "전체 1,000세대, 총연면적 17만㎡" gives total_units=1000 and
assumed_total_gfa_m2="170000". Use null for unspecified required fields.
Never return lower, upper, or step for development area or quantities.
Use these condition field formats: total_units, general_sale, member_including_reserved
and rental as integers; housing_units as a mapping of existing type IDs to integer quantities;
assumed_total_gfa_m2, assumed_far_gfa_m2, assumed_far_percent, and
assumed_bcr_percent as decimal strings. Use fixed for named supported fields to
preserve. Never infer a value, area definition, housing type ID or fixed condition.
Use unsupported for other condition types and ambiguity for uncertain field meanings.
For adjust: find the minimum unit sale price for one housing
type/price row so that modeled revenue covers direct construction cost
(coverage ratio >= 1 or 100%). All other session inputs stay at their current values.
Return path=unsupported for different targets, other projects, additional changes,
requested fixed values that need checking, or automatic application. Return
path=ambiguous for unclear targets, conflicting inputs, or missing housing type.
For adjust, extract housing_type as the literal type label, or a private area
such as 84㎡ if only area was requested. Copy an explicitly quoted floor label exactly; otherwise express a plain numbered
floor such as 2층 as "2". Return null when no floor is specified.
If a grid was specified, extract all three keys lower, upper and step as exact
integer KRW strings per dwelling. Multiply 만원 by 10000 and 억원 by 100000000.
For example, 50000만원 is 500000000 KRW. A phrase such as "1억원 간격" specifies step.
For example, "5억원부터 15억원까지 1억원 간격" gives lower="500000000",
upper="1500000000", step="100000000". If no grid was requested, omit lower and upper and return null for step.
Return ambiguous for partial grids or unclear pricing units.
Do not invent missing information."""

SCHEMA = {
    'type': 'object',
    'properties': {
        'path': {'type': 'string', 'enum': ['adjust', 'comparables', 'preliminary', 'diagnose', 'review', 'unsupported', 'ambiguous']},
        'purposes': {'type': 'array', 'items': {'type': 'string', 'enum': [
            'construction_cost', 'construction_duration', 'development_scale',
            'market', 'public_sale_revenue']}},
        'cohort_filters': FILTER_SCHEMA,
        'conditions': {'type': ['object', 'null'], 'additionalProperties': False,
                       'required': ['total_units', 'assumed_total_gfa_m2'], 'properties': {
            'total_units': {'type': ['integer', 'null']},
            'general_sale': {'type': 'integer'},
            'member_including_reserved': {'type': 'integer'},
            'rental': {'type': 'integer'},
            'assumed_total_gfa_m2': {'type': ['string', 'null']},
            **{key: {'type': 'string'} for key in ('assumed_far_gfa_m2',
                                                 'assumed_far_percent', 'assumed_bcr_percent')},
            'housing_units': {'type': 'object', 'additionalProperties': {'type': 'integer'}},
        }},
        'goal': {'type': 'object', 'additionalProperties': False,
                 'required': ['metric', 'op', 'value'], 'properties': {
                     'metric': {'type': 'string', 'enum': [
                         'construction_cost_coverage_ratio', 'construction_and_financing_cost_coverage_ratio',
                         'scoped_margin_before_finance', 'scoped_margin_after_finance',
                         'additional_funding_required', 'pre_financing_max_cash_shortfall',
                         'maximum_cash_deficit']},
                     'op': {'type': 'string', 'enum': ['>=', '<=']},
                     'value': {'anyOf': [{'type': 'string'}, {'type': 'object',
                         'additionalProperties': False, 'required': ['numerator', 'denominator'],
                         'properties': {'numerator': {'type': 'string'}, 'denominator': {'type': 'string'}}}]},
                 }},
        'price_row_id': {'type': 'string'},
        'sale_price_krw': {'type': 'string'},
        'fixed': {'type': 'array', 'items': {'type': 'string'}},
        **{key: {'type': 'string'} for key in ('housing_type', 'lower', 'upper')},
        'floor': {'type': ['string', 'null']},
        'step': {'type': ['string', 'null']},
    },
    'required': ['path', 'floor', 'step', 'conditions'],
    'additionalProperties': False,
}


SCHEMA['properties'].update({
    'goals': {'type': 'array', 'items': SCHEMA['properties']['goal']},
    'search_bounds': {'type': 'object', 'additionalProperties': False, 'properties': {
        key: {'type': 'object', 'additionalProperties': False, 'required': ['lower', 'upper', 'step'],
              'properties': {field: {'type': 'string'} for field in ('lower', 'upper', 'step')}}
        for key in ('sale_price_krw', 'construction_total_krw', 'construction_rate_krw_m2')}},

    'fixed_values': {'type': 'object', 'additionalProperties': False, 'properties': {
        key: {'type': 'integer'} for key in ('construction_duration', 'general_sale_units', 'total_units')}},
    'allowed_variables': {'type': 'array', 'items': {'type': 'string', 'enum': [
        'sale_price', 'construction_cost', 'schedule', 'interest_rate']}},
    **{key: {'type': 'string'} for key in ('construction_total_krw', 'construction_rate_krw_m2')},
    'alternatives': {'type': 'array', 'items': {'type': 'object', 'additionalProperties': False,
        'required': ['kind'], 'properties': {
            'kind': {'type': 'string', 'enum': ['sale_shift', 'payment_transfer', 'construction_payment', 'interest_rate']},
            'pattern': {'type': 'string', 'enum': ['uniform', 'mid_concentrated']},
            'basis': {'type': 'string', 'enum': ['monthly_balance_assumption', 'average_balance_assumption']},
            **{key: {'type': 'integer'} for key in ('months', 'from_index', 'to_index', 'bps',
                'baseline_rate_bps', 'alternative_rate_bps', 'average_balance_krw', 'linked_interest_krw')},
            **{key: {'type': 'string'} for key in ('construction_end', 'source_note')},
            'monthly_balances': {'type': 'array', 'items': {'type': 'object', 'additionalProperties': False,
                'required': ['month', 'balance_krw', 'linked_interest_krw'], 'properties': {
                    'month': {'type': 'string'}, 'balance_krw': {'type': 'integer'},
                    'linked_interest_krw': {'type': 'integer'}}}},
        }}},
})


def _remaining_timeout(deadline, connect, read):
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise SessionError('ax_gemini_budget_exhausted', 502)
    return Timeout(total=remaining, connect=min(connect, remaining), read=min(read, remaining))


def _platform_request(model, *, deadline=None):
    project = os.environ.get('GOOGLE_CLOUD_PROJECT', '')
    location = os.environ.get('GOOGLE_CLOUD_LOCATION', 'global')
    if not re.fullmatch(r'[a-z0-9-]+', project) or not re.fullmatch(r'[a-z0-9-]+', location):
        raise SessionError('ax_gemini_unavailable', 503)
    try:
        import google.auth
        from google.auth.exceptions import GoogleAuthError
        from google.auth.transport.requests import Request
    except ImportError:
        raise SessionError('ax_gemini_unavailable', 503) from None
    host = 'aiplatform.googleapis.com' if location == 'global' else f'{location}-aiplatform.googleapis.com'
    endpoint = f'https://{host}/v1/projects/{project}/locations/{location}/publishers/google/models/{model}'
    headers = {}
    try:
        credentials, _ = google.auth.default(scopes=['https://www.googleapis.com/auth/cloud-platform'])
        with requests.Session() as session:
            transport = Request(session)
            credentials.before_request(
                lambda **kwargs: transport(**{**kwargs, "timeout": 10 if deadline is None else _remaining_timeout(deadline, 3, 10)}), 'POST', endpoint, headers,
            )
    except (GoogleAuthError, requests.RequestException):
        raise SessionError('ax_gemini_failed', 502) from None
    return endpoint, headers


def generate_json(message, prompt, schema, *, max_output_tokens=1024, temperature=None, deadline=None):
    """Shared ADC/REST transport; callers own the role-specific output contract."""
    auth_mode = os.environ.get('AX_GEMINI_AUTH_MODE', 'adc')
    key = os.environ.get('GEMINI_API_KEY')
    model = os.environ.get('AX_GEMINI_MODEL', DEFAULT_MODEL)
    if not re.fullmatch(r'gemini-[a-z0-9.-]+', model):
        raise SessionError('ax_gemini_unavailable', 503)
    if key and key in message:
        raise SessionError('ax_invalid_message')
    if auth_mode == 'adc':
        endpoint, headers = (_platform_request(model) if deadline is None
                             else _platform_request(model, deadline=deadline))
    elif auth_mode == 'api_key' and key:
        endpoint = f'https://generativelanguage.googleapis.com/v1beta/models/{model}'
        headers = {'x-goog-api-key': key}
    else:
        raise SessionError('ax_gemini_unavailable', 503)
    config = {
        'responseMimeType': 'application/json',
        'responseJsonSchema': schema,
        'maxOutputTokens': max_output_tokens,
    }
    if temperature is not None:
        config['temperature'] = temperature
    if re.fullmatch(r'gemini-3[.][0-9]+-flash-lite(?:-preview(?:-[a-z0-9-]+)?)?', model):
        config['thinkingConfig'] = {'thinkingLevel': 'MINIMAL'}
    try:
        response = requests.post(
            f'{endpoint}:generateContent',
            headers=headers,
            json={
                'systemInstruction': {'parts': [{'text': prompt}]},
                'contents': [{'role': 'user', 'parts': [{'text': message}]}],
                'generationConfig': config,
            },
            timeout=(3, 15) if deadline is None else _remaining_timeout(deadline, 3, 15),
            allow_redirects=False,
        )
        if response.status_code != 200:
            raise requests.HTTPError()
    except requests.RequestException:
        raise SessionError('ax_gemini_failed', 502) from None
    try:
        candidate, = response.json()['candidates']
        if candidate['finishReason'] != 'STOP':
            raise ValueError()
        parts = candidate['content']['parts']
        return json.loads(''.join(part['text'] for part in parts if not part.get('thought')),
                          object_pairs_hook=unique_object, parse_constant=invalid_constant)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise SessionError('ax_invalid_model_response', 502) from None


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON key')
        result[key] = value
    return result


def invalid_constant(value):
    raise ValueError('non-finite JSON number')


def normalize_intent(intent):
    if isinstance(intent, dict):
        intent = dict(intent)
        for field in ('floor', 'step', 'conditions'):
            if intent.get(field) is None:
                intent.pop(field, None)
        if isinstance(intent.get('conditions'), dict):
            conditions = dict(intent['conditions'])
            for field in ('total_units', 'assumed_total_gfa_m2'):
                if conditions.get(field) is None:
                    conditions.pop(field, None)
            if conditions:
                intent['conditions'] = conditions
            else:
                intent.pop('conditions', None)
    return intent


def interpret(message):
    return normalize_intent(generate_json(message, PROMPT, SCHEMA))
