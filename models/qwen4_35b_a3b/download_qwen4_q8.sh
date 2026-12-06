#!/usr/bin/env bash
# ==============================================================================
# Загрузка Qwen4-35B-A3B в Q8_0 для движка Strata (геометрия q4_lite).
#
#   ./download_qwen4_q8.sh [target_dir]        # по умолчанию /opt/models/qwen4_35b_a3b
#   ./download_qwen4_q8.sh --dry-run [dir]     # манифест без скачивания
#
# Ограничение канала - 70 Мбит/с (MAX_OVERALL_LIMIT): лимит общий на процесс
# aria2c, поэтому держится и при нескольких соединениях на файл.
#
# Состав (58.46 GiB):
#   markldn/Qwen4-35B-A3B-Q8-Strata  - Q8_0, уже разложенный под q4_lite
#                                      (+ pack: dense.bin, tokenizer, профиль)
#   unsloth/Qwen4-35B-A3B-GGUF       - шард 2 Q8_0 (PLE/engram-таблица),
#                                      MTP-sidecar, mmproj
# ==============================================================================
set -euo pipefail

MAX_OVERALL_LIMIT="${MAX_OVERALL_LIMIT:-8500K}"   # 8 704 000 Б/с = 69.6 Мбит/с
SPLIT="${SPLIT:-8}"
TARGET_DIR=""
DRY_RUN=0

for arg in "$@"; do
    case "$arg" in
        --dry-run|-n) DRY_RUN=1 ;;
        *) TARGET_DIR="$arg" ;;
    esac
done
TARGET_DIR="${TARGET_DIR:-/opt/models/qwen4_35b_a3b}"

HF_HOST="${HF_ENDPOINT:-https://huggingface.co}"
REPO_MARK="markldn/Qwen4-35B-A3B-Q8-Strata"
REPO_UN="unsloth/Qwen4-35B-A3B-GGUF"

# repo | путь в репозитории | локальный путь | размер (B) | sha256 ('-' = нет LFS)
MANIFEST=(
  "$REPO_MARK|qwen4-35b-a3b-q8-flashnext-layout.gguf|qwen4-35b-a3b-q8-flashnext-layout.gguf|37317581696|f3ddcc14a695b7809071f2af4bb5dbd661a8ea053db2399ab0268f6b031d7534"
  "$REPO_MARK|strata-pack-q4lite-q8/dense.bin|pack/dense.bin|776098304|592b2e1fe3aca33a22e752fa0634d478d7822959d19b97b07feb6fd2ca3dbd92"
  "$REPO_MARK|strata-pack-q4lite-q8/expert-profile-neutral.bin|pack/expert-profile-neutral.bin|81944|2d2b771dcf90d3a9d56b0ebb4180717eade94adbf4392308dfe90782040a292c"
  "$REPO_MARK|strata-pack-q4lite-q8/index.txt|pack/index.txt|77082|-"
  "$REPO_MARK|strata-pack-q4lite-q8/conversions.json|pack/conversions.json|138363|-"
  "$REPO_MARK|strata-pack-q4lite-q8/compat-bf16.json|pack/compat-bf16.json|32490|-"
  "$REPO_MARK|strata-pack-q4lite-q8/native_experts.txt|pack/native_experts.txt|2685|-"
  "$REPO_MARK|strata-pack-q4lite-q8/tokenizer/chat_template.jinja|pack/tokenizer/chat_template.jinja|11373|-"
  "$REPO_MARK|strata-pack-q4lite-q8/tokenizer/merges.txt|pack/tokenizer/merges.txt|3353258|-"
  "$REPO_MARK|strata-pack-q4lite-q8/tokenizer/token_type.json|pack/tokenizer/token_type.json|744960|-"
  "$REPO_MARK|strata-pack-q4lite-q8/tokenizer/tokenizer.json|pack/tokenizer/tokenizer.json|525|-"
  "$REPO_MARK|strata-pack-q4lite-q8/tokenizer/vocab.json|pack/tokenizer/vocab.json|5737005|-"
  "$REPO_UN|Q8_0/Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf|Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf|21760487616|537fac733dd303202d4d13e517fd27eb0726b4e6452a45ae6540fa5db067ba0e"
  "$REPO_UN|MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf|mtp-Qwen4-35B-A3B-Q8_0.gguf|2006805984|397b01d27efe1fc0f3f53bafb33f9d4f065cb1c22d7e4b5d042823e03b571f89"
  "$REPO_UN|mmproj-BF16.gguf|mmproj-BF16.gguf|902822144|db3ccef727493272bd338ca87a3e186caaf5fe442118de1c561f7e07ac15a70e"
  "$REPO_UN|LICENSE|LICENSE|11544|-"
)

