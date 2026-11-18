# Urban Renewal Financial

국내 정비사업의 초기 검토를 돕는 도구입니다. 사업지 자료와 출처를 확인하고, 분양·공사·금융 가정을 바꿔 월별 자금 흐름을 비교할 수 있습니다.

## 검토 흐름

1. **후보를 찾습니다.** 시작 화면에서 **후보를 새로 찾기**를 눌러 사업지 자료의 출처와 기준일을 확인합니다. 사업지 자료가 없으면 **새 가정 경제성 검토**에서 수지 검토를 바로 시작할 수 있습니다.
2. **가정을 입력하고 계산합니다.** 분양 수입, 공사비, 자금 조달 조건을 입력한 뒤 월별 현금흐름을 확인합니다. 가정을 바꿨다면 다시 계산해 바뀐 조건의 결과를 확인합니다.
3. **대안을 비교하고 판단을 남깁니다.** 같은 사업지의 기준안과 변경안을 비교하고, 검토 판단과 메모를 저장합니다. 저장한 제안의 입력과 메모는 같은 브라우저 탭에서 이어볼 수 있습니다.

## 로컬에서 시작하기

Python 3.12와 Node.js 22가 설치된 환경에서 저장소 루트에서 실행합니다.

```sh
python -m pip install -r requirements-dev.txt
npm --prefix frontend ci
npm --prefix frontend run build
python -m services.review_ui.server --port 8767
```

브라우저에서 [검토 화면 열기](http://127.0.0.1:8767/)를 선택합니다. 기록 자료와 예제는 API 키 없이 사용할 수 있습니다. 팀 공용 VWorld 참고 지도가 필요한 경우 [Review 서버 안내](services/review_ui/README.md#팀-공용-vworld-키로-실행하기)를 참고하세요.

## 알파에서 확인할 수 있는 범위

계산 결과는 화면에 입력한 가정의 시나리오입니다. 법적 적합성, 인허가, 분양 자격 및 실제 PF 심사는 별도 확인이 필요합니다.

## 더 보기

- [제품 명세](https://app.notion.com/p/37b605450adc8264889b818faf50a032) · [작업 현황](https://app.notion.com/p/a98605450adc82ac9fce0164aee5e3ff) · [팀 운영](https://app.notion.com/p/50f605450adc83ae9c4081d7c76d06fc)
- [개발·검증 문서](docs/README.md) · [저장소 작업 규칙](AGENTS.md)
