# Спектр — веб-приложение для чтения и контроля понимания

[![CI](https://github.com/YOUR_GITHUB_USER/spektr-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/YOUR_GITHUB_USER/spektr-platform/actions/workflows/ci.yml)
[![CD](https://github.com/YOUR_GITHUB_USER/spektr-platform/actions/workflows/cd.yml/badge.svg)](https://github.com/YOUR_GITHUB_USER/spektr-platform/actions/workflows/cd.yml)

Учебное веб-приложение на Python: пользователь читает главу из двух параграфов, проходит поэтапные тесты по абзацам, затем выходной тест из 12 вопросов с таймером 15 минут. Результаты, попытки, ответы и аналитика сохраняются на сервере. Есть панель администратора для управления пользователями, текстами, вопросами, захешированными ключами и просмотра журнала ответов.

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

Приложение будет доступно на `http://localhost:8000`, PostgreSQL — на `localhost:5432`. Миграции применяются в `docker-entrypoint.sh` при старте контейнера.

## Хранилище и модель данных

Выбрана реляционная PostgreSQL: предметная область строго связана (глава → параграф → абзац → вопрос → вариант; попытка → ответы → результаты), важны внешние ключи, уникальность и атомарность. Сущности: `users`, `user_sessions` (хеши серверных токенов), `chapters`, `paragraphs`, `blocks`, `questions`, `options`, `answer_keys`, `chapter_runs`, `stage_attempts`, `final_test_items`, `attempt_answers`, `block_results`. Ограничения `NOT NULL`, `UNIQUE`, `CHECK` и `ON DELETE CASCADE/RESTRICT/SET NULL` заданы в миграциях и моделях SQLAlchemy; частичный уникальный индекс не даёт одному пользователю иметь две активные попытки одной главы. Пароли хранятся только как Argon2id-хеши, ключи ответов — как HMAC-SHA-256 в `answer_keys.key_hash` (открытого признака верного варианта в БД нет). Сессия браузера — HttpOnly-cookie с непрозрачным токеном; в БД лежит только SHA-256 токена. SQLite используется только для локальной разработки и unit-тестов, в CI — PostgreSQL 16.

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

## Миграции

Схема развивается четырьмя версионными файлами Alembic (не squash):

1. `0001_auth` — пользователи, роли, серверные сессии.
2. `0002_content_keys` — главы, параграфы, абзацы, вопросы, варианты, захешированные ключи.
3. `0003_runs_attempts` — попытки главы, этапные попытки, ответы, результаты по абзацам, индексы.
4. `0004_final_timer` — черновик ответов, дедлайн и флаг тайм-аута, таблица вопросов выходного теста.

Применить: `alembic upgrade head`. Откатить: `alembic downgrade base`.

## Seed

`python -m app.seed` идемпотентно создаёт администратора и главу «Почему небо синее, а закат красный»: 2 параграфа, 6 абзацев, 24 обычных вопроса (по 4 на абзац) и 12 вопросов-замен (по 2 на абзац, для выходных позиций 2 и 4). Повторный запуск не дублирует данные. Пароль администратора передаётся только через `SEED_ADMIN_PASSWORD`.

## Правила тестирования

- **Поэтапный тест.** В параграфе 3 абзаца возрастающей сложности. После чтения — 4 вопроса на абзац с ростом сложности «узнавание → понимание → применение → анализ». На абзац начисляется доля верных; порог этапа — 3 из 4 (75%). Проваленный абзац открывается для повторного чтения и повторной попытки (вопросы только по нему); можно сдаться и перейти к следующему параграфу. Правильные ответы и правильность отдельных вопросов не показываются.
- **Выходной тест.** После двух параграфов формируется 12 вопросов: по два выходных вопроса (позиции 2 и 4) из каждого из 6 абзацев. Если последний ответ студента на исходный вопрос в этапах был верным, вопрос остаётся; если неверным или ответа не было — заменяется близким вопросом-заменой того же абзаца и уровня. Студенту не сообщается, что именно заменено. Порог выходного теста — 9 из 12 (75%).
- **Таймер.** На выходной тест при первом проходе главы отводится 15 минут (поле главы `final_time_seconds`, по умолчанию 900). Дедлайн хранится на сервере; черновик сохраняется после каждого выбора (`PATCH /api/attempts/{id}/draft`). При истечении времени сервер сам завершает тест по сохранённому черновику, unanswered-вопросы считаются неверными, флаг `timed_out=true`; повторно открыть тест нельзя, новая попытка главы создаётся заново.
- **Аналитика.** Для каждой попытки абзаца считается доля верных, средний балл по попыткам, рост между первой и последней попыткой, дополнительные попытки и коэффициент корреляции Пирсона между номером попытки абзаца и долей верных. Модуль `app/services/analytics.py` формирует данные графика (ряды по абзацам, средняя линия, порог) и таблицы; `app/services/correlation.py` отвечает за r и интерпретацию. Фронтенд только отрисовывает полученные данные.
- **Журнал ответов.** `app/services/audit_log.py` дописывает JSON Lines в `LOG_FILE` (по умолчанию `logs/answers.log`): время, пользователь, вопрос, выбранный ответ, отметка правильности. Пишутся и ответы этапов, и ответы выходного теста (включая unanswered). Файл не коммитится (`.gitignore`), просмотр — во вкладке «Журнал ответов» админки или через API с пагинацией.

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

Атомарность: отправка попытки, запись всех ответов, результатов по абзацам и обновление состояния главы выполняются в одной транзакции SQLAlchemy; файл журнала дописывается после успешного коммита. Несколько записей в админских CRUD-операциях также коммитятся одной транзакцией.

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
  routers/             auth, catalog, testing, admin_content, admin_users, admin_audit, admin_reports
  services/
    content.py         DTO контента, создание/обновление вопросов и ключей
    selection.py       адаптивный подбор 12 вопросов выходного теста
    grading.py         попытки, оценивание, повторы, черновик, таймер
    runs.py            состояние главы для клиента
    analytics.py       карта попыток, графики, таблицы, сводки
    correlation.py     коэффициент корреляции Пирсона
    audit_log.py       файловый JSONL-журнал ответов
  static/              SPA: HTML, CSS, JS (без внешних CDN)
alembic/               окружение и 4 версионные миграции
tests/                 pytest: auth, admin, полный сценарий, адаптивность, таймер, аналитика, миграции
.github/workflows/     ci.yml и cd.yml
Dockerfile, docker-compose.yml, requirements*.txt, pyproject.toml, .env.example
```

## Конфигурация

Все секреты — в переменных окружения (см. `.env.example`): `DATABASE_URL`, `ANSWER_KEY_PEPPER` (≥16 символов, обязателен), `SEED_ADMIN_PASSWORD`, `SESSION_TTL_HOURS`, `COOKIE_SECURE`, `LOG_FILE`, `CORS_ORIGINS`. В репозитории нет `.env`, локальных БД и логов. В CI/CD значения-заглушки заданы только для тестового контура; production-секреты хранятся в GitHub Secrets.

## Тесты и линтер

```bash
ruff check app
pytest -q
```

14 тестов покрывают: регистрацию/вход/выход, Argon2-хеши и cookie, роли и CRUD пользователей, структуру seed (24 обычных + 12 замен), отсутствие ключей в API, CRUD контента и пересчёт HMAC-ключа, пагинацию, полный сценарий с повторами и адаптивной заменой двух вопросов, порог и права, таймер с истечением и автооценкой черновика, журнал ответов, аналитику/корреляцию и развёртывание миграций на чистой БД. В CI тесты запускаются на PostgreSQL-сервисе (`TEST_DATABASE_URL`).

## CI/CD

- **CI** (`.github/workflows/ci.yml`): на каждый `push` в `main` и `pull_request` — установка зависимостей, `ruff check app`, `alembic upgrade head` и `python -m app.seed` на чистом PostgreSQL 16, затем `pytest -q` на этом же PostgreSQL.
- **CD** (`.github/workflows/cd.yml`): после успешного CI для `main` — сборка и публикация Docker-образа в GHCR (`ghcr.io/<owner>/<repo>:latest` и тег с SHA), публикация zip-архива исходников как release-артефакта. Джоб `deploy` применяет миграции к production-БД (`DEPLOY_DATABASE_URL`) и вызывает Render deploy hook (`RENDER_DEPLOY_HOOK_URL`), если эти секреты добавлены в GitHub Secrets окружения `production`. При отсутствии секретов шаги деплоя пропускаются, но образ и релизный артефакт публикуются.
- **Секреты CI/CD:** `DEPLOY_DATABASE_URL`, `RENDER_DEPLOY_HOOK_URL` (опционально); `GITHUB_TOKEN` используется для GHCR. В коде и репозитории секретов нет.
- **Публикация репозитория:** создайте публичный репозиторий на GitHub/GitLab, замените `YOUR_GITHUB_USER` в бейджах README и выполните `git remote add origin <url> && git push -u origin main`.
