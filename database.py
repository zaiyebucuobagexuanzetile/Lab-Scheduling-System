# -*- coding: utf-8 -*-
"""实验室资源 SQLite 持久化模块。仅负责实验室基础信息。"""
import sqlite3
from pathlib import Path


class Database:
    def __init__(self, db_path=None):
        if db_path is None:
            db_path = Path(__file__).resolve().parent / "lab_scheduler.db"
        self.db_path = str(db_path)
        self._init_db()

    def _connect(self):
        return sqlite3.connect(self.db_path)

    def _init_db(self):
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS laboratories (
                    lab_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    capacity INTEGER NOT NULL CHECK(capacity > 0),
                    status TEXT NOT NULL DEFAULT '正常'
                )
            """)

    def get_laboratories(self):
        with self._connect() as conn:
            return conn.execute(
                "SELECT lab_id, name, capacity, status FROM laboratories ORDER BY lab_id"
            ).fetchall()

    def add_laboratory(self, lab_id, name, capacity, status="正常"):
        try:
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO laboratories(lab_id,name,capacity,status) VALUES(?,?,?,?)",
                    (lab_id, name, int(capacity), status)
                )
            return True, "实验室新增成功"
        except sqlite3.IntegrityError:
            return False, "实验室编号已存在或容量不合法"
        except Exception as exc:
            return False, str(exc)

    def update_laboratory(self, lab_id, name, capacity, status):
        try:
            with self._connect() as conn:
                cur = conn.execute(
                    "UPDATE laboratories SET name=?, capacity=?, status=? WHERE lab_id=?",
                    (name, int(capacity), status, lab_id)
                )
                if cur.rowcount == 0:
                    return False, "实验室不存在"
            return True, "实验室修改成功"
        except Exception as exc:
            return False, str(exc)

    def delete_laboratory(self, lab_id):
        try:
            with self._connect() as conn:
                cur = conn.execute("DELETE FROM laboratories WHERE lab_id=?", (lab_id,))
                if cur.rowcount == 0:
                    return False, "实验室不存在"
            return True, "实验室删除成功"
        except Exception as exc:
            return False, str(exc)
