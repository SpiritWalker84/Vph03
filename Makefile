# Локальные команды из корня репозитория (используйте venv — системный python3 без зависимостей даст ModuleNotFoundError: google).

.PHONY: venv install oauth-export-refresh-token

venv:
	python3 -m venv .venv

install:
	.venv/bin/pip install -r requirements.txt

oauth-export-refresh-token:
	@test -x .venv/bin/python || { echo "Сначала: make venv && make install"; exit 1; }
	.venv/bin/python -m google_integration.google_drive_crud oauth-export-refresh-token
