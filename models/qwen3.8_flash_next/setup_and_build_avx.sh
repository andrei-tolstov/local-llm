#!/usr/bin/env bash
# ==============================================================================
# Скрипт сборки Docker-образа NInfer Volta sm_70 с поддержкой Intel Xeon E5-2650 v2 (AVX 1.0)
# Движок: форк https://github.com/andrei-tolstov/ninfer-v100 (ветка feat/e5-2650v2-avx-support)
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

IMAGE_TAG="${IMAGE_NAME:-ninfer-v100:e5-2650v2-avx}"

echo "======================================================================"
echo " Сборка образа $IMAGE_TAG..."
echo " Движок: andrei-tolstov/ninfer-v100 (feat/e5-2650v2-avx-support)"
echo " Архитектура: Volta (sm_70) + CPU AVX 1.0 (E5-2650 v2, без AVX2)"
echo "======================================================================"

mkdir -p bin

# Если локальный бинарник уже скомпилирован в /root/ninfer-v100, используем его для мгновенной сборки
if [ -f "/root/ninfer-v100/build/apps/ninfer-serve" ]; then
    echo "[1/3] Обнаружен локально скомпилированный ninfer-serve в /root/ninfer-v100/build/apps/ninfer-serve"
    cp -v "/root/ninfer-v100/build/apps/ninfer-serve" bin/ninfer-serve
    chmod +x bin/ninfer-serve
    DOCKERFILE="Dockerfile.ninfer-v100-avx.local"
elif [ -f "bin/ninfer-serve" ]; then
    echo "[1/3] Используется существующий бинарник bin/ninfer-serve"
    chmod +x bin/ninfer-serve
    DOCKERFILE="Dockerfile.ninfer-v100-avx.local"
else
    echo "[1/3] Локальный бинарник не найден. Полная многоэтапная сборка из GitHub..."
    DOCKERFILE="Dockerfile.ninfer-v100-avx"
fi

echo "[2/3] Сборка Docker-образа с помощью $DOCKERFILE..."
docker build -f "$DOCKERFILE" -t "$IMAGE_TAG" .

echo "[3/3] Верификация собранного образа..."
docker run --rm --gpus all "$IMAGE_TAG" ninfer-serve --version

echo ""
echo "[OK] Образ $IMAGE_TAG успешно собран и верифицирован!"
