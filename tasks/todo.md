# Задача: Отключение Vision у `flash-next`, Гибрид OCR + VLM в RAM (`vision-bridge`) и интеграция с `dsh`

- [x] Отключить Vision у `flash-next` локально и на `192.168.50.38`, обновить `llama-swap/config.yaml`, пересоздать `flash-next-llama-server`
- [x] Создать `vision-bridge/` (`Dockerfile`, `app.py`, `entrypoint.sh`, `download_vlm.sh`, `requirements.txt`) и добавить сервис в `docker-compose.yml`
- [x] Синхронизировать на `192.168.50.38`, скачать `Qwen2.5-VL-3B-Instruct` (Q4_K_M + mmproj-F16), собрать и запустить `vision-ocr-bridge`
- [x] Проверить `vision-ocr-bridge`: `/health`, тестовый скриншот (OCR + VLM + кэш), RAM и 0 VRAM
- [x] Установить и настроить `@goodandready/dsh-vision-bridge` в `/root/.dsh/profiles/web`, проверить `input: [text]` у `flash-next` в `cordis.patch.yml`, перезапустить `dsh-web.service`
- [x] Итоговая верификация и создание `walkthrough.md`

## Review / Результаты
- `flash-next-llama-server` (без Vision, `healthy`): `weights` `3.73 GiB` (`-0.84 GiB`), `workspace` `4815 MiB` (`-1069 MiB` от утренних `5884 MiB`), **`expert cache` `20681 MiB`** (`+2617 MiB` / `+2.56 GiB` от утренних `18064 MiB`).
- `vision-ocr-bridge` (`http://192.168.50.38:8095/v1`, `healthy`): `llama-server` CPU-only (`-march=ivybridge`, AVX1+F16C, без AVX2/BMI2) + `Qwen2.5-VL-3B-Instruct` (Q4_K_M + mmproj-f16) + `RapidOCR` (PP-OCRv4). Потребление: **`3.35 GiB` RAM**, **`0 MiB` VRAM**.
- Контрольный тест скриншота: холодный прогон (OCR + VLM) **`8.82 с`**, повторный (SHA-256 кэш) **`0.00 с`**.
- `dsh-web.service` (`active`, `http://192.168.50.38/`): установлен `@goodandready/dsh-vision-bridge@0.6.23`, подключён провайдер `vision-bridge` (`hybrid-ocr-vlm`), `flash-next` работает в режиме `input: [text]`.
