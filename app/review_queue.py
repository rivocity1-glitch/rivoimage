import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = os.getenv("RIVOIMAGE_DB_PATH", "data/rivoimage-review.sqlite3")


def connect():
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS image_candidates (
        id TEXT PRIMARY KEY, product_id TEXT NOT NULL, product_name TEXT NOT NULL,
        candidate_json TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
        created_at TEXT NOT NULL, reviewed_at TEXT
    )""")
    db.commit()
    return db


def save_candidates(product_id, product_name, candidates):
    saved = []
    with connect() as db:
        for candidate in candidates:
            candidate_id = str(uuid.uuid4())
            db.execute("INSERT INTO image_candidates VALUES (?, ?, ?, ?, 'pending', ?, NULL)",
                       (candidate_id, product_id, product_name, json.dumps(candidate),
                        datetime.now(timezone.utc).isoformat()))
            saved.append({"id": candidate_id, "product_id": product_id,
                          "product_name": product_name, **candidate, "status": "pending"})
    return saved


def list_candidates(product_id=None):
    sql = "SELECT * FROM image_candidates"
    args = ()
    if product_id:
        sql += " WHERE product_id = ?"
        args = (product_id,)
    sql += " ORDER BY created_at DESC"
    with connect() as db:
        rows = db.execute(sql, args).fetchall()
    return [{"id": r["id"], "product_id": r["product_id"], "product_name": r["product_name"],
             **json.loads(r["candidate_json"]), "status": r["status"],
             "created_at": r["created_at"]} for r in rows]


def decide_candidate(candidate_id, decision):
    if decision not in ("approved", "rejected"):
        raise ValueError("Decision must be approved or rejected.")
    with connect() as db:
        cur = db.execute("UPDATE image_candidates SET status=?, reviewed_at=? WHERE id=? AND status='pending'",
                         (decision, datetime.now(timezone.utc).isoformat(), candidate_id))
        if cur.rowcount == 0:
            return None
        row = db.execute("SELECT * FROM image_candidates WHERE id=?", (candidate_id,)).fetchone()
    return {"id": row["id"], "product_id": row["product_id"], "product_name": row["product_name"],
            **json.loads(row["candidate_json"]), "status": row["status"]}
