# Geodude v2 — Project Brief

## Your task

You are building Geodude v2, a personal AI fitness and nutrition coach delivered as a Telegram bot. Before writing any code, produce two documents for my review and approval:

1. **PRD.md** — full product requirements derived from this brief, including user flows for every interaction, edge cases, and explicit out-of-scope items.
2. **TECH_DESIGN.md** — architecture, stack choice (you choose; optimise for reliability of scheduled jobs, ease of deployment, and maintainability by a solo non-professional developer), data model, hosting recommendation with cost estimate, and a phased build plan with testing gates.

Do not write application code until I approve both documents. Ask me clarifying questions if anything in this brief is ambiguous — do not silently make assumptions on coaching logic, reminder times, or data retention.

## Context

- Single user: me. No multi-tenancy, no auth complexity beyond locking the bot to my Telegram user ID.
- Timezone: Europe/London. All schedules must respect BST/GMT changes.
- Goal: lean down while building muscle (recomposition) ahead of my wedding in March 2027. Emphasis: glute growth, visible abs, toned arms, built back.
- A previous version of this bot existed and failed. Assume the failure mode was friction and inconsistency. Every design decision should minimise the effort required from me and degrade gracefully when I don't respond.

## Core features (all in v1)

### 1. Goal setup & weekly targets
- On first run (and on demand via /goals), a guided conversation to set: daily calorie target, protein/carbs/fat targets, target workouts per week, target steps per day, and target rate of weight change.
- The bot should sanity-check targets (e.g. flag aggressive deficits, low protein for recomposition) and explain its reasoning briefly.

### 2. Daily weigh-in
- Every morning (default 07:30, configurable), the bot asks for my weight. I reply with a number; it logs it.
- The bot computes and reports a **7-day rolling trend weight**, not just the raw number. Daily commentary should reference the trend, never react to single-day fluctuations (water, sodium, hormonal cycle all cause 1–2 kg noise).
- On demand (/weightchart), generate and send a chart image: daily weights as scatter points, trend line overlaid, target rate as reference line.
- **Future-proofing requirement:** weight ingestion must also work via a webhook endpoint that accepts POSTs from the Health Auto Export iOS app (weight and steps). Build the endpoint in v1 even though I'll log manually at first; document the JSON shape Health Auto Export sends.

### 3. Meal logging via photo
- Scheduled prompts: breakfast 09:00, lunch 12:30, snack 15:30, dinner 19:00.
- I reply with a photo. The bot uses the LLM vision API (see Technical guidance) to estimate calories and macros. If anything is genuinely ambiguous (portion size, hidden ingredients, sauces, cooking oil), it asks ONE consolidated clarifying question, then logs.
- I can also log by text ("chicken wrap from Pret") or by selecting from my saved regulars.
- **Regulars library:** I can save recurring meals (e.g. my meal-prep dishes) with fixed macros and log them with one tap via inline buttons. The bot should proactively offer to save a meal as a regular after I've logged something similar twice.
- After each log, report running totals vs daily targets — concise, one or two lines, with remaining calories/protein.
- Missed prompts: one gentle nudge ~45 minutes later, then drop it. I can back-log any meal at any time ("log lunch: ...").
- **Restaurant/travel mode:** a command that switches to rough estimation, applies no judgement, and supports banking calories across the week. The weekly review treats these days fairly.

