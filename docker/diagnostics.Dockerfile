# Match the production Python base and dependency lock; application and snapshot
# are supplied by the diagnostic runner so revisions share exactly the same data.
FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8080 DATABASE=/app/data/search.sqlite
WORKDIR /app
COPY requirements-service.txt /tmp/requirements-service.txt
RUN pip install --no-cache-dir --require-hashes -r /tmp/requirements-service.txt
USER 65534:65534
EXPOSE 8080
CMD ["python", "scripts/service.py"]
