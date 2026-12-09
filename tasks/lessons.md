# Lessons & Patterns

## Docker Context & Remote Hosts
- **Управление глобальным контекстом Docker**: Не переключать и не изменять существующие docker-контексты (например, `remote-vm` с `192.168.50.25`) без явного указания пользователя.
- **Правило**: При необходимости выполнить команды на другом хосте (например, `192.168.50.38`), использовать прямое подключение через `ssh -i <key> root@<ip> "command..."`.

## Web Editors / Line Number Gutters
- **Схлопывание перевода строк в HTML**: Для элементов-контейнеров номеров строк (`div`), чье содержимое заполняется текстом с символами `\n` (`textContent = "1\n2\n..."`), свойство `white-space` по умолчанию равно `normal`. В этом режиме браузер схлопывает `\n` в пробелы и переносит числа по ширине блока (`1 2 3`, `4 5 6`...).
- **Правило**: Всегда указывать `white-space: pre;` (или `pre-line`), `flex-shrink: 0;`, `box-sizing: border-box;`, а также синхронизировать `line-height` и `padding-top` с основным полем ввода (`textarea`).
- **Скролл и UX**: Для контейнера номеров строк желательно пробрасывать событие `wheel` в основной редактор (`editor.scrollTop += e.deltaY`), а ширину колонки рассчитывать с запасом на разрядность общего количества строк (`digits * 8 + 24`).

## VS Code / code-server Workspace Files
- **EROFS на `.code-workspace`**: При открытии рабочей области VS Code автоматически пытается записать метаданные (workspace trust, состояние и настройки Workspace Settings) в сам файл `.code-workspace`. Если файл смонтирован из хоста как `:ro` или в системную директорию (`/etc/...`), это вызывает ошибку `EROFS: read-only file system`.
- **Правило**: Монтировать шаблон с хоста как шаблон, а на старте копировать его (`cp -u`) в домашнюю перезаписываемую директорию пользователя (`/home/coder/project.code-workspace`), принадлежащую пользователю контейнера (`1000:1000`).

## MCP 2.x & Docker Networks
- **DNS Rebinding Protection в MCP SDK 2.x**: В современных версиях `mcp` SDK (2.x) `streamable_http_app` по умолчанию включает валидацию заголовка `Host` (`TransportSecuritySettings`), пропуская только `localhost` и `127.0.0.1`. При обращении по имени сервиса в сети Docker (например, `Host: laya:8787`) сервер возвращает `421 Misdirected Request`.
- **Правило**: Для контейнеризированных MCP-серверов отключать проверку или настраивать `allowed_hosts`: `transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False)`.

## Ubuntu 22.04 Docker & Pip
- **Флаг `--break-system-packages`**: Отсутствует в базовом pip 22.0.2 дистрибутива Ubuntu 22.04 (PEP 668 появился в pip 23+). Передача флага приводит к ошибке `no such option: --break-system-packages`.
- **Правило**: Не передавать `--break-system-packages` на старых версиях pip до 23.0.

## Yandex Cloud GPU Quotas
- **Нулевая квота на GPU по умолчанию**: Создание ВМ с Tesla V100 (`gpu-standard-v2`) возвращает `ResourceExhausted: The limit on maximum number of GPU devices has exceeded` если квота `compute.instanceGpus.count` равна 0.
- **Правило**: Проверять квоты через `yc quota-manager quota-limit list --resource-type resource-manager.cloud --resource-id <cloud_id> --service compute`. Запрашивать увеличение через `yc quota-manager quota-request create --resource-type resource-manager.cloud --resource-id <cloud_id> --desired-limit quota-id=compute.instanceGpus.count,value=1` (базовые лимиты на 1 GPU одобряются автоматически).

## Llama.cpp / Llama-server CLI
- **Флаг Flash Attention**: В актуальных версиях `llama-server` аргумент `--flash-attn` принимает строковое значение (`--flash-attn on|off|auto`). Передача одиночного флага без значения приводит к захвату следующего аргумента (например, `-ctk`) как значения `--flash-attn` и ошибке парсера CLI.
- **Флаги памяти**: Флаги `--mlock`, `--no-mmap` в новых версиях сгруппированы в `--load-mode mlock|mmap|auto`. Кэширование промптов включено по умолчанию.
## Llama.cpp Dynamic Libraries & Runtime
- **LD_LIBRARY_PATH в контейнерах llama-server**: При сборке бинарников llama.cpp с динамической линковкой (компоненты `libllama-server-impl.so`, `libggml-cuda.so`, `libllama.so`, `libmtmd.so`) они располагаются рядом с бинарником (например, в `/app`). Динамический компоновщик Linux по умолчанию не проверяет `/app`.
- **Правило**: Всегда указывать `ENV LD_LIBRARY_PATH="/app:${LD_LIBRARY_PATH:-}"` в Dockerfile и пробрасывать `LD_LIBRARY_PATH=/app` в docker-compose.
- **Флаг `--slots` в llama-server**: Является переключателем отображения эндпоинта слотов (boolean flag), а не числовым параметром. Число слотов задается через `-np` / `--parallel <N>`.

## UFW & Cloud Node Isolation
- **Политика закрытого периметра хоста**: При требовании полной изоляции портов кроме SSH на Debian 12 настраивается `ufw default deny incoming`, `ufw default allow outgoing`, `ufw allow 22/tcp comment "SSH access only"`, `ufw --force enable`. Доступ к сервисам инференса (порт 8082) пробрасывается исключительно через клиентский SSH-туннель.

## Huananzhi X79 & Fan Control
- **Разъемы SFAN vs CPU_FAN**: На материнских платах Huananzhi X79 разъемы `SFAN` (SYS_FAN) часто не имеют рабочего ШИМ от мультиконтроллера Nuvoton NCT6779D (или 4-й контакт не разведен / прижат к земле). Серверный 4-pin вентилятор в таком разъеме останавливается или работает неуправляемо.
- **Правило**: Использовать для регулируемых вентиляторов разъем `CPU_FAN` (канал `pwm2`), где ШИМ полноценно поддерживается. Для управления программно переводить канал в ручной режим (`echo 1 > pwm2_enable`), писать значение 0-255 в `pwm2` и организовывать демоны с контролем как GPU, так и CPU.
- **Инвертированная логика серверных вентиляторов**: Промышленные и серверные вентиляторы (Delta/San Ace) нередко используют fail-safe инверсию ШИМ: 255 = минимальные тихие обороты, а 0 = 100% максимальный обдув. Кривую в скрипте необходимо выстраивать в обратном направлении (меньше значение ШИМ при росте температуры).
- **Реальный порог тротлинга Tesla V100 PCIe = 82–83 °C, а не 87 °C**: В `nvidia-smi -q -d TEMPERATURE` указано `GPU Slowdown Temp: 87 C`, но драйвер включает `SW Thermal Slowdown` уже при 82 °C (`GPU Max Operating Temp: 83 C`). Под нагрузкой частоты падают с 1380 до 700–900 МГц, а потребление обваливается со 170 Вт до 75 Вт. **Правило**: красная линия кривой охлаждения — 82 °C, рабочий потолок с запасом 74–78 °C; ориентироваться на строку `Clocks Event Reasons` (`sw_thermal_slowdown`), а не на `Slowdown Temp`.
- **HBM2 греется синхронно с ядром**: `temperature.memory` отстаёт от ядра на 2–3 °C и тоже упирается в предел (85 °C). **Правило**: в регуляторе брать `max(gpu_temp, mem_temp + headroom)`, иначе вентилятор недоохлаждает память.
- **Тепловая инерция пассивной V100**: стационар после смены ШИМ наступает через 3–5 минут. **Правило**: замер только по окну ≥60 с с критерием «наклон < 0.2 °C/мин и разброс ≤ 1 °C»; окно 20 с даёт ложное «стационарно».
- **Опасность `os.killpg(os.getpgid(proc.pid), SIGTERM)` в тестовом стенде**: `Popen(shell=True)` без `preexec_fn=os.setsid` наследует группу процессов самого стенда, и остановка нагрузки убивает сам стенд — `finally` не выполняется, ШИМ остаётся в тестовом (тихом) положении, сервис охлаждения не перезапущен, карта уходит в троттлинг. **Правило**: всегда `preexec_fn=os.setsid` + `SIGTERM`→ожидание→`SIGKILL` по своей группе.
- **Финал любого теста обязан быть проверяемым**: после прогона явно `set_pwm(безопасный)`, `systemctl restart v100-fancontrol` и контроль `systemctl is-active` + `cat /sys/class/hwmon/hwmonN/pwm*`.
- **Таймеры `nvidia-power-{night,day}.timer` ломают тепловые тесты** (23:00 → `−pl 100 −lgc 495`). **Правило**: на время прогона `systemctl pause`, после — `systemctl resume`.
- **Предел тепла V100 под HGEMM ≈ 170 Вт, лимит 250 Вт не задействован**: `gemm_bench 4096` даёт 92 TFLOPS при 168–170 Вт. При конкуренции с живым инференсом мощность проваливается в 110–130 Вт. **Правило**: для воспроизводимого «самого горячего» режима запускать два процесса нагрузки (4096 + 2048) и сверять фактические ватты в логе ступени.

