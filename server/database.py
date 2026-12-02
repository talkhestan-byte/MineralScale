
import sqlite3
import json
from pathlib import Path
from datetime import datetime


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "mineral_scale.db"


def get_connection():
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(str(DB_PATH), timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA busy_timeout = 30000")

    return connection


def init_db():
    connection = get_connection()

    try:
        connection.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            full_name TEXT,
            role TEXT NOT NULL DEFAULT 'operator',
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            national_id TEXT,
            phone TEXT,
            address TEXT,
            credit_limit REAL NOT NULL DEFAULT 0,
            balance REAL NOT NULL DEFAULT 0,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT
        );

        CREATE TABLE IF NOT EXISTS drivers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            national_id TEXT,
            phone TEXT,
            address TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS vehicles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plate_number TEXT NOT NULL UNIQUE,
            vehicle_type TEXT,
            current_tare_weight REAL NOT NULL DEFAULT 0,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT
        );

        CREATE TABLE IF NOT EXISTS vehicle_tare_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vehicle_id INTEGER NOT NULL,
            tare_weight REAL NOT NULL,
            recorded_at TEXT NOT NULL,
            description TEXT,
            FOREIGN KEY (vehicle_id) REFERENCES vehicles(id)
        );

        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            technical_description TEXT,
            unit TEXT NOT NULL DEFAULT 'تن',
            default_price REAL NOT NULL DEFAULT 0,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT
        );

        CREATE TABLE IF NOT EXISTS customer_prices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            price REAL NOT NULL DEFAULT 0,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT,
            UNIQUE(customer_id, product_id),
            FOREIGN KEY (customer_id) REFERENCES customers(id),
            FOREIGN KEY (product_id) REFERENCES products(id)
        );

        CREATE TABLE IF NOT EXISTS weighbridge_cases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_uuid TEXT NOT NULL UNIQUE,
            case_number TEXT NOT NULL UNIQUE,
            customer_id INTEGER,
            driver_id INTEGER,
            vehicle_id INTEGER,
            product_id INTEGER,

            first_weight REAL NOT NULL DEFAULT 0,
            second_weight REAL NOT NULL DEFAULT 0,
            gross_weight REAL NOT NULL DEFAULT 0,
            tare_weight REAL NOT NULL DEFAULT 0,
            net_weight REAL NOT NULL DEFAULT 0,

            unit_price REAL NOT NULL DEFAULT 0,
            amount_without_vat REAL NOT NULL DEFAULT 0,
            vat_rate REAL NOT NULL DEFAULT 0,
            vat_amount REAL NOT NULL DEFAULT 0,
            total_amount REAL NOT NULL DEFAULT 0,

            sale_type TEXT NOT NULL DEFAULT 'cash',
            description TEXT,
            case_date TEXT NOT NULL,
            created_by TEXT,
            source_computer TEXT,

            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            received_at TEXT NOT NULL,

            FOREIGN KEY (customer_id) REFERENCES customers(id),
            FOREIGN KEY (driver_id) REFERENCES drivers(id),
            FOREIGN KEY (vehicle_id) REFERENCES vehicles(id),
            FOREIGN KEY (product_id) REFERENCES products(id)
        );

        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            payment_type TEXT NOT NULL,
            payment_date TEXT NOT NULL,
            tracking_number TEXT,
            description TEXT,
            created_by TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (customer_id) REFERENCES customers(id)
        );

        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            action TEXT NOT NULL,
            table_name TEXT,
            record_id INTEGER,
            details TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS app_settings (
            setting_key TEXT PRIMARY KEY,
            setting_value TEXT,
            updated_at TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_cases_date
        ON weighbridge_cases(case_date);

        CREATE INDEX IF NOT EXISTS idx_cases_customer
        ON weighbridge_cases(customer_id);

        CREATE INDEX IF NOT EXISTS idx_cases_vehicle
        ON weighbridge_cases(vehicle_id);

        CREATE INDEX IF NOT EXISTS idx_payments_customer
        ON payments(customer_id);
        """)

        connection.commit()

    finally:
        connection.close()


def number_value(value, default=0):
    try:
        result = float(value)
        if result != result or result in (float("inf"), float("-inf")):
            return default
        return result
    except (TypeError, ValueError):
        return default


def save_case(case_data):
    """
    ثبت حواله دریافتی از رایانه باسکول.

    اطلاعات مشتری، راننده، خودرو و محصول از Snapshot
    داخل payload_json نگهداری می‌شوند.

    شناسه‌های محلی رایانه باسکول به شناسه‌های سرور
    منتقل نمی‌شوند؛ بنابراین تداخل شناسه رخ نمی‌دهد.
    """

    if not isinstance(case_data, dict):
        raise ValueError("ساختار اطلاعات حواله معتبر نیست.")

    case_uuid = case_data.get("case_uuid")
    case_number = case_data.get("case_number")

    if not case_uuid:
        raise ValueError("شناسه یکتای حواله موجود نیست.")

    if not case_number:
        raise ValueError("شماره حواله موجود نیست.")

    customer = case_data.get("customer") or {}
    driver = case_data.get("driver") or {}
    vehicle = case_data.get("vehicle") or {}
    product = case_data.get("product") or {}
    weighing = case_data.get("weighing") or {}
    sale = case_data.get("sale") or {}

    now = datetime.now().isoformat(timespec="seconds")

    payload = json.dumps(
        case_data,
        ensure_ascii=False
    )

    gross_weight = number_value(
        weighing.get("gross_weight_kg", case_data.get("gross_weight", 0))
    )

    tare_weight = number_value(
        weighing.get("tare_weight_kg", case_data.get("tare_weight", 0))
    )

    net_weight = number_value(
        weighing.get("net_weight_kg", case_data.get("net_weight", 0))
    )

    unit_price = number_value(
        sale.get("unit_price", case_data.get("unit_price", 0))
    )

    amount_without_vat = number_value(
        sale.get(
            "amount_without_vat",
            case_data.get("amount_without_vat", 0)
        )
    )

    vat_rate = number_value(
        sale.get("vat_rate", case_data.get("vat_rate", 0))
    )

    vat_amount = number_value(
        sale.get("vat_amount", case_data.get("vat_amount", 0))
    )

    total_amount = number_value(
        sale.get("total_amount", case_data.get("total_amount", 0))
    )

    sale_type = sale.get(
        "sale_type",
        case_data.get("sale_type", "cash")
    )

    description = sale.get(
        "description",
        case_data.get("description", "")
    )

    case_date = case_data.get("case_date", now)

    source_computer = case_data.get(
        "source_computer",
        "unknown"
    )

    # کنترل اولیه سازگاری وزن‌ها
    if gross_weight < 0 or tare_weight < 0 or net_weight < 0:
        raise ValueError("وزن حواله نمی‌تواند منفی باشد.")

    if gross_weight < tare_weight:
        raise ValueError("وزن ناخالص کمتر از وزن خالی است.")

    if round(gross_weight - tare_weight, 3) != round(net_weight, 3):
        raise ValueError("اختلاف وزن‌ها با وزن خالص مطابقت ندارد.")

    connection = get_connection()

    try:
        existing = connection.execute("""
            SELECT id
            FROM weighbridge_cases
            WHERE case_uuid=?
        """, (case_uuid,)).fetchone()

        if existing:
            return {
                "success": True,
                "duplicate": True,
                "message": "این حواله قبلاً دریافت شده است."
            }

        connection.execute("""
            INSERT INTO weighbridge_cases (
                case_uuid,
                case_number,

                customer_id,
                driver_id,
                vehicle_id,
                product_id,

                first_weight,
                second_weight,
                gross_weight,
                tare_weight,
                net_weight,

                unit_price,
                amount_without_vat,
                vat_rate,
                vat_amount,
                total_amount,

                sale_type,
                description,
                case_date,
                created_by,
                source_computer,

                payload_json,
                created_at,
                received_at
            )
            VALUES (
                ?, ?,
                NULL, NULL, NULL, NULL,
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?
            )
        """, (
            case_uuid,
            case_number,

            number_value(weighing.get("first_weight_kg", 0)),
            number_value(weighing.get("second_weight_kg", 0)),
            gross_weight,
            tare_weight,
            net_weight,

            unit_price,
            amount_without_vat,
            vat_rate,
            vat_amount,
            total_amount,

            sale_type,
            description,
            case_date,
            case_data.get("created_by"),
            source_computer,

            payload,
            case_data.get("created_at", now),
            now
        ))

        connection.commit()

        return {
            "success": True,
            "duplicate": False,
            "message": "حواله با موفقیت ثبت شد."
        }

    except sqlite3.IntegrityError as error:
        connection.rollback()
        return {
            "success": False,
            "duplicate": False,
            "message": "خطای ثبت حواله: {}".format(error)
        }

    finally:
        connection.close()


def get_cases(limit=100):
    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT *
            FROM weighbridge_cases
            ORDER BY id DESC
            LIMIT ?
        """, (limit,)).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


if __name__ == "__main__":
    init_db()
    print("Central database initialized successfully.")
    print("Database location:", DB_PATH)
