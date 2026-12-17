"""Shared catalog queries, independent of HTTP and rendering."""
from pathlib import Path
from .db import connect

PRODUCT = '''SELECT p.*, b.name AS brand_name, c.name AS category_name
             FROM products p JOIN brands b ON b.slug=p.brand
             JOIN categories c ON c.slug=p.category'''

class Catalog:
    def __init__(self, path: Path):
        self.path = path

    def categories(self):
        with connect(self.path) as db:
            return [dict(r) for r in db.execute('SELECT * FROM categories ORDER BY position')]

    def brands(self):
        with connect(self.path) as db:
            return [dict(r) for r in db.execute('SELECT * FROM brands ORDER BY name')]

    def products(self, category='', brand='', q='', featured=False):
        conditions, params = [], []
        for key, value in [('category',category),('brand',brand)]:
            if value:
                conditions.append(f'p.{key}=?')
                params.append(value)
        if q:
            # Escape LIKE wildcards so the search is literal, and bind all input.
            term = '%' + q.replace('\\','\\\\').replace('%','\\%').replace('_','\\_') + '%'
            conditions.append("(p.name LIKE ? ESCAPE '\\' OR b.name LIKE ? ESCAPE '\\' OR c.name LIKE ? ESCAPE '\\')")
            params.extend([term]*3)
        if featured:
            conditions.append('p.featured_rank IS NOT NULL')
        sql = PRODUCT + (' WHERE ' + ' AND '.join(conditions) if conditions else '')
        sql += ' ORDER BY p.featured_rank IS NULL,p.featured_rank,p.name'
        with connect(self.path) as db:
            return [dict(r) for r in db.execute(sql, params)]

    def product(self, slug):
        with connect(self.path) as db:
            row = db.execute(PRODUCT+' WHERE p.slug=?',(slug,)).fetchone()
            return dict(row) if row else None
