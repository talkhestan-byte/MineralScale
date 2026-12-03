
import requests
import logging
import time

from modules.master_data import export_master_records, import_master_records

try:
    from .database import (
        get_pending_cases, mark_case_synced, mark_sync_error, get_connection
    )
except ImportError:
    from database import (
        get_pending_cases, mark_case_synced, mark_sync_error, get_connection
    )


# آدرس سرور حسابداری
# بعداً IP واقعی کامپیوتر حسابداری را اینجا قرار می‌دهیم.
SERVER_URL = "http://127.0.0.1:5000"



REQUEST_TIMEOUT = 10

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)


def get_server_url():
    """خواندن آدرس سرور از تنظیمات محلی این رایانه."""
    connection = get_connection()
    try:
        row = connection.execute(
            "SELECT setting_value FROM client_settings WHERE setting_key=?",
            ("server_url",)
        ).fetchone()
        if row and row["setting_value"]:
            return row["setting_value"].rstrip("/")
        return SERVER_URL
    finally:
        connection.close()


def is_sync_enabled():
    """همگام‌سازی شبکه فقط پس از پیکربندی صریح رایانه حسابداری فعال می‌شود."""
    connection = get_connection()
    try:
        row = connection.execute(
            "SELECT setting_value FROM client_settings WHERE setting_key=?",
            ("sync_enabled",)
        ).fetchone()
        return bool(row and str(row["setting_value"]).strip() == "1")
    finally:
        connection.close()


def check_server():
    """
    بررسی ارتباط با سرور مرکزی
    """

    try:
        response = requests.get(
            get_server_url() + "/api/health",
            timeout=REQUEST_TIMEOUT
        )

        response.raise_for_status()

        data = response.json()

        return data.get("success", False)

    except requests.RequestException as error:
        logging.warning(
            "Central server is unavailable: %s",
            error
        )

        return False



def sync_master_data():
    """
    همگام‌سازی اطلاعات پایه با اولویت رایانه باسکول.

    ابتدا نسخه محلی رایانه باسکول روی سرور ثبت می‌شود؛ بنابراین اگر
    هر دو رایانه در زمان قطع شبکه یک رکورد را تغییر داده باشند،
    نسخه رایانه باسکول ملاک خواهد بود. سپس اطلاعات سرور دریافت می‌شود
    تا رکوردهایی که فقط در سرور وجود دارند نیز به رایانه باسکول برسند.
    """
    base_url = get_server_url()
    try:
        # مرحله اول: ارسال اطلاعات محلی پیش از دریافت اطلاعات سرور.
        # این ترتیب، تعارض رکوردهای مشترک را به نفع رایانه باسکول حل می‌کند.
        records = export_master_records()
        pushed = requests.post(
            base_url + "/api/master-data",
            json={"records": records},
            timeout=REQUEST_TIMEOUT
        )
        pushed.raise_for_status()
        push_result = pushed.json()
        if not push_result.get("success"):
            return {
                "success": False,
                "message": push_result.get("message", "ارسال اطلاعات پایه ناموفق بود.")
            }

        # مرحله دوم: دریافت اطلاعات نهایی سرور؛ شامل رکوردهای اختصاصی حسابداری.
        pulled = requests.get(base_url + "/api/master-data", timeout=REQUEST_TIMEOUT)
        pulled.raise_for_status()
        pull_result = pulled.json()
        if not pull_result.get("success"):
            return {"success": False, "message": "دریافت اطلاعات پایه ناموفق بود."}

        imported = import_master_records(pull_result.get("records", []))

        return {
            "success": True,
            "sent": push_result.get("saved", 0),
            "received": imported,
            "message": "همگام‌سازی اطلاعات پایه با اولویت رایانه باسکول انجام شد."
        }
    except (requests.RequestException, ValueError) as error:
        logging.warning("Master data sync unavailable: %s", error)
        return {"success": False, "message": str(error)}

def sync_pending_cases():
    """
    ارسال پرونده‌های ثبت‌نشده به سرور مرکزی.

    پرونده فقط پس از پاسخ موفق سرور
    در کامپیوتر باسکول synced می‌شود.
    """

    if not check_server():
        return {
            "success": False,
            "sent": 0,
            "message": "سرور مرکزی در دسترس نیست."
        }

    pending_cases = get_pending_cases()

    sent_count = 0
    failed_count = 0

    for item in pending_cases:

        case_uuid = item["case_uuid"]
        payload = item["payload"]

        try:
            response = requests.post(
                get_server_url() + "/api/cases",
                json=payload,
                timeout=REQUEST_TIMEOUT
            )

            response.raise_for_status()

            result = response.json()

            if result.get("success"):

                mark_case_synced(case_uuid)

                sent_count += 1

                logging.info(
                    "Case synchronized: %s",
                    item["case_number"]
                )

            else:
                failed_count += 1

                message = result.get(
                    "message",
                    "سرور پرونده را تأیید نکرد."
                )

                mark_sync_error(
                    case_uuid,
                    message
                )

        except requests.RequestException as error:

            failed_count += 1

            mark_sync_error(
                case_uuid,
                str(error)
            )

            logging.warning(
                "Case synchronization failed: %s",
                item["case_number"]
            )

        except Exception as error:

            failed_count += 1

            mark_sync_error(
                case_uuid,
                str(error)
            )

            logging.exception(
                "Unexpected synchronization error"
            )

    return {
        "success": failed_count == 0,
        "sent": sent_count,
        "failed": failed_count,
        "message": "تعداد ارسال موفق: {}".format(sent_count)
    }


def run_sync_loop(interval=15):
    """
    همگام‌سازی دوره‌ای.

    در صورت قطع شبکه، هر 15 ثانیه
    مجدداً برای ارسال تلاش می‌شود.
    """

    logging.info("Synchronization service started.")

    while True:

        # حالت پیش‌فرض تک‌کیسه/آفلاین است؛ تا زمانی که کاربر آدرس
        # رایانه حسابداری را با configure_server ثبت نکرده، هیچ درخواست شبکه‌ای نزن.
        if not is_sync_enabled():
            time.sleep(interval)
            continue

        try:
            master_result = sync_master_data()
            if not master_result.get("success"):
                logging.debug("Master data sync skipped: %s", master_result.get("message"))
            result = sync_pending_cases()

            if result.get("sent", 0) > 0:
                logging.info(
                    result.get("message")
                )

        except Exception:
            logging.exception(
                "Synchronization loop error"
            )

        time.sleep(interval)


if __name__ == "__main__":

    print("MineralScale synchronization test")
    print("----------------------------------")

    print("Checking central server...")

    if check_server():

        print("Central server: ONLINE")

        result = sync_pending_cases()

        print("Result:", result)

    else:

        print("Central server: OFFLINE")
        print("Pending cases will remain on this computer.")
