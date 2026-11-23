"""Reference boundaries are disabled until a real source and crosswalk are verified."""
import unittest
from services.review_ui.atlas_redevelopment import unavailable

class ReferenceBoundaryTest(unittest.TestCase):
    def test_disabled_and_invalid_viewports(self):
        result = unavailable('bbox=126.85,37.50,126.86,37.51&zoom=17')
        self.assertEqual(result['state'], 'unavailable')
        self.assertEqual(result['features'], [])
        self.assertIsNone(result['source'])
        with self.assertRaises(ValueError): unavailable('bbox=bad&zoom=17')

if __name__ == '__main__': unittest.main()
