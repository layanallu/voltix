"""Local image transport, manifest integrity, and catalog extension tests (no browser)."""
import hashlib,json,tempfile,unittest
from pathlib import Path
from fastapi.testclient import TestClient
from voltix.store import Store,ROOT
from voltix.api import create_app

class AssetTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.tmp=Path(tmp.name)
        self.store=Store(self.tmp/'store.sqlite')
        self.seed=json.loads((ROOT/'data/catalog.json').read_text(encoding='utf-8'))
        self.manifest=json.loads((ROOT/'frontend/media-manifest.json').read_text(encoding='utf-8'))
    def entries(self):
        for product in self.manifest['products'].values():
            for variant in product['variants'].values():yield from variant.values()
        for section in self.manifest['home'].values():yield from section.values()
    def test_all_assets_have_integrity_and_provenance(self):
        entries=list(self.entries());self.assertEqual(len(entries),67)
        for e in entries:
            with self.subTest(path=e['path']):
                path=ROOT/'frontend'/e['path']; raw=path.read_bytes()
                self.assertEqual(raw[:4],b'RIFF');self.assertEqual(raw[8:12],b'WEBP')
                self.assertEqual(hashlib.sha256(raw).hexdigest(),e['sha256'])
                self.assertEqual(len(raw),e['bytes']);self.assertTrue(e['image_url'].startswith('https://'))
                self.assertTrue(e['license']);self.assertTrue(e['source']);self.assertTrue(e['dimensions'])
    def test_catalog_finish_exact_and_http_assets(self):
        with TestClient(create_app(self.store)) as client:
            resp=client.get('/api/catalog');self.assertEqual(resp.status_code,200);d=resp.json()
            self.assertEqual(len(d['products']),15);self.assertEqual(sum(len(p['colors']) for p in d['products']),30)
            self.assertEqual(set(self.manifest['products']),{p['id'] for p in d['products']})
            for p in d['products']:
                finishes=self.manifest['products'][p['id']]['variants'];self.assertEqual(set(finishes),{c['en'] for c in p['colors']})
                for i,c in enumerate(p['colors']):
                    self.assertEqual(p['media']['variants'][str(i)]['catalog'],'/static/'+finishes[c['en']]['catalog']['path'])
            for e in self.entries():
                res=client.get('/static/'+e['path']);self.assertEqual(res.status_code,200);self.assertIn('image/webp',res.headers['content-type']);self.assertEqual(hashlib.sha256(res.content).hexdigest(),e['sha256'])
    def test_static_types_do_not_depend_on_the_host_registry(self):
        import mimetypes
        # What a Windows registry can hold: .webp unknown and .js as text/plain.
        mimetypes.add_type('application/octet-stream','.webp');mimetypes.add_type('text/plain','.js')
        with TestClient(create_app(self.store)) as client:
            webp=next(self.entries())['path']
            self.assertIn('image/webp',client.get('/static/'+webp).headers['content-type'])
            self.assertIn('text/javascript',client.get('/static/app.js').headers['content-type'])
            self.assertIn('text/css',client.get('/static/styles.css').headers['content-type'])
    def test_new_product_category_brand_and_reordered_finishes(self):
        p=dict(self.seed['products'][0]);p.update(id='extension-probe',name='Extension Model',brand='Extension Brand',category='extension-category',media={});self.seed['products'].append(p)
        self.seed['categories'].append(dict(id='extension-category',en='Extension',ar='اختبار',line=['Extension','اختبار']))
        self.seed['products'][0]['colors'].reverse()
        catalog=self.tmp/'catalog.json';catalog.write_text(json.dumps(self.seed),encoding='utf-8')
        with TestClient(create_app(Store(self.tmp/'extension.sqlite',catalog))) as client:
            d=client.get('/api/catalog').json();new=next(p for p in d['products'] if p['id']=='extension-probe');self.assertEqual(new['brand'],'Extension Brand');self.assertTrue(all(not a['catalog'] for a in new['media']['variants'].values()))
            original=d['products'][0];self.assertEqual(original['media']['variants']['0']['catalog'],'/static/'+self.manifest['products'][original['id']]['variants'][original['colors'][0]['en']]['catalog']['path'])
