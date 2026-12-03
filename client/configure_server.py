# -*- coding: utf-8 -*-
"""تنظیم آدرس سرور حسابداری برای رایانه باسکول."""
from urllib.parse import urlsplit

from client.database import get_connection, init_db


def normalize_server_url(value):
    """Accept an IP/host with an optional scheme and return a normalized URL."""
    url = str(value or "").strip().rstrip("/")
    if not url:
        raise ValueError("آدرس سرور وارد نشده است.")

    # Users commonly enter only IP:port. Assume HTTP on the local network.
    if "://" not in url:
        url = "http://" + url

    try:
        parsed = urlsplit(url)
        # Accessing .port also validates that the port is numeric and in range.
        port = parsed.port
    except ValueError:
        raise ValueError("شماره پورت آدرس سرور معتبر نیست.")

    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise ValueError("آدرس معتبر نیست. نمونه صحیح: http://192.168.1.10:5000")
    if parsed.username or parsed.password:
        raise ValueError("نام کاربری یا رمز عبور نباید در آدرس سرور وارد شود.")
    if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
        raise ValueError("آدرس سرور فقط باید شامل IP یا نام میزبان و پورت باشد.")
    if port is not None and not (1 <= port <= 65535):
        raise ValueError("شماره پورت باید بین 1 تا 65535 باشد.")

    return url


def save_server_url(url):
    url = normalize_server_url(url)
    connection = get_connection()
    try:
        connection.execute(
            """
            INSERT INTO client_settings(setting_key, setting_value)
            VALUES('server_url', ?)
            ON CONFLICT(setting_key)
            DO UPDATE SET setting_value=excluded.setting_value
            """,
            (url,)
        )
        # فقط با اجرای ابزار پیکربندی، همگام‌سازی دو رایانه فعال می‌شود.
        connection.execute(
            """
            INSERT INTO client_settings(setting_key, setting_value)
            VALUES('sync_enabled', '1')
            ON CONFLICT(setting_key)
            DO UPDATE SET setting_value='1'
            """
        )
        connection.commit()
    finally:
        connection.close()


if __name__ == "__main__":
    init_db()
    print("آدرس IP رایانه حسابداری را وارد کنید.")
    print("نمونه: http://192.168.1.10:5000")
    print("می‌توانید فقط IP و پورت را هم وارد کنید؛ http:// خودکار اضافه می‌شود.")
    address = input("Server URL: ").strip()
    try:
        saved_url = save_server_url(address)
        print("Central server address saved: {}".format(normalize_server_url(address)))
    except ValueError as exc:
        print("خطا: {}".format(exc))
        raise SystemExit(1)
