# ==============================================================================
# Production Dockerfile for Enterprise Video KYC FastAPI Backend
# ==============================================================================

FROM python:3.11-slim

WORKDIR /app

# Install system dependencies for OpenCV headless and networking
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libgl1 \
    libglib2.0-0 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application source code & pre-fetch OpenCV Zoo YuNet + SFace ONNX weights
COPY app/ ./app/
COPY .env.example .env
RUN mkdir -p /app/models && \
    curl -fsSL "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx" -o /app/models/face_detection_yunet_2023mar.onnx && \
    curl -fsSL "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx" -o /app/models/face_recognition_sface_2021dec.onnx

# Expose FastAPI port
EXPOSE 8000

# Healthcheck
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
  CMD curl -f http://localhost:8000/health || exit 1

# Launch ASGI server
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
