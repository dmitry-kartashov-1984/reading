# Спектр — веб-приложение для чтения и контроля понимания

[![CI](https://github.com/YOUR_GITHUB_USER/spektr-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/YOUR_GITHUB_USER/spektr-platform/actions/workflows/ci.yml)
[![CD](https://github.com/YOUR_GITHUB_USER/spektr-platform/actions/workflows/cd.yml/badge.svg)](https://github.com/YOUR_GITHUB_USER/spektr-platform/actions/workflows/cd.yml)

Учебное веб-приложение на Python: пользователь читает главу из двух параграфов, проходит поэтапные тесты по абзацам, затем выходной тест из 12 вопросов с таймером 15 минут. Результаты, попытки, ответы и аналитика сохраняются на сервере. Есть панель администратора для управления пользователями, текстами, вопросами, захешированными ключами, журналом ответов, а также дашборд SLO, бизнес-метрик, кеша и очереди сообщений.

> Замените `YOUR_GITHUB_USER` в ссылках бейджей после создания публичного репозитория.

## Быстрый запуск

Требуется Python 3.11+ и PostgreSQL 16 (для локальной разработки допустима SQLite; в CI и продакшене используется PostgreSQL).

```bash
cp .env.example .env
# отредактируйте .env: DATABASE_URL, ANSWER_KEY_PEPPER, SEED_ADMIN_PASSWORD

python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements-dev.txt

alembic upgrade head          # развернуть схему на чистой БД
python -m app.seed            # заполнить демо-главу и администратора
uvicorn app.main:app --reload # http://localhost:8000, документация /docs
```

Демо-администратор: логин `ADMIN-1` (поля «Номер группы» = `ADMIN`, «Номер в списке» = `1`), пароль из `SEED_ADMIN_PASSWORD`. Студент регистрируется сам: номер группы, номер в списке, пароль (не менее 8 символов). Логин формируется как `ГРУППА-НОМЕР`, например `ИУ7-21Б-12`.

### Запуск через Docker Compose

```bash
docker compose up --build -d
docker compose exec app python -m app.seed
```

Приложение будет доступно на `http://localhost:8000`, PostgreSQL — на `localhost:5432`, Redis — на `localhost:6379`. Миграции применяются в `docker-entrypoint.sh` при старте контейнера. Redis используется как общий cache-aside-кеш каталога, а `OUTBOX_INLINE=false` в compose включает фоновый воркер очереди.

Redis не обязателен для локального запуска: если `REDIS_URL` пуст или Redis недоступен, приложение автоматически использует локальный TTL-кеш процесса и продолжает работать.

## Хранилище и модель данных

Выбрана реляционная PostgreSQL: предметная область строго связана (глава → параграф → абзац → вопрос → вариант; попытка → ответы → результаты), важны внешние ключи, уникальность и атомарность. Сущности: `users`, `user_sessions` (хеши серверных токенов), `chapters`, `paragraphs`, `blocks`, `questions`, `options`, `answer_keys`, `chapter_runs`, `stage_attempts`, `final_test_items`, `attempt_answers`, `block_results`, `outbox_events` (транзакционная очередь событий). Ограничения `NOT NULL`, `UNIQUE`, `CHECK` и `ON DELETE CASCADE/RESTRICT/SET NULL` заданы в миграциях и моделях SQLAlchemy; частичный уникальный индекс не даёт одному пользователю иметь две активные попытки одной главы. Пароли хранятся только как Argon2id-хеши, ключи ответов — как HMAC-SHA-256 в `answer_keys.key_hash` (открытого признака верного варианта в БД нет). Сессия браузера — HttpOnly-cookie с непрозрачным токеном; в БД лежит только SHA-256 токена. Redis используется только как кеш, источник истины — PostgreSQL. SQLite применяется только для локальной разработки и unit-тестов, в CI — PostgreSQL 16.

### Индексы (помимо первичных ключей)

| Индекс | Запрос, для которого создан |
|---|---|
| `ix_users_role_created (role, created_at)` | Пагинированный список пользователей с фильтром по роли в админке |
| `ix_user_sessions_user_expires (user_id, expires_at)` | Проверка/отзыв сессий пользователя, очистка истёкших |
| `ix_questions_block_kind_position (block_id, kind, position)` | Выборка обычных вопросов и замен абзаца в нужном порядке при старте попытки |
| `ix_chapter_runs_user_started (user_id, started_at)` | История попыток пользователя, новые сверху |
| `uq_chapter_runs_active_user_chapter` (частичный уникальный, `status='in_progress'`) | Гарантия одной активной попытки главы у пользователя и быстрый её поиск |
| `ix_chapter_runs_status_completed (status, completed_at)` | Лента завершённых попыток для результатов и админки |
| `ix_stage_attempts_run_stage_paragraph (run_id, stage, paragraph_id)` | Поиск последней попытки параграфа и активного выходного теста |
| `ix_stage_attempts_status_deadline (status, deadline_at)` | Поиск выходных тестов с истёкшим дедлайном |
| `ix_attempt_answers_user_question (user_id, question_id, id)` | Адаптивный подбор: последний ответ студента на выходной вопрос |
| `ix_attempt_answers_attempt_block (attempt_id, block_id)` | Ответы попытки в разрезе абзаца |
| `ix_outbox_events_status_available (status, available_at, id)` | Выборка воркером готовых pending-событий очереди в порядке id и расчёт статистики |
| `ix_outbox_events_event_type_created (event_type, created_at)` | История и диагностика событий очереди по типу за период |

## Миграции

Схема развивается пятью версионными файлами Alembic (не squash):

1. `0001_auth` — пользователи, роли, серверные сессии.
2. `0002_content_keys` — главы, параграфы, абзацы, вопросы, варианты, захешированные ключи.
3. `0003_runs_attempts` — попытки главы, этапные попытки, ответы, результаты по абзацам, индексы.
4. `0004_final_timer` — черновик ответов, дедлайн и флаг тайм-аута, таблица вопросов выходного теста.
5. `0005_outbox` — таблица `outbox_events` и индексы очереди событий.

Применить: `alembic upgrade head`. Откатить: `alembic downgrade base`.

## Seed

`python -m app.seed` идемпотентно создаёт администратора и главу «Почему небо синее, а закат красный»: 2 параграфа, 6 абзацев, 24 обычных вопроса (по 4 на абзац) и 12 вопросов-замен (по 2 на абзац, для выходных позиций 2 и 4). Повторный запуск не дублирует данные. Пароль администратора передаётся только через `SEED_ADMIN_PASSWORD`.

## Правила тестирования

- **Поэтапный тест.** В параграфе 3 абзаца возрастающей сложности. После чтения — 4 вопроса на абзац с ростом сложности «узнавание → понимание → применение → анализ». На абзац начисляется доля верных; порог этапа — 3 из 4 (75%). Проваленный абзац открывается для повторного чтения и повторной попытки (вопросы только по нему); можно сдаться и перейти к следующему параграфу. Правильные ответы и правильность отдельных вопросов не показываются.
- **Выходной тест.** После двух параграфов формируется 12 вопросов: по два выходных вопроса (позиции 2 и 4) из каждого из 6 абзацев. Если последний ответ студента на исходный вопрос в этапах был верным, вопрос остаётся; если неверным или ответа не было — заменяется близким вопросом-заменой того же абзаца и уровня. Студенту не сообщается, что именно заменено. Порог выходного теста — 9 из 12 (75%).
- **Таймер.** На выходной тест при первом проходе главы отводится 15 минут (поле главы `final_time_seconds`, по умолчанию 900). Дедлайн хранится на сервере; черновик сохраняется после каждого выбора (`PATCH /api/attempts/{id}/draft`). При истечении времени сервер сам завершает тест по сохранённому черновику, unanswered-вопросы считаются неверными, флаг `timed_out=true`; повторно открыть тест нельзя, новая попытка главы создаётся заново.
- **Аналитика.** Для каждой попытки абзаца считается доля верных, средний балл по попыткам, рост между первой и последней попыткой, дополнительные попытки и коэффициент корреляции Пирсона между номером попытки абзаца и долей верных. Модуль `app/services/analytics.py` формирует данные графика (ряды по абзацам, средняя линия, порог) и таблицы; `app/services/correlation.py` отвечает за r и интерпретацию. Фронтенд только отрисовывает полученные данные.
- **Журнал ответов.** `app/services/audit_log.py` дописывает JSON Lines в `LOG_FILE` (по умолчанию `logs/answers.log`): время, `event_id`, пользователь, вопрос, выбранный ответ, отметка правильности. Пишутся и ответы этапов, и ответы выходного теста (включая unanswered). Запись журнала проходит через транзакционный outbox: событие создаётся в одной транзакции с результатом попытки и обрабатывается воркером (или сразу при `OUTBOX_INLINE=true`). Файл не коммитится (`.gitignore`), просмотр — во вкладке «Журнал ответов» админки или через API с пагинацией.

## Кеш, очередь, SLO и метрики

- **Кеш каталога (cache-aside).** `GET /api/chapters` и `GET /api/chapters/{slug}` кешируются в Redis (если задан `REDIS_URL`) или в локальном TTL/LRU-кеше процесса. TTL — `CACHE_TTL_SECONDS` (по умолчанию 300 с), лимит локальных ключей — `CACHE_MAX_ENTRIES`. Ответ содержит заголовок `X-Cache: HIT|MISS`. Любое изменение главы, параграфа, абзаца или вопроса через админку инвалидирует префикс `chapters:`; при записи выполняется single-flight-блокировка от cache stampede. Redis не является источником истины; при его отказе приложение переходит на локальный кеш и продолжает обслуживать запросы.
- **Очередь сообщений (transactional outbox).** События `audit.entries` пишутся в таблицу `outbox_events` в той же транзакции, что и ответы/результаты. Воркер обрабатывает pending-события (фоновая задача FastAPI при `OUTBOX_INLINE=false` или inline-вызов после commit при `OUTBOX_INLINE=true`), использует at-least-once доставку, экспоненциальную задержку повтора `2 → 4 → 8 … с` (не более 300 с), лимит `OUTBOX_MAX_ATTEMPTS` (по умолчанию 5) и DLQ-статус `failed`. Обработчик идемпотентен по `event_id`: повторная доставка не дублирует строки журнала. Админ может вручную обработать очередь и вернуть DLQ-события в очередь.
- **SLO API.** Middleware собирает число запросов, ответы 5xx и выборку задержек (до 5000 последних запросов с момента запуска процесса). `GET /api/admin/metrics/slo` отдаёт доступность, p50/p95/p99, цели `SLO_AVAILABILITY_TARGET=99.9%` и `SLO_LATENCY_P99_MS=300`, статус выполнения и бюджет ошибок. `GET /api/admin/metrics/business` считает бизнес-воронку: регистрации → старт главы → завершение изучения → завершение выходного теста → сдача ≥ 75%, а также конверсию шагов, средний балл, pass rate, тайм-ауты и учебные попытки. `GET /api/admin/metrics` объединяет SLO, бизнес-метрики и очередь; `GET/POST /api/admin/queue*` — просмотр, обработка и повтор DLQ. Всё доступно во вкладке «Метрики и SLO» админки.

## REST API

Все ответы — JSON; ошибки — `{"detail": ...}`. Списки пагинированы (`limit`, `offset`, ответ `{items,total,limit,offset}`), связанные данные загружаются через `selectinload`/пакетные выборки без N+1. Авторизация: HttpOnly-cookie `spektr_session` для браузера или `Authorization: Bearer <access_token>` для API-клиентов.

| Метод и путь | Назначение |
|---|---|
| `GET /health` | Проверка живости |
| `POST /api/auth/register` | Регистрация студента (группа, номер, пароль) |
| `POST /api/auth/login` / `POST /api/auth/logout` | Вход / выход, отзыв сессии |
| `GET /api/auth/me`, `PATCH /api/auth/password` | Профиль, смена пароля |
| `GET /api/chapters`, `GET /api/chapters/{slug}` | Каталог и содержание главы (без вопросов и ключей) |
| `POST /api/chapters/{id}/runs` | Начать или возобновить активную попытку главы |
| `GET /api/runs`, `GET /api/runs/{id}` | Список попыток и состояние главы |
| `POST /api/runs/{id}/paragraphs/{pid}/attempts` | Начать/продолжить попытку параграфа (при повторе — только проваленные абзацы) |
| `GET /api/attempts/{id}` | Вопросы попытки или её результат |
| `POST /api/attempts/{id}/submit` | Отправить ответы (сервер проверяет по HMAC-хешам) |
| `PATCH /api/attempts/{id}/draft` | Сохранить ответ черновика выходного теста |
| `POST /api/runs/{id}/advance` / `POST /api/runs/{id}/surrender` | Перейти дальше после порога / сдаться |
| `POST /api/runs/{id}/final/start` | Запустить выходной тест и таймер |
| `GET /api/runs/{id}/results`, `GET /api/results` | Отчёт попытки и история результатов студента |
| `GET/POST /api/admin/users`, `GET/PATCH/DELETE /api/admin/users/{id}` | CRUD пользователей (только админ) |
| `GET/POST /api/admin/chapters`, `GET/PUT/PATCH/DELETE /api/admin/chapters/{id}` | CRUD глав и полное дерево для редактора |
| `POST /api/admin/chapters/{id}/paragraphs`, `PUT/PATCH/DELETE /api/admin/paragraphs/{id}` | CRUD параграфов |
| `POST /api/admin/paragraphs/{id}/blocks`, `PUT/PATCH/DELETE /api/admin/blocks/{id}` | CRUD абзацев с текстом |
| `POST /api/admin/blocks/{id}/questions`, `GET/PUT/DELETE /api/admin/questions/{id}` | CRUD вопросов; `correct_index` принимается, но сохраняется только HMAC-хеш |
| `GET /api/admin/audit-log` | Журнал ответов с фильтрами `username`, `correct` и пагинацией |
| `GET /api/admin/results`, `GET /api/admin/results/{id}`, `GET /api/admin/overview` | Результаты студентов и сводка |
| `GET /api/admin/metrics`, `GET /api/admin/metrics/slo`, `GET /api/admin/metrics/business` | SLO API и бизнес-метрики (только админ) |
| `GET /api/admin/queue`, `POST /api/admin/queue/process`, `POST /api/admin/queue/retry-failed` | Просмотр outbox-очереди, ручная обработка и повтор DLQ (только админ) |

Атомарность: отправка попытки, запись всех ответов, результатов по абзацам, обновление состояния главы и outbox-события журнала выполняются в одной транзакции SQLAlchemy. Запись в файл журнала выполняет идемпотентный обработчик очереди после коммита; при сбое событие повторится или попадёт в DLQ. Несколько записей в админских CRUD-операциях также коммитятся одной транзакцией; после коммита контентных изменений сбрасывается кеш каталога.

## Структура кода

```
app/
  main.py              FastAPI-приложение, роутеры, статика
  config.py            настройки из переменных окружения (pydantic-settings)
  database.py          engine, SessionLocal, зависимость get_db
  models.py            SQLAlchemy-модели и ограничения
  schemas.py           Pydantic-схемы запросов
  security.py          Argon2id, серверные токены, HMAC ключей ответов
  deps.py              текущий пользователь, проверка роли admin
  seed_data.py / seed.py  демо-контент и идемпотентный seed
  routers/             auth, catalog, testing, admin_content, admin_users, admin_audit, admin_reports, admin_metrics
  services/
    content.py         DTO контента, создание/обновление вопросов и ключей
    selection.py       адаптивный подбор 12 вопросов выходного теста
    grading.py         попытки, оценивание, повторы, черновик, таймер
    runs.py            состояние главы для клиента
    analytics.py       карта попыток, графики, таблицы, сводки
    correlation.py     коэффициент корреляции Пирсона
    audit_log.py       файловый JSONL-журнал ответов
    cache.py           cache-aside: Redis + локальный TTL/LRU fallback, single-flight, инвалидация
    outbox.py          транзакционная очередь, повторы, DLQ, идемпотентные обработчики
    metrics.py         SLI/SLO API, перцентили, бюджет ошибок
    business_metrics.py воронка конверсии и бизнес-показатели
  static/              SPA: HTML, CSS, JS (без внешних CDN)
alembic/               окружение и 5 версионных миграций
tests/                 pytest: auth, admin, полный сценарий, адаптивность, таймер, аналитика, кеш, outbox, SLO, миграции
.github/workflows/     ci.yml и cd.yml
Dockerfile, docker-compose.yml, requirements*.txt, pyproject.toml, .env.example
```

## Конфигурация

Все секреты и параметры окружения — в переменных (см. `.env.example`): `DATABASE_URL`, `ANSWER_KEY_PEPPER` (≥16 символов, обязателен), `SEED_ADMIN_PASSWORD`, `SESSION_TTL_HOURS`, `COOKIE_SECURE`, `LOG_FILE`, `CORS_ORIGINS`, `REDIS_URL` (пусто — локальный кеш), `CACHE_TTL_SECONDS`, `CACHE_MAX_ENTRIES`, `OUTBOX_INLINE`, `OUTBOX_POLL_SECONDS`, `OUTBOX_MAX_ATTEMPTS`, `SLO_AVAILABILITY_TARGET`, `SLO_LATENCY_P99_MS`. В репозитории нет `.env`, локальных БД и логов. В CI/CD значения-заглушки заданы только для тестового контура; production-секреты хранятся в GitHub Secrets.

## Тесты и линтер

```bash
ruff check app
pytest -q
```

19 тестов покрывают: регистрацию/вход/выход, Argon2-хеши и cookie, роли и CRUD пользователей, структуру seed (24 обычных + 12 замен), отсутствие ключей в API, CRUD контента и пересчёт HMAC-ключа, пагинацию, полный сценарий с повторами и адаптивной заменой двух вопросов, порог и права, таймер с истечением и автооценкой черновика, журнал ответов, аналитику/корреляцию, кеш каталога (HIT/MISS и инвалидацию), outbox (inline/background, повторы, DLQ, идемпотентность), SLO и бизнес-метрики, а также развёртывание миграций на чистой БД. В CI тесты запускаются на PostgreSQL-сервисе (`TEST_DATABASE_URL`); Redis-тесты используют локальный fallback, а Redis-путь проверяется в Docker Compose.

## CI/CD

- **CI** (`.github/workflows/ci.yml`): на каждый `push` в `main` и `pull_request` — установка зависимостей, `ruff check app`, `alembic upgrade head` и `python -m app.seed` на чистом PostgreSQL 16, затем `pytest -q` на этом же PostgreSQL.
- **CD** (`.github/workflows/cd.yml`): после успешного CI для `main` — сборка и публикация Docker-образа в GHCR (`ghcr.io/<owner>/<repo>:latest` и тег с SHA), публикация zip-архива исходников как release-артефакта. Джоб `deploy` применяет миграции к production-БД (`DEPLOY_DATABASE_URL`) и вызывает Render deploy hook (`RENDER_DEPLOY_HOOK_URL`), если эти секреты добавлены в GitHub Secrets окружения `production`. При отсутствии секретов шаги деплоя пропускаются, но образ и релизный артефакт публикуются.
- **Секреты CI/CD:** `DEPLOY_DATABASE_URL`, `RENDER_DEPLOY_HOOK_URL` (опционально); `GITHUB_TOKEN` используется для GHCR. В коде и репозитории секретов нет.
- **Публикация репозитория:** создайте публичный репозиторий на GitHub/GitLab, замените `YOUR_GITHUB_USER` в бейджах README и выполните `git remote add origin <url> && git push -u origin main`.
