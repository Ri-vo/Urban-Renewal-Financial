import csv, json, tempfile, unittest
from pathlib import Path
from openpyxl import Workbook
from services.data_adapter.regional import iter_structured, normalize_fields, normalize_mapped_row, numeric

class RegionalNormalizationTests(unittest.TestCase):
    def test_zero_missing_ambiguous_and_explicit_percent(self):
        cfg={'kind':'percent_excel','unit':'percent','semantic':'new_build_far','column':1}
        self.assertEqual(numeric(2.8,cfg,'0%')['value'],'280.0')
        self.assertEqual(numeric('250%',cfg,'General')['value'],'250')
        self.assertEqual(numeric('120~300%',cfg,'General')['status'],'ambiguous')
        self.assertEqual(numeric(None,cfg,'0%')['status'],'missing')
        self.assertEqual(numeric(0,cfg,'0%')['status'],'explicit_zero')
        self.assertEqual(numeric(2.8,cfg,'General')['reason'],'percent_unit_not_explicit')

    def test_incompatible_scope_and_fractional_households(self):
        m={'area_m2':{'column':'area','kind':'number','unit':'m2','semantic':'zone_or_site_area_unspecified','compatibility':'ambiguous_scope'},
           'households':{'column':'units','kind':'integer','unit':'households','semantic':'planned'}}
        data=normalize_fields({'area':{'value':'1,200','format':None},'units':{'value':'3.5','format':None}},m)
        self.assertEqual(data['area_m2']['value'],'1200')
        self.assertEqual(data['area_m2']['compatibility'],'ambiguous_scope')
        self.assertEqual(data['households']['status'],'ambiguous')
        self.assertEqual(data['bcr_percent']['status'],'not_provided')

    def test_generic_structured_formats(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t); (p/'s.csv').write_text('name,ratio\n구역,23.5%\n',encoding='utf8')
            (p/'s.json').write_text(json.dumps({'items':[{'id':'x','name':'구역','ratio':'23.5%'}]},ensure_ascii=False),encoding='utf8')
            w=Workbook();ws=w.active;ws.title='Data';ws.append(['name','ratio']);ws.append(['구역',0.235]);ws['B2'].number_format='0.0%';w.save(p/'s.xlsx')
            csv_row=list(iter_structured(p/'s.csv',{'format':'csv'}))[0][1]
            json_row=list(iter_structured(p/'s.json',{'format':'json','records_path':['items'],'record_id':'id'}))[0][1]
            xls_row=list(iter_structured(p/'s.xlsx',{'format':'xlsx','sheet':'Data','columns':2,'min_row':2}))[0][1]
            for row,col in [(csv_row,'ratio'),(json_row,'ratio'),(xls_row,2)]:
                value=normalize_mapped_row(row,{'fields':{'bcr_percent':{'column':col,'kind':'percent_excel','unit':'percent','semantic':'reported'}}},{'edition':'test'})
                self.assertEqual(float(value['fields']['bcr_percent']['value']),23.5)
                self.assertEqual(value['identity_verification'],'unverified')

if __name__=='__main__': unittest.main()
