
import sqlite3
import json
import uuid
import socket

from pathlib import Path
from datetime import datetime


# مسیر پایگاه داده محلی
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "weighbridge_local.db"


def get_connection():
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        str(DB_PATH),
        timeout=30
    )

    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA busy_timeout=30000")

    return connection


def init_db():
    connection = get_connection()

    try:
        connection.executescript("""

        CREATE TABLE IF NOT EXISTS local_cases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_uuid TEXT NOT NULL UNIQUE,
            case_number TEXT NOT NULL UNIQUE,
            payload_json TEXT NOT NULL,
            sync_status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL,
            synced_at TEXT,
            last_sync_error TEXT
        );

        CREATE TABLE IF NOT EXISTS daily_sequences (
            sequence_date TEXT PRIMARY KEY,
            last_number INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS client_settings (
            setting_key TEXT PRIMARY KEY,
            setting_value TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_local_cases_sync
        ON local_cases(sync_status);

        CREATE INDEX IF NOT EXISTS idx_local_cases_date
        ON local_cases(created_at);

        """)

        connection.commit()

    finally:
        connection.close()


def get_client_id(connection):
    """
    شناسه ثابت و اختصاصی این رایانه.
    فقط یک بار ساخته و در پایگاه داده ذخیره می‌شود.
    """

    row = connection.execute("""
        SELECT setting_value
        FROM client_settings
        WHERE setting_key = 'client_id'
    """).fetchone()

    if row and row["setting_value"]:
        return row["setting_value"]

    client_id = uuid.uuid4().hex[:6].upper()

    connection.execute("""
        INSERT INTO client_settings (
            setting_key,
            setting_value
        )
        VALUES ('client_id', ?)
    """, (client_id,))

    return client_id


def generate_case_number(connection, now):
    """
    تولید شماره یکتای حواله برای هر رایانه.

    نمونه:
    WB-20261202-A1B2C3-0001
    """

    date_part = now.strftime("%Y%m%d")
    client_id = get_client_id(connection)

    sequence_key = "{}-{}".format(
        date_part,
        client_id
    )

    row = connection.execute("""
        SELECT last_number
        FROM daily_sequences
        WHERE sequence_date = ?
    """, (sequence_key,)).fetchone()

    if row:
        next_number = row["last_number"] + 1

        connection.execute("""
            UPDATE daily_sequences
            SET last_number = ?
            WHERE sequence_date = ?
        """, (next_number, sequence_key))

    else:
        next_number = 1

        connection.execute("""
            INSERT INTO daily_sequences (
                sequence_date,
                last_number
            )
            VALUES (?, ?)
        """, (sequence_key, next_number))

    return "WB-{}-{}-{:04d}".format(
        date_part,
        client_id,
        next_number
    )


def save_case(case_data):
    """
    ابتدا پرونده را روی رایانه محلی ذخیره می‌کند.
    سپس ماژول همگام‌سازی آن را به سرور مرکزی می‌فرستد.
    """

    if not isinstance(case_data, dict):
        raise ValueError("اطلاعات پرونده معتبر نیست.")

    now = datetime.now()
    now_text = now.isoformat(timespec="seconds")

    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        case_uuid = case_data.get("case_uuid")

        if not case_uuid:
            case_uuid = str(uuid.uuid4())

        # جلوگیری از ثبت دوباره یک پرونده
        existing = connection.execute("""
            SELECT case_uuid, case_number, sync_status
            FROM local_cases
            WHERE case_uuid = ?
        """, (case_uuid,)).fetchone()

        if existing:
            connection.commit()

            return {
                "success": True,
                "duplicate": True,
                "case_uuid": existing["case_uuid"],
                "case_number": existing["case_number"],
                "sync_status": existing["sync_status"],
                "message": "این پرونده قبلاً ذخیره شده است."
            }

        case_number = case_data.get("case_number")

        if not case_number:
            case_number = generate_case_number(
                connection,
                now
            )

        case_data["case_uuid"] = case_uuid
        case_data["case_number"] = case_number

        case_data["created_at"] = case_data.get(
            "created_at",
            now_text
        )

        case_data["source_computer"] = case_data.get(
            "source_computer",
            socket.gethostname()
        )

        payload = json.dumps(
            case_data,
            ensure_ascii=False
        )

        connection.execute("""
            INSERT INTO local_cases (
                case_uuid,
                case_number,
                payload_json,
                sync_status,
                created_at
            )
            VALUES (?, ?, ?, 'pending', ?)
        """, (
            case_uuid,
            case_number,
            payload,
            now_text
        ))

        connection.commit()

        return {
            "success": True,
            "duplicate": False,
            "case_uuid": case_uuid,
            "case_number": case_number,
            "sync_status": "pending",
            "message": "پرونده در رایانه محلی ذخیره شد."
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def get_pending_cases(limit=50):
    """
    دریافت پرونده‌های ارسال‌نشده
    """

    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT *
            FROM local_cases
            WHERE sync_status = 'pending'
            ORDER BY id ASC
            LIMIT ?
        """, (limit,)).fetchall()

        result = []

        for row in rows:
            item = dict(row)
            item["payload"] = json.loads(
                item["payload_json"]
            )
            result.append(item)

        return result

    finally:
        connection.close()


def mark_case_synced(case_uuid):
    """
    ثبت تأیید دریافت پرونده توسط سرور
    """

    connection = get_connection()

    try:
        connection.execute("""
            UPDATE local_cases
            SET
                sync_status = 'synced',
                synced_at = ?,
                last_sync_error = NULL
            WHERE case_uuid = ?
        """, (
            datetime.now().isoformat(timespec="seconds"),
            case_uuid
        ))

        connection.commit()

    finally:
        connection.close()


def mark_sync_error(case_uuid, error_message):
    """
    ثبت خطای ارسال برای تلاش مجدد
    """

    connection = get_connection()

    try:
        connection.execute("""
            UPDATE local_cases
            SET last_sync_error = ?
            WHERE case_uuid = ?
        """, (
            str(error_message),
            case_uuid
        ))

        connection.commit()

    finally:
        connection.close()


def get_case_count():
    """
    آمار پرونده‌های محلی
    """

    connection = get_connection()

    try:
        total = connection.execute("""
            SELECT COUNT(*) AS count
            FROM local_cases
        """).fetchone()["count"]

        pending = connection.execute("""
            SELECT COUNT(*) AS count
            FROM local_cases
            WHERE sync_status = 'pending'
        """).fetchone()["count"]

        synced = connection.execute("""
            SELECT COUNT(*) AS count
            FROM local_cases
            WHERE sync_status = 'synced'
        """).fetchone()["count"]

        return {
            "total": total,
            "pending": pending,
            "synced": synced
        }

    finally:
        connection.close()


if __name__ == "__main__":
    init_db()

    connection = get_connection()

    try:
        client_id = get_client_id(connection)
        connection.commit()
    finally:
        connection.close()

    print("Local database initialized successfully.")
    print("Database location:", DB_PATH)
    print("Computer ID:", client_id)
    print("Case statistics:", get_case_count())