total=0
for row in "${MANIFEST[@]}"; do
    IFS='|' read -r _ _ _ size _ <<<"$row"
    total=$((total + size))
done
mbps=$(awk -v l="$MAX_OVERALL_LIMIT" 'BEGIN{gsub(/[Kk]/,"",l); printf "%.1f", l*1024*8/1000000}')

echo "======================================================================"
echo " Qwen4-35B-A3B Q8_0 (Strata q4_lite): ${#MANIFEST[@]} файлов, $((total / 1024 / 1024 / 1024)) GiB"
echo " Каталог: $TARGET_DIR"
echo " Лимит:   $MAX_OVERALL_LIMIT Б/с (~$mbps Мбит/с)"
echo " Канал:   $HF_HOST"
echo "======================================================================"

if [ "$DRY_RUN" = "1" ]; then
    for row in "${MANIFEST[@]}"; do
        IFS='|' read -r repo path dst size sha <<<"$row"
        printf '  %-52s %14s B  %s\n' "$dst" "$size" "${sha:0:12}"
    done
    exit 0
fi

command -v aria2c >/dev/null 2>&1 || { echo "Нужен aria2c (он задаёт общий лимит канала)."; exit 1; }

mkdir -p "$TARGET_DIR/pack/tokenizer"
SUMS_FILE="$TARGET_DIR/SHA256SUMS.local.txt"
: >"$SUMS_FILE"

download() {
    local repo="$1" path="$2" dst="$3" size="$4" sha="$5"
    local full="$TARGET_DIR/$dst"
    mkdir -p "$(dirname "$full")"

    if [ -f "$full" ] && [ "$(stat -c %s "$full")" = "$size" ] \
       && { [ "$sha" = "-" ] || [ "$(sha256sum "$full" | cut -d' ' -f1)" = "$sha" ]; }; then
        echo "[OK] Уже на месте: $dst"
    else
        local url="$HF_HOST/$repo/resolve/main/$path"
        local args=(--allow-overwrite=false --auto-file-renaming=false --continue=true
                    --max-concurrent-downloads=1 --split="$SPLIT" --max-connection-per-server="$SPLIT"
                    --min-split-size=64M --file-allocation=none --summary-interval=30
                    --max-overall-download-limit="$MAX_OVERALL_LIMIT")
        [ "$sha" != "-" ] && args+=(--checksum=sha-256="$sha")
        echo "[*] $dst ($((size / 1024 / 1024)) MiB)"
        local n=0
        while [ $n -lt 6 ]; do
            n=$((n + 1))
            if aria2c "${args[@]}" "$url" --dir "$(dirname "$full")" -o "$(basename "$full")"; then
                break
            fi
            [ $n -eq 6 ] && { echo "ОШИБКА: $dst не докачался за $n попыток"; exit 1; }
            echo "[!] Повтор $n/6 через 10 с..."; sleep 10
        done
    fi

    local actual got
    actual=$(stat -c %s "$full" 2>/dev/null || echo 0)
    [ "$actual" = "$size" ] || { echo "ОШИБКА: $dst размер $actual, ожидалось $size"; exit 1; }
    if [ "$sha" != "-" ]; then
        got=$(sha256sum "$full" | cut -d' ' -f1)
        [ "$got" = "$sha" ] || { echo "ОШИБКА: $dst SHA-256 $got != $sha"; exit 1; }
        echo "$sha  $dst" >>"$SUMS_FILE"
        echo "[OK] $dst = $actual B, sha256 ${got:0:12}..."
    else
        echo "[OK] $dst = $actual B (не-LFS, сверен по размеру)"
    fi
}

for row in "${MANIFEST[@]}"; do
    IFS='|' read -r repo path dst size sha <<<"$row"
    download "$repo" "$path" "$dst" "$size" "$sha"
done

# Профиль экспертов q4_lite: движок ждёт его по одному имени.
if [ ! -s "$TARGET_DIR/expert-profile.bin" ]; then
    cp "$TARGET_DIR/pack/expert-profile-neutral.bin" "$TARGET_DIR/expert-profile.bin"
    echo "[OK] expert-profile.bin <- pack/expert-profile-neutral.bin (нейтральный 40x256)"
fi

echo "======================================================================"
echo " Все файлы готовы: $(du -sh "$TARGET_DIR" | cut -f1) в $TARGET_DIR"
echo " Контрольные суммы: $SUMS_FILE ($(wc -l <"$SUMS_FILE") записей)"
echo "======================================================================"
