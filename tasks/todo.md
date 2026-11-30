# План: Пересборка Qwen3.8-Flash-Next на Strata (feat/avx1-flash-next-opt, SC117 Abliterated IQ3_S, Vision на CPU)

- [x] Обновить `Dockerfile.strata-v100`, `docker-compose.strata-v100.yml`, `.env.strata-v100.example`, `download_model_strata.sh` (порт `8087`, форк `andrei-tolstov/Strata-V100` `feat/avx1-flash-next-opt`, `BUILD_VISION=cpu`, `VISION=cpu`, `MODEL=IQ3_S`, `CONTEXT=200000`, `cpuset: 1-11`).
- [x] На `192.168.50.38` остановить `flash-next-llama-server`, удалить старые `.ninfer`-файлы и `logs/kv`, синхронизировать конфиги и скрипты.
- [x] Скачать `SC117/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-GGUF` (`IQ3_S` оба шарда + `mmproj-Qwen3.8-Flash-Next-BF16.gguf` + `strata/rt/`).
- [x] Собрать Docker-образ `strata-v100:cuda12.8-sm70-avx-vcpu` непосредственно на `192.168.50.38` (с `-DSTRATA_DUAL_ISA_GGML=OFF`, `engine-cuda12` симлинком и `STRATA_ALLOW_NO_AUTH=1`).
- [x] Запустить `flash-next-strata-llama-server` на порту `8087`, выставить `model_name: qwen3.8-flash-next`, `vision.max_tokens: 1024`, `vision.threads: 11` в `strata-iq3_s.json`, перевести `flash-next` в `llama-swap/config.yaml` (Вариант A).
- [x] Проверить `BUILD.json`, `/health`, `/v1/models`, текстовый запрос, мультимодальный Vision-запрос (0 VRAM на энкодер) и маршрутизацию через `llama-swap` (`:8090`).

## Review
- **Образ**: `strata-v100:cuda12.8-sm70-avx-vcpu` (`andrei-tolstov/Strata-V100` `feat/avx1-flash-next-opt`, `version: 0.1.45.14`, `archs: [70]`, `vision: "cpu"`, `isa_floor: "avx"`).
- **Ресурсы**: V100 `32008 / 32768 MiB` (11 967 экспертов, 22.71 GiB VRAM кэш, 0 MiB на Vision); RAM `91 / 125 GiB` (34 GiB свободно); диск `/` `198 GB` свободно.
- **Производительность (через `llama-swap :8090`, ночной лимит V100 100W)**:
  - Текст: **61.2 tok/s** (89.0% expert cache hit).
  - Vision на CPU (`320x160` PNG с красным квадратом и текстом `HELLO 42`): **4.13 с** суммарно, **66.6 tok/s** decode, точный ответ `Red square, HELLO 42`.
