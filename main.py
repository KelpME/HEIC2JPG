import sys
import os
import shutil
import re
import platform
import tempfile
from pathlib import Path

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QLabel, QVBoxLayout, QHBoxLayout, QWidget,
    QProgressBar, QMessageBox, QPushButton, QFileDialog, QScrollArea,
    QGridLayout, QCheckBox, QLineEdit, QDialog, QGraphicsDropShadowEffect,
    QSpinBox, QRadioButton, QButtonGroup, QFrame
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


MAX_IMAGE_DIMENSION = 16384  # Max pixels per side to prevent memory exhaustion
MAX_PATH_LENGTH_WINDOWS = 250  # Leave some buffer from 260 limit


def is_heic(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() in {".heic", ".heif"}


def sanitize_filename(name: str) -> str:
    """Remove or replace characters that are invalid in filenames."""
    invalid_chars = r'[<>:"/\\|?*\x00-\x1f]'
    sanitized = re.sub(invalid_chars, '_', name)
    sanitized = sanitized.strip('. ')
    if not sanitized:
        sanitized = "unnamed"
    return sanitized


def check_output_writable(path: Path) -> tuple[bool, str]:
    """Check if we can write to the output directory."""
    try:
        path.mkdir(parents=True, exist_ok=True)
        test_file = path / f".write_test_{os.getpid()}"
        test_file.touch()
        test_file.unlink()
        return True, ""
    except PermissionError:
        return False, f"Permission denied: Cannot write to {path}"
    except OSError as e:
        return False, f"Cannot write to {path}: {e}"


def is_path_too_long(path: Path) -> bool:
    """Check if path exceeds Windows limit (relevant for cross-platform)."""
    if platform.system() == "Windows":
        return len(str(path)) > MAX_PATH_LENGTH_WINDOWS
    return False


def count_potential_duplicates(selected_files: list[Path], output_path: Path, base_root: Path) -> int:
    """Count how many files would have duplicate names (existing or same-name conflicts)."""
    seen_names: dict[Path, set[str]] = {}
    duplicates = 0
    
    for src in selected_files:
        try:
            rel_parent = src.parent.relative_to(base_root)
            out_dir = output_path / rel_parent
        except ValueError:
            out_dir = output_path
        
        if out_dir not in seen_names:
            seen_names[out_dir] = set()
        
        stem = sanitize_filename(src.stem)
        base_key = stem.lower()
        out_file = out_dir / f"{stem}.jpg"
        
        if out_file.exists() or base_key in seen_names[out_dir]:
            duplicates += 1
        
        seen_names[out_dir].add(base_key)
    
    return duplicates


def unique_out_path(out_dir: Path, src_stem: str, name_counters: dict[str, int] = None, skip_duplicates: bool = False) -> tuple[Path, bool, bool]:
    """
    Generate unique output path efficiently using counter tracking.
    
    Returns: (path, was_renamed, should_skip)
    - was_renamed: True if name had to be modified
    - should_skip: True if skip_duplicates is True and this is a duplicate
    """
    if name_counters is None:
        name_counters = {}
    
    base_key = src_stem.lower()
    
    if base_key not in name_counters:
        base = out_dir / f"{src_stem}.jpg"
        if not base.exists():
            name_counters[base_key] = 1
            return base, False, False
        if skip_duplicates:
            name_counters[base_key] = 1
            return base, False, True
        name_counters[base_key] = 1
    
    if skip_duplicates:
        return out_dir / f"{src_stem}.jpg", False, True
    
    count = name_counters[base_key]
    name_counters[base_key] += 1
    
    cand = out_dir / f"{src_stem}_{count}.jpg"
    
    while cand.exists():
        count += 1
        name_counters[base_key] = count + 1
        cand = out_dir / f"{src_stem}_{count}.jpg"
    
    return cand, True, False


def compute_base_root(dropped_paths: list[Path]) -> Path:
    roots: list[str] = []
    for p in dropped_paths:
        roots.append(str(p) if p.is_dir() else str(p.parent))
    return Path(os.path.commonpath(roots))


def gather_heic_files(dropped_paths: list[Path], out_root: Path) -> list[Path]:
    heics: list[Path] = []
    seen_real_paths: set[str] = set()
    for p in dropped_paths:
        if p.is_dir():
            for f in p.rglob("*"):
                if f.is_symlink():
                    continue
                if out_root in f.parents:
                    continue
                if is_heic(f):
                    real_path = str(f.resolve())
                    if real_path not in seen_real_paths:
                        seen_real_paths.add(real_path)
                        heics.append(f)
        elif is_heic(p):
            if p.is_symlink():
                continue
            if out_root not in p.parents:
                real_path = str(p.resolve())
                if real_path not in seen_real_paths:
                    seen_real_paths.add(real_path)
                    heics.append(p)
    return heics


class ConvertWorker(QThread):
    progress = pyqtSignal(int)
    status = pyqtSignal(str)
    done = pyqtSignal(int, int, int, int, int)  # found, converted, failed, skipped, renamed
    batch_complete = pyqtSignal(int, int, int)  # batch_num, converted_so_far, total

    def __init__(self, selected_files: list[Path], output_path: Path, base_root: Path, 
                 batch_mode: bool = False, batch_size: int = 50, skip_duplicates: bool = False):
        super().__init__()
        self.selected_files = selected_files
        self.output_path = output_path
        self.base_root = base_root
        self.batch_mode = batch_mode
        self.batch_size = batch_size
        self.skip_duplicates = skip_duplicates
        self._cancelled = False
        self._paused = False

    def cancel(self):
        self._cancelled = True

    def pause(self):
        self._paused = True

    def resume(self):
        self._paused = False

    def run(self):
        try:
            from PIL import Image
            from PIL.ExifTags import TAGS
            import pillow_heif
            pillow_heif.register_heif_opener()
        except Exception as e:
            self.status.emit(f"Missing conversion deps: {e}")
            self.done.emit(0, 0, 1, 0, 0)
            return

        out_root = self.output_path
        
        writable, err_msg = check_output_writable(out_root)
        if not writable:
            self.status.emit(err_msg)
            self.done.emit(0, 0, 1, 0, 0)
            return

        found = len(self.selected_files)
        if found == 0:
            self.progress.emit(0)
            self.status.emit("No files selected for conversion.")
            self.done.emit(0, 0, 0, 0, 0)
            return

        total_size = sum(f.stat().st_size for f in self.selected_files if f.exists())
        estimated_output_size = int(total_size * 0.8)
        
        try:
            free_space = shutil.disk_usage(out_root).free
            if free_space < estimated_output_size:
                self.status.emit(f"Insufficient disk space. Need ~{estimated_output_size // (1024*1024)}MB, have {free_space // (1024*1024)}MB")
                self.done.emit(found, 0, 0, found, 0)
                return
        except OSError:
            pass

        converted = 0
        failed = 0
        skipped = 0
        renamed = 0

        current_batch = 1
        batch_start_idx = 0
        
        name_counters_by_dir: dict[Path, dict[str, int]] = {}

        for idx, src in enumerate(self.selected_files, start=1):
            if self._cancelled:
                skipped = found - idx + 1
                self.status.emit(f"Cancelled. {converted} converted, {skipped} skipped.")
                break

            while self._paused and not self._cancelled:
                self.msleep(100)

            if self._cancelled:
                skipped = found - idx + 1
                self.status.emit(f"Cancelled. {converted} converted, {skipped} skipped.")
                break

            try:
                if not src.exists():
                    raise FileNotFoundError(f"File not found: {src.name}")
                
                if src.stat().st_size == 0:
                    raise ValueError(f"Empty file: {src.name}")
                
                rel_parent = src.parent.relative_to(self.base_root)
                out_dir = out_root / rel_parent
                out_dir.mkdir(parents=True, exist_ok=True)
                
                if out_dir not in name_counters_by_dir:
                    name_counters_by_dir[out_dir] = {}

                try:
                    heif_file = pillow_heif.open_heif(src, convert_hdr_to_8bit=True)
                except Exception as e:
                    err_str = str(e).lower()
                    if "not a heif" in err_str or "invalid" in err_str or "signature" in err_str:
                        raise ValueError(f"Not a valid HEIC file: {src.name}")
                    raise
                
                num_images = len(heif_file)
                
                try:
                    for frame_idx, heif_image in enumerate(heif_file):
                        if self._cancelled:
                            break
                        
                        width, height = heif_image.size
                        if width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION:
                            self.status.emit(f"Warning: {src.name} is very large ({width}x{height}), may use lots of memory")
                        
                        if num_images > 1:
                            frame_stem = f"{src.stem}_frame{frame_idx + 1}"
                        else:
                            frame_stem = src.stem
                        
                        frame_stem = sanitize_filename(frame_stem)
                        
                        out_path, was_renamed, should_skip = unique_out_path(
                            out_dir, frame_stem, name_counters_by_dir[out_dir], self.skip_duplicates
                        )
                        if should_skip:
                            skipped += 1
                            self.status.emit(f"Skipped duplicate: {src.name}")
                            continue
                        if was_renamed:
                            renamed += 1
                        
                        if is_path_too_long(out_path):
                            frame_stem = frame_stem[:50]
                            out_path, was_renamed, should_skip = unique_out_path(
                                out_dir, frame_stem, name_counters_by_dir[out_dir], self.skip_duplicates
                            )
                            if should_skip:
                                skipped += 1
                                continue
                            if was_renamed:
                                renamed += 1
                            if is_path_too_long(out_path):
                                raise OSError(f"Output path too long: {out_path}")
                        
                        im = Image.frombytes(
                            heif_image.mode,
                            heif_image.size,
                            heif_image.data,
                            "raw",
                        )
                        
                        exif_data = heif_image.info.get('exif')
                        
                        im_rgb = im.convert("RGB")
                        
                        save_kwargs = {
                            "format": "JPEG",
                            "quality": 90,
                            "optimize": True
                        }
                        if exif_data:
                            save_kwargs["exif"] = exif_data
                        
                        im_rgb.save(out_path, **save_kwargs)
                        
                        im.close()
                        im_rgb.close()
                finally:
                    del heif_file

                converted += 1
                if num_images > 1:
                    self.status.emit(f"Converted {converted}/{found}: {src.name} ({num_images} frames)")
                else:
                    self.status.emit(f"Converted {converted}/{found}: {src.name}")
            except FileNotFoundError as e:
                failed += 1
                self.status.emit(f"Not found: {src.name}")
            except ValueError as e:
                failed += 1
                self.status.emit(f"Invalid: {src.name} - {e}")
            except PermissionError:
                failed += 1
                self.status.emit(f"Permission denied: {src.name}")
            except OSError as e:
                failed += 1
                self.status.emit(f"Error: {src.name} - {e}")
            except Exception as e:
                failed += 1
                self.status.emit(f"Failed: {src.name}")

            self.progress.emit(int((idx / found) * 100))

            if self.batch_mode and (idx - batch_start_idx) >= self.batch_size and idx < found:
                self.batch_complete.emit(current_batch, converted, found)
                self._paused = True
                current_batch += 1
                batch_start_idx = idx
                
                while self._paused and not self._cancelled:
                    self.msleep(100)

        self.done.emit(found, converted, failed, skipped, renamed)


class EnlargedPreviewDialog(QDialog):
    def __init__(self, file_path: Path, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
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


LARGE_BATCH_THRESHOLD = 100


class LargeBatchDialog(QDialog):
    PROCEED_ALL = 1
    PROCEED_BATCHED = 2
    CANCEL = 0
    
    def __init__(self, file_count: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Large Batch Detected")
        self.setModal(True)
        self.setMinimumWidth(500)
        self.result_choice = self.CANCEL
        self.batch_size = 50
        
        self.setStyleSheet(f"""
            QDialog {{
                background-color: {COLOR_BACKGROUND};
            }}
            QLabel {{
                color: {COLOR_PEARL_AQUA};
            }}
            QRadioButton {{
                color: {COLOR_PEARL_AQUA};
                font-size: 14px;
            }}
            QRadioButton::indicator {{
                width: 18px;
                height: 18px;
            }}
        """)
        
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(25, 25, 25, 25)
        
        title = QLabel(f"⚠️ Large Batch: {file_count} files")
        title.setFont(QFont("Arial", 20, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        
        desc = QLabel(
            "Processing many files at once may use significant memory and CPU.\n"
            "On older computers, this could cause slowdowns or freezing.\n\n"
            "How would you like to proceed?"
        )
        desc.setFont(QFont("Arial", 12))
        desc.setWordWrap(True)
        desc.setAlignment(Qt.AlignCenter)
        desc.setStyleSheet(f"color: {COLOR_SECONDARY_TEXT};")
        layout.addWidget(desc)
        
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setStyleSheet(f"background-color: {COLOR_GRAPHITE};")
        layout.addWidget(line)
        
        self.btn_group = QButtonGroup(self)
        
        self.radio_all = QRadioButton("Process all at once (faster, uses more memory)")
        self.radio_all.setChecked(True)
        self.btn_group.addButton(self.radio_all, self.PROCEED_ALL)
        layout.addWidget(self.radio_all)
        
        batch_layout = QHBoxLayout()
        self.radio_batched = QRadioButton("Process in batches of")
        self.btn_group.addButton(self.radio_batched, self.PROCEED_BATCHED)
        batch_layout.addWidget(self.radio_batched)
        
        self.batch_spinbox = QSpinBox()
        self.batch_spinbox.setRange(10, 500)
        self.batch_spinbox.setValue(50)
        self.batch_spinbox.setSingleStep(10)
        self.batch_spinbox.setFixedWidth(80)
        self.batch_spinbox.setStyleSheet(f"""
            QSpinBox {{
                background-color: {COLOR_GRAPHITE};
                color: {COLOR_PEARL_AQUA};
                border: 2px solid {COLOR_VERDIGRIS};
                border-radius: 4px;
                padding: 5px;
                font-size: 14px;
            }}
        """)
        batch_layout.addWidget(self.batch_spinbox)
        
        batch_label = QLabel("files (slower, saves memory)")
        batch_label.setStyleSheet(f"color: {COLOR_PEARL_AQUA};")
        batch_layout.addWidget(batch_label)
        batch_layout.addStretch()
        layout.addLayout(batch_layout)
        
        self.radio_batched.toggled.connect(self.batch_spinbox.setEnabled)
        self.batch_spinbox.setEnabled(False)
        
        layout.addSpacing(10)
        
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(15)
        
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setMinimumHeight(45)
        cancel_btn.setFont(QFont("Arial", 14))
        cancel_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {COLOR_BUTTON_SECONDARY};
                color: white;
                border: none;
                border-radius: 8px;
                padding: 10px 30px;
            }}
            QPushButton:hover {{
                background-color: #3a3b37;
            }}
        """)
        cancel_btn.clicked.connect(self.reject)
        
        proceed_btn = QPushButton("Proceed")
        proceed_btn.setMinimumHeight(45)
        proceed_btn.setFont(QFont("Arial", 14, QFont.Bold))
        proceed_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {COLOR_BUTTON_PRIMARY};
                color: white;
                border: none;
                border-radius: 8px;
                padding: 10px 30px;
            }}
            QPushButton:hover {{
                background-color: {COLOR_BUTTON_PRIMARY_HOVER};
            }}
        """)
        proceed_btn.clicked.connect(self.accept)
        
        btn_layout.addWidget(cancel_btn)
        btn_layout.addWidget(proceed_btn)
        layout.addLayout(btn_layout)
    
    def accept(self):
        self.result_choice = self.btn_group.checkedId()
        self.batch_size = self.batch_spinbox.value()
        super().accept()
    
    def reject(self):
        self.result_choice = self.CANCEL
        super().reject()


class DuplicateHandlingDialog(QDialog):
    RENAME = 1
    SKIP = 2
    CANCEL = 0
    
    def __init__(self, duplicate_count: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Duplicate Files Detected")
        self.setModal(True)
        self.setMinimumWidth(450)
        self.result_choice = self.CANCEL
        
        self.setStyleSheet(f"""
            QDialog {{
                background-color: {COLOR_BACKGROUND};
            }}
            QLabel {{
                color: {COLOR_PEARL_AQUA};
            }}
            QRadioButton {{
                color: {COLOR_PEARL_AQUA};
                font-size: 14px;
            }}
            QRadioButton::indicator {{
                width: 18px;
                height: 18px;
            }}
        """)
        
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(25, 25, 25, 25)
        
        title = QLabel(f"📋 {duplicate_count} Output Files Already Exist")
        title.setFont(QFont("Arial", 18, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        
        desc = QLabel(
            "Some JPEGs with matching names already exist in the output folder.\n"
            "How would you like to handle these?"
        )
        desc.setFont(QFont("Arial", 12))
        desc.setWordWrap(True)
        desc.setAlignment(Qt.AlignCenter)
        desc.setStyleSheet(f"color: {COLOR_SECONDARY_TEXT};")
        layout.addWidget(desc)
        
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setStyleSheet(f"background-color: {COLOR_GRAPHITE};")
        layout.addWidget(line)
        
        self.btn_group = QButtonGroup(self)
        
        self.radio_rename = QRadioButton("Convert anyway with new name (Photo_1.jpg)")
        self.radio_rename.setChecked(True)
        self.btn_group.addButton(self.radio_rename, self.RENAME)
        layout.addWidget(self.radio_rename)
        
        self.radio_skip = QRadioButton("Skip these files (keep existing JPEGs)")
        self.btn_group.addButton(self.radio_skip, self.SKIP)
        layout.addWidget(self.radio_skip)
        
        layout.addSpacing(10)
        
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(15)
        
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setMinimumHeight(45)
        cancel_btn.setFont(QFont("Arial", 14))
        cancel_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {COLOR_BUTTON_SECONDARY};
                color: white;
                border: none;
                border-radius: 8px;
                padding: 10px 30px;
            }}
            QPushButton:hover {{
                background-color: #3a3b37;
            }}
        """)
        cancel_btn.clicked.connect(self.reject)
        
        proceed_btn = QPushButton("Continue")
        proceed_btn.setMinimumHeight(45)
        proceed_btn.setFont(QFont("Arial", 14, QFont.Bold))
        proceed_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {COLOR_BUTTON_PRIMARY};
                color: white;
                border: none;
                border-radius: 8px;
                padding: 10px 30px;
            }}
            QPushButton:hover {{
                background-color: {COLOR_BUTTON_PRIMARY_HOVER};
            }}
        """)
        proceed_btn.clicked.connect(self.accept)
        
        btn_layout.addWidget(cancel_btn)
        btn_layout.addWidget(proceed_btn)
        layout.addLayout(btn_layout)
    
    def accept(self):
        self.result_choice = self.btn_group.checkedId()
        super().accept()
    
    def reject(self):
        self.result_choice = self.CANCEL
        super().reject()


class ThumbnailWorker(QThread):
    thumbnail_ready = pyqtSignal(int, bytes, int, int)  # index, image_data, width, height
    thumbnail_failed = pyqtSignal(int)  # index
    batch_done = pyqtSignal()

    def __init__(self, file_paths: list[Path]):
        super().__init__()
        self.file_paths = file_paths
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        try:
            from PIL import Image
            import pillow_heif
            pillow_heif.register_heif_opener()
        except Exception:
            for idx in range(len(self.file_paths)):
                self.thumbnail_failed.emit(idx)
            self.batch_done.emit()
            return

        for idx, file_path in enumerate(self.file_paths):
            if self._cancelled:
                break
            try:
                with Image.open(file_path) as img:
                    img.thumbnail((160, 160), Image.Resampling.LANCZOS)
                    img = img.convert("RGB")
                    img_data = img.tobytes("raw", "RGB")
                    self.thumbnail_ready.emit(idx, img_data, img.width, img.height)
            except Exception:
                self.thumbnail_failed.emit(idx)

        self.batch_done.emit()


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
        self.thumbnail_label.setText("Loading...")
        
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
        self.enlarge_btn.hide()  # Hidden until thumbnail loads
        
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

    def set_thumbnail(self, img_data: bytes, width: int, height: int):
        from PyQt5.QtGui import QImage
        qimage = QImage(img_data, width, height, width * 3, QImage.Format_RGB888)
        qimage = qimage.copy()
        pixmap = QPixmap.fromImage(qimage)
        if not pixmap.isNull():
            old_pixmap = self.thumbnail_label.pixmap()
            self.thumbnail_label.setPixmap(pixmap)
            del old_pixmap
            self.enlarge_btn.show()
        else:
            self.set_thumbnail_failed()

    def set_thumbnail_failed(self):
        self.thumbnail_label.setText("Preview\nUnavailable")
        self.enlarge_btn.hide()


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
        self.batch_mode = False
        self.batch_size = 50
        self.skip_duplicates = False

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
                self.worker.batch_complete.disconnect()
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
        self.status_label.setText("Scanning for HEIC files...")
        QApplication.processEvents()
        
        self._cleanup_thumbnail_worker()
        
        out_root = self.output_path
        self.heic_files = gather_heic_files(dropped, out_root)
        
        if not self.heic_files:
            QMessageBox.information(self, "No Files", "No HEIC/HEIF files found in the dropped items.")
            self.drop_zone.show()
            self.status_label.setText("")
            return
        
        file_count = len(self.heic_files)
        
        if file_count >= LARGE_BATCH_THRESHOLD:
            dialog = LargeBatchDialog(file_count, self)
            if dialog.exec_() != QDialog.Accepted:
                self.drop_zone.show()
                self.status_label.setText("")
                return
            
            self.batch_mode = (dialog.result_choice == LargeBatchDialog.PROCEED_BATCHED)
            self.batch_size = dialog.batch_size
        else:
            self.batch_mode = False
        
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
        
        if self.batch_mode:
            self.status_label.setText(f"Converting {len(selected_files)} files in batches of {self.batch_size}...")
        else:
            self.status_label.setText(f"Converting {len(selected_files)} files...")

        self._cleanup_worker()
        
        self.worker = ConvertWorker(
            selected_files, self.output_path, self.base_root,
            batch_mode=self.batch_mode, batch_size=self.batch_size,
            skip_duplicates=self.skip_duplicates
        )
        self.worker.progress.connect(self.progress_bar.setValue)
        self.worker.status.connect(self.status_label.setText)
        self.worker.done.connect(self.on_done)
        self.worker.batch_complete.connect(self._on_batch_complete)
        self.worker.start()

    def _on_batch_complete(self, batch_num: int, converted_so_far: int, total: int):
        remaining = total - converted_so_far
        reply = QMessageBox.question(
            self,
            f"Batch {batch_num} Complete",
            f"Converted {converted_so_far} of {total} files.\n"
            f"{remaining} files remaining.\n\n"
            "Continue with the next batch?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes
        )
        
        if reply == QMessageBox.Yes:
            self.worker.resume()
        else:
            self.worker.cancel()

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

        if skipped > 0:
            self.status_label.setText(
                f"Cancelled: {converted} converted, {failed} failed, {skipped} skipped."
            )
            QMessageBox.information(
                self,
                "Conversion Cancelled",
                f"Converted {converted} files before cancellation.\n{skipped} files were skipped.{renamed_note}\nOutput: {self.output_path}"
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
                f"Successfully converted {converted} of {found} files.{renamed_note}\nOutput: {self.output_path}"
            )


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = HEICConverter()
    window.show()
    sys.exit(app.exec_())
