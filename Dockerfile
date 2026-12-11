# ---- StudyLog API container image ----
# Small official Python base image
FROM python:3.12-slim

# Do not write .pyc files and print logs immediately
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

WORKDIR /app

# Install dependencies first so Docker can cache this layer
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the application code
COPY app/ ./app/

# Run as a non-root user for better security
RUN useradd --create-home appuser && mkdir -p /var/log/app && chown appuser /var/log/app
USER appuser

EXPOSE 8000

# Docker checks the /health endpoint to know if the container is healthy
HEALTHCHECK --interval=15s --timeout=3s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

# Gunicorn is a production web server for Python apps (1 worker keeps metrics simple)
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "4", "--chdir", "app", "app:app"]
