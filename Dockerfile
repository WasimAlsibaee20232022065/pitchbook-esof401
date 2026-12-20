# PitchBook API image
FROM python:3.12-slim

# no .pyc files, print logs straight away (important for docker logs)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080

WORKDIR /srv/pitchbook

# 1) dependencies first -> this layer is cached until requirements.txt changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 2) then the source code
COPY pitchbook/ ./pitchbook/

# 3) do not run as root; /logs is where the JSON log file is written
RUN useradd --create-home pitchbook && mkdir -p /logs && chown pitchbook /logs
USER pitchbook

EXPOSE 8080

# Docker marks the container healthy/unhealthy by calling /health every 15 s
HEALTHCHECK --interval=15s --timeout=3s --start-period=5s --retries=3 \
  CMD python -c "import urllib.request,sys; urllib.request.urlopen('http://localhost:8080/health'); sys.exit(0)" || exit 1

# gunicorn = production WSGI server. One worker keeps all Prometheus counters in one process;
# 4 threads still serve requests in parallel.
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "1", "--threads", "4", "pitchbook.api:app"]
