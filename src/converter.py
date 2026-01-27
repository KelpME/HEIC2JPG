from pathlib import Path

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QLabel, QVBoxLayout, QHBoxLayout, QWidget,
    QProgressBar, QMessageBox, QPushButton, QFileDialog, QScrollArea,
    QGridLayout, QLineEdit, QDialog, QGraphicsDropShadowEffect
)
from PyQt5.QtCore import QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtGui import QFont, QColor
from PyQt5.QtCore import Qt

from .constants import (
    VERSION, COLOR_BACKGROUND, COLOR_PRIMARY_TEXT, COLOR_SECONDARY_TEXT,
    COLOR_BUTTON_PRIMARY, COLOR_BUTTON_PRIMARY_HOVER, COLOR_BUTTON_SECONDARY,
    COLOR_BUTTON_DANGER, COLOR_VERDIGRIS, COLOR_GRAPHITE, COLOR_PEARL_AQUA,
    LARGE_BATCH_THRESHOLD
)
from .utils import compute_base_root, gather_heic_files, count_potential_duplicates
from .workers import ConvertWorker, OrganizedConvertWorker, ThumbnailWorker
from .dialogs import LargeBatchWarningDialog, DuplicateHandlingDialog, FolderModeDialog
from .widgets import ImageCheckboxItem, FlowLayout


