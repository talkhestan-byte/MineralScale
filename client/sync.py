
import requests
import logging
import time

from database import (
    get_pending_cases,
    mark_case_synced,
    mark_sync_error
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

        try:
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
