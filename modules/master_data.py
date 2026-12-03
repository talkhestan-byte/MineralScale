
import sqlite3
import sys
from pathlib import Path
from datetime import datetime
from decimal import Decimal, InvalidOperation


APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
DB_PATH = APP_DIR / "data" / "weighbridge_local.db"


def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(str(DB_PATH))
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def now():
    return datetime.now().isoformat(timespec="seconds")


def clean_text(value, field_name):
    value = str(value or "").strip()

    if not value:
        raise ValueError("{} وارد نشده است.".format(field_name))

    return value


def positive_weight(value):
    try:
        weight = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("وزن باید عدد معتبر باشد.")

    if not weight.is_finite() or weight <= 0:
        raise ValueError("وزن باید بیشتر از صفر باشد.")

    return str(weight)


def init_master_data():
    connection = get_connection()

    try:
        connection.executescript("""
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE,
            name TEXT NOT NULL,
            phone TEXT,
            national_id TEXT,
            address TEXT,
            credit_limit TEXT DEFAULT '0',
            is_active INTEGER DEFAULT 1,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS drivers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT,
            national_id TEXT,
            address TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS vehicles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plate TEXT NOT NULL UNIQUE,
            description TEXT,
            current_tare_weight TEXT NOT NULL,
            driver_name TEXT DEFAULT '',
            driver_phone TEXT DEFAULT '',
            is_active INTEGER DEFAULT 1,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS vehicle_tare_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vehicle_id INTEGER NOT NULL,
            tare_weight TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            description TEXT,
            FOREIGN KEY(vehicle_id) REFERENCES vehicles(id)
        );

        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE,
            name TEXT NOT NULL,
            description TEXT,
            technical_details TEXT,
            default_price TEXT DEFAULT '0',
            is_active INTEGER DEFAULT 1,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS customer_prices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            custom_product_name TEXT,
            unit_price TEXT NOT NULL,
            is_active INTEGER DEFAULT 1,
            created_at TEXT NOT NULL,
            UNIQUE(customer_id, product_id),
            FOREIGN KEY(customer_id) REFERENCES customers(id),
            FOREIGN KEY(product_id) REFERENCES products(id)
        );

        CREATE INDEX IF NOT EXISTS idx_customers_name
        ON customers(name);

        CREATE INDEX IF NOT EXISTS idx_drivers_name
        ON drivers(name);

        CREATE INDEX IF NOT EXISTS idx_vehicles_plate
        ON vehicles(plate);

        CREATE INDEX IF NOT EXISTS idx_products_name
        ON products(name);

        CREATE INDEX IF NOT EXISTS idx_tare_vehicle
        ON vehicle_tare_history(vehicle_id);
        """)

        vehicle_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(vehicles)").fetchall()
        }
        if "driver_name" not in vehicle_columns:
            connection.execute("ALTER TABLE vehicles ADD COLUMN driver_name TEXT DEFAULT ''")
        if "driver_phone" not in vehicle_columns:
            connection.execute("ALTER TABLE vehicles ADD COLUMN driver_phone TEXT DEFAULT ''")
        connection.commit()

    finally:
        connection.close()


