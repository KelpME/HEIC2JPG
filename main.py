import sys
import os
from pathlib import Path

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QLabel, QVBoxLayout, QHBoxLayout, QWidget,
    QProgressBar, QMessageBox, QPushButton, QFileDialog, QScrollArea,
    QGridLayout, QCheckBox, QLineEdit, QDialog, QGraphicsDropShadowEffect
)
from PyQt5.QtGui import QFont, QPixmap, QColor
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QSize

COLOR_ONYX = "#131515"
COLOR_GRAPHITE = "#2b2c28"
COLOR_VERDIGRIS = "#339989"
COLOR_PEARL_AQUA = "#7de2d1"
COLOR_SNOW = "#fffafb"

COLOR_PRIMARY_TEXT = COLOR_PEARL_AQUA
COLOR_SECONDARY_TEXT = "#a0a0a0"
COLOR_BUTTON_PRIMARY = COLOR_VERDIGRIS
COLOR_BUTTON_PRIMARY_HOVER = COLOR_PEARL_AQUA
COLOR_BUTTON_SECONDARY = COLOR_GRAPHITE
COLOR_BUTTON_DANGER = "#dc2626"
COLOR_BACKGROUND = COLOR_ONYX
COLOR_CARD_BG = COLOR_GRAPHITE


