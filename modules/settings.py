
import sqlite3
from pathlib import Path
from datetime import datetime
from decimal import Decimal, InvalidOperation


DB_PATH = (
    Path(__file__).resolve().parent.parent
    / "client"
    / "data"
    / "weighbridge_local.db"
)


DEFAULT_SETTINGS = {
    "vat_rate": "0",
    "currency": "تومان",
    "price_unit": "تن",
    "company_name": "",
    "standard_mark": "",
    "standard_license_number": "",
    "sms_authenticity_code": "",
    "backup_path": "",
    "case_prefix": "WB",
    "price_includes_vat": "0"
}


def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(str(DB_PATH))
    connection.row_factory = sqlite3.Row
    return connection


def init_settings():
    connection = get_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS app_settings (
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

        for key, value in DEFAULT_SETTINGS.items():
            connection.execute("""
                INSERT OR IGNORE INTO app_settings (
                    setting_key, setting_value, updated_at
                )
                VALUES (?, ?, ?)
            """, (
                key,
                value,
                datetime.now().isoformat(timespec="seconds")
            ))

        connection.commit()

    finally:
        connection.close()


def get_setting(key, default=None):
    connection = get_connection()

    try:
        row = connection.execute("""
            SELECT setting_value
            FROM app_settings
            WHERE setting_key=?
        """, (key,)).fetchone()

        if row:
            return row["setting_value"]

        return default

    finally:
        connection.close()


def get_all_settings():
    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT setting_key, setting_value
            FROM app_settings
            ORDER BY setting_key
        """).fetchall()

        return {
            row["setting_key"]: row["setting_value"]
            for row in rows
        }

    finally:
        connection.close()


def set_setting(key, value):
    if not key:
        raise ValueError("نام تنظیمات مشخص نشده است.")

    value = str(value)

    connection = get_connection()

    try:
        connection.execute("""
            INSERT INTO app_settings (
                setting_key, setting_value, updated_at
            )
            VALUES (?, ?, ?)
            ON CONFLICT(setting_key)
            DO UPDATE SET
                setting_value=excluded.setting_value,
                updated_at=excluded.updated_at
        """, (
            key,
            value,
            datetime.now().isoformat(timespec="seconds")
        ))

        connection.commit()
        return True

    finally:
        connection.close()


def set_vat_rate(rate):
    try:
        rate = Decimal(str(rate))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("نرخ مالیات باید عدد معتبر باشد.")

    if not rate.is_finite() or rate < 0 or rate > 100:
        raise ValueError("نرخ مالیات باید بین صفر تا صد باشد.")

    set_setting("vat_rate", str(rate))
    return True


def get_vat_rate():
    return Decimal(get_setting("vat_rate", "0"))


def set_currency(currency):
    allowed = ("تومان", "ریال")

    if currency not in allowed:
        raise ValueError("واحد پول باید تومان یا ریال باشد.")

    set_setting("currency", currency)
    return True


def set_price_includes_vat(enabled):
    set_setting(
        "price_includes_vat",
        "1" if enabled else "0"
    )


def is_price_vat_inclusive():
    return get_setting("price_includes_vat", "0") == "1"


def set_company_information(
    company_name,
    standard_mark="",
    standard_license_number=""
):
    set_setting("company_name", company_name)
    set_setting("standard_mark", standard_mark)
    set_setting(
        "standard_license_number",
        standard_license_number
    )


def set_backup_path(path):
    set_setting("backup_path", path)


def get_financial_settings():
    return {
        "vat_rate": str(get_vat_rate()),
        "currency": get_setting("currency", "تومان"),
        "price_unit": get_setting("price_unit", "تن"),
        "price_includes_vat": is_price_vat_inclusive()
    }


if __name__ == "__main__":
    init_settings()

    print("Application settings initialized successfully.")
    print("Financial settings:")
    print(get_financial_settings())
