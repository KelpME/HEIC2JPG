from pathlib import Path

from PyQt5.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout,
    QPushButton, QCheckBox, QGraphicsDropShadowEffect, QLayout, QSizePolicy
)
from PyQt5.QtGui import QFont, QPixmap, QColor
from PyQt5.QtCore import Qt, QRect, QSize, QPoint

from .constants import COLOR_VERDIGRIS, COLOR_GRAPHITE, COLOR_PEARL_AQUA
from .dialogs import EnlargedPreviewDialog


class FlowLayout(QLayout):
    def __init__(self, parent=None, margin=15, spacing=15):
        super().__init__(parent)
        self.setContentsMargins(margin, margin, margin, margin)
        self._spacing = spacing
        self._items = []

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index):
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def spacing(self):
        return self._spacing

    def setSpacing(self, spacing):
        self._spacing = spacing

    def expandingDirections(self):
        return Qt.Orientations()

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        size += QSize(margins.left() + margins.right(), margins.top() + margins.bottom())
        return size

    def _do_layout(self, rect, test_only):
        margins = self.contentsMargins()
        effective_rect = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        
        # First pass: calculate rows
        rows = []
        current_row = []
        row_width = 0
        line_height = 0
        
        for item in self._items:
            widget = item.widget()
            if widget is None or not widget.isVisible():
                continue
            
            item_size = item.sizeHint()
            item_width = item_size.width()
            
            if row_width + item_width + (self._spacing if current_row else 0) > effective_rect.width() and current_row:
                rows.append((current_row, row_width, line_height))
                current_row = []
                row_width = 0
                line_height = 0
            
            current_row.append((item, item_size))
            row_width += item_width + (self._spacing if len(current_row) > 1 else 0)
            line_height = max(line_height, item_size.height())
        
        if current_row:
            rows.append((current_row, row_width, line_height))
        
        # Second pass: position items centered
        y = effective_rect.y()
        for row_items, row_width, row_height in rows:
            x_offset = (effective_rect.width() - row_width) // 2
            x = effective_rect.x() + x_offset
            
            for item, item_size in row_items:
                if not test_only:
                    item.setGeometry(QRect(QPoint(x, y), item_size))
                x += item_size.width() + self._spacing
            
            y += row_height + self._spacing
        
        return y - self._spacing - rect.y() + margins.bottom() if rows else margins.bottom()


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
        
        self.filename_label = QLabel(file_path.stem)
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
        script_dir = Path(__file__).parent.parent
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
