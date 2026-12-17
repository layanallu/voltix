from fastapi.testclient import TestClient
from app.main import create_app
from app.db import connect, initialize


def test_catalog_end_to_end(tmp_path):
    path=tmp_path/'store.sqlite3'
    with TestClient(create_app(path)) as client:
        home=client.get('/')
        assert home.status_code==200 and 'iPhone 17' in home.text
        response=client.get('/api/catalog').json()
        assert len(response['products'])==7 and response['pricing']=='synthetic_demo'
        for p in response['products']:
            assert client.get('/products/'+p['slug']).status_code==200
            assert client.get('/api/products/'+p['slug']).json()['product']==p
        assert client.get('/health').json()['status']=='ok'
        assert client.get('/products/missing').status_code==404
        assert client.get('/api/products/missing').status_code==404


def test_filters_and_empty_states(tmp_path):
    with TestClient(create_app(tmp_path/'catalog.sqlite3')) as client:
        assert [p['slug'] for p in client.get('/api/catalog',params={'category':'phones','brand':'samsung'}).json()['products']]==['galaxy-s26']
        assert len(client.get('/api/catalog',params={'q':'sony'}).json()['products'])==1
        assert client.get('/api/catalog',params={'q':"' OR 1=1 --"}).json()['products']==[]
        assert client.get('/api/catalog',params={'q':'%'}).json()['products']==[]
        assert 'No products found' in client.get('/catalog',params={'q':'no-match'}).text
        assert client.get('/api/catalog',params={'q':'x'*101}).status_code==422
        assert '&lt;script&gt;' in client.get('/catalog',params={'q':'<script>'}).text


def test_data_driven_and_seed_idempotent(tmp_path):
    path=tmp_path/'catalog.sqlite3'
    initialize(path)
    with connect(path) as db:
        db.execute("UPDATE products SET price_sar=9999 WHERE slug='iphone-17'")
        db.execute("INSERT INTO brands VALUES ('test-brand','Test Brand')")
        db.execute("INSERT INTO categories VALUES ('test-cat','Test Category',9)")
        db.execute("INSERT INTO products SELECT 'test-product','Test Device','test-brand','test-cat',tagline,description,1234,art,theme,NULL,source_url FROM products WHERE slug='iphone-17'")
    with TestClient(create_app(path)) as client:
        assert client.get('/api/products/iphone-17').json()['product']['price_sar']==9999
        assert '9,999' in client.get('/products/iphone-17').text
        assert 'Test Category' in client.get('/').text
        assert 'Test Device' in client.get('/catalog?category=test-cat').text
        assert len(client.get('/api/catalog').json()['products'])==8
