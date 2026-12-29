FROM python:3.15-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY apps/federal/education-registry/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY apps/federal/education-registry/app ./app
COPY xroad/policies /xroad/policies
COPY apps/federal/education-registry/portal ./portal
COPY apps/federal/education-registry/national-portal ./national-portal
COPY apps/federal/education-registry/university-portal ./university-portal
COPY apps/federal/education-registry/ibcc-portal ./ibcc-portal
COPY apps/federal/education-registry/board-portal ./board-portal
COPY apps/federal/education-registry/school-portal ./school-portal
COPY apps/provincial/balochistan/directorate-portal ./balochistan-directorate-portal
COPY apps/federal/education-registry/student-portal ./student-portal
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
