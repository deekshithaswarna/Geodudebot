# Geodude v2 — Technical Design

## 1. Stack Choice

| Layer | Choice | Rationale |
|---|---|---|
| Language | Python 3.12 | Strongest ecosystem for Telegram bots, async I/O, ML/data libraries, and solo-developer ergonomics |
| Telegram framework | `python-telegram-bot` v21 (PTB) | Mature, asyncio-native, built-in `JobQueue` (APScheduler wrapper) for scheduled messages, supports both webhook and polling modes, excellent docs |
| Scheduler | PTB `JobQueue` (APScheduler 3.x) | Runs in-process, persists jobs to file between restarts via `PicklePersistence`, timezone-aware via `pytz` / `zoneinfo` |
| Database | SQLite via SQLAlchemy 2.x ORM | Zero-ops for a single user, async via `aiosqlite`, schema forward-compatible with Postgres (just swap engine URL) |
| Migrations | Alembic | Standard SQLAlchemy migration tool; auto-generates diff scripts |
| LLM | Gemini 2.5 Flash via `google-generativeai` SDK | Behind abstract interface — swap to Claude etc. by changing one class |
| Charts | `matplotlib` + `Pillow` | Server-side PNG generation, no external services |
| Webhook server | `aiohttp` (PTB's built-in webhook adapter) | Single process handles both Telegram webhooks and the Health Auto Export endpoint |
| Progress photo collage | `Pillow` | Side-by-side image concatenation |
| Secrets management | Environment variables + `.env` for local dev (`python-dotenv`) | Never in source; injected by hosting platform in production |
| Dependency management | `uv` (fast) or `pip` + `requirements.txt` | Simple, no build complexity |
| Testing | `pytest` + `pytest-asyncio` | Deterministic logic tested in isolation; LLM calls mocked |

### Why not alternatives?

- **Aiogram / Pyrogram:** More low-level; PTB's JobQueue integration is a significant productivity win for this use case.
- **FastAPI for webhooks:** Adds a second ASGI framework; PTB's aiohttp adapter is sufficient and keeps the process count at one.
- **PostgreSQL from day 1:** No concurrent writers, no replication need, no horizontal scaling. SQLite is the right tool; Alembic makes migration trivial if needed later.
- **Celery / Redis for scheduling:** Introduces a broker dependency for no benefit. APScheduler in-process + PTB persistence handles restarts reliably.

---

## 2. Architecture

```
┌─────────────────────────────────────────────────────────┐
│                     Single Process                       │
│                                                         │
│  ┌──────────────┐    ┌───────────────────────────────┐  │
│  │  PTB App     │    │  aiohttp webhook server       │  │
│  │  (bot logic) │    │  /webhook/telegram  (PTB)     │  │
│  │              │    │  /webhook/health    (custom)   │  │
│  └──────┬───────┘    └────────────┬──────────────────┘  │
│         │                         │                      │
│  ┌──────▼─────────────────────────▼──────────────────┐  │
│  │               Handlers Layer                       │  │
│  │  commands · meals · workouts · weight · settings  │  │
│  └──────────────────────┬────────────────────────────┘  │
│                          │                               │
│  ┌───────────────────────▼───────────────────────────┐  │
│  │               Services Layer                       │  │
│  │  nutrition  · fitness  · coaching  · charts        │  │
│  │               LLM interface (abstract)             │  │
│  │                  └── GeminiProvider                │  │
│  └───────────────────────┬───────────────────────────┘  │
│                           │                              │
│  ┌────────────────────────▼──────────────────────────┐  │
│  │               Database Layer (SQLite)              │  │
│  │  SQLAlchemy ORM · aiosqlite · Alembic migrations  │  │
│  └───────────────────────────────────────────────────┘  │
│                                                         │
│  ┌────────────────────────────────────────────────────┐ │
│  │  APScheduler (via PTB JobQueue)                    │ │
│  │  Jobs: weigh-in · meals · nudges · workouts ·      │ │
│  │        steps · review · silence-check              │ │
│  └────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────┘
         │ HTTPS                        │ HTTPS
    ┌────▼─────┐                  ┌─────▼──────────┐
    │ Telegram │                  │ Health Auto    │
    │   API    │                  │ Export (iOS)   │
    └──────────┘                  └────────────────┘
                    ┌──────────┐
                    │ Gemini   │
                    │   API    │
                    └──────────┘
```

### Project layout

```
geodude/
├── bot/
│   ├── __init__.py
│   ├── main.py              # Entry point; builds PTB Application
│   ├── scheduler.py         # Registers all APScheduler jobs
│   ├── persistence.py       # PTB PicklePersistence config
│   └── handlers/
│       ├── commands.py      # /start /goals /settings /weightchart etc.
│       ├── meals.py         # Meal prompt handlers, photo processing, regulars
│       ├── workouts.py      # Workout prescription, logging, /liftchart /programme
│       ├── weight.py        # Weigh-in handler
│       ├── review.py        # Sunday review flow
│       └── fallback.py      # Unknown messages, unauthorised users
├── services/
│   ├── llm/
│   │   ├── interface.py     # Abstract LLMProvider (estimate_meal, chat)
│   │   └── gemini.py        # GeminiProvider implementation
│   ├── nutrition.py         # Calorie totals, macro tracking, adherence calc
│   ├── fitness.py           # Progressive overload logic, deload detection
│   ├── coaching.py          # Adaptive coaching rules, weekly review assembly
│   ├── charts.py            # Weight chart, lift chart, photo collage
│   └── trend.py             # EMA weight trend calculation
├── db/
│   ├── models.py            # SQLAlchemy declarative models
│   ├── session.py           # Async session factory
│   └── migrations/          # Alembic env + version scripts
├── webhook/
│   └── health_export.py     # POST /webhook/health handler
├── config.py                # Pydantic Settings (reads env vars)
├── utils.py                 # Shared helpers (timezone, formatting, parsing)
└── tests/
    ├── test_nutrition.py
    ├── test_fitness.py
    ├── test_coaching.py
    ├── test_trend.py
    └── test_webhook.py
```

---

## 3. Data Model

### 3.1 Entity Relationship Summary

```
goals (1) ──< goal_history (M)
users (1) ──< weight_logs (M)
         ──< meal_logs (M) >── regular_meals
         ──< workouts (M) >── workout_sets
         ──< exercises (M)
         ──< programme_entries (M)
         ──< measurements (M)
         ──< progress_photos (M)
         ──< step_logs (M)
         ──< conversation_state
         ──< settings (M)
         ──< llm_usage_log (M)
```

### 3.2 Table Definitions

```sql
-- Single-user table; kept for schema portability
CREATE TABLE users (
    id          INTEGER PRIMARY KEY,
    telegram_id INTEGER UNIQUE NOT NULL,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Active goals (one row; history tracked in goal_history)
CREATE TABLE goals (
    id                  INTEGER PRIMARY KEY,
    user_id             INTEGER NOT NULL REFERENCES users(id),
    calories_daily      INTEGER NOT NULL,
    protein_g           INTEGER NOT NULL,
    carbs_g             INTEGER NOT NULL,
    fat_g               INTEGER NOT NULL,
    workouts_per_week   INTEGER NOT NULL DEFAULT 3,
    steps_daily         INTEGER NOT NULL DEFAULT 8000,
    weight_change_rate  REAL NOT NULL,        -- kg/week, negative = loss
    effective_from      DATE NOT NULL,
    created_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE goal_history (
    id          INTEGER PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id),
    goals_json  TEXT NOT NULL,               -- JSON snapshot of the goal row
    reason      TEXT,                        -- e.g. "adaptive: stalled 3 weeks"
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE weight_logs (
    id          INTEGER PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id),
    logged_at   DATETIME NOT NULL,           -- UTC
    weight_kg   REAL NOT NULL,
    source      TEXT NOT NULL DEFAULT 'manual',  -- manual | webhook | manual_on_prompt
    trend_kg    REAL,                        -- EMA computed at log time
    notes       TEXT
);

CREATE TABLE meal_logs (
    id              INTEGER PRIMARY KEY,
    user_id         INTEGER NOT NULL REFERENCES users(id),
    meal_type       TEXT NOT NULL,           -- breakfast | lunch | snack | dinner | other
    logged_at       DATETIME NOT NULL,       -- UTC
    description     TEXT,
    calories        INTEGER,
    protein_g       REAL,
    carbs_g         REAL,
    fat_g           REAL,
    photo_path      TEXT,                    -- relative path under data/photos/meals/
    regular_id      INTEGER REFERENCES regular_meals(id),
    source          TEXT NOT NULL DEFAULT 'photo',  -- photo | text | regular | manual_fallback
    mode            TEXT NOT NULL DEFAULT 'normal', -- normal | restaurant
    llm_confidence  REAL,                    -- 0.0–1.0 from LLM response
    notes           TEXT
);

CREATE TABLE regular_meals (
    id          INTEGER PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id),
    name        TEXT NOT NULL,
    calories    INTEGER NOT NULL,
    protein_g   REAL NOT NULL,
    carbs_g     REAL NOT NULL,
    fat_g       REAL NOT NULL,
    use_count   INTEGER NOT NULL DEFAULT 0,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_active   BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE exercises (
    id          INTEGER PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id),
    name        TEXT NOT NULL,
    category    TEXT NOT NULL,    -- upper | lower | pilates | other
    is_active   BOOLEAN NOT NULL DEFAULT TRUE,
    notes       TEXT,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE programme_entries (
    id              INTEGER PRIMARY KEY,
    user_id         INTEGER NOT NULL REFERENCES users(id),
    workout_type    TEXT NOT NULL,       -- upper | lower | pilates
    exercise_id     INTEGER NOT NULL REFERENCES exercises(id),
    sort_order      INTEGER NOT NULL,
    default_sets    INTEGER NOT NULL DEFAULT 3,
    default_reps    INTEGER NOT NULL DEFAULT 10,
    progression_kg  REAL NOT NULL DEFAULT 2.5,  -- weight increment on success
    is_active       BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE workouts (
    id              INTEGER PRIMARY KEY,
    user_id         INTEGER NOT NULL REFERENCES users(id),
    scheduled_date  DATE NOT NULL,
    workout_type    TEXT NOT NULL,       -- upper | lower | pilates
    status          TEXT NOT NULL DEFAULT 'scheduled',  -- scheduled | done | skipped | unknown
    notes           TEXT,
    logged_at       DATETIME
);

CREATE TABLE workout_sets (
    id              INTEGER PRIMARY KEY,
    workout_id      INTEGER NOT NULL REFERENCES workouts(id),
    exercise_id     INTEGER NOT NULL REFERENCES exercises(id),
    set_number      INTEGER NOT NULL,
    target_reps     INTEGER NOT NULL,
    target_weight   REAL NOT NULL,
    actual_reps     INTEGER,
    actual_weight   REAL,
    completed       BOOLEAN
);

CREATE TABLE measurements (
    id              INTEGER PRIMARY KEY,
    user_id         INTEGER NOT NULL REFERENCES users(id),
    measured_at     DATE NOT NULL,
    measurement     TEXT NOT NULL,   -- waist | hips | glutes | arms | chest | thighs
    value_cm        REAL NOT NULL
);

CREATE TABLE progress_photos (
    id          INTEGER PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id),
    taken_at    DATE NOT NULL,
    angle       TEXT NOT NULL,       -- front | side | back
    file_path   TEXT NOT NULL        -- relative path under data/photos/progress/
);

CREATE TABLE step_logs (
    id          INTEGER PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id),
    logged_date DATE NOT NULL,
    steps       INTEGER NOT NULL,
    source      TEXT NOT NULL DEFAULT 'manual'   -- manual | webhook
);

-- Key-value settings per user
CREATE TABLE settings (
    id          INTEGER PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id),
    key         TEXT NOT NULL,
    value       TEXT NOT NULL,
    updated_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, key)
);

-- Conversation state machine (multi-turn flows)
CREATE TABLE conversation_state (
    id          INTEGER PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id),
    flow        TEXT NOT NULL,       -- goal_setup | meal_clarify | workout_log | review | etc.
    step        TEXT NOT NULL,
    data_json   TEXT,                -- partial data collected so far
    updated_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id)                  -- one active flow at a time
);

-- LLM quota tracking
CREATE TABLE llm_usage_log (
    id          INTEGER PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id),
    call_type   TEXT NOT NULL,       -- estimate_meal | chat
    called_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    success     BOOLEAN NOT NULL,
    error_code  TEXT
);
```

### 3.3 Postgres Migration Path

To move to Postgres:
1. Run `alembic upgrade head` against a Postgres URL.
2. Export SQLite data with `sqlite3 geodude.db .dump | psql <postgres_url>` (minor type mapping needed for BOOLEAN/DATETIME).
3. Update `DATABASE_URL` env var — no application code changes required.

---

## 4. LLM Interface

```python
# services/llm/interface.py

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

@dataclass
class MealEstimate:
    description: str
    calories: int
    protein_g: float
    carbs_g: float
    fat_g: float
    confidence: float           # 0.0–1.0
    clarification_needed: Optional[str]  # Single question if ambiguous, else None

@dataclass
class Message:
    role: str   # "user" | "assistant"
    content: str

class LLMProvider(ABC):
    @abstractmethod
    async def estimate_meal(
        self,
        image_bytes: Optional[bytes],
        description: Optional[str],
        context: dict
    ) -> MealEstimate: ...

    @abstractmethod
    async def chat(
        self,
        messages: list[Message],
        system_prompt: str
    ) -> str: ...
```

The `GeminiProvider` in `services/llm/gemini.py` implements this interface. Swapping to Claude requires only a new class that implements the same interface — no handler or service changes.

### Rate limit & quota handling

```
estimate_meal / chat call
        │
        ▼
Check llm_usage_log: calls in last 60s ≥ 10 → wait (exponential backoff)
        │
        ▼
API call
        │
        ├── Success → log success, return result
        ├── 429 → wait 2^n seconds (max 3 retries), then log failure
        └── Failure after retries → raise LLMUnavailableError
                │
                ▼
         Handler catches → sends manual-entry prompt to user
```

---

## 5. Scheduling

All times are stored in `settings` table as `HH:MM` strings in Europe/London local time. APScheduler jobs use `CronTrigger(timezone='Europe/London')`.

| Job | Cron | Notes |
|---|---|---|
| `weigh_in_prompt` | `30 7 * * *` | Default; reads from settings |
| `breakfast_prompt` | `0 9 * * *` | Default |
| `breakfast_nudge` | `45 9 * * *` | Skipped if already logged |
| `lunch_prompt` | `30 12 * * *` | |
| `lunch_nudge` | `15 13 * * *` | |
| `snack_prompt` | `30 15 * * *` | |
| `snack_nudge` | `15 16 * * *` | |
| `dinner_prompt` | `0 19 * * *` | |
| `dinner_nudge` | `45 19 * * *` | |
| `workout_prescription` | `35 7 * * 2,4,0` | Tue, Thu, Sun |
| `workout_checkin` | `30 20 * * 2,4,0` | |
| `workout_nudge` | `15 21 * * 2,4,0` | |
| `steps_prompt` | `30 21 * * *` | Merged with dinner nudge if dinner outstanding |
| `weekly_review` | `30 19 * * 0` | Sunday |
| `silence_check` | `0 10 * * *` | Checks last message timestamp; fires re-engagement if > 48h |
| `settings_rebuild` | On startup + on settings change | Reschedules all jobs from DB settings |

**Restart safety:** PTB `PicklePersistence` saves job state to disk. On startup, the scheduler rebuilds all cron jobs from the settings table; missed jobs within the same day (e.g., after a crash) are evaluated by the nudge logic (skip if already logged, send if not).

---

## 6. Charts

### Weight Chart (`/weightchart`)
- X: date (last 90 days, or all data if < 90 days)
- Y: weight (kg)
- Series: scatter of daily raw weights, EMA trend line, target rate line (projected from starting weight)
- Rendered as 800×500 PNG, sent as `photo` message

### Lift Chart (`/liftchart <exercise>`)
- X: session date
- Y: top set weight (kg) — or volume (sets × reps × weight) as alternative
- Annotations: deload sessions
- Rendered as 800×400 PNG

### Progress Photo Collage (monthly, auto)
- Side-by-side: current + 4 weeks ago + 12 weeks ago, per available angle
- Rendered with `Pillow` image pasting; timestamped labels

---

## 7. Hosting Recommendation

### Recommended: Railway ($5/month Hobby plan)

| Criterion | Railway |
|---|---|
| Always-on | Yes (no sleep on Hobby) |
| Persistent volume | Yes (mount for SQLite file + photo storage) |
| Deployment | `git push` or GitHub auto-deploy |
| Secrets | Dashboard env vars injected at runtime |
| HTTPS | Automatic (required for Telegram webhooks) |
| Custom domain | Yes (for webhook URL) |
| Estimated cost | ~$5/month (1 vCPU, 512 MB RAM) |
| Solo-dev ergonomics | Excellent |

**Alternative: Fly.io** (free tier, 3 shared VMs, persistent volumes) — free but requires `fly.toml` config and CLI; slightly more DevOps than Railway.

**Alternative: Hetzner VPS CX11** (€3.79/month) — cheapest option, but requires manual Nginx + systemd setup; not recommended for solo non-professional maintainer.

### Deployment steps (Railway)

1. Create Railway project, add a volume at `/data` (SQLite + photos)
2. Set env vars: `TELEGRAM_TOKEN`, `ALLOWED_USER_ID`, `GEMINI_API_KEY`, `HEALTH_WEBHOOK_SECRET`, `DATABASE_URL=sqlite:////data/geodude.db`, `PHOTOS_DIR=/data/photos`, `TZ=Europe/London`
3. Push to `main` → Railway builds from `Dockerfile`
4. Register Telegram webhook: `curl "https://api.telegram.org/bot<TOKEN>/setWebhook?url=https://<app>.railway.app/webhook/telegram"`
5. Register Health Auto Export webhook in the iOS app settings (Phase 5)

### Dockerfile (sketch)

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["python", "-m", "bot.main"]
```

---

## 8. Security Considerations

- All Telegram handlers begin with `user_id == ALLOWED_USER_ID` check; unknown senders get no response
- Health Export webhook validates HMAC-SHA256 `X-Signature` header before processing
- Photos stored outside the web root; never served via HTTP
- No LLM prompt injection risk: user inputs are passed as data, not as system instructions
- SQLite WAL mode enabled for crash-safety
- `.env` in `.gitignore`; secrets never logged

---

## 9. Phased Build Plan

### Phase 1 — Foundation (target: 1 week of reliable morning prompts)

**Deliverables:**
- Bot skeleton: PTB app, auth guard, polling/webhook modes
- Scheduler engine: all cron jobs registered, respects settings
- Goal setup flow (`/goals`)
- Weight logging: prompt, logging, 7-day EMA calculation, basic text response
- `/weightchart` command
- Health Auto Export webhook endpoint stub (logs POSTs, does not process)
- SQLite schema + Alembic baseline migration
- `config.py` with all env vars documented

**Tests:**
- `test_trend.py`: EMA calculation against known inputs
- `test_nutrition.py`: daily total aggregation
- `test_webhook.py`: HMAC validation, JSON parsing, upsert logic

**Manual test script P1:**
1. Send `/start` → get goal setup flow
2. Complete goal setup → verify DB row
3. Wait for 07:30 weigh-in prompt → reply with weight → verify trend response
4. Send `/weightchart` → receive chart image
5. Send a POST to `/webhook/health` with valid and invalid signatures

**Gate:** 7 consecutive days of weigh-in prompts arriving, being logged, and trend responses being correct.

---

### Phase 2 — Meal Logging (target: 3 days of full-day meal tracking)

**Deliverables:**
- Scheduled meal prompts + nudges
- Photo-based meal estimation via Gemini (`estimate_meal`)
- Text-based meal logging
- Clarification flow (one consolidated question)
- Running totals after each log
- Regulars library (`/regulars`, `/addfood`, inline buttons)
- "Save as regular" proactive suggestion (after 2 similar logs)
- Restaurant mode (`/travel on/off`)
- Missed meal back-logging

**Tests:**
- `test_nutrition.py`: running total aggregation, daily target comparison, restaurant-mode weekly budget
- LLM provider mocked for unit tests; integration test with real Gemini call (tagged, excluded from CI)

**Manual test script P2:**
1. Send a breakfast photo → confirm estimate → verify totals
2. Send ambiguous photo → verify ONE clarifying question → confirm → verify totals
3. Simulate Gemini 429 → verify fallback message
4. Log a meal as text → verify parsing
5. Log same meal twice → verify "save as regular" offer
6. Tap a regular from inline button → verify instant log
7. `/travel on` → log a meal → confirm no-judgement mode → check weekly totals

**Gate:** 3 consecutive days where all 4 meals logged (at least 2 via photo).

---

### Phase 3 — Workout Tracking (target: 3 full workout weeks)

**Deliverables:**
- Morning workout prescription (progressive overload logic)
- Evening workout logging (pre-filled inline buttons)
- Freeform workout log parsing ("hip thrust 80×10,10,9")
- Deload detection
- `/liftchart <exercise>`
- `/programme` editor (swap exercise, change day)
- Pilates done/skipped

**Tests:**
- `test_fitness.py`: progression (+2.5 kg on success, same on failure, deload after 2 failures), set parsing, prescription generation

**Manual test script P3:**
1. Receive morning Upper prescription → verify exercises and weights match last session +2.5 kg
2. Log via inline button (all same) → verify weights saved
3. Log one exercise below target → verify no progression next session
4. Fail same target twice → verify deload on third prescription
5. `/liftchart bench press` → receive chart
6. `/programme` → swap an exercise → verify next prescription uses new exercise

**Gate:** 3 weeks (9 scheduled sessions) with correct prescriptions and logged results.

---

### Phase 4 — Sunday Review & Adaptive Coaching

**Deliverables:**
- Full Sunday review flow (measurements, photos, stats, adaptive coaching)
- Monthly progress photo collage
- Adaptive coaching rules (stall detection, poor adherence detection)
- Steps logging (manual prompt at 21:30)
- Re-engagement (48-hour silence)
- Wedding countdown in weekly review

**Tests:**
- `test_coaching.py`: stall detection, adherence calculation, adjustment suggestions, restaurant-mode day exclusion

**Manual test script P4:**
1. Run Sunday review → log measurements → send photos → verify stats block is accurate
2. Simulate 3 weeks of stalled trend with high adherence → verify adjustment suggestion
3. Simulate 2 weeks of poor adherence → verify adherence-first message (no calorie cut)
4. Simulate 48h silence → verify single re-engagement message
5. Check monthly photo collage triggers correctly

**Gate:** Two complete Sunday reviews with accurate adaptive coaching output.

---

### Phase 5 — Health Auto Export Live, Settings, Polish

**Deliverables:**
- Health Auto Export webhook fully live (weight + steps ingestion)
- `/settings` command (all configurable times, measurements list)
- All scheduled times rebuilt dynamically from settings changes
- DST transition test (manually triggered)
- Full review of error messages and edge cases
- CHANGELOG entries for all phases

**Manual test script P5:**
1. Configure Health Auto Export → send a test payload → verify auto-log (no prompt)
2. `/settings` → move weigh-in to 08:00 → verify next prompt arrives at new time
3. Remove a measurement from tracking → verify it is absent from next Sunday review
4. Manually trigger DST-boundary scenario in test environment

**Gate:** One full week with no manual interventions required; all prompts arrive at correct times.

---

## 10. Environment Variables Reference

| Variable | Required | Description |
|---|---|---|
| `TELEGRAM_TOKEN` | Yes | Bot token from @BotFather |
| `ALLOWED_USER_ID` | Yes | Telegram user ID of the single authorised user |
| `GEMINI_API_KEY` | Yes | Google AI Studio API key |
| `DATABASE_URL` | Yes | e.g. `sqlite:////data/geodude.db` |
| `PHOTOS_DIR` | Yes | Absolute path for photo storage, e.g. `/data/photos` |
| `HEALTH_WEBHOOK_SECRET` | Yes | Shared secret for HMAC validation |
| `WEBHOOK_URL` | Prod only | Public HTTPS URL for Telegram webhook registration |
| `LLM_MODEL` | No | Default: `gemini-2.5-flash` |
| `LLM_PROVIDER` | No | Default: `gemini` |
| `LOG_LEVEL` | No | Default: `INFO` |
| `TZ` | No | Set to `Europe/London` on host; belt-and-suspenders |

---

## 11. Resolved Design Decisions

All Q1–Q7 from PRD §4 are resolved. Key implications for the build:

| Decision | Implementation note |
|---|---|
| Exercise programme via `/goals` | Goal setup flow has steps h–j; `programme_entries` populated during first run |
| Data retention: meal logs + steps 12 months | Add a nightly `purge_old_logs` APScheduler job; delete rows where `logged_at < now() - 365 days` |
| Regulars trigger: 2× fuzzy match | Track description hashes in `meal_logs`; after insert, query for prior similar descriptions |
| Restaurant mode: weekly budget pool | `nutrition.py` exposes both `daily_total()` and `weekly_total()`; coaching uses the latter for travel-flagged weeks |
| Silence clock: last any-message | Query `MAX(logged_at)` across all log tables + a `last_message_at` column on users |
| Steps: standalone 21:30 | Simple cron job; no conditional merging with dinner nudge |
| All 6 measurements required | `measurements` table has no nullable constraint; UI always asks all 6, skip is user-driven not system-driven |
