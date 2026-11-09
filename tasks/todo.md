# TODO: Пересборка образа движка ninfer-v100 из форка feat/e5-2650v2-avx-support под Qwen3.8-Flash-Next

- [x] Создание отдельного Dockerfile (`models/qwen3.8_flash_next/Dockerfile.ninfer-v100-avx`) под форк `andrei-tolstov/ninfer-v100` (ветка `feat/e5-2650v2-avx-support`) <!-- id: 0 -->
- [x] Конфигурация параметров сборки с `-DCMAKE_CUDA_ARCHITECTURES=70 -DNINFER_ENABLE_AVX2=OFF` для Xeon E5-2650 v2 и Tesla V100 <!-- id: 1 -->
- [x] Обновление конфигурации docker-compose и .env в `models/qwen3.8_flash_next` с использованием нового образа (`ninfer-v100:e5-2650v2-avx`) <!-- id: 2 -->
- [x] Сборка и упаковка образа `ninfer-v100:e5-2650v2-avx` на целевом сервере 192.168.50.38 <!-- id: 3 -->
- [x] Проверка бинарника движка внутри нового образа (`ninfer-serve --help`, проверка отсутствия SIGILL) <!-- id: 4 -->
- [x] Перезапуск контейнера `flash-next-llama-server` на сервере 192.168.50.38 вместо текущего образа <!-- id: 5 -->
- [x] Верификация инференса модели Qwen3.8-Flash-Next (прямой эндпоинт 8087 и через llama-swap 8090) <!-- id: 6 -->
- [x] Проверка сохранения сервисов `anyjev` и `vscode` в нетронутом состоянии <!-- id: 7 -->
- [x] Коммит изменений в git и синхронизация репозитория <!-- id: 8 -->

## Результаты тестирования и верификации

1. **Сборка образа движка из форка**:
   - Форк: `https://github.com/andrei-tolstov/ninfer-v100` (ветка `feat/e5-2650v2-avx-support`).
   - Флаги компиляции: `-DCMAKE_CUDA_ARCHITECTURES=70 -DNINFER_ENABLE_AVX2=OFF -DCMAKE_BUILD_TYPE=Release`.
   - Образ собран с тегом: `ninfer-v100:e5-2650v2-avx` (версия движка `1.7.2+3743d9c2`).
   - Отдельные Dockerfile:
     - `Dockerfile.ninfer-v100-avx` (полная многоэтапная сборка из git репозитория).
     - `Dockerfile.ninfer-v100-avx.local` (быстрая упаковка локально скомпилированного бинарника).

2. **Запуск и тестирование на сервере 192.168.50.38**:
   - Контейнер `flash-next-llama-server` пересоздан и успешно запущен с новым образом `ninfer-v100:e5-2650v2-avx`.
   - Логи старта подтверждают инициализацию Volta sm_70 и работу без AVX2 инструкций (SIGILL устранен):
     `2026-11-09 21:43:16.031 INFO build 1.7.2+3743d9c2`
     `2026-11-09 21:43:38.713 INFO engine ready | qwen3.8-flash-next | total 22.7s | weights 4.57 GiB`
   - Запрос на инференс через `llama-swap:8090` прошел успешно: `prompt 59 tok (13.9 tok/s), decode 20 tok (6.4 tok/s), mtp accepted 13/18 (72.2%)`.
   - Автоматический возврат на `coder390` через `llama-swap:8090` прошел штатно (20 tok/s).

3. **Сохранение статуса отключенных сервисов**:
   - `deepseek-anyjev` и `deepseek-vscode` сохранены в состоянии `Exited` (не трогались).
