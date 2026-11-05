"""Read HWP5 paragraph text for evidence inspection; never publish owner/contact data."""
import re
import struct
import sys
import zlib
from pathlib import Path
import olefile


def text_from_hwp(path):
    doc=olefile.OleFileIO(path)
    header=doc.openstream('FileHeader').read()
    compressed=bool(struct.unpack_from('<I',header,36)[0]&1)
    paragraphs=[]
    for name in doc.listdir():
        if len(name)!=2 or name[0]!='BodyText':continue
        data=doc.openstream(name).read()
        if compressed:data=zlib.decompress(data,-15)
        offset=0
        while offset+4<=len(data):
            record=struct.unpack_from('<I',data,offset)[0];offset+=4
            tag=record&1023;size=record>>20
            if size==4095:size=struct.unpack_from('<I',data,offset)[0];offset+=4
            value=data[offset:offset+size];offset+=size
            if tag==67:
                paragraphs.append(re.sub(r'[\x00-\x1f]',' ',value.decode('utf-16-le',errors='replace')))
    doc.close()
    return '\n'.join(paragraphs)


if __name__=='__main__':
    path=Path(sys.argv[1]);out=path.with_suffix('.extracted.txt');out.write_text(text_from_hwp(path),encoding='utf8');print('extracted',out.name)
