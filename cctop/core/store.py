"""SQLite 存储层。

存于 ~/.local/share/cctop/cctop.db (遵循 XDG)。
三张表:
  balance_snapshots — 每次查中转站余额的快照,用于对账与趋势
  parse_cursor      — 每个 transcript 文件已解析到的字节 offset,支持增量
  usage_daily       — 按 (站点占位/日/模型) 聚合的 token 与成本,避免重复全量扫
"""
import os
import sqlite3
import time


def default_db_path():
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    d = os.path.join(base, "cctop")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "cctop.db")


SCHEMA = """
CREATE TABLE IF NOT EXISTS balance_snapshots (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    site          TEXT NOT NULL,
    ts            REAL NOT NULL,
    used_usd      REAL,
    remaining_usd REAL
);
CREATE INDEX IF NOT EXISTS idx_snap_site_ts ON balance_snapshots(site, ts);

CREATE TABLE IF NOT EXISTS parse_cursor (
    path   TEXT PRIMARY KEY,
    offset INTEGER NOT NULL,
    mtime  REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS usage_daily (
    day         TEXT NOT NULL,
    model       TEXT NOT NULL,
    input       INTEGER NOT NULL DEFAULT 0,
    output      INTEGER NOT NULL DEFAULT 0,
    cache_write INTEGER NOT NULL DEFAULT 0,
    cache_read  INTEGER NOT NULL DEFAULT 0,
    calls       INTEGER NOT NULL DEFAULT 0,
    cost        REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (day, model)
);
"""


class Store:
    def __init__(self, path=None):
        self.path = path or default_db_path()
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    # ---- balance snapshots ----
    def add_snapshot(self, site, used_usd, remaining_usd=None, ts=None):
        self.conn.execute(
            "INSERT INTO balance_snapshots(site, ts, used_usd, remaining_usd) VALUES (?,?,?,?)",
            (site, ts if ts is not None else time.time(), used_usd, remaining_usd),
        )
        self.conn.commit()

    def latest_snapshot(self, site):
        cur = self.conn.execute(
            "SELECT * FROM balance_snapshots WHERE site=? ORDER BY ts DESC LIMIT 1", (site,))
        return cur.fetchone()

    def snapshots_since(self, site, since_ts):
        cur = self.conn.execute(
            "SELECT * FROM balance_snapshots WHERE site=? AND ts>=? ORDER BY ts ASC",
            (site, since_ts))
        return cur.fetchall()

    def all_snapshots(self, site=None):
        if site:
            cur = self.conn.execute(
                "SELECT * FROM balance_snapshots WHERE site=? ORDER BY ts ASC", (site,))
        else:
            cur = self.conn.execute("SELECT * FROM balance_snapshots ORDER BY ts ASC")
        return cur.fetchall()

    # ---- parse cursor ----
    def get_cursor(self, path):
        cur = self.conn.execute("SELECT offset, mtime FROM parse_cursor WHERE path=?", (path,))
        row = cur.fetchone()
        return (row["offset"], row["mtime"]) if row else (0, 0.0)

    def set_cursor(self, path, offset, mtime):
        self.conn.execute(
            "INSERT INTO parse_cursor(path, offset, mtime) VALUES (?,?,?) "
            "ON CONFLICT(path) DO UPDATE SET offset=excluded.offset, mtime=excluded.mtime",
            (path, offset, mtime))
        self.conn.commit()

    # ---- usage aggregation ----
    def add_usage(self, day, model, input, output, cache_write, cache_read, cost, calls=1):
        self.conn.execute(
            "INSERT INTO usage_daily(day, model, input, output, cache_write, cache_read, cost, calls) "
            "VALUES (?,?,?,?,?,?,?,?) "
            "ON CONFLICT(day, model) DO UPDATE SET "
            "  input=input+excluded.input, output=output+excluded.output, "
            "  cache_write=cache_write+excluded.cache_write, cache_read=cache_read+excluded.cache_read, "
            "  cost=cost+excluded.cost, calls=calls+excluded.calls",
            (day, model, input, output, cache_write, cache_read, cost, calls))
        self.conn.commit()

    def usage_rows(self, since_day=None):
        if since_day:
            cur = self.conn.execute(
                "SELECT * FROM usage_daily WHERE day>=? ORDER BY day ASC", (since_day,))
        else:
            cur = self.conn.execute("SELECT * FROM usage_daily ORDER BY day ASC")
        return cur.fetchall()

    def close(self):
        self.conn.close()
