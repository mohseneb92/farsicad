from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QSettings, Signal
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QListWidget, QMainWindow, QMessageBox, QPushButton,
    QStackedWidget, QVBoxLayout, QWidget,
)


_SETTINGS_ORG = "EBRA CAD"
_SETTINGS_APP = "EBRA CAD"
_RECENT_KEY = "welcome/recent_files"


def _settings() -> QSettings:
    return QSettings(_SETTINGS_ORG, _SETTINGS_APP)


def stored_recent_files() -> list[str]:
    """Return stored paths, including missing files for UI diagnostics."""
    values = _settings().value(_RECENT_KEY, [], type=list)
    result = []
    for value in values:
        path = str(value)
        if path and path not in result:
            result.append(path)
    return result[:20]


def recent_files() -> list[str]:
    """Return existing recent project files in most-recent-first order."""
    return [path for path in stored_recent_files() if Path(path).is_file()][:20]


def remove_recent_file(path: str) -> None:
    """Remove one exact path from the recent-project list."""
    resolved = str(Path(path).expanduser().resolve())
    _settings().setValue(_RECENT_KEY, [
        item for item in stored_recent_files()
        if str(Path(item).expanduser().resolve()) != resolved
    ])


def clear_recent_files() -> None:
    """Clear the recent-project list."""
    _settings().remove(_RECENT_KEY)


def record_recent_file(path: str) -> None:
    resolved = str(Path(path).expanduser().resolve())
    files = [resolved] + [item for item in recent_files() if item != resolved]
    _settings().setValue(_RECENT_KEY, files[:20])