### 4. Workout tracking & progressive overload
- My split: **Upper body Tuesday, Lower body Thursday, Pilates Sunday.** Max one hour per session.
- Hard constraints: no hanging ab exercises; leg day includes leg press OR squats, never both in the same session.
- On workout days, the bot prescribes the session in the morning: exercises with target sets × reps × weight, based on my last performance (default progression: +2.5 kg or +1 rep when all target reps were hit; suggest deload if I've failed the same target two sessions running).
- In the evening it asks whether I trained. Logging must be fast: it pre-fills last session's numbers and I confirm or amend per exercise via inline buttons or terse text ("hip thrust 80x10,10,9").
- Pilates Sunday logs as done/skipped only.
- /liftchart <exercise> generates a progression chart image for any lift.
- I can edit the programme via conversation (/programme) — swap exercises, change days — and the bot persists changes.

### 5. Sunday weekly review (evening, ~19:30)
The flagship coaching feature. In one guided flow:
- Ask for **weekly body measurements** (waist, hips, glutes, arms, chest, thighs — configurable) and log them.
- Ask for **progress photos** (front/side/back); store them organised by date and, monthly, send a side-by-side comparison with photos from 4 weeks and 12 weeks prior.
- Then deliver the review: average trend weight change vs target rate, calorie and protein adherence %, workouts completed vs planned, average daily steps, measurement deltas.
- **Adaptive coaching:** if trend weight has stalled vs target for 2–3 consecutive weeks with good adherence, suggest a concrete adjustment (e.g. −100 kcal or +1,500 daily steps) and update targets on my confirmation. If adherence was poor, address that instead of cutting calories. Never adjust silently.
- Frame progress against the wedding timeline (weeks remaining to March 2027) — motivating, never pressuring.

### 6. Steps
- Evening check-in (with the dinner follow-up or a 21:30 prompt) asks for the day's step count. Manual in v1; the webhook from feature 2 takes over later.
- Steps feed into the weekly review and adaptive coaching logic.

### 7. Tone & accountability design
- Tone: a good PT — direct, warm, evidence-based, zero guilt-tripping. Celebrates consistency over perfection.
- If I go silent for 48+ hours, send ONE re-engagement message asking if it should pause prompts, switch to a lighter mode, or carry on. Never escalate nagging.
- All scheduled times configurable via /settings without code changes.

## Technical guidance (non-binding — justify departures in TECH_DESIGN.md)

- Interface: Telegram Bot API (the bot must initiate messages on schedule; verify the chosen framework supports proactive sends + webhooks cleanly).
- LLM: Use the **Gemini API free tier** (model: gemini-2.5-flash) for vision-based meal estimation and the conversational/coaching layer. Requirements:
  - **Abstract the LLM behind a thin provider interface** (e.g. `estimate_meal(photo, context)` and `chat(messages)`) with the provider and model set via config/env, so swapping to Claude or paid Gemini later is a configuration change, not a refactor.
  - **Handle rate limits gracefully:** retry 429s with exponential backoff; if estimation still fails, fall back to asking me for a manual entry ("Couldn't analyse this one — tell me roughly what it was and I'll log it"). A quota blip must never silently drop a log.
  - Stay well within free-tier quotas (currently ~10 RPM / 250 requests per day on Flash): batch context into single calls where sensible, never poll the LLM, and keep all deterministic logic out of it.
  - Keep deterministic logic (totals, progression maths, trend calculation, schedules) in code, NOT in the LLM. The LLM estimates and converses; the code calculates and remembers.
- Persistence: start with SQLite unless there's a strong reason not to; design the schema so a later move to Postgres is trivial. Photos stored on disk or object storage with DB references.
- Charts: rendered server-side as images sent into the chat (e.g. matplotlib or QuickChart). No web frontend in v1.
- Hosting: recommend a low-cost always-on option (e.g. Railway, Fly.io, small VPS) with a scheduler that survives restarts. Include deployment steps and how secrets (Telegram token, Gemini API key) are managed via environment variables, never committed to git.
- Everything timezone-aware; test the DST transition.

## Phasing (propose your own if better, with reasoning)

- **Phase 1:** Bot skeleton, scheduling engine, goal setup, weight logging + trend + chart, webhook endpoint stub. *Gate: a week of reliable morning prompts.*
- **Phase 2:** Meal photo logging with Claude vision, regulars library, running totals, restaurant mode.
- **Phase 3:** Workout prescription, logging, progressive overload, lift charts.
- **Phase 4:** Sunday review — measurements, progress photos, adaptive coaching, steps integration.
- **Phase 5:** Health Auto Export webhook live, polish, /settings.

Each phase ends with: tests for the deterministic logic, a manual test script for me to run through, and a short CHANGELOG entry.
