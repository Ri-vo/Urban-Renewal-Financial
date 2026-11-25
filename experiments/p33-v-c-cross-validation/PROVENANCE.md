# 출처와 재현 상태

기준 main 61431791672ce84fc13115e93c06ccb6d3d9da4b. Git 객체에서 V-A 25900409a9a1ed28dc59fc1d1ef0badd836a13f7, V-B 70b3aff46e70ddc9d1b4f1563a4348b653b001fe, DATA cb7f651d95f76df7aeb93ae1788664498639fc50을 읽는다. DATA fixture 4개의 LF 해시와 V-B frozen.json SHA-256 a460683f5ebbd01ae60861cbb891180854ab047381f7a4096cf323e97c3e70b7을 검증했다. V-A의 scan과 bisect 코드를 원본 Git blob에서 로드한다.

V-A 고정 테스트는 임시 Git 추출본에서 5 passed. V-B의 원래 테스트 경로를 처음 추출하지 못해 실행하지 못했다. V-A 전체 원래 실험 재실행 및 원래 저장 결과 비교는 미완료다. 102점 실행은 DEV1 직접 호출을 사용하며 RS1 run_point와 V-B classify의 전체 교차실행은 아직 수행하지 않았다. 이 차이를 구현 검증으로 오인하지 않는다.
