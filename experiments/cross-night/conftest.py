"""교차 구현·검수 자동 연속 작업용 고정 파일(AI가 수정하지 않음). 이 폴더의 새 모듈을 시험에서 import할 수 있게 경로만 연다."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
