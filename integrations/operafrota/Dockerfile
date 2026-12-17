FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/gateway:/upstream DJANGO_SETTINGS_MODULE=edson_config.settings
WORKDIR /gateway
COPY requirements.txt ./requirements.txt
RUN --mount=type=secret,id=build_ca \
    set -eu; \
    if [ -f /run/secrets/build_ca ]; then export PIP_CERT=/run/secrets/build_ca; fi; \
    pip install --no-cache-dir -r requirements.txt
COPY --chown=1000:1000 corporate_access ./corporate_access
COPY --chown=1000:1000 edson_config ./edson_config
RUN useradd --uid 1000 --create-home operafrota
USER 1000:1000
EXPOSE 8000
CMD ["sh", "-c", "python -m django collectstatic --noinput >/dev/null && exec gunicorn edson_config.wsgi:application --bind 0.0.0.0:8000 --workers 1 --threads 2 --timeout 90 --error-logfile -"]
