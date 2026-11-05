# Urban-Renewal-Financial

## ����

Python 3.12 �̻󿡼� ����� ��Ʈ�� `python run_project.py`�� �����Ѵ�. �⺻ �������ó������� ǥ�� ���̺귯���� ����ϸ� API Ű�� ���ͳ� ������ �ʿ� ����.

- C1 ���� ���� ��� �� DEV1 ���� ���ݡ���ä ��� ���� ����.
- ��ô4���� �Ϲݺо� �ڷ� ������ ���� ��� �ΰ��� 5�� ����.
- �׽�Ʈ�������ϡ����ް��� �� �ð��� ���� ��ġ �˻�.

���� ����� `urban-renewal-data/derived/integration/results.json`, `derived/scenarios/comparison.json`, `validation/pipeline.json`�� �����Ѵ�. ���� ������Ʈ �����帧 �Է��� �̿ϼ� ���·� �����Ѵ�.

## �ڵ�� �ڷ�

| ��� | ���� |
|---|---|
| `experiments/c1-quantity-validation` | ���� C1 ���� �𵨡���ࡤFixture |
| `urban-renewal-data/scripts/c1_finance_bridge.py` | ���� C1 ��ü�� �Һ��ϴ� DEV1 �ĺ� ����� |
| `urban-renewal-data/scripts/cashflow_model.py` | ���� ���� ���ݡ���ä ���� |
| `urban-renewal-data/scripts` | �������͡��ǰŷ� API ����, ���� ó�����˻� �� �ó����� ���� |
| `urban-renewal-data/data` | �����ڷῡ�� ������ ǥ���ݾס���ó����Ȯ�� �׸� |
| `urban-renewal-data/scenarios` | ������ �̿ϼ� ���� �Է� ���ø� |
| `urban-renewal-data/notes/c1_integration.md` | �ĺ� ���� ��ࡤ���� ���������� Gate |
| `urban-renewal-data/data/required_inputs.json` | ���� ��� ��꿡 �ʿ��� �ڷ� �켱���� |

API ������ ���� �����Ѵ�. ���� ����� ȯ���� `DATA_GO_KR_SERVICE_KEY`�� ����ϸ� Ű��ȯ�����ϡ����� ������ ����ҿ� �ø��� �ʴ´�.

```powershell
python urban-renewal-data/scripts/collect_nuri.py
python urban-renewal-data/scripts/collect_rtms.py --district 11530 --month 202610
```

��õ PDF ������ ���� �������� `urban-renewal-data/requirements-source.txt`�� pypdf�� ���� ��õ������ �ʿ��ϴ�. �⺻ CI�� �� API�� ȣ������ �ʴ´�.

## ���� ����

C1 ���ᡤ���� ������ �ĺ� �����̴�. X1 ���� ��� ä��, UI/API/DB, V1 ���� ���� �� ���� PF ��ü ���� ���� �ִ�. ��ô�� �������������ʱ� �ܾס�Ȯ�� ���������� ���� 0������ ä���� �ʴ´�. �о� ���԰� ����� �ݿ��� �ó����� ����� ��� ���͡�IRR�� ǥ������ �ʴ´�.

�Ϻ� ���� notes���� ����� ���� ���� ���¡����� �Ұ� ����� ���� �ִ�. ���� ���� ���¿� ���� ����� �� README�� `notes/c1_integration.md`�� ������.
