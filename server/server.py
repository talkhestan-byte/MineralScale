
from flask import Flask, request, jsonify
from waitress import serve
from datetime import datetime
import logging

from database import init_db, get_connection, save_case


app = Flask(__name__)

# حداکثر حجم درخواست
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

SERVER_VERSION = "1.0.0"
SERVER_PORT = 5000

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)


@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "success": True,
        "application": "MineralScale",
        "version": SERVER_VERSION,
        "message": "Central server is running."
    })


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({
        "success": True,
        "server": "online",
        "version": SERVER_VERSION,
        "time": datetime.now().isoformat(timespec="seconds")
    })


@app.route("/api/cases", methods=["POST"])
def receive_case():
    """
    دریافت و ثبت یک پرونده از کامپیوتر باسکول
    """

    case_data = request.get_json(silent=True)

    if not isinstance(case_data, dict):
        return jsonify({
            "success": False,
            "message": "اطلاعات ارسالی معتبر نیست."
        }), 400

    try:
        result = save_case(case_data)

        if result.get("duplicate"):
            logging.info(
                "Duplicate case received: %s",
                case_data.get("case_uuid")
            )

        else:
            logging.info(
                "New case received: %s",
                case_data.get("case_number")
            )

        return jsonify(result), 200

    except ValueError as error:
        return jsonify({
            "success": False,
            "message": str(error)
        }), 400

    except Exception:
        logging.exception("Error while saving case")

        return jsonify({
            "success": False,
            "message": "خطا هنگام ذخیره پرونده در سرور."
        }), 500


@app.route("/api/cases", methods=["GET"])
def list_cases():
    """
    دریافت پرونده‌ها برای کامپیوترهای اداری

    پارامتر after_id:
    فقط پرونده‌هایی که شناسه آنها بزرگ‌تر است دریافت می‌شوند.

    پارامتر limit:
    تعداد پرونده‌های دریافتی، حداکثر 500
    """

    try:
        after_id = request.args.get("after_id", default=0, type=int)
        limit = request.args.get("limit", default=100, type=int)

        if after_id < 0:
            return jsonify({
                "success": False,
                "message": "after_id نامعتبر است."
            }), 400

        if limit < 1:
            limit = 1

        if limit > 500:
            limit = 500

        connection = get_connection()

        try:
            rows = connection.execute("""
                SELECT *
                FROM weighbridge_cases
                WHERE id > ?
                ORDER BY id ASC
                LIMIT ?
            """, (after_id, limit)).fetchall()

            cases = [dict(row) for row in rows]

        finally:
            connection.close()

        return jsonify({
            "success": True,
            "count": len(cases),
            "cases": cases
        })

    except Exception:
        logging.exception("Error while reading cases")

        return jsonify({
            "success": False,
            "message": "خطا هنگام دریافت پرونده‌ها."
        }), 500



@app.route("/api/master-data", methods=["GET", "POST"])
def master_data():
    """ذخیره و دریافت فهرست مشترک مشتریان، رانندگان، خودروها و مصالح."""
    allowed_types = {"customers", "drivers", "vehicles", "products", "customer_prices"}
    connection = get_connection()
    try:
        if request.method == "POST":
            body = request.get_json(silent=True) or {}
            records = body.get("records", [])
            if not isinstance(records, list) or len(records) > 2000:
                return jsonify({"success": False, "message": "فهرست اطلاعات معتبر نیست."}), 400
            saved = 0
            for item in records:
                if not isinstance(item, dict):
                    continue
                kind = item.get("record_type")
                payload = item.get("data") or {}
                key = str(item.get("natural_key") or "").strip()
                if kind not in allowed_types or not key or not isinstance(payload, dict):
                    continue
                connection.execute("""
                    INSERT INTO master_records(record_type, natural_key, payload_json, updated_at)
                    VALUES(?, ?, ?, ?)
                    ON CONFLICT(record_type, natural_key)
                    DO UPDATE SET payload_json=excluded.payload_json, updated_at=excluded.updated_at
                """, (kind, key, __import__("json").dumps(payload, ensure_ascii=False),
                      datetime.now().isoformat(timespec="seconds")))
                saved += 1
            connection.commit()
            return jsonify({"success": True, "saved": saved})
        rows = connection.execute("""
            SELECT record_type, natural_key, payload_json, updated_at
            FROM master_records ORDER BY record_type, natural_key
        """).fetchall()
        import json
        records = [{
            "record_type": row["record_type"],
            "natural_key": row["natural_key"],
            "data": json.loads(row["payload_json"]),
            "updated_at": row["updated_at"]
        } for row in rows]
        return jsonify({"success": True, "records": records, "count": len(records)})
    except Exception:
        connection.rollback()
        logging.exception("Master data synchronization failed")
        return jsonify({"success": False, "message": "خطا در همگام‌سازی اطلاعات پایه."}), 500
    finally:
        connection.close()


@app.errorhandler(404)
def not_found(error):
    return jsonify({
        "success": False,
        "message": "مسیر درخواست‌شده پیدا نشد."
    }), 404


@app.errorhandler(413)
def request_too_large(error):
    return jsonify({
        "success": False,
        "message": "حجم اطلاعات ارسالی بیش از حد مجاز است."
    }), 413


@app.errorhandler(500)
def internal_error(error):
    return jsonify({
        "success": False,
        "message": "خطای داخلی سرور."
    }), 500


if __name__ == "__main__":

    print("=" * 45)
    print("       MINERALSCALE CENTRAL SERVER")
    print("=" * 45)

    init_db()

    print("Database: READY")
    print("API Port:", SERVER_PORT)
    print("Server Address: http://0.0.0.0:5000")
    print("Status: RUNNING")
    print("=" * 45)

    serve(
        app,
        host="0.0.0.0",
        port=SERVER_PORT,
        threads=8
    )
