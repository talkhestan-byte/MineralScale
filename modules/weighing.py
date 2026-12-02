
from datetime import datetime


class WeighingSession:
    """
    مدیریت یک عملیات توزین خودرو.

    وزن‌ها از ماژول scale_reader دریافت می‌شوند.
    ترتیب ورود و خروج خودرو مهم نیست.
    وزن بزرگ‌تر به عنوان ناخالص و وزن کوچک‌تر
    به عنوان وزن خالی در نظر گرفته می‌شود.
    """

    def __init__(self):
        self.reset()

    def reset(self):
        """
        شروع یک عملیات توزین جدید
        """

        self.first_weight = None
        self.second_weight = None

        self.first_time = None
        self.second_time = None

        self.completed = False

    @staticmethod
    def validate_weight(weight):
        """
        بررسی معتبر بودن وزن دریافتی
        """

        if weight is None:
            raise ValueError("وزن دریافت نشده است.")

        if isinstance(weight, bool):
            raise ValueError("مقدار وزن معتبر نیست.")

        try:
            numeric_weight = float(weight)
        except (TypeError, ValueError):
            raise ValueError("وزن باید عددی باشد.")

        if numeric_weight <= 0:
            raise ValueError("وزن باید بیشتر از صفر باشد.")

        if not numeric_weight.is_integer():
            raise ValueError("وزن باسکول باید عدد صحیح باشد.")

        return int(numeric_weight)

    def capture_first_weight(self, weight):
        """
        ثبت توزین اول
        """

        if self.first_weight is not None:
            raise ValueError(
                "وزن اول قبلاً ثبت شده است."
            )

        if self.completed:
            raise ValueError(
                "این عملیات قبلاً تکمیل شده است."
            )

        weight = self.validate_weight(weight)

        self.first_weight = weight

        self.first_time = datetime.now().isoformat(
            timespec="seconds"
        )

        return {
            "success": True,
            "stage": "first",
            "weight": weight,
            "time": self.first_time,
            "message": "وزن اول ثبت شد."
        }

    def capture_second_weight(self, weight):
        """
        ثبت توزین دوم
        """

        if self.first_weight is None:
            raise ValueError(
                "ابتدا باید وزن اول ثبت شود."
            )

        if self.second_weight is not None:
            raise ValueError(
                "وزن دوم قبلاً ثبت شده است."
            )

        weight = self.validate_weight(weight)

        self.second_weight = weight

        self.second_time = datetime.now().isoformat(
            timespec="seconds"
        )

        return {
            "success": True,
            "stage": "second",
            "weight": weight,
            "time": self.second_time,
            "message": "وزن دوم ثبت شد."
        }

    def calculate(self):
        """
        محاسبه وزن ناخالص، خالی و خالص
        """

        if self.first_weight is None:
            raise ValueError(
                "وزن اول ثبت نشده است."
            )

        if self.second_weight is None:
            raise ValueError(
                "وزن دوم ثبت نشده است."
            )

        gross_weight = max(
            self.first_weight,
            self.second_weight
        )

        tare_weight = min(
            self.first_weight,
            self.second_weight
        )

        net_weight = gross_weight - tare_weight

        return {
            "first_weight": self.first_weight,
            "second_weight": self.second_weight,
            "gross_weight": gross_weight,
            "tare_weight": tare_weight,
            "net_weight": net_weight,
            "first_time": self.first_time,
            "second_time": self.second_time
        }

    def complete(self):
        """
        نهایی کردن عملیات توزین
        """

        if self.completed:
            raise ValueError(
                "این عملیات قبلاً نهایی شده است."
            )

        result = self.calculate()

        if result["net_weight"] <= 0:
            raise ValueError(
                "وزن خالص باید بیشتر از صفر باشد."
            )

        self.completed = True

        result["completed_at"] = datetime.now().isoformat(
            timespec="seconds"
        )

        result["success"] = True

        return result

    def get_status(self):
        """
        وضعیت فعلی عملیات توزین
        """

        if self.completed:
            status = "completed"

        elif self.first_weight is None:
            status = "waiting_first"

        elif self.second_weight is None:
            status = "waiting_second"

        else:
            status = "ready_to_complete"

        return {
            "status": status,
            "first_weight": self.first_weight,
            "second_weight": self.second_weight,
            "completed": self.completed
        }
