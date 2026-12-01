# Отчёт по пилотному тестированию и закреплению QuixiAI/nvdriver на 192.168.50.38

- [x] Шаг 0: Снять baseline-замеры на текущем стеке (`550.163.01` + `CUDA 12.8`)
- [x] Шаг 1: Установить Rust `1.100.0` (`x86_64-unknown-none`), склонировать `QuixiAI/nvdriver` в `/opt/nvdriver` и собрать `nvidia_rs.ko` под ядро `6.12.107+deb13-amd64`
- [x] Шаг 1.5: Скачать `580.178.04`, извлечь и установить `/lib/firmware/nvidia-rs/580.178.04/gv100.fw`
- [x] Шаг 2A: Обновить драйвер хоста с `550.163.01` до официального `580.178.04`
- [x] Шаг 2B: Обратимо переключиться на `nvidia_rs.ko`, настроить staged `/sys/module`, маску `nvidia-modprobe` и Docker CDI (`/var/run/cdi/nvidia.yaml`)
- [x] Шаг 3: Провести A/B-тест `Qwen3.8-Flash-Next` на `Strata-V100` (`CUDA 12.8`)
- [x] Шаг 4: Закрепить `nvidia_rs.ko` на постоянной основе (`modprobe`, `modules-load`, DKMS `nvdriver/0.1.0`, `initramfs`, `nvdriver-nodes.service`, пересоздать второй контейнер `flash-next-ud-q4-strata-llama-server` под CDI), задокументировать и запушить в git

## Сводка замеров (`Qwen3.8-Flash-Next` IQ3_S, контекст 200 000, `Strata-V100` CUDA 12.8)

| Сценарий / Конфигурация | Частоты SM / HBM2 | Prefill (~6350 tok) | Decode (fresh ~512 tok) | Decode (cached 256 tok) | Expert cache hit | Max GPU / HBM2 | Max Power | Xid / Ошибки |
|---|---|---:|---:|---:|---:|---:|---:|---|
| **Baseline** (`550.163.01`) | `1380 / 877 MHz` | `1784.4 – 1814.2 tok/s` | `86.4 tok/s` (холодн. `76.8`) | `83.9 tok/s` | `98.0–99.1%` | `48 °C / 46 °C` | `211.5 W` | `0` |
| **`nvdriver` Прогон A** (`v100_hbm_ndiv=0`) | `1290 / 877 MHz` | `1687.2 – 1710.9 tok/s` | `83.8 tok/s` (холодн. `77.4`) | `84.9 tok/s` | `98.0–99.0%` | `46 °C / 46 °C` | `225.5 W` | `0` |
| **`nvdriver` Прогон B** (`v100_hbm_ndiv=82`) | `1290 / 1107 MHz` | `1772.6 – 1833.4 tok/s` | **`90.8 – 93.0 tok/s`** | **`91.0 – 91.1 tok/s`** | `98.6–99.7%` | `48 °C / 48 °C` | `228.5 W` | `0` |
