# ============================================================
#  database.py  —  مدیریت دیتابیس SQLite
# ============================================================

import sqlite3
from datetime import datetime, timedelta
from typing import Optional
from config import DATABASE_PATH


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """ساخت جداول در اولین اجرا"""
    with get_conn() as conn:
        conn.executescript("""
        -- کاربران
        CREATE TABLE IF NOT EXISTS users (
            user_id         INTEGER PRIMARY KEY,
            username        TEXT,
            first_name      TEXT,
            last_name       TEXT,
            full_name       TEXT,
            phone           TEXT,
            capital         TEXT,
            trade_type      TEXT,        -- 'real' یا 'prop'
            has_broker      TEXT,        -- 'yes_listed' | 'yes_other' | 'no'
            selected_broker TEXT,
            membership_type TEXT,        -- 'ib' | 'prop' | 'indie'
            plan            TEXT,        -- 'monthly' | 'quarterly'
            status          TEXT DEFAULT 'pending',  -- pending|active|expired|rejected
            registered_at   TEXT,
            approved_at     TEXT,
            expires_at      TEXT,
            admin_note      TEXT,
            receipt_file_id TEXT,
            created_at      TEXT DEFAULT (datetime('now'))
        );

        -- سیگنال‌های ارسال شده
        CREATE TABLE IF NOT EXISTS signals (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id     INTEGER,
            message_id   INTEGER,
            content      TEXT,
            sent_at      TEXT DEFAULT (datetime('now')),
            recipient_count INTEGER DEFAULT 0
        );

        -- لاگ ارسال سیگنال به کاربران
        CREATE TABLE IF NOT EXISTS signal_log (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            signal_id INTEGER,
            user_id   INTEGER,
            sent_at   TEXT DEFAULT (datetime('now'))
        );

        -- ادمین‌های داینامیک (علاوه بر ADMIN_IDS ثابت در config)
        CREATE TABLE IF NOT EXISTS admins (
            user_id    INTEGER PRIMARY KEY,
            added_by   INTEGER,
            added_at   TEXT DEFAULT (datetime('now'))
        );
        """)


# ─── کاربران ─────────────────────────────────────────────────

def upsert_user(user_id: int, **kwargs):
    fields = list(kwargs.keys())
    values = list(kwargs.values())
    placeholders = ", ".join(["?" for _ in fields])
    set_clause = ", ".join([f"{f}=?" for f in fields])
    sql = f"""
        INSERT INTO users (user_id, {', '.join(fields)})
        VALUES (?, {placeholders})
        ON CONFLICT(user_id) DO UPDATE SET {set_clause}
    """
    with get_conn() as conn:
        conn.execute(sql, [user_id] + values + values)


def get_user(user_id: int) -> Optional[sqlite3.Row]:
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM users WHERE user_id=?", (user_id,)
        ).fetchone()


def get_all_users() -> list:
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM users ORDER BY created_at DESC"
        ).fetchall()


def get_active_users() -> list:
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM users WHERE status='active'"
        ).fetchall()


def get_users_expiring_soon(days: int = 3) -> list:
    """کاربرانی که ظرف چند روز آینده عضویتشون تموم میشه"""
    threshold = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM users WHERE status='active' AND expires_at <= ?",
            (threshold,)
        ).fetchall()


def get_expired_users() -> list:
    """کاربرانی که عضویتشون منقضی شده ولی هنوز active هستن"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM users WHERE status='active' AND expires_at < ?",
            (now,)
        ).fetchall()


def set_user_status(user_id: int, status: str):
    with get_conn() as conn:
        conn.execute(
            "UPDATE users SET status=? WHERE user_id=?", (status, user_id)
        )


def approve_user(user_id: int, plan: str, admin_id: int):
    """تایید کاربر و محاسبه تاریخ انقضا"""
    now = datetime.now()
    if plan == "monthly":
        expires = now + timedelta(days=30)
    else:
        expires = now + timedelta(days=90)

    with get_conn() as conn:
        conn.execute("""
            UPDATE users SET
                status='active',
                plan=?,
                approved_at=?,
                expires_at=?
            WHERE user_id=?
        """, (plan, now.strftime("%Y-%m-%d %H:%M:%S"),
              expires.strftime("%Y-%m-%d %H:%M:%S"), user_id))


def delete_user(user_id: int):
    with get_conn() as conn:
        conn.execute("DELETE FROM users WHERE user_id=?", (user_id,))


# ─── سیگنال‌ها ────────────────────────────────────────────────

def save_signal(admin_id: int, content: str, recipient_count: int) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO signals (admin_id, content, recipient_count) VALUES (?,?,?)",
            (admin_id, content, recipient_count)
        )
        return cur.lastrowid


def get_signals(limit: int = 20) -> list:
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM signals ORDER BY sent_at DESC LIMIT ?", (limit,)
        ).fetchall()


# ─── ادمین‌ها ─────────────────────────────────────────────────

def get_db_admins() -> list:
    with get_conn() as conn:
        return [r["user_id"] for r in conn.execute("SELECT user_id FROM admins").fetchall()]


def add_admin(user_id: int, added_by: int):
    with get_conn() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO admins (user_id, added_by) VALUES (?,?)",
            (user_id, added_by)
        )


def remove_admin(user_id: int):
    with get_conn() as conn:
        conn.execute("DELETE FROM admins WHERE user_id=?", (user_id,))
