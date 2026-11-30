#!/usr/bin/env bash
# ==============================================================================
# Загрузка GGUF-пакета SC117/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-GGUF
# для движка Strata (jmnargi/Strata-V100): IQ3_S + mmproj + strata/rt (MTP).
#   ./download_model_strata.sh [gguf_dir] [strata_data_dir]
# ==============================================================================
set -euo pipefail

TARGET_DIR="${1:-${STRATA_MODELS_DIR:-/opt/models/flash_next/gguf}}"
DATA_DIR="${2:-${STRATA_DATA_DIR:-/opt/models/flash_next/strata}}"
MTP_RT_DIR="${DATA_DIR}/mtp/rt"

HF_REPO="SC117/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-GGUF"
HF_BASE_URL="${HF_ENDPOINT:-https://huggingface.co}/${HF_REPO}/resolve/main"

mkdir -p "$TARGET_DIR" "$MTP_RT_DIR"

download() {
    local url="${1}" dst_dir="${2}" dst_name="${3}" expected_size="${4}"
    local full="${dst_dir}/${dst_name}"
    if [ -f "$full" ] && [ "$(stat -c %s "$full")" = "$expected_size" ]; then
        echo "[OK] Уже на месте: $full ($expected_size B)"
        return 0
    fi
    echo "[*] Скачиваю $dst_name -> $dst_dir ($((expected_size / 1024 / 1024)) MiB)..."
    local n=0
    while [ $n -lt 5 ]; do
        n=$((n + 1))
        if command -v aria2c >/dev/null 2>&1 && [ -z "${ALL_PROXY:-}" ]; then
            if aria2c --allow-overwrite=false --auto-file-renaming=false --continue=true \
                --max-connection-per-server=16 --split=16 --max-concurrent-downloads=1 \
                --file-allocation=none --summary-interval=10 "$url" --dir "$dst_dir" -o "$dst_name"; then
                break
            fi
        else
            if curl -L -C - --fail --retry 5 --retry-delay 5 --progress-bar -o "$full" "$url"; then
                break
            fi
        fi
        echo "[!] Повтор ($n/5) через 5 с..."; sleep 5
    done
    local actual
    actual=$(stat -c %s "$full" 2>/dev/null || echo 0)
    if [ "$actual" != "$expected_size" ]; then
        echo "ОШИБКА: $full — размер $actual, ожидалось $expected_size"
        exit 1
    fi
    echo "[OK] Проверен размер: $dst_name = $actual"
}

echo "======================================================================"
echo " Загрузка SC117/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-GGUF (IQ3_S)"
echo " GGUF:   $TARGET_DIR"
echo " MTP rt: $MTP_RT_DIR"
echo "======================================================================"

download "${HF_BASE_URL}/IQ3_S/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-IQ3_S-00001-of-00002.gguf" \
    "$TARGET_DIR" "Qwen3.8-Flash-Next-GSQ-RCO-abliterated-IQ3_S-00001-of-00002.gguf" 55063448064

download "${HF_BASE_URL}/IQ3_S/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-IQ3_S-00002-of-00002.gguf" \
    "$TARGET_DIR" "Qwen3.8-Flash-Next-GSQ-RCO-abliterated-IQ3_S-00002-of-00002.gguf" 28800138432

download "${HF_BASE_URL}/mmproj-Qwen3.8-Flash-Next-BF16.gguf" \
    "$TARGET_DIR" "mmproj-Qwen3.8-Flash-Next-BF16.gguf" 907542944

download "${HF_BASE_URL}/strata/rt/dense.bin"       "$MTP_RT_DIR" "dense.bin"       116099072
download "${HF_BASE_URL}/strata/rt/dense.txt"       "$MTP_RT_DIR" "dense.txt"       1880
download "${HF_BASE_URL}/strata/rt/draft_vocab.bin" "$MTP_RT_DIR" "draft_vocab.bin" 425196
download "${HF_BASE_URL}/strata/rt/experts.bin"     "$MTP_RT_DIR" "experts.bin"     707788800

echo "======================================================================"
echo " Все файлы SC117 IQ3_S + mmproj + strata/rt готовы!"
echo "======================================================================"
