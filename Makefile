.PHONY: start install clean help

help:
	@echo "Available commands:"
	@echo "  make start    - Start the HEIC to JPEG converter"
	@echo "  make install  - Create virtual environment and install dependencies"
	@echo "  make clean    - Remove virtual environment"

start:
	@if [ ! -d "venv" ]; then \
		echo "Virtual environment not found. Run 'make install' first."; \
		exit 1; \
	fi
	./venv/bin/python main.py

install:
	python -m venv venv
	./venv/bin/pip install --upgrade pip
	./venv/bin/pip install -r requirements.txt
	@echo "Installation complete! Run 'make start' to launch the application."

clean:
	rm -rf venv
	@echo "Virtual environment removed."
