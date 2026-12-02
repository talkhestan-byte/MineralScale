# -*- coding: utf-8 -*-
"""تنظیم آدرس سرور حسابداری برای رایانه باسکول."""
from client.database import get_connection, init_db


def save_server_url(url):
    url = str(url or "").strip().rstrip("/")
    if not url.startswith(("http://", "https://")):
        raise ValueError("آدرس باید با http:// یا https:// شروع شود.")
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
        connection.commit()
    finally:
        connection.close()


if __name__ == "__main__":
    init_db()
    print("آدرس IP رایانه حسابداری را وارد کنید.")
    print("نمونه: http://192.168.1.10:5000")
    address = input("Server URL: ").strip()
    save_server_url(address)
    print("Central server address saved.")
