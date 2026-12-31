"""Acesso ao banco: PostgreSQL (produção) ou SQLite (desenvolvimento local)."""
import os
import sqlite3
from contextlib import contextmanager

URL = os.environ.get("DATABASE_URL", "").strip()
# Render costuma entregar postgres://; psycopg prefere postgresql://
if URL.startswith("postgres://"):
    URL = "postgresql://" + URL[len("postgres://"):]
IS_PG = URL.startswith("postgresql://")
SQLITE_PATH = os.environ.get("SQLITE_PATH", "atelie_mj.db")

if IS_PG:
    import psycopg
    from psycopg.rows import dict_row


@contextmanager
def tx(lock=False):
    """Transação."""
    if IS_PG:
        conn = psycopg.connect(URL, row_factory=dict_row)
    else:
        conn = sqlite3.connect(SQLITE_PATH, timeout=30, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("BEGIN IMMEDIATE" if lock else "BEGIN")

    def q(sql, params=()):
        if not IS_PG:
            sql = sql.replace("%s", "?")
        cur = conn.execute(sql, params or None) if IS_PG else conn.execute(sql, params)
        return [dict(r) for r in cur.fetchall()] if cur.description else []

    try:
        if IS_PG and lock:
            q("SELECT pg_advisory_xact_lock(811043)")
        yield q
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS images (
  id {pk}, mime TEXT NOT NULL, data {blob} NOT NULL
);

CREATE TABLE IF NOT EXISTS categories (
  id {pk}, name TEXT NOT NULL UNIQUE, slug TEXT NOT NULL UNIQUE,
  description TEXT NOT NULL DEFAULT '', sort INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS products (
  id {pk}, category_id INTEGER NOT NULL REFERENCES categories(id),
  name TEXT NOT NULL, slug TEXT NOT NULL, short TEXT NOT NULL DEFAULT '',
  details TEXT NOT NULL DEFAULT '', price_cents INTEGER,
  image_id INTEGER REFERENCES images(id), active INTEGER NOT NULL DEFAULT 1,
  featured INTEGER NOT NULL DEFAULT 0, sort INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS gallery (
  id {pk}, image_id INTEGER NOT NULL REFERENCES images(id),
  title TEXT NOT NULL DEFAULT '', category TEXT NOT NULL DEFAULT '',
  home INTEGER NOT NULL DEFAULT 0, sort INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS users (
  id {pk}, first_name TEXT NOT NULL, last_name TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
  phone TEXT NOT NULL DEFAULT '', role TEXT NOT NULL DEFAULT 'client'
    CHECK (role IN ('client','admin')),
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS requests (
  id {pk}, protocol TEXT NOT NULL UNIQUE,
  user_id INTEGER REFERENCES users(id),
  client_name TEXT NOT NULL, client_email TEXT NOT NULL DEFAULT '',
  client_phone TEXT NOT NULL,
  category TEXT NOT NULL DEFAULT '', product_name TEXT NOT NULL DEFAULT '',
  description TEXT NOT NULL DEFAULT '', custom_name TEXT NOT NULL DEFAULT '',
  age_or_date TEXT NOT NULL DEFAULT '', delivery_date TEXT NOT NULL DEFAULT '',
  quantity INTEGER NOT NULL DEFAULT 1,
  ref_image_id INTEGER REFERENCES images(id),
  notes TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'nova'
    CHECK (status IN ('nova','em_analise','orcamento_enviado','aguardando_aprovacao',
                      'aprovada','em_producao','concluida','cancelada')),
  admin_reply TEXT NOT NULL DEFAULT '',
  budget_cents INTEGER,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS request_history (
  id {pk}, request_id INTEGER NOT NULL REFERENCES requests(id),
  at TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, note TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS attempts (id {pk}, key TEXT NOT NULL, at DOUBLE PRECISION NOT NULL);
"""


def init_schema(q):
    sql = SCHEMA.format(
        pk="SERIAL PRIMARY KEY" if IS_PG else "INTEGER PRIMARY KEY AUTOINCREMENT",
        blob="BYTEA" if IS_PG else "BLOB",
    )
    for stmt in sql.split(";"):
        if stmt.strip():
            q(stmt)
