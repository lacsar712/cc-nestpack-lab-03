# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS packs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  pack_code TEXT NOT NULL,
  source_lane TEXT NOT NULL,
  byte_len REAL NOT NULL,
  fixture_tag TEXT NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS outer_sniffs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sniff_no TEXT NOT NULL,
  pack_code TEXT NOT NULL,
  outer_type TEXT NOT NULL,
  closed_flag TEXT NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS nest_jobs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_no TEXT NOT NULL,
  sniff_no TEXT NOT NULL,
  claimed_depth REAL NOT NULL,
  inner_count REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS depth_gates(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  gate_no TEXT NOT NULL,
  job_no TEXT NOT NULL,
  max_depth REAL NOT NULL,
  measured_depth REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS inner_objects(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  object_no TEXT NOT NULL,
  job_no TEXT NOT NULL,
  declared_type TEXT NOT NULL,
  parent_ref TEXT NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS expand_reports(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  rpt_no TEXT NOT NULL,
  gate_no TEXT NOT NULL,
  score REAL NOT NULL,
  verdict TEXT NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS seal_stamps(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  seal_no TEXT NOT NULL,
  rpt_no TEXT NOT NULL,
  signer TEXT NOT NULL,
  stamp TEXT NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT UNIQUE NOT NULL,
  password TEXT NOT NULL,
  role TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  table_name TEXT,
  row_id INTEGER,
  action TEXT,
  detail TEXT,
  actor TEXT,
  created_at TEXT
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def data_dir() -> Path:
    return Path(os.environ.get("NESTPACK_DATA") or "/data")


def connect() -> sqlite3.Connection:
    folder = data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(folder / "nestpack.sqlite3", timeout=30)
    conn.row_factory = sqlite3.Row
    # 并发压测下写口互斥等待，宁可排队也不掉单报错
    conn.execute("PRAGMA busy_timeout=8000")
    return conn


def ensure_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
        # WAL：热修与压测期间读写不互堵
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.commit()


def audit(table: str, row_id: int, action: str, detail: str, actor: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO audit_log(table_name, row_id, action, detail, actor, created_at) VALUES (?,?,?,?,?,?)",
            (table, row_id, action, detail, actor, now_iso()),
        )
        conn.commit()
