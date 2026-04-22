FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    STUDY_STUDIO_HOST=0.0.0.0 \
    STUDY_STUDIO_PORT=8000 \
    STUDY_STUDIO_DB_PATH=/app/runtime/study_studio.sqlite3

WORKDIR /app

RUN mkdir -p /app/runtime

COPY server.py index.html app.js styles.css question-library-template.json README.md ./
COPY data ./data

EXPOSE 8000

VOLUME ["/app/runtime"]

CMD ["python3", "server.py"]
