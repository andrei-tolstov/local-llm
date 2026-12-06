# План: Strata-V100 v0.1.45.15 + Qwen4-35B-A3B Q8 вместо IQ3_S

- [x] Шаг 1: Остановить/удалить контейнеры `IQ3_S`, удалить файлы `IQ3_S` (сохранив `mmproj` для `flash-next-q8`) и запустить скачивание `Qwen4-35B-A3B Q8_0` (`58.5 GiB`) в `/opt/models/qwen4_35b_a3b`
- [x] Шаг 2: Влить `jmnargi/Strata-V100` `v0.1.45.15` в `andrei-tolstov/Strata-V100` (`feat/avx1-loop-adapter`, коммит `2c7d120`) и запушить
- [x] Шаг 3: Собрать оба образа `v0.1.45.15` (`strata-v100:cuda12.8-sm70-avx-vcpu` и `strata-v100:cuda12.8-sm70-avx-q4lite`) на `192.168.50.38`
- [x] Шаг 4: Добавить `models/qwen4_35b_a3b/` в репозиторий (с `./config:/repo-config`, `STRATA_ROUTE_TAIL_SKIP=0`, RAM-only кэш `48 GiB`, `STRATA_QFUSE=1`, `STRATA_HC_V100=1`, `--short-read 200000`) и сделать `qwen4-35b-q8` основной моделью в `llama-swap/config.yaml`, `docker-compose.yml`, `.env.example`
- [x] Шаг 5: Пересоздать `flash-next-q8*` и `qwen4-35b-q8`, перезапустить `deepseek-llama-swap`, прогнать smoke-тест `flash-next-q8-loop` на `v0.1.45.15` (пройден) и поставить автопереключение на `qwen4-35b-q8` после докачки весов
- [x] Шаг 6: Зафиксировать и запушить изменения в репозиторий `local-llm`

## Итог
- Оба образа Strata `v0.1.45.15` (`flash_next` + `q4_lite`) собраны и проверены (`strata --version` -> `0.1.45.15`).
- `flash-next-q8-loop` на `v0.1.45.15` прошёл smoke-тест через `llama-swap` (`draft_n_accepted: 18/23`, ответ `OK`) и временно обслуживает запросы до окончания загрузки весов Qwen4.
- После завершения `download_qwen4_q8.sh` фоновый скрипт `/tmp/qwen4_autoswitch.sh` автоматически переключит `llama-swap` на `qwen4-35b-q8` и прогонит smoke-тест.
