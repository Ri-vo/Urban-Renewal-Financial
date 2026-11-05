"""Read HWP v5 text records from CFB without opening or executing the document."""
import json
import re
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
END = 0xFFFFFFFE

class CompoundFile:
    def __init__(self, data):
        if data[:8] != bytes.fromhex('d0cf11e0a1b11ae1'):
            raise ValueError('not_cfb')
        self.data = data
        self.sector_size = 1 << struct.unpack_from('<H', data, 30)[0]
        self.mini_size = 1 << struct.unpack_from('<H', data, 32)[0]
        difat = list(struct.unpack_from('<109I', data, 76))
        sector, count = struct.unpack_from('<II', data, 68)
        for _ in range(count):
            values = struct.unpack('<'+'I'*(self.sector_size//4), self.sector(sector))
            difat.extend(values[:-1])
            sector = values[-1]
        fat_count = struct.unpack_from('<I', data, 44)[0]
        self.fat = []
        for sector in [x for x in difat if x < 0xFFFFFFFA][:fat_count]:
            self.fat.extend(struct.unpack('<'+'I'*(self.sector_size//4), self.sector(sector)))
        directory = self.chain(struct.unpack_from('<I', data, 48)[0], self.fat, self.sector)
        self.entries = []
        for offset in range(0, len(directory), 128):
            entry = directory[offset:offset+128]
            name_size = struct.unpack_from('<H', entry, 64)[0]
            if name_size < 2:
                continue
            self.entries.append(dict(name=entry[:name_size-2].decode('utf-16le'),
                kind=entry[66], start=struct.unpack_from('<I', entry, 116)[0],
                size=struct.unpack_from('<Q', entry, 120)[0]))
        root = next(e for e in self.entries if e['kind'] == 5)
        self.mini_stream = self.chain(root['start'], self.fat, self.sector)[:root['size']]
        mini_start = struct.unpack_from('<I', data, 60)[0]
        mini_bytes = self.chain(mini_start, self.fat, self.sector)
        self.mini_fat = list(struct.unpack('<'+'I'*(len(mini_bytes)//4), mini_bytes))
        self.cutoff = struct.unpack_from('<I', data, 56)[0]

    def sector(self, sid):
        start = (sid+1)*self.sector_size
        return self.data[start:start+self.sector_size]

    @staticmethod
    def chain(sid, fat, get):
        chunks, seen = [], set()
        while sid < 0xFFFFFFFA:
            if sid in seen or sid >= len(fat):
                raise ValueError('invalid_sector_chain')
            seen.add(sid)
            chunks.append(get(sid))
            sid = fat[sid]
        return b''.join(chunks)

    def read(self, entry):
        if entry['size'] < self.cutoff:
            data = self.chain(entry['start'], self.mini_fat,
                lambda sid: self.mini_stream[sid*self.mini_size:(sid+1)*self.mini_size])
        else:
            data = self.chain(entry['start'], self.fat, self.sector)
        return data[:entry['size']]

def paragraph_text(data):
    units = struct.unpack('<'+'H'*(len(data)//2), data)
    kept, i = [], 0
    extended = set(range(1,10)) | {11,12} | set(range(14,24))
    while i < len(units):
        u = units[i]
        if u in extended:
            kept.append(32)
            i += 8
        else:
            kept.append(u if u >= 32 else 32)
            i += 1
    return struct.pack('<'+'H'*len(kept), *kept).decode('utf-16le', errors='replace').strip()

def extract(path):
    cfb = CompoundFile(path.read_bytes())
    header = cfb.read(next(e for e in cfb.entries if e['name'] == 'FileHeader'))
    flags = struct.unpack_from('<I', header, 36)[0]
    if flags & 2 or flags & 4:
        raise ValueError('encrypted_or_distribution_document_unsupported')
    sections = sorted((e for e in cfb.entries if re.fullmatch(r'Section\d+', e['name'])),
        key=lambda e: int(e['name'][7:]))
    paragraphs = []
    for entry in sections:
        raw = cfb.read(entry)
        if flags & 1:
            raw = zlib.decompress(raw, -15)
        offset = 0
        while offset < len(raw):
            h = struct.unpack_from('<I', raw, offset)[0]
            offset += 4
            tag, size = h & 1023, h >> 20
            if size == 4095:
                size = struct.unpack_from('<I', raw, offset)[0]
                offset += 4
            payload = raw[offset:offset+size]
            if len(payload) != size:
                raise ValueError('truncated_record')
            offset += size
            if tag == 67:
                text = paragraph_text(payload)
                if text:
                    paragraphs.append(text)
    return '\n'.join(paragraphs)+'\n'

if __name__ == '__main__':
    output = ROOT/'derived/source_text'
    output.mkdir(parents=True, exist_ok=True)
    for path in (ROOT/'raw/source_documents').glob('*.hwp'):
        result = extract(path)
        target = output/(path.stem+'.txt')
        target.write_text(result, encoding='utf-8')
        print(json.dumps(dict(file=path.name, characters=len(result), output=str(target)), ensure_ascii=True))
