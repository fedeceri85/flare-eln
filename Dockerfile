FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV FLARE_MEDIA_ROOT=/media
ENV FLARE_MEDIA_BOUNDARY=/media
# Links that carry a selection of animals can exceed gunicorn's default 4094-byte
# request line; 8190 is its maximum. Compose's gunicorn command adds its own options.
ENV GUNICORN_CMD_ARGS="--limit-request-line 8190"

WORKDIR /app
RUN mkdir -p /media

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt
COPY . .
ARG FLARE_VERSION=dev
ENV FLARE_VERSION=${FLARE_VERSION}
RUN python manage.py collectstatic --noinput

EXPOSE 8000

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