class AdvancedDocumentDialog(QDialog):
    """Document defaults are configured here without interrupting New Part."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("تنظیمات پیشرفته سند")
        self.setMinimumWidth(390)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        settings = _settings()
        layout = QVBoxLayout(self)
        heading = QLabel("قالب و واحد پیش‌فرض اسناد جدید")
        heading.setObjectName("dialogHeading")
        layout.addWidget(heading)

        self.template = QComboBox()
        self.template.addItem("قطعه استاندارد", "part_default")
        self.template.addItem("قطعه با واحد اینچ", "part_inch")
        template_value = settings.value("document/default_template", "part_default")
        index = self.template.findData(template_value)
        self.template.setCurrentIndex(max(0, index))
        layout.addWidget(QLabel("قالب سند"))
        layout.addWidget(self.template)

        self.units = QComboBox()
        self.units.addItem("میلی‌متر (MMGS)", "mm")
        self.units.addItem("اینچ (IPS)", "inch")
        unit_value = settings.value("document/default_units", "mm")
        unit_index = self.units.findData(unit_value)
        self.units.setCurrentIndex(max(0, unit_index))
        layout.addWidget(QLabel("واحد پیش‌فرض"))
        layout.addWidget(self.units)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save |
            QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def accept(self):
        settings = _settings()
        settings.setValue("document/default_template", self.template.currentData())
        settings.setValue("document/default_units", self.units.currentData())
        super().accept()


class WelcomeWindow(QMainWindow):
    newPartRequested = Signal()
    openFileRequested = Signal(str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("EBRA CAD | Welcome")
        self.setMinimumSize(980, 650)
        self.resize(1240, 790)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setObjectName("welcomeWindow")
        self.setStyleSheet("""
            QMainWindow, QWidget { background: #111c29; color: #e8eef5;
                font-family: 'Segoe UI', 'Tahoma'; font-size: 10pt; }
            #topBar { background: #172638; border-bottom: 1px solid #30465d; }
            #brandMark { background: #263b50; color: #f08a36; border: 1px solid #58718a;
                border-radius: 9px; font-size: 20pt; font-weight: 800; padding: 8px; }
            #brandName { color: #f4f7fa; font-size: 19pt; font-weight: 800; letter-spacing: 1px; }
            #brandSub { color: #9eb0c1; font-size: 9pt; }
            QPushButton { background: #23374b; color: #e8eef5; border: 1px solid #3a536b;
                border-radius: 6px; padding: 9px 15px; }
            QPushButton:hover { background: #2e4962; border-color: #e47732; }
            QPushButton:pressed { background: #bd5e25; }
            QPushButton:disabled { color: #758493; background: #1b2937; border-color: #293b4d; }
            QPushButton[nav="true"] { background: transparent; border: 0; border-radius: 0;
                padding: 13px 18px; color: #aebdca; border-bottom: 3px solid transparent; }
            QPushButton[nav="true"]:checked { color: #ffffff; border-bottom: 3px solid #e47732;
                background: #1b2b3d; }
            #contentPanel { background: #172638; border: 1px solid #2d4359; border-radius: 10px; }
            #eyebrow { color: #f08a36; font-weight: 700; }
            #pageTitle { font-size: 23pt; font-weight: 700; color: #f3f6fa; }
            #muted { color: #a9bac9; }
            #card { background: #1d3044; border: 1px solid #38516a; border-radius: 9px; }
            #cardTitle { color: #f5f7fa; font-size: 14pt; font-weight: 700; }
            #cardIcon { color: #f08a36; font-size: 24pt; font-weight: 700; }
            #sectionTitle { font-size: 13pt; font-weight: 700; color: #eaf0f6; }
            QListWidget { background: #132131; border: 1px solid #30465b; border-radius: 6px;
                padding: 5px; }
            QListWidget::item { padding: 9px; border-bottom: 1px solid #26394c; }
            QListWidget::item:selected { background: #2b4964; }
            QComboBox { background: #132131; border: 1px solid #3b536a; padding: 8px; }
            #dialogHeading { font-size: 14pt; font-weight: 700; color: #e47732; }
        """)

        root = QWidget()
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        root_layout.addWidget(self._build_top_bar())
        root_layout.addWidget(self._build_navigation())
        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_home_page())
        self.pages.addWidget(self._build_recent_page())
        self.pages.addWidget(self._build_learn_page())
        self.pages.addWidget(self._build_alerts_page())
        root_layout.addWidget(self.pages, 1)
        footer = QLabel("EBRA CAD  •  Mechanical & Industrial Design")
        footer.setObjectName("muted")
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer.setContentsMargins(8, 10, 8, 12)
        root_layout.addWidget(footer)
        self.setCentralWidget(root)

    def _build_top_bar(self):
        bar = QWidget()
        bar.setObjectName("topBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(28, 18, 28, 18)
        mark = QLabel("E/C")
        mark.setObjectName("brandMark")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setFixedSize(62, 62)
        layout.addWidget(mark)
        brand = QVBoxLayout()
        name = QLabel("EBRA CAD")
        name.setObjectName("brandName")
        subtitle = QLabel("MECHANICAL  •  INDUSTRIAL  •  DESIGN")
        subtitle.setObjectName("brandSub")
        brand.addWidget(name)
        brand.addWidget(subtitle)
        layout.addLayout(brand)
        layout.addStretch(1)
        maker = QLabel("طراحی مهندسی، از ایده تا ساخت")
        maker.setObjectName("muted")
        layout.addWidget(maker)
        return bar

    def _build_navigation(self):
        bar = QWidget()
        bar.setObjectName("topBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(24, 0, 24, 0)
        layout.setSpacing(2)
        self.nav_buttons = []
        for index, label in enumerate(("خانه", "اخیر", "آموزش", "اطلاعیه‌ها")):
            button = QPushButton(label)
            button.setProperty("nav", "true")
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, page=index: self._show_page(page))
            layout.addWidget(button)
            self.nav_buttons.append(button)
        layout.addStretch(1)
        self.nav_buttons[0].setChecked(True)
        return bar

    def _page_shell(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(34, 28, 34, 22)
        layout.setSpacing(18)
        return page, layout

    def _build_home_page(self):
        page, layout = self._page_shell()
        eyebrow = QLabel("WORKSPACE  /  HOME")
        eyebrow.setObjectName("eyebrow")
        title = QLabel("شروع طراحی")
        title.setObjectName("pageTitle")
        description = QLabel("یک سند مهندسی جدید بسازید یا پروژه‌ای را که قبلاً روی آن کار کرده‌اید ادامه دهید.")
        description.setObjectName("muted")
        description.setWordWrap(True)
        layout.addWidget(eyebrow)
        layout.addWidget(title)
        layout.addWidget(description)

        cards = QGridLayout()
        cards.setSpacing(14)
        self.part_button = self._create_document_card(
            "PART", "قطعه جدید", "طراحی قطعه و مدل‌سازی سه‌بعدی", "▱", True)
        self.assembly_button = self._create_document_card(
            "ASSEMBLY", "مونتاژ جدید", "ترکیب قطعات و تعریف روابط مونتاژی", "⬡", False)
        self.drawing_button = self._create_document_card(
            "DRAWING", "نقشه جدید", "تهیه نقشه‌های دوبعدی مهندسی", "▤", False)
        cards.addWidget(self.part_button, 0, 0)
        cards.addWidget(self.assembly_button, 0, 1)
        cards.addWidget(self.drawing_button, 0, 2)
        layout.addLayout(cards)

        actions = QHBoxLayout()
        self.open_button = QPushButton("باز کردن پروژه")
        self.open_button.clicked.connect(self._choose_file)
        self.advanced_button = QPushButton("تنظیمات پیشرفته سند  ⚙")
        self.advanced_button.clicked.connect(self._show_advanced)
        actions.addWidget(self.open_button)
        actions.addWidget(self.advanced_button)
        actions.addStretch(1)
        layout.addLayout(actions)

        recent_title = QLabel("پروژه‌های اخیر")
        recent_title.setObjectName("sectionTitle")
        layout.addWidget(recent_title)
        self.home_recent = QListWidget()
        self.home_recent.setMaximumHeight(118)
        self.home_recent.itemDoubleClicked.connect(self._open_selected_recent)
        layout.addWidget(self.home_recent)
        layout.addStretch(1)
        self._refresh_recent_lists()
        return page

    def _create_document_card(self, code, title, description, icon, enabled):
        card = QFrame()
        card.setObjectName("card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(18, 15, 18, 15)
        icon_label = QLabel(icon)
        icon_label.setObjectName("cardIcon")
        card_layout.addWidget(icon_label)
        code_label = QLabel(code)
        code_label.setObjectName("eyebrow")
        card_layout.addWidget(code_label)
        title_label = QLabel(title)
        title_label.setObjectName("cardTitle")
        card_layout.addWidget(title_label)
        detail = QLabel(description)
        detail.setObjectName("muted")
        detail.setWordWrap(True)
        card_layout.addWidget(detail)
        button = QPushButton("ایجاد سند" if enabled else "در مرحله بعد فعال می‌شود")
        button.setEnabled(enabled)
        card_layout.addWidget(button)
        if code == "PART":
            button.clicked.connect(self.newPartRequested.emit)
        return card

    def _build_recent_page(self):
        page, layout = self._page_shell()
        title = QLabel("پروژه‌های اخیر")
        title.setObjectName("pageTitle")
        detail = QLabel("برای ادامه کار، روی پروژه موردنظر دوبار کلیک کنید.")
        detail.setObjectName("muted")
        layout.addWidget(title)
        layout.addWidget(detail)
        self.recent_list = QListWidget()
        self.recent_list.itemDoubleClicked.connect(self._open_selected_recent)
        layout.addWidget(self.recent_list, 1)
        self._refresh_recent_lists()
        return page

    def _build_learn_page(self):
        page, layout = self._page_shell()
        title = QLabel("یادگیری EBRA CAD")
        title.setObjectName("pageTitle")
        detail = QLabel("راهنماها و محتوای آموزشی به‌تدریج همراه با تکمیل قابلیت‌های نرم‌افزار اضافه می‌شوند.")
        detail.setObjectName("muted")
        detail.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(detail)
        for heading, body in (
            ("شروع سریع", "آشنایی با ساخت سند، محیط طراحی و مدیریت پروژه‌ها."),
            ("مبانی طراحی مکانیکی", "مفاهیم Sketch، ویژگی‌های سه‌بعدی و اندازه‌گذاری."),
            ("راهنمای ابزارها", "شرح گردش‌کار و تنظیمات هر ابزار پس از تکمیل و آزمون آن."),
        ):
            card = QFrame()
            card.setObjectName("card")
            row = QVBoxLayout(card)
            label = QLabel(heading)
            label.setObjectName("cardTitle")
            text = QLabel(body)
            text.setObjectName("muted")
            text.setWordWrap(True)
            row.addWidget(label)
            row.addWidget(text)
            layout.addWidget(card)
        layout.addStretch(1)
        return page

    def _build_alerts_page(self):
        page, layout = self._page_shell()
        title = QLabel("اطلاعیه‌ها")
        title.setObjectName("pageTitle")
        detail = QLabel("اطلاعیه‌های نسخه و تغییرات مهم EBRA CAD در این بخش نمایش داده می‌شوند.")
        detail.setObjectName("muted")
        layout.addWidget(title)
        layout.addWidget(detail)
        card = QFrame()
        card.setObjectName("card")
        card_layout = QVBoxLayout(card)
        heading = QLabel("نسخه توسعه‌ای")
        heading.setObjectName("cardTitle")
        message = QLabel(
            "محیط Welcome در حال تکمیل است. در این مرحله ایجاد سند Part و بازکردن پروژه فعال است؛ "
            "محیط‌های Assembly و Drawing در مراحل بعدی توسعه می‌یابند.")
        message.setWordWrap(True)
        message.setObjectName("muted")
        card_layout.addWidget(heading)
        card_layout.addWidget(message)
        layout.addWidget(card)
        layout.addStretch(1)
        return page

    def _show_page(self, index):
        self.pages.setCurrentIndex(index)
        for position, button in enumerate(self.nav_buttons):
            button.setChecked(position == index)
        if index in (0, 1):
            self._refresh_recent_lists()

    def _refresh_recent_lists(self):
        files = recent_files()
        for widget in (getattr(self, "home_recent", None), getattr(self, "recent_list", None)):
            if widget is None:
                continue
            widget.clear()
            for path in files:
                from PySide6.QtWidgets import QListWidgetItem
                item = QListWidgetItem(f"{Path(path).name}\n{path}")
                item.setData(Qt.ItemDataRole.UserRole, path)
                widget.addItem(item)

    def _open_selected_recent(self, item):
        path = item.data(Qt.ItemDataRole.UserRole)
        if path and Path(path).is_file():
            self.openFileRequested.emit(path)
        else:
            QMessageBox.warning(self, "پروژه پیدا نشد", "فایل انتخاب‌شده دیگر در مسیر ثبت‌شده وجود ندارد.")
            self._refresh_recent_lists()

    def _choose_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "باز کردن پروژه EBRA CAD", "", "EBRA CAD (*.fcd);;همه فایل‌ها (*.*)")
        if path:
            self.openFileRequested.emit(path)

    def _show_advanced(self):
        dialog = AdvancedDocumentDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            QMessageBox.information(self, "تنظیمات سند", "قالب و واحد پیش‌فرض اسناد جدید ذخیره شد.")


__all__ = ["WelcomeWindow", "AdvancedDocumentDialog", "record_recent_file", "recent_files"]
