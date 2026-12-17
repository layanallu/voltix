"""SQLite persistence and non-destructive demo bootstrap."""
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent

@contextmanager
def connect(path: Path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    try:
        with db:
            yield db
    finally:
        db.close()

def initialize(path: Path, seed_path: Path = ROOT / 'seed' / 'catalog.json') -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    seed = json.loads(seed_path.read_text(encoding='utf-8'))
    with connect(path) as db:
        db.execute('PRAGMA foreign_keys = ON')
        db.executescript((ROOT / 'schema.sql').read_text(encoding='utf-8'))
        # One-time seed, never overwrite edited catalog data on restart.
        db.execute('CREATE TABLE IF NOT EXISTS seed_versions (version INTEGER PRIMARY KEY)')
        db.execute('BEGIN IMMEDIATE')
        if db.execute('SELECT 1 FROM seed_versions WHERE version=1').fetchone():
            return
        db.executemany('INSERT INTO categories VALUES (:slug,:name,:position)', seed['categories'])
        db.executemany('INSERT INTO brands VALUES (:slug,:name)', seed['brands'])
        db.executemany('''INSERT INTO products
            (slug,name,brand,category,tagline,description,price_sar,art,theme,featured_rank,source_url)
            VALUES (:slug,:name,:brand,:category,:tagline,:description,:price_sar,:art,:theme,:featured_rank,:source_url)''', seed['products'])
        db.execute('INSERT INTO seed_versions VALUES (1)')
