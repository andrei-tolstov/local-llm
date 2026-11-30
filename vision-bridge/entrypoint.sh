#!/bin/sh
set -eu

MODE="${VISION_MODE:-hybrid}"
PORT="${VISION_BRIDGE_PORT:-8095}"
VLM_PORT="${VLM_INTERNAL_PORT:-18095}"
MODEL="${VLM_MODEL_PATH:-/models/Qwen2.5-VL-3B-Instruct-Q4_K_M.gguf}"
MMPROJ="${VLM_MMPROJ_PATH:-/models/mmproj-Qwen2.5-VL-3B-Instruct-f16.gguf}"
THREADS="${VLM_THREADS:-11}"
THREADS_BATCH="${VLM_THREADS_BATCH:-11}"
CTX="${VLM_CTX:-4096}"

if [ "$MODE" != "ocr_only" ] && [ -f "$MODEL" ] && [ -f "$MMPROJ" ]; then
    echo "[vision-bridge] Запуск llama-server (CPU AVX1, 0 VRAM): $MODEL + $MMPROJ"
    /usr/local/bin/llama-server \
        -m "$MODEL" \
        --mmproj "$MMPROJ" \
        --host 127.0.0.1 \
        --port "$VLM_PORT" \
        --ctx-size "$CTX" \
        --threads "$THREADS" \
        --threads-batch "$THREADS_BATCH" \
        --parallel 1 \
        --no-warmup &
    VLM_PID=$!

    echo "[vision-bridge] Ожидание готовности llama-server на 127.0.0.1:$VLM_PORT..."
    READY=0
    for _ in $(seq 1 90); do
        if ! kill -0 "$VLM_PID" 2>/dev/null; then
            echo "[vision-bridge] ПРЕДУПРЕЖДЕНИЕ: llama-server завершился, работаем в режиме ocr_only"
            break
        fi
        if curl -sf "http://127.0.0.1:$VLM_PORT/health" >/dev/null 2>&1; then
            READY=1
            echo "[vision-bridge] llama-server готов!"
            break
        fi
        sleep 1
    done
    if [ "$READY" -eq 0 ]; then
        echo "[vision-bridge] ПРЕДУПРЕЖДЕНИЕ: llama-server не ответил за 90с, продолжение с фоллбэком на OCR"
    fi
else
    if [ "$MODE" != "ocr_only" ]; then
        echo "[vision-bridge] ПРЕДУПРЕЖДЕНИЕ: файлы модели ($MODEL / $MMPROJ) не найдены — запуск в режиме ocr_only"
    else
        echo "[vision-bridge] Режим VISION_MODE=ocr_only (llama-server не запускается)"
    fi
fi

exec uvicorn app:app --host 0.0.0.0 --port "$PORT" --log-level info