## OmniRoute & OpenAI-Compatible Connections
- **Ошибка "No base URL configured for OpenAI compatible provider"**: В шлюзе OmniRoute при проверке состояния подключения (`CredentialHealth` / `/api/providers/test`) базовый URL извлекается не только из таблицы узла `provider_nodes.base_url`, но и проверяется непосредственно внутри JSON-поля `provider_connections.provider_specific_data` по ключу `baseUrl`.
- **Правило**: При программном создании или настройке соединений `openai-compatible` обязательно прописывать в `provider_specific_data` валидный JSON: `{"baseUrl": "http://<host>:<port>/v1", "autoSync": true, "autoFetchModels": true}`.
- **Согласование размера контекста (128K vs 256K) между llama.cpp, OmniRoute и DSH**:
  `llama-server` возвращает контекст модели в проприетарном поле `meta: { n_ctx: 262144 }`. OmniRoute при импорте моделей из `/v1/models` ищет поля стандарта OpenAI (`context_length`, `max_input_tokens`, `inputTokenLimit`). Не найдя их, OmniRoute сохраняет модель в `syncedAvailableModels` без лимита и при выдаче каталога `/v1/models` клиентам применяет дефолтный fallback `128000` (128K). DSH при синхронизации провайдера фиксирует это значение в `cordis.patch.yml` (`contextWindow: 128000`), и счётчик токенов в UI отображает `~... / 128K`.
- **Правило**: Для локальных моделей с большим контекстом (например, Bonsai 2 с 256K):
  1. В `syncedAvailableModels` OmniRoute сохранять `inputTokenLimit` и `contextWindow`.
  2. Добавлять запись в `model_context_overrides` со статусом `source = 'manual'`, чтобы защитить значение от автоматического сброса.
  3. В профиле DSH (`cordis.patch.yml`) под соответствующим провайдером (`omniroute` или `self`) явно указывать `contextWindow: 262144`.

## DeepSeek Harness (DSH) Web Auth & Multimodality
- **Сброс сессий и бесконечный "Reconnecting." после перезапуска DSH**:
  В пакете `@deepseek-ai/dsh-client-connection` аутентификация в веб-интерфейсе привязана к одноразовому `launchToken`, который генерируется заново в оперативной памяти (`PROCESS_LAUNCH_TOKENS`) при каждом перезапуске Node-процесса. Старые куки браузера `dsh-auth-...` становятся недействительными (возвращают `401 Unauthorized` на `/api` и WebSocket). Если вкладка была открыта, клиент входит в цикл бесконечного переподключения.
- **Правило**: После любого перезапуска контейнера `deepseek-harness` для возобновления работы необходимо открыть URL с новым токеном (`http://<ip>:3080/?token=<launchToken>`), который устанавливает актуальную сессионную куку.
- **Ошибка HTTP 405 в плагине dsh-better-sidebar (зависимость webRuntime)**:
  Плагин `dsh-better-sidebar` декларирует `inject: ['webServer', 'sessions', 'webRuntime', 'tools']` и в `fence` обращается к `ctx.webRuntime.trustedHosts`. В стандартной сборке DSH сервис `webRuntime` не зарегистрирован в Cordis (список `trustedHosts` хранится в сервисе `connection` пакета `@deepseek-ai/dsh-client-connection`). Из-за этого Cordis оставляет бэкенд плагина в состоянии `pending (waiting for service: webRuntime)`, и маршруты `/sidebar/api` не регистрируются на веб-сервере. При этом фронтенд-модуль плагина загружается в браузер и шлет запросы `POST /sidebar/api/fs.tree` и `POST /sidebar/api/git.status`. Запросы проваливаются в SPA-fallback статического сервера, который отклоняет все `POST`-запросы ошибкой `HTTP 405 Method Not Allowed` (в интерфейсе отображается красным `HTTP 405` под файлами и `Failed to load` в Git).
- **Правило**:
  Для корректной работы `dsh-better-sidebar` регистрировать в `@deepseek-ai/dsh-client-connection` сервис `webRuntime`:
  ```javascript
  var WebRuntimeService = class extends Service {
      connection;
      constructor(ctx, connection) {
          super(ctx, "webRuntime");
          this.connection = connection;
      }
      get trustedHosts() {
          return this.connection.trustedHosts;
      }
  };
  new WebRuntimeService(ctx, connection);
  ```
  Это удовлетворяет инъекцию Cordis, активирует все эндпоинты `/sidebar/*` и корректно передает доверенные хосты в `isTrustedApiRequest`. Дополнительно в коде плагина делать fallback: `ctx.webRuntime?.trustedHosts ?? ctx.connection?.trustedHosts ?? []`.
- **Поддержка изображений (Vision) в сторонних провайдерах DSH**:
  В `@deepseek-ai/dsh-llm-pi-ai` для пользовательских провайдеров (`omniroute`, `self`, openai-compatible) по умолчанию выставлено `DEFAULT_INPUT = ["text"]`. Если в `cordis.patch.yml` секция модели не содержит явного списка `input`, DSH устанавливает `model.inputModalities = ["text"]`. При попытке отправить картинку `dsh-api-session-controller` выбрасывает исключение `MODEL_DOES_NOT_SUPPORT_IMAGES`.
- **Правило**: Для любой мультимодальной модели в `cordis.patch.yml` обязательно явно декларировать:
  ```yaml
  input:
    - text
    - image
  ```
  А в OmniRoute — удостовериться, что в `/v1/models` присутствуют `"capabilities": { "vision": true }` и `"input_modalities": ["text", "image"]`.

