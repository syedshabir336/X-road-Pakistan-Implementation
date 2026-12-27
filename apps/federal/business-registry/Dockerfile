FROM python:3.15-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini .
EXPOSE 8000
CMD ["uvicorn", "app.business_registry_main:app", "--host", "0.0.0.0", "--port", "8000"]
