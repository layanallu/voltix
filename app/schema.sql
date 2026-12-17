CREATE TABLE IF NOT EXISTS categories (
 slug TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, position INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS brands (slug TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS products (
 slug TEXT PRIMARY KEY, name TEXT NOT NULL, brand TEXT NOT NULL REFERENCES brands(slug),
 category TEXT NOT NULL REFERENCES categories(slug), tagline TEXT NOT NULL,
 description TEXT NOT NULL, price_sar INTEGER NOT NULL CHECK(price_sar>=0),
 art TEXT NOT NULL, theme TEXT NOT NULL, featured_rank INTEGER UNIQUE CHECK(featured_rank>0),
 source_url TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_products_category ON products(category);
CREATE INDEX IF NOT EXISTS idx_products_brand ON products(brand);
