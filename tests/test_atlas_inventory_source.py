"""Pure configuration precedence; no credentials or GIS dependencies."""
import unittest

from services.review_ui.atlas_inventory_source import inventory_source


class AtlasInventorySourceTests(unittest.TestCase):
    def test_no_configuration_is_unconfigured(self):
        self.assertEqual(inventory_source({}), ('unconfigured', None))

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

    def test_explicit_postgis_is_not_replaced(self):
        self.assertEqual(inventory_source({'ATLAS_POSTGIS_DSN': 'configured'}), ('postgis', None))

    def test_empty_configuration_is_unconfigured(self):
        self.assertEqual(inventory_source({
            'ATLAS_PARCEL_EXTRACT': '', 'ATLAS_PARCEL_INDEX': '', 'ATLAS_POSTGIS_DSN': '',
        }), ('unconfigured', None))
