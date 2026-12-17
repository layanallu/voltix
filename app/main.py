"""First vertical slice: database-backed storefront (no agent yet)."""
import os
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request, Query, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from .db import initialize
from .catalog import Catalog

ROOT = Path(__file__).resolve().parent

def create_app(db_path: Path | None = None):
    path = db_path or Path(os.environ.get('VOLTIX_DB', ROOT.parent / 'data' / 'catalog.sqlite3'))
    catalog = Catalog(path)
    @asynccontextmanager
    async def lifespan(app):
        initialize(path)
        yield
    app = FastAPI(title='Voltix Storefront', version='0.1.0', lifespan=lifespan)
    app.mount('/static', StaticFiles(directory=ROOT/'static'), name='static')
    templates = Jinja2Templates(directory=ROOT/'templates')
    def page(request, template, **context):
        return templates.TemplateResponse(request=request, name=template, context={
            'categories':catalog.categories(), **context})
    @app.get('/', response_class=HTMLResponse)
    def home(request: Request):
        featured=catalog.products(featured=True)
        return page(request,'home.html', title='Technology, thoughtfully chosen.', hero=featured[0] if featured else None, featured=featured[1:], all_products=catalog.products())
    @app.get('/catalog', response_class=HTMLResponse)
    def browse(request: Request, category: str=Query('',max_length=50), brand: str=Query('',max_length=50), q: str=Query('',max_length=100)):
        return page(request,'catalog.html', title='Explore the collection', products=catalog.products(category,brand,q.strip()), brands=catalog.brands(), category=category, brand=brand, q=q)
    @app.get('/products/{slug}',response_class=HTMLResponse)
    def detail(request: Request, slug: str):
        p=catalog.product(slug)
        if not p:
            return templates.TemplateResponse(request=request,name='not_found.html',context={'title':'Product not found','categories':catalog.categories()},status_code=404)
        related=[r for r in catalog.products(category=p['category']) if r['slug']!=slug]
        return page(request,'detail.html',title=p['name'],product=p,related=related)
    @app.get('/api/catalog')
    def api_catalog(category: str=Query('',max_length=50),brand: str=Query('',max_length=50),q: str=Query('',max_length=100)):
        return {'products':catalog.products(category,brand,q.strip()),'currency':'SAR','pricing':'synthetic_demo'}
    @app.get('/api/products/{slug}')
    def api_product(slug: str):
        p=catalog.product(slug)
        if not p: raise HTTPException(status_code=404,detail='Product not found')
        return {'product':p,'currency':'SAR','pricing':'synthetic_demo'}
    @app.get('/health')
    def health():
        catalog.categories()
        return {'status':'ok','slice':'catalog'}
    return app

app = create_app()
