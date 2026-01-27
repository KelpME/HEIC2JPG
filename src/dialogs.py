from pathlib import Path

from PyQt5.QtWidgets import (
    QDialog, QLabel, QVBoxLayout, QHBoxLayout, QWidget,
    QPushButton, QRadioButton, QButtonGroup, QFrame
)
from PyQt5.QtGui import QFont, QPixmap
from PyQt5.QtCore import Qt

from .constants import (
    COLOR_BACKGROUND, COLOR_PEARL_AQUA, COLOR_SECONDARY_TEXT,
    COLOR_BUTTON_PRIMARY, COLOR_BUTTON_PRIMARY_HOVER, COLOR_BUTTON_SECONDARY,
    COLOR_GRAPHITE
)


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


class LargeBatchWarningDialog(QDialog):
    """Simple warning dialog for large batches - just proceed or cancel."""
    
    def __init__(self, file_count: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Large Batch Detected")
        self.setModal(True)
        self.setMinimumWidth(450)
        
        self.setStyleSheet(f"""
            QDialog {{
                background-color: {COLOR_BACKGROUND};
            }}
            QLabel {{
                color: {COLOR_PEARL_AQUA};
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
            "Processing many files may take a while.\n"
            "You can cancel at any time using the Cancel button.\n\n"
            "Continue with conversion?"
        )
        desc.setFont(QFont("Arial", 12))
        desc.setWordWrap(True)
        desc.setAlignment(Qt.AlignCenter)
        desc.setStyleSheet(f"color: {COLOR_SECONDARY_TEXT};")
        layout.addWidget(desc)
        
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


class FolderModeDialog(QDialog):
    SINGLE_OUTPUT = 1
    IN_PLACE_ORGANIZED = 2
    CANCEL = 0
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Folder Conversion Mode")
        self.setModal(True)
        self.setMinimumWidth(500)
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
        
        title = QLabel("📁 Folder Detected")
        title.setFont(QFont("Arial", 20, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        
        desc = QLabel(
            "You dropped a folder. How would you like to organize the converted JPEGs?"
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
        
        self.radio_single = QRadioButton("Single Output Location")
        self.radio_single.setChecked(True)
        self.btn_group.addButton(self.radio_single, self.SINGLE_OUTPUT)
        layout.addWidget(self.radio_single)
        
        single_desc = QLabel(
            "All JPEGs go to one \"JPEG FILES\" folder, preserving subfolder structure."
        )
        single_desc.setFont(QFont("Arial", 11))
        single_desc.setStyleSheet(f"color: {COLOR_SECONDARY_TEXT}; margin-left: 30px; margin-bottom: 10px;")
        single_desc.setWordWrap(True)
        layout.addWidget(single_desc)
        
        self.radio_organized = QRadioButton("In-Place Organized")
        self.btn_group.addButton(self.radio_organized, self.IN_PLACE_ORGANIZED)
        layout.addWidget(self.radio_organized)
        
        organized_desc = QLabel(
            "Creates a \"JPEG_YYYY-MM-DD\" folder inside each subfolder that contains HEIC files. "
            "JPEGs stay organized next to their originals."
        )
        organized_desc.setFont(QFont("Arial", 11))
        organized_desc.setStyleSheet(f"color: {COLOR_SECONDARY_TEXT}; margin-left: 30px;")
        organized_desc.setWordWrap(True)
        layout.addWidget(organized_desc)
        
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
