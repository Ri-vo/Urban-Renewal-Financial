"""Serialize RT1 contract examples using the existing offline providers."""
import json

from services.review_ui.sources import CASES as SOURCE_CASES, inspect
from services.x1_consumer.api import CASES, build_pipeline, decimal_json, example
from services.x1_consumer.sessions import SessionStore


def fixtures():
    store = SessionStore(lambda case: build_pipeline(case, calculate=False))
    a, b = store.create(), store.create()
    unavailable = store.compare(a['session_id'], b['session_id'], 0, 0)
    calculated = [
        store.command(session['session_id'], dict(operation='calculate', operation_id='calculate',
                                                revision=session['view']['revision']))
        for session in (a, b)
    ]
    available = store.compare(a['session_id'], b['session_id'], 1, 1)
    return dict(
        # 예시는 사례 이름으로 고른다. CASES 맨 앞에 manual·illustrative가 추가된 뒤(a145f6c)
        # 위치(0번·2번)로 고르던 계약 시험이 다른 사례를 보게 됐다.
        example_cases=list(CASES),
        examples=[example(case) for case in CASES],
        sources=[inspect(case) for case in SOURCE_CASES],
        sessions=[a, b, *calculated],
        comparisons=[available, unavailable],
    )


if __name__ == '__main__':
    print(json.dumps(fixtures(), default=decimal_json))
