"""Format discovery and fail-closed strategy contracts; no live requests."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
import formats as f


class FormatContracts(unittest.TestCase):
    def test_magic_over_extension_or_mime(self):
        self.assertEqual(f.detect(b'<!DOCTYPE html><html>500 PDF download failed</html>'),'HTML')
        self.assertEqual(f.detect(b'%PDF-1.7\n'),'PDF')
        self.assertEqual(f.detect(b'\xff\xd8\xffabc'),'JPG')
        self.assertEqual(f.detect(b'\x89PNG\r\n\x1a\nabc'),'PNG')
        self.assertEqual(f.detect(b'SQLite format 3\x00'),'SQLite_candidate')

    def test_metadata_is_not_geometry(self):
        self.assertEqual(f.detect(b'{"landUses":{"field":[],"totalCount":0}}'),'JSON_metadata')
        self.assertEqual(f.detect(b'{"type":"FeatureCollection","features":[]}'),'GeoJSON')
        self.assertEqual(f.detect(b'<root><notice>known</notice></root>'),'XML_metadata')
        self.assertEqual(f.detect(b'<wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs" xmlns:gml="http://www.opengis.net/gml"/>'),'XML_GML')

    def test_source_bytes_and_crs_missing_stay_explicit(self):
        data=b'{"type":"FeatureCollection","features":[{"type":"Feature","properties":{},"geometry":{"type":"Point","coordinates":[127,37]}}]}'
        with tempfile.TemporaryDirectory(dir=f.ROOT/'.test-tmp') as tmp:
            path=Path(tmp)/'not-a-geometry.pdf';path.write_bytes(data)
            with self.assertRaisesRegex(ValueError,'hash mismatch'):
                f.inspect_file(path,{'id':'synthetic','sha256':'wrong'})
            result=f.inspect_file(path,{'id':'synthetic','sha256':f.digest(data)})
            self.assertTrue(result['geometry_available']);self.assertIsNone(result['crs'])
            self.assertFalse(result['official_boundary_verified']);self.assertIsNone(result['derived_boundary'])

    def test_actual_raster_pdf_and_outlined_document_are_separate(self):
        inspected=f.load(HERE/'reports/format_inspections.json')['records']
        raster=next(r for r in inspected if r['id']=='r7-yeongtong-raster')
        self.assertEqual(raster['format'],'PDF_raster');self.assertEqual(raster['vector_primitives'],0)
        self.assertEqual(raster['inspected_pages'][0]['images'],1)
        document=next(r for r in inspected if r['id']=='alternate-691-6f23605fc8')
        self.assertGreater(document['vector_primitives'],0)
        self.assertFalse(document['geometry_available']);self.assertFalse(document['official_boundary_verified'])
        self.assertEqual(document['inspected_pages'][13]['images'],30)
        default=next(r for r in inspected if r['id']=='r8a-default-GML')
        self.assertFalse(default['redevelopment_layer_present'])
        self.assertEqual(default['observed_layers'],['dt_d022','dt_d023','dt_d024'])
        target=next(r for r in inspected if r['id']=='target-GML-example')
        self.assertTrue(target['redevelopment_layer_present'])
        self.assertIn('dt_d029',target['observed_layers'])
        self.assertFalse(target['official_boundary_verified'])

    def test_alternative_original_recovery_is_not_boundary_verification(self):
        records=f.load(HERE/'reports/format_inspections.json')['records']
        recovered=[r for r in records if r['id'].startswith('alternate-')]
        self.assertEqual(len(recovered),5)
        self.assertTrue(all(r['http_status']==200 for r in recovered))
        self.assertEqual(sorted(r['format'] for r in recovered),['JPG','JPG','PDF_vector_or_mixed','PDF_vector_or_mixed','PDF_vector_or_mixed'])
        self.assertTrue(all(not r['official_boundary_verified'] for r in recovered))

    def test_jurisdiction_matrix_never_infers_absence(self):
        matrix=f.load(HERE/'reports/source_format_jurisdiction_matrix.json')
        self.assertEqual(len(matrix),17*11)
        self.assertEqual(len({r['jurisdiction'] for r in matrix}),17)
        self.assertTrue(all(r['suitable_authoritative_vector_absence']=='not_confirmed' for r in matrix))
        self.assertTrue(all(not r['official_boundary_verified'] and not r['complete_PNU_verified'] for r in matrix))
        self.assertTrue(all(r['availability']=='not_tested' for r in matrix if r['format'] in ('GeoPackage','PNG','WMS_image')))

    def test_format_stage_denominators_and_nonpromotion(self):
        cells=f.load(HERE/'reports/format_stage_coverage.json')
        all_cells=[r for r in cells if r['jurisdiction']=='ALL']
        self.assertEqual(len(all_cells),13*6)
        self.assertTrue(all(r['catalog_denominator']==1566 for r in all_cells))
        self.assertTrue(all(r['observed_verified_numerator']==0 for r in cells if r['stage'] in ('official_boundary','complete_pnu')))
        for r in cells:
            self.assertEqual(sum(r[k] for k in ('success','failure','blocked','untested')),r['catalog_denominator'])
            self.assertGreaterEqual(r['blocked'],0)
        cad=next(r for r in all_cells if r['format']=='GeoJSON' and r['stage']=='cadastral')
        self.assertEqual(cad['observed_verified_numerator'],3)
        native=next(r for r in all_cells if r['format']=='CSV' and r['stage']=='catalogued')
        self.assertEqual(native['observed_verified_numerator'],1566)

    def test_preflight_and_independent_positional_accuracy(self):
        strategy=f.require_preflight()
        self.assertFalse(strategy['image_extraction_enabled'])
        self.assertFalse(strategy['national_authoritative_boundary_extraction_enabled'])
        self.assertFalse(strategy['new_format_specific_adapter_required'])
        self.assertIsNone(strategy['georeferencing_protocol']['measured_rmse_m'])
        broken=copy.deepcopy(strategy);broken['assessment_semantic_sha256']='wrong'
        original=f.load
        with patch.object(f,'load',side_effect=lambda p:broken if Path(p).name=='format_strategy.json' else original(p)):
            with self.assertRaisesRegex(ValueError,'hash mismatch'):f.require_preflight()
        broken=copy.deepcopy(strategy);broken['image_extraction_enabled']=True
        with patch.object(f,'load',side_effect=lambda p:broken if Path(p).name=='format_strategy.json' else original(p)):
            with self.assertRaisesRegex(ValueError,'unsupported boundary'):f.require_preflight()
        value={'a':1,'b':[2]}
        self.assertEqual(f.semantic_hash(value),f.semantic_hash(json.loads(json.dumps(value,indent=4))))


if __name__=='__main__':unittest.main()
