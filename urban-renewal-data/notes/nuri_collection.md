# �������� �ϰ� ����

����: `python scripts/collect_nuri.py`

�⺻ ����� `R25BK01062234` ����, `000` ������. ���� `DATA_GO_KR_SERVICE_KEY`�� ȯ�溯�� �Ǵ� Windows ����� ȯ�濡�� ������ Ű�� ��¡���û��Ͽ� �������� �ʴ´�.

## ���

- ����: PrvtBidNtceService/getPrvtBidPblancListInfoServc, inqryDiv=4
- ����: PrvtScsbidInfoService/getPrvtOpengResultListInfo, inqryDiv=4
- ��������: PrvtScsbidInfoService/getPrvtScsbidListSttus, inqryDiv=4
- ���: PrvtCntrctInfoService/getPrvtCntrctInfoListPPSSrch, inqryDiv=3, ntceNo�� ������ȣ ����
- ���� ��: �������信�� ���� ��ȯ�� ��������������ȣ�� getPrvtOpengResultListInfoOpengCompt ��ȸ
- ÷��: �ش� ���� ������ ��ȯ�� ntceSpecDocUrl1~10�� ���. ���� ���� �������� HTTPS ���ϸ� ���������� ���ϸ� ��� ���� ��ȣ�� �������� ������ Ȯ���ڸ� ����Ѵ�.

���� ������ `raw/api_docs`�� �������������� �������� 3����. �� ����� ��ȸ���� ���ڰ� �ٸ��� �ݿ��ߴ�. ������������������ bidNtceNo�� ����� ntceNo�� ȥ������ �ʴ´�.

## ���

���ึ�� `raw/procurement/<������ȣ>/<UTC����ð�>`�� ���� XML�� ÷�� ������ �����Ѵ�. `data/procurement/<������ȣ>/<UTC����ð�>`���� notice/opening/award/contract/opening_detail JSON�� summary.json�� �����Ѵ�. ���� ������ ����� �ʴ´�.

API �����ڵ�, �������� �ѰǼ� ��ġ, �����Ǽ��� �ѰǼ� ��ġ, ������ȣ ��ġ�� Ȯ���Ѵ�. ������ ���� 0���� �����Ѵ�. summary.success�� �ֿ� 4�� ��ȸ ���� �����̸�, ÷�Ρ������� ���� ���δ� ���� �ʵ��.

�� ������ ��ࡤ�������� �����縦 �������� �ʴ´�. �����ݾס��������� �����ܾס�PF �ݸ��� ������� �ʴ´�. ÷�� �����̳� ������ �ʿ��� ����� ������ API�� ���Եȴٰ� �������� �ʴ´�.

## ���� ����

�������� �׽�Ʈ 5�� ���. ���� API ������ ���� ȯ���� ��Ʈ��ũ URLError�� ��Ȯ���̴�. ������� �Ϲ� CMD���� ���� �� ���� ����� ��ȯ �ʵ带 Ȯ���ؾ� �Ѵ�.
