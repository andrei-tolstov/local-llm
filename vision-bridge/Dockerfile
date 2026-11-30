# syntax=docker/dockerfile:1.7
# ==============================================================================
# Гибридный сервис OCR + VLM в оперативной памяти (CPU-only, 0 VRAM)
# Оптимизирован под Intel Xeon E5-2696 v2 / E5-2650 v2 (AVX 1.0 + F16C, без AVX2)
# ==============================================================================

FROM debian:bookworm-slim AS builder

ARG DEBIAN_FRONTEND=noninteractive
ARG LLAMA_CPP_REPO=https://github.com/ggml-org/llama.cpp.git

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    git \
    cmake \
    ninja-build \
    build-essential \
    pkg-config \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /src
RUN git clone --depth 1 ${LLAMA_CPP_REPO} /src/llama.cpp

# Сборка llama-server строго под Ivy Bridge CPU (AVX1 + F16C, без AVX2/FMA/BMI2/AVX512 и без CUDA)
RUN cmake -S /src/llama.cpp -B /build -G Ninja \
        -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_C_FLAGS="-march=ivybridge -O3" \
        -DCMAKE_CXX_FLAGS="-march=ivybridge -O3" \
        -DBUILD_SHARED_LIBS=OFF \
        -DGGML_NATIVE=OFF \
        -DGGML_BACKEND_DL=OFF \
        -DGGML_CPU_ALL_VARIANTS=OFF \
        -DGGML_SSE42=ON \
        -DGGML_AVX=ON \
        -DGGML_F16C=ON \
        -DGGML_AVX2=OFF \
        -DGGML_BMI2=OFF \
        -DGGML_FMA=OFF \
        -DGGML_AVX_VNNI=OFF \
        -DGGML_AVX512=OFF \
        -DGGML_CUDA=OFF \
        -DLLAMA_CURL=OFF \
        -DLLAMA_BUILD_TESTS=OFF \
        -DLLAMA_BUILD_EXAMPLES=OFF \
        -DLLAMA_BUILD_SERVER=ON \
    && cmake --build /build --parallel $(nproc) --target llama-server \
    && strip /build/bin/llama-server

# --- Runtime Stage ---
FROM python:3.11-slim-bookworm AS runtime

ARG DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    libgomp1 \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /build/bin/llama-server /usr/local/bin/llama-server
RUN chmod +x /usr/local/bin/llama-server

WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# Прогреваем модели RapidOCR (PP-OCRv4) на этапе сборки, чтобы контейнер работал офлайн
RUN python3 -c "from rapidocr_onnxruntime import RapidOCR; RapidOCR(); print('RapidOCR ready')"

COPY app.py /app/app.py
COPY entrypoint.sh /app/entrypoint.sh
RUN chmod +x /app/entrypoint.sh

ENV VISION_MODE=hybrid \
    VISION_BRIDGE_PORT=8095 \
    VLM_INTERNAL_PORT=18095 \
    VLM_MODEL_PATH=/models/Qwen2.5-VL-3B-Instruct-Q4_K_M.gguf \
    VLM_MMPROJ_PATH=/models/mmproj-Qwen2.5-VL-3B-Instruct-f16.gguf \
    VLM_THREADS=11 \
    VLM_THREADS_BATCH=11 \
    VLM_CTX=4096 \
    VLM_MAX_EDGE=1280 \
    VLM_TIMEOUT_SEC=120 \
    VLM_MAX_TOKENS=1024 \
    CACHE_MAX_ITEMS=256

EXPOSE 8095

HEALTHCHECK --interval=20s --timeout=5s --retries=15 --start-period=15s \
    CMD curl -sf http://127.0.0.1:8095/health >/dev/null || exit 1

ENTRYPOINT ["/app/entrypoint.sh"]
