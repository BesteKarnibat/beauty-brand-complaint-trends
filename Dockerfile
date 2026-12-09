# Beauty Complaint Radar on Cloud Run: Streamlit + DuckDB over Parquet/CSV in GCS + MongoDB Atlas.
# Built by infra/deploy_dashboard.sh (gcloud run deploy --source .). No data in the image: DuckDB reads
# gs://adsp32030-amazon-reviews (DATA_ROOT) with the service account; the Atlas URI comes from Secret Manager.
FROM python:3.13-slim
WORKDIR /app
COPY dashboard/requirements.txt dashboard/requirements.txt
RUN pip install --no-cache-dir -r dashboard/requirements.txt
COPY dashboard/ dashboard/
COPY queries/02_rise_above_category.sql queries/03_complaints_vs_share.sql queries/06_reviewers.sql queries/
COPY .streamlit/ .streamlit/
ENV DATA_ROOT=gs://adsp32030-amazon-reviews \
    PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["sh", "-c", "streamlit run dashboard/app.py --server.port=${PORT:-8080} --server.address=0.0.0.0 --server.headless=true"]
