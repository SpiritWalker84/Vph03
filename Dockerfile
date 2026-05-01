FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ /app/src/

EXPOSE 8000

# Запуск из каталога src: модули google_sheets_crud, report_service, web.app
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--chdir", "/app/src", "--workers", "2", "web.app:app"]
