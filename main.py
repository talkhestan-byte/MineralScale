# -*- coding: utf-8 -*-
"""
MineralScale - Desktop application
Python 3.8 / PyQt5
"""
import sys
import os
import threading
import requests
import json
import re
import html as html_lib
from datetime import datetime

from PyQt5.QtCore import Qt, QDate, QThread, QTimer, pyqtSignal, QEvent, QUrl, QRegularExpression
from PyQt5.QtGui import QFont, QTextDocument, QRegularExpressionValidator
from PyQt5.QtPrintSupport import QPrinter, QPrintDialog, QPrintPreviewWidget
QWEBENGINE_IMPORT_ERROR = None
try:
    from PyQt5.QtWebEngineWidgets import QWebEngineView
except Exception as exc:
    QWebEngineView = None
    QWEBENGINE_IMPORT_ERROR = "{}: {}".format(type(exc).__name__, exc)
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QFormLayout, QLabel, QPushButton, QComboBox,
    QLineEdit, QTabWidget, QTableWidget, QTableWidgetItem,
    QMessageBox, QInputDialog, QGroupBox, QSpinBox, QDoubleSpinBox,
    QHeaderView, QDialog, QListWidget, QListWidgetItem,
    QTreeWidget, QTreeWidgetItem, QDateEdit, QFileDialog, QSplitter,
    QAbstractItemView, QMdiArea, QPlainTextEdit, QCheckBox, QCompleter,
    QTextBrowser, QSizePolicy, QScrollArea, QFrame
)

from modules.master_data import (
    init_master_data, add_customer, list_customers,
    add_driver, list_drivers, add_vehicle, list_vehicles,
    update_vehicle, deactivate_vehicle,
    add_product, list_products, update_product,
    set_customer_price, get_customer_price, update_customer
)
from modules.settings import init_settings, get_setting, set_setting
from modules.sales import build_sale_case, save_sale_case
from client.database import init_db, get_connection
from client.scale_reader import ScaleReader
from client.sync import run_sync_loop, get_server_url, is_sync_enabled


APP_TITLE = "MineralScale | فروش و مدیریت باسکول"


def configure_line_input(widget, pattern, max_length=80):
    """Apply a field-specific whitelist and a compact width for ten digits."""
    widget.setValidator(QRegularExpressionValidator(QRegularExpression(pattern), widget))
    widget.setMaxLength(max_length)
    widget.setFixedWidth(80)
    return widget


def company_logo_data():
    return "iVBORw0KGgoAAAANSUhEUgAAAJsAAAB1AQAAAABxVK7TAAABCGlDQ1BJQ0MgUHJvZmlsZQAAeJxjYGA8wQAELAYMDLl5JUVB7k4KEZFRCuwPGBiBEAwSk4sLGHADoKpv1yBqL+viUYcLcKakFicD6Q9ArFIEtBxopAiQLZIOYWuA2EkQtg2IXV5SUAJkB4DYRSFBzkB2CpCtkY7ETkJiJxcUgdT3ANk2uTmlyQh3M/Ck5oUGA2kOIJZhKGYIYnBncAL5H6IkfxEDg8VXBgbmCQixpJkMDNtbGRgkbiHEVBYwMPC3MDBsO48QQ4RJQWJRIliIBYiZ0tIYGD4tZ2DgjWRgEL7AwMAVDQsIHG5TALvNnSEfCNMZchhSgSKeDHkMyQx6QJYRgwGDIYMZAKbWPz9HbOBQAAABuUlEQVR42t2WPZLTQBCFvx4P6wmoWp0AJiT0AahCR/FRhhNwJWWkHEFUEWyozeytkZpAlvUzza4pR9Dhq/6b1/1aEqWwnw7DrmBvgTkZoLc8lyZ/X/3/AlWiTBYAdMvIF21LcKdtmbM3C0ULfLqMRoYrdA4ZD6xK7RlwIOvoVhHFDevq/liCiFU94TZ1gBpU0bV1VniwQG/0ibM8zZZIFlgbfdrTjP/6Ksod4ajKcmrfVdfaBzjLKznfJjne+8y9JZnbw19KsEKNpW15LAt94FTmlPRi7HzHUXR7GHsfF2D2m03+1T6H3tPLcyDhRjr7T2Qgj+Kaqw8MPJEyhz+Ja9oFBVqAh8IzTdXns998JK2pS5CQ2hJXHMWVTB01r4yjeXNwtTnN9ta5x2652JPnyfCs8vI9xxEM83fs0q0DBoDKzW048OM03zVMPTtwC0rSps/AVaYOhAZIh9nFAakFqL07fCb4UZva7LXbf1usqAdi5vG0JaTqTZbqEgz8KMGHLU8OEM5GzmZU9PKGqHasxDDq6P2S1CncXRZ7BUqizKktuyInlfXMrgC/isTij0UAdvmGP5Z0x1H9DfSX37CTbWFMAAAAAElFTkSuQmCC"


def standard_logo_data():
    logo_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "نشان سیاه سازمان ملی استاندارد.png")
    with open(logo_path, "rb") as logo_file:
        import base64
        return base64.b64encode(logo_file.read()).decode("ascii")


def get_validated_text(parent, title, label, pattern, max_length=80, initial=""):
    dialog = QInputDialog(parent)
    dialog.setInputMode(QInputDialog.TextInput)
    dialog.setWindowTitle(title)
    dialog.setLabelText(label)
    dialog.setTextValue(initial)
    field = dialog.findChild(QLineEdit)
    if field is not None:
        configure_line_input(field, pattern, max_length)
    accepted = dialog.exec_() == QDialog.Accepted
    return dialog.textValue(), accepted


class ScaleWorker(QThread):
    weight_changed = pyqtSignal(int)
    status_changed = pyqtSignal(str)

    def __init__(self, port="COM1", parent=None):
        super().__init__(parent)
        self.port = port
        self.reader = None
        self.running = True

    def run(self):
        try:
            self.reader = ScaleReader(port=self.port, baudrate=9600, timeout=1)
            self.reader.open()
            self.status_changed.emit("اتصال برقرار است؛ در انتظار دریافت وزن از باسکول...")
            while self.running:
                value = self.reader.read_weight()
                if value is not None:
                    self.weight_changed.emit(int(value))
        except Exception as exc:
            self.status_changed.emit("عدم اتصال باسکول: {}".format(exc))
        finally:
            if self.reader:
                self.reader.close()

    def stop(self):
        self.running = False
        self.wait(1500)


class PlateInput(QWidget):
    """Four-part Iranian vehicle plate editor: 18 | 34 | پ | 543."""
    def __init__(self, value="", parent=None):
        super().__init__(parent)
        self.setLayoutDirection(Qt.LeftToRight)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        self.left = QLineEdit()
        self.left.setMaxLength(2)
        self.left.setPlaceholderText("18")
        self.middle = QLineEdit()
        self.middle.setMaxLength(2)
        self.middle.setPlaceholderText("34")
        self.letter = QLineEdit()
        self.letter.setMaxLength(1)
        self.letter.setPlaceholderText("پ")
        self.right = QLineEdit()
        self.right.setMaxLength(3)
        self.right.setPlaceholderText("543")
        for field, width, pattern, max_length in (
            (self.left, 48, r"[0-9۰-۹]{0,2}", 2),
            (self.middle, 48, r"[0-9۰-۹]{0,2}", 2),
            (self.letter, 42, r"[\p{L}]{0,1}", 1),
            (self.right, 58, r"[0-9۰-۹]{0,3}", 3)
        ):
            field.setAlignment(Qt.AlignCenter)
            field.setMaximumWidth(width)
            field.setValidator(QRegularExpressionValidator(QRegularExpression(pattern), field))
            field.setMaxLength(max_length)
            layout.addWidget(field)
        self.setValue(value)

    def setValue(self, value):
        raw = str(value or "").strip()
        match = re.match(r"^\s*(\d{2})\s*(\d{2})\s*([^\d\s])\s*(\d{3})\s*$", raw)
        if match:
            parts = match.groups()
        else:
            digits = re.findall(r"\d+", raw)
            letters = re.findall(r"[^\d\s]+", raw)
            parts = (digits[0] if len(digits) > 0 else "",
                     digits[1] if len(digits) > 1 else "",
                     letters[0] if letters else "",
                     digits[2] if len(digits) > 2 else "")
        for field, part in zip((self.left, self.middle, self.letter, self.right), parts):
            field.setText(part)

    def text(self):
        parts = [self.left.text().strip(), self.middle.text().strip(),
                 self.letter.text().strip(), self.right.text().strip()]
        if not all(parts):
            return ""
        if not (parts[0].isdigit() and len(parts[0]) == 2 and
                parts[1].isdigit() and len(parts[1]) == 2 and
                len(parts[2]) == 1 and parts[3].isdigit() and len(parts[3]) == 3):
            return ""
        return "{} {}{}{}".format(parts[0], parts[1], parts[2], parts[3])


