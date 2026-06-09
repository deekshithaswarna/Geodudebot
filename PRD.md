# Geodude v2 — Product Requirements Document

## 1. Purpose & Success Criteria

**What this is:** A single-user Telegram bot acting as a personal fitness and nutrition coach, rebuilding on the lessons of a failed v1 (friction, inconsistency). Every design decision optimises for low-effort compliance and graceful degradation when the user is silent.

**Success at 12 weeks:**
- User has logged weight on ≥ 5 out of 7 days each week
- Trend weight is moving in the target direction
- ≥ 70% of planned workouts logged
- No interaction that required more than 3 taps / one short message to complete

---

## 2. Scope

### In scope (v1)
All seven feature areas described below.

### Out of scope (v1)
- Multi-user or multi-tenancy
- Web or native app frontend
- Apple Health / Google Fit real-time sync (webhook endpoint built but not activated)
- Macronutrient breakdown of non-photo logs beyond what the LLM can reasonably infer
- Exercise video links or form cues
- Calorie expenditure from workout logs
- Social/sharing features
- Paid tier or subscriptions

---

## 3. Constraints & Non-Negotiables

| Constraint | Detail |
|---|---|
| Single user | Bot locked to one Telegram user ID set via env var `ALLOWED_USER_ID` |
| Timezone | Europe/London — all schedules DST-aware |
| LLM provider | Gemini 2.5 Flash (free tier) behind abstract interface |
| Storage | SQLite in v1; schema must migrate trivially to Postgres |
| Secrets | Environment variables only — never in code or git |
| Scheduled jobs | Must survive process restart (persisted or rebuild-on-start) |
| No silent LLM failures | Every quota/timeout failure must surface to the user or fall back gracefully |
| No silent target adjustments | User must confirm any proposed change to goals or schedule |

---

## 4. Clarifying Questions — Final Answers

All questions resolved. No further ambiguity.

| # | Question | Decision |
|---|---|---|
| Q1 | Exercise programme | Added as a step in `/goals` first-run setup — user defines their own Upper/Lower exercises in-app |
| Q2 | Data retention | Weight + workouts + progress photos: forever. Meal logs + meal photos + step logs: 12 months rolling |
| Q3 | "Save as regular" trigger | Fuzzy match on description (≥ 80% token overlap); offer to save after second similar log |
| Q4 | Restaurant / travel mode | Weekly budget pool: 7 × daily target. Travel days draw freely; weekly review reports total vs pool |
| Q5 | Silence detection clock | 48 hours since the user last sent any message |
| Q6 | Steps prompt timing | Standalone prompt at 21:30, always (not merged with dinner nudge) |
| Q7 | Required measurements | All 6 required every Sunday: waist, hips, glutes, arms, chest, thighs. Each can still be individually skipped if needed |

---

## 5. User Flows

### 5.1 First Run / `/goals`

**Trigger:** Bot receives first message from the allowed user, or user sends `/goals`.

**Flow:**
1. Bot: "Let's set up your targets. I'll ask a few questions — answer each one and I'll sense-check as we go."
2. Bot asks, one at a time:
   a. Current weight (kg)
   b. Target weight or target rate of change per week (kg/week)
   c. Daily calorie target (or "calculate for me" → bot estimates using Mifflin-St Jeor at sedentary baseline + light activity, then subtracts deficit for target rate)
   d. Protein target (g) — if user says "suggest", bot recommends 1.8–2.2 g/kg bodyweight for recomposition
   e. Carbs and fat targets (or "fill the rest" → bot allocates remaining calories proportionally 55/45 carbs/fat)
   f. Target workouts per week (default 3)
   g. Target steps per day (default 8,000)
   h. **Exercise programme setup (Upper day):** "Let's build your Upper day programme. List your exercises in order, e.g. 'Bench Press, Bent-over Row, OHP, Lat Pulldown'. I'll use default starting weights — you can adjust later." Bot records each exercise, assigns it to Upper, and prompts for starting weight for each (or accepts "default").
   i. **Exercise programme setup (Lower day):** Same flow for Lower. Bot enforces the hard constraint: if both Leg Press and Squats are listed, it flags: "You've listed both Leg Press and Squats — these can't be in the same session. I'll alternate them week by week unless you'd prefer one only." Awaits confirmation.
   j. Pilates Sunday: confirmed as done/skipped only, no exercise list needed.
3. After each answer, bot confirms it and flags any concerns:
   - Deficit > 500 kcal/day → flag as aggressive for recomposition
   - Protein < 1.6 g/kg → flag as low for muscle retention
   - Calorie target < 1,400 kcal → flag as potentially too low
4. Final summary shown; user confirms or re-does any field.
5. Bot saves goals, confirms schedule defaults, and explains the daily flow.

