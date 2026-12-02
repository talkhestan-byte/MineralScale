
import serial
import serial.tools.list_ports
import time
import re


class ScaleReader:
    """
    خواندن وزن باسکول از طریق RS-232

    تنظیمات:
    Baudrate = 9600
    Data bits = 8
    Parity = None
    Stop bits = 1

    Frame:
    B1 B2 B3 B4 B5

    Weight:
    (B3 & 127) * 16384
    + (B4 & 127) * 128
    + (B5 & 127)
    """

    def __init__(
        self,
        port="COM1",
        baudrate=9600,
        timeout=1
    ):
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.connection = None
        self._text_buffer = ""

    def list_ports(self):
        """
        نمایش پورت‌های سریال موجود
        """

        ports = serial.tools.list_ports.comports()

        return [
            {
                "device": item.device,
                "description": item.description
            }
            for item in ports
        ]

    def open(self):
        """
        اتصال به نمایشگر باسکول
        """

        if self.connection and self.connection.is_open:
            return True

        self.connection = serial.Serial(
            port=self.port,
            baudrate=self.baudrate,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            timeout=self.timeout,
            xonxoff=False,
            rtscts=False,
            dsrdtr=False
        )

        self.connection.reset_input_buffer()

        return True

    def close(self):
        """
        قطع ارتباط سریال
        """

        if self.connection and self.connection.is_open:
            self.connection.close()

    def read_frame(self):
        """
        خواندن یک فریم پنج‌بایتی معتبر.

        در پروتکل آزمایش‌شده:
        بایت اول 0x90 یا 0x98 است.
        چهار بایت بعدی باید کمتر از 128 باشند.
        """

        if not self.connection or not self.connection.is_open:
            raise RuntimeError(
                "اتصال به باسکول برقرار نیست."
            )

        while True:

            first_byte = self.connection.read(1)

            if len(first_byte) != 1:
                return None

            header = first_byte[0]

            # تشخیص ابتدای فریم
            if header not in (0x90, 0x98):
                continue

            remaining = self.connection.read(4)

            if len(remaining) != 4:
                continue

            # بایت‌های اطلاعاتی باید 7 بیتی باشند
            if any(value >= 128 for value in remaining):

                # اگر یک بایت جدید، سرآغاز فریم باشد،
                # خواندن از آن ادامه پیدا می‌کند.
                continue

            frame = bytes([header]) + remaining

            return frame

    @staticmethod
    def decode_weight(frame):
        """
        تبدیل فریم پنج‌بایتی به وزن کیلوگرم
        """

        if frame is None or len(frame) != 5:
            raise ValueError(
                "فریم باسکول معتبر نیست."
            )

        b1, b2, b3, b4, b5 = frame

        if b1 not in (0x90, 0x98):
            raise ValueError(
                "سرآغاز فریم معتبر نیست."
            )

        weight = (
            (b3 & 0x7F) * 16384
            + (b4 & 0x7F) * 128
            + (b5 & 0x7F)
        )

        return weight

    def read_weight(self):
        """
        خواندن وزن با پشتیبانی از دو خروجی متداول نمایشگر:
        ۱) فریم باینری پنج‌بایتی مستند همین پروژه
        ۲) خروجی متنی ASCII که وزن را در یک خط و با CR/LF می‌فرستد
        """

        if not self.connection or not self.connection.is_open:
            raise RuntimeError("اتصال به باسکول برقرار نیست.")

        raw = self.connection.read(1)
        if not raw:
            return None

        value = raw[0]

        # پروتکل باینری پنج‌بایتی موجود؛ بدون تغییر در فرمول رمزگشایی.
        if value in (0x90, 0x98):
            remaining = self.connection.read(4)
            if len(remaining) != 4 or any(item >= 128 for item in remaining):
                return None
            return self.decode_weight(bytes([value]) + remaining)

        # پشتیبانی تکمیلی از نمایشگرهایی که وزن را به شکل متن سریال می‌فرستند.
        if value in (10, 13):
            line = self._text_buffer.strip()
            self._text_buffer = ""
            if not line:
                return None
            match = re.search(r"[-+]?\d[\d,]*(?:\.\d+)?", line)
            if not match:
                return None
            number = match.group(0)
            if "," in number and "." not in number:
                groups = number.lstrip("+-").split(",")
                if len(groups) > 1 and all(len(part) == 3 for part in groups[1:]):
                    number = number.replace(",", "")
                else:
                    number = number.replace(",", ".")
            try:
                weight = int(round(float(number)))
            except ValueError:
                return None
            return weight if weight >= 0 else None

        char = chr(value)
        if char.isdigit() or char in "+-., ":
            self._text_buffer += char
            if len(self._text_buffer) > 40:
                self._text_buffer = self._text_buffer[-20:]
        else:
            self._text_buffer = ""

        return None


def print_available_ports():

    reader = ScaleReader()

    print("Available serial ports:")
    print("-----------------------")

    ports = reader.list_ports()

    if not ports:
        print("No serial ports found.")
        return

    for item in ports:
        print(
            "{} - {}".format(
                item["device"],
                item["description"]
            )
        )


def main():

    PORT = "COM1"

    reader = ScaleReader(
        port=PORT,
        baudrate=9600,
        timeout=1
    )

    print("=" * 40)
    print("MINERALSCALE - LIVE WEIGHT TEST")
    print("=" * 40)

    try:

        print("Connecting to", PORT)

        reader.open()

        print("Scale connected successfully.")
        print("Waiting for weight data...")
        print("Press Ctrl+C to stop.")
        print("-" * 40)

        while True:

            weight = reader.read_weight()

            if weight is not None:

                print(
                    "\rWeight: {:,} kg       ".format(weight),
                    end="",
                    flush=True
                )

    except KeyboardInterrupt:

        print("\nReading stopped by user.")

    except serial.SerialException as error:

        print("\nSerial connection error:")
        print(error)

    except Exception as error:

        print("\nError:")
        print(error)

    finally:

        reader.close()

        print("\nSerial connection closed.")


if __name__ == "__main__":
    main()
