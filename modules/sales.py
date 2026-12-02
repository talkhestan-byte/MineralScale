
import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation

try:
    from .pricing import calculate_customer_sale
    from .settings import (
        init_settings,
        get_vat_rate,
        get_setting,
        is_price_vat_inclusive
    )
except ImportError:
    from pricing import calculate_customer_sale
    from settings import (
        init_settings,
        get_vat_rate,
        get_setting,
        is_price_vat_inclusive
    )


def required_text(value, field_name):
    value = str(value or "").strip()

    if not value:
        raise ValueError("{} وارد نشده است.".format(field_name))

    return value


def positive_number(value, field_name):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("{} باید عدد معتبر باشد.".format(field_name))

    if not number.is_finite() or number <= 0:
        raise ValueError("{} باید بیشتر از صفر باشد.".format(field_name))

    return number


def build_sale_case(
    weighing_result,
    customer,
    driver,
    vehicle,
    product,
    customer_price=None,
    vat_rate=None,
    price_includes_vat=None,
    sale_type="cash",
    description=""
):
    """
    آماده‌سازی اطلاعات کامل یک حواله فروش.
    شماره حواله هنگام ذخیره در پایگاه داده محلی ساخته می‌شود.
    """

    init_settings()

    if not isinstance(weighing_result, dict):
        raise ValueError("اطلاعات توزین معتبر نیست.")

    if sale_type not in ("cash", "credit"):
        raise ValueError("نوع فروش باید cash یا credit باشد.")

    gross = positive_number(
        weighing_result.get("gross_weight_kg"),
        "وزن ناخالص"
    )

    tare = positive_number(
        weighing_result.get("tare_weight_kg"),
        "وزن خالی"
    )

    net = positive_number(
        weighing_result.get("net_weight_kg"),
        "وزن خالص"
    )

    if gross < tare:
        raise ValueError("وزن ناخالص نمی‌تواند کمتر از وزن خالی باشد.")

    if gross - tare != net:
        raise ValueError(
            "وزن خالص با اختلاف وزن ناخالص و وزن خالی مطابقت ندارد."
        )

    customer_name = required_text(customer.get("name"), "نام مشتری")
    driver_name = required_text(driver.get("name"), "نام راننده")
    vehicle_plate = required_text(vehicle.get("plate"), "شماره پلاک")
    product_name = required_text(product.get("name"), "نام محصول")

    if vat_rate is None:
        vat_rate = get_vat_rate()

    if price_includes_vat is None:
        price_includes_vat = is_price_vat_inclusive()

    sale_calculation = calculate_customer_sale(
        product=product,
        customer_price=customer_price,
        net_weight_kg=net,
        vat_rate=vat_rate,
        price_includes_vat=price_includes_vat
    )

    now = datetime.now().isoformat(timespec="seconds")

    case_data = {
        "case_uuid": str(uuid.uuid4()),
        "case_number": None,
        "case_date": now,
        "created_at": now,

        "customer": {
            "id": customer.get("id"),
            "code": str(customer.get("code", "")),
            "name": customer_name,
            "phone": str(customer.get("phone", "")),
            "national_id": str(customer.get("national_id", "")),
            "address": str(customer.get("address", ""))
        },

        "driver": {
            "id": driver.get("id"),
            "name": driver_name,
            "phone": str(driver.get("phone", "")),
            "national_id": str(driver.get("national_id", ""))
        },

        "vehicle": {
            "id": vehicle.get("id"),
            "plate": vehicle_plate,
            "tare_weight_kg": float(tare),
            "description": str(vehicle.get("description", ""))
        },

        "product": {
            "id": product.get("id"),
            "code": str(product.get("code", "")),
            "name": product_name,
            "description": str(product.get("description", "")),
            "technical_details": str(
                product.get("technical_details", "")
            )
        },

        "weighing": {
            "gross_weight_kg": float(gross),
            "tare_weight_kg": float(tare),
            "net_weight_kg": float(net),
            "first_weight_time": weighing_result.get(
                "first_weight_time"
            ),
            "second_weight_time": weighing_result.get(
                "second_weight_time"
            )
        },

        "sale": {
            "sale_type": sale_type,
            "price_type": sale_calculation["price_type"],
            "unit_price": sale_calculation["unit_price"],
            "quantity_ton": sale_calculation["quantity_ton"],
            "amount_without_vat": sale_calculation["amount_without_vat"],
            "vat_rate": sale_calculation["vat_rate"],
            "vat_amount": sale_calculation["vat_amount"],
            "total_amount": sale_calculation["total_amount"],
            "price_includes_vat": sale_calculation[
                "price_includes_vat"
            ],
            "currency": get_setting("currency", "تومان"),
            "price_unit": get_setting("price_unit", "تن"),
            "description": str(description or "")
        },

        "status": "completed",
        "sync_status": "pending"
    }

    return case_data


def save_sale_case(case_data):
    """
    ذخیره حواله در پایگاه داده محلی.
    """

    from client.database import save_case

    if not isinstance(case_data, dict):
        raise ValueError("اطلاعات حواله معتبر نیست.")

    if not case_data.get("case_uuid"):
        raise ValueError("شناسه یکتای حواله وجود ندارد.")

    if case_data.get("status") != "completed":
        raise ValueError("فقط حواله تکمیل‌شده قابل ذخیره است.")

    result = save_case(case_data)

    return result


if __name__ == "__main__":
    init_settings()
    print("Sales module loaded successfully.")
    print("VAT rate:", get_vat_rate())
    print("Currency:", get_setting("currency", "تومان"))
    print("VAT included:", is_price_vat_inclusive())
