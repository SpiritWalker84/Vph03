FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV CRM_DATABASE_PATH=/app/data/crm.db

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ /app/backend/
COPY web_crm/ /app/web_crm/
COPY google_integration/ /app/google_integration/
COPY data/ /app/data/

EXPOSE 8000 5000

# По умолчанию API; для UI переопределите command в compose.
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
