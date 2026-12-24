FROM python:3.11-slim

# INSTALL_DEV=true adds pytest etc. for local testing; production builds leave it off.
ARG INSTALL_DEV=false

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt requirements-dev.txt ./
RUN pip install -r requirements.txt \
 && if [ "$INSTALL_DEV" = "true" ]; then pip install -r requirements-dev.txt; fi

COPY backend ./backend
COPY frontend ./frontend
COPY migrations ./migrations
COPY scripts ./scripts
COPY sample_documents/demo ./sample_documents/demo
COPY alembic.ini ./alembic.ini
COPY docker/start.sh ./start.sh

# sed strips CR in case the script was checked out with Windows line endings.
RUN sed -i 's/\r$//' ./start.sh && chmod 755 ./start.sh && useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ.get('PORT','8000'), timeout=4)"

CMD ["./start.sh"]