def add_customer(
    name,
    phone="",
    national_id="",
    address="",
    credit_limit=0,
    code=None
):
    name = clean_text(name, "نام مشتری")
    code = str(code or "").strip()

    connection = get_connection()

    try:
        cursor = connection.execute("""
            INSERT INTO customers (
                code, name, phone, national_id, address,
                credit_limit, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            code or None,
            name,
            str(phone or "").strip(),
            str(national_id or "").strip(),
            str(address or "").strip(),
            str(credit_limit),
            now()
        ))

        customer_id = cursor.lastrowid
        if not code:
            code = "CUS-{:06d}".format(customer_id)
            connection.execute(
                "UPDATE customers SET code=? WHERE id=?",
                (code, customer_id)
            )

        connection.commit()
        return {"success": True, "id": customer_id, "code": code}

    except sqlite3.IntegrityError as error:
        connection.rollback()
        raise ValueError("کد مشتری تکراری است یا ثبت مشتری انجام نشد: {}".format(error))

    finally:
        connection.close()


def update_customer(customer_id, **fields):
    allowed = {
        "name", "phone", "national_id",
        "address", "credit_limit", "is_active"
    }

    changes = {
        key: value
        for key, value in fields.items()
        if key in allowed
    }

    if not changes:
        raise ValueError("اطلاعاتی برای ویرایش ارسال نشده است.")

    if "name" in changes:
        changes["name"] = clean_text(
            changes["name"], "نام مشتری"
        )

    columns = ", ".join(
        "{}=?".format(key) for key in changes
    )

    connection = get_connection()

    try:
        cursor = connection.execute(
            "UPDATE customers SET {} WHERE id=?".format(columns),
            tuple(changes.values()) + (customer_id,)
        )

        connection.commit()

        if cursor.rowcount == 0:
            raise ValueError("مشتری پیدا نشد.")

        return True

    finally:
        connection.close()


def list_customers(search=""):
    connection = get_connection()

    try:
        query = """
            SELECT * FROM customers
            WHERE name LIKE ? OR code LIKE ?
            ORDER BY name
        """

        term = "%{}%".format(search)

        rows = connection.execute(
            query, (term, term)
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


def add_driver(
    name,
    phone="",
    national_id="",
    address=""
):
    name = clean_text(name, "نام راننده")

    connection = get_connection()

    try:
        cursor = connection.execute("""
            INSERT INTO drivers (
                name, phone, national_id,
                address, created_at
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            name,
            str(phone or "").strip(),
            str(national_id or "").strip(),
            str(address or "").strip(),
            now()
        ))

        connection.commit()

        return {
            "success": True,
            "id": cursor.lastrowid
        }

    finally:
        connection.close()


def list_drivers(search=""):
    connection = get_connection()

    try:
        term = "%{}%".format(search)

        rows = connection.execute("""
            SELECT * FROM drivers
            WHERE name LIKE ? OR phone LIKE ?
            ORDER BY name
        """, (term, term)).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


def add_vehicle(plate, tare_weight, description="", driver_name="", driver_phone=""):
    plate = clean_text(plate, "شماره پلاک")
    tare = positive_weight(tare_weight)
    driver_name = str(driver_name or "").strip()
    driver_phone = str(driver_phone or "").strip()

    connection = get_connection()

    try:
        cursor = connection.execute("""
            INSERT INTO vehicles (
                plate, description, current_tare_weight,
                driver_name, driver_phone, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            plate,
            str(description or "").strip(),
            tare,
            driver_name,
            driver_phone,
            now()
        ))

        vehicle_id = cursor.lastrowid

        connection.execute("""
            INSERT INTO vehicle_tare_history (
                vehicle_id, tare_weight,
                recorded_at, description
            )
            VALUES (?, ?, ?, ?)
        """, (
            vehicle_id,
            tare,
            now(),
            "وزن اولیه خودرو"
        ))

        connection.commit()

        return {
            "success": True,
            "id": vehicle_id
        }

    except sqlite3.IntegrityError:
        connection.rollback()
        raise ValueError("این شماره پلاک قبلاً ثبت شده است.")

    finally:
        connection.close()


def update_vehicle_tare(
    vehicle_id,
    new_tare_weight,
    description=""
):
    tare = positive_weight(new_tare_weight)

    connection = get_connection()

    try:
        vehicle = connection.execute(
            "SELECT id FROM vehicles WHERE id=?",
            (vehicle_id,)
        ).fetchone()

        if not vehicle:
            raise ValueError("خودرو پیدا نشد.")

        connection.execute("""
            UPDATE vehicles
            SET current_tare_weight=?
            WHERE id=?
        """, (tare, vehicle_id))

        connection.execute("""
            INSERT INTO vehicle_tare_history (
                vehicle_id, tare_weight,
                recorded_at, description
            )
            VALUES (?, ?, ?, ?)
        """, (
            vehicle_id,
            tare,
            now(),
            str(description or "تغییر وزن خالی خودرو")
        ))

        connection.commit()
        return True

    finally:
        connection.close()


def update_vehicle(vehicle_id, plate, tare_weight, description="", driver_name=None, driver_phone=None):
    plate = clean_text(plate, "شماره پلاک")
    tare = positive_weight(tare_weight)
    driver_name = str(driver_name or "").strip()
    driver_phone = str(driver_phone or "").strip()
    connection = get_connection()
    try:
        current = connection.execute(
            "SELECT plate, current_tare_weight, driver_name, driver_phone FROM vehicles WHERE id=? AND is_active=1",
            (vehicle_id,)
        ).fetchone()
        if not current:
            raise ValueError("خودرو پیدا نشد یا غیرفعال است.")

        old_tare = str(current["current_tare_weight"])
        connection.execute("""
            UPDATE vehicles
            SET plate=?, description=?, current_tare_weight=?,
                driver_name=?, driver_phone=?
            WHERE id=?
        """, (plate, str(description or "").strip(), tare,
              driver_name, driver_phone, vehicle_id))

        if str(tare) != old_tare:
            connection.execute("""
                INSERT INTO vehicle_tare_history (
                    vehicle_id, tare_weight, recorded_at, description
                ) VALUES (?, ?, ?, ?)
            """, (vehicle_id, tare, now(), "ویرایش وزن خالی خودرو"))

        connection.commit()
        return True
    except sqlite3.IntegrityError:
        connection.rollback()
        raise ValueError("این شماره پلاک برای خودروی دیگری ثبت شده است.")
    finally:
        connection.close()


def deactivate_vehicle(vehicle_id):
    """حذف نرم؛ سوابق توزین و بارنامه‌های قبلی حفظ می‌شوند."""
    connection = get_connection()
    try:
        cursor = connection.execute(
            "UPDATE vehicles SET is_active=0 WHERE id=? AND is_active=1",
            (vehicle_id,)
        )
        connection.commit()
        if cursor.rowcount == 0:
            raise ValueError("خودرو پیدا نشد یا قبلاً حذف شده است.")
        return True
    finally:
        connection.close()


def list_vehicles(search=""):
    connection = get_connection()
    try:
        term = "%{}%".format(search)
        rows = connection.execute("""
            SELECT * FROM vehicles
            WHERE is_active=1 AND plate LIKE ?
            ORDER BY plate
        """, (term,)).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()


def get_vehicle_tare_history(vehicle_id):
    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT * FROM vehicle_tare_history
            WHERE vehicle_id=?
            ORDER BY id DESC
        """, (vehicle_id,)).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