class HEICConverter(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("HEIC to JPEG Converter")
        self.setMinimumSize(1000, 700)
        self.setAcceptDrops(True)

        self.worker = None
        self.thumbnail_worker = None
        self.heic_files: list[Path] = []
        self.image_items: list[ImageCheckboxItem] = []
        self.base_root: Path = None
        self.output_path: Path = None
        self.skip_duplicates = False
        self.conversion_mode = FolderModeDialog.SINGLE_OUTPUT

        self._setup_ui()

    def _cleanup_worker(self):
        if self.worker is not None:
            if self.worker.isRunning():
                self.worker.cancel()
                self.worker.wait(3000)
            try:
                self.worker.progress.disconnect()
                self.worker.status.disconnect()
                self.worker.done.disconnect()
            except (TypeError, RuntimeError):
                pass
            self.worker.deleteLater()
            self.worker = None

    def _cleanup_thumbnail_worker(self):
        if self.thumbnail_worker is not None:
            if self.thumbnail_worker.isRunning():
                self.thumbnail_worker.cancel()
                self.thumbnail_worker.wait(3000)
            try:
                self.thumbnail_worker.thumbnail_ready.disconnect()
                self.thumbnail_worker.thumbnail_failed.disconnect()
                self.thumbnail_worker.batch_done.disconnect()
            except (TypeError, RuntimeError):
                pass
            self.thumbnail_worker.deleteLater()
            self.thumbnail_worker = None

    def _create_shadow(self):
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(10)
        shadow.setXOffset(2)
        shadow.setYOffset(2)
        shadow.setColor(QColor(0, 0, 0, 80))
        return shadow

    def _setup_ui(self):
        central_widget = QWidget()
        central_widget.setStyleSheet(f"background-color: {COLOR_BACKGROUND};")
        self.setCentralWidget(central_widget)

        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(20, 20, 20, 20)

        self.drop_zone = QWidget()
        self.drop_zone.setMinimumHeight(150)
        drop_layout = QVBoxLayout(self.drop_zone)
        
        self.title_label = QLabel("Drag Folder or Files Here")
        self.title_label.setFont(QFont("Arial", 32, QFont.Bold))
        self.title_label.setStyleSheet(f"color: {COLOR_PRIMARY_TEXT};")
        self.title_label.setAlignment(Qt.AlignCenter)

        self.instruction_label = QLabel("Drop folders and/or HEIC files to convert")
        self.instruction_label.setFont(QFont("Arial", 20))
        self.instruction_label.setStyleSheet(f"color: {COLOR_SECONDARY_TEXT};")
        self.instruction_label.setAlignment(Qt.AlignCenter)

        drop_layout.addWidget(self.title_label)
        drop_layout.addWidget(self.instruction_label)
        
        main_layout.addWidget(self.drop_zone, 1)

        # Select All / Clear buttons row - above the grid
        self.grid_controls_layout = QHBoxLayout()
        self.grid_controls_layout.setSpacing(15)
        
        self.select_all_btn = QPushButton("✓ Select All")
        self.select_all_btn.setMinimumHeight(50)
        self.select_all_btn.setFont(QFont("Arial", 14))
        self.select_all_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {COLOR_BUTTON_SECONDARY};
                color: white;
                border: none;
                border-radius: 8px;
                padding: 10px 20px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: #3a3b37;
            }}
        """)
        self.select_all_btn.clicked.connect(self.select_all_images)
        self.select_all_btn.setGraphicsEffect(self._create_shadow())
        self.select_all_btn.hide()
        
        self.clear_btn = QPushButton("✕ Clear All")
        self.clear_btn.setMinimumHeight(50)
        self.clear_btn.setFont(QFont("Arial", 14))
        self.clear_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {COLOR_BUTTON_DANGER};
                color: white;
                border: none;
                border-radius: 8px;
                padding: 10px 20px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: #b91c1c;
            }}
        """)
        self.clear_btn.clicked.connect(self.clear_workspace)
        self.clear_btn.setGraphicsEffect(self._create_shadow())
        self.clear_btn.hide()
        
        self.grid_controls_layout.addWidget(self.select_all_btn)
        self.grid_controls_layout.addWidget(self.clear_btn)
        self.grid_controls_layout.addStretch()
        main_layout.addLayout(self.grid_controls_layout)

        self.image_grid_container = QScrollArea()
        self.image_grid_container.setWidgetResizable(True)
        self.image_grid_container.setStyleSheet(f"""
            QScrollArea {{
                background-color: {COLOR_BACKGROUND};
                border: 2px solid {COLOR_VERDIGRIS};
                border-radius: 12px;
            }}
            QScrollArea > QWidget > QWidget {{
                background-color: {COLOR_BACKGROUND};
                border-radius: 10px;
            }}
            QScrollBar:vertical {{
                background-color: {COLOR_GRAPHITE};
                width: 12px;
                border-radius: 6px;
            }}
            QScrollBar::handle:vertical {{
                background-color: {COLOR_VERDIGRIS};
                border-radius: 6px;
                min-height: 20px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0px;
            }}
        """)
        self.image_grid_container.hide()
        
        self.image_grid_widget = QWidget()
        self.image_grid_widget.setStyleSheet(f"background-color: {COLOR_BACKGROUND};")
        self.image_grid_layout = FlowLayout(self.image_grid_widget, margin=15, spacing=15)
        self.image_grid_container.setWidget(self.image_grid_widget)
        
        main_layout.addWidget(self.image_grid_container, 1)

        controls_layout = QHBoxLayout()
        controls_layout.setSpacing(15)
        
        self.output_label = QLabel("Save to:")
        self.output_label.setFont(QFont("Arial", 16, QFont.Bold))
        self.output_label.setStyleSheet(f"color: {COLOR_PEARL_AQUA};")
        self.output_label.hide()
        
        self.output_path_edit = QLineEdit()
        self.output_path_edit.setReadOnly(True)
        self.output_path_edit.setMinimumHeight(55)
        self.output_path_edit.setFont(QFont("Arial", 14))
        self.output_path_edit.setStyleSheet(f"""
            QLineEdit {{
                border: 2px solid {COLOR_VERDIGRIS};
                border-radius: 8px;
                padding: 10px;
                background-color: {COLOR_GRAPHITE};
                color: {COLOR_PEARL_AQUA};
            }}
        """)
        self.output_path_edit.setMinimumWidth(400)
        self.output_path_edit.hide()
        
        self.browse_btn = QPushButton("📁 Browse...")
        self.browse_btn.setMinimumHeight(55)
        self.browse_btn.setFont(QFont("Arial", 16))
        self.browse_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {COLOR_BUTTON_SECONDARY};
                color: white;
                border: none;
                border-radius: 8px;
                padding: 10px 20px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: #3a3b37;
            }}
        """)
        self.browse_btn.setGraphicsEffect(self._create_shadow())
        self.browse_btn.clicked.connect(self.browse_output_location)
        self.browse_btn.hide()
        
        self.convert_btn = QPushButton("▶ Convert and Save")
        self.convert_btn.setMinimumHeight(55)
        self.convert_btn.setMinimumWidth(220)
        self.convert_btn.setFont(QFont("Arial", 18, QFont.Bold))
        self.convert_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {COLOR_BUTTON_PRIMARY};
                color: white;
                border: none;
                border-radius: 8px;
                padding: 12px 30px;
            }}
            QPushButton:hover {{
                background-color: {COLOR_BUTTON_PRIMARY_HOVER};
            }}
            QPushButton:disabled {{
                background-color: #94a3b8;
            }}
        """)
        self.convert_btn.setGraphicsEffect(self._create_shadow())
        self.convert_btn.clicked.connect(self.start_conversion)
        self.convert_btn.hide()
        
        self.cancel_btn = QPushButton("✕ Cancel")
        self.cancel_btn.setMinimumHeight(55)
        self.cancel_btn.setMinimumWidth(120)
        self.cancel_btn.setFont(QFont("Arial", 16, QFont.Bold))
        self.cancel_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {COLOR_BUTTON_DANGER};
                color: white;
                border: none;
                border-radius: 8px;
                padding: 12px 20px;
            }}
            QPushButton:hover {{
                background-color: #b91c1c;
            }}
        """)
        self.cancel_btn.setGraphicsEffect(self._create_shadow())
        self.cancel_btn.clicked.connect(self.cancel_conversion)
        self.cancel_btn.hide()
        
        controls_layout.addWidget(self.output_label)
        controls_layout.addWidget(self.output_path_edit, 1)
        controls_layout.addWidget(self.browse_btn)
        controls_layout.addWidget(self.convert_btn)
        controls_layout.addWidget(self.cancel_btn)
        
        main_layout.addLayout(controls_layout)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setMinimumHeight(30)
        self.progress_bar.setStyleSheet(f"""
            QProgressBar {{
                border: 2px solid {COLOR_VERDIGRIS};
                border-radius: 8px;
                text-align: center;
                font-size: 16px;
                font-weight: bold;
                background-color: {COLOR_GRAPHITE};
                color: {COLOR_PEARL_AQUA};
            }}
            QProgressBar::chunk {{
                background-color: {COLOR_VERDIGRIS};
                border-radius: 6px;
            }}
        """)
        self.progress_bar.hide()

        self.status_label = QLabel("")
        self.status_label.setFont(QFont("Arial", 16))
        self.status_label.setStyleSheet(f"color: {COLOR_PRIMARY_TEXT}; font-weight: bold;")
        self.status_label.setAlignment(Qt.AlignCenter)

        main_layout.addWidget(self.progress_bar)
        main_layout.addWidget(self.status_label)
        
        footer_layout = QHBoxLayout()
        
        self.help_link = QLabel("Help?!")
        self.help_link.setFont(QFont("Arial", 10))
        self.help_link.setStyleSheet("color: #666666;")
        self.help_link.setCursor(Qt.PointingHandCursor)
        self.help_link.mousePressEvent = self._open_help
        
        version_label = QLabel(f"v{VERSION}")
        version_label.setFont(QFont("Arial", 10))
        version_label.setStyleSheet("color: #666666;")
        
        footer_layout.addWidget(self.help_link)
        footer_layout.addStretch()
        footer_layout.addWidget(version_label)
        
        main_layout.addLayout(footer_layout)

    def _open_help(self, event):
        help_path = Path(__file__).parent.parent / "help.html"
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(help_path)))

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if not urls:
            return

        dropped: list[Path] = []
        for u in urls:
            p = Path(u.toLocalFile())
            if p.exists():
                dropped.append(p)

        if not dropped:
            QMessageBox.warning(self, "Invalid Drop", "Nothing usable was dropped.")
            return

        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, "Busy", "Conversion is already running.")
            return

        has_folder = any(p.is_dir() for p in dropped)
        
        if has_folder:
            dialog = FolderModeDialog(self)
            if dialog.exec_() != QDialog.Accepted:
                return
            self.conversion_mode = dialog.result_choice
        else:
            self.conversion_mode = FolderModeDialog.SINGLE_OUTPUT

        self.base_root = compute_base_root(dropped)
        
        if self.conversion_mode == FolderModeDialog.IN_PLACE_ORGANIZED:
            self.output_path = None
        else:
            self.output_path = self.base_root / "JPEG FILES"
        
        self.load_images(dropped)

    def load_images(self, dropped: list[Path]):
        self.drop_zone.hide()
        self.status_label.setText("Scanning for HEIC files...")
        QApplication.processEvents()
        
        self._cleanup_thumbnail_worker()
        
        if self.conversion_mode == FolderModeDialog.IN_PLACE_ORGANIZED:
            out_root = Path("/nonexistent_path_for_exclusion")
        else:
            out_root = self.output_path
        self.heic_files = gather_heic_files(dropped, out_root)
        
        if not self.heic_files:
            QMessageBox.information(self, "No Files", "No HEIC/HEIF files found in the dropped items.")
            self.drop_zone.show()
            self.status_label.setText("")
            return
        
        file_count = len(self.heic_files)
        
        if file_count >= LARGE_BATCH_THRESHOLD:
            dialog = LargeBatchWarningDialog(file_count, self)
            if dialog.exec_() != QDialog.Accepted:
                self.drop_zone.show()
                self.status_label.setText("")
                return
        
        for i in reversed(range(self.image_grid_layout.count())):
            widget = self.image_grid_layout.itemAt(i).widget()
            if widget:
                widget.deleteLater()
        self.image_items.clear()
        
        for file_path in self.heic_files:
            item = ImageCheckboxItem(file_path)
            self.image_items.append(item)
            self.image_grid_layout.addWidget(item)
        
        self.image_grid_container.show()
        self.select_all_btn.show()
        self.clear_btn.show()
        
        if self.conversion_mode == FolderModeDialog.IN_PLACE_ORGANIZED:
            self.output_label.hide()
            self.output_path_edit.setText("In-Place: JPEG folders created next to originals")
            self.output_path_edit.show()
            self.browse_btn.hide()
        else:
            self.output_label.show()
            self.output_path_edit.setText(str(self.output_path))
            self.output_path_edit.show()
            self.browse_btn.show()
        
        self.convert_btn.show()
        
        self.status_label.setText(f"Found {len(self.heic_files)} files. Loading thumbnails...")
        
        self.thumbnail_worker = ThumbnailWorker(self.heic_files)
        self.thumbnail_worker.thumbnail_ready.connect(self._on_thumbnail_ready)
        self.thumbnail_worker.thumbnail_failed.connect(self._on_thumbnail_failed)
        self.thumbnail_worker.batch_done.connect(self._on_thumbnails_done)
        self.thumbnail_worker.start()

    def _on_thumbnail_ready(self, idx: int, img_data: bytes, width: int, height: int):
        if idx < len(self.image_items):
            self.image_items[idx].set_thumbnail(img_data, width, height)

    def _on_thumbnail_failed(self, idx: int):
        if idx < len(self.image_items):
            self.image_items[idx].set_thumbnail_failed()

    def _on_thumbnails_done(self):
        self.status_label.setText(f"Found {len(self.heic_files)} HEIC/HEIF files")
        if self.thumbnail_worker is not None:
            self.thumbnail_worker.deleteLater()
            self.thumbnail_worker = None

    def closeEvent(self, event):
        self._cleanup_worker()
        self._cleanup_thumbnail_worker()
        event.accept()

    def select_all_images(self):
        all_checked = all(item.checkbox.isChecked() for item in self.image_items)
        new_state = not all_checked
        
        for item in self.image_items:
            item.checkbox.setChecked(new_state)
        
        self.select_all_btn.setText("✓ Select All" if not new_state else "☐ Deselect All")

    def clear_workspace(self):
        reply = QMessageBox.question(
            self,
            "Clear Workspace",
            "Are you sure you want to clear all files and start over?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            self._cleanup_thumbnail_worker()
            
            while self.image_grid_layout.count():
                child = self.image_grid_layout.takeAt(0)
                if child.widget():
                    child.widget().deleteLater()
            
            self.image_items.clear()
            self.heic_files.clear()
            
            self.image_grid_container.hide()
            self.select_all_btn.hide()
            self.clear_btn.hide()
            self.output_label.hide()
            self.output_path_edit.hide()
            self.browse_btn.hide()
            self.convert_btn.hide()
            self.progress_bar.hide()
            
            self.drop_zone.show()
            self.status_label.setText("")
            
            self.base_root = None
            self.output_path = None
            self.conversion_mode = FolderModeDialog.SINGLE_OUTPUT

    def browse_output_location(self):
        directory = QFileDialog.getExistingDirectory(
            self,
            "Select Output Directory",
            str(self.output_path.parent),
            QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks
        )
        
        if directory:
            self.output_path = Path(directory)
            self.output_path_edit.setText(str(self.output_path))

    def start_conversion(self):
        selected_files = [
            item.file_path for item in self.image_items
            if item.checkbox.isChecked()
        ]
        
        if not selected_files:
            QMessageBox.warning(self, "No Selection", "Please select at least one image to convert.")
            return
        
        if self.conversion_mode == FolderModeDialog.IN_PLACE_ORGANIZED:
            self.skip_duplicates = False
        else:
            if not self.output_path:
                QMessageBox.warning(self, "No Output", "Please select an output directory.")
                return
            
            duplicate_count = count_potential_duplicates(selected_files, self.output_path, self.base_root)
            if duplicate_count > 0:
                dialog = DuplicateHandlingDialog(duplicate_count, self)
                if dialog.exec_() != QDialog.Accepted:
                    return
                self.skip_duplicates = (dialog.result_choice == DuplicateHandlingDialog.SKIP)
            else:
                self.skip_duplicates = False
        
        self.convert_btn.setEnabled(False)
        self.convert_btn.hide()
        self.browse_btn.setEnabled(False)
        self.select_all_btn.setEnabled(False)
        self.cancel_btn.show()
        
        self.progress_bar.setValue(0)
        self.progress_bar.show()
        self.status_label.setText(f"Converting {len(selected_files)} files...")

        self._cleanup_worker()
        
        if self.conversion_mode == FolderModeDialog.IN_PLACE_ORGANIZED:
            self.worker = OrganizedConvertWorker(
                selected_files,
                skip_duplicates=self.skip_duplicates
            )
        else:
            self.worker = ConvertWorker(
                selected_files, self.output_path, self.base_root,
                skip_duplicates=self.skip_duplicates
            )
        self.worker.progress.connect(self.progress_bar.setValue)
        self.worker.status.connect(self.status_label.setText)
        self.worker.done.connect(self.on_done)
        self.worker.start()

    def cancel_conversion(self):
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.cancel_btn.setEnabled(False)
            self.status_label.setText("Cancelling...")

    def on_done(self, found: int, converted: int, failed: int, skipped: int, renamed: int = 0):
        self.convert_btn.setEnabled(True)
        self.convert_btn.show()
        self.browse_btn.setEnabled(True)
        self.select_all_btn.setEnabled(True)
        self.cancel_btn.hide()
        self.cancel_btn.setEnabled(True)
        
        if self.worker is not None:
            self.worker.deleteLater()
            self.worker = None
        
        if found == 0 and failed == 0 and skipped == 0:
            self.progress_bar.hide()
            return

        renamed_note = f"\n({renamed} files renamed to avoid duplicates)" if renamed > 0 else ""
        
        if self.conversion_mode == FolderModeDialog.IN_PLACE_ORGANIZED:
            output_note = "JPEG folders created next to original files"
        else:
            output_note = str(self.output_path)

        if skipped > 0:
            self.status_label.setText(
                f"Cancelled: {converted} converted, {failed} failed, {skipped} skipped."
            )
            QMessageBox.information(
                self,
                "Conversion Cancelled",
                f"Converted {converted} files before cancellation.\n{skipped} files were skipped.{renamed_note}\nOutput: {output_note}"
            )
        else:
            status_parts = [f"{converted} converted"]
            if failed > 0:
                status_parts.append(f"{failed} failed")
            if renamed > 0:
                status_parts.append(f"{renamed} renamed")
            self.status_label.setText(f"Conversion complete: {', '.join(status_parts)}.")
            self.progress_bar.setValue(100)
            
            QMessageBox.information(
                self,
                "Conversion Complete",
                f"Successfully converted {converted} of {found} files.{renamed_note}\nOutput: {output_note}"
            )
