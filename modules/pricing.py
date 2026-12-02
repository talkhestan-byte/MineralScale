
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation


MONEY_PRECISION = Decimal("0.01")


def to_decimal(value, field_name):
    """
    تبدیل مقدار به عدد اعشاری دقیق
    """

    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(
            "{} باید عدد معتبر باشد.".format(field_name)
        )

    if not result.is_finite():
        raise ValueError(
            "{} مقدار معتبر نیست.".format(field_name)
        )

    return result


def money_round(value):
    """
    گرد کردن مبلغ تا دو رقم اعشار
    """

    return value.quantize(
        MONEY_PRECISION,
        rounding=ROUND_HALF_UP
    )


def get_effective_price(product, customer_price=None):
    """
    تعیین قیمت قابل اعمال برای مشتری.

    اگر قیمت اختصاصی مشتری فعال باشد،
    همان قیمت انتخاب می‌شود.

    در غیر این صورت قیمت عمومی محصول اعمال می‌شود.

    ورودی product:
        {
            "default_price": 250000,
            ...
        }

    ورودی customer_price:
        {
            "price": 230000,
            "is_active": 1
        }
    """

    if (
        customer_price
        and int(customer_price.get("is_active", 0)) == 1
    ):
        price = to_decimal(
            customer_price.get("price", customer_price.get("unit_price")),
            "قیمت اختصاصی"
        )

        if price < 0:
            raise ValueError(
                "قیمت اختصاصی نمی‌تواند منفی باشد."
            )

        return {
            "price": price,
            "price_type": "customer",
            "message": "قیمت اختصاصی مشتری اعمال شد."
        }

    price = to_decimal(
        product.get("default_price", 0),
        "قیمت عمومی"
    )

    if price < 0:
        raise ValueError(
            "قیمت عمومی نمی‌تواند منفی باشد."
        )

    return {
        "price": price,
        "price_type": "general",
        "message": "قیمت عمومی محصول اعمال شد."
    }


def calculate_sale(
    net_weight_kg,
    unit_price,
    vat_rate=0,
    price_includes_vat=False
):
    """
    محاسبه مبلغ فروش مصالح.

    net_weight_kg:
        وزن خالص بر حسب کیلوگرم

    unit_price:
        قیمت هر تن

    vat_rate:
        نرخ مالیات به درصد، مثلاً 10

    price_includes_vat:
        اگر True باشد قیمت واحد شامل مالیات است.
        اگر False باشد مالیات به قیمت اضافه می‌شود.
    """

    weight = to_decimal(
        net_weight_kg,
        "وزن خالص"
    )

    price = to_decimal(
        unit_price,
        "قیمت واحد"
    )

    rate = to_decimal(
        vat_rate,
        "نرخ مالیات"
    )

    if weight <= 0:
        raise ValueError(
            "وزن خالص باید بیشتر از صفر باشد."
        )

    if price < 0:
        raise ValueError(
            "قیمت واحد نمی‌تواند منفی باشد."
        )

    if rate < 0 or rate > 100:
        raise ValueError(
            "نرخ مالیات باید بین صفر تا صد باشد."
        )

    # تبدیل کیلوگرم به تن
    quantity_ton = weight / Decimal("1000")

    # مبلغ بر اساس قیمت واحد
    gross_calculated = quantity_ton * price

    rate_factor = Decimal("1") + (
        rate / Decimal("100")
    )

    if price_includes_vat:

        # قیمت واحد شامل مالیات است
        total_amount = money_round(
            gross_calculated
        )

        amount_without_vat = money_round(
            total_amount / rate_factor
        )

        vat_amount = (
            total_amount - amount_without_vat
        )

    else:

        # قیمت واحد بدون مالیات است
        amount_without_vat = money_round(
            gross_calculated
        )

        vat_amount = money_round(
            amount_without_vat
            * rate
            / Decimal("100")
        )

        total_amount = (
            amount_without_vat + vat_amount
        )

    return {
        "net_weight_kg": float(weight),
        "quantity_ton": float(quantity_ton),
        "unit_price": float(price),
        "amount_without_vat": float(amount_without_vat),
        "vat_rate": float(rate),
        "vat_amount": float(vat_amount),
        "total_amount": float(total_amount),
        "price_includes_vat": bool(price_includes_vat)
    }


def calculate_customer_sale(
    product,
    customer_price,
    net_weight_kg,
    vat_rate,
    price_includes_vat=False
):
    """
    انتخاب خودکار قیمت مشتری و محاسبه فروش
    """

    selected = get_effective_price(
        product,
        customer_price
    )

    result = calculate_sale(
        net_weight_kg=net_weight_kg,
        unit_price=selected["price"],
        vat_rate=vat_rate,
        price_includes_vat=price_includes_vat
    )

    result["price_type"] = selected["price_type"]
    result["price_message"] = selected["message"]

    return result