- **Zero-Auth патч для DSH**:
  Для полного устранения требований токенов авторизации в локальной сети:
  1. В `BrowserAuth` (`dsh-client-connection`) методы `authorizeIndex` и `isAuthenticated` возвращают `true`, а `authenticatedUrl` возвращает базовый URL без query-токена.
  2. В `docker-compose.yml` патч монтируется поверх `/usr/local/lib/node_modules/@deepseek-ai/dsh/node_modules/@deepseek-ai/dsh-client-connection/lib/index.js:ro`.
  3. В healthcheck контейнера проверка статуса должна принимать `200` (так как корень теперь сразу возвращает `200 OK`).
  4. Для корректной работы плагина `@deepseek-ai/dsh-hmr` Chokidar требует права на чтение всех файлов в директории профиля; любые файлы root вызывают EACCES и вечную блокировку.

- **Chokidar, EACCES и блокировка Cordis loader.await() при активном HMR**:
  Плагин `@deepseek-ai/dsh-hmr` использует `chokidar` для наблюдения за изменениями `cordis.patch.yml` и `package.json` в домашней директории профиля (`/home/node/.dsh/profiles/web`). Если в этой директории оказываются файлы, недоступные пользователю `node` (например, файлы бэкапа `*.bak`, созданные пользователем `root` с правами `0600`), `chokidar` при сканировании каталога выбрасывает ошибку `EACCES: permission denied`. В `dsh-hmr` это приводит к реджекту промиса готовности вотчера и зависанию HMR-сервиса в состоянии `fiber.state = 1 (LOADING)` с вечной инерцией `fiber.inertia`. Из-за этого `loader.await()` никогда не завершается, `appReady.commit()` не вызывается, а маршрут WebSocket `/api/remote.mux` не регистрируется в веб-сервере (приводя к ошибкам `socket hang up` / `curl: (52) Empty reply from server` и бесконечному `Reconnecting.` в UI с сообщением `No sessions yet`).
- **Правило**:
  1. В `workspace-init` (`docker-compose.yml`) всегда обеспечивать автоматическую смену владельца для всех томов: `chown -R 1000:1000 /dsh`.
  2. Не создавать внутри смонтированных томов файлы от пользователя `root` с правами `0600`. Бэкапы всегда сохранять вне каталогов томов (например, в `/root/backup_...`).
  3. Для быстрой диагностики: проверить `find /var/lib/docker/volumes/deepseek_dsh_home/_data -user root` и тест WebSocket через `curl -i -N -H 'Connection: Upgrade' -H 'Upgrade: websocket' -H 'Sec-WebSocket-Key: ...' -H 'Sec-WebSocket-Version: 13' http://127.0.0.1:3080/api/remote.mux`.
  4. Для диагностики состояния загрузки плагинов и промисов `loader.await()` использовать инспекцию fiber через Node CDP WebSocket (порт 9229 через `kill -SIGUSR1 <pid>`).

- **OmniRoute SSE Stream Readiness таймаут при длинном контексте (PI_AI_ERROR)**:
  В шлюзе OmniRoute по умолчанию действует жесткий таймаут ожидания первого полезного (не-ping) SSE события: `STREAM_READINESS_MAX_TIMEOUT_MS = 180000` (180 секунд = 3 минуты) и `STREAM_READINESS_TIMEOUT_MS = 80000` (80 секунд). При работе с моделями большого контекста (например, Bonsai 2 с контекстом до 262K токенов) на локальных GPU (Tesla V100), если промпт содержит большой объем истории диалога (например, ~100K токенов), фаза prompt processing (prefill) занимает более 3 минут (~190–220 с). На 180-й секунде OmniRoute принудительно обрывает апстрим-соединение с ошибкой `Stream produced no non-ping SSE event within 180000ms (max=180000ms)`, отменяя задачу в `llama-server`. В DSH это отображается как ошибка шага `PI_AI_ERROR`. Так как prefill не завершается, KV-кэш не сохраняется, и при каждом повторе задача снова начинает пересчитываться с нуля и сбрасывается.
- **Правило**:
  1. Для инсталляций с локальными моделями или длинным контекстом всегда переопределять в окружении OmniRoute (`docker-compose.yml` и `.env`):
     ```env
     REQUEST_TIMEOUT_MS=1200000
     FETCH_TIMEOUT_MS=1200000
     STREAM_IDLE_TIMEOUT_MS=1200000
     STREAM_ACTIVE_TIMEOUT_MS=1800000
     STREAM_READINESS_TIMEOUT_MS=1200000
     STREAM_READINESS_MAX_TIMEOUT_MS=1200000
     ```
  2. В `llama-server` для ускорения prefill на картах уровня Tesla V100 увеличивать микробатч `--ubatch` (например, `-b 4096 -ub 1024` вместо дефолтных `512`), что ускоряет обработку длинных входных промптов на 30–50% без риска переполнения VRAM.

## Windows PowerShell to Linux File Transfer & CRLF
- **CRLF (`\r\n`) в скриптах bash и systemd unit**: При передаче файлов из Windows PowerShell через `Get-Content ... -Raw | ssh ... "cat > ..."` файлы сохраняются с символами возврата каретки Windows (`\r`). Это приводит к ошибке bash `$'\r': command not found` и завершению скрипта со статусом `127`.
- **Правило**: При передаче shell-скриптов и systemd-юнитов из Windows всегда выполнять нормализацию переводов строк на стороне Linux: `sed -i 's/\r$//' <file>` или удалять `\r` перед записью.

## DSH 0.2.x Plugin Compatibility (Cordis settingsScope & ctx.settings.register)
- **Несовместимость API настроек в плагинах, созданных для DSH 0.1.x**:
  1. В бэкенде: в DSH 0.2.x сервис `settings` представлен классом `SettingsForms` без метода `.register()`. Вызов `ctx.settings.register(...)` выбрасывает `TypeError: ctx.settings.register is not a function`.
  2. Во фронтенде: в веб-клиенте сервис `settingsScope` был удален/объединен. Если плагин объявляет `inject: [..., "settingsScope"]`, клиентский Cordis блокирует активацию плагина с ошибкой `web boot: 1 entry did not activate ... pending (waiting for service: settingsScope)`.
  3. В пространстве имен настроек UI (`SettingsForms.describe()`): DSH 0.2.x фильтрует все схемы через `volatileForm(schema)`. Если в схеме плагина (`Config`) ни корневой объект, ни его поля не имеют метаданных `meta.volatile: true`, `volatileForm(schema)` возвращает `undefined` и запись плагина полностью исключается из списка `namespaces` дескриптора настроек. В веб-клиенте это приводит к ошибке: `The Messenger Host plugin has not registered its settings namespace`.
- **Правило**:
  1. Для плагинов DSH 0.1.x в бэкенде проверять `typeof ctx.settings?.register === 'function'`, при отсутствии использовать `readConfig` с разыменованием `Volatile` ссылок.
  2. В `client.js` удалять `"settingsScope"` из массива `inject` и использовать прямую область видимости настроек (`createDirectSettingsScope(api)`).
  3. Добавлять `Config.meta = { ...Config.meta, volatile: true };` к корневой схеме `Config` плагина, чтобы `SettingsForms` регистрировал его namespace, и вызывать `ctx.settings.configure({ auto: false })`, если плагин рендерит собственный интерфейс в настройках.

## Context Compaction & Pressure Budget в DSH 0.2.x
- **Ложное раннее срабатывание сжатия контекста (~22-27% вместо 80%)**:
  Алгоритм расчета порога сжатия `resolveCompactSpec` в `@deepseek-ai/dsh-compaction-basic` вычисляет:
  `messageBudgetTokens = contextWindow - reservedCompletionTokens`
  `pressureBudgetTokens = messageBudgetTokens - policy.headroomTokens`
  `thresholdTokens = min(contextWindow * policy.thresholdRatio, pressureBudgetTokens)`
  В коде пакета `headroomTokens` по умолчанию зашит на уровне `65536`. При дефолтном `maxTokens: 65536` моделей из окна 180 000 токенов суммарно вычитается `131 072` токена. В результате `pressureBudgetTokens` составляет всего `48 928` токенов (27.18%), и сжатие срабатывает задолго до заполнения контекста.
