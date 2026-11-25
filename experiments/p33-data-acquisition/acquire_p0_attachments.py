"""Recover the official gazette and the public refinancing HWP."""
import json
from urllib.parse import quote
from acquire_p0 import HERE, public, raw, run, secrets

if __name__=='__main__':
    filename=quote('신당10 정비계획 변경 고시문(서울시보 26.05.28.).pdf')
    gazette='https://urban.seoul.go.kr/UpisArchive/DATA/PM/pdf/11140TTC202606040007/'+filename
    jobs=[public('S4_gazette',gazette)]
    response=json.loads((raw/'G1_attachment_list.bin').read_bytes())
    attachment,=response['attachList']
    jobs.append(public('G1_attachment','https://cleanup.seoul.go.kr/service/opendata/transfer-atchmnFl/fileDownLoad.do',
        dict(filePath=attachment['FILE_PATH'],fileName=attachment['FILE_ID'],saveAs=attachment['FILE_NM'])))
    rows=[run(job,raw,secrets) for job in jobs]
    (HERE/'acquisition_p0_attachments.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