**Edge cases:**
- User abandons mid-flow → bot saves partial state, resumes on next message with "You were partway through setup — want to continue?"
- User sends `/goals` while already in a goal-edit flow → bot confirms "Start over or continue where you left off?"
- Numeric input is not parseable → bot asks again with example format

---

### 5.2 Daily Weigh-in

**Trigger:** Scheduled prompt at 07:30 (default, configurable).

**Flow:**
1. Bot: "Good morning! What did the scales say today? (kg)"
2. User replies with a number (e.g. "72.4" or "72.4 kg").
3. Bot:
   - Logs weight with UTC timestamp
   - Computes 7-day exponential moving average (EMA, α = 2/8)
   - Reports: "Logged 72.4 kg. Trend: 72.1 kg (↓0.1 kg this week). You're on track for your −0.3 kg/week target."
4. If trend vs target is off by > 0.15 kg/week for ≥ 3 consecutive weeks → flag for the Sunday review adaptive coaching logic.

**Edge cases:**
- No response by 10:00 → no nudge for weigh-in (weight is the most sensitive area; only one scheduled prompt)
- User sends a weight unprompted at any time → logged with note "manual entry"
- User sends text instead of a number → bot asks for a number, offers "skip today" button
- User sends "skip" → logged as skipped, no further messages
- Value > 30% different from last log → "That looks unusual — did you mean X?" confirmation before logging

---

### 5.3 Meal Logging

#### 5.3.1 Scheduled Prompts

**Prompts (default, configurable):**
| Meal | Prompt time | Nudge if no response |
|---|---|---|
| Breakfast | 09:00 | 09:45 |
| Lunch | 12:30 | 13:15 |
| Snack | 15:30 | 16:15 |
| Dinner | 19:00 | 19:45 |

**Flow (photo log):**
1. Bot: "Time to log [meal]! Send a photo, describe it, or pick a regular."
2. User sends photo.
3. Bot calls `estimate_meal(photo, context={daily_targets, already_logged_today})`.
4. If LLM is confident: "Estimated: Grilled chicken + rice + salad — ~520 kcal, 45g protein, 52g carbs, 8g fat. Does that look right?" with [✓ Log it] [Edit] buttons.
5. If ambiguous: bot asks ONE consolidated question: "A couple of things I'm unsure about — was that a large or small portion of rice, and did it have dressing on the salad?" User answers; bot re-estimates and confirms.
6. User confirms → bot logs and reports running totals: "Logged. Today: 920/1,800 kcal · 78/140g protein. 880 kcal and 62g protein remaining."
7. Bot checks if this meal resembles a saved regular (fuzzy match); if so, offers: "This looks like your 'Meal Prep Chicken' regular — want me to use that instead next time?"
8. Bot checks if user has logged the same description twice before without it being a regular → offers: "I've seen '[description]' a couple of times — want to save it as a regular for one-tap logging?"

**Flow (text log):**
1. User: "chicken wrap from Pret"
2. Bot estimates from text using LLM with portion context, follows same confirmation flow.

**Flow (regular meal):**
1. Prompt includes inline buttons for top 3 most recent regulars.
2. User taps a regular → logged immediately, running totals shown.
3. User can type `/regulars` to see full list.

**Flow (LLM failure):**
- On 429 / timeout: retry up to 3 times with exponential backoff (2s, 4s, 8s).
- If still failing: "Couldn't analyse this one right now — what was it roughly, and how many calories would you estimate? I'll log whatever you tell me."
- Log saved with `source = manual_fallback`.

**Missed prompt handling:**
- If no response and nudge also ignored: prompt silently dropped. No further messages for that meal slot.
- User can back-log at any time: "log lunch: pizza slice, diet coke" → bot processes normally, timestamps as the missed meal slot.

**Restaurant / travel mode:**
- `/travel on` → switches to restaurant mode. Bot acknowledges and explains weekly budget mode.
- All meals that day: bot estimates but with lower confidence threshold, no judgement comments.
- `/travel off` → back to normal mode.
- Restaurant-mode days are flagged in the weekly review; calorie variance is excluded from adherence scoring.

#### 5.3.2 Regulars Library

- `/regulars` → shows list of saved regulars with [Log now] [Edit] [Delete] per item.
- `/addfood <name>` → guided flow to add a regular: name, calories, protein, carbs, fat.
- Regulars can be edited via conversation: "update my meal prep chicken to 540 calories."
- Maximum 30 regulars (practical limit for inline button UX).

---

### 5.4 Workout Tracking

#### 5.4.1 Morning Prescription

**Trigger:** 07:35 on Upper (Tue), Lower (Thu), Pilates (Sun) days (default, after weigh-in response or after 5-minute grace period).

