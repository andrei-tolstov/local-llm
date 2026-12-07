# План: Починка batched prefill для Qwen4-35B-A3B (`q4_lite`)

- [x] Шаг 1: Полный аудит всех захардкоженных размеров Flash-Next в `src/prefill/`, `include/strata/prefill/` и `src/kernels/cuda/qsa_prompt_attn.cu`
- [x] Шаг 2: Параметризация `src/prefill/` под `kCompiledGeometry` (`fp16_expert.hpp`, `kernels.cu`, `prefill.cpp`, `moe_fused.cu`, `moe_fused_iq.cu`), сохраняя побитовую совместимость `flash_next`
- [x] Шаг 3: Инкрементальная сборка `q4_lite` на `192.168.50.38`
- [x] Шаг 4: Валидация на V100: `--short-read 0` на коротком (35 ток.), ~2.7K и ~15K needle-in-a-haystack промптах — **2 135 tok/s** (в 12× быстрее 179 tok/s), 100% точные ответы
- [x] Шаг 5: Коммит и пуш `5248d97` в `andrei-tolstov/Strata-V100`, пересборка `strata-v100:cuda12.8-sm70-avx-q4lite`, обновление `strata-qwen4-q8.json` (`--prefill auto:32768`, без `--short-read`), финальный live-тест через `llama-swap` (`3050 tok` за `1.44 с`, `2114.1 tok/s`, `NOVA-7319`) и пуш `local-llm`
