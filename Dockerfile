FROM python:3.12.16-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp PHOTOLAB_DEMO_MODE=1
WORKDIR /app
COPY requirements-docker.txt .
RUN pip install --no-cache-dir -r requirements-docker.txt && useradd --uid 10001 --create-home photolab
COPY photolab ./photolab
COPY app.py ./app.py
COPY deploy/entrypoint.py ./deploy/entrypoint.py
USER 10001:10001
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=4)"
ENTRYPOINT ["python", "deploy/entrypoint.py"]