**Flow:**
1. Bot sends the day's programme: each exercise with target sets × reps × weight, based on last logged performance.
2. Progression rules (deterministic, not LLM):
   - If all sets hit target reps last session → +2.5 kg next session (or +1 rep if bodyweight/band)
   - If any set failed → same weight/reps
   - If same target failed two sessions running → deload: −10%, note "Deload week for [exercise]"
3. Pilates Sunday: "Pilates today — I'll check in tonight."

**Edge cases:**
- First session ever → use default starting weights (prompted during goal setup or defaulted to conservative values)
- User amends programme via `/programme` → next prescription uses updated programme

#### 5.4.2 Evening Logging

**Trigger:** 20:30 on workout days (configurable). Nudge at 21:15.

**Flow:**
1. Bot: "How did training go?" with [Done — log it] [Skipped] [Custom] buttons.
2. [Done — log it]: Bot sends pre-filled last session's numbers as inline buttons per exercise: "Hip Thrust: 80×10, 80×10, 80×9 — same as last time?" with [✓ Same] [Edit reps] [Edit weight] per exercise.
3. User confirms each exercise (can go fast by tapping ✓ through all) or edits inline.
4. After all confirmed: "Great session. 3/3 workouts this week. Progressive overload applied to [Hip Thrust, Leg Press]."
5. [Skipped]: Logged as skipped with optional reason.
6. [Custom]: User types freeform, e.g. "hip thrust 80×10,10,9 leg press 100×12,12,10" → bot parses and confirms.
7. Pilates: just [Done] / [Skipped] buttons.

**No response:**
- One nudge at 21:15. If no response, logged as unknown. Weekly review notes the gap.

#### 5.4.3 `/liftchart <exercise>`

- Bot generates a line chart: sessions on x-axis, working weight (or total volume) on y-axis.
- Sends as PNG image in chat.

#### 5.4.4 `/programme`

- Shows current programme as structured list.
- User can say "replace hip thrust with cable pull-through on lower day" → bot parses, confirms, and persists.
- "Change lower day to Wednesday" → bot updates schedule, confirms.

---

### 5.5 Sunday Weekly Review

**Trigger:** 19:30 Sunday (configurable). Review covers the Mon–Sun week just completed.

**Flow (sequential, one section at a time):**

**Section 1 — Measurements:**
1. Bot: "Time for your weekly check-in. Let's do measurements first."
2. Bot asks for each of the 6 measurements in turn (waist, hips, glutes, arms, chest, thighs). Each prompt has a [Skip this one] button.
3. All 6 are asked every week; any can be individually skipped without penalty.
4. Bot shows deltas vs last week: "Waist: 74 cm (−0.5 cm). Hips: 96 cm (no change)." Skipped measurements show as "—".

**Section 2 — Progress photos:**
1. Bot: "Any progress photos? [Send photos] [Skip]"
2. If photos sent: bot accepts up to 3 (front/side/back), stores with date metadata.
3. Monthly trigger (if ≥ 28 days since last comparison): bot retrieves matching angles from 4 weeks and 12 weeks ago; generates side-by-side collage and sends it. "Here's your 4-week comparison."

**Section 3 — Weekly review stats:**
Bot compiles and sends:
```
Week ending [date] — [X weeks to wedding, March 2027]

Weight:      Trend [X] kg  (target rate: −0.3 kg/wk, actual: [Y])
Calories:    [X]% adherence avg ([Y] kcal/day vs [Z] target)
Protein:     [X]% adherence avg
Workouts:    [X/3] completed
Steps:       [X] avg/day (target [Y])
```
(Restaurant-mode days excluded from calorie/protein adherence)

**Section 4 — Adaptive coaching (if triggered):**
Triggers (checked in this priority order):
1. Poor adherence (< 70% calorie or protein for ≥ 2 weeks) → address adherence first, not calories
2. Trend weight stalled vs target for 2–3 weeks AND adherence ≥ 80% → suggest calorie or steps adjustment
3. Trend weight moving faster than target by > 0.2 kg/week for 2 weeks → suggest small increase

Bot explains reasoning and proposes a specific change: "Your trend weight has barely moved for 3 weeks and adherence has been solid. I'd suggest dropping daily calories by 100 kcal (1,700 → 1,600). Should I update your target? [Yes, update] [Not yet]"

On confirmation: target updated, bot confirms new target, logs the change.

**Edge cases:**
- User doesn't start the review by 21:00 → send a reminder. If no response by 22:00, mark review as skipped, carry stats forward.
- User abandons mid-review → save progress, offer to resume next time `/review` is sent.

---

### 5.6 Steps

**Flow:**
1. 21:30 prompt: "How many steps today?"
2. User replies with number → logged.
3. If dinner is still pending at 21:30, steps question is appended to the dinner nudge.

