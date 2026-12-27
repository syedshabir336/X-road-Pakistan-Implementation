FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY portal ./portal
COPY national-portal ./national-portal
COPY university-portal ./university-portal
COPY ibcc-portal ./ibcc-portal
COPY board-portal ./board-portal
COPY school-portal ./school-portal
COPY directorate-portal ./directorate-portal
COPY student-portal ./student-portal
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
