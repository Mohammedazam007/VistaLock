FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt
RUN groupadd --system --gid 10001 vistalock \
    && useradd --system --uid 10001 --gid vistalock --home-dir /app --no-create-home vistalock
COPY --chown=vistalock:vistalock app ./app
USER 10001:10001

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