- **Изоляция пресетов (@deepseek-ai/dsh-web-app)**:
  В веб-сборке DSH хостовый `compaction-basic` отключен (`disabled: true`), а рабочий движок монтируется внутри поддерева каждого пресета (`preset-cordis`, `preset-standard`) через `new PresetTree(scope).update(plugins)`. Из-за отсутствия явного блока `config` у `compaction-basic` внутри пресетов он всегда инициализируется с дефолтными значениями `{}`.
- **Правило**:
  1. Для моделей с контекстом 180K выставлять реалистичный `maxTokens: 8192` в `cordis.patch.yml`.
  2. Патчить `@deepseek-ai/dsh-compaction-basic` (`dsh-patches/compaction-basic-index.js`), заменяя дефолт `headroomTokens` с 65536 на 8192 и добавляя поддержку переменных окружения `DSH_COMPACTION_HEADROOM_TOKENS` (8192), `DSH_COMPACTION_THRESHOLD_RATIO` (0.8) и `DSH_COMPACTION_RETAIN_RATIO` (0.15).
  3. Пробрасывать патч через volume в `docker-compose.yml` аналогично другим патчам DSH:
     `- ./dsh-patches/compaction-basic-index.js:/usr/local/lib/node_modules/@deepseek-ai/dsh/node_modules/@deepseek-ai/dsh-compaction-basic/lib/index.js:ro`.
  4. Это обеспечивает честный порог сжатия `thresholdTokens = 144000` (ровно 80.00% от 180K) для всех пресетов без необходимости дублирования списков плагинов пресетов.
- **Взаимодействие высокого maxTokens (32K) и thresholdRatio (0.95)**:
  Если для модели с окном 180K токенов установлен лимит вывода `maxTokens: 32768`, алгоритм `resolveCompactSpec` физически не может допустить накопление промпта до 95% ($180\,000 \times 0.95 = 171\,000$ токенов), так как сумма промпта и зарезервированного ответа $171\,000 + 32\,768 = 203\,768$ токенов вызовет краш `CONTEXT_WINDOW_EXCEEDED` в бэкенде инференса (`llama-server`).
  Алгоритм безопасности DSH берет `thresholdTokens = Math.min(contextWindow * thresholdRatio, pressureBudgetTokens)`.
  При `headroomTokens: 4096` реальный порог сжатия автоматически отсекается значением `pressureBudgetTokens = (180000 - 32768) - 4096 = 143136` токенов (~79.52%).

## Multi-GPU Setups (Tesla + GeForce), nvidia-smi Targeting & Docker Device Isolation
- **Смещение индексов GPU и падение `nvidia-smi` без `-i`**:
  При установке дополнительного GPU (например, GeForce GTX 1060 рядом с серверной Tesla V100) новый адаптер в верхнем PCIe-слоте становится `GPU 0`, а Tesla V100 смещается на `GPU 1`.
  Команды `nvidia-smi -pl <Watts>` и `nvidia-smi -lgc <Clocks>` без явного флага `-i <UUID/Index>` применяются по очереди ко всем GPU. Потребительский адаптер не поддерживает серверные лимиты (например, 200W при диапазоне GTX 1060 60–140W) или не поддерживает `lock-gpu-clocks` (`-lgc`). Утилита `nvidia-smi` завершается с ошибкой `exit code 2`, и в скриптах с `set -e` выполнение немедленно прерывается — настройки до Tesla V100 не применяются вовсе, а systemd-юниты переходят в `failed`.
- **Сбой CUDA Forward Compatibility в Docker при `count: all`**:
  Если в `docker-compose.yml` указано `count: all` (или `count: -1`), Docker пробрасывает все видеокарты. Библиотека прямой совместимости CUDA (`cuda-compat`) внутри контейнера `llama-server` пытается инициализироваться на GPU 0 (GeForce Pascal) и аварийно завершается: `failed to initialize CUDA: forward compatibility was attempted on non supported HW`, после чего `llama-server` сбрасывает слои на CPU (`warning: no usable GPU found`).
- **Правило**:
  1. **Явный таргетинг по UUID**: В скриптах управления питанием и частотами (`nvidia-power-scheduler.sh`) находить целевые карты по имени или UUID (`nvidia-smi --query-gpu=uuid,name ...`) и выполнять команды строго с ключом `-i "$gpu"`.
  2. **Изоляция GPU в Docker**: В `docker-compose.yml` сервисов инференса не использовать `count: all` — всегда явно указывать `device_ids: ['GPU-733ae7cc-c1bf-3352-42d5-ba2762470325']`.
  3. **Таргетинг датчиков в Fan Control**: В скриптах управления охлаждением (`v100-fancontrol.py`) запрашивать температуру конкретно для Tesla V100 (`--query-gpu=name,temperature.gpu`), чтобы нагрев или простой второго GPU не влиял на кривую ШИМ серверного охлаждения.

## Compaction Failure на моделях с мышлением (Qwen/DeepSeek): "Compaction could not produce a useful summary"
- **Симптом**: В UI при ручном (`/compact`) или автоматическом сжатии появляется ошибка `compact · Compaction could not produce a useful summary. The attempt is recorded in the session log.`
- **Первопричина**:
  1. **Лимит maxTokens суммирования**: В DSH 0.2.x движок `compaction-basic` внутри веб-пресетов инициализируется с `{}`. В коде пакета `maxTokens` суммирования брался как `config.maxTokens ?? headroomTokens` (4096 токенов).
  2. **Thinking Mode в Jinja**: Модели класса Qwen 3.8 / DeepSeek при работе через `llama-server --jinja` по умолчанию запускают этап рассуждений (`<think>`).
  3. **Сжигание бюджета токенов на `<think>`**: При суммировании длинного контекста (50K+ токенов) цепочка рассуждений съедает все 4096 токенов до того, как модель завершает генерацию требуемых Markdown-секций. Инференс завершается со статусом `finish_reason: length`.
  4. **Fail-Closed логика DSH**: В `finishError` DSH статус `finish.kind === "max-tokens"` считается фатальной ошибкой: `summarization truncated at the token cap (incomplete checkpoint)`. DSH бракует чекпоинт и фиксирует ошибку в логе сессии.
  5. **Отсутствие метаданных compat**: Библиотека `@earendil-works/pi-ai` отправляет `chat_template_kwargs: { enable_thinking: false }` только при наличии у модели `compat: { thinkingFormat: "qwen-chat-template" }` и `reasoningEfforts`. Без этой конфигурации текстовые инструкции в промпте ("Do NOT think") моделью в Jinja игнорируются.
- **Правило**:
  1. В `cordis.patch.yml` для всех моделей с рассуждениями явно декларировать:
     ```yaml
     reasoningEfforts:
       off: null
       low: low
       medium: medium
       high: high
       xhigh: xhigh
     compat:
       thinkingFormat: qwen-chat-template
       supportsReasoningEffort: true
     ```
  2. В патче `@deepseek-ai/dsh-compaction-basic` (`dsh-patches/compaction-basic-index.js`):
     - Наследовать корневую конфигурацию `cordis.patch.yml` (`rootCompactionConfig`) для экземпляров движка, создаваемых внутри поддеревьев пресетов DSH с `{}`.
     - Использовать `maxTokens` из конфига или откатываться к `headroomTokens` (без необходимости отдельных переменных окружения).
     - Выводить `reasoningEffort` в `compaction-basic` конфиг и передавать `config.reasoningEffort ?? "off"` в `summarizeWithLlm`.
  3. В `cordis.patch.yml` в блоке `compaction-basic` явно задавать:
     ```yaml
     headroomTokens: 32768
     thresholdRatio: 0.95
     retainRatio: 0.15
     maxTokens: 32768
     reasoningEffort: "off"
     ```