class MineralScaleWindow(QMainWindow):
    def __init__(self, workstation_role="scale"):
        super().__init__()
        self.workstation_role = workstation_role
        self.is_scale_station = self.workstation_role == "scale"
        init_db()
        init_master_data()
        init_settings()
        # فهرست مصالح روی رایانه حسابداری از سرور مرکزی دریافت می‌شود.
        if self.is_scale_station:
            self.ensure_default_products()

        role_title = "حسابداری" if not self.is_scale_station else "باسکول"
        self.setWindowTitle("{} | {}".format(APP_TITLE, role_title))
        # اندازه پنجره داخلی با پنجره والد هماهنگ است؛ از بزرگ‌شدن و بریده‌شدن محتوا جلوگیری می‌شود.
        self.setFixedSize(820, 500)

        self.current_weight = 0
        self.last_scale_weight_at = None
        self.first_weight = None
        self.second_weight = None
        self.first_time = None
        self.second_time = None
        self.report_rows = []
        self.report_index = -1

        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)

        self.invoice_tab = QWidget()
        self.tabs.addTab(self.invoice_tab, "صدور فاکتور و توزین")
        self.build_invoice_tab()

        self.customers_tab = QWidget()
        self.tabs.addTab(self.customers_tab, "مشتریان")
        self.build_master_tab(self.customers_tab, "customers")

        self.vehicles_tab = QWidget()
        self.tabs.addTab(self.vehicles_tab, "خودروها")
        self.build_master_tab(self.vehicles_tab, "vehicles")

        self.products_tab = QWidget()
        self.tabs.addTab(self.products_tab, "مصالح و کالاها")
        self.build_master_tab(self.products_tab, "products")

        self.reports_tab = QWidget()
        self.tabs.addTab(self.reports_tab, "سوابق فاکتورها")
        self.build_reports_tab()

        self.refresh_all()
        if self.is_scale_station:
            self.start_scale_connection()
        self.sync_thread = threading.Thread(target=run_sync_loop, daemon=True)
        self.sync_thread.start()
        self.master_refresh_timer = QTimer(self)
        self.master_refresh_timer.timeout.connect(self.refresh_master_views)
        self.master_refresh_timer.start(15000)

    def ensure_default_products(self):
        defaults = [
            "شن کوهی بادامی", "شن کوهی نخودی", "عدسی", "ماسه 05",
            "ماسه 06", "ماسه 08", "سنگ لاشه", "سنگ کلوخه (سایز قلوه سنگ)",
            "بیس", "ساب بیس", "بیس باطله", "ماسه معادل شسته شده"
        ]
        existing = {str(item.get("name", "")).strip() for item in list_products()}
        for name in defaults:
            if name not in existing:
                try:
                    add_product(name, default_price=0)
                except Exception:
                    pass

    def build_invoice_tab(self):
        root = QVBoxLayout(self.invoice_tab)
        root.setContentsMargins(7, 7, 7, 7)
        root.setSpacing(1)
        heading = QLabel("صدور فاکتور فروش مصالح")
        heading.setObjectName("pageTitle")
        root.addWidget(heading)

        # فرم در ناحیه پیمایش‌پذیر قرار می‌گیرد؛ نوار دکمه‌ها بیرون آن ثابت می‌ماند.
        scroll = QScrollArea(self.invoice_tab)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        form_content = QWidget()
        form_layout = QVBoxLayout(form_content)
        form_layout.setContentsMargins(2, 2, 2, 2)
        form_layout.setSpacing(2)
        scroll.setWidget(form_content)

        # اطلاعات اصلی در یک چیدمان فشرده و بدون پنجره انتخاب جداگانه
        top = QGridLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setHorizontalSpacing(0)
        top.setVerticalSpacing(0)
        self.customer_combo = QComboBox()
        self.vehicle_combo = QComboBox()
        self.product_combo = QComboBox()
        self.sale_type = QComboBox()
        self.sale_type.addItem("نقدی", "cash")
        self.sale_type.addItem("اعتباری", "credit")
        self.invoice_type = QComboBox()
        self.invoice_type.addItems(["عادی", "پیش‌فاکتور"])
        self.customer_combo.hide()

        self.customer_code_input = configure_line_input(QLineEdit(), r"[0-9۰-۹]{0,10}", 10)
        self.customer_code_input.setPlaceholderText("کد مشتری")
        self.customer_code_input.editingFinished.connect(self.lookup_customer_by_code)
        self.customer_code_input.installEventFilter(self)
        self.master_selection_label = QLabel("برای انتخاب مشتری، در کادر کد مشتری کلید فاصله را بزنید.")
        self.master_selection_label.setWordWrap(True)

        self.driver_name_input = configure_line_input(QLineEdit(), r"[\p{L}\p{M} .'-]{0,60}", 60)
        self.driver_name_input.setPlaceholderText("نام راننده")
        self.driver_phone_input = configure_line_input(QLineEdit(), r"[0-9۰-۹]{0,11}", 11)
        self.driver_phone_input.setPlaceholderText("تلفن راننده")
        for widget in (self.vehicle_combo, self.sale_type, self.invoice_type):
            widget.setMaximumWidth(110)

        top.addWidget(QLabel("کد مشتری:"), 0, 0)
        top.addWidget(self.customer_code_input, 0, 1)
        self.vehicle_combo.setPlaceholderText("انتخاب پلاک")
        top.addWidget(self.vehicle_combo, 0, 2, 1, 2)
        top.addWidget(QLabel("راننده:"), 1, 0)
        top.addWidget(self.driver_name_input, 1, 1)
        top.addWidget(QLabel("تلفن:"), 1, 2)
        top.addWidget(self.driver_phone_input, 1, 3)
        top.addWidget(QLabel("نوع فروش:"), 2, 0)
        top.addWidget(self.sale_type, 2, 1)
        top.addWidget(QLabel("نوع صدور:"), 2, 2)
        top.addWidget(self.invoice_type, 2, 3)
        top.addWidget(self.master_selection_label, 3, 0, 1, 4)
        self.region = configure_line_input(QLineEdit(), r"[\p{L}\p{M}\p{N} ،,./()_-]{0,80}", 80)
        self.region.setObjectName("destinationInput")
        self.region.setPlaceholderText("مقصد حمل")
        top.addWidget(QLabel("مقصد:"), 4, 0)
        self.region.setMinimumWidth(95)
        self.region.setMaximumWidth(16777215)
        self.region.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        top.addWidget(self.region, 4, 1, 1, 4)
        # مقصد تمام فضای باقی‌مانده ردیف را می‌گیرد.
        form_layout.addLayout(top)

        weigh_box = QGroupBox("توزین باسکول")
        weigh_layout = QGridLayout(weigh_box)
        weigh_layout.setContentsMargins(3, 2, 3, 2)
        weigh_layout.setHorizontalSpacing(0)
        weigh_layout.setVerticalSpacing(0)
        self.weight_display = QLabel("0")
        self.weight_display.setObjectName("weightDisplay")
        self.weight_display.setAlignment(Qt.AlignCenter)
        self.weight_display.setMinimumSize(105, 40)
        self.weight_display.setMaximumSize(135, 50)
        self.weight_display.setToolTip("عدد لحظه‌ای دریافت‌شده از باسکول")
        self.manual_tare = QSpinBox()
        self.manual_tare.setRange(0, 1000000)
        self.manual_tare.setSpecialValueText("")
        self.manual_tare.setSuffix("")
        self.manual_tare.setMaximumWidth(110)
        self.manual_tare.setButtonSymbols(QSpinBox.NoButtons)
        self.manual_tare.setToolTip("وزن خالی؛ از باسکول دریافت می‌شود و در صورت نیاز قابل اصلاح دستی است.")
        self.manual_tare.valueChanged.connect(self.update_totals)
        self.gross_weight_input = QSpinBox()
        self.gross_weight_input.setRange(0, 1000000)
        self.gross_weight_input.setSpecialValueText("")
        self.gross_weight_input.setSuffix("")
        self.gross_weight_input.setMaximumWidth(110)
        self.gross_weight_input.setReadOnly(True)
        self.gross_weight_input.setButtonSymbols(QSpinBox.NoButtons)
        self.gross_weight_input.setButtonSymbols(QSpinBox.NoButtons)
        self.gross_weight_input.setToolTip("وزن پر فقط از ورودی باسکول دریافت می‌شود و ورود دستی غیرفعال است.")
        self.gross_weight_input.valueChanged.connect(self.update_totals)
        self.reset_button = QPushButton("توزین جدید")
        self.reset_button.setMaximumWidth(110)
        self.reset_button.clicked.connect(self.reset_weighing)
        weigh_layout.addWidget(self.weight_display, 0, 0, 2, 1)
        weigh_layout.addWidget(QLabel("وزن خالی:"), 0, 1)
        weigh_layout.addWidget(self.manual_tare, 0, 2)
        weigh_layout.addWidget(QLabel("وزن پر:"), 1, 1)
        weigh_layout.addWidget(self.gross_weight_input, 1, 2)
        weigh_layout.addWidget(self.reset_button, 0, 3, 2, 1)
        form_layout.addWidget(weigh_box)

        goods_box = QGroupBox("مصالح و محاسبه مبلغ")
        goods = QGridLayout(goods_box)
        goods.setContentsMargins(3, 2, 3, 2)
        goods.setHorizontalSpacing(0)
        goods.setVerticalSpacing(0)
        self.unit_price = QDoubleSpinBox()
        self.unit_price.setMaximum(999999999999)
        self.unit_price.setSpecialValueText("")
        self.unit_price.setDecimals(0)
        self.unit_price.setSuffix("")
        self.unit_price.setReadOnly(True)
        self.unit_price.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self.vat_rate = QDoubleSpinBox()
        self.vat_rate.setRange(0, 100)
        self.vat_rate.setSpecialValueText("")
        self.vat_rate.setDecimals(2)
        self.vat_rate.setSuffix("")
        self.vat_rate.valueChanged.connect(self.update_totals)
        self.discount = QDoubleSpinBox()
        self.discount.setMaximum(999999999999)
        self.discount.setSpecialValueText("")
        self.discount.setDecimals(0)
        self.discount.setSuffix("")
        self.discount.valueChanged.connect(self.update_totals)
        self.freight = QDoubleSpinBox()
        self.freight.setMaximum(999999999999)
        self.freight.setSpecialValueText("")
        self.freight.setDecimals(0)
        self.freight.setSuffix("")
        self.freight.valueChanged.connect(self.update_totals)
        for numeric_input in (self.unit_price, self.vat_rate, self.discount, self.freight):
            numeric_input.setButtonSymbols(QSpinBox.NoButtons)
        self.freight_type = QComboBox()
        self.freight_type.addItems(["بدون حمل", "حمل با خودرو", "حمل با خریدار", "حمل با فروشنده"])
        self.gross_value = QLabel("—")
        self.tare_value = QLabel("—")
        self.net_value = QLabel("—")
        self.total_value = QLabel("0")
        self.total_value.setObjectName("totalAmount")
        for widget in (self.product_combo, self.unit_price, self.vat_rate,
                       self.freight_type, self.freight, self.discount):
            widget.setMaximumWidth(110)

        goods.addWidget(QLabel("مصالح:"), 0, 0)
        goods.addWidget(self.product_combo, 0, 1)
        goods.addWidget(QLabel("قیمت مصوب هر تن:"), 0, 2)
        goods.addWidget(self.unit_price, 0, 3)
        goods.addWidget(QLabel("وزن پر:"), 1, 0)
        goods.addWidget(self.gross_value, 1, 1)
        goods.addWidget(QLabel("وزن خالی:"), 1, 2)
        goods.addWidget(self.tare_value, 1, 3)
        goods.addWidget(QLabel("وزن خالص:"), 2, 0)
        goods.addWidget(self.net_value, 2, 1)
        goods.addWidget(QLabel("نوع حمل:"), 3, 0)
        goods.addWidget(self.freight_type, 3, 1)
        goods.addWidget(QLabel("مبلغ با ارزش افزوده:"), 3, 2)
        goods.addWidget(self.vat_rate, 3, 3)
        goods.addWidget(QLabel("کرایه:"), 4, 0)
        goods.addWidget(self.freight, 4, 1)
        goods.addWidget(QLabel("تخفیف:"), 4, 2)
        goods.addWidget(self.discount, 4, 3)
        goods.addWidget(QLabel("مبلغ کل:"), 5, 2)
        goods.addWidget(self.total_value, 5, 3)
        form_layout.addWidget(goods_box)
        form_layout.addStretch(1)
        root.addWidget(scroll, 1)

        actions = QGridLayout()
        actions.setContentsMargins(1, 3, 1, 1)
        actions.setHorizontalSpacing(3)
        actions.setVerticalSpacing(2)
        self.save_button = QPushButton("ثبت و ذخیره فاکتور")
        self.save_button.setObjectName("primaryButton")
        self.save_button.clicked.connect(self.save_invoice)
        self.print_button = QPushButton("چاپ آخرین فاکتور")
        self.print_button.setEnabled(False)
        self.print_button.clicked.connect(self.print_last_invoice)
        self.refresh_button = QPushButton("به‌روزرسانی اطلاعات")
        self.refresh_button.clicked.connect(self.refresh_all)
        self.print_template_button = QPushButton("طراحی و پیش‌نمایش برگه چاپ")
        self.print_template_button.clicked.connect(self.open_print_template_editor)
        self.previous_invoice_button = QPushButton("بارنامه قبلی ◀")
        self.next_invoice_button = QPushButton("▶ بارنامه بعدی")
        self.previous_invoice_button.clicked.connect(lambda: self.navigate_invoice(-1))
        self.next_invoice_button.clicked.connect(lambda: self.navigate_invoice(1))
        footer_buttons = (self.save_button, self.print_button, self.print_template_button,
                          self.refresh_button, self.previous_invoice_button, self.next_invoice_button)
        for index, button in enumerate(footer_buttons):
            button.setMinimumHeight(27)
            button.setMaximumHeight(30)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            actions.addWidget(button, index // 3, index % 3)
        root.addLayout(actions)
        self.customer_combo.currentIndexChanged.connect(self.product_changed)
        self.customer_combo.currentIndexChanged.connect(self.update_sale_type_for_customer)
        self.product_combo.currentIndexChanged.connect(self.product_changed)
        self.vehicle_combo.currentIndexChanged.connect(self.vehicle_changed)

    def eventFilter(self, watched, event):
        if watched is getattr(self, "customer_code_input", None):
            if event.type() == QEvent.KeyPress and event.key() == Qt.Key_Space:
                self.open_customer_picker()
                return True
        return super().eventFilter(watched, event)

    def open_customer_picker(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("انتخاب مشتری")
        dialog.setMinimumSize(620, 430)
        layout = QVBoxLayout(dialog)
        search = configure_line_input(QLineEdit(), r"[^\x00-\x1F<>]{0,100}", 100)
        search.setPlaceholderText("جستجو بر اساس کد، نام یا شماره تماس مشتری")
        layout.addWidget(search)
        table = QTableWidget()
        table.setColumnCount(4)
        table.setHorizontalHeaderLabels(["شناسه", "کد مشتری", "نام مشتری", "شماره تماس"])
        table.setColumnHidden(0, True)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setSelectionMode(QAbstractItemView.SingleSelection)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(table)
        customers = list_customers()

        def fill_customer_rows(query=""):
            query = query.strip().casefold()
            table.setRowCount(0)
            for customer in customers:
                values = [
                    str(customer.get("id", "")),
                    str(customer.get("code") or ""),
                    str(customer.get("name") or ""),
                    str(customer.get("phone") or "")
                ]
                if query and not any(query in value.casefold() for value in values):
                    continue
                row = table.rowCount()
                table.insertRow(row)
                for col, value in enumerate(values):
                    table.setItem(row, col, QTableWidgetItem(value))
                table.item(row, 0).setData(Qt.UserRole, customer)

        def choose_customer():
            row = table.currentRow()
            if row < 0:
                return
            customer = table.item(row, 0).data(Qt.UserRole)
            if not customer:
                return
            index = next((i for i in range(self.customer_combo.count())
                          if (self.customer_combo.itemData(i) or {}).get("id") == customer.get("id")), -1)
            if index >= 0:
                self.customer_combo.setCurrentIndex(index)
            self.customer_code_input.setText(str(customer.get("code") or ""))
            self.update_master_selection_label()
            self.product_changed()
            dialog.accept()

        search.textChanged.connect(fill_customer_rows)
        table.cellDoubleClicked.connect(lambda row, col: choose_customer())
        buttons = QHBoxLayout()
        select_button = QPushButton("انتخاب مشتری")
        select_button.setObjectName("primaryButton")
        select_button.clicked.connect(choose_customer)
        close_button = QPushButton("بازگشت")
        close_button.clicked.connect(dialog.reject)
        buttons.addWidget(select_button)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)
        fill_customer_rows()
        dialog.exec_()

    def lookup_customer_by_code(self):
        code = self.customer_code_input.text().strip()
        if not code:
            return
        customer = next((item for item in list_customers()
                         if str(item.get("code") or "").strip().casefold() == code.casefold()), None)
        if not customer:
            QMessageBox.warning(self, "کد مشتری", "مشتری با این کد پیدا نشد.")
            self.customer_combo.setCurrentIndex(-1)
            self.update_master_selection_label()
            return
        index = next((i for i in range(self.customer_combo.count())
                      if (self.customer_combo.itemData(i) or {}).get("id") == customer.get("id")), -1)
        if index >= 0:
            self.customer_combo.setCurrentIndex(index)
        self.update_master_selection_label()
        self.product_changed()

    def build_master_tab(self, tab, kind):
        layout = QVBoxLayout(tab)
        title_map = {
            "customers": "فهرست مشتریان",
            "drivers": "فهرست رانندگان",
            "vehicles": "فهرست خودروها",
            "products": "فهرست مصالح و کالاها"
        }
        title = QLabel(title_map[kind])
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        table = QTableWidget()
        if kind == "customers":
            table.setColumnCount(7)
            table.setHorizontalHeaderLabels([
                "شناسه", "نام مشتری", "تلفن", "کد مشتری",
                "سقف اعتبار (تومان)", "مصرف اعتبار (تومان)", "قیمت اختصاصی"
            ])
            table.setSelectionBehavior(QAbstractItemView.SelectRows)
            table.setSelectionMode(QAbstractItemView.SingleSelection)
        elif kind == "products":
            table.setColumnCount(4)
            table.setHorizontalHeaderLabels(["شناسه", "نام مصالح", "قیمت عمومی هر تن (تومان)", "مشخصات فنی"])
        elif kind == "vehicles":
            table.setColumnCount(6)
            table.setHorizontalHeaderLabels([
                "شناسه", "شماره پلاک", "نام راننده", "موبایل راننده",
                "وزن خالی (kg)", "نوع خودرو"
            ])
        else:
            table.setColumnCount(4)
            table.setHorizontalHeaderLabels(["شناسه", "عنوان / نام", "مشخصه", "نوع خودرو"])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(table)
        setattr(self, kind + "_table", table)
        buttons = QHBoxLayout()
        add_btn = QPushButton("افزودن مورد جدید")
        add_btn.clicked.connect(lambda checked=False, k=kind: self.add_master_item(k))
        buttons.addWidget(add_btn)

        if kind == "customers":
            credit_btn = QPushButton("تعریف / تغییر اعتبار مشتری")
            credit_btn.clicked.connect(self.open_customer_credit_editor)
            table.cellDoubleClicked.connect(lambda row, col: self.open_customer_credit_editor())
            buttons.addWidget(credit_btn)

        if kind == "products":
            edit_product_btn = QPushButton("ویرایش مصالح انتخاب‌شده")
            edit_product_btn.clicked.connect(self.edit_selected_product)
            table.cellDoubleClicked.connect(lambda row, col: self.edit_selected_product())
            buttons.addWidget(edit_product_btn)

        if kind == "vehicles":
            edit_btn = QPushButton("ویرایش خودروی انتخاب‌شده")
            edit_btn.clicked.connect(self.edit_selected_vehicle)
            delete_btn = QPushButton("حذف خودروی انتخاب‌شده")
            delete_btn.clicked.connect(self.delete_selected_vehicle)
            table.setSelectionBehavior(QTableWidget.SelectRows)
            table.setSelectionMode(QTableWidget.SingleSelection)
            table.cellDoubleClicked.connect(lambda row, col: self.edit_selected_vehicle())
            buttons.addWidget(edit_btn)
            buttons.addWidget(delete_btn)

        reload_btn = QPushButton("بازخوانی فهرست")
        reload_btn.clicked.connect(lambda checked=False, k=kind: self.refresh_master_table(k))
        buttons.addWidget(reload_btn)
        buttons.addStretch(1)
        layout.addLayout(buttons)

    def build_reports_tab(self):
        layout = QVBoxLayout(self.reports_tab)
        title = QLabel("مرکز گزارشات و سوابق باسکول")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        description = QLabel(
            "گزارش‌های توزین، فروش، مشتریان، خودروها و مصالح را از اطلاعات ثبت‌شده استخراج کنید."
        )
        layout.addWidget(description)
        actions = QHBoxLayout()
        open_btn = QPushButton("باز کردن درختواره گزارشات")
        open_btn.setObjectName("primaryButton")
        open_btn.clicked.connect(self.open_reports_window)
        refresh_btn = QPushButton("به‌روزرسانی سوابق")
        refresh_btn.clicked.connect(self.refresh_reports)
        actions.addWidget(open_btn)
        actions.addWidget(refresh_btn)
        actions.addStretch(1)
        layout.addLayout(actions)
        self.report_table = QTableWidget()
        self.report_table.setColumnCount(6)
        self.report_table.setHorizontalHeaderLabels(
            ["شماره حواله", "تاریخ ثبت", "مشتری", "خودرو", "وزن خالص (kg)", "مبلغ نهایی"]
        )
        self.report_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.report_table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(self.report_table)

    def start_scale_connection(self):
        if not self.is_scale_station:
            return
        ports = ScaleReader().list_ports()
        self.scale_port = ports[0]["device"] if ports else "COM1"
        self.toggle_scale()

    def toggle_scale(self):
        if not self.is_scale_station or (hasattr(self, "scale_worker") and self.scale_worker.isRunning()):
            return
        self.scale_worker = ScaleWorker(port=getattr(self, "scale_port", "COM1"))
        self.scale_worker.weight_changed.connect(self.set_live_weight)
        self.scale_worker.start()

    def set_live_weight(self, weight):
        self.current_weight = int(weight)
        self.last_scale_weight_at = datetime.now()
        self.weight_display.setText("{:,}".format(weight))
        if int(weight) > 0:
            if self.manual_tare.value() == 0:
                self.manual_tare.setValue(int(weight))
            else:
                self.gross_weight_input.setValue(int(weight))
                self.gross_weight_input.setReadOnly(True)
        self.update_totals()

    def reset_weighing(self):
        self.first_weight = None
        self.second_weight = None
        self.first_time = None
        self.second_time = None
        self.current_weight = 0
        self.manual_tare.setValue(0)
        self.gross_weight_input.setValue(0)
        self.gross_weight_input.setReadOnly(True)
        self.weight_display.setText("0")
        self.gross_value.setText("—")
        self.tare_value.setText("—")
        self.net_value.setText("—")
        self.update_totals()

    def weighing_values(self):
        tare = int(self.manual_tare.value())
        gross = int(self.gross_weight_input.value())
        if tare <= 0 or gross <= tare:
            return None
        return gross, tare, gross - tare

    def update_totals(self):
        values = self.weighing_values()
        net = values[2] if values else 0
        if values:
            self.gross_value.setText("{:,} kg".format(values[0]))
            self.tare_value.setText("{:,} kg".format(values[1]))
            self.net_value.setText("{:,} kg".format(values[2]))
        else:
            self.gross_value.setText("—")
            self.tare_value.setText("—")
            self.net_value.setText("—")
        base = (net / 1000.0) * self.unit_price.value()
        vat = base * self.vat_rate.value() / 100.0
        total = base + vat + self.freight.value() - self.discount.value()
        self.total_value.setText("{:,.0f}".format(max(0, total)))

    def selected_record(self, combo):
        return combo.currentData()

    def product_changed(self):
        product = self.selected_record(self.product_combo)
        customer = self.selected_record(self.customer_combo)
        if not product:
            self.unit_price.setValue(0)
            return

        customer_price = get_customer_price(customer["id"], product["id"]) if customer else None
        self.unit_price.blockSignals(True)
        if customer_price and int(customer_price.get("is_active", 0)) == 1:
            self.unit_price.setValue(float(customer_price.get("unit_price") or 0))
        else:
            self.unit_price.setValue(float(product.get("default_price") or 0))
        self.unit_price.blockSignals(False)
        self.update_totals()

    def edit_customer_price(self):
        customer = self.selected_record(self.customer_combo)
        product = self.selected_record(self.product_combo)
        if not customer or not product:
            QMessageBox.warning(self, "قیمت اختصاصی", "ابتدا مشتری و کالا را انتخاب کنید.")
            return

        current = get_customer_price(customer["id"], product["id"])
        default_value = float(current.get("unit_price") if current else self.unit_price.value())
        price, accepted = QInputDialog.getDouble(
            self, "قیمت اختصاصی مشتری",
            "قیمت هر تن برای {} - {} (تومان):".format(
                customer.get("name", ""), product.get("name", "")
            ),
            default_value, 0, 999999999999, 0
        )
        if not accepted:
            return

        custom_name, accepted = get_validated_text(
            self, "نام اختصاصی مصالح", "نام نمایشی اختصاصی (اختیاری):",
            r"[\p{L}\p{M}\p{N} ،,()./_-]{0,80}", 80,
            (current or {}).get("custom_product_name", "")
        )
        if not accepted:
            return

        try:
            set_customer_price(
                customer["id"], product["id"], price,
                is_active=True, custom_product_name=custom_name
            )
            self.product_changed()
            QMessageBox.information(
                self, "قیمت اختصاصی",
                "قیمت اختصاصی ذخیره شد و در همگام‌سازی بعدی به رایانه دیگر منتقل می‌شود."
            )
        except Exception as exc:
            QMessageBox.critical(self, "خطا در ذخیره قیمت", str(exc))

    def vehicle_changed(self):
        vehicle = self.selected_record(self.vehicle_combo)
        vehicle_id = (vehicle or {}).get("id")
        if vehicle and vehicle_id != getattr(self, "_last_vehicle_id", None):
            self._last_vehicle_id = vehicle_id
            saved_tare = int(float(vehicle.get("current_tare_weight") or 0))
            self.manual_tare.setValue(saved_tare)
            self.gross_weight_input.setValue(0)
            self.gross_weight_input.setReadOnly(True)
            self.driver_name_input.setText(str(vehicle.get("driver_name") or ""))
            self.driver_phone_input.setText(str(vehicle.get("driver_phone") or ""))
            self.tare_value.setText("{:,} kg".format(saved_tare) if saved_tare else "—")

    def save_invoice(self):
        customer = self.selected_record(self.customer_combo)
        driver = {"id": None, "name": self.driver_name_input.text().strip(), "phone": self.driver_phone_input.text().strip(), "national_id": ""}
        vehicle = self.selected_record(self.vehicle_combo)
        product = self.selected_record(self.product_combo)
        values = self.weighing_values()

        if not customer or not vehicle or not product or not driver["name"]:
            QMessageBox.warning(self, "اطلاعات ناقص", "مشتری، نام راننده، خودرو و مصالح را تکمیل کنید.")
            return
        if not re.fullmatch(r"[\d۰-۹]{11}", driver["phone"]):
            QMessageBox.warning(self, "اطلاعات راننده", "شماره تلفن باید دقیقاً ۱۱ رقم باشد.")
            self.driver_phone_input.setFocus()
            return
        tare = int(self.manual_tare.value())
        if tare <= 0:
            tare, ok = QInputDialog.getInt(self, "ورود وزن خالی", "وزن خالی خودرو (کیلوگرم):", 0, 1, 1000000, 100)
            if not ok: return
            self.manual_tare.setValue(tare)
        gross = int(self.gross_weight_input.value())
        if gross <= tare:
            QMessageBox.warning(
                self, "وزن پر دریافت نشده",
                "وزن پر فقط باید از ورودی باسکول دریافت شود. خودرو را روی باسکول قرار دهید و پس از نمایش وزن معتبر دوباره ثبت کنید."
            )
            return
        net = gross - tare
        if net <= 0:
            QMessageBox.warning(self, "وزن نامعتبر", "وزن پر باید بیشتر از وزن خالی باشد.")
            return
        self.first_weight, self.second_weight = gross, tare
        weighing = {
            "first_weight_kg": gross,
            "second_weight_kg": tare,
            "gross_weight_kg": gross,
            "tare_weight_kg": tare,
            "net_weight_kg": net,
            "first_weight_time": self.first_time,
            "second_weight_time": self.second_time or datetime.now().isoformat(timespec="seconds")
        }
        product_for_sale = dict(product)
        selected_unit_price = float(self.unit_price.value())
        if selected_unit_price <= 0:
            QMessageBox.warning(
                self, "قیمت مصالح تعریف نشده",
                "برای این مصالح ابتدا قیمت عمومی یا قیمت اختصاصی مشتری را در بخش مصالح ثبت کنید."
            )
            return
        product_for_sale["default_price"] = str(selected_unit_price)

        customer_price_record = get_customer_price(customer["id"], product["id"])
        customer_price_for_sale = None

        if customer_price_record and int(customer_price_record.get("is_active", 0)) == 1:
            customer_price_for_sale = {
                "price": customer_price_record.get("unit_price"),
                "is_active": 1
            }
            custom_name = str(customer_price_record.get("custom_product_name") or "").strip()
            if custom_name:
                product_for_sale["name"] = custom_name
        try:
            case_data = build_sale_case(
                weighing_result=weighing,
                customer=customer,
                driver=driver,
                vehicle=vehicle,
                product=product_for_sale,
                customer_price=customer_price_for_sale,
                vat_rate=self.vat_rate.value(),
                price_includes_vat=False,
                sale_type=self.sale_type.currentData(),
                description="کد مشتری: {} | نوع صدور: {} | حمل: {} | مقصد: {}".format(
                    customer.get("code", ""),
                    self.invoice_type.currentText(),
                    self.freight_type.currentText(),
                    self.region.text().strip()
                )
            )
            case_data["sale"]["freight_amount"] = self.freight.value()
            case_data["sale"]["discount_amount"] = self.discount.value()
            case_data["sale"]["total_amount"] = max(
                0,
                case_data["sale"]["total_amount"] + self.freight.value() - self.discount.value()
            )

            # کنترل سقف اعتبار فقط برای فروش اعتباری؛ تمام بارنامه‌های همین رایانه محاسبه می‌شوند.
            if case_data["sale"].get("sale_type") == "credit":
                credit_status = self.customer_credit_status(customer)
                limit_amount = float(credit_status["limit"])
                used_amount = float(credit_status["used"])
                invoice_amount = float(case_data["sale"].get("total_amount") or 0)
                projected_amount = used_amount + invoice_amount
                if projected_amount >= limit_amount:
                    remaining = max(0, limit_amount - used_amount)
                    message = (
                        "سقف اعتبار مشتری تکمیل می‌شود یا از آن عبور می‌کند.\n\n"
                        "مشتری: {name}\n"
                        "مصالح: {product}\n"
                        "مبلغ این بارنامه: {invoice:,.0f} تومان\n"
                        "اعتبار تعیین‌شده: {limit:,.0f} تومان\n"
                        "مصرف قبلی اعتبار: {used:,.0f} تومان\n"
                        "مانده قبل از این بارنامه: {remaining:,.0f} تومان\n"
                        "مصرف اعتبار پس از این بارنامه: {projected:,.0f} تومان\n\n"
                        "بارنامه صادر شود؟"
                    ).format(
                        name=customer.get("name", ""),
                        product=product_for_sale.get("name", ""),
                        invoice=invoice_amount, limit=limit_amount,
                        used=used_amount, remaining=remaining,
                        projected=projected_amount
                    )
                    answer = QMessageBox.warning(
                        self, "هشدار سقف اعتبار مشتری", message,
                        QMessageBox.Yes | QMessageBox.No, QMessageBox.No
                    )
                    if answer != QMessageBox.Yes:
                        return
                    case_data["credit_override"] = {
                        "approved": True,
                        "approved_at": datetime.now().isoformat(timespec="seconds"),
                        "limit_amount": limit_amount,
                        "used_before": used_amount,
                        "projected_used": projected_amount,
                        "approved_by": "اپراتور باسکول"
                    }

            result = save_sale_case(case_data)
            self.last_case_data = case_data
            self.print_button.setEnabled(True)
            QMessageBox.information(
                self, "ثبت فاکتور",
                "فاکتور با موفقیت در این رایانه ذخیره شد.\nشماره حواله: {}".format(result["case_number"])
            )
            self.reset_weighing()
            self.refresh_reports()
        except Exception as exc:
            QMessageBox.critical(self, "خطا در ثبت فاکتور", str(exc))

    def default_print_template(self):
        return """<!doctype html>
<html lang="fa" dir="rtl"><head><meta charset="utf-8"><!-- reference-layout-v4 --><style>
@page { size:A4 portrait; margin:3mm; }
* { box-sizing:border-box; }
html,body { margin:0; padding:0; direction:rtl; font-family:Tahoma,Arial,sans-serif; color:#111; }
body { font-size:7.1pt; }
.ticket-v3 { width:100%; height:94mm; padding:.6mm .8mm; margin:0 0 1.1mm; border:1px solid #222; overflow:hidden; page-break-inside:avoid; }
/* تمام جدول‌ها و مستطیل‌های مجاور فقط یک خط مشترک داشته باشند */
table { border-collapse:collapse !important; border-spacing:0 !important; table-layout:fixed; }
table td, table th { border-spacing:0 !important; }
.header { width:100%; height:22mm; direction:ltr; }
.header td { vertical-align:middle; border-bottom:1px solid #222; }
.header-title { width:62%; text-align:center; direction:rtl; }
.company-name { font-size:12pt; font-weight:bold; line-height:1.55; }
.document-title { font-size:10pt; font-weight:bold; }
.header-meta { width:34%; text-align:right; direction:rtl; font-size:7.1pt; line-height:1.8; padding-right:1mm; }
.info { width:100%; height:12mm; direction:ltr; }
.info td { border-bottom:1px solid #222; padding:.35mm .6mm; font-size:7pt; line-height:1.55; vertical-align:middle; direction:rtl; }
.info-left { width:12%; text-align:center; }
.info-left .standard-logo { display:block; width:auto; max-width:100%; height:auto; max-height:10.5mm; margin:0 auto; object-fit:contain; }
.info-center { width:56%; text-align:center; }
.info-right { width:32%; text-align:right; }
.goods { width:100%; direction:rtl; }
.goods th,.goods td { border:1px solid #222; text-align:center; padding:.5mm .25mm; }
.goods th { height:8mm; font-size:7.2pt; font-weight:bold; }
.goods td { height:9mm; font-size:7.2pt; }
.goods .item { width:32%; }
.goods .gross,.goods .tare,.goods .net { width:14%; }
.goods .unit,.goods .amount { width:13%; }
.under-table { width:100%; height:36mm; direction:ltr; }
.under-table td { vertical-align:top; }
.financial-area { width:28%; direction:rtl; }
.financial { width:100%; direction:rtl; }
.financial td { border:1px solid #222; height:7mm; padding:.35mm .55mm; font-size:7.1pt; vertical-align:middle; }
.financial .label { width:55%; text-align:right; }
.financial .value { width:45%; text-align:center; }
.notes-area { width:72%; direction:rtl; text-align:right; padding:.7mm 1.2mm 0 .8mm; font-size:7.1pt; line-height:1.8; }
.notes-area div { white-space:nowrap; }
.moisture { width:100%; text-align:right; direction:rtl; font-size:7.1pt; line-height:1.5; padding-right:1.2mm; }
.signature { width:100%; height:7mm; direction:ltr; }
.signature td { border-top:1px solid #222; text-align:center; vertical-align:middle; font-size:7pt; direction:rtl; }
</style></head><body>
<div class="ticket-v3">
<table class="header"><tr>
<td class="header-title"><div class="company-name">شرکت تعاونی معدنی زرین ماسه</div><div class="document-title">برگ توزین</div></td>
<td class="header-meta">شماره بارنامه: <b>{{case_number}}</b><br>تاریخ: <b>{{date_time}}</b><br>نوع فروش: <b>{{sale_type}}</b><br>تلفن شرکت: <b>{{company_phone}}</b></td>
</tr></table>
<table class="info"><tr>
<td class="info-left"><img class="standard-logo" src="data:image/png;base64,{{STANDARD_LOGO_DATA}}" alt="نشان سازمان ملی استاندارد"></td>
<td class="info-center">ساعت صدور: <b>{{issue_time}}</b>&nbsp;&nbsp; تلفن راننده: <b>{{driver_phone}}</b><br>نام راننده: <b>{{driver_name}}</b>&nbsp;&nbsp; مقصد: <b>{{destination}}</b></td>
<td class="info-right">تحویل گیرنده: <b>{{customer_name}}</b><br>شماره خودرو: <b>{{vehicle_plate}}</b></td>
</tr></table>
<table class="goods"><tr>{{PRODUCT_HEADERS}}</tr><tr>{{PRODUCT_VALUES}}</tr></table>
<table class="under-table"><tr><td class="financial-area"><table class="financial">{{FINANCIAL_ROWS}}</table></td>
<td class="notes-area"><div>مدول نرمی سیلیکا: ۲/۹۵</div><div>درصد فضای خالی غیر متراکم: ۲۵</div>
<div>استفاده از این سنگدانه برای ساخت بتن مسلح ممنوع نیست</div>
<div>استفاده از این سنگدانه برای ساخت بتن در معرض سایش ممنوع است</div>
<div>استفاده از این سنگدانه برای ساخت بتن روار یا با پاشیدن و آب‌شدگی در پی ممنوع نیست</div>
<div>نشانی: کیلومتر ۵۰ جاده همدان زرین&nbsp;&nbsp; کاربر: {{operator_name}}</div>
<div class="moisture">حداکثر درصد رطوبت مصالح: ۰/۵</div></td></tr></table>
<table class="signature"><tr><td>امضا خریدار: ........................</td><td>کاربر باسکول: {{operator_name}}</td></tr></table>
</div></body></html>"""

    def render_print_template(self, case_data, template):
        # نشان استاندارد در محل اختصاصی خود نگه داشته می‌شود؛ سایر تصاویر قالب دست‌نخورده می‌مانند.
        template = template.replace("{{STANDARD_LOGO_DATA}}", standard_logo_data())
        template = re.sub(r'\sstyle="[^"]*background(?:-image)?\s*:[^"]*"', "", template, flags=re.IGNORECASE | re.DOTALL)
        border_fix = """
/* یک قاب بیرونی؛ جدول‌های تو در تو قاب مستقل ندارند */
.ticket-v3 { border:1px solid #222 !important; padding:0 !important; overflow:hidden; }
.ticket-v3 > table { display:table !important; width:100% !important; border:0 !important; border-collapse:collapse !important; border-spacing:0 !important; margin:0 !important; outline:0 !important; }
.ticket-v3 table { border-collapse:collapse !important; border-spacing:0 !important; }
.ticket-v3 table:not(.goods):not(.financial) { border:0 !important; }
.ticket-v3 .header,.ticket-v3 .info,.ticket-v3 .goods,.ticket-v3 .under-table,.ticket-v3 .signature { border:0 !important; margin:0 !important; }
.ticket-v3 .header td,.ticket-v3 .info td { border-left:0 !important; border-right:0 !important; border-top:0 !important; border-bottom:1px solid #222 !important; }
.ticket-v3 .goods { border-top:0 !important; border-bottom:0 !important; }
.ticket-v3 .goods th,.ticket-v3 .goods td { border:1px solid #222 !important; }
.ticket-v3 .goods tr:first-child th { border-top:0 !important; }
.ticket-v3 .under-table > tbody > tr > td { border:0 !important; }
.ticket-v3 .financial { border:0 !important; }
.ticket-v3 .financial td { border:1px solid #222 !important; }
.ticket-v3 .signature td { border:0 !important; border-top:1px solid #222 !important; }
.ticket-v3 .info-left { display:table-cell !important; width:12% !important; text-align:center !important; }
.ticket-v3 .info-center { width:56% !important; }
.ticket-v3 .info-right { width:32% !important; }
.ticket-v3 .info-left img.standard-logo { display:block !important; width:auto !important; max-width:100% !important; max-height:10.5mm !important; height:auto !important; margin:0 auto !important; object-fit:contain !important; }
.ticket-v3 * { background-image:none !important; }
.ticket-v3 [style*="background-image"],.ticket-v3 [style*="background:"] { background-image:none !important; }
.ticket-v3 > table + table { margin-top:0 !important; }
"""
        template = re.sub(r"</style>", border_fix + "\n</style>", template, count=1, flags=re.IGNORECASE)
        customer = case_data.get("customer", {}) or {}
        driver = case_data.get("driver", {}) or {}
        vehicle = case_data.get("vehicle", {}) or {}
        product = case_data.get("product", {}) or {}
        weighing = case_data.get("weighing", {}) or {}
        sale = case_data.get("sale", {}) or {}
        description = str(sale.get("description", "") or "")
        destination = ""
        for part in description.split("|"):
            if "مقصد:" in part:
                destination = part.split("مقصد:", 1)[1].strip()

        def fa_digits(value):
            return str(value).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))

        def number(value):
            try:
                return fa_digits("{:,.0f}".format(float(value or 0)))
            except (TypeError, ValueError):
                return fa_digits(value or "۰")

        case_date = case_data.get("case_date") or case_data.get("created_at") or ""
        try:
            created = datetime.fromisoformat(str(case_date).replace("Z", "+00:00"))
            date_text, time_text = created.strftime("%Y/%m/%d"), created.strftime("%H:%M:%S")
        except (TypeError, ValueError):
            date_text, time_text = datetime.now().strftime("%Y/%m/%d"), datetime.now().strftime("%H:%M:%S")

        values = {
            "case_number": case_data.get("case_number", ""), "date_time": fa_digits(date_text),
            "issue_time": fa_digits(time_text), "company_phone": get_setting("company_phone", ""),
            "operator_name": get_setting("operator_name", "کاربر"),
            "customer_name": customer.get("name", ""), "vehicle_plate": vehicle.get("plate", ""),
            "sale_type": "نقدی" if sale.get("sale_type") == "cash" else "اعتباری",
            "driver_name": driver.get("name", ""), "driver_phone": driver.get("phone", ""),
            "destination": destination, "product_name": product.get("name", ""),
            "gross_weight": number(weighing.get("gross_weight_kg", 0)),
            "tare_weight": number(weighing.get("tare_weight_kg", 0)),
            "net_weight": number(weighing.get("net_weight_kg", 0)),
            "unit_price": number(sale.get("unit_price", 0)),
            "amount_without_vat": number(sale.get("amount_without_vat", 0)),
            "vat_amount": number(sale.get("vat_amount", 0)),
            "weighing_fee": number(sale.get("weighing_fee", 0)),
            "freight_amount": number(sale.get("freight_amount", 0)),
            "total_amount": number(sale.get("total_amount", 0)),
        }

        def cell(tag, css, value):
            return "<" + tag + ' class="' + css + '">' + html_lib.escape(str(value)) + "</" + tag + ">"

        header_first = "".join([
            cell("th","item","نام کالا"), cell("th","gross","وزن با بار"),
            cell("th","tare","وزن خالی"), cell("th","net","وزن خالص"),
            cell("th","unit",""), cell("th","amount","")
        ])
        values_first = "".join([
            cell("td","item",values["product_name"]), cell("td","gross",values["gross_weight"]),
            cell("td","tare",values["tare_weight"]), cell("td","net",values["net_weight"]),
            cell("td","unit",""), cell("td","amount","")
        ])
        header_paid = "".join([
            cell("th","item","نام کالا"), cell("th","gross","وزن با بار"),
            cell("th","tare","وزن خالی"), cell("th","net","وزن خالص"),
            cell("th","unit","فی هر تن"), cell("th","amount","مبلغ به ریال")
        ])
        values_paid = "".join([
            cell("td","item",values["product_name"]), cell("td","gross",values["gross_weight"]),
            cell("td","tare",values["tare_weight"]), cell("td","net",values["net_weight"]),
            cell("td","unit",values["unit_price"]), cell("td","amount",values["amount_without_vat"])
        ])
        blank_rows = "".join("<tr><td class='label'>&nbsp;</td><td class='value'>&nbsp;</td></tr>" for _ in range(5))
        financial_rows = "".join([
            "<tr><td class='label'>ارزش کالا:</td><td class='value'>" + values["amount_without_vat"] + "</td></tr>",
            "<tr><td class='label'>ارزش افزوده:</td><td class='value'>" + values["vat_amount"] + "</td></tr>",
            "<tr><td class='label'>هزینه توزین:</td><td class='value'>" + values["weighing_fee"] + "</td></tr>",
            "<tr><td class='label'>هزینه حمل:</td><td class='value'>" + values["freight_amount"] + "</td></tr>",
            "<tr><td class='label'>مبلغ کل:</td><td class='value'>" + values["total_amount"] + "</td></tr>",
        ])
        start = template.find('<div class="ticket-v3">')
        close_body = template.rfind("</body>")
        if start < 0 or close_body < start:
            return template
        prefix, suffix = template[:start], template[close_body:]
        marker = template.find("</div></body></html>", start)
        ticket_source = template[start:marker + len("</div>")]
        copies = []
        for index in range(3):
            block = ticket_source
            block = block.replace("{{PRODUCT_HEADERS}}", header_first if index == 0 else header_paid)
            block = block.replace("{{PRODUCT_VALUES}}", values_first if index == 0 else values_paid)
            block = block.replace("{{FINANCIAL_ROWS}}", blank_rows if index == 0 else financial_rows)
            for key, value in values.items():
                block = block.replace("{{" + key + "}}", html_lib.escape(str(value)))
            copies.append(block)
        return prefix + "".join(copies) + suffix

    def open_print_template_editor(self):
        """ویرایشگر دیداری قالب چاپ؛ ساختار و داده‌های متغیر قالب حفظ می‌شوند."""
        if QWebEngineView is None:
            QMessageBox.warning(
                self, "طراح دیداری قالب چاپ",
                "محیط طراحی دیداری بارگذاری نشد.\n\n"
                "خطای واقعی: {}\n"
                "مفسر پایتون: {}\n"
                "مسیر برنامه: {}\n\n"
                "اگر مفسر، runtime\\python.exe نیست، برنامه را از پوشه بسته پایه جدید اجرا کنید. "
                "اگر خطا مربوط به DLL یا Qt است، همین متن را برای پشتیبانی ارسال کنید.".format(
                    QWEBENGINE_IMPORT_ERROR or "ماژول QtWebEngine در دسترس نیست",
                    sys.executable,
                    os.path.dirname(os.path.abspath(__file__))
                )
            )
            return

        dialog = QDialog(self, Qt.Window)
        dialog.setWindowTitle("طراحی دیداری و پیش‌نمایش برگه چاپ")
        dialog.setMinimumSize(1000, 650)
        dialog.resize(1500, 950)
        layout = QVBoxLayout(dialog)

        help_label = QLabel(
            "روی هر بخش از برگه کلیک کنید تا انتخاب شود؛ سپس آن را با ماوس جابه‌جا کنید. "
            "برای تغییر اندازه، دستگیره گوشه پایینِ سمت چپ بخش انتخاب‌شده را بکشید. "
            "قالب اصلی و عبارت‌های متغیر بارنامه حفظ می‌شوند."
        )
        help_label.setWordWrap(True)
        layout.addWidget(help_label)

        template = get_setting("invoice_print_template", "") or self.default_print_template()
        if "reference-layout-v4" not in template:
            template = self.default_print_template()

        preview_data = getattr(self, "last_case_data", None) or {
            "case_number": "نمونه",
            "customer": {"name": "نام مشتری", "code": "1001"},
            "driver": {"name": "نام راننده", "phone": "09120000000"},
            "vehicle": {"plate": "18 34 پ543"},
            "product": {"name": "شن کوهی بادامی"},
            "weighing": {"gross_weight_kg": 25000, "tare_weight_kg": 8500, "net_weight_kg": 16500},
            "sale": {"sale_type": "cash", "quantity_ton": 16.5, "unit_price": 1200000,
                     "amount_without_vat": 19800000, "vat_amount": 0, "freight_amount": 0,
                     "discount_amount": 0, "total_amount": 19800000, "currency": "تومان",
                     "description": "نوع حمل: حمل با خودرو | مقصد: نمونه"}
        }

        splitter = QSplitter(Qt.Horizontal)
        preview_printer = QPrinter(QPrinter.HighResolution)
        preview_printer.setPaperSize(QPrinter.A4)
        preview_printer.setOrientation(QPrinter.Portrait)
        preview = QPrintPreviewWidget(preview_printer)
        preview.setZoomMode(QPrintPreviewWidget.FitInView)
        preview_document = QTextDocument(dialog)
        preview_document.setBaseUrl(QUrl.fromLocalFile(os.path.dirname(os.path.abspath(__file__)) + os.sep))
        preview.paintRequested.connect(lambda printer: preview_document.print_(printer))

        designer = QWebEngineView(dialog)
        designer.setMinimumWidth(480)
        splitter.addWidget(preview)
        splitter.addWidget(designer)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter, 1)

        selected_info = QLabel("عنصری انتخاب نشده است.")
        selected_info.setObjectName("selectedInfo")
        layout.addWidget(selected_info)

        text_tools = QHBoxLayout()
        add_text_button = QPushButton("افزودن متن ثابت")
        remove_text_button = QPushButton("حذف متن ثابت انتخاب‌شده")
        remove_element_button = QPushButton("حذف جزء انتخاب‌شده")
        text_tools.addWidget(add_text_button)
        text_tools.addWidget(remove_text_button)
        text_tools.addWidget(remove_element_button)
        text_tools.addStretch(1)
        layout.addLayout(text_tools)

        editor_shell = r"""<!doctype html>
<html lang="fa" dir="rtl"><head><meta charset="utf-8"><style>
html,body{margin:0;height:100%;font-family:Tahoma,Arial,sans-serif;background:#e8ebef}
#bar{padding:8px 12px;background:#fff;border-bottom:1px solid #c8cdd3;font-size:12px}
#stageWrap{height:calc(100% - 39px);overflow:auto;padding:18px;box-sizing:border-box}
#stage{display:block;width:210mm;height:297mm;margin:0 auto;border:0;background:#fff;box-shadow:0 2px 12px #0003}
</style></head><body>
<div id="bar">ویرایش متن: روی نوشته کلیک کنید و دکمه «ویرایش متن انتخاب‌شده» را بزنید. متن‌های ثابت قابل ویرایش و حذف هستند؛ داده‌های متغیر حفظ می‌شوند.</div>
<div id="stageWrap"><iframe id="stage"></iframe></div>
<script>
const frame=document.getElementById('stage');let activeText=null;
function setup(){
 const d=frame.contentDocument;if(!d||!d.body)return;
 const css=d.createElement('style');css.textContent='[data-ms-active="1"]{outline:2px solid #e58b19;background:#fff4d8;cursor:move}[data-ms-element-active="1"]{outline:2px dashed #1677c8!important;cursor:move!important}';d.head.appendChild(css);
 let activeElement=null,drag=null;
 function pathOf(el){
  const parts=[];let n=el;
  const root=d.querySelector('.ticket-v3');
  while(n&&n!==root&&n!==d.body&&n!==d.documentElement){
   let part=n.tagName.toLowerCase();
   if(n.parentElement){const same=Array.from(n.parentElement.children).filter(x=>x.tagName===n.tagName);if(same.length>1)part+=':nth-of-type('+(same.indexOf(n)+1)+')';}
   parts.unshift(part);n=n.parentElement;
  }
  return '.ticket-v3 > '+parts.join(' > ');
 }
 const walker=d.createTreeWalker(d.body,NodeFilter.SHOW_TEXT,{acceptNode(n){
  const p=n.parentElement;if(!n.nodeValue||!n.nodeValue.trim()||!p)return NodeFilter.FILTER_REJECT;
  if(p.closest('script,style,b,strong,[data-ms-static]'))return NodeFilter.FILTER_REJECT;
  return NodeFilter.FILTER_ACCEPT;
 }});
 const nodes=[];while(walker.nextNode())nodes.push(walker.currentNode);
 nodes.forEach((n,i)=>{const sp=d.createElement('span');sp.setAttribute('data-ms-static','1');sp.setAttribute('data-ms-id','s'+i);sp.setAttribute('data-ms-original',n.nodeValue);sp.textContent=n.nodeValue;n.parentNode.replaceChild(sp,n);});
 d.addEventListener('click',ev=>{
  const t=ev.target.closest('[data-ms-static="1"]');
  if(t){if(activeText)activeText.removeAttribute('data-ms-active');activeText=t;t.setAttribute('data-ms-active','1');}
  const block=ev.target.closest('td,th,tr,table,p,div');
  if(block&&!block.closest('head')&&block!==d.querySelector('.ticket-v3')){
   if(activeElement)activeElement.removeAttribute('data-ms-element-active');
   activeElement=block;activeElement.setAttribute('data-ms-element-active','1');
  }
 },true);
 d.addEventListener('pointerdown',ev=>{
  if(!activeElement||!activeElement.contains(ev.target))return;
  drag={x:ev.clientX,y:ev.clientY,dx:activeElement.__msDx||0,dy:activeElement.__msDy||0};
  activeElement.setPointerCapture&&activeElement.setPointerCapture(ev.pointerId);
 });
 d.addEventListener('pointermove',ev=>{
  if(!drag||!activeElement)return;
  const dx=drag.dx+ev.clientX-drag.x,dy=drag.dy+ev.clientY-drag.y;
  activeElement.__msDx=dx;activeElement.__msDy=dy;
  activeElement.style.transform='translate('+dx+'px,'+dy+'px)';
 });
 d.addEventListener('pointerup',()=>{drag=null;});
 window.__msEdit=function(v){if(!activeText)return 'ابتدا روی یک متن ثابت کلیک کنید.';activeText.textContent=String(v);return 'متن ویرایش شد.';};
 window.__msDelete=function(){if(!activeText)return 'ابتدا روی یک متن ثابت کلیک کنید.';activeText.textContent='';return 'متن حذف شد.';};
 window.__msAdd=function(v){const t=String(v||'').trim();if(!t)return 'متن خالی است.';const host=d.querySelector('.ticket-v3')||d.body;const p=d.createElement('div');p.className='__ms_added_text';const sp=d.createElement('span');sp.setAttribute('data-ms-static','1');sp.setAttribute('data-ms-new','1');sp.setAttribute('data-ms-original','');sp.textContent=t;p.appendChild(sp);host.appendChild(p);if(activeText)activeText.removeAttribute('data-ms-active');activeText=sp;sp.setAttribute('data-ms-active','1');return 'متن اضافه شد.';};
 window.__msDeleteElement=function(){if(!activeElement)return 'ابتدا یک جزء از برگه را انتخاب کنید.';activeElement.setAttribute('data-ms-deleted','1');activeElement.style.display='none';return 'جزء انتخاب‌شده برای حذف علامت‌گذاری شد.';};
 window.__msCollect=function(){
  const texts=Array.from(d.querySelectorAll('[data-ms-static="1"]')).map(e=>({id:e.getAttribute('data-ms-id'),original:e.getAttribute('data-ms-original')||'',text:e.textContent,isNew:e.getAttribute('data-ms-new')==='1'}));
  const elements=Array.from(d.querySelectorAll('[data-ms-moved="1"],[data-ms-deleted="1"]')).map(e=>({selector:pathOf(e),deleted:e.getAttribute('data-ms-deleted')==='1',dx:e.__msDx||0,dy:e.__msDy||0}));
  return JSON.stringify({texts,elements});
 };
}
frame.addEventListener('load',setup);
</script></body></html>"""
        designer.setHtml(editor_shell)
        designer.loadFinished.connect(
            lambda ok: designer.page().runJavaScript(
                "document.getElementById('stage').srcdoc = " + json.dumps(self.render_print_template(preview_data, template), ensure_ascii=False)
            ) if ok else None
        )

        extract_template_script = "window.__msCollect()"

        def apply_visual_changes(result):
            if not result:
                raise ValueError("ویرایشگر هنوز بارگذاری نشده است؛ چند لحظه صبر کنید و دوباره ذخیره کنید.")
            payload = json.loads(result)
            if not isinstance(payload, dict) or not isinstance(payload.get("texts"), list):
                raise ValueError("اطلاعات ویرایشگر دریافت نشد؛ ذخیره انجام نشد.")
            updated_template = template
            element_rules = []
            for item in payload.get("elements", []):
                selector = str(item.get("selector") or "").strip()
                if not selector.startswith(".ticket-v3 > ") or any(ch in selector for ch in "{};"):
                    continue
                if item.get("deleted"):
                    element_rules.append("{}{{display:none !important;}}".format(selector))
                else:
                    try:
                        dx, dy = float(item.get("dx") or 0), float(item.get("dy") or 0)
                    except (TypeError, ValueError):
                        continue
                    if dx or dy:
                        element_rules.append("{}{{transform:translate({:.1f}px,{:.1f}px) !important;}}".format(selector, dx, dy))
            if element_rules:
                rules = "\\n/* visual editor element positions */\\n" + "\\n".join(element_rules) + "\\n"
                if re.search(r"</style>", updated_template, re.IGNORECASE):
                    updated_template = re.sub(r"</style>", lambda m: rules + m.group(0), updated_template, count=1, flags=re.IGNORECASE)
            for item in payload.get("texts", []):
                original = str(item.get("original") or "")
                new_text = str(item.get("text") or "")
                if item.get("isNew"):
                    continue
                if original:
                    old = html_lib.escape(original).replace("\xa0", "&nbsp;")
                    new = html_lib.escape(new_text)
                    if old in updated_template:
                        updated_template = updated_template.replace(old, new, 1)
                    elif original in updated_template:
                        updated_template = updated_template.replace(original, new, 1)
                    else:
                        decoded = html_lib.unescape(original)
                        if decoded in updated_template:
                            updated_template = updated_template.replace(decoded, new, 1)
            additions = [str(x.get("text") or "") for x in payload.get("texts", []) if x.get("isNew") and str(x.get("text") or "").strip()]
            if additions:
                html_additions = "".join('<div class="__ms_added_text">{}</div>'.format(html_lib.escape(t)) for t in additions)
                updated_template = updated_template.replace("</div></body></html>", html_additions + "</div></body></html>", 1)
            return updated_template

        edit_text_button = QPushButton("ویرایش متن انتخاب‌شده")
        text_tools.insertWidget(1, edit_text_button)

        def add_fixed_text():
            value, accepted = QInputDialog.getText(dialog, "افزودن متن ثابت", "متن جدید:")
            if accepted and value.strip():
                designer.page().runJavaScript("window.__msAdd(" + json.dumps(value, ensure_ascii=False) + ")", lambda msg: selected_info.setText(str(msg or "")))

        def edit_fixed_text():
            def current_text(value):
                if value is None:
                    selected_info.setText("ابتدا روی متن ثابت کلیک کنید.")
                    return
                new_value, accepted = QInputDialog.getText(dialog, "ویرایش متن ثابت", "متن:", QLineEdit.Normal, str(value))
                if accepted:
                    designer.page().runJavaScript("window.__msEdit(" + json.dumps(new_value, ensure_ascii=False) + ")", lambda msg: selected_info.setText(str(msg or "")))
            designer.page().runJavaScript("(function(){const f=document.getElementById('stage');const d=f&&f.contentDocument;if(!d)return null;const e=Array.from(d.querySelectorAll('[data-ms-static]')).find(x=>x.getAttribute('data-ms-active')==='1');return e?e.textContent:null;})()", current_text)

        def remove_fixed_text():
            designer.page().runJavaScript("window.__msDelete()", lambda msg: selected_info.setText(str(msg or "")))

        add_text_button.clicked.connect(add_fixed_text)
        edit_text_button.clicked.connect(edit_fixed_text)
        remove_text_button.clicked.connect(remove_fixed_text)
        remove_element_button.clicked.connect(
            lambda: designer.page().runJavaScript("window.__msDeleteElement()", lambda msg: selected_info.setText(str(msg or "")))
        )

        def refresh_preview():
            def on_preview_html(result):
                try:
                    current_template = apply_visual_changes(result)
                    html = self.render_print_template(preview_data, current_template)
                    preview_document.setHtml(html)
                    preview.updatePreview()
                except Exception as exc:
                    selected_info.setText(str(exc))
            designer.page().runJavaScript(extract_template_script, on_preview_html)

        def save_template():
            def on_saved_html(result):
                try:
                    updated_template = apply_visual_changes(result)
                    if "reference-layout-v4" not in updated_template:
                        QMessageBox.warning(dialog, "ذخیره قالب", "قالب معتبر دریافت نشد؛ تغییری ذخیره نشد.")
                        return
                    set_setting("invoice_print_template", updated_template)
                    preview_document.setHtml(self.render_print_template(preview_data, updated_template))
                    preview.updatePreview()
                    QMessageBox.information(dialog, "قالب چاپ", "چیدمان دیداری ذخیره شد.")
                except Exception as exc:
                    QMessageBox.critical(dialog, "خطا", str(exc))
            designer.page().runJavaScript(extract_template_script, on_saved_html)
        buttons = QHBoxLayout()
        preview_button = QPushButton("به‌روزرسانی پیش‌نمایش")
        preview_button.clicked.connect(refresh_preview)
        save_button = QPushButton("ذخیره چیدمان")
        save_button.setObjectName("primaryButton")
        save_button.clicked.connect(save_template)
        close_button = QPushButton("بستن")
        close_button.clicked.connect(dialog.accept)
        buttons.addWidget(preview_button)
        buttons.addWidget(save_button)
        buttons.addStretch(1)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)

        refresh_preview()
        dialog.showMaximized()
        dialog.exec_()

    def print_last_invoice(self):
        case_data = getattr(self, "last_case_data", None)
        if not case_data:
            QMessageBox.information(self, "چاپ فاکتور", "ابتدا یک فاکتور ثبت کنید.")
            return
        template = get_setting("invoice_print_template", "") or self.default_print_template()
        if "reference-layout-v4" not in template:
            template = self.default_print_template()
        html = self.render_print_template(case_data, template)
        printer = QPrinter(QPrinter.HighResolution)
        printer.setPaperSize(QPrinter.A4)
        printer.setOrientation(QPrinter.Portrait)
        dialog = QPrintDialog(printer, self)
        if dialog.exec_() == QPrintDialog.Accepted:
            document = QTextDocument()
            document.setBaseUrl(QUrl.fromLocalFile(os.path.dirname(os.path.abspath(__file__)) + os.sep))
            document.setHtml(html)
            document.print_(printer)

    def refresh_all(self):
        self.load_combos()
        for kind in ("customers", "vehicles", "products"):
            self.refresh_master_table(kind)
        self.refresh_reports()

    def refresh_master_views(self):
        """به‌روزرسانی نمای اطلاعات پایه پس از همگام‌سازی پس‌زمینه."""
        self.load_combos()
        for kind in ("customers", "vehicles", "products"):
            self.refresh_master_table(kind)
        if self.tabs.currentWidget() == self.reports_tab:
            self.refresh_reports()

    def load_combos(self):
        datasets = [
            (self.customer_combo, list_customers()),
            (self.vehicle_combo, list_vehicles()),
            (self.product_combo, list_products())
        ]
        for combo, rows in datasets:
            old = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            for row in rows:
                label = row.get("name") or row.get("plate") or ""
                if row.get("plate"):
                    label = row["plate"]
                combo.addItem(label, row)
            combo.setCurrentIndex(0 if combo is self.product_combo and combo.count() else -1)
            if old:
                for index in range(combo.count()):
                    data = combo.itemData(index)
                    if data and data.get("id") == old.get("id"):
                        combo.setCurrentIndex(index)
                        break
            combo.blockSignals(False)
        customer_codes = sorted(set(
            str(item.get("code") or "").strip()
            for item in list_customers() if str(item.get("code") or "").strip()
        ))
        self.customer_code_completer = QCompleter(customer_codes, self)
        self.customer_code_completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.customer_code_input.setCompleter(self.customer_code_completer)
        self.customer_code_completer.activated[str].connect(
            lambda code: (self.customer_code_input.setText(code), self.lookup_customer_by_code())
        )
        self.product_changed()
        self.vehicle_changed()
        self.update_sale_type_for_customer()
        self.update_master_selection_label()

    def update_sale_type_for_customer(self):
        customer = self.selected_record(self.customer_combo) or {}
        has_credit = float(customer.get("credit_limit") or 0) > 0
        self.sale_type.blockSignals(True)
        self.sale_type.clear()
        self.sale_type.addItem("اعتباری" if has_credit else "نقدی", "credit" if has_credit else "cash")
        self.sale_type.setCurrentIndex(0)
        self.sale_type.blockSignals(False)

    def update_master_selection_label(self):
        customer = self.selected_record(self.customer_combo)
        vehicle = self.selected_record(self.vehicle_combo)
        self.master_selection_label.setText("مشتری: {}".format(
            (customer or {}).get("name", "انتخاب نشده")))
        self.customer_code_input.setText(str((customer or {}).get("code") or ""))


    def customer_credit_status(self, customer):
        """محاسبه اعتبار مصرف‌شده از بارنامه‌های اعتباری ذخیره‌شده روی همین رایانه."""
        customer_id = str((customer or {}).get("id") or "")
        limit_amount = float((customer or {}).get("credit_limit") or 0)
        used_amount = 0.0
        connection = get_connection()
        try:
                rows = connection.execute(
                "SELECT case_uuid, payload_json FROM local_cases"
            ).fetchall()
        finally:
            connection.close()
        cases = []
        if is_sync_enabled():
            try:
                response = requests.get(get_server_url() + "/api/cases?limit=500", timeout=1)
                response.raise_for_status()
                remote = response.json().get("cases", [])
                cases.extend(remote)
            except Exception:
                pass
        known = set()
        for row in rows:
            cases.append(dict(row))
        for row in cases:
            identity = row.get("case_uuid")
            if identity and identity in known:
                continue
            if identity:
                known.add(identity)
            try:
                payload = row.get("payload") or json.loads(row.get("payload_json") or "{}")
                sale = payload.get("sale") or {}
                case_customer = payload.get("customer") or {}
                matches_customer = (
                    str(case_customer.get("id") or "") == customer_id
                    or str(case_customer.get("code") or "") == str((customer or {}).get("code") or "")
                )
                if matches_customer and sale.get("sale_type") == "credit":
                    used_amount += float(sale.get("total_amount") or 0)
            except (TypeError, ValueError, json.JSONDecodeError):
                continue
        return {
            "limit": limit_amount,
            "used": used_amount,
            "remaining": max(0.0, limit_amount - used_amount)
        }

    def open_customer_credit_editor(self):
        table = self.customers_table
        row = table.currentRow()
        if row < 0 or not table.item(row, 0):
            QMessageBox.information(
                self, "اعتبار مشتری",
                "ابتدا مشتری موردنظر را از فهرست انتخاب کنید."
            )
            return
        customer_id = int(table.item(row, 0).text())
        customer = next(
            (item for item in list_customers() if int(item.get("id", 0)) == customer_id),
            None
        )
        if not customer:
            QMessageBox.warning(self, "اعتبار مشتری", "اطلاعات مشتری پیدا نشد.")
            return

        status = self.customer_credit_status(customer)
        dialog = QDialog(self)
        dialog.setWindowTitle("تعریف اعتبار مشتری")
        dialog.setModal(True)
        dialog.resize(430, 250)
        form = QFormLayout(dialog)
        form.setHorizontalSpacing(3)
        form.setVerticalSpacing(4)
        form.addRow(QLabel("مشتری: {}".format(customer.get("name", ""))))
        limit_input = QDoubleSpinBox()
        limit_input.setRange(0, 999999999999999)
        limit_input.setDecimals(0)
        limit_input.setSingleStep(1000000)
        limit_input.setSuffix("")
        limit_input.setValue(status["limit"])
        form.addRow("سقف اعتبار:", limit_input)
        form.addRow("مصرف‌شده از بارنامه‌های اعتباری:",
                    QLabel("{:,.0f} تومان".format(status["used"])))
        form.addRow("مانده اعتبار فعلی:",
                    QLabel("{:,.0f} تومان".format(status["remaining"])))
        note = QLabel(
            "مصرف اعتبار از مجموع بارنامه‌های اعتباری ثبت‌شده محاسبه می‌شود. "
            "تغییر سقف، سوابق قبلی را حذف نمی‌کند."
        )
        note.setWordWrap(True)
        form.addRow(note)
        buttons = QHBoxLayout()
        save_btn = QPushButton("ذخیره اعتبار")
        cancel_btn = QPushButton("انصراف")
        save_btn.clicked.connect(dialog.accept)
        cancel_btn.clicked.connect(dialog.reject)
        buttons.addWidget(save_btn)
        buttons.addWidget(cancel_btn)
        form.addRow(buttons)

        if dialog.exec_() != QDialog.Accepted:
            return
        try:
            update_customer(customer_id, credit_limit=str(int(limit_input.value())))
            self.refresh_master_table("customers")
            QMessageBox.information(
                self, "اعتبار مشتری",
                "سقف اعتبار مشتری ذخیره شد."
            )
        except Exception as exc:
            QMessageBox.critical(self, "خطا در ثبت اعتبار", str(exc))

    def edit_selected_product(self):
        table = self.products_table
        row = table.currentRow()
        if row < 0 or not table.item(row, 0):
            QMessageBox.information(self, "ویرایش مصالح", "ابتدا یک مصالح را انتخاب کنید.")
            return
        product_id = int(table.item(row, 0).text())
        product = next((item for item in list_products()
                        if int(item.get("id", 0)) == product_id), None)
        if product:
            self.open_product_editor(product)

    def open_product_editor(self, product=None):
        dialog = QDialog(self)
        dialog.setWindowTitle("ویرایش مصالح" if product else "ثبت مصالح جدید")
        dialog.setModal(True)
        dialog.resize(520, 360)
        form = QFormLayout(dialog)
        form.setHorizontalSpacing(3)
        form.setVerticalSpacing(4)
        name_input = configure_line_input(
            QLineEdit((product or {}).get("name", "")),
            r"[\p{L}\p{M}\p{N} ،,()./_-]{0,80}", 80
        )
        price_input = QDoubleSpinBox()
        price_input.setRange(0, 999999999999)
        price_input.setDecimals(0)
        price_input.setSuffix("")
        price_input.setValue(float((product or {}).get("default_price") or 0))
        technical_input = QPlainTextEdit()
        technical_input.setPlainText((product or {}).get("technical_details", ""))
        technical_input.setPlaceholderText("مشخصات فنی مصالح؛ هر ویژگی را در یک خط وارد کنید.")
        form.addRow("نام مصالح:", name_input)
        form.addRow("قیمت عمومی هر تن:", price_input)
        form.addRow("مشخصات فنی:", technical_input)
        buttons = QHBoxLayout()
        save_btn = QPushButton("ذخیره")
        cancel_btn = QPushButton("انصراف")
        save_btn.clicked.connect(dialog.accept)
        cancel_btn.clicked.connect(dialog.reject)
        buttons.addWidget(save_btn)
        buttons.addWidget(cancel_btn)
        form.addRow(buttons)
        if dialog.exec_() != QDialog.Accepted:
            return
        if not name_input.text().strip() or not re.fullmatch(r"[\w\s،,()./_-]+", name_input.text().strip(), re.UNICODE):
            QMessageBox.warning(self, "اطلاعات نامعتبر", "نام مصالح را با حروف و اعداد معتبر وارد کنید.")
            name_input.setFocus()
            return
        try:
            if product:
                update_product(int(product["id"]), name_input.text().strip(),
                               price_input.value(), technical_input.toPlainText())
            else:
                add_product(name_input.text().strip(),
                            technical_details=technical_input.toPlainText(),
                            default_price=price_input.value())
            self.refresh_all()
        except Exception as exc:
            QMessageBox.critical(self, "خطا در ذخیره مصالح", str(exc))

    def edit_customer_prices_for_selected_customer(self, customer_id=None):
        customer = None
        if customer_id is not None:
            customer = next((item for item in list_customers()
                             if int(item.get("id", 0)) == int(customer_id)), None)
        if not customer:
            customer = self.selected_record(self.customer_combo)
        if not customer and hasattr(self, "customers_table"):
            row = self.customers_table.currentRow()
            if row >= 0 and self.customers_table.item(row, 0):
                customer_id = int(self.customers_table.item(row, 0).text())
                customer = next((item for item in list_customers()
                                 if int(item.get("id", 0)) == customer_id), None)
        if not customer:
            QMessageBox.information(self, "قیمت اختصاصی", "ابتدا مشتری را با کد مشتری یا از فهرست انتخاب کنید.")
            return
        products = list_products()
        dialog = QDialog(self)
        dialog.setWindowTitle("قیمت‌های اختصاصی - {}".format(customer.get("name", "")))
        dialog.resize(760, 520)
        layout = QVBoxLayout(dialog)
        table = QTableWidget()
        table.setColumnCount(3)
        table.setHorizontalHeaderLabels(["مصالح", "استفاده از قیمت اختصاصی", "قیمت اختصاصی هر تن (تومان)"])
        table.setRowCount(len(products))
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        controls = []
        for row, product in enumerate(products):
            table.setItem(row, 0, QTableWidgetItem(product.get("name", "")))
            current = get_customer_price(customer["id"], product["id"])
            enabled = QCheckBox()
            enabled.setChecked(bool(current and int(current.get("is_active", 0)) == 1))
            price = QDoubleSpinBox()
            price.setRange(0, 999999999999)
            price.setDecimals(0)
            price.setValue(float((current or {}).get("unit_price") or product.get("default_price") or 0))
            table.setCellWidget(row, 1, enabled)
            table.setCellWidget(row, 2, price)
            controls.append((product, enabled, price, current))
        layout.addWidget(table)
        buttons = QHBoxLayout()
        save_btn = QPushButton("ذخیره قیمت‌ها")
        cancel_btn = QPushButton("انصراف")
        def save_prices():
            try:
                for product, enabled, price, current in controls:
                    set_customer_price(
                        customer["id"], product["id"], price.value(),
                        is_active=enabled.isChecked(),
                        custom_product_name=(current or {}).get("custom_product_name", "")
                    )
                dialog.accept()
            except Exception as exc:
                QMessageBox.critical(dialog, "خطا در ذخیره قیمت", str(exc))
        save_btn.clicked.connect(save_prices)
        cancel_btn.clicked.connect(dialog.reject)
        buttons.addWidget(save_btn)
        buttons.addWidget(cancel_btn)
        layout.addLayout(buttons)
        if dialog.exec_() == QDialog.Accepted:
            self.product_changed()
            self.refresh_master_table("customers")

    def refresh_master_table(self, kind):
        loaders = {
            "customers": list_customers,
            "vehicles": list_vehicles,
            "products": list_products
        }
        rows = loaders[kind]()
        table = getattr(self, kind + "_table")
        table.setRowCount(len(rows))
        for r, item in enumerate(rows):
            if kind == "customers":
                status = self.customer_credit_status(item)
                values = [
                    item.get("id"), item.get("name"), item.get("phone"), item.get("code"),
                    int(float(item.get("credit_limit") or 0)),
                    int(status["used"])
                ]
            elif kind == "vehicles":
                values = [
                    item.get("id"), item.get("plate"), item.get("driver_name"),
                    item.get("driver_phone"), item.get("current_tare_weight"), item.get("description")
                ]
            elif kind == "products":
                values = [item.get("id"), item.get("name"),
                          int(float(item.get("default_price") or 0)),
                          item.get("technical_details", "")]
            else:
                values = [item.get("id"), item.get("plate"), item.get("current_tare_weight"), item.get("description")]
            for c, value in enumerate(values):
                table.setItem(r, c, QTableWidgetItem(str(value or "")))
            if kind == "customers":
                private_toggle = QCheckBox()
                private_toggle.setChecked(self.customer_has_private_prices(item.get("id")))
                private_toggle.clicked.connect(
                    lambda checked, cid=item.get("id"): self.toggle_customer_private_prices(cid, checked)
                )
                table.setCellWidget(r, 6, private_toggle)

    def customer_has_private_prices(self, customer_id):
        connection = get_connection()
        try:
            row = connection.execute(
                "SELECT 1 FROM customer_prices WHERE customer_id=? AND is_active=1 LIMIT 1",
                (customer_id,)
            ).fetchone()
            return bool(row)
        finally:
            connection.close()

    def toggle_customer_private_prices(self, customer_id, enabled):
        if enabled:
            self.edit_customer_prices_for_selected_customer(customer_id)
            self.refresh_master_table("customers")
            return
        connection = get_connection()
        try:
            connection.execute(
                "UPDATE customer_prices SET is_active=0 WHERE customer_id=?",
                (customer_id,)
            )
            connection.commit()
        finally:
            connection.close()
        self.refresh_master_table("customers")
        self.product_changed()

    def add_master_item(self, kind):
        try:
            if kind == "customers":
                code, ok = get_validated_text(
                    self, "کد مشتری", "کد مشتری (حداکثر ۱۰ رقم):",
                    r"[0-9۰-۹]{0,10}", 10
                )
                if not ok or not code.strip():
                    return
                name, ok = get_validated_text(
                    self, "مشتری جدید", "نام مشتری:",
                    r"[\p{L}\p{M} .'-]{0,60}", 60
                )
                if not ok or not name.strip():
                    return
                phone, ok = get_validated_text(
                    self, "اطلاعات مشتری", "شماره تماس (۱۱ رقم):",
                    r"[0-9۰-۹]{0,11}", 11
                )
                if not ok:
                    return
                if phone and not re.fullmatch(r"[0-9۰-۹]{11}", phone):
                    QMessageBox.warning(self, "شماره تماس", "شماره تماس باید دقیقاً ۱۱ رقم باشد.")
                    return
                add_customer(name.strip(), phone=phone.strip(), code=code.strip())
            elif kind == "vehicles":
                self.open_vehicle_editor()
                return
            elif kind == "products":
                self.open_product_editor()
                return
            self.refresh_all()
        except Exception as exc:
            QMessageBox.critical(self, "خطا", str(exc))

    def selected_vehicle_record(self):
        table = self.vehicles_table
        row = table.currentRow()
        if row < 0:
            QMessageBox.information(self, "انتخاب خودرو", "ابتدا یک خودرو از فهرست انتخاب کنید.")
            return None
        id_item = table.item(row, 0)
        if not id_item:
            return None
        vehicle_id = int(id_item.text())
        return next((v for v in list_vehicles() if int(v.get("id", 0)) == vehicle_id), None)

    def open_vehicle_editor(self, vehicle=None):
        dialog = QDialog(self)
        dialog.setWindowTitle("ویرایش خودرو" if vehicle else "ثبت خودروی جدید")
        dialog.setModal(True)
        dialog.resize(520, 390)
        form = QFormLayout(dialog)
        form.setHorizontalSpacing(3)
        form.setVerticalSpacing(4)

        plate_input = PlateInput((vehicle or {}).get("plate", ""))
        tare_input = QSpinBox()
        tare_input.setRange(0, 1000000)
        tare_input.setSingleStep(100)
        tare_input.setSuffix(" کیلوگرم")
        # خودروی جدید ابتدا وزن صفر دارد تا وزن واقعی باسکول خوانده شود؛
        # در ویرایش، وزن ذخیره‌شده بدون تغییر بارگذاری می‌شود.
        saved_tare = int(float((vehicle or {}).get("current_tare_weight") or 0))
        tare_input.setValue(saved_tare)
        type_input = QComboBox()
        type_input.addItems([
            "تریلی", "کامیون تک محور", "کامیون جفت محور",
            "خاور", "نیسان", "تراکتور با کشنده", "تراکتور"
        ])
        old_type = str((vehicle or {}).get("description", ""))
        if old_type:
            index = type_input.findText(old_type)
            if index < 0:
                type_input.addItem(old_type)
                index = type_input.count() - 1
            type_input.setCurrentIndex(index)

        driver_name_input = configure_line_input(
            QLineEdit(str((vehicle or {}).get("driver_name") or "")),
            r"[\p{L}\p{M} .'-]{0,60}", 60
        )
        driver_name_input.setPlaceholderText("نام راننده")
        driver_phone_input = configure_line_input(
            QLineEdit(str((vehicle or {}).get("driver_phone") or "")),
            r"[0-9۰-۹]{0,11}", 11
        )
        driver_phone_input.setPlaceholderText("شماره موبایل راننده")
        scale_hint = QLabel(
            "وزن خالی از باسکول به‌صورت خودکار خوانده می‌شود؛ "
            "در صورت نیاز می‌توانید آن را دستی تغییر دهید."
            if not vehicle else
            "اگر وزن معتبر روی باسکول باشد، در این فرم نمایش داده می‌شود؛ "
            "در غیر این صورت وزن ذخیره‌شده باقی می‌ماند و قابل ویرایش دستی است."
        )
        scale_hint.setWordWrap(True)
        form.addRow("شماره پلاک:", plate_input)
        form.addRow("نام راننده:", driver_name_input)
        form.addRow("شماره موبایل:", driver_phone_input)
        form.addRow("وزن خالی:", tare_input)
        form.addRow("", scale_hint)

        # فقط برای خودروی جدید، اولین وزن معتبر باسکول به‌صورت خودکار
        # در فیلد قرار می‌گیرد. پس از آن مقدار دیگر خودکار بازنویسی نمی‌شود.
        auto_tare_state = {"captured": False, "manual": False, "setting": False}
        def mark_tare_manual(value):
            if not auto_tare_state["setting"]:
                auto_tare_state["manual"] = True
        tare_input.valueChanged.connect(mark_tare_manual)

        tare_timer = QTimer(dialog)
        def read_initial_vehicle_tare():
            if auto_tare_state["captured"] or auto_tare_state["manual"]:
                tare_timer.stop()
                return
            stamp = getattr(self, "last_scale_weight_at", None)
            age = (datetime.now() - stamp).total_seconds() if stamp else 999
            live_weight = int(getattr(self, "current_weight", 0) or 0)
            if self.is_scale_station and live_weight > 0 and age <= 3:
                auto_tare_state["setting"] = True
                tare_input.setValue(live_weight)
                auto_tare_state["setting"] = False
                auto_tare_state["captured"] = True
                tare_timer.stop()
                scale_hint.setText(
                    "وزن خالی {:,} کیلوگرم از باسکول خوانده شد؛ "
                    "برای اصلاح، مقدار را دستی تغییر دهید.".format(live_weight)
                )
        if self.is_scale_station:
            tare_timer.timeout.connect(read_initial_vehicle_tare)
            tare_timer.start(250)
            read_initial_vehicle_tare()
        elif not vehicle:
            scale_hint.setText("وزن خالی را وارد کنید؛ در صورت وجود وزن معتبر روی باسکول، مقدار به‌صورت خودکار دریافت می‌شود.")

        buttons = QHBoxLayout()
        save_btn = QPushButton("ذخیره")
        cancel_btn = QPushButton("انصراف")
        save_btn.clicked.connect(dialog.accept)
        cancel_btn.clicked.connect(dialog.reject)
        buttons.addWidget(save_btn)
        buttons.addWidget(cancel_btn)
        form.addRow(buttons)

        dialog_result = dialog.exec_()
        tare_timer.stop()
        if dialog_result != QDialog.Accepted:
            return
        plate = plate_input.text()
        if not plate:
            QMessageBox.warning(self, "پلاک نامعتبر", "هر چهار قسمت پلاک را کامل کنید؛ نمونه: 18 34پ543")
            return
        if driver_name_input.text().strip() and not re.fullmatch(r"[\w\s.'’-]+", driver_name_input.text().strip(), re.UNICODE):
            QMessageBox.warning(self, "نام راننده", "نام راننده فقط می‌تواند شامل حروف و فاصله باشد.")
            driver_name_input.setFocus()
            return
        if driver_phone_input.text().strip() and not re.fullmatch(r"[0-9۰-۹]{11}", driver_phone_input.text().strip()):
            QMessageBox.warning(self, "شماره موبایل", "شماره موبایل باید دقیقاً ۱۱ رقم باشد.")
            driver_phone_input.setFocus()
            return
        if tare_input.value() <= 0:
            manual_value, accepted = QInputDialog.getInt(
                self, "وزن خالی خودرو",
                "وزن خالی از باسکول دریافت نشد؛ وزن را دستی وارد کنید:",
                5000, 1, 1000000, 100
            )
            if not accepted:
                return
            tare_input.setValue(manual_value)
        try:
            if vehicle:
                update_vehicle(
                    int(vehicle["id"]), plate, tare_input.value(),
                    type_input.currentText(), driver_name_input.text(), driver_phone_input.text()
                )
            else:
                add_vehicle(
                    plate, tare_input.value(), type_input.currentText(),
                    driver_name_input.text(), driver_phone_input.text()
                )
            self.refresh_all()
        except Exception as exc:
            QMessageBox.critical(self, "خطا در ذخیره خودرو", str(exc))

    def edit_selected_vehicle(self):
        vehicle = self.selected_vehicle_record()
        if vehicle:
            self.open_vehicle_editor(vehicle)

    def delete_selected_vehicle(self):
        vehicle = self.selected_vehicle_record()
        if not vehicle:
            return
        answer = QMessageBox.question(
            self, "تأیید حذف خودرو",
            "خودروی با پلاک «{}» از فهرست خودروهای فعال خارج شود؟\n"
            "سوابق توزین و بارنامه‌های قبلی حفظ خواهند شد.".format(vehicle.get("plate", "")),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if answer != QMessageBox.Yes:
            return
        try:
            deactivate_vehicle(int(vehicle["id"]))
            self.refresh_all()
        except Exception as exc:
            QMessageBox.critical(self, "خطا در حذف خودرو", str(exc))

    def open_reports_window(self):
        self.refresh_reports()
        dialog = QDialog(self)
        dialog.setWindowTitle("درختواره گزارشات - MineralScale")
        dialog.setMinimumSize(1050, 650)
        dialog.resize(1180, 740)
        outer = QVBoxLayout(dialog)

        splitter = QSplitter(Qt.Horizontal)
        tree = QTreeWidget()
        tree.setHeaderHidden(True)
        tree.setMinimumWidth(235)
        tree.setMaximumWidth(310)

        root = QTreeWidgetItem(["گزارشات"])
        tree.addTopLevelItem(root)
        groups = [
            ("گزارشات باسکول", [
                ("گزارش جزئیات توزین", "weighing"),
                ("گزارش وزن پر، خالی و خالص", "weights")
            ]),
            ("گزارشات فروش", [
                ("گزارش فروش روزانه", "daily"),
                ("گزارش فروش ماهانه", "monthly"),
                ("گزارش فروش بر اساس مشتری", "customer"),
                ("گزارش فروش بر اساس نوع مصالح", "product")
            ]),
            ("گزارشات ناوگان حمل", [
                ("گزارش عملکرد خودروها", "vehicle")
            ])
        ]
        for group_name, reports in groups:
            group = QTreeWidgetItem([group_name])
            root.addChild(group)
            for title, key in reports:
                item = QTreeWidgetItem([title])
                item.setData(0, Qt.UserRole, key)
                group.addChild(item)
        tree.expandAll()
        splitter.addWidget(tree)

        panel = QWidget()
        panel_layout = QVBoxLayout(panel)
        filter_row = QHBoxLayout()
        self.report_from_date = QDateEdit()
        self.report_from_date.setCalendarPopup(True)
        self.report_from_date.setDisplayFormat("yyyy/MM/dd")
        self.report_to_date = QDateEdit()
        self.report_to_date.setCalendarPopup(True)
        self.report_to_date.setDisplayFormat("yyyy/MM/dd")
        today = datetime.now().date()
        self.report_from_date.setDate(QDate(today.year, today.month, 1))
        self.report_to_date.setDate(QDate(today.year, today.month, today.day))
        self.report_customer_filter = QComboBox()
        self.report_customer_filter.addItem("همه مشتریان", "")
        for customer in list_customers():
            self.report_customer_filter.addItem(customer.get("name", ""), customer.get("name", ""))
        self.report_vehicle_filter = QComboBox()
        self.report_vehicle_filter.addItem("همه خودروها", "")
        for vehicle in list_vehicles():
            self.report_vehicle_filter.addItem(vehicle.get("plate", ""), vehicle.get("plate", ""))
        self.report_product_filter = QComboBox()
        self.report_product_filter.addItem("همه مصالح", "")
        for product in list_products():
            self.report_product_filter.addItem(product.get("name", ""), product.get("name", ""))

        filter_row.addWidget(QLabel("از تاریخ:"))
        filter_row.addWidget(self.report_from_date)
        filter_row.addWidget(QLabel("تا تاریخ:"))
        filter_row.addWidget(self.report_to_date)
        panel_layout.addLayout(filter_row)

        filter_row2 = QHBoxLayout()
        filter_row2.addWidget(QLabel("مشتری:"))
        filter_row2.addWidget(self.report_customer_filter)
        filter_row2.addWidget(QLabel("خودرو:"))
        filter_row2.addWidget(self.report_vehicle_filter)
        filter_row2.addWidget(QLabel("مصالح:"))
        filter_row2.addWidget(self.report_product_filter)
        panel_layout.addLayout(filter_row2)

        self.report_window_title = QLabel("یک گزارش از درختواره انتخاب کنید")
        self.report_window_title.setObjectName("pageTitle")
        panel_layout.addWidget(self.report_window_title)
        self.report_window_table = QTableWidget()
        self.report_window_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.report_window_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.report_window_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.report_window_table.horizontalHeader().setStretchLastSection(True)
        panel_layout.addWidget(self.report_window_table)

        self.report_summary_label = QLabel("تعداد: 0 | وزن خالص: 0 kg | مبلغ: 0 تومان")
        panel_layout.addWidget(self.report_summary_label)
        buttons = QHBoxLayout()
        run_btn = QPushButton("نمایش گزارش")
        run_btn.clicked.connect(lambda: self.render_selected_report(tree))
        export_btn = QPushButton("ذخیره CSV (قابل بازشدن در Excel)")
        export_btn.clicked.connect(self.export_report_csv)
        print_btn = QPushButton("چاپ گزارش")
        print_btn.clicked.connect(self.print_report_window)
        close_btn = QPushButton("بستن")
        close_btn.clicked.connect(dialog.accept)
        buttons.addWidget(run_btn)
        buttons.addWidget(export_btn)
        buttons.addWidget(print_btn)
        buttons.addStretch(1)
        buttons.addWidget(close_btn)
        panel_layout.addLayout(buttons)

        tree.itemDoubleClicked.connect(lambda item, col: self.render_selected_report(tree))
        tree.currentItemChanged.connect(lambda current, previous: self.render_selected_report(tree))
        self.report_from_date.dateChanged.connect(lambda value: self.render_selected_report(tree))
        self.report_to_date.dateChanged.connect(lambda value: self.render_selected_report(tree))
        self.report_customer_filter.currentIndexChanged.connect(lambda value: self.render_selected_report(tree))
        self.report_vehicle_filter.currentIndexChanged.connect(lambda value: self.render_selected_report(tree))
        self.report_product_filter.currentIndexChanged.connect(lambda value: self.render_selected_report(tree))

        splitter.addWidget(panel)
        splitter.setStretchFactor(1, 1)
        outer.addWidget(splitter)
        dialog.exec_()

    def report_payload(self, row):
        try:
            payload = row.get("payload") or json.loads(row.get("payload_json") or "{}")
        except (TypeError, ValueError):
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        return payload

    def render_selected_report(self, tree):
        item = tree.currentItem()
        key = item.data(0, Qt.UserRole) if item else None
        if not key:
            return

        start_date = self.report_from_date.date().toString("yyyy-MM-dd")
        end_date = self.report_to_date.date().toString("yyyy-MM-dd")
        customer_filter = self.report_customer_filter.currentData() or ""
        vehicle_filter = self.report_vehicle_filter.currentData() or ""
        product_filter = self.report_product_filter.currentData() or ""
        records = []

        for row in self.report_rows:
            payload = self.report_payload(row)
            created = str(row.get("created_at") or payload.get("created_at") or payload.get("case_date") or "")[:10]
            if created and (created < start_date or created > end_date):
                continue
            customer = payload.get("customer") or {}
            vehicle = payload.get("vehicle") or {}
            driver = payload.get("driver") or {}
            product = payload.get("product") or {}
            weighing = payload.get("weighing") or {}
            sale = payload.get("sale") or {}
            if customer_filter and customer.get("name") != customer_filter:
                continue
            if vehicle_filter and vehicle.get("plate") != vehicle_filter:
                continue
            if product_filter and product.get("name") != product_filter:
                continue
            try:
                gross = float(weighing.get("gross_weight_kg") or 0)
                tare = float(weighing.get("tare_weight_kg") or 0)
                net = float(weighing.get("net_weight_kg") or max(0, gross - tare))
                amount = float(sale.get("total_amount") or row.get("total_amount") or 0)
            except (TypeError, ValueError):
                gross, tare, net, amount = 0, 0, 0, 0
            records.append({
                "date": created, "case": row.get("case_number", payload.get("case_number", "")),
                "customer": customer.get("name", ""), "vehicle": vehicle.get("plate", ""),
                "driver": driver.get("name", ""), "product": product.get("name", ""),
                "gross": gross, "tare": tare, "net": net, "amount": amount
            })

        titles = {
            "weighing": "گزارش جزئیات توزین",
            "weights": "گزارش وزن پر، خالی و خالص",
            "daily": "گزارش فروش روزانه",
            "monthly": "گزارش فروش ماهانه",
            "customer": "گزارش فروش بر اساس مشتری",
            "product": "گزارش فروش بر اساس نوع مصالح",
            "vehicle": "گزارش عملکرد خودروها"
        }
        self.report_window_title.setText(titles.get(key, "گزارش"))
        headers = []
        output = []

        if key in ("weighing", "weights"):
            headers = ["تاریخ", "شماره حواله", "مشتری", "خودرو", "راننده", "مصالح",
                       "وزن پر (kg)", "وزن خالی (kg)", "وزن خالص (kg)", "مبلغ (تومان)"]
            for x in records:
                output.append([x["date"], x["case"], x["customer"], x["vehicle"], x["driver"],
                               x["product"], int(x["gross"]), int(x["tare"]), int(x["net"]),
                               int(x["amount"])])
            if key == "weights":
                headers = ["تاریخ", "شماره حواله", "مشتری", "خودرو",
                           "وزن پر (kg)", "وزن خالی (kg)", "وزن خالص (kg)"]
                output = [[x["date"], x["case"], x["customer"], x["vehicle"],
                           int(x["gross"]), int(x["tare"]), int(x["net"])] for x in records]
        else:
            group_field = {"daily": "date", "monthly": "date", "customer": "customer",
                           "product": "product", "vehicle": "vehicle"}[key]
            grouped = {}
            for x in records:
                label = x[group_field][:7] if key == "monthly" else (x[group_field] or "نامشخص")
                bucket = grouped.setdefault(label, {"count": 0, "gross": 0, "tare": 0, "net": 0, "amount": 0})
                bucket["count"] += 1
                for field in ("gross", "tare", "net", "amount"):
                    bucket[field] += x[field]
            headers = ["عنوان", "تعداد حواله", "وزن پر (kg)", "وزن خالی (kg)",
                       "وزن خالص (kg)", "مبلغ کل (تومان)"]
            output = [[label, data["count"], int(data["gross"]), int(data["tare"]),
                       int(data["net"]), int(data["amount"])]
                      for label, data in sorted(grouped.items(), reverse=(key in ("daily", "monthly")))]

        self.report_window_table.clear()
        self.report_window_table.setColumnCount(len(headers))
        self.report_window_table.setHorizontalHeaderLabels(headers)
        self.report_window_table.setRowCount(len(output))
        for r, values in enumerate(output):
            for col, value in enumerate(values):
                if isinstance(value, (int, float)):
                    shown = "{:,}".format(value)
                else:
                    shown = str(value)
                self.report_window_table.setItem(r, col, QTableWidgetItem(shown))
        self.report_window_table.resizeColumnsToContents()
        total_net = sum(x["net"] for x in records)
        total_amount = sum(x["amount"] for x in records)
        self.report_summary_label.setText(
            "تعداد حواله: {} | وزن خالص: {:,} kg | مبلغ کل: {:,.0f} تومان".format(
                len(records), int(total_net), total_amount
            )
        )
        self.current_report_headers = headers
        self.current_report_rows = output

    def export_report_csv(self):
        if not getattr(self, "current_report_rows", None):
            QMessageBox.information(self, "خروجی گزارش", "ابتدا یک گزارش را نمایش دهید.")
            return
        path, selected = QFileDialog.getSaveFileName(
            self, "ذخیره گزارش", "MineralScale-Report.csv", "CSV (*.csv)"
        )
        if not path:
            return
        try:
            import csv
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(self.current_report_headers)
                writer.writerows(self.current_report_rows)
            QMessageBox.information(self, "خروجی گزارش", "فایل گزارش ذخیره شد.")
        except Exception as exc:
            QMessageBox.critical(self, "خطا در خروجی", str(exc))

    def print_report_window(self):
        if not getattr(self, "current_report_rows", None):
            QMessageBox.information(self, "چاپ گزارش", "ابتدا یک گزارش را نمایش دهید.")
            return
        printer = QPrinter(QPrinter.HighResolution)
        dialog = QPrintDialog(printer, self)
        if dialog.exec_() != QDialog.Accepted:
            return
        headers = self.current_report_headers
        rows = self.current_report_rows
        html = ['<html><meta charset="utf-8"><body dir="rtl"><h3>{}</h3><table border="1" cellspacing="0" cellpadding="4">'.format(self.report_window_title.text())]
        html.append("<tr>" + "".join("<th>{}</th>".format(str(x)) for x in headers) + "</tr>")
        for row in rows:
            html.append("<tr>" + "".join("<td>{}</td>".format(str(x)) for x in row) + "</tr>")
        html.append("</table></body></html>")
        document = QTextDocument()
        document.setHtml("".join(html))
        document.print_(printer)

    def refresh_reports(self):
        rows = []
        if is_sync_enabled():
            try:
                response = requests.get(get_server_url() + "/api/cases?limit=500", timeout=1)
                response.raise_for_status()
                result = response.json()
                if result.get("success"):
                    rows = result.get("cases", [])
            except Exception:
                rows = []

        # پرونده‌های محلیِ هنوز همگام‌نشده نیز در گزارش‌ها باقی بمانند.
        connection = get_connection()
        try:
            local_rows = [dict(row) for row in connection.execute(
                "SELECT case_number, created_at, payload_json FROM local_cases ORDER BY id DESC LIMIT 500"
            ).fetchall()]
        finally:
            connection.close()

        known = set()
        for item in rows:
            payload = item.get("payload") or {}
            known.add(item.get("case_uuid") or payload.get("case_uuid") or item.get("case_number"))
        for item in local_rows:
            try:
                payload = json.loads(item.get("payload_json") or "{}")
            except (TypeError, ValueError):
                payload = {}
            identity = payload.get("case_uuid") or item.get("case_number")
            if identity not in known:
                rows.append(item)
                known.add(identity)
        rows.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
        self.report_rows = rows
        self.report_table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            try:
                payload = row.get("payload") or json.loads(row.get("payload_json") or "{}")
            except (TypeError, ValueError):
                payload = {}
            customer = (payload.get("customer") or {}).get("name", "")
            vehicle = (payload.get("vehicle") or {}).get("plate", "")
            weighing = payload.get("weighing") or {}
            sale = payload.get("sale") or {}
            values = [
                row.get("case_number", ""), row.get("created_at", ""), customer, vehicle,
                weighing.get("net_weight_kg", row.get("net_weight", "")),
                "{:,.0f}".format(float(sale.get("total_amount", row.get("total_amount", 0))))
            ]
            for col, value in enumerate(values):
                self.report_table.setItem(r, col, QTableWidgetItem(str(value)))
        if self.report_rows and self.report_index < 0:
            self.report_index = 0
        self.previous_invoice_button.setEnabled(bool(self.report_rows) and self.report_index < len(self.report_rows) - 1)
        self.next_invoice_button.setEnabled(bool(self.report_rows) and self.report_index > 0)

    def navigate_invoice(self, direction):
        if not self.report_rows:
            self.refresh_reports()
        if not self.report_rows:
            QMessageBox.information(self, "پیمایش بارنامه", "هنوز بارنامه‌ای برای نمایش وجود ندارد.")
            return
        if self.report_index < 0:
            self.report_index = 0
        self.report_index = max(0, min(len(self.report_rows) - 1, self.report_index + direction))
        row = self.report_rows[self.report_index]
        try:
            payload = row.get("payload") or json.loads(row.get("payload_json") or "{}")
        except (TypeError, ValueError):
            payload = {}
        if not payload and row.get("case_uuid") and is_sync_enabled():
            try:
                response = requests.get(get_server_url() + "/api/cases?limit=500", timeout=1)
                response.raise_for_status()
                for item in response.json().get("cases", []):
                    if item.get("case_uuid") == row.get("case_uuid") or item.get("case_number") == row.get("case_number"):
                        payload = item.get("payload") or item
                        break
            except Exception:
                pass
        self.last_case_data = payload or None
        self.print_button.setEnabled(bool(self.last_case_data))
        self.master_selection_label.setText("بارنامه انتخاب‌شده: {}".format(row.get("case_number", "")))
        weighing = payload.get("weighing") or {}
        self.weight_display.setText("بارنامه انتخاب‌شده")
        self.manual_tare.setValue(int(float(weighing.get("tare_weight_kg", 0))))
        self.gross_weight_input.setValue(int(float(weighing.get("gross_weight_kg", 0))))
        self.gross_weight_input.setReadOnly(True)
        self.gross_value.setText("{:,} kg".format(int(float(weighing.get("gross_weight_kg", 0)))))
        self.tare_value.setText("{:,} kg".format(int(float(weighing.get("tare_weight_kg", 0)))))
        self.net_value.setText("{:,} kg".format(int(float(weighing.get("net_weight_kg", 0)))))
        self.previous_invoice_button.setEnabled(self.report_index < len(self.report_rows) - 1)
        self.next_invoice_button.setEnabled(self.report_index > 0)

    def closeEvent(self, event):
        if hasattr(self, "scale_worker") and self.scale_worker.isRunning():
            self.scale_worker.stop()
        event.accept()


def main():
    office_mode = "--office" in sys.argv
    # آرگومان اختصاصی برنامه به Qt داده نمی‌شود تا خطای گزینه ناشناخته ایجاد نکند.
    app = QApplication([sys.argv[0]])
    app.setLayoutDirection(Qt.RightToLeft)
    app.setFont(QFont("Tahoma", 10))
    app.setStyleSheet("""
        QWidget { background: #f3f5f8; color: #202b3c; }
        QMainWindow { background: #f3f5f8; }
        QTabWidget::pane { border: 1px solid #d5dce5; background: white; }
        QTabBar::tab { background: #e5eaf1; padding: 7px 12px; margin: 1px; }
        QTabBar::tab:selected { background: #ffffff; color: #1769aa; font-weight: bold; }
        QGroupBox { border: 1px solid #d5dce5; border-radius: 6px; margin-top: 8px; padding: 7px; font-weight: bold; background: white; }
        QGroupBox::title { subcontrol-origin: margin; right: 12px; padding: 0 6px; }
        QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox { background: white; border: 1px solid #cbd4df; border-radius: 2px; padding: 0px 2px; min-height: 15px; max-height: 19px; font-size: 8pt; }
        QLabel { padding: 0px; margin: 0px; font-size: 9pt; }
        QLineEdit#destinationInput { max-width: none; }
        QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 0px; }
        QPushButton { background: #e5ebf2; border: 1px solid #cbd4df; border-radius: 3px; padding: 2px 4px; min-height: 20px; }
        QPushButton:hover { background: #d7e5f4; }
        QPushButton#primaryButton { background: #1769aa; color: white; font-weight: bold; }
        QLabel#pageTitle { font-size: 14px; font-weight: bold; color: #173b60; padding: 2px; }
        QLabel#weightDisplay { background: #17231d; color: #c9ff55; border: 2px solid #35473b; border-radius: 5px; font-size: 16px; font-weight: bold; padding: 2px; min-width: 52px; max-width: 110px; min-height: 24px; }
        QLabel#totalAmount { color: #126b42; font-size: 18px; font-weight: bold; }
        QTableWidget { background: white; gridline-color: #e0e5eb; }
        QHeaderView::section { background: #e8edf3; padding: 2px; border: 0; font-weight: bold; font-size: 8pt; min-height: 26px; }
    """)
    parent = QMainWindow()
    parent.setWindowTitle("{} | {}".format(APP_TITLE, "حسابداری" if office_mode else "باسکول"))
    parent.resize(920, 640)
    parent.setMinimumSize(860, 590)
    mdi = QMdiArea()
    mdi.setViewMode(QMdiArea.SubWindowView)
    parent.setCentralWidget(mdi)
    child = MineralScaleWindow("office" if office_mode else "scale")
    subwindow = mdi.addSubWindow(child)
    subwindow.setWindowTitle("پنجره کاری توزین و صدور بارنامه")
    subwindow.setWindowFlags(Qt.SubWindow | Qt.CustomizeWindowHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)
    subwindow.setStyleSheet("QMdiSubWindow { border: 2px solid #526579; background: #ffffff; }")
    subwindow.setFixedSize(840, 520)
    child.show()
    subwindow.show()
    parent.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()