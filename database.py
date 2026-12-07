
# -*- coding: utf-8 -*-
"""
实验室智能排课系统数据库模块
负责基础数据存储，不负责排课算法。
"""

import sqlite3


class Database:

    def __init__(self, db_name="lab_schedule.db"):
        self.db_name = db_name
        self.init_database()

    def connect(self):
        """创建数据库连接"""
        return sqlite3.connect(self.db_name)

    def init_database(self):
        """初始化数据库，创建数据表"""

        conn = self.connect()
        cursor = conn.cursor()

        # 1. 实验室信息表
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS laboratories (
            lab_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            capacity INTEGER NOT NULL,
            status TEXT DEFAULT '正常'
        )
        """)

        # 2. 班级信息表
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS classes (
            class_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            size INTEGER NOT NULL,
            teacher_id TEXT NOT NULL,
            required_sessions INTEGER NOT NULL
        )
        """)

        # 3. 指导教师信息表
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS teachers (
            teacher_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            subjects TEXT
        )
        """)

        # 4. 教师其他课程占用表
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS teacher_unavailable (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            teacher_id TEXT NOT NULL,
            slot INTEGER NOT NULL
        )
        """)

        # 5. 实验课申请表
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS requests (
            request_id TEXT PRIMARY KEY,
            class_id TEXT NOT NULL,
            teacher_id TEXT NOT NULL,
            session_no INTEGER NOT NULL,
            preferred_slot INTEGER,
            status TEXT DEFAULT '待排课'
        )
        """)

        # 6. 排课结果表
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS schedules (
            request_id TEXT PRIMARY KEY,
            class_id TEXT NOT NULL,
            teacher_id TEXT NOT NULL,
            lab_id TEXT NOT NULL,
            slot INTEGER NOT NULL
        )
        """)

        conn.commit()
        conn.close()

    # ==================================================
    # 实验室信息管理：增删改查
    # ==================================================

    def add_laboratory(self, lab_id, name, capacity, status="正常"):
        """新增实验室"""

        conn = self.connect()

        try:
            conn.execute(
                """
                INSERT INTO laboratories
                (lab_id, name, capacity, status)
                VALUES (?, ?, ?, ?)
                """,
                (lab_id, name, capacity, status)
            )

            conn.commit()
            return True, "实验室添加成功"

        except sqlite3.IntegrityError:
            return False, "实验室编号已存在"

        except sqlite3.Error as e:
            return False, f"数据库操作失败：{e}"

        finally:
            conn.close()

    def get_laboratories(self):
        """查询全部实验室"""

        conn = self.connect()

        try:
            cursor = conn.execute(
                """
                SELECT lab_id, name, capacity, status
                FROM laboratories
                ORDER BY lab_id
                """
            )

            return cursor.fetchall()

        finally:
            conn.close()

    def update_laboratory(self, lab_id, name, capacity, status):
        """修改实验室信息"""

        conn = self.connect()

        try:
            cursor = conn.execute(
                """
                UPDATE laboratories
                SET name = ?, capacity = ?, status = ?
                WHERE lab_id = ?
                """,
                (name, capacity, status, lab_id)
            )

            conn.commit()

            if cursor.rowcount > 0:
                return True, "实验室修改成功"
            else:
                return False, "未找到对应的实验室"

        except sqlite3.Error as e:
            return False, f"数据库操作失败：{e}"

        finally:
            conn.close()

    def delete_laboratory(self, lab_id):
        """删除实验室信息"""

        conn = self.connect()

        try:
            cursor = conn.execute(
                """
                DELETE FROM laboratories
                WHERE lab_id = ?
                """,
                (lab_id,)
            )

            conn.commit()

            if cursor.rowcount > 0:
                return True, "实验室删除成功"
            else:
                return False, "未找到对应的实验室"

        except sqlite3.Error as e:
            return False, f"数据库操作失败：{e}"

        finally:
            conn.close()


# ==================================================
# 数据库功能测试
# ==================================================

if __name__ == "__main__":

    db = Database()

    print("数据库初始化成功！")

    # 1. 新增实验室
    print("\n========== 新增实验室 ==========")
    print(db.add_laboratory("L01", "计算机实验室一", 40))

    # 2. 查询实验室
    print("\n========== 查询实验室 ==========")
    print(db.get_laboratories())

    # 3. 修改实验室
    print("\n========== 修改实验室 ==========")
    print(
        db.update_laboratory(
            "L01",
            "计算机综合实验室",
            45,
            "正常"
        )
    )

    # 4. 查询修改后的结果
    print("\n========== 修改后查询 ==========")
    print(db.get_laboratories())

    # 5. 删除实验室
    print("\n========== 删除实验室 ==========")
    print(db.delete_laboratory("L01"))

    # 6. 查询删除后的结果
    print("\n========== 删除后查询 ==========")
    print(db.get_laboratories())
