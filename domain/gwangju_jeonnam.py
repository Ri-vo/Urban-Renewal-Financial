"""Effective-dated legal-dong lookup aliases for the 2026-07-01 integration."""
import json
from pathlib import Path

from .korean_identifiers import validate_pnu

_REFERENCE = json.loads(Path(__file__).with_name('gwangju_jeonnam_20260701.json').read_text(encoding='utf8'))
_CURRENT = _REFERENCE['legal_dong']
_HISTORIC = {current: old for old, current in _CURRENT.items()}
_DISTRICTS = {old[:5]: current[:5] for old, current in _CURRENT.items() if old[5:] == '00000'}
_HISTORIC_DISTRICTS = {current: old for old, current in _DISTRICTS.items()}
_PROVINCES = _REFERENCE['historic_province_by_district']
PROVINCE = '전남광주통합특별시'
EFFECTIVE_DATE = _REFERENCE['effective_date']


def alternate_pnu(pnu):
    """A lookup candidate using the same lot designation, with exact source data unchanged."""
    if not validate_pnu(pnu):
        return None
    dong = pnu[:10]
    alternate = _CURRENT.get(dong) or _HISTORIC.get(dong)
    return alternate + pnu[10:] if alternate else None


def active_lookup_pnu(pnu, parcel_regions):
    if not pnu or pnu[:2] in parcel_regions:
        return pnu
    candidate = alternate_pnu(pnu)
    return candidate if candidate and candidate[:2] in parcel_regions else pnu


def alternate_district(code):
    return _DISTRICTS.get(code) or _HISTORIC_DISTRICTS.get(code)


def alternate_address(address):
    province, _, locality = (address or '').partition(' ')
    district = locality.split(' ', 1)[0]
    historic = _PROVINCES.get(district)
    if province == PROVINCE and historic:
        return f'{historic} {locality}'
    if province == historic and historic:
        return f'{PROVINCE} {locality}'
    return None
