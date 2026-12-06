import pytest
from domain.korean_identifiers import (build_pnu, canonical_text, jurisdiction_key, parse_lot,
    project_name_keys, project_type_key, validate_pnu)


def test_names_preserve_numbers_and_subdivisions():
    keys = lambda text: {signal.key for signal in project_name_keys(text)}
    assert keys('고척제4') == keys('고척4')
    assert keys('고척4').isdisjoint(keys('고척40'))
    assert keys('고척4구역 1지구').isdisjoint(keys('고척4구역 2지구'))
    assert '별칭' in keys('고척4구역 (별칭)')


def test_jurisdictions_and_project_type():
    aliases = {'서울': '서울특별시'}
    assert jurisdiction_key(('서울', '중구'), aliases=aliases) != jurisdiction_key(('부산', '중구'), aliases=aliases)
    assert canonical_text('  가  나 ') == '가 나'
    assert project_type_key(' 재개발 ', labels={'재개발': 'redevelopment'}) == 'redevelopment'
    assert project_type_key('기타', labels={}) is None


def test_lots_and_pnu():
    assert parse_lot('서울시 구로구 고척동 산 1-2').mountain
    assert not parse_lot('서울시 구로구 고척동 1-2').mountain
    assert parse_lot('고척동 0') is None
    pnu = build_pnu('1153010600', '2', 1, 2)
    assert validate_pnu(pnu) == pnu
    assert validate_pnu('１１５３０１０６００２０００１０００２') is None
    assert validate_pnu('1153010600200000002') is None
    for args in [('1153010600', '1', 0, 0), ('１１５３０１０６００', '1', 1, 0), ('1153010600', '1', True, 0)]:
        with pytest.raises(ValueError):
            build_pnu(*args)
