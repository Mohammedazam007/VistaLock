FROM python:3.12-slim AS models
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=4 \
    YOLO_CONFIG_DIR=/tmp/yolo MPLCONFIGDIR=/tmp/matplotlib HOME=/tmp
RUN python -m pip install --no-cache-dir --timeout 120 --retries 3 \
    --extra-index-url https://download.pytorch.org/whl/cpu torch==2.10.0+cpu torchvision==0.25.0+cpu
COPY worker-requirements.txt .
RUN python -m pip install --no-cache-dir --timeout 120 -r worker-requirements.txt && \
    python -m pip install --no-cache-dir --no-deps ultralytics==8.4.187
COPY ocr/ ./ocr/
RUN python -c "import easyocr; easyocr.Reader(['en'], gpu=False, model_storage_directory='/app/ocr', verbose=False)"
COPY models/best.pt ./models/
FROM models
RUN groupadd --system --gid 10001 recognition && \
    useradd --system --uid 10001 --gid recognition --home-dir /tmp --no-create-home recognition
# Request-scoped temporary files must outlive the streaming response.
RUN python -m pip install --no-cache-dir "fastapi>=0.118"
COPY *.py ./
USER 10001:10001
CMD ["uvicorn", "worker:app", "--host", "0.0.0.0", "--port", "8090", "--no-access-log"]
