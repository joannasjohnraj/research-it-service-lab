FROM python:3.12-slim
ARG APP_VERSION=development
ARG SOURCE_REVISION=unknown
LABEL org.opencontainers.image.version=$APP_VERSION org.opencontainers.image.revision=$SOURCE_REVISION
ENV APP_VERSION=$APP_VERSION
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOST=0.0.0.0 PORT=8000 DB_PATH=/data/tracker.sqlite3
WORKDIR /app
RUN groupadd --gid 10001 tracker && useradd --uid 10001 --gid tracker --no-create-home tracker && mkdir /data && chown tracker:tracker /data
COPY --chown=tracker:tracker app.py ./app.py
USER 10001:10001
EXPOSE 8000
CMD ["python", "app.py"]
