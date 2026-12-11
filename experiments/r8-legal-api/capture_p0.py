"""#426 bounded official acquisition, no operational database writes.

Run only with authorized DRF credentials. Existing R8 capture/normalize are reused.
A search result is never substituted for the full body. Output must stay private
until rights, identity and retained hashes have been separately reviewed.
"""
import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from legal_api import capture, credentials, normalize, iso_date
from services.review_ui.legal_retrieval import P0, OFFICIAL


def write(path, value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf8')


def collect(output, credential, selected):
    output = Path(output)
    output.mkdir(parents=True,exist_ok=False)
    manifest = []
    def call(law, target, op, **options):
        record = capture('A',target,op,credential,output/(law+'_'+op+'.xml'),**options)
        # R8 redacts credentials. Keep full capture evidence in the private run directory.
        write(output/(law+'_'+op+'.json'),record)
        return record

    for law,(title,known_id,target,prior) in P0.items():
        jurisdiction = '서울특별시' if target in ('ordin','plan','seoul_notice') else '대한민국'
        row = dict(law_id=law,title=title,document_type=target,jurisdiction=jurisdiction,
                   document_id=known_id,prior_full_capture_reported=prior,
                   status='not_selected',body_status='not_acquired',supplements_status='not_acquired',
                   tables_status='not_acquired',attachments_status='not_verified',
                   source_hint=OFFICIAL.get(law))
        manifest.append(row)
        try:
            if law not in selected:
                continue
            if target not in ('eflaw','ordin','admrul'):
                row.update(status='separate_official_document_required')
                continue
            if not credential:
                row.update(status='missing_credential')
                continue
            opts = dict(query=title,display=100,nw=3 if target=='eflaw' else 1)
            if target=='ordin':
                opts['org']='6110000'
            listing = call(law,target,'search',**opts)
            if listing['outcome']!='success':
                row.update(status=listing['outcome'])
                continue
            keys = {'eflaw':('법령명한글','법령ID','법령일련번호'),
                    'ordin':('자치법규명','자치법규ID','자치법규일련번호'),
                    'admrul':('행정규칙명','행정규칙ID','행정규칙일련번호')}[target]
            title_key,id_key,version_key = keys
            exact = [r for r in listing['records'] if
                     ''.join(r.get(title_key,'').split())==''.join(title.split())
                     and (not known_id or r.get(id_key)==known_id)
                     and (target!='ordin' or r.get('지자체기관명')==jurisdiction)]
            if len(exact)!=1 or listing.get('total_count',0)>len(listing['records']):
                row.update(status='exact_identity_or_listing_coverage_unresolved')
                continue
            item = exact[0]
            version, doc = item.get(version_key), item.get(id_key)
            effective = iso_date(item.get('시행일자'))
            if not version or not version.isdigit() or not doc or not effective:
                row.update(status='version_metadata_missing')
                continue
            if date.fromisoformat(effective)>date.today():
                row.update(status='future_edition_not_selected')
                continue
            row.update(document_id=doc,version_id=version,effective_date=effective)
            request = {'ID':version} if target=='admrul' else {'MST':version}
            if target=='eflaw':
                request['efYd']=item['시행일자']
            body = call(law,target,'body',**request)
            if body['outcome']!='success':
                row.update(status=body['outcome'])
                continue
            raw = (output/(law+'_body.xml')).read_bytes()
            root = ET.fromstring(raw)
            # R8 normalizer preserves the provision subtrees; additionally check
            # exact identity against the same pinned list record and echoed serial where available.
            normalized = normalize(raw,body,jurisdiction)
            echoed = root.findtext('.//'+version_key)
            promulgation = iso_date(item.get('공포일자') or item.get('발령일자'))
            amendment = item.get('공포번호') or item.get('발령번호')
            if (normalized['verification_status']!='source_normalized'
                    or normalized['document_id']!=doc
                    or ''.join(normalized['title'].split())!=''.join(title.split())
                    or normalized['effective_date']!=effective
                    or (echoed is not None and echoed!=version)
                    or (promulgation and normalized['promulgation_date']!=promulgation)
                    or (amendment and normalized['amendment_id']!=amendment)
                    or not normalized['provisions'] or root.get('coverage')):
                row.update(status='body_identity_or_version_unverified')
                continue
            # Preserve exact captured titles, no fabricated current validity or attachment completeness.
            if normalized['title']!=title:
                row.update(status='official_title_requires_review',official_title=normalized['title'])
                continue
            normalized.update(coverage='full_body_capture',saved_body_sha256=sha256(raw).hexdigest(),
                              version_echo_status='matched' if echoed else 'not_echoed',
                              attachment_status='not_verified')
            path=output/(law+'_'+version+'.json')
            write(path,normalized)
            row.update(status='captured_pending_review',body_status='captured',
                       source_url=normalized['api'],promulgation_date=normalized['promulgation_date'],
                       amendment_id=normalized['amendment_id'],retrieved_at=normalized['retrieved_at'],
                       raw_response_sha256=normalized['raw_sha256'],
                       saved_body_sha256=normalized['saved_body_sha256'],
                       normalized_sha256=sha256(path.read_bytes()).hexdigest(),normalized_file=path.name,
                       version_echo_status=normalized['version_echo_status'],
                       supplements_status='nodes_retained' if normalized['supplements_xml'] else 'none_observed',
                       tables_status='nodes_retained' if normalized['tables_xml'] else 'none_observed')
        except (OSError,ValueError,TypeError,KeyError,ET.ParseError):
            row.update(status='source_or_normalization_failure')
        finally:
            write(output/'p0_manifest.json',manifest)
    return manifest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live',action='store_true',required=True)
    parser.add_argument('--env-file',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--law',choices=tuple(P0),action='append',required=True)
    args=parser.parse_args()
    # Explicit selection avoids automatic recapture of already available material.
    rows=collect(args.output,credentials(args.env_file)['A'],set(args.law))
    print(json.dumps({row['law_id']:row['status'] for row in rows},ensure_ascii=False))


if __name__=='__main__':
    main()