def is_heic(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() in {".heic", ".heif"}


def unique_out_path(out_dir: Path, src_stem: str) -> Path:
    base = out_dir / f"{src_stem}.jpg"
    if not base.exists():
        return base

    cand = out_dir / f"{src_stem}_converted.jpg"
    if not cand.exists():
        return cand

    i = 2
    while True:
        cand = out_dir / f"{src_stem}_converted_{i}.jpg"
        if not cand.exists():
            return cand
        i += 1


def compute_base_root(dropped_paths: list[Path]) -> Path:
    roots: list[str] = []
    for p in dropped_paths:
        roots.append(str(p) if p.is_dir() else str(p.parent))
    return Path(os.path.commonpath(roots))


def gather_heic_files(dropped_paths: list[Path], out_root: Path) -> list[Path]:
    heics: list[Path] = []
    for p in dropped_paths:
        if p.is_dir():
            for f in p.rglob("*"):
                if out_root in f.parents:
                    continue
                if is_heic(f):
                    heics.append(f)
        elif is_heic(p):
            if out_root not in p.parents:
                heics.append(p)
    return heics


class ConvertWorker(QThread):
    progress = pyqtSignal(int)
    status = pyqtSignal(str)
    done = pyqtSignal(int, int, int)

    def __init__(self, selected_files: list[Path], output_path: Path, base_root: Path):
        super().__init__()
        self.selected_files = selected_files
        self.output_path = output_path
        self.base_root = base_root

    def run(self):
        try:
            from PIL import Image
            import pillow_heif
            pillow_heif.register_heif_opener()
        except Exception as e:
            self.status.emit(f"Missing conversion deps: {e}")
            self.done.emit(0, 0, 1)
            return

        out_root = self.output_path
        out_root.mkdir(parents=True, exist_ok=True)

        found = len(self.selected_files)
        if found == 0:
            self.progress.emit(0)
            self.status.emit("No files selected for conversion.")
            self.done.emit(0, 0, 0)
            return

        converted = 0
        failed = 0

        for idx, src in enumerate(self.selected_files, start=1):
            try:
                rel_parent = src.parent.relative_to(self.base_root)
                out_dir = out_root / rel_parent
                out_dir.mkdir(parents=True, exist_ok=True)

                out_path = unique_out_path(out_dir, src.stem)

                with Image.open(src) as im:
                    im = im.convert("RGB")
                    im.save(out_path, format="JPEG", quality=90, optimize=True)

                converted += 1
                self.status.emit(f"Converted {converted}/{found}: {src.name}")
            except Exception:
                failed += 1
                self.status.emit(f"Failed: {src.name}")

            self.progress.emit(int((idx / found) * 100))

        self.done.emit(found, converted, failed)


class EnlargedPreviewDialog(QDialog):
    def __init__(self, file_path: Path, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)
        
        if parent:
            self.setGeometry(parent.window().geometry())
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        self.overlay = QWidget(self)
        self.overlay.setStyleSheet("background-color: rgba(0, 0, 0, 0.7);")
        self.overlay.setGeometry(self.rect())
        
        self.image_label = QLabel(self)
        self.image_label.setAlignment(Qt.AlignCenter)
        self.image_label.setStyleSheet("background: transparent;")
        
        try:
            from PIL import Image
            from PyQt5.QtGui import QImage
            import pillow_heif
            pillow_heif.register_heif_opener()
            
            with Image.open(file_path) as img:
                max_size = 800
                img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
                img = img.convert("RGB")
                
                img_data = img.tobytes("raw", "RGB")
                qimage = QImage(img_data, img.width, img.height, img.width * 3, QImage.Format_RGB888)
                pixmap = QPixmap.fromImage(qimage)
                
                if not pixmap.isNull():
                    self.image_label.setPixmap(pixmap)
                else:
                    self.image_label.setText("Preview Unavailable")
                    self.image_label.setStyleSheet("color: white; font-size: 18px; background: transparent;")
        except Exception:
            self.image_label.setText("Preview Unavailable")
            self.image_label.setStyleSheet("color: white; font-size: 18px; background: transparent;")
        
        layout.addWidget(self.image_label, alignment=Qt.AlignCenter)
    
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.overlay.setGeometry(self.rect())
    
    def mousePressEvent(self, event):
        if not self.image_label.geometry().contains(event.pos()):
            self.close()
        else:
            super().mousePressEvent(event)


class ImageCheckboxItem(QWidget):
    def __init__(self, file_path: Path, parent=None):
        super().__init__(parent)
        self.file_path = file_path
        self.setFixedWidth(180)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setAlignment(Qt.AlignTop)
        
        self.thumbnail_container = QWidget()
        self.thumbnail_container.setFixedSize(160, 160)
        container_layout = QVBoxLayout(self.thumbnail_container)
        container_layout.setContentsMargins(0, 0, 0, 0)
        container_layout.setSpacing(0)
        
        self.thumbnail_label = QLabel()
        self.thumbnail_label.setFixedSize(160, 160)
        self.thumbnail_label.setAlignment(Qt.AlignCenter)
        self.thumbnail_label.setStyleSheet(f"border: 2px solid {COLOR_VERDIGRIS}; border-radius: 8px; background: {COLOR_GRAPHITE};")
        
        # Add shadow effect to thumbnail
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(12)
        shadow.setXOffset(2)
        shadow.setYOffset(3)
        shadow.setColor(QColor(0, 0, 0, 60))
        self.thumbnail_label.setGraphicsEffect(shadow)
        
        self.enlarge_btn = QPushButton("🔍")
        self.enlarge_btn.setFixedSize(32, 32)
        self.enlarge_btn.setStyleSheet("""
            QPushButton {
                background-color: rgba(51, 153, 137, 0.9);
                color: white;
                border: none;
                border-radius: 6px;
                font-size: 16px;
            }
            QPushButton:hover {
                background-color: rgba(125, 226, 209, 1.0);
            }
        """)
        self.enlarge_btn.clicked.connect(self.show_enlarged_preview)
        self.enlarge_btn.raise_()
        
        try:
            from PIL import Image
            from PyQt5.QtGui import QImage
            import pillow_heif
            pillow_heif.register_heif_opener()
            
            with Image.open(file_path) as img:
                img.thumbnail((160, 160), Image.Resampling.LANCZOS)
                img = img.convert("RGB")
                
                img_data = img.tobytes("raw", "RGB")
                qimage = QImage(img_data, img.width, img.height, img.width * 3, QImage.Format_RGB888)
                pixmap = QPixmap.fromImage(qimage)
                
                if not pixmap.isNull():
                    self.thumbnail_label.setPixmap(pixmap)
                else:
                    self.thumbnail_label.setText("Preview\nUnavailable")
                    self.enlarge_btn.hide()
        except Exception as e:
            self.thumbnail_label.setText("Preview\nUnavailable")
            self.enlarge_btn.hide()
        
        container_layout.addWidget(self.thumbnail_label)
        self.enlarge_btn.setParent(self.thumbnail_container)
        self.enlarge_btn.move(160 - 36, 4)
        
        self.checkbox = QCheckBox()
        self.checkbox.setChecked(True)
        self.checkbox.setStyleSheet("""
            QCheckBox {
                spacing: 10px;
            }
            QCheckBox::indicator {
                width: 28px;
                height: 28px;
                border: 3px solid #555555;
                border-radius: 6px;
                background-color: #2b2c28;
            }
            QCheckBox::indicator:hover {
                border-color: #339989;
                background-color: #3a3b37;
            }
            QCheckBox::indicator:checked {
                border: 3px solid #339989;
                background-color: #2b2c28;
            }
        """)
        self.checkbox.stateChanged.connect(self._update_check_display)
        self._update_check_display()
        
        self.filename_label = QLabel(file_path.name)
        self.filename_label.setFont(QFont("Arial", 12))
        self.filename_label.setWordWrap(True)
        self.filename_label.setAlignment(Qt.AlignLeft)
        self.filename_label.setStyleSheet(f"color: {COLOR_PEARL_AQUA}; padding: 2px 0;")
        self.filename_label.setMaximumWidth(160)
        
        checkbox_row = QHBoxLayout()
        checkbox_row.setContentsMargins(0, 5, 0, 0)
        checkbox_row.setSpacing(8)
        checkbox_row.addWidget(self.checkbox)
        checkbox_row.addWidget(self.filename_label, 1)
        
        layout.addWidget(self.thumbnail_container)
        layout.addLayout(checkbox_row)
    
    def show_enlarged_preview(self):
        dialog = EnlargedPreviewDialog(self.file_path, self)
        dialog.showFullScreen()
        dialog.exec_()
    
    def _update_check_display(self):
        script_dir = Path(__file__).parent
        checkmark_path = script_dir / "checkmark.svg"
        checkmark_url = checkmark_path.as_posix()
        
        if self.checkbox.isChecked():
            self.checkbox.setStyleSheet(f"""
                QCheckBox {{
                    spacing: 10px;
                }}
                QCheckBox::indicator {{
                    width: 28px;
                    height: 28px;
                    border: 3px solid #339989;
                    border-radius: 6px;
                    background-color: #2b2c28;
                    image: url({checkmark_url});
                }}
                QCheckBox::indicator:hover {{
                    background-color: #3a3b37;
                }}
            """)
        else:
            self.checkbox.setStyleSheet("""
                QCheckBox {
                    spacing: 10px;
                }
                QCheckBox::indicator {
                    width: 28px;
                    height: 28px;
                    border: 3px solid #555555;
                    border-radius: 6px;
                    background-color: #2b2c28;
                }
                QCheckBox::indicator:hover {
                    border-color: #339989;
                    background-color: #3a3b37;
                }
            """)


class HEICConverter(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("HEIC to JPEG Converter")
        self.setMinimumSize(1000, 700)
        self.setAcceptDrops(True)

        self.worker = None
        self.heic_files: list[Path] = []
        self.image_items: list[ImageCheckboxItem] = []
        self.base_root: Path = None
        self.output_path: Path = None

        self._setup_ui()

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
        
        main_layout.addWidget(self.drop_zone)

        # App title - shown when images are loaded
        self.app_title = QLabel("HEIC Happens!")
        self.app_title.setFont(QFont("Arial", 36, QFont.Bold))
        self.app_title.setStyleSheet(f"color: {COLOR_VERDIGRIS}; margin-bottom: 10px;")
        self.app_title.setAlignment(Qt.AlignCenter)
        self.app_title.hide()
        main_layout.addWidget(self.app_title)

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
        self.image_grid_layout = QGridLayout(self.image_grid_widget)
        self.image_grid_layout.setSpacing(15)
        self.image_grid_layout.setContentsMargins(15, 15, 15, 15)
        self.image_grid_layout.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
        self.image_grid_container.setWidget(self.image_grid_widget)
        
        main_layout.addWidget(self.image_grid_container)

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
        
        controls_layout.addWidget(self.output_label)
        controls_layout.addWidget(self.output_path_edit, 1)
        controls_layout.addWidget(self.browse_btn)
        controls_layout.addWidget(self.convert_btn)
        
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

        self.base_root = compute_base_root(dropped)
        self.output_path = self.base_root / "JPEG FILES"
        
        self.load_images(dropped)

    def load_images(self, dropped: list[Path]):
        self.drop_zone.hide()
        self.status_label.setText("Loading images...")
        QApplication.processEvents()
        
        out_root = self.output_path
        self.heic_files = gather_heic_files(dropped, out_root)
        
        if not self.heic_files:
            QMessageBox.information(self, "No Files", "No HEIC/HEIF files found in the dropped items.")
            self.drop_zone.show()
            self.status_label.setText("")
            return
        
        for i in reversed(range(self.image_grid_layout.count())):
            widget = self.image_grid_layout.itemAt(i).widget()
            if widget:
                widget.deleteLater()
        self.image_items.clear()
        
        file_count = len(self.heic_files)
        if file_count <= 3:
            cols = file_count
        elif file_count <= 8:
            cols = 3
        elif file_count <= 20:
            cols = 4
        else:
            cols = 5
        
        for idx, file_path in enumerate(self.heic_files):
            item = ImageCheckboxItem(file_path)
            self.image_items.append(item)
            row = idx // cols
            col = idx % cols
            self.image_grid_layout.addWidget(item, row, col)
        
        self.app_title.show()
        self.image_grid_container.show()
        self.select_all_btn.show()
        self.clear_btn.show()
        self.output_label.show()
        self.output_path_edit.setText(str(self.output_path))
        self.output_path_edit.show()
        self.browse_btn.show()
        self.convert_btn.show()
        
        self.status_label.setText(f"Found {len(self.heic_files)} HEIC/HEIF files")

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
            while self.image_grid_layout.count():
                child = self.image_grid_layout.takeAt(0)
                if child.widget():
                    child.widget().deleteLater()
            
            self.image_items.clear()
            self.heic_files.clear()
            
            self.app_title.hide()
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
        
        if not self.output_path:
            QMessageBox.warning(self, "No Output", "Please select an output directory.")
            return
        
        self.convert_btn.setEnabled(False)
        self.browse_btn.setEnabled(False)
        self.select_all_btn.setEnabled(False)
        
        self.progress_bar.setValue(0)
        self.progress_bar.show()
        self.status_label.setText(f"Converting {len(selected_files)} files...")

        self.worker = ConvertWorker(selected_files, self.output_path, self.base_root)
        self.worker.progress.connect(self.progress_bar.setValue)
        self.worker.status.connect(self.status_label.setText)
        self.worker.done.connect(self.on_done)
        self.worker.start()

    def on_done(self, found: int, converted: int, failed: int):
        self.convert_btn.setEnabled(True)
        self.browse_btn.setEnabled(True)
        self.select_all_btn.setEnabled(True)
        
        if found == 0 and failed == 0:
            self.progress_bar.hide()
            return

        self.status_label.setText(
            f"Conversion complete: {converted} converted, {failed} failed."
        )
        self.progress_bar.setValue(100)
        
        QMessageBox.information(
            self,
            "Conversion Complete",
            f"Successfully converted {converted} of {found} files.\nOutput: {self.output_path}"
        )


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = HEICConverter()
    window.show()
    sys.exit(app.exec_())