## Hermes Agent Docker Deployment & OmniRoute Routing
- **Порты OmniRoute внутри Docker-сети (`20128` vs `20129`)**:
  В шлюзе OmniRoute (на базе Next.js standalone) основной процесс веб-сервера и все эндпоинты OpenAI-совместимого API (`/v1/chat/completions`, `/v1/models`) слушают на порту `PORT` (20128). Порт `20129` (`API_PORT`) используется как внутренний локальный воркер сжатия/петли (`127.0.0.1:20129`) и не принимает внешние соединения из сети Docker.
  - **Правило**: При настройке контейнеров-клиентов (DSH, Hermes Agent) в Docker-сети `deepseek-net` всегда указывать `baseURL: http://omniroute:20128/v1`.
- **Привязка адресов API Server в Hermes Agent (`API_SERVER_HOST`)**:
  Встроенный сервер API шлюза Hermes (`gateway run`) по умолчанию привязывается только к loopback (`127.0.0.1:8642`). При пробросе портов Docker пакеты с хоста приходят на интерфейс контейнера `eth0` и отклоняются.
  - **Правило**: В `docker-compose.yml` всегда явно задавать `API_SERVER_HOST=0.0.0.0`.
- **Политика безопасности веб-дашборда Hermes (Auth Gate на `0.0.0.0`)**:
  В официальном образе `nousresearch/hermes-agent` привязка дашборда к `0.0.0.0:9119` без настроенного провайдера аутентификации принудительно блокируется механизмом безопасности (защита от неавторизованного доступа).
  - **Правило**: Для активации дашборда в контейнере обязательно передавать базовые учетные данные:
    `HERMES_DASHBOARD_BASIC_AUTH_USERNAME=admin` и `HERMES_DASHBOARD_BASIC_AUTH_PASSWORD=...`.
- **Права доступа к тому данных `/opt/data` и совместное использование с VS Code (EACCES)**:
  В официальном образе `nousresearch/hermes-agent` процесс по умолчанию запускается под пользователем `uid=10000(hermes) gid=10000(hermes)`. При совместном монтировании тома в `code-server` (`deepseek-vscode`), работающий под пользователем `coder` (`uid=1000`), попытка редактирования файлов (например, `SOUL.md`) завершается ошибкой `EACCES: permission denied`.
  - **Правило**: Передавать в сервис `hermes-agent` переменные окружения `HERMES_UID=1000` и `HERMES_GID=1000`, а в `workspace-init` обеспечивать `chown -R 1000:1000 /hermes`. При запуске s6-overlay автоматически переназначает пользователя `hermes` внутри контейнера на UID `1000:1000`, устраняя конфликт прав с редактором VS Code и хостом.
- **Конфликт Telegram Bot API (`getUpdates Conflict`) при переносе токена**:
  Если старый контейнер (DSH) не был явно остановлен командой `docker stop`, он продолжает удерживать длинный опрос `getUpdates`. Новый сервис (`hermes-agent`) при запуске завершается ошибкой `Conflict: terminated by other getUpdates request; make sure that only one bot instance is running`.
  - **Правило**: При миграции бота перед запуском нового агента всегда явно останавливать предыдущий контейнер (`docker stop deepseek-harness`).
- **Сломанные ссылки `depends_on` в docker-compose при комментировании сервисов**:
  При комментировании описания сервиса (например, `deepseek-harness`) в `docker-compose.yml`, любые другие сервисы (например, `backup`), имеющие его в списке `depends_on`, блокируют выполнение любых команд compose ошибкой `service "backup" depends on undefined service "deepseek-harness"`.
  - **Правило**: При временном отключении сервиса синхронно комментировать ссылки на него в блоках `depends_on` зависимых контейнеров.

## Hermes Jev Skills & Local Laya System 1 Integration
- **Строгая валидация HTTP Loopback в Jev (`_custom_typesafe_endpoint`)**:
  В модуле `jevkit/client.py` метод `_custom_typesafe_endpoint` проверяет безопасность URL: для схемы `http://` разрешены только числовые loopback-адреса (`127.0.0.1`, `::1`). В среде Docker контейнеры обращаются к соседним сервисам по именам хостов сети (`http://laya:8080`), что вызывает исключение `JevError("invalid_endpoint")`.
  - **Правило**: В `_custom_typesafe_endpoint` расширять список разрешенных хостов: `parsed.hostname in ("127.0.0.1", "::1", "localhost", "laya", "deepseek-laya")`.
- **Согласование каталога моделей с Laya C++ Engine (`TYPESAFE_MODEL`)**:
  По умолчанию клиент Jev отправляет идентификатор модели `jev-latest`. Движок Laya при получении неизвестного имени пытается сопоставить его с языковыми семействами и возвращает `HTTP 400 Bad Request: no GGUF catalogued for family 'english'`. Для работы с загруженной моделью Laya System 1 требуется передавать `laya-multilingual`.
## Laya Decision Distillation & ModernBERT Decision Heads
- **Строгая схема валидации датасета в `laya-evals` и `laya-train`**:
  В Laya Dataset (`laya.evals.Dataset` и `laya.train.items_from_rows`) каждая строка обучающего JSONL обязана содержать ключи `state`, `questions` и `expected` (или `gold`). Поле `expected` должно быть объектом `{ <question_id>: <target_value> }`, где для вопросов типа `choice` передается строковый ключ выбранного варианта из `criteria`, для `noul` — boolean `true`/`false`, а для `score` — числовой уровень рубрики или ключ.
  - **Правило**: При генерации обучающих данных всегда валидировать сформированные файлы через `/root/.unsloth/studio/unsloth_studio/bin/laya-evals validate <file.jsonl>` и делать тестовый батч-прогон через `laya-train --dry-run`.
- **Консольный вывод Unicode на Windows в скриптах Python**:
  При печати русскоязычных сообщений в стандартный вывод Windows PowerShell кодировка по умолчанию может быть `cp1252` или `cp866`, что вызывает `UnicodeEncodeError: 'charmap' codec can't encode characters`.
  - **Правило**: В скриптах CLI всегда добавлять явную реконфигурацию потоков:
    ```python
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ```

## Hermes Gateway Platform Breakers & Port Conflicts
- **Фатальный статус платформ в Hermes Gateway (`api_server_port_in_use`)**:
  Если платформа в Hermes Gateway при старте натыкается на конфликт порта (например, старый Docker-контейнер занимает 8642), шлюз переводит платформу в состояние `fatal` и сохраняет его в `gateway_state.json`. Этот предохранитель (circuit breaker) не сбрасывается автоматически простым рестартом, чтобы предотвратить бесконечные утечки дескрипторов.
  - **Правило**: После освобождения порта остановить шлюз (`systemctl --user stop hermes-gateway`), сбросить состояние (`rm -f /root/.hermes/gateway_state.json`) или возобновить платформу командой `/platform resume <name>`, затем запустить сервис заново.

