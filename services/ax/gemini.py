"""Single-call structured interpretation via Gemini REST."""
import json
import os
import re

import requests

from services.x1_consumer.sessions import SessionError

DEFAULT_MODEL = 'gemini-3.5-flash-lite'
PROMPT = """Interpret the request for the current session only.
Choose review for an integrated bid preliminary review report (통합 수주 사전검토서)
for the current selected project, without extra conditions. Return only path=review.
For an integrated report with extra unsupported conditions return unsupported;
never silently discard a stated condition.
Choose preliminary for explicit development changes, diagnose for standalone risk
analysis, and comparables for evidence searches. Choose preliminary for a development
candidate, diagnose for a review of current assumptions, vulnerabilities, sensitivity,
missing evidence or reconsideration conditions, and adjust for the existing price
reverse calculation. Diagnose is read-only. For a general diagnosis return only
path=diagnose. Include goal only for an explicitly stated supported metric and
threshold: metric, op (>= or <=), value as exact KRW string or ratio object
(numerator and denominator integer strings). Do not infer a price_row_id from a
housing label; explicit row ID and sale_price_krw (KRW per dwelling) may be used
only when supplied. Do not promise rate or schedule analysis in diagnose.
For comparables and preliminary return purposes from construction_cost,
construction_duration, development_scale, market, and (preliminary only)
public_sale_revenue. For a preliminary development candidate without specific purposes select cost, duration,
development_scale and public_sale_revenue; an integrated report uses review instead. For an explicit development change
include only stated conditions in conditions: total_units and general_sale as
integers; housing_units as a mapping of existing type IDs to integer quantities;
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
such as 84㎡ if only area was requested. Include floor only if specified.
If a grid was specified, extract lower, upper and step as exact integer KRW strings
per dwelling, converting units such as 억원 and 만원. Omit all three if no grid
was requested. Return ambiguous for partial grids or unclear pricing units.
Do not invent missing information."""

SCHEMA = {
    'type': 'object',
    'properties': {
        'path': {'type': 'string', 'enum': ['adjust', 'comparables', 'preliminary', 'diagnose', 'review', 'unsupported', 'ambiguous']},
        'purposes': {'type': 'array', 'items': {'type': 'string', 'enum': [
            'construction_cost', 'construction_duration', 'development_scale',
            'market', 'public_sale_revenue']}},
        'conditions': {'type': 'object', 'additionalProperties': False, 'properties': {
            **{key: {'type': 'integer'} for key in ('total_units', 'general_sale')},
            **{key: {'type': 'string'} for key in ('assumed_total_gfa_m2', 'assumed_far_gfa_m2',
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
        **{key: {'type': 'string'} for key in ('housing_type', 'floor', 'lower', 'upper', 'step')},
    },
    'required': ['path'],
    'additionalProperties': False,
}


def interpret(message):
    key = os.environ.get('GEMINI_API_KEY')
    model = os.environ.get('AX_GEMINI_MODEL', DEFAULT_MODEL)
    if not key or not re.fullmatch(r'gemini-[a-z0-9.-]+', model):
        raise SessionError('ax_gemini_unavailable', 503)
    if key in message:
        raise SessionError('ax_invalid_message')
    config = {
        'responseMimeType': 'application/json',
        'responseJsonSchema': SCHEMA,
        'maxOutputTokens': 512,
    }
    if re.fullmatch(r'gemini-3[.][0-9]+-flash-lite(?:-preview(?:-[a-z0-9-]+)?)?', model):
        config['thinkingConfig'] = {'thinkingLevel': 'MINIMAL'}
    try:
        response = requests.post(
            f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
            headers={'x-goog-api-key': key},
            json={
                'systemInstruction': {'parts': [{'text': PROMPT}]},
                'contents': [{'parts': [{'text': message}]}],
                'generationConfig': config,
            },
            timeout=(3, 15),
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
        return json.loads(''.join(part['text'] for part in parts if not part.get('thought')))
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise SessionError('ax_invalid_model_response', 502) from None
