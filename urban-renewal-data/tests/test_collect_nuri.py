import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from collect_nuri import ApiError, fetch_pages, parse_response, safe_attachment_url

def response(total, items):
    return ('<response><header><resultCode>00</resultCode></header><body>'
            f'<totalCount>{total}</totalCount><items>{items}</items></body></response>').encode()

class NuriTests(unittest.TestCase):
    def test_empty_is_valid_and_not_a_winner(self):
        self.assertEqual(parse_response(response(0,'')),(0,[]))

    def test_error_is_not_empty_success(self):
        with self.assertRaises(ApiError):
            parse_response(b'<response><header><resultCode>30</resultCode></header></response>')

    def test_pagination_and_credential_scrub(self):
        batches=iter([response(2,'<item><id>one</id></item>'),
                      response(2,'<item><id>two</id></item>')])
        def request(req, timeout):
            return io.BytesIO(next(batches))
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as folder:
            rows,total,pages=fetch_pages('https://apis.data.go.kr/example',{},'secret',Path(folder),'test',request)
            self.assertEqual((len(rows),total,pages),(2,2,2))
            self.assertTrue(all(b'secret' not in p.read_bytes() for p in Path(folder).glob('*')))

    def test_changed_total_blocks_complete_result(self):
        batches=iter([response(2,'<item><id>one</id></item>'),response(3,'<item><id>two</id></item>')])
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as folder:
            with self.assertRaises(ApiError):
                fetch_pages('https://apis.data.go.kr/example',{},'secret',Path(folder),'test',
                            lambda req,timeout:io.BytesIO(next(batches)))

    def test_attachment_origin(self):
        self.assertTrue(safe_attachment_url('https://www.g2b.go.kr/file'))
        self.assertFalse(safe_attachment_url('https://www.g2b.go.kr.evil.example/file'))
        self.assertFalse(safe_attachment_url('http://www.g2b.go.kr/file'))

if __name__=='__main__':
    unittest.main()
