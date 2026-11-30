#!/usr/bin/env bash
set -euo pipefail

# Скачивание Qwen2.5-VL-3B-Instruct (Q4_K_M + mmproj-f16) в /opt/models/vision_bridge
TARGET_DIR="${1:-/opt/models/vision_bridge}"
REPO_BASE="https://huggingface.co/ggml-org/Qwen2.5-VL-3B-Instruct-GGUF/resolve/main"
MODEL_FILE="Qwen2.5-VL-3B-Instruct-Q4_K_M.gguf"
MMPROJ_FILE="mmproj-Qwen2.5-VL-3B-Instruct-f16.gguf"

mkdir -p "$TARGET_DIR"

CURL_OPTS=(-fL --retry 5 --retry-delay 3 -C -)
if [ -n "${ALL_PROXY:-}" ]; then
    CURL_OPTS+=(--proxy "$ALL_PROXY")
elif [ -n "${HTTPS_PROXY:-}" ]; then
    CURL_OPTS+=(--proxy "$HTTPS_PROXY")
fi

for f in "$MODEL_FILE" "$MMPROJ_FILE"; do
    echo ">>> Скачивание $f -> $TARGET_DIR/$f"
    curl "${CURL_OPTS[@]}" -o "$TARGET_DIR/$f" "$REPO_BASE/$f"
done

ls -lh "$TARGET_DIR"
