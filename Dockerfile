FROM python:3.12-slim
ARG HOUSE_SOURCE_REVISION=unknown
LABEL org.opencontainers.image.revision="${HOUSE_SOURCE_REVISION}"
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --uid 10001 appuser
COPY . .
USER appuser
EXPOSE 8000
CMD ["gunicorn","--bind","0.0.0.0:8000","--workers","2","--timeout","30","app:app"]