## Windows PowerShell Quote Interpolation in SSH
- **Парсинг скобок и кавычек в PowerShell при вызове SSH**:
  При передаче встроенных скриптов через `ssh ... "cat << 'EOF' ... (Text) ... EOF"` в PowerShell строки со скобками внутри двойных кавычек интерпретируются PowerShell как вызов субкоманды/cmdlet (например, `The term 'DeepSeek' is not recognized`).
  - **Правило**: Использовать `scp` для передачи структурированных конфигурационных файлов или экранировать кавычки через Here-String / Base64.

## Qwen Jinja Chat Template & Multi-Step Tool Loops ("No user query found in messages")
- **Исключение Jinja в llama-server при агентных и tool-вызовах**:
  В нативном `tokenizer.chat_template` моделей Qwen (Qwen 2.5 / Qwen 3.8 / HauhauCS) встроена строгая проверка наличия не-tool пользовательского сообщения:
  ```jinja
  {%- if ns.multi_step_tool %}
      {{- raise_exception('No user query found in messages.') }}
  {%- endif %}
  ```
  В агентных сценариях (Hermes Agent, DeepSeek Harness, Roo, Cline, OmniRoute), когда после вызова инструмента возвращаются сообщения с ролью `tool`, либо при фоновых задачах / сжатии контекста, в списке сообщений может отсутствовать завершающий или предшествующий пользовательский запрос. Встроенный Jinja-движок `llama-server` выбрасывает исключение `Error: Jinja Exception: No user query found in messages.`, сервер возвращает `HTTP 500 server_error`, а шлюзы (OmniRoute) фиксируют сбой учетной записи/модели (`Preserving last upstream error after credential exhaustion`). Дополнительно `{{- raise_exception('System message must be at the beginning.') }}` блокирует запросы со вставками системных инструкций в середину контекста.
- **Правило**:
  1. Извлекать или переопределять шаблон модели в файл `chat_template.jinja`.
  2. Удалять жесткую проверку `{%- if ns.multi_step_tool %} raise_exception(...) {% endif %}`, чтобы разрешить выполнение запросов с `[system, assistant, tool]` без обязательного `user`-запроса.
  3. В проверке `message.role == "system"` поддерживать также `developer` (`message.role in ("system", "developer")`), а при `not loop.first` рендерить сообщение в разметку `<|im_start|>system\n...<|im_end|>\n` вместо вызова `raise_exception`.
  4. В `docker-compose` монтировать шаблон и передавать в `llama-server` флаг `--chat-template-file /path/to/chat_template.jinja`.
- **Поддержка значений reasoning_effort ('high' vs 'xhigh') в шаблоне Jinja**:
  В кастомных шаблонах Qwen/HauhauCS валидация `reasoning_effort` по умолчанию жестко ограничивает значения списком `('xhigh', 'medium', 'low')`. При передаче стандартного для OpenAI API значения `high` Jinja выбрасывает исключение `Unexpected reasoning effort high`.
  - **Правило**: В `chat_template.jinja` явно поддерживать оба варианта: `resolved_reasoning_effort in ('xhigh', 'high')`.

## OmniRoute Routing Combos & API Key Catalog Scope
- **Отображение комбо-роутеров в каталоге `/v1/models`**:
  По умолчанию в таблице `api_keys` поле `catalog_scope` имеет значение `'models'`, из-за чего эндпоинт `/v1/models` возвращает только провайдерные модели и скрывает маршрутизирующие комбо (`combos`).
  - **Правило**: Для ключей API, используемых клиентами с выпадающими списками моделей (DSH, OpenWebUI, Cursor), устанавливать `catalog_scope = 'all'` и добавлять имя комбо как в `allowed_models`, так и в `allowed_combos`.

## OmniRoute Vision Capability Detection in Routing Combos
- **Ошибка 'No target in combo has confirmed vision support for this image request' (capability_mismatch)**:
  В шлюзе OmniRoute при поступлении мультимодального запроса (содержащего `image_url` в `messages`) роутер комбо валидирует кандидатов через `resolveCapabilities`. Если кандидат не подтвержден как поддерживающий Vision (`supportsVision !== true`), он исключается с причиной `vision`. Если все кандидаты отфильтрованы, шлюз возвращает `HTTP 400 capability_mismatch`.
- **Первопричина**:
  OmniRoute проверяет поддержку Vision тремя путями:
  1. `customModels` в таблице `key_value` по ключу провайдера. Для кастомных OpenAI-совместимых провайдеров ключ в БД регистрируется как полный ID ноды (`openai-compatible-chat-coder390-v100`), тогда как в комбо указан короткий префикс (`coder390`). Если в объекте модели отсутствует флаг `"supportsVision": true` или ключ не совпадает с `providerId` таргета в комбо, проверка дает `null`.
  2. `syncedAvailableModels` в таблице `key_value` через префиксный поиск `key LIKE '${provider}:%'`. Если ключ записан с полным ID ноды, поиск по короткому префиксу комбо (`coder390:%`) возвращает 0 записей.
  3. Таблица `model_capabilities`, которая по умолчанию пуста для локальных моделей.
- **Правило**:
  Для корректного подтверждения Vision в комбо OmniRoute:
  1. В `customModels` (`key_value`) прописывать `"supportsVision": true`, `"input_modalities": ["text", "image"]` и `"capabilities": {"vision": true, "tool_calling": true, "reasoning": true}` для обоих вариантов ключа (полного ID ноды и короткого префикса комбо).
  2. В `syncedAvailableModels` дублировать запись с коротким префиксом комбо (`coder390:conn-coder390`).
  3. В таблицу `model_capabilities` добавлять строки для провайдера и модели с `attachment = 1`, `modalities_input = '["text","image"]'`, `modalities_output = '["text"]'`.
  4. После обновления перезапускать контейнер `omniroute` (`docker restart omniroute`).

## Systemd Timers with Persistent=true in State/Mode Switching
- **Симптом**: При включении ПК днем видеокарта или сервис остается в ночном режиме (или в непредсказуемом состоянии). Приходится вручную дергать скрипт автопереключения (`nvidia-power-scheduler.sh auto`).
- **Первопричина**: Опция `Persistent=true` в `systemd.timer` предписывает systemd "догонять" пропущенные запуски, если ПК был выключен в момент расписания. Если ПК выключили до 23:00 и включили в 10:00 утра, systemd считает пропущенными и 23:00 (ночь), и 09:00 (день), и при старте запускает ОБА сервиса одновременно в ту же секунду, что и `boot.service`. Из-за состояния гонки ночной сервис отрабатывает последним и перетирает дневные параметры.
- **Правило**:
  1. Для переключателей режимов по времени суток (день/ночь) **никогда не использовать `Persistent=true`** (устанавливать `Persistent=false`). На старте системы актуальный режим должен вычисляться исключительно сервисом загрузки (`auto`), а таймеры должны срабатывать строго в живом времени работы системы.
  2. Всегда удалять устаревшие файлы штампов в `/var/lib/systemd/timers/stamp-*.timer`.
  3. В systemd unit сервисов, управляющих GPU, обязательно прописывать явные зависимости от видеодрайвера:
     ```ini
     After=nvidia-persistenced.service systemd-modules-load.service
     Wants=nvidia-persistenced.service
     ```
  4. В самих скриптах управления частотами и питанием GPU добавлять мьютекс-блокировку через `flock` и цикл ожидания (retry loop) инициализации устройств `nvidia-smi` при загрузке.

