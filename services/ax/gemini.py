"""Single-call structured interpretation via Gemini REST."""
import json
import os
import re

import requests

from services.x1_consumer.sessions import SessionError

DEFAULT_MODEL = 'gemini-3.5-flash-lite'
PROMPT = """Interpret the request for the current session only.
Choose comparables for evidence searches, preliminary for an assessment or development
candidate, and adjust for the existing price reverse calculation.
For comparables and preliminary return purposes from construction_cost,
construction_duration, development_scale, market, and (preliminary only)
public_sale_revenue. For an integrated preliminary review select cost, duration,
development_scale and public_sale_revenue. For an explicit development change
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
        'path': {'type': 'string', 'enum': ['adjust', 'comparables', 'preliminary', 'unsupported', 'ambiguous']},
        'purposes': {'type': 'array', 'items': {'type': 'string', 'enum': [
            'construction_cost', 'construction_duration', 'development_scale',
            'market', 'public_sale_revenue']}},
        'conditions': {'type': 'object', 'additionalProperties': False, 'properties': {
            **{key: {'type': 'integer'} for key in ('total_units', 'general_sale')},
            **{key: {'type': 'string'} for key in ('assumed_total_gfa_m2', 'assumed_far_gfa_m2',
                                                 'assumed_far_percent', 'assumed_bcr_percent')},
            'housing_units': {'type': 'object', 'additionalProperties': {'type': 'integer'}},
        }},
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