def add_product(
    name,
    code=None,
    description="",
    technical_details="",
    default_price=0
):
    name = clean_text(name, "نام محصول")

    connection = get_connection()

    try:
        cursor = connection.execute("""
            INSERT INTO products (
                code, name, description,
                technical_details, default_price,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            code,
            name,
            str(description or "").strip(),
            str(technical_details or "").strip(),
            str(default_price),
            now()
        ))

        product_id = cursor.lastrowid

        if not code:
            code = "PRD-{:06d}".format(product_id)

            connection.execute(
                "UPDATE products SET code=? WHERE id=?",
                (code, product_id)
            )

        connection.commit()

        return {
            "success": True,
            "id": product_id,
            "code": code
        }

    except sqlite3.IntegrityError as error:
        connection.rollback()
        raise ValueError("کد محصول تکراری است: {}".format(error))

    finally:
        connection.close()


def update_product(product_id, name, default_price, technical_details="", code=None):
    name = clean_text(name, "نام مصالح")
    price = Decimal(str(default_price))
    if not price.is_finite() or price < 0:
        raise ValueError("قیمت عمومی باید عدد معتبر و غیرمنفی باشد.")
    connection = get_connection()
    try:
        connection.execute("""
            UPDATE products
            SET name=?, default_price=?, technical_details=?
            WHERE id=? AND is_active=1
        """, (name, str(price), str(technical_details or "").strip(), product_id))
        connection.commit()
        return True
    except sqlite3.IntegrityError as error:
        connection.rollback()
        raise ValueError("نام یا کد مصالح تکراری است: {}".format(error))
    finally:
        connection.close()


def list_products(search=""):
    connection = get_connection()

    try:
        term = "%{}%".format(search)

        rows = connection.execute("""
            SELECT * FROM products
            WHERE name LIKE ? OR code LIKE ?
            ORDER BY name
        """, (term, term)).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


def set_customer_price(
    customer_id,
    product_id,
    unit_price,
    is_active=True,
    custom_product_name=""
):
    price = Decimal(str(unit_price))

    if not price.is_finite() or price < 0:
        raise ValueError("قیمت معتبر نیست.")

    connection = get_connection()

    try:
        connection.execute("""
            INSERT INTO customer_prices (
                customer_id, product_id,
                custom_product_name, unit_price,
                is_active, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(customer_id, product_id)
            DO UPDATE SET
                custom_product_name=excluded.custom_product_name,
                unit_price=excluded.unit_price,
                is_active=excluded.is_active
        """, (
            customer_id,
            product_id,
            str(custom_product_name or "").strip(),
            str(price),
            1 if is_active else 0,
            now()
        ))

        connection.commit()
        return True

    except sqlite3.IntegrityError:
        connection.rollback()
        raise ValueError("مشتری یا محصول موردنظر پیدا نشد.")

    finally:
        connection.close()


def get_customer_price(customer_id, product_id):
    connection = get_connection()

    try:
        row = connection.execute("""
            SELECT * FROM customer_prices
            WHERE customer_id=? AND product_id=?
        """, (customer_id, product_id)).fetchone()

        return dict(row) if row else None

    finally:
        connection.close()



def export_master_records():
    """خروجی اطلاعات پایه برای همگام‌سازی با سرور مرکزی."""
    connection = get_connection()
    try:
        result = []
        for kind, table in (
            ("customers", "customers"),
            ("drivers", "drivers"),
            ("vehicles", "vehicles"),
            ("products", "products")
        ):
            rows = connection.execute("SELECT * FROM {}".format(table)).fetchall()
            for row in rows:
                data = dict(row)
                if kind == "customers":
                    natural = "{}|{}".format(str(data.get("name") or "").strip().casefold(),
                                               str(data.get("phone") or "").strip())
                elif kind == "drivers":
                    natural = "{}|{}".format(str(data.get("name") or "").strip().casefold(),
                                               str(data.get("phone") or "").strip())
                elif kind == "vehicles":
                    natural = str(data.get("plate") or "").strip().casefold()
                else:
                    natural = str(data.get("name") or "").strip().casefold()
                if natural.strip("|"):
                    result.append({
                        "record_type": kind,
                        "natural_key": natural,
                        "data": data
                    })

        # قیمت اختصاصی مشتری نیز باید بین دو رایانه مشترک باشد.
        price_rows = connection.execute("""
            SELECT cp.*, c.name AS customer_name, c.phone AS customer_phone,
                   p.name AS product_name
            FROM customer_prices cp
            JOIN customers c ON c.id = cp.customer_id
            JOIN products p ON p.id = cp.product_id
        """).fetchall()
        for row in price_rows:
            data = dict(row)
            natural = "{}|{}|{}".format(
                str(data.get("customer_name") or "").strip().casefold(),
                str(data.get("customer_phone") or "").strip(),
                str(data.get("product_name") or "").strip().casefold()
            )
            result.append({
                "record_type": "customer_prices",
                "natural_key": natural,
                "data": {
                    "customer_name": data["customer_name"],
                    "customer_phone": data["customer_phone"],
                    "product_name": data["product_name"],
                    "custom_product_name": data.get("custom_product_name") or "",
                    "unit_price": data.get("unit_price") or "0",
                    "is_active": int(data.get("is_active", 1))
                }
            })
        return result
    finally:
        connection.close()


def import_master_records(records):
    """ادغام اطلاعات سرور با پایگاه محلی بدون انتقال شناسه‌های داخلی."""
    connection = get_connection()
    imported = 0
    try:
        for item in records or []:
            kind = item.get("record_type")
            data = item.get("data") or {}
            if not isinstance(data, dict):
                continue
            if kind == "customers":
                name = str(data.get("name") or "").strip()
                phone = str(data.get("phone") or "").strip()
                code = str(data.get("code") or "").strip()
                if not name:
                    continue
                row = connection.execute(
                    "SELECT id FROM customers WHERE (code=? AND ?<>'') OR (name=? AND phone=?)",
                    (code, code, name, phone)
                ).fetchone()
                values = (code or None, phone, data.get("national_id", ""), data.get("address", ""),
                          str(data.get("credit_limit", "0")), int(data.get("is_active", 1)))
                if row:
                    connection.execute("""UPDATE customers SET code=COALESCE(?, code), phone=?,
                        national_id=?, address=?, credit_limit=?, is_active=? WHERE id=?""",
                        values + (row["id"],))
                else:
                    cur = connection.execute("""INSERT INTO customers
                        (code, name, phone, national_id, address, credit_limit, is_active, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                        (code or None, name, phone, data.get("national_id", ""), data.get("address", ""),
                         str(data.get("credit_limit", "0")), int(data.get("is_active", 1)), now()))
                    if not code:
                        connection.execute("UPDATE customers SET code=? WHERE id=?",
                                           ("CUS-{:06d}".format(cur.lastrowid), cur.lastrowid))
                imported += 1
            elif kind == "drivers":
                name = str(data.get("name") or "").strip()
                phone = str(data.get("phone") or "").strip()
                if not name:
                    continue
                row = connection.execute(
                    "SELECT id FROM drivers WHERE name=? AND phone=?",
                    (name, phone)
                ).fetchone()
                if row:
                    connection.execute("""UPDATE drivers SET national_id=?, address=? WHERE id=?""",
                                       (data.get("national_id", ""), data.get("address", ""), row["id"]))
                else:
                    connection.execute("""INSERT INTO drivers
                        (name, phone, national_id, address, created_at)
                        VALUES (?, ?, ?, ?, ?)""",
                        (name, phone, data.get("national_id", ""), data.get("address", ""), now()))
                imported += 1
            elif kind == "vehicles":
                plate = str(data.get("plate") or "").strip()
                if not plate:
                    continue
                row = connection.execute("SELECT id FROM vehicles WHERE plate=?", (plate,)).fetchone()
                tare = str(data.get("current_tare_weight", "0"))
                if row:
                    connection.execute("""UPDATE vehicles SET description=?, current_tare_weight=?,
                        driver_name=?, driver_phone=?, is_active=? WHERE id=?""",
                        (data.get("description", ""), tare,
                         str(data.get("driver_name") or ""), str(data.get("driver_phone") or ""),
                         int(data.get("is_active", 1)), row["id"]))
                else:
                    cur = connection.execute("""INSERT INTO vehicles
                        (plate, description, current_tare_weight, driver_name,
                         driver_phone, is_active, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (plate, data.get("description", ""), tare,
                         str(data.get("driver_name") or ""), str(data.get("driver_phone") or ""),
                         int(data.get("is_active", 1)), now()))
                    connection.execute("""INSERT INTO vehicle_tare_history
                        (vehicle_id, tare_weight, recorded_at, description)
                        VALUES (?, ?, ?, ?)""",
                        (cur.lastrowid, tare, now(), "دریافت از سرور مرکزی"))
                imported += 1
            elif kind == "customer_prices":
                customer_name = str(data.get("customer_name") or "").strip()
                customer_phone = str(data.get("customer_phone") or "").strip()
                product_name = str(data.get("product_name") or "").strip()
                if not customer_name or not product_name:
                    continue
                customer = connection.execute(
                    "SELECT id FROM customers WHERE name=? AND phone=?",
                    (customer_name, customer_phone)
                ).fetchone()
                product = connection.execute(
                    "SELECT id FROM products WHERE name=?",
                    (product_name,)
                ).fetchone()
                if not customer or not product:
                    # Defer this price until its customer and product arrive.
                    continue
                connection.execute("""
                    INSERT INTO customer_prices (
                        customer_id, product_id, custom_product_name,
                        unit_price, is_active, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(customer_id, product_id)
                    DO UPDATE SET
                        custom_product_name=excluded.custom_product_name,
                        unit_price=excluded.unit_price,
                        is_active=excluded.is_active
                """, (
                    customer["id"], product["id"],
                    str(data.get("custom_product_name") or ""),
                    str(data.get("unit_price") or "0"),
                    int(data.get("is_active", 1)), now()
                ))
                imported += 1
            elif kind == "products":
                name = str(data.get("name") or "").strip()
                if not name:
                    continue
                row = connection.execute("SELECT id FROM products WHERE name=?", (name,)).fetchone()
                values = (data.get("description", ""), data.get("technical_details", ""),
                          str(data.get("default_price", "0")), int(data.get("is_active", 1)))
                if row:
                    connection.execute("""UPDATE products SET description=?, technical_details=?,
                        default_price=?, is_active=? WHERE id=?""", values + (row["id"],))
                else:
                    cur = connection.execute("""INSERT INTO products
                        (name, description, technical_details, default_price, is_active, created_at)
                        VALUES (?, ?, ?, ?, ?, ?)""",
                        (name, data.get("description", ""), data.get("technical_details", ""),
                         str(data.get("default_price", "0")), int(data.get("is_active", 1)), now()))
                    connection.execute("UPDATE products SET code=? WHERE id=?",
                                       ("PRD-{:06d}".format(cur.lastrowid), cur.lastrowid))
                imported += 1
        connection.commit()
        return imported
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    init_master_data()
    print("Master data database initialized successfully.")
    print("Database:", DB_PATH)