## Hermes Agent -> OmniRoute (OmniProxy) -> llama-swap Routing & Image Generation
- **Маршрутизация коротких имен моделей без префикса (`coder`) в OmniRoute**:
  Если клиент (Hermes Agent) отправляет запрос с именем модели без слеша (`model: "coder"`), OmniRoute пытается сопоставить имя с комбо (`combos`) и таблицей сопоставления (`model_combo_mappings`). При отсутствии комбо шлюз возвращает `HTTP 400 Unable to determine provider for model 'coder'`.
  - **Правило**: Для моделей с короткими псевдонимами (например, `coder`) создавать запись в таблице `combos` (`combo-coder`, таргет `coder390/coder390-27b`), связывать в `model_combo_mappings` (`pattern: coder`), добавлять в `provider_nodes` (`prefix: coder`), а также добавлять имя в `allowed_models` и `allowed_combos` используемого API-ключа.
- **Политика `allowed_connections` в `api_keys` OmniRoute**:
  Если поле `allowed_connections` в таблице `api_keys` содержит непустой массив (например, ID внешнего провайдера), OmniRoute блокирует все запросы к остальным соединениям с ошибкой `1 connection(s) exist but are excluded by this API key's connection allowlist`.
  - **Правило**: Для ключей внутренних агентов (DSH, Hermes Agent) очищать `allowed_connections` (`[]`) или явно включать все локальные соединения к `llama-swap` (`conn-coder390`, `conn-coder`, `conn-llamaswap`).
- **Связка Hermes Image Generation с `llama-swap` (`FLUX`)**:
  Hermes Agent поддерживает делегирование генерации изображений через плагин `plugins/image_gen/openai`, который обращается к эндпоинту `/images/generations` через кастомный провайдер из секции `providers:`.
  - **Правило**: В `~/.hermes/config.yaml` указывать:
    ```yaml
    image_gen:
      provider: openai
      model: flux
      openai:
        provider: llama-swap
        model: flux
    providers:
      llama-swap:
        name: llama-swap
        base_url: http://192.168.50.38:8090/v1
        api_key: dummy
        models:
          flux: {}
    ```
    В `llama-swap/config.yaml` для диффузионной модели `fluxed-up` должен быть указан псевдоним `flux` в секции `aliases`.

## Hermes Agent Direct llama-swap Migration (Elimination of OmniRoute)
- **Прямое подключение Hermes Agent к `llama-swap` без OmniRoute**:
  Исключение промежуточного прокси OmniRoute для Hermes Agent решает проблему сброса Prefix Caching и таймаутов `PI_AI_ERROR`. В `~/.hermes/config.yaml`:
  1. В секции `model` задать `provider: llama-swap`, `default: coder`, `base_url: http://192.168.50.38:8090/v1`, `api_mode: chat_completions`, `api_key: dummy` (удалить `key_env: HERMES_CUSTOM_OMNI_API_KEY`).
  2. Из секции `providers` полностью удалить `omni` и `omniproxy`.
  3. В секции `providers.llama-swap` указать модели с их контекстом (`coder: {context_length: 180000}`, `flux`, и т.д.).
  4. Для неинтерактивного запуска Hermes CLI через скрипты использовать флаг `-z "<PROMPT>"` (`hermes -z ...`), так как субкоманда `hermes chat` ожидает интерактивный TTY.

## RTK CLI Point-of-Entry Token Optimization & Bashrc Aliasing
- **Сжатие токенов на границе терминала через RTK (Rust Token Killer)**:
  В отличие от прокси-сжатия, разрушающего Prefix Caching локальных LLM, сжатие на границе выполнения (Point-of-Entry) сохраняет 100% префикса в `llama-server`.
  1. Бинарник `rtk` (v1.1.0) разворачивается в `/root/.local/bin/rtk` и линкуется в `/usr/local/bin/rtk`.
  2. В `/root/.bashrc` обязательно указывать `shopt -s expand_aliases`, чтобы алиасы раскрывались в неинтерактивных подоболочках командных интерпретаторов агентов (`bash -c "..."`).
  3. Для автоматического усечения шума без необходимости постоянного контроля со стороны модели настраиваются алиасы для `git`, `gh`, `docker`, `kubectl`, `pytest`, `npm`, `cargo`, `pip`, `uv`, `grep`, `diff` и др.
  4. В системный промпт/правила агента (`~/.hermes/SOUL.md`) добавляется явная секция с описанием утилиты `rtk`, что позволяет модели осознанно вызывать `rtk` при необходимости.
## PowerShell Aliasing & Argument Forwarding on Windows
- **Ограничение `Set-Alias` в PowerShell при создании оберток с аргументами**:
  В командной оболочке PowerShell командлет `Set-Alias` связывает исключительно имя псевдонима с именем исполняемого файла (`Set-Alias rtk_git rtk.exe`) и не поддерживает передачу аргументов по умолчанию (`Set-Alias git "rtk git"` вызывает ошибку парсера).
  - **Правило**: Для прозрачной подмены команд на утилиты с префиксами (например, `rtk`) в профиле PowerShell (`Microsoft.PowerShell_profile.ps1`) использовать функции с пробросом массива аргументов:
    ```powershell
    function git { rtk git @args }
    function docker { rtk docker @args }
    function pytest { rtk pytest @args }
    ```
    Это обеспечивает 100% совместимость со всеми субкомандами и флагами.

## Llama-swap TTL & Hermes Agent Vision Timeout
- **Единицы измерения `ttl` в `llama-swap` и паттерн мгновенной выгрузки диффузии**:
  В файле конфигурации `llama-swap/config.yaml` параметр модели `ttl` задается строго в **секундах**:
  1. Для текстовых LLM (`fable`, `qwen38`, `bonsai2`) выставляется длинный `ttl: 1200` (20 минут), а для основной модели (`coder390`) — `ttl: 0` (всегда в горячей памяти), чтобы сохранять прогретый KV-кэш диалогов.
  2. Для тяжелых моделей генерации изображений (`fluxed-up`, `juggernaut-xl`) короткий `ttl: 5` (5 секунд) используется как **осознанный паттерн освобождения VRAM**: сразу после генерации изображения контейнер останавливается, высвобождая ~23 ГБ памяти, а сторожевой демон `watchdog` (с интервалом `5` секунд в `entrypoint.sh`) автоматически возвращает основную мультимодальную модель (`coder390`) в VRAM для проверки сгенерированного артефакта через Vision.
- **Таймаут анализа изображений (Vision) в Hermes Agent**:
  В `~/.hermes/config.yaml` при отсутствии блока `auxiliary.vision.timeout` клиент вызовов `async_call_llm` использует дефолтный таймаут 120.0 секунд. При использовании больших локальных моделей (например, Qwen 27B Fable с выгруженным в RAM хоста проектором `--no-mmproj-offload`) первичное кодирование токенов изображения занимает ~115 секунд, и при начале генерации рассуждений клиент прерывает запрос (`Request timed out` / `srv stop: cancel task, id_task = ...`).
  - **Правило**: В `~/.hermes/config.yaml` обязательно явно указывать щедрый таймаут для рассуждающих моделей зрения:
    ```yaml
    auxiliary:
      vision:
        timeout: 1200
    ```

## Llama-Swap Container Lifecycle & JimmyMax NInfer MoE Flags
- **Предварительное создание контейнеров для llama-swap (`docker start -a`)**:
  В `llama-swap` супервизор переключает модели командой `docker start -a <container>`. Поскольку `llama-swap` работает внутри Docker-контейнера без смонтированных каталогов моделей хоста (`/opt/models`), вызовы `docker compose` изнутри контейнера невозможны.
  - **Правило**: Все целевые контейнеры моделей обязаны быть предварительно созданы в Docker daemon хоста (`docker compose up --no-start`).