**Edge cases:**
- No response → logged as unknown; weekly review notes gaps.
- Webhook from Health Auto Export → auto-logged without prompt (see §7.2).

---

### 5.7 Re-engagement (48-hour Silence)

**Trigger:** 48 hours with no message from user.

**Flow:**
1. Bot sends **one** message: "Hey — you've been quiet for a couple of days. Should I pause prompts for a while, switch to a lighter daily check-in, or just keep going as normal? [Pause 1 week] [Lighter mode] [Keep going]"
2. [Pause 1 week] → all scheduled prompts suspended for 7 days; bot sends a reminder when they resume.
3. [Lighter mode] → only weigh-in + Sunday review remain active; all meal and workout prompts suspended until user reactivates.
4. [Keep going] → no change.
5. No response to re-engagement message → no further re-engagement messages (not escalated).

---

### 5.8 `/settings`

Configurable via conversation, no code changes required:

| Setting | Default | Example command |
|---|---|---|
| Weigh-in time | 07:30 | "Move my weigh-in to 8am" |
| Meal prompt times | 09:00 / 12:30 / 15:30 / 19:00 | "Move dinner prompt to 7:30pm" |
| Nudge delay | 45 min | "Change nudge delay to 30 minutes" |
| Workout days | Tue / Thu / Sun | "Move lower day to Wednesday" |
| Evening workout check-in | 20:30 | "Move workout log to 9pm" |
| Steps prompt | 21:30 | "Move steps check to 10pm" |
| Sunday review | 19:30 | "Move weekly review to 7pm" |
| Measurements to track | All 6 | "Remove chest from my measurements" |

Bot confirms every settings change before applying.

---

### 5.9 `/weightchart`

- Generates PNG: scatter of daily weights, 7-day EMA trend line, target rate of change reference line.
- Annotations: date range, current trend weight, target weight.
- Sent as image in chat.

---

## 6. Data Flows Summary

```
User message
    │
    ├── Photo → LLM vision (estimate_meal) → calorie/macro estimate → confirm → DB log
    ├── Text → LLM chat (interpret) → structured log → DB
    ├── Number (weight/steps) → parse → DB log
    └── Command → handler → DB read/write → formatted response

Scheduler (APScheduler)
    │
    ├── Daily: weigh-in, 4× meal prompts + nudges, steps, workout prescription + check-in
    └── Weekly: Sunday review
```

---

## 7. External Integrations

### 7.1 Telegram Bot API
- Webhook mode (production) / polling mode (local dev)
- Bot must be locked to `ALLOWED_USER_ID`; any other sender receives "This bot is private."
- Inline keyboard buttons used for any multi-choice response

### 7.2 Health Auto Export Webhook (stub in Phase 1, live in Phase 5)

**Endpoint:** `POST /webhook/health`

**Expected JSON shape (Health Auto Export format):**
```json
{
  "data": {
    "metrics": [
      {
        "name": "body_mass",
        "units": "kg",
        "data": [
          { "date": "2025-06-09 07:14:23 +0100", "qty": 72.4 }
        ]
      },
      {
        "name": "step_count",
        "units": "count",
        "data": [
          { "date": "2025-06-08 23:59:00 +0100", "qty": 9432 }
        ]
      }
    ]
  }
}
```

**Behaviour:**
- Validate HMAC signature (shared secret in env var `HEALTH_WEBHOOK_SECRET`).
- Parse and upsert weight and step records by date.
- If a weight was already manually logged for that date, webhook value wins only if `source = auto` and there is no `source = manual` entry.
- Does not send a Telegram message (silent ingest).

### 7.3 Gemini API

- Model: `gemini-2.5-flash` (configurable via `LLM_MODEL` env var)
- Two call types: `estimate_meal(image_bytes, context)` and `chat(messages)`
- Rate limit handling: retry with backoff on 429, fall back to manual entry prompt
- Quota guard: track daily call count in DB; if approaching 200/day, skip proactive LLM calls and rely on manual entry

---

## 8. Notifications & Message Design Principles

1. **One question at a time** — never ask two things in a single message.
2. **Pre-fill defaults** — every prompt that expects a number should show the previous value or a sensible default.
3. **Inline buttons for binary / small-choice decisions** — text input only for free-form data.
4. **Trend, not day** — weight commentary always references the 7-day EMA.
5. **Celebration without guilt** — positive framing; no language implying failure or shame for missed logs.
6. **Brevity** — running totals in two lines maximum; weekly review in a structured block, not paragraphs.
7. **Wedding framing** — every Sunday review closes with weeks remaining to March 2027.

---

## 9. Acceptance Criteria (per Phase)

Detailed in TECH_DESIGN.md §5.
