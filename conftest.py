"""오프라인 시험의 공통 설정.

제품의 운영 조회 기본값은 PostgreSQL이다(#247). 보존된 파일·합성 자료로 도는 시험은 DB가 없으므로
시험 세션 전체에서 `URF_SOURCE_GEO_MODE`를 `file`로 명시한다(unittest의 setUpClass도 적용받도록 가져오기 시점에
정한다). 이미 환경에 값이 있거나 시험이 직접 정하면 그 값을 따른다.
"""
import os

os.environ.setdefault('URF_SOURCE_GEO_MODE', 'file')
# 합성(mock)·장애 시뮬레이션 원천 사례는 제품 서버에서 닫혀 있고(#247) 시험만 명시적으로 연다.
os.environ.setdefault('URF_ENABLE_SOURCE_FIXTURES', '1')
