from __future__ import annotations
import json
import sys
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QFont, QPainter
from PySide6.QtPrintSupport import QPrinter, QPrintDialog
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QLabel,
    QDockWidget,QTreeWidget,QTreeWidgetItem,QTabWidget,QToolBar,QPushButton,QDoubleSpinBox,
    QFormLayout,QGroupBox,QFileDialog,QMessageBox,QStatusBar,QSplitter,QInputDialog,QAbstractItemView,QCheckBox,QMenu)
from .model import Document
from .materials import list_materials
from .measurement import measure_edge, measure_face, measure_center_distance, measure_edge_angle
from .viewport import Viewport
from .welcome import (WelcomeWindow, record_recent_file, stored_recent_files,
                      remove_recent_file, clear_recent_files)

STYLE = """
QMainWindow,QWidget { background:#202a36; color:#e5edf5; font-family:'Segoe UI','Tahoma'; font-size:10pt; }
QMenuBar,QMenu { background:#263545; color:#edf3f8; }
QToolBar { background:#263545; border:0; spacing:6px; padding:7px; }
QPushButton { background:#354b60; border:1px solid #526b80; border-radius:4px; padding:7px 12px; }
QPushButton:hover { background:#42627d; }
QPushButton:pressed { background:#e47732; }
QTreeWidget,QTabWidget::pane { background:#263545; border:1px solid #3b4c5e; }
QHeaderView::section { background:#314457; padding:5px; border:0; }
QDoubleSpinBox { background:#17212c; border:1px solid #465a6d; padding:5px; }
QStatusBar { background:#17212c; color:#aebdca; }
QTabBar::tab { background:#2b3c4e; padding:9px 18px; margin-right:2px; }
QTabBar::tab:selected { background:#e47732; color:white; }
"""

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__(); self.doc=Document(); self.selected_id=None; self.selected_ids=[]
        self.setWindowTitle("EBRA CAD | طراحی مکانیکی"); self.resize(1280,820); self.setMinimumSize(900,620)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._saved_signature = None
        self.return_to_welcome = None
        self.viewport=Viewport(); self.viewport.set_document(self.doc)
        self._build_menu(); self._build_command_manager(); self._build_panels()
        self.setCentralWidget(self.viewport)
        self.viewport.selectionChanged.connect(self._topology_selection_changed)
        self.viewport.sketchSelected.connect(self._sketch_selected)
        self.viewport.sketchMoved.connect(self._sketch_moved)
        self.setStatusBar(QStatusBar()); self.statusBar().showMessage("آماده | واحد: میلی‌متر")
        self.viewport.sketchCoordinates.connect(self._show_sketch_coordinates)
        self._refresh_tree()
        self._mark_document_saved()
    def _build_menu(self):
        self.file_menu = self.menuBar().addMenu("فایل")
        self.new_menu = self.file_menu.addMenu("جدید")
        new_menu = self.new_menu
        self.new_part_action = QAction("قطعه (Part)", self)
        self.new_part_action.setShortcut("Ctrl+N")
        self.new_part_action.setObjectName("fileNewPart")
        self.new_part_action.triggered.connect(self.new_document)
        new_menu.addAction(self.new_part_action)
        self.new_assembly_action = QAction("مونتاژ (Assembly)", self)
        self.new_assembly_action.setEnabled(False)
        new_menu.addAction(self.new_assembly_action)
        self.new_drawing_action = QAction("نقشه (Drawing)", self)
        self.new_drawing_action.setEnabled(False)
        new_menu.addAction(self.new_drawing_action)

        self.open_action = QAction("باز کردن...", self)
        self.open_action.setShortcut("Ctrl+O")
        self.open_action.setObjectName("fileOpen")
        self.open_action.triggered.connect(self.open_document)
        self.file_menu.addAction(self.open_action)
        self.recent_menu = self.file_menu.addMenu("اسناد اخیر")
        self.recent_menu.aboutToShow.connect(self._refresh_recent_menu)
        self.file_menu.addSeparator()
        self.close_document_action = QAction("بستن سند", self)
        self.close_document_action.setShortcut("Ctrl+W")
        self.close_document_action.triggered.connect(self.close_document)
        self.file_menu.addAction(self.close_document_action)
        self.save_action = QAction("ذخیره", self)
        self.save_action.setShortcut("Ctrl+S")
        self.save_action.triggered.connect(self.save_document)
        self.file_menu.addAction(self.save_action)
        self.save_as_action = QAction("ذخیره با نام...", self)
        self.save_as_action.setShortcut("Ctrl+Shift+S")
        self.save_as_action.triggered.connect(self.save_as)
        self.file_menu.addAction(self.save_as_action)
        self.save_copy_action = QAction("ذخیره یک نسخه...", self)
        self.save_copy_action.setToolTip("ذخیره یک کپی بدون تغییر مسیر سند فعال")
        self.save_copy_action.triggered.connect(self.save_copy)
        self.file_menu.addAction(self.save_copy_action)
        self.save_all_action = QAction("ذخیره همه", self)
        self.save_all_action.setToolTip("در نسخه فعلی، همه اسناد باز شامل سند فعال هستند.")
        self.save_all_action.triggered.connect(self.save_all_documents)
        self.file_menu.addAction(self.save_all_action)
        self.file_menu.addSeparator()
        self.import_menu = self.file_menu.addMenu("وارد کردن")
        import_menu = self.import_menu
        self.import_step_action = QAction("فایل STEP...", self)
        self.import_step_action.triggered.connect(self.import_step)
        import_menu.addAction(self.import_step_action)
        self.import_iges_action = QAction("فایل IGES...", self)
        self.import_iges_action.triggered.connect(self.import_iges)
        import_menu.addAction(self.import_iges_action)
        self.import_stl_action = QAction("فایل STL (مش)...", self)
        self.import_stl_action.triggered.connect(self.import_stl)
        import_menu.addAction(self.import_stl_action)
        self.import_obj_action = QAction("فایل OBJ (مش)...", self)
        self.import_obj_action.triggered.connect(self.import_obj)
        import_menu.addAction(self.import_obj_action)
        self.export_menu = self.file_menu.addMenu("خروجی گرفتن")
        export_menu = self.export_menu
        self.export_step_action = QAction("فایل STEP...", self)
        self.export_step_action.triggered.connect(self.export_step)
        export_menu.addAction(self.export_step_action)
        self.export_iges_action = QAction("فایل IGES...", self)
        self.export_iges_action.triggered.connect(self.export_iges)
        export_menu.addAction(self.export_iges_action)
        self.export_stl_action = QAction("فایل STL (مش)...", self)
        self.export_stl_action.triggered.connect(self.export_stl)
        export_menu.addAction(self.export_stl_action)
        self.export_obj_action = QAction("فایل OBJ (مش)...", self)
        self.export_obj_action.triggered.connect(self.export_obj)
        export_menu.addAction(self.export_obj_action)
        self.export_pdf_action = QAction("گزارش PDF از نمای فعلی...", self)
        self.export_pdf_action.triggered.connect(self.export_view_pdf)
        export_menu.addAction(self.export_pdf_action)
        self.file_menu.addSeparator()
        self.print_action = QAction("چاپ...", self)
        self.print_action.setShortcut("Ctrl+P")
        self.print_action.triggered.connect(self.print_view)
        self.file_menu.addAction(self.print_action)
        self.file_menu.addSeparator()
        self.exit_action = QAction("خروج", self)
        self.exit_action.setShortcut("Alt+F4")
        self.exit_action.triggered.connect(self.close)
        self.file_menu.addAction(self.exit_action)

        edit=self.menuBar().addMenu("ویرایش")
        for title,slot,shortcut in [("واگرد",self.undo,"Ctrl+Z"),("ازنو",self.redo,"Ctrl+Y")]:
            action=QAction(title,self); action.setShortcut(shortcut); action.triggered.connect(slot); edit.addAction(action)

    def _refresh_recent_menu(self):
        self.recent_menu.clear()
        paths = stored_recent_files()
        if not paths:
            empty = QAction("سندی در فهرست اخیر وجود ندارد", self)
            empty.setEnabled(False)
            self.recent_menu.addAction(empty)
            return
        for path in paths:
            file_path = Path(path)
            label = file_path.name or path
            action = QAction(label, self)
            action.setToolTip(path)
            action.setData(path)
            action.setEnabled(file_path.is_file())
            if file_path.is_file():
                action.triggered.connect(lambda checked=False, value=path: self._open_recent_file(value))
            else:
                action.setText(f"{label}  (یافت نشد)")
            self.recent_menu.addAction(action)
            remove_action = QAction(f"حذف از فهرست: {label}", self)
            remove_action.setData(path)
            remove_action.triggered.connect(lambda checked=False, value=path: self._remove_recent_file(value))
            self.recent_menu.addAction(remove_action)
        self.recent_menu.addSeparator()
        clear_action = QAction("پاک‌کردن فهرست اسناد اخیر", self)
        clear_action.triggered.connect(self._clear_recent_files)
        self.recent_menu.addAction(clear_action)

    def _remove_recent_file(self, path):
        remove_recent_file(path)
        self._refresh_recent_menu()
        self.statusBar().showMessage("سند از فهرست اخیر حذف شد", 3000)

    def _clear_recent_files(self):
        clear_recent_files()
        self._refresh_recent_menu()
        self.statusBar().showMessage("فهرست اسناد اخیر پاک شد", 3000)

    def _open_recent_file(self, path):
        if not Path(path).is_file():
            QMessageBox.warning(self, "فایل پیدا نشد", "فایل انتخاب‌شده دیگر در مسیر ثبت‌شده وجود ندارد.")
            self._refresh_recent_menu()
            return False
        if not self._confirm_discard_changes():
            return False
        try:
            self.load_document_file(path)
            return True
        except Exception as error:
            QMessageBox.critical(self, "خطای باز کردن", str(error))
            return False

    def _document_signature(self):
        state_getter = getattr(self.doc, "_state", None)
        if callable(state_getter):
            state = state_getter()
        else:
            # Lightweight test doubles and alternate document providers may
            # expose the public document fields without the history snapshot API.
            state = {
                "name": getattr(self.doc, "name", ""),
                "features": repr(getattr(self.doc, "features", [])),
            }
        return json.dumps(state, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    def _mark_document_saved(self):
        self._saved_signature = self._document_signature()

    def _is_document_modified(self):
        return self._document_signature() != getattr(self, "_saved_signature", self._document_signature())

    def _confirm_discard_changes(self):
        if not self._is_document_modified():
            return True
        answer = QMessageBox.question(
            self, "تغییرات ذخیره‌نشده",
            "این سند تغییرات ذخیره‌نشده دارد. آیا می‌خواهید قبل از ادامه ذخیره کنید؟",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard |
            QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save)
        if answer == QMessageBox.StandardButton.Save:
            return self.save_document()
        return answer == QMessageBox.StandardButton.Discard

    def close_document(self):
        if not self._confirm_discard_changes():
            return False
        if callable(self.return_to_welcome):
            self.return_to_welcome()
            return True
        # Standalone/test windows without an application shell receive a fresh document.
        self.doc = Document()
        self.selected_id = None
        self.selected_ids = []
        self.viewport.set_document(self.doc)
        self._refresh_tree()
        self._mark_document_saved()
        self.statusBar().showMessage("سند بسته شد؛ سند خالی جدید آماده است", 3500)
        return True

    def _render_view_to_printer(self, printer):
        painter = QPainter(printer)
        if not painter.isActive():
            return False
        page = printer.pageRect(QPrinter.Unit.DevicePixel)
        source = self.viewport.rect()
        if source.width() <= 0 or source.height() <= 0:
            painter.end()
            return False
        scale = min(page.width() / source.width(), page.height() / source.height())
        painter.translate(page.x() + (page.width() - source.width() * scale) / 2,
                          page.y() + (page.height() - source.height() * scale) / 2)
        painter.scale(scale, scale)
        self.viewport.render(painter)
        painter.end()
        return True

    def print_view(self):
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        dialog = QPrintDialog(printer, self)
        if dialog.exec() != QPrintDialog.DialogCode.Accepted:
            return
        if self._render_view_to_printer(printer):
            self.statusBar().showMessage("نمای فعلی برای چاپ ارسال شد", 4000)
        else:
            QMessageBox.warning(self, "چاپ", "امکان آماده‌سازی نمای فعلی برای چاپ وجود نداشت.")

    def export_view_pdf(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "خروجی PDF از نمای فعلی", "", "PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(path)
        if self._render_view_to_printer(printer):
            self.statusBar().showMessage(f"گزارش PDF ذخیره شد: {path}", 5000)
        else:
            QMessageBox.warning(self, "خروجی PDF", "امکان تولید PDF وجود نداشت.")
    def _build_command_manager(self):
        tabs=QTabWidget(); tabs.setMaximumHeight(112)
        home=QWidget(); row=QHBoxLayout(home); row.setAlignment(Qt.AlignmentFlag.AlignRight)
        for label,fn in [("مکعب مستطیل",self.add_box),("Pad",self.add_extrude),("Pocket",self.add_pocket),("Hole",self.add_hole),("Revolve",self.add_revolve),("Loft",self.add_loft),("Fillet",self.add_fillet),("Chamfer",self.add_chamfer),("الگوی خطی",self.add_linear_pattern),("قرینه‌سازی",self.add_mirror),("ویرایش ابعاد",self.edit_selected),("حذف ویژگی",self.delete_selected)]:
            b=QPushButton(label); b.clicked.connect(fn); row.addWidget(b)
        tabs.addTab(home,"مدل‌سازی")
        sketch=QWidget(); sl=QHBoxLayout(sketch); rect=QPushButton("مستطیل XY"); rect.clicked.connect(self.add_rectangle_sketch); circle=QPushButton("دایره XY"); circle.clicked.connect(self.add_circle_sketch); line=QPushButton("خط مستقیم"); line.clicked.connect(self.add_line_sketch); trim=QPushButton("Trim"); trim.clicked.connect(self.trim_selected_sketch); extend=QPushButton("Extend"); extend.clicked.connect(self.extend_selected_sketch); rotate=QPushButton("Rotate"); rotate.clicked.connect(self.rotate_selected_sketch); duplicate=QPushButton("Copy"); duplicate.clicked.connect(self.duplicate_selected_sketch); offset=QPushButton("Offset"); offset.clicked.connect(self.offset_selected_sketch); arc=QPushButton("کمان"); arc.clicked.connect(self.add_arc_sketch); polyline=QPushButton("چندخطی"); polyline.clicked.connect(self.add_polyline_sketch); spline=QPushButton("Spline"); spline.clicked.connect(self.add_spline_sketch); polygon=QPushButton("چندضلعی"); polygon.clicked.connect(self.add_polygon_sketch); ellipse=QPushButton("بیضی"); ellipse.clicked.connect(self.add_ellipse_sketch); sl.addWidget(ellipse); sl.addWidget(spline); sl.addWidget(polygon); sl.addWidget(arc); sl.addWidget(polyline); sl.addWidget(offset); sl.addWidget(duplicate); sl.addWidget(rotate); sl.addWidget(extend); sl.addWidget(trim); sl.addWidget(line); sl.addWidget(rect); sl.addWidget(circle); sl.addWidget(QLabel("ابزارهای ترسیم دوبعدی")); self.grid_toggle=QCheckBox("نمایش شبکه"); self.grid_toggle.setChecked(True); self.grid_toggle.toggled.connect(self.viewport.set_grid_visible); sl.addWidget(self.grid_toggle)
        self.snap_toggle=QCheckBox("جذب به شبکه"); self.snap_toggle.setChecked(False); self.snap_toggle.toggled.connect(self.viewport.set_snap_enabled); sl.addWidget(self.snap_toggle)
        self.grid_spacing=QDoubleSpinBox(); self.grid_spacing.setRange(0.1,10000.0); self.grid_spacing.setDecimals(1); self.grid_spacing.setValue(10.0); self.grid_spacing.setSuffix(" mm"); self.grid_spacing.setToolTip("فاصله خطوط شبکه و گام جذب"); self.grid_spacing.valueChanged.connect(self.viewport.set_grid_spacing); sl.addWidget(self.grid_spacing)
        horizontal=QPushButton("قید افقی"); horizontal.clicked.connect(lambda: self.constrain_selected_line("horizontal")); sl.addWidget(horizontal)
        vertical=QPushButton("قید عمودی"); vertical.clicked.connect(lambda: self.constrain_selected_line("vertical")); sl.addWidget(vertical)
        parallel=QPushButton("قید موازی دو خط"); parallel.clicked.connect(lambda: self.constrain_selected_lines("parallel")); sl.addWidget(parallel)
        perpendicular=QPushButton("قید عمود دو خط"); perpendicular.clicked.connect(lambda: self.constrain_selected_lines("perpendicular")); sl.addWidget(perpendicular)
        tabs.addTab(sketch,"اسکچ")
        view=QWidget(); vl=QHBoxLayout(view); vl.addWidget(QLabel("حالت انتخاب:"))
        edge=QPushButton("انتخاب لبه"); edge.setCheckable(True); edge.setChecked(True)
        face=QPushButton("انتخاب سطح"); face.setCheckable(True)
        edge.clicked.connect(lambda: (face.setChecked(False), self.viewport.set_selection_mode("edge")))
        face.clicked.connect(lambda: (edge.setChecked(False), self.viewport.set_selection_mode("face")))
        clear=QPushButton("پاک‌کردن انتخاب"); clear.clicked.connect(self._clear_topology_selection)
        fit=QPushButton("بازنمایی"); fit.clicked.connect(self.viewport.update)
        for control in (edge, face, clear, fit): vl.addWidget(control)
        tabs.addTab(view,"نمایش")
        measure_tab=QWidget(); measure_layout=QHBoxLayout(measure_tab)
        measure_one=QPushButton("اندازه‌گیری انتخاب"); measure_one.clicked.connect(self.measure_selected_geometry)
        measure_pair=QPushButton("فاصله / زاویه دو انتخاب"); measure_pair.clicked.connect(self.measure_between_selected)
        measure_solid = QPushButton("حجم و خواص بدنه")
        measure_solid.clicked.connect(self.show_solid_geometry_report)
        validate_geometry = QPushButton("اعتبارسنجی هندسه")
        validate_geometry.clicked.connect(self.validate_selected_geometry)
        validate_document = QPushButton("اعتبارسنجی کل مدل")
        validate_document.clicked.connect(self.validate_document_geometry)
        check_interference = QPushButton("بررسی تداخل بدنه‌ها")
        check_interference.clicked.connect(self.check_document_interferences)
        diagnose_history = QPushButton("تشخیص خطاهای تاریخچه مدل")
        diagnose_history.clicked.connect(self.diagnose_document_history)
        measure_layout.addWidget(measure_one); measure_layout.addWidget(measure_pair); measure_layout.addWidget(measure_solid); measure_layout.addWidget(validate_geometry); measure_layout.addWidget(validate_document); measure_layout.addWidget(check_interference); measure_layout.addWidget(diagnose_history)
        measure_layout.addWidget(QLabel("طول لبه، مساحت سطح، فاصله مراکز، زاویه، حجم و ابعاد بدنه"))
        tabs.addTab(measure_tab,"اندازه‌گیری")
        materials=QWidget(); ml=QHBoxLayout(materials)
        assign=QPushButton("اختصاص ماده به قطعه / بدنه")
        assign.clicked.connect(self._assign_material_dialog)
        report=QPushButton("گزارش جرم و مرکز جرم")
        report.clicked.connect(self.show_material_report)
        ml.addWidget(assign); ml.addWidget(report)
        ml.addWidget(QLabel("مواد مهندسی، چگالی سفارشی و گزارش وزن"))
        tabs.addTab(materials,"مواد")
        self.addToolBarBreak(); toolbar=QToolBar("CommandManager"); toolbar.addWidget(tabs); self.addToolBar(toolbar)
    def constrain_selected_lines(self, relation):
        try:
            if len(self.selected_ids) != 2:
                raise ValueError("برای قید موازی یا عمود، دقیقاً دو خط را در درخت طراحی انتخاب کنید.")
            constraint = self.doc.add_line_relation_constraint(
                self.selected_ids[0], self.selected_ids[1], relation)
            self._refresh_tree()
            self.statusBar().showMessage(
                f"قید {'موازی' if relation == 'parallel' else 'عمود'} اعمال شد | شناسه: {constraint['id']}", 4000)
        except Exception as error:
            QMessageBox.warning(self, "خطای قید هندسی", str(error))

    def constrain_selected_line(self, orientation):
        try:
            # Refreshing the feature tree clears its selection and resets
            # self.selected_id. Preserve the target before rebuilding the tree.
            feature_id = self.selected_id
            if not feature_id:
                raise ValueError("ابتدا یک خط Sketch را انتخاب کنید.")
            constraint = self.doc.add_line_orientation_constraint(feature_id, orientation)
            self._refresh_tree()
            self._sketch_selected(feature_id)
            label = "افقی" if orientation == "horizontal" else "عمودی"
            self.statusBar().showMessage(f"قید {label} اعمال شد | شناسه: {constraint['id']}", 4000)
        except Exception as error:
            QMessageBox.warning(self, "خطای قید هندسی", str(error))

    def _build_panels(self):
        self.tree=QTreeWidget(); self.tree.setHeaderLabels(["درخت طراحی"]); self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection); self.tree.itemSelectionChanged.connect(self._tree_selection)
        dock=QDockWidget("FeatureManager | درخت طراحی",self); dock.setWidget(self.tree); dock.setMinimumWidth(210); self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea,dock)
        self.property_panel=QWidget(); layout=QVBoxLayout(self.property_panel)
        self.property_title=QLabel("ویژگی انتخاب‌شده"); self.property_title.setStyleSheet("font-weight:bold;color:#f08a45;"); layout.addWidget(self.property_title)
        group=QGroupBox("ابعاد (میلی‌متر)"); form=QFormLayout(group)
        self.spin={}
        for key,label in [("x","طول X"),("y","عرض Y"),("z","ارتفاع Z"),("center_x","موقعیت X"),("center_y","موقعیت Y"),("elevation","ارتفاع صفحه اسکچ (Z)")]:
            box=QDoubleSpinBox()
            box.setRange(-100000,100000) if key in ("center_x","center_y","elevation") else box.setRange(0,100000)
            box.setDecimals(2); box.setValue(0 if key in ("center_x","center_y") else 50)
            self.spin[key]=box; form.addRow(label,box)
        layout.addWidget(group); apply=QPushButton("اعمال تغییرات"); apply.clicked.connect(self.apply_properties); layout.addWidget(apply); layout.addStretch(1)
        pdock=QDockWidget("PropertyManager | مشخصات",self); pdock.setWidget(self.property_panel); pdock.setMinimumWidth(220); self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea,pdock)
    def _refresh_tree(self):
        self.tree.clear(); root=QTreeWidgetItem(["قطعه اصلی"]); self.tree.addTopLevelItem(root)
        for f in self.doc.features:
            label = f.name
            if f.kind == "imported_step":
                label += "  |  بدنه‌های واردشده از STEP"
            if f.kind in ("sketch_rectangle", "sketch_polygon", "sketch_ellipse"):
                plane = f.parameters.get("plane", "XY")
                elevation = float(f.parameters.get("elevation", 0.0))
                label += f"  |  {plane}  |  Z={elevation:.2f} mm"
            if f.kind == "sketch_polygon":
                label += f"  |  {f.parameters['sides']} ضلع"
            item=QTreeWidgetItem([label]); item.setData(0,Qt.ItemDataRole.UserRole,f.id); root.addChild(item)
        root.setExpanded(True); self.viewport.set_document(self.doc)
    def _tree_selection(self):
        items = self.tree.selectedItems()
        self.selected_ids = [
            item.data(0, Qt.ItemDataRole.UserRole)
            for item in items
            if item.data(0, Qt.ItemDataRole.UserRole)
        ]
        if len(self.selected_ids) > 1:
            self.selected_id = None
            self.viewport.selected_sketch_id = None
            self.property_title.setText(f"{len(self.selected_ids)} ویژگی انتخاب شده")
            self.viewport.update()
            return
        self.selected_id = self.selected_ids[0] if self.selected_ids else None
        if not self.selected_id:
            self.viewport.selected_sketch_id = None
            self.viewport.update()
            return
        f = self.doc.get_feature(self.selected_id)
        self.property_title.setText(f.name)
        self.viewport.selected_sketch_id = (
            f.id if f.kind in ("sketch_line", "sketch_polyline", "sketch_spline", "sketch_arc",
                               "sketch_polygon", "sketch_ellipse", "sketch_rectangle", "sketch_circle")
            else None)
        self.viewport.update()
        for key, value in f.parameters.items():
            if key in self.spin:
                self.spin[key].setValue(value)
        if f.kind == "sketch_rectangle":
            self.spin["z"].setValue(10.0)
        elif f.kind == "sketch_circle":
            self.spin["x"].setValue(f.parameters["x"])
            self.spin["y"].setValue(0.0)
            self.spin["z"].setValue(10.0)
            self.spin["center_x"].setValue(f.parameters.get("center_x", 0.0))
            self.spin["center_y"].setValue(f.parameters.get("center_y", 0.0))
    def _show_sketch_coordinates(self, x, y):
        plane = "XY"
        if self.selected_id:
            try:
                plane = self.doc.get_feature(self.selected_id).parameters.get("plane", "XY")
            except KeyError:
                pass
        self.statusBar().showMessage(
            f"مختصات {plane}: X={x:.2f} mm | Y={y:.2f} mm")

    def _sketch_moved(self, feature_id, delta_x, delta_y):
        try:
            self.doc.translate_sketch(feature_id, delta_x, delta_y)
            self.selected_id = feature_id
            self._refresh_tree()
            self._sketch_selected(feature_id)
            self.statusBar().showMessage(
                f"اسکچ جابه‌جا شد: ΔX={delta_x:.2f} mm، ΔY={delta_y:.2f} mm", 3500)
        except Exception as exc:
            QMessageBox.warning(self, "خطای جابه‌جایی اسکچ", str(exc))

    def _sketch_selected(self, feature_id):
        self.selected_id = feature_id
        self.viewport.selected_sketch_id = feature_id
        matches = self.tree.findItems("", Qt.MatchFlag.MatchContains | Qt.MatchFlag.MatchRecursive, 0)
        for item in matches:
            if item.data(0, Qt.ItemDataRole.UserRole) == feature_id:
                self.tree.setCurrentItem(item)
                break
        feature = self.doc.get_feature(feature_id)
        self.property_title.setText(feature.name)
        self.statusBar().showMessage(f"اسکچ انتخاب شد: {feature.name} | برای ویرایش یا حذف از فرمان‌های بالا استفاده کنید", 5000)
        self.viewport.update()

    def _topology_selection_changed(self, kind, count):
        label = "لبه" if kind == "edge" else "سطح"
        self.statusBar().showMessage(f"{count} {label} انتخاب شده | Ctrl برای انتخاب چندگانه", 5000)

    def _clear_topology_selection(self):
        self.viewport.clear_selection()
        self.statusBar().showMessage("انتخاب هندسی پاک شد", 2500)

    def add_box(self):
        try: f=self.doc.add_box(50,50,50); self._refresh_tree(); self.statusBar().showMessage(f"{f.name} ساخته شد",4000)
        except Exception as e: QMessageBox.warning(self,"خطا",str(e))
    def add_rectangle_sketch(self):
        try:
            center_x, ok = QInputDialog.getDouble(self, "اسکچ مستطیل", "مرکز در راستای X (میلی‌متر):", 0.0, -100000.0, 100000.0, 2)
            if not ok: return
            center_y, ok = QInputDialog.getDouble(self, "اسکچ مستطیل", "مرکز در راستای مختصات دوم (میلی‌متر):", 0.0, -100000.0, 100000.0, 2)
            if not ok: return
            plane, ok = QInputDialog.getItem(self, "صفحه اسکچ", "صفحه مرجع:", ["XY", "XZ", "YZ"], 0, False)
            if not ok: return
            elevation, ok = QInputDialog.getDouble(self, "ارتفاع صفحه اسکچ", "ارتفاع صفحه Z (میلی‌متر):", 0.0, -100000.0, 100000.0, 2)
            if not ok: return
            feature = self.doc.add_sketch_rectangle(40.0, 30.0, center_x, center_y, plane, elevation)
            self._refresh_tree()
            self.statusBar().showMessage(f"{feature.name} ساخته شد", 4000)
        except Exception as e:
            QMessageBox.warning(self, "خطا", str(e))
    def add_line_sketch(self):
        try:
            values = []
            prompts = ("نقطه شروع X (میلی‌متر):", "نقطه شروع Y (میلی‌متر):",
                       "نقطه پایان X (میلی‌متر):", "نقطه پایان Y (میلی‌متر):")
            for prompt in prompts:
                value, accepted = QInputDialog.getDouble(
                    self, "ترسیم خط مستقیم", prompt, 0.0,
                    -100000.0, 100000.0, 2)
                if not accepted:
                    return
                values.append(value)
            plane, accepted = QInputDialog.getItem(
                self, "صفحه اسکچ", "صفحه مرجع:", ["XY", "XZ", "YZ"], 0, False)
            if not accepted:
                return
            elevation, accepted = QInputDialog.getDouble(
                self, "ارتفاع صفحه اسکچ", "ارتفاع صفحه (میلی‌متر):",
                0.0, -100000.0, 100000.0, 2)
            if not accepted:
                return
            feature = self.doc.add_sketch_line(*values, plane=plane,
                                               elevation=elevation)
            self._refresh_tree()
            self.statusBar().showMessage(f"{feature.name} ساخته شد", 4000)
        except Exception as error:
            QMessageBox.warning(self, "خطای ترسیم خط", str(error))

    def add_arc_sketch(self):
        try:
            values = []
            prompts = [("مركز X (مم):", 0.0), ("مركز Y (مم):", 0.0), ("شعاع (مم):", 10.0), ("زاویه شروع (درجه):", 0.0), ("زاویه پایان (درجه):", 90.0)]
            for prompt, default in prompts:
                value, ok = QInputDialog.getDouble(self, "ترسیم کمان", prompt, default, -100000.0, 100000.0, 2)
                if not ok:
                    return
                values.append(value)
            plane, ok = QInputDialog.getItem(self, "صفحه اسکچ", "صفحه مرجع:", ["XY", "XZ", "YZ"], 0, False)
            if not ok:
                return
            elevation, ok = QInputDialog.getDouble(self, "ارتفاع صفحه اسکچ", "ارتفاع صفحه (میلی‌متر):", 0.0, -100000.0, 100000.0, 2)
            if not ok:
                return
            feature = self.doc.add_sketch_arc(*values, plane=plane, elevation=elevation)
            self._refresh_tree()
            self.statusBar().showMessage(f"{feature.name} ساخته شد", 4000)
        except Exception as error:
            QMessageBox.warning(self, "خطای ترسیم کمان", str(error))

    def add_polygon_sketch(self):
        try:
            sides, accepted = QInputDialog.getInt(
                self, "ترسیم چندضلعی", "تعداد ضلع (۳ تا ۱۲۸):", 6, 3, 128)
            if not accepted:
                return
            values = []
            prompts = [
                ("شعاع چندضلعی (میلی‌متر):", 20.0),
                ("مرکز X (میلی‌متر):", 0.0),
                ("مرکز Y (میلی‌متر):", 0.0),
                ("زاویه چرخش (درجه):", 0.0),
            ]
            for prompt, default in prompts:
                value, accepted = QInputDialog.getDouble(
                    self, "ترسیم چندضلعی", prompt, default,
                    -100000.0, 100000.0, 2)
                if not accepted:
                    return
                values.append(value)
            if values[0] <= 0:
                raise ValueError("شعاع چندضلعی باید بزرگ‌تر از صفر باشد.")
            plane, accepted = QInputDialog.getItem(
                self, "صفحه اسکچ", "صفحه مرجع:", ["XY", "XZ", "YZ"], 0, False)
            if not accepted:
                return
            elevation, accepted = QInputDialog.getDouble(
                self, "ارتفاع صفحه اسکچ", "ارتفاع صفحه (میلی‌متر):",
                0.0, -100000.0, 100000.0, 2)
            if not accepted:
                return
            feature = self.doc.add_sketch_polygon(
                sides, values[0], center_x=values[1], center_y=values[2],
                rotation_degrees=values[3], plane=plane, elevation=elevation)
            self._refresh_tree()
            self.statusBar().showMessage(f"{feature.name} ساخته شد", 4000)
        except Exception as error:
            QMessageBox.warning(self, "خطای ترسیم چندضلعی", str(error))

    def add_polyline_sketch(self):
        try:
            count, accepted = QInputDialog.getInt(
                self, "ترسیم چندخطی", "تعداد نقاط (۲ تا ۶۴):", 3, 2, 64)
            if not accepted:
                return
            points = []
            for index in range(count):
                x, ok = QInputDialog.getDouble(
                    self, "ترسیم چندخطی", f"نقطه {index + 1} - مختصات X (میلی‌متر):",
                    0.0, -100000.0, 100000.0, 2)
                if not ok:
                    return
                y, ok = QInputDialog.getDouble(
                    self, "ترسیم چندخطی", f"نقطه {index + 1} - مختصات Y (میلی‌متر):",
                    0.0, -100000.0, 100000.0, 2)
                if not ok:
                    return
                points.append((x, y))
            plane, ok = QInputDialog.getItem(
                self, "صفحه اسکچ", "صفحه مرجع:", ["XY", "XZ", "YZ"], 0, False)
            if not ok:
                return
            elevation, ok = QInputDialog.getDouble(
                self, "ارتفاع صفحه اسکچ", "ارتفاع صفحه (میلی‌متر):",
                0.0, -100000.0, 100000.0, 2)
            if not ok:
                return
            feature = self.doc.add_sketch_polyline(
                points, plane=plane, elevation=elevation)
            self._refresh_tree()
            self.statusBar().showMessage(f"{feature.name} ساخته شد", 4000)
        except Exception as error:
            QMessageBox.warning(self, "خطای ترسیم چندخطی", str(error))


    def trim_selected_sketch(self):
        if not self.selected_id:
            QMessageBox.information(self, "Trim", "ابتدا خطی را از درخت انتخاب کنید.")
            return
        try:
            feature = self.doc.get_feature(self.selected_id)
            if feature.kind != "sketch_line":
                raise ValueError("برای Trim باید یک خط مستقیم اسکچ انتخاب شود.")
            x, ok = QInputDialog.getDouble(
                self, "Trim", "مختصات X نقطه‌ای از بخش موردنظر برای حذف:",
                (float(feature.parameters["start_x"])+float(feature.parameters["end_x"]))/2,
                -100000.0, 100000.0, 3)
            if not ok:
                return
            y, ok = QInputDialog.getDouble(
                self, "Trim", "مختصات Y نقطه‌ای از بخش موردنظر برای حذف:",
                (float(feature.parameters["start_y"])+float(feature.parameters["end_y"]))/2,
                -100000.0, 100000.0, 3)
            if not ok:
                return
            retained = self.doc.trim_sketch_line(feature.id, x, y)
            self.selected_id = retained[0] if retained else None
            self._refresh_tree()
            self.statusBar().showMessage(
                f"Trim انجام شد؛ {len(retained)} بخش خط باقی ماند", 4000)
        except Exception as error:
            QMessageBox.warning(self, "خطای Trim", str(error))

    def extend_selected_sketch(self):
        try:
            if not self.selected_id:
                raise ValueError("ابتدا خطی را از درخت انتخاب کنید.")
            line = self.doc.get_feature(self.selected_id)
            if line.kind != "sketch_line":
                raise ValueError("برای Extend باید خط مستقیم انتخاب شود.")
            candidates = [f for f in self.doc.features
                          if f.kind == "sketch_line" and f.id != line.id
                          and f.parameters.get("plane", "XY") == line.parameters.get("plane", "XY")
                          and abs(float(f.parameters.get("elevation", 0.0))-float(line.parameters.get("elevation", 0.0))) <= 1e-8]
            if not candidates:
                raise ValueError("خط هدف هم‌صفحه‌ای برای امتداد وجود ندارد.")
            target, ok = QInputDialog.getItem(
                self, "Extend", "خط هدف را انتخاب کنید:",
                [f"{f.name} [{f.id}]" for f in candidates], 0, False)
            if not ok:
                return
            target_feature = candidates[[f"{f.name} [{f.id}]" for f in candidates].index(target)]
            endpoint, ok = QInputDialog.getItem(
                self, "Extend", "کدام انتهای خط امتداد یابد؟",
                ["end", "start"], 0, False)
            if not ok:
                return
            self.doc.extend_sketch_line(line.id, endpoint, target_feature.id)
            self._refresh_tree()
            self.statusBar().showMessage("امتداد خط تا محل تقاطع انجام شد", 4000)
        except Exception as error:
            QMessageBox.warning(self, "خطای Extend", str(error))

    def offset_selected_sketch(self):
        try:
            if not self.selected_id:
                raise ValueError("برای Offset دقیقاً یک پروفایل بسته را انتخاب کنید.")
            distance, accepted = QInputDialog.getDouble(
                self, "Offset Sketch", "فاصله Offset (میلی‌متر):",
                5.0, -100000.0, 100000.0, 3)
            if not accepted:
                return
            result = self.doc.offset_sketch(self.selected_id, distance)
            self.selected_id = result.id
            self._refresh_tree()
            self._sketch_selected(result.id)
            self.statusBar().showMessage("پروفایل Offset مستقل ساخته شد", 4000)
        except Exception as error:
            QMessageBox.warning(self, "خطای Offset", str(error))

    def rotate_selected_sketch(self):
        try:
            if not self.selected_id:
                raise ValueError("ابتدا یک جزء Sketch را انتخاب کنید.")
            angle, ok = QInputDialog.getDouble(
                self, "Rotate", "زاویه چرخش (درجه):", 90.0, -36000.0, 36000.0, 2)
            if not ok:
                return
            self.doc.rotate_sketch(self.selected_id, angle)
            self._refresh_tree()
            self.statusBar().showMessage("چرخش Sketch انجام شد", 4000)
        except Exception as error:
            QMessageBox.warning(self, "خطای Rotate", str(error))

    def duplicate_selected_sketch(self):
        try:
            if not self.selected_id:
                raise ValueError("ابتدا یک جزء Sketch را انتخاب کنید.")
            dx, ok = QInputDialog.getDouble(
                self, "Copy Sketch", "جابجایی نسخه در X (میلی‌متر):",
                30.0, -100000.0, 100000.0, 2)
            if not ok:
                return
            dy, ok = QInputDialog.getDouble(
                self, "Copy Sketch", "جابجایی نسخه در Y (میلی‌متر):",
                0.0, -100000.0, 100000.0, 2)
            if not ok:
                return
            clone = self.doc.duplicate_sketch(self.selected_id, dx, dy)
            self.selected_id = clone.id
            self._refresh_tree()
            self.statusBar().showMessage("نسخه مستقل Sketch ساخته شد", 4000)
        except Exception as error:
            QMessageBox.warning(self, "خطای کپی Sketch", str(error))

    def add_spline_sketch(self):
        try:
            count, accepted = QInputDialog.getInt(
                self, "ترسیم منحنی آزاد", "تعداد نقاط کنترل (۳ تا ۶۴):", 4, 3, 64)
            if not accepted:
                return
            points = []
            for index in range(count):
                x, ok = QInputDialog.getDouble(
                    self, "ترسیم منحنی آزاد", f"نقطه {index+1} - X (میلی‌متر):",
                    0.0, -100000.0, 100000.0, 2)
                if not ok:
                    return
                y, ok = QInputDialog.getDouble(
                    self, "ترسیم منحنی آزاد", f"نقطه {index+1} - Y (میلی‌متر):",
                    0.0, -100000.0, 100000.0, 2)
                if not ok:
                    return
                points.append((x, y))
            plane, ok = QInputDialog.getItem(
                self, "صفحه اسکچ", "صفحه مرجع:", ["XY", "XZ", "YZ"], 0, False)
            if not ok:
                return
            elevation, ok = QInputDialog.getDouble(
                self, "ارتفاع صفحه اسکچ", "ارتفاع صفحه (میلی‌متر):",
                0.0, -100000.0, 100000.0, 2)
            if not ok:
                return
            feature = self.doc.add_sketch_spline(points, plane=plane, elevation=elevation)
            self._refresh_tree()
            self.statusBar().showMessage(f"{feature.name} ساخته شد", 4000)
        except Exception as error:
            QMessageBox.warning(self, "خطای ترسیم منحنی آزاد", str(error))

    def add_ellipse_sketch(self):
        try:
            values = []
            prompts = [
                ("شعاع اصلی X (میلی‌متر):", 20.0),
                ("شعاع اصلی Y (میلی‌متر):", 10.0),
                ("مرکز X (میلی‌متر):", 0.0),
                ("مرکز Y (میلی‌متر):", 0.0),
                ("زاویه چرخش (درجه):", 0.0),
            ]
            for prompt, default in prompts:
                value, accepted = QInputDialog.getDouble(
                    self, "ترسیم بیضی", prompt, default,
                    -100000.0, 100000.0, 2)
                if not accepted:
                    return
                values.append(value)
            if values[0] <= 0 or values[1] <= 0:
                raise ValueError("هر دو شعاع بیضی باید بزرگ‌تر از صفر باشند.")
            plane, accepted = QInputDialog.getItem(
                self, "صفحه اسکچ", "صفحه مرجع:", ["XY", "XZ", "YZ"], 0, False)
            if not accepted:
                return
            elevation, accepted = QInputDialog.getDouble(
                self, "ارتفاع صفحه اسکچ", "ارتفاع صفحه (میلی‌متر):",
                0.0, -100000.0, 100000.0, 2)
            if not accepted:
                return
            feature = self.doc.add_sketch_ellipse(
                values[0], values[1], center_x=values[2], center_y=values[3],
                rotation_degrees=values[4], plane=plane, elevation=elevation)
            self._refresh_tree()
            self.statusBar().showMessage(f"{feature.name} ساخته شد", 4000)
        except Exception as error:
            QMessageBox.warning(self, "خطای ترسیم بیضی", str(error))

    def add_circle_sketch(self):
        try:
            center_x, ok = QInputDialog.getDouble(self, "اسکچ دایره", "مرکز در راستای X (میلی‌متر):", 0.0, -100000.0, 100000.0, 2)
            if not ok: return
            center_y, ok = QInputDialog.getDouble(self, "اسکچ دایره", "مرکز در راستای Y (میلی‌متر):", 0.0, -100000.0, 100000.0, 2)
            if not ok: return
            f=self.doc.add_sketch_circle(5.0, center_x, center_y); self._refresh_tree(); self.statusBar().showMessage(f"{f.name} ساخته شد",4000)
        except Exception as e: QMessageBox.warning(self,"خطا",str(e))
    def add_extrude(self):
        if not self.selected_id:
            QMessageBox.information(self, "Pad", "ابتدا اسکچ مستطیلی را از درخت انتخاب کنید.")
            return
        try:
            sketch = self.doc.get_feature(self.selected_id)
            if sketch.kind not in ("sketch_rectangle", "sketch_polygon", "sketch_ellipse"):
                raise ValueError("برای Pad باید اسکچ بسته مستطیلی یا چندضلعی انتخاب شود.")
            feature = self.doc.add_extrude(sketch.id, self.spin["z"].value())
            self._refresh_tree()
            self.statusBar().showMessage(f"{feature.name} ایجاد شد", 4000)
        except Exception as e:
            QMessageBox.warning(self, "خطای Pad", str(e))
    def add_loft(self):
        if not self.selected_id:
            QMessageBox.information(self, "Loft", "ابتدا اولین اسکچ مستطیلی را از درخت انتخاب کنید.")
            return
        try:
            first = self.doc.get_feature(self.selected_id)
            if first.kind != "sketch_rectangle":
                raise ValueError("برای Loft باید اسکچ مستطیلی انتخاب شود.")
            candidates = [f for f in self.doc.features if f.kind == "sketch_rectangle" and f.id != first.id and f.parameters.get("plane", "XY") == "XY"]
            if not candidates:
                raise ValueError("ابتدا حداقل یک اسکچ مستطیلی دیگر روی صفحه XY بسازید.")
            labels = [f.name + " | Z=" + str(f.parameters.get("elevation", 0.0)) for f in candidates]
            chosen, ok = QInputDialog.getItem(self, "مقاطع Loft", "مقطع دوم را انتخاب کنید:", labels, 0, False)
            if not ok: return
            second = candidates[labels.index(chosen)]
            feature = self.doc.add_loft([first.id, second.id])
            self._refresh_tree()
            self.statusBar().showMessage(str(feature.name) + " ساخته شد", 4000)
        except Exception as e:
            QMessageBox.warning(self, "خطای Loft", str(e))

    def add_revolve(self):
        if not self.selected_id:
            QMessageBox.information(self, "Revolve", "ابتدا اسکچ مستطیلی را از درخت انتخاب کنید.")
            return
        try:
            sketch = self.doc.get_feature(self.selected_id)
            feature = self.doc.add_revolve(sketch.id)
            self._refresh_tree()
            self.statusBar().showMessage(f"{feature.name} ایجاد شد | دوران ۳۶۰ درجه", 4000)
        except Exception as e:
            QMessageBox.warning(self, "خطای Revolve", str(e))

    def add_fillet(self):
        value, accepted = QInputDialog.getDouble(
            self, "Fillet", "شعاع گردی لبه‌ها (میلی‌متر):", 2.0, 0.01, 10000.0, 2)
        if not accepted:
            return
        try:
            target = self.viewport.selected_edge_target
            feature = self.doc.add_fillet(
                value,
                edge_references=target["references"] if target else None,
                target_id=target["feature_id"] if target else None,
                target_body_index=target["body_index"] if target else 0,
            )
            self._refresh_tree()
            self.statusBar().showMessage(f"{feature.name} به تاریخچه اضافه شد", 4000)
        except Exception as e:
            QMessageBox.warning(self, "خطای Fillet", str(e))

    def add_chamfer(self):
        value, accepted = QInputDialog.getDouble(
            self, "Chamfer", "فاصله پخ (میلی‌متر):", 1.0, 0.01, 10000.0, 2)
        if not accepted:
            return
        try:
            target = self.viewport.selected_edge_target
            feature = self.doc.add_chamfer(
                value,
                edge_references=target["references"] if target else None,
                target_id=target["feature_id"] if target else None,
                target_body_index=target["body_index"] if target else 0,
            )
            self._refresh_tree()
            self.statusBar().showMessage(f"{feature.name} به تاریخچه اضافه شد", 4000)
        except Exception as e:
            QMessageBox.warning(self, "خطای Chamfer", str(e))

    def add_pocket(self):
        if not self.selected_id:
            QMessageBox.information(self,"Pocket","ابتدا اسکچ مستطیلی را از درخت انتخاب کنید."); return
        try:
            sketch = self.doc.get_feature(self.selected_id)
            if sketch.kind != "sketch_rectangle":
                raise ValueError("برای Pocket باید اسکچ مستطیلی انتخاب شود.")
            feature = self.doc.add_pocket(sketch.id, self.spin["z"].value())
            self._refresh_tree(); self.statusBar().showMessage(f"{feature.name} ایجاد شد",4000)
        except Exception as e:
            QMessageBox.warning(self,"خطای Pocket",str(e))
    def add_hole(self):
        if not self.selected_id:
            QMessageBox.information(self,"Hole","ابتدا اسکچ دایره‌ای را از درخت انتخاب کنید."); return
        try:
            sketch = self.doc.get_feature(self.selected_id)
            if sketch.kind != "sketch_circle":
                raise ValueError("برای Hole باید اسکچ دایره‌ای انتخاب شود.")
            feature = self.doc.add_hole(sketch.id, self.spin["z"].value())
            self._refresh_tree(); self.statusBar().showMessage(f"{feature.name} ایجاد شد",4000)
        except Exception as e:
            QMessageBox.warning(self,"خطای Hole",str(e))
    def add_linear_pattern(self):
        count, ok = QInputDialog.getInt(self, "Linear Pattern", "تعداد نمونه‌ها:", 3, 2, 100)
        if not ok: return
        spacing, ok = QInputDialog.getDouble(self, "Linear Pattern", "فاصله در راستای X (میلی‌متر):", 60.0, 0.01, 100000.0, 2)
        if not ok: return
        try:
            target = self.viewport.selected_face_target or self.viewport.selected_edge_target
            feature = self.doc.add_linear_pattern(
                count, spacing,
                target_id=target["feature_id"] if target else None,
                target_body_index=target["body_index"] if target else 0,
            )
            self._refresh_tree()
            self.statusBar().showMessage(f"{feature.name} ایجاد شد", 4000)
        except Exception as e:
            QMessageBox.warning(self, "خطای الگوی خطی", str(e))

    def add_mirror(self):
        try:
            target = self.viewport.selected_face_target or self.viewport.selected_edge_target
            feature = self.doc.add_mirror(
                target_id=target["feature_id"] if target else None,
                target_body_index=target["body_index"] if target else 0,
            )
            self._refresh_tree()
            self.statusBar().showMessage(f"{feature.name} ایجاد شد", 4000)
        except Exception as e:
            QMessageBox.warning(self, "خطای قرینه‌سازی", str(e))

    @staticmethod
    def _format_measurement_report(report):
        labels = {"edge_length": "طول لبه", "face_area": "مساحت سطح", "center_distance": "فاصله مستقیم مراکز", "edge_angle": "زاویه بین لبه‌ها"}
        units = {"mm": "میلی‌متر", "mm^2": "میلی‌متر مربع", "deg": "درجه"}
        precision = 3 if report.get("unit") == "mm^2" else 4
        return f"{labels.get(report.get('kind'), 'اندازه‌گیری')}: {report.get('value', 0):,.{precision}f} {units.get(report.get('unit'), report.get('unit', ''))}"

    def _selected_measurement_context(self, kind):
        selected = self.viewport.selected_edges if kind == "edge" else self.viewport.selected_faces
        if not selected: raise ValueError("ابتدا یک لبه یا سطح را در محیط سه‌بعدی انتخاب کنید.")
        target = self.viewport.selected_edge_target if kind == "edge" else self.viewport.selected_face_target
        if target is None: raise ValueError("انتخاب هندسی معتبر نیست.")
        sources = getattr(self.viewport.kernel, "last_rebuild_body_sources", [])
        shape_index = next((i for i, source in enumerate(sources) if source.get("feature_id") == target["feature_id"] and source.get("body_index") == target["body_index"]), None)
        if shape_index is None or shape_index >= len(self.viewport._solid_shapes): raise ValueError("بدنه انتخاب‌شده پیدا نشد؛ انتخاب را تازه‌سازی کنید.")
        return self.viewport._solid_shapes[shape_index], target["references"]


    @staticmethod
    def _format_solid_geometry_report(report, body_number=None):
        box = report.get("bounding_box_mm") or {}
        center = report.get("center_of_mass_mm")
        lines = []
        prefix = f"بدنه {body_number}: " if body_number is not None else ""
        lines.append(f"{prefix}حجم: {report['volume_mm3']:,.3f} میلی‌متر مکعب")
        lines.append(f"مساحت کل: {report['surface_area_mm2']:,.3f} میلی‌متر مربع")
        if center is not None:
            lines.append("مرکز هندسی: " + ", ".join(f"{float(v):,.3f}" for v in center) + " mm")
        if box:
            lines.append("ابعاد جعبه محاطی: " + " × ".join(
                f"{float(box[key]):,.3f}" for key in ("x", "y", "z")) + " mm")
        return "\n".join(lines)

    def show_solid_geometry_report(self):
        try:
            target = self.viewport.selected_face_target or self.viewport.selected_edge_target
            feature_id = target["feature_id"] if target else self.selected_id
            if not feature_id:
                raise ValueError("ابتدا یک قطعه یا بدنه را از محیط سه‌بعدی یا درخت طراحی انتخاب کنید.")
            sources = getattr(self.viewport.kernel, "last_rebuild_body_sources", [])
            selected = []
            for index, source in enumerate(sources):
                if source.get("feature_id") != feature_id:
                    continue
                if target and source.get("body_index") != target["body_index"]:
                    continue
                if index < len(self.viewport._solid_shapes):
                    selected.append((source.get("body_index", 0), self.viewport._solid_shapes[index]))
            if not selected:
                raise ValueError("بدنه انتخاب‌شده پیدا نشد؛ مدل را بازسازی و دوباره انتخاب کنید.")
            reports = []
            for body_index, shape in selected:
                report = self.viewport.kernel.mass_properties(shape)
                reports.append(self._format_solid_geometry_report(report, body_index + 1))
            QMessageBox.information(self, "خواص هندسی بدنه", "\n\n".join(reports))
        except Exception as error:
            QMessageBox.warning(self, "اندازه‌گیری حجم", str(error))

    @staticmethod
    def _format_geometry_validation_report(report, body_number=None):
        prefix = f"بدنه {body_number}: " if body_number is not None else ""
        lines = [
            f"{prefix}وضعیت: {'معتبر' if report.get('is_valid') else 'نامعتبر'}",
            f"تعداد حجم بسته: {report.get('solid_count', 0)}",
            f"تعداد پوسته: {report.get('shell_count', 0)}",
            f"تعداد سطح: {report.get('face_count', 0)}",
            f"تعداد لبه: {report.get('edge_count', 0)}",
            f"حجم: {report.get('volume', 0.0):,.3f} mm³",
            f"مساحت: {report.get('surface_area', 0.0):,.3f} mm²",
        ]
        bounds = report.get("bounding_box") or {}
        if bounds.get("size") is not None:
            lines.append("ابعاد: " + " × ".join(f"{float(v):,.3f}" for v in bounds["size"]) + " mm")
        issues = report.get("issues") or []
        lines.append("موارد قابل بررسی:")
        lines.extend(f"• {issue}" for issue in issues) if issues else lines.append("• موردی گزارش نشد.")
        return "\n".join(lines)

    def validate_document_geometry(self):
        try:
            shapes = list(self.viewport.kernel.rebuild_document(self.doc))
            sources = list(getattr(self.viewport.kernel, "last_rebuild_body_sources", []))
            if len(shapes) != len(sources):
                raise RuntimeError("ردیابی منشأ بدنه‌ها با هندسه بازسازی‌شده هم‌خوانی ندارد.")
            if not shapes:
                raise ValueError("مدل هیچ بدنه‌ای برای اعتبارسنجی ندارد.")
            report = self.viewport.kernel.validate_shapes(shapes)
            invalid = set(report["invalid_indices"])
            lines = [
                f"تعداد بدنه‌ها: {report['shape_count']}",
                f"بدنه‌های معتبر: {report['shape_count'] - len(invalid)}",
                f"بدنه‌های نامعتبر: {len(invalid)}",
                f"نتیجه کلی: {'معتبر' if report['is_valid'] else 'نیازمند بررسی'}",
                "",
            ]
            for index, (shape_report, source) in enumerate(zip(report["shapes"], sources)):
                feature = self.doc.get_feature(source["feature_id"])
                state = "معتبر" if shape_report["is_valid"] else "نامعتبر"
                lines.append(f"{index + 1}. {feature.name} | بدنه {source['body_index'] + 1}: {state}")
                for issue in shape_report["issues"]:
                    lines.append(f"   • {issue}")
            QMessageBox.information(self, "گزارش اعتبارسنجی کل مدل", "\n".join(lines))
        except Exception as error:
            QMessageBox.warning(self, "اعتبارسنجی کل مدل", str(error))

    def diagnose_document_history(self):
        try:
            report = self.doc.validate_history()
            lines = [
                f"تعداد ویژگی‌ها: {report['feature_count']}",
                f"تعداد خطاهای تاریخچه: {report['issue_count']}",
                f"نتیجه: {'تاریخچه پارامتریک سالم است' if report['is_valid'] else 'نیازمند اصلاح'}",
                "",
            ]
            for index, issue in enumerate(report["issues"], 1):
                lines.append(f"{index}. {issue['feature_name']} [{issue['code']}]")
                lines.append(f"   {issue['message']}")
            if report["is_valid"]:
                lines.append("هیچ شناسه تکراری، مرجع مفقود، ترتیب وابستگی نامعتبر یا شماره بدنه نامعتبر پیدا نشد.")
            QMessageBox.information(self, "تشخیص خطاهای تاریخچه مدل", "\n".join(lines))
        except Exception as error:
            QMessageBox.warning(self, "تشخیص خطاهای تاریخچه مدل", str(error))

    def check_document_interferences(self):
        try:
            shapes = list(self.viewport.kernel.rebuild_document(self.doc))
            sources = list(getattr(self.viewport.kernel, "last_rebuild_body_sources", []))
            if len(shapes) != len(sources):
                raise RuntimeError("ردیابی منشأ بدنه‌ها با هندسه بازسازی‌شده هم‌خوانی ندارد.")
            if len(shapes) < 2:
                raise ValueError("برای بررسی تداخل، حداقل دو بدنه لازم است.")
            report = self.viewport.kernel.check_interferences(shapes)
            lines = [
                f"تعداد بدنه‌ها: {report['body_count']}",
                f"تعداد جفت‌های بررسی‌شده: {report['pair_count']}",
                f"تعداد تداخل‌های حجمی: {report['interference_count']}",
                f"نتیجه: {'تداخل پیدا شد' if report['has_interference'] else 'بدون تداخل حجمی'}",
                "",
            ]
            for index, pair in enumerate(report["interferences"], 1):
                first = sources[pair["first_index"]]
                second = sources[pair["second_index"]]
                first_feature = self.doc.get_feature(first["feature_id"])
                second_feature = self.doc.get_feature(second["feature_id"])
                lines.append(
                    f"{index}. {first_feature.name} (بدنه {first['body_index'] + 1}) "
                    f"با {second_feature.name} (بدنه {second['body_index'] + 1})"
                )
                lines.append(f"   حجم اشتراک: {pair['overlap_volume_mm3']:,.6f} mm³")
            if not report["interferences"]:
                lines.append("هیچ اشتراک حجمی بیش از تلرانس گزارش نشد؛ تماس سطحی/لبه‌ای تداخل حجمی محسوب نمی‌شود.")
            QMessageBox.information(self, "گزارش بررسی تداخل", "\\n".join(lines))
        except Exception as error:
            QMessageBox.warning(self, "بررسی تداخل", str(error))

    def validate_selected_geometry(self):
        try:
            target = self.viewport.selected_face_target or self.viewport.selected_edge_target
            feature_id = target["feature_id"] if target else self.selected_id
            if not feature_id:
                raise ValueError("ابتدا یک قطعه یا بدنه را از محیط سه‌بعدی یا درخت طراحی انتخاب کنید.")
            sources = getattr(self.viewport.kernel, "last_rebuild_body_sources", [])
            selected = []
            for index, source in enumerate(sources):
                if source.get("feature_id") != feature_id:
                    continue
                if target and source.get("body_index") != target["body_index"]:
                    continue
                if index < len(self.viewport._solid_shapes):
                    selected.append((source.get("body_index", 0), self.viewport._solid_shapes[index]))
            if not selected:
                raise ValueError("بدنه انتخاب‌شده پیدا نشد؛ مدل را بازسازی و دوباره انتخاب کنید.")
            reports = [
                self._format_geometry_validation_report(
                    self.viewport.kernel.validate_shape(shape), body_index + 1)
                for body_index, shape in selected
            ]
            QMessageBox.information(self, "اعتبارسنجی هندسه", "\n\n".join(reports))
        except Exception as error:
            QMessageBox.warning(self, "اعتبارسنجی هندسه", str(error))

    def measure_selected_geometry(self):
        try:
            kind = self.viewport.selection_mode
            shape, refs = self._selected_measurement_context(kind)
            if len(refs) != 1: raise ValueError("برای اندازه‌گیری تکی، دقیقاً یک لبه یا سطح انتخاب کنید.")
            report = measure_edge(self.viewport.kernel, shape, refs[0]) if kind == "edge" else measure_face(self.viewport.kernel, shape, refs[0])
            QMessageBox.information(self, "نتیجه اندازه‌گیری", self._format_measurement_report(report))
        except Exception as error: QMessageBox.warning(self, "اندازه‌گیری", str(error))

    def measure_between_selected(self):
        try:
            kind = self.viewport.selection_mode
            shape, refs = self._selected_measurement_context(kind)
            if len(refs) != 2: raise ValueError("دقیقاً دو لبه یا دو سطح هم‌نوع انتخاب کنید؛ Ctrl را نگه دارید.")
            report = measure_edge_angle(self.viewport.kernel, shape, refs[0], refs[1]) if kind == "edge" else measure_center_distance(self.viewport.kernel, shape, refs[0], refs[1], kind="face")
            QMessageBox.information(self, "نتیجه اندازه‌گیری", self._format_measurement_report(report))
        except Exception as error: QMessageBox.warning(self, "اندازه‌گیری", str(error))
    def assign_material_to_selected(self, material=None, density_kg_m3=None):
        """Apply a preset/custom density to the selected feature or STEP body."""
        target = self.viewport.selected_face_target or self.viewport.selected_edge_target
        feature_id = target["feature_id"] if target else self.selected_id
        if not feature_id:
            raise ValueError("ابتدا یک قطعه یا بدنه را از درخت یا محیط سه‌بعدی انتخاب کنید.")
        feature = self.doc.get_feature(feature_id)
        body_index = target["body_index"] if target and feature.kind == "imported_step" else None
        self.doc.set_material(
            feature_id, material=material, density_kg_m3=density_kg_m3,
            body_index=body_index)
        self._refresh_tree()
        scope = f"بدنه شماره {body_index + 1}" if body_index is not None else "کل قطعه"
        self.statusBar().showMessage(f"ماده {scope} به‌روزرسانی شد", 4000)
        return feature_id, body_index

    def _assign_material_dialog(self):
        try:
            options = [f"{item.name} ({item.density_kg_m3:g} kg/m³)" for item in list_materials()]
            options += ["چگالی سفارشی...", "حذف تخصیص ماده"]
            choice, accepted = QInputDialog.getItem(
                self, "تخصیص ماده", "ماده موردنظر را انتخاب کنید:", options, 0, False)
            if not accepted:
                return
            if choice == "حذف تخصیص ماده":
                self.assign_material_to_selected()
            elif choice == "چگالی سفارشی...":
                density, accepted = QInputDialog.getDouble(
                    self, "چگالی سفارشی", "چگالی (kg/m³):",
                    7850.0, 0.000001, 1000000000.0, 3)
                if accepted:
                    self.assign_material_to_selected(density_kg_m3=density)
            else:
                index = options.index(choice)
                self.assign_material_to_selected(material=list_materials()[index].key)
        except Exception as e:
            QMessageBox.warning(self, "خطای تخصیص ماده", str(e))

    @staticmethod
    def _format_material_report(report):
        lines = [
            f"تعداد بدنه‌ها: {report.get('body_count', 0)}",
            f"حجم کل: {report.get('volume_mm3', 0.0):,.3f} mm³",
            f"مساحت کل: {report.get('surface_area_mm2', 0.0):,.3f} mm²",
        ]
        center = report.get("center_of_mass_mm")
        if center is not None:
            lines.append("مرکز جرم (mm): " + ", ".join(f"{value:.3f}" for value in center))
        else:
            lines.append("مرکز جرم وزنی: در دسترس نیست؛ ابتدا برای همه بدنه‌ها ماده تعیین کنید.")
        if "mass_kg" in report:
            lines.append(f"جرم کل: {report['mass_kg']:,.6f} kg")
        else:
            lines.append(f"بدون تخصیص ماده: {report.get('unassigned_body_count', 0)} بدنه")
            lines.append("جرم کل محاسبه نشده است؛ برای همه بدنه‌ها ماده یا چگالی تعیین کنید.")
        lines.append("")
        lines.append("جزئیات بدنه‌ها:")
        for body in report.get("bodies", []):
            label = body.get("material") or "چگالی سفارشی" if "density_kg_m3" in body else "بدون ماده"
            if "mass_kg" in body:
                lines.append(
                    f"• {body.get('feature_name', 'قطعه')} | بدنه {body.get('body_index', 0) + 1}: "
                    f"{label} | {body['mass_kg']:.6f} kg | "
                    f"{body['density_kg_m3']:g} kg/m³")
            else:
                lines.append(
                    f"• {body.get('feature_name', 'قطعه')} | بدنه {body.get('body_index', 0) + 1}: {label}")
        return "\n".join(lines)

    def show_material_report(self):
        try:
            report = self.viewport.kernel.document_mass_properties(self.doc)
            QMessageBox.information(
                self, "گزارش جرم و مواد",
                self._format_material_report(report))
        except Exception as e:
            QMessageBox.warning(self, "خطای گزارش جرم", str(e))

    def edit_selected(self):
        if not self.selected_id: QMessageBox.information(self,"انتخاب ویژگی","ابتدا یک ویژگی را از درخت انتخاب کنید."); return
        self.apply_properties()
    def apply_properties(self):
        if not self.selected_id: return
        try:
            self.doc.update_feature(self.selected_id,{k:v.value() for k,v in self.spin.items()}); self._refresh_tree(); self.statusBar().showMessage("ویژگی بازسازی شد",3000)
        except Exception as e: QMessageBox.warning(self,"خطا",str(e))
    def delete_selected(self):
        selected = list(self.selected_ids) if len(self.selected_ids) > 1 else (
            [self.selected_id] if self.selected_id else [])
        if not selected:
            return
        try:
            removed_ids = []
            for feature_id in selected:
                if any(feature.id == feature_id for feature in self.doc.features):
                    removed_ids.extend(self.doc.delete_feature(feature_id))
            self.selected_id = None
            self.selected_ids = []
            self._refresh_tree()
            self.statusBar().showMessage(
                f"{len(set(removed_ids))} ویژگی و وابستگی‌های آن حذف شد", 3500)
        except Exception as e:
            QMessageBox.warning(self, "خطای حذف", str(e))
    def undo(self):
        if self.doc.undo(): self.selected_id=None; self._refresh_tree(); self.statusBar().showMessage("واگرد انجام شد",2500)
    def redo(self):
        if self.doc.redo(): self.selected_id=None; self._refresh_tree(); self.statusBar().showMessage("ازنو انجام شد",2500)
    def new_document(self):
        if not self._confirm_discard_changes():
            return False
        self.doc = Document()
        self.selected_id = None
        self.selected_ids = []
        self._refresh_tree()
        self._mark_document_saved()
        self.statusBar().showMessage("قطعه جدید ایجاد شد", 3000)
        return True

    def _choose_project_save_path(self, title):
        path, _ = QFileDialog.getSaveFileName(
            self, title, "", "EBRA CAD (*.fcd)")
        if not path:
            return None
        if Path(path).suffix.lower() != ".fcd":
            path += ".fcd"
        return str(Path(path).expanduser().resolve())

    def save_document(self):
        if not self.doc.file_path:
            return self.save_as()
        try:
            self.doc.save(self.doc.file_path)
            record_recent_file(self.doc.file_path)
            self._mark_document_saved()
            self.statusBar().showMessage("سند ذخیره شد", 3000)
            return True
        except Exception as error:
            QMessageBox.critical(self, "خطای ذخیره", str(error))
            return False

    def save_as(self):
        path = self._choose_project_save_path("ذخیره پروژه EBRA CAD با نام جدید")
        if not path:
            return False
        try:
            self.doc.save(path)
            record_recent_file(path)
            self._mark_document_saved()
            self.statusBar().showMessage("پروژه با نام جدید ذخیره شد", 3000)
            return True
        except Exception as error:
            QMessageBox.critical(self, "خطای ذخیره با نام", str(error))
            return False

    def save_copy(self):
        path = self._choose_project_save_path("ذخیره یک نسخه از پروژه")
        if not path:
            return False
        try:
            self.doc.save(path, update_file_path=False)
            self.statusBar().showMessage("نسخه کپی ذخیره شد؛ سند فعال تغییر نکرد", 3500)
            return True
        except Exception as error:
            QMessageBox.critical(self, "خطای ذخیره نسخه", str(error))
            return False

    def save_all_documents(self):
        # The current workspace owns one active document. Keep this command
        # truthful and ready to expand when multi-document tabs are implemented.
        return self.save_document()
    def export_step(self):
        path,_=QFileDialog.getSaveFileName(self,"خروجی مدل سه‌بعدی","","STEP (*.step *.stp)")
        if not path: return
        if not path.lower().endswith((".step",".stp")): path += ".step"
        try:
            self.viewport.kernel.export_step(self.doc,path)
            self.statusBar().showMessage("فایل STEP با هندسه دقیق ذخیره شد",5000)
            QMessageBox.information(self,"خروجی STEP","فایل STEP با موفقیت ساخته شد.")
        except Exception as e:
            QMessageBox.critical(self,"خطای خروجی STEP",str(e))
    def import_step(self):
        path,_=QFileDialog.getOpenFileName(self,"واردکردن مدل سه‌بعدی","","STEP (*.step *.stp)")
        if not path:
            return
        try:
            self.doc.add_imported_step(path)
            self._refresh_tree()
            self.statusBar().showMessage("هندسه STEP وارد شد و داخل پروژه ذخیره می‌شود",5000)
        except Exception as e:
            QMessageBox.critical(self,"خطای ورود STEP",str(e))

    def import_iges(self):
        path,_=QFileDialog.getOpenFileName(self,"واردکردن مدل IGES","","IGES (*.iges *.igs)")
        if not path:
            return
        try:
            self.doc.add_imported_iges(path)
            self._refresh_tree()
            self.statusBar().showMessage("هندسه IGES وارد شد و داخل پروژه ذخیره می‌شود",5000)
        except Exception as e:
            QMessageBox.critical(self,"خطای ورود IGES",str(e))

    def _import_mesh_with_dialog(self, file_format):
        label = file_format.upper()
        path, _ = QFileDialog.getOpenFileName(
            self, f"واردکردن مش {label}", "",
            f"{label} (*.{file_format})")
        if not path:
            return False
        try:
            self.doc.add_imported_mesh(path, file_format)
            self._refresh_tree()
            self.statusBar().showMessage(
                f"مش {label} وارد شد؛ هندسه مش پارامتریک نیست و به حجم Solid تبدیل نشده است.", 7000)
            return True
        except Exception as error:
            QMessageBox.critical(self, f"خطای ورود {label}", str(error))
            return False

    def import_stl(self):
        return self._import_mesh_with_dialog("stl")

    def import_obj(self):
        return self._import_mesh_with_dialog("obj")

    def _export_with_dialog(self, title, file_filter, suffix, method, success):
        path,_=QFileDialog.getSaveFileName(self,title,"",file_filter)
        if not path:
            return False
        if Path(path).suffix.lower() not in suffix:
            path += suffix[0]
        try:
            method(self.doc,path)
            self.statusBar().showMessage(success,5000)
            QMessageBox.information(self,title,success)
            return True
        except Exception as e:
            QMessageBox.critical(self,"خطای خروجی",str(e))
            return False

    def export_iges(self):
        return self._export_with_dialog("خروجی IGES","IGES (*.iges *.igs)",(".iges",".igs"),
                                        self.viewport.kernel.export_iges,"فایل IGES با موفقیت ساخته شد.")
    def export_stl(self):
        return self._export_with_dialog("خروجی STL","STL (*.stl)",(".stl",),
                                        self.viewport.kernel.export_stl,"فایل STL با موفقیت ساخته شد.")
    def export_obj(self):
        return self._export_with_dialog("خروجی OBJ","Wavefront OBJ (*.obj)",(".obj",),
                                        self.viewport.kernel.export_obj,"فایل OBJ با موفقیت ساخته شد.")

    def load_document_file(self, path):
        self.doc = Document.load(path)
        self.selected_id = None
        self.selected_ids = []
        self._refresh_tree()
        record_recent_file(path)
        self._mark_document_saved()
        self.statusBar().showMessage("پروژه باز شد", 3000)

    def open_document(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "باز کردن پروژه", "", "EBRA CAD (*.fcd);;همه فایل‌ها (*.*)")
        if path:
            if not self._confirm_discard_changes():
                return
            try:
                self.load_document_file(path)
            except Exception as error:
                QMessageBox.critical(self, "خطای باز کردن", str(error))

    def closeEvent(self, event):
        # Offscreen Qt sessions are automated test runs, not user-initiated
        # desktop exits; never block them with a modal save prompt.
        if QApplication.platformName() == "offscreen" or self._confirm_discard_changes():
            event.accept()
        else:
            event.ignore()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("EBRA CAD")
    app.setOrganizationName("EBRA CAD")
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(STYLE)

    welcome = WelcomeWindow()
    workspace = {"window": None}

    def open_part(file_path=None):
        window = workspace["window"]
        if window is None:
            window = MainWindow()
            workspace["window"] = window
            window.return_to_welcome = lambda: (window.hide(), welcome.show(), welcome.raise_(), welcome.activateWindow())
        if file_path:
            try:
                window.load_document_file(file_path)
            except Exception as error:
                QMessageBox.critical(welcome, "خطای باز کردن پروژه", str(error))
                return
        window.show()
        welcome.hide()

    welcome.newPartRequested.connect(lambda: open_part())
    welcome.openFileRequested.connect(open_part)
    welcome.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
