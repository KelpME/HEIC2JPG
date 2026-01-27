import sys

from PyQt5.QtWidgets import QApplication

from src.converter import HEICConverter


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = HEICConverter()
    window.show()
    sys.exit(app.exec_())
