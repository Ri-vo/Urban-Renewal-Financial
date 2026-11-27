"""후속 확인: 받은 공시 zip에서 키워드 주변 줄을 뽑는다. 사용: fu_scan.py <zip>... -- <키워드>..."""
import re
import sys
import zipfile

args = sys.argv[1:]
cut = args.index('--')
zips, words = args[:cut], args[cut + 1:]
for zp in zips:
    with zipfile.ZipFile(zp) as z:
        for name in z.namelist():
            raw = z.read(name).decode('utf-8', 'ignore')
            text = re.sub(r'<(TR|P|BR|TITLE)[^>]*>', '\n', raw, flags=re.I)
            text = re.sub(r'<(TD|TE|TH|TU)[^>]*>', ' | ', text, flags=re.I)
            text = re.sub(r'<[^>]+>', '', text)
            lines = [re.sub(r'\s+', ' ', ln).strip(' |') for ln in text.split('\n')]
            lines = [ln for ln in lines if ln]
            out = name.rsplit('.', 1)[0] + '.lines.txt'
            with open(zp.rsplit('\\', 1)[0].rsplit('/', 1)[0] + '/' + out, 'w', encoding='utf-8') as fh:
                for i, ln in enumerate(lines, 1):
                    fh.write(f'{i}\t{ln}\n')
            hits = [(i, ln) for i, ln in enumerate(lines, 1) if any(w in ln for w in words)]
            print(f'== {name} 줄 {len(lines)} 적중 {len(hits)}')
            for i, ln in hits[:12]:
                print(f'  L{i}: {ln[:230]}')