- **Специфика флагов JimmyMax/ninfer-v100 для Qwen3.8-Flash-Next MoE**:
  1. **Флаг `--lm-head-draft`**: В Flash-Next используется встроенный shared-Q8_0 блок MTP. Передача `--lm-head-draft` приводит к ошибке `qwen4_exp_core.cpp` при валидации ProposalHead. Использовать строго `--spec mtp --draft-tokens 3 --ngram-draft-tokens 0`.
  2. **Режим `--expert-residency disk` vs `--expert-prefill-buffers`**: Флаг `--expert-prefill-buffers` разрешен только при `expert-residency host`. При `disk` передача флага вызывает `ERROR --expert-prefill-buffers needs GGUF host experts`. Для режима `disk` этот флаг передавать запрещено.
  3. **Размер кэша экспертов `--expert-cache-mib`**: По умолчанию auto-размер кэша в режиме `disk` аллоцирует всего 980 MiB (196 слотов экспертов). При прогреве (warmup) слой может потребовать маршрутизацию 221 эксперта, что вызывает сбой `expert stream: one layer routes to 221 experts but the device cache holds 196`. На карте Tesla V100 32GB следует явно задавать `--expert-cache-mib 18432` (18 GiB), выделяющий ~5600 слотов экспертов и оставляющий ~4.74 GiB VRAM под KV-кэш и веса.
  4. **Безопасность `cmdStop` в `llama-swap/config.yaml`**: При остановке контейнеров всегда направлять stderr в `/dev/null` (`docker stop -t 5 <container> 2>/dev/null || true`), чтобы отсутствие или предварительная остановка контейнера не порождала ошибки в логах супервизора.

## 2026-11-30: `Qwen3.8-Flash-Next` (`ninfer-v100`) Vision / VRAM
- **Не ставить `--vision-max-merged 1024`**: при 1024 ломается обработка скриншотов; рабочий минимум/дефолт для скриншотов — **`--vision-max-merged 4096`**.
- **Проверять исходники движка перед советом по флагам из `--help`**: `--vision-residency cpu|overlay` есть в общем `--help` `ninfer-serve`, но для `qwen4_exp` (`Qwen3.8-Flash-Next`) жёстко запрещён в `qwen4_exp_core.cpp`.

## 2026-12-02: `Strata-V100` (`Qwen3.8-Flash-Next`) — `STRATA_ROUTE_TAIL_SKIP=0` по умолчанию
- **Проблема**: на CUDA-сборках Strata по умолчанию включён `STRATA_ROUTE_TAIL_SKIP=7` (при доле кэшированных в VRAM экспертов `< 90%`, что всегда выполняется на V100 32GB для `IQ3_S` и `UD-Q4_K_XL`), из-за чего движок пропускает хвостовые промахи маршрутизации и искажает вывод модели. При этом `setup.py` прописывает `"STRATA_ROUTE_TAIL_SKIP": "0"` только для `unsloth`, но не для `qwen` (`IQ3_S`).
- **Правило**: `STRATA_ROUTE_TAIL_SKIP=0` должен быть установлен по умолчанию `= 0` во всех конфигах движка Strata (`Dockerfile.strata-v100` `ENV`, `docker-compose.strata-*.yml`, `.env*` и `"env"` в `jmnargi-strata-engine/config/strata-*.json`).

## 2026-12-06: Приоритет версии из репозитория (Source of Truth)
- **Проблема**: правки файлов запуска моделей и runtime-конфигов (`/opt/models/flash_next/...`, compose/скрипты) напрямую на сервере приводят к дрейфу между сервером и git-репозиторием.
- **Правило**: приоритетно использовать и запускать в работу именно версию из репозитория — это касается всех файлов запуска моделей и конфигов (`docker-compose*.yml`, `Dockerfile*`, `entrypoint*.sh`, `llama-swap/config.yaml`, `./config:/repo-config:ro` + `CONFIG=/repo-config/strata-*.json`). Если для тестов применяются временные настройки, после тестов для постоянного запуска их обязательно нужно синхронизировать с репозиторием и запускать именно версию из репозитория.

## Qwen4-35B-A3B Q8_0 (Strata `q4_lite` v0.1.45.15): `STRATA_QFUSE=1` ломает генерацию на Q8_0
- **Симптом**: модель заикается, дублирует куски фраз и теги (`"OK</think>OK</think>OK"`, `"The user asks \"The user asks..."`), на длинных промптах уходит в бесконечный поток битых токенов до `max_tokens`/отмены.
- **Причина**: `STRATA_QFUSE=1` (fused q8_1 producer-consumer из `q4_opt`) корректно тестировался автором на `UD-Q4_K_S`, но на весах `Q8_0` (`type 8`) портит активации/логиты. При этом `STRATA_SM70_PERF=1`, `STRATA_HC_V100=1` и `--kv int8` работают чисто (`~75 tok/s`).
- **Правило**: для `Qwen4-35B-A3B Q8_0` (`q4_lite`) всегда держать `STRATA_QFUSE=0` в `strata-qwen4-q8.json` и `docker-compose.strata-qwen4-q8.yml`; при первом запуске любой новой квантизации/геометрии обязательно проверять фактический текст ответа (а не только HTTP 200 / `finish_reason`).

## 2026-12-09: `Strata-V100` (`Qwen3.8-Flash-Next` q8/q8-loop) — OOM в NUMA node0
- **Симптом**: 4 kill'а процессом `strata` по «Memory cgroup out of memory» (`/var/log/hw-error-monitor/summary.log`, 09.12 10:48–11:15): три с `anon-rss ≈ 121.7 GB` (упор в `mem_limit: 123g`) и один с `shmem-rss ≈ 120 GB`.
- **Причины**:
  1. `--expert-cache auto` без капа → движок page-lock'ит «resident RAM mode: 115.05 GiB of experts in RAM» + накладные расходы > лимита cgroup.
  2. `ipc: host` в compose → контейнер пишет в хостовский `/dev/shm` (tmpfs 126G) **без ограничения**, страницы tmpfs charge'ятся в memcg контейнера; `shm_size` при `ipc: host` игнорируется.
- **Ограничение NUMA**: хост 2×126 GiB; qwen3.8 привязан `MPOL_BIND node0` + `cpuset 0-11` → вся память только с node0 (125.9 GiB). **Лимит cgroup выше ~123g поднимать нельзя** — аллоцировать с node0 не из чего. Лечится снижением потребления, а не повышением лимита.
- **Правило**: для q8/q8-loop держать `--expert-cache auto:<N>` с явным капом (сейчас `auto:8192`), убирать `ipc: host` (приватный IPC + действующий `shm_size`), `STRATA_RESIDENT_HEADROOM_GIB ≥ 6`. Если после капа скорость тяжёлых промптов просела — поднимать кап (8192 → 12288) правкой `config/strata-qwen-q8.json`.
- **Эксплуатация**: в каталоге развёртывания `/opt/.../jmnargi-strata-engine` лежит авто-подхватываемый compose'ом `.env` с IQ3_S-настройками (`CONTAINER_NAME=flash-next-strata-llama-server`, `STRATA_PORT=8087`) — для q8/q8-loop запускать с `--env-file /tmp/empty.env` (или явным нужным env), иначе compose подставит чужое имя/порт и модель упадёт на `strata-iq3_s.json` с отсутствующими GGUF. llama-swap переименовывает контейнеры при переключении (`docker start -a`), поэтому «пропавший» контейнер — это просто переименованный, а не удалённый.
