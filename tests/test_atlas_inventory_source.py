"""Pure configuration precedence; no credentials or GIS dependencies."""
import unittest
from pathlib import Path

from services.review_ui.atlas_inventory_source import DEFAULT_ATLAS_EXTRACT, inventory_source


class AtlasInventorySourceTests(unittest.TestCase):
    def test_default_is_repository_relative_and_not_postgis(self):
        self.assertEqual(inventory_source({}), ('file', str(DEFAULT_ATLAS_EXTRACT)))
        self.assertTrue(DEFAULT_ATLAS_EXTRACT.is_absolute())
        self.assertEqual(DEFAULT_ATLAS_EXTRACT.relative_to(Path(__file__).resolve().parents[1]).as_posix(),
                         'geometric_diagram/atlas-review.geojson')

    def test_explicit_extract_wins_even_if_missing(self):
        self.assertEqual(inventory_source({
            'ATLAS_PARCEL_EXTRACT': 'missing.geojson',
            'ATLAS_PARCEL_INDEX': 'index',
            'ATLAS_POSTGIS_DSN': 'configured',
        }), ('file', 'missing.geojson'))

    def test_explicit_index_wins_over_postgis(self):
        self.assertEqual(inventory_source({
            'ATLAS_PARCEL_EXTRACT': '',
            'ATLAS_PARCEL_INDEX': 'index',
            'ATLAS_POSTGIS_DSN': 'configured',
        }), ('index', 'index'))

    def test_explicit_postgis_is_not_replaced_by_bundled_extract(self):
        self.assertEqual(inventory_source({'ATLAS_POSTGIS_DSN': 'configured'}), ('postgis', None))

    def test_empty_configuration_uses_bundled_extract(self):
        self.assertEqual(inventory_source({
            'ATLAS_PARCEL_EXTRACT': '', 'ATLAS_PARCEL_INDEX': '', 'ATLAS_POSTGIS_DSN': '',
        }), ('file', str(DEFAULT_ATLAS_EXTRACT)))
