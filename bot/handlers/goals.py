"""
/goals ConversationHandler — full goal + programme setup.
States: WEIGHT → RATE → CALORIE [→ CALC_HEIGHT → CALC_AGE → CALC_SEX] →
        PROTEIN → MACROS → WORKOUTS → STEPS → UPPER_EX → LOWER_EX
        [→ LOWER_CONFLICT] → CONFIRM
"""
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ContextTypes,
    ConversationHandler,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
)
from db.session import get_session
from db.queries import get_active_goal, save_goal, save_programme, update_user_profile
from utils import (
    parse_weight, parse_float, parse_int, parse_ratio, parse_exercises,
    calculate_tdee, calorie_macro_check,
)

logger = logging.getLogger(__name__)

(
    WEIGHT, RATE, CALORIE, CALC_HEIGHT, CALC_AGE, CALC_SEX,
    PROTEIN, MACROS, WORKOUTS, STEPS, UPPER_EX, LOWER_EX,
    LOWER_CONFLICT, CONFIRM,
) = range(14)

_KEY = "goals_data"


def _d(context: ContextTypes.DEFAULT_TYPE) -> dict:
    if _KEY not in context.user_data:
        context.user_data[_KEY] = {}
    return context.user_data[_KEY]


# ---------------------------------------------------------------------------
# Entry
# ---------------------------------------------------------------------------

async def goals_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data[_KEY] = {}
    await update.message.reply_text(
        "Let's set up your targets. I'll ask a few questions and sense-check as we go.\n\n"
        "What's your current weight in kg?"
    )
    return WEIGHT


# ---------------------------------------------------------------------------
# Weight
# ---------------------------------------------------------------------------

async def receive_weight(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    val = parse_weight(update.message.text)
    if val is None:
        await update.message.reply_text("Please enter a weight in kg (e.g. 65.2).")
        return WEIGHT
    _d(context)["current_weight"] = val
    await update.message.reply_text(
        f"Got it — {val} kg.\n\n"
        "What's your target rate of change per week?\n"
        "Use a negative number to lose weight (e.g. -0.3 to lose 300g/week), "
        "or 0 to maintain."
    )
    return RATE


# ---------------------------------------------------------------------------
# Rate
# ---------------------------------------------------------------------------

async def receive_rate(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    val = parse_float(update.message.text)
    if val is None or not (-1.5 <= val <= 1.5):
        await update.message.reply_text(
            "Please enter a rate like -0.3 (lose 300g/week) or 0.2 (gain 200g/week)."
        )
        return RATE

    warnings = []
    if abs(val) > 0.75:
        warnings.append(
            f"That's quite aggressive ({val:+.2f} kg/week). "
            f"For recomposition, 0.3–0.5 kg/week is usually better for muscle retention."
        )

    _d(context)["rate"] = val

    warning_text = "\n\n" + "\n".join(f"Note: {w}" for w in warnings) if warnings else ""
    await update.message.reply_text(
        f"Noted — {val:+.1f} kg/week target.{warning_text}\n\n"
        "Daily calorie target? Enter a number, or type 'calculate' and I'll "
        "estimate based on your stats."
    )
    return CALORIE


# ---------------------------------------------------------------------------
# Calorie — direct entry or 'calculate' sub-flow
# ---------------------------------------------------------------------------

async def receive_calorie(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip().lower()

    # Handle confirmation of a flagged value
    if text == "yes" and "pending_calories" in _d(context):
        _d(context)["calories"] = _d(context).pop("pending_calories")
        await update.message.reply_text(
            f"Confirmed — {_d(context)['calories']} kcal/day.\n\n"
            "Protein target in grams? (Or type 'suggest' for a recommended amount.)"
        )
        return PROTEIN

    if text == "calculate":
        await update.message.reply_text("What's your height in cm?")
        return CALC_HEIGHT

    try:
        calories = int(text.replace(",", ""))
    except ValueError:
        await update.message.reply_text(
            "Please enter a calorie target (e.g. 1700) or type 'calculate'."
        )
        return CALORIE

    d = _d(context)
    tdee = None
    if all(k in d for k in ("height_cm", "age", "sex")):
        tdee = calculate_tdee(d["current_weight"], d["height_cm"], d["age"], d["sex"], d["rate"])

    warnings = calorie_macro_check(
        calories=calories,
        protein_g=d.get("protein_g", 999),
        weight_kg=d["current_weight"],
        rate_kg_per_week=d["rate"],
        tdee=tdee,
    )
    # Filter to calorie-specific warnings only
    calorie_warnings = [w for w in warnings if "kcal" in w or "1,400" in w]

    if calorie_warnings:
        d["pending_calories"] = calories
        warning_str = "\n".join(f"- {w}" for w in calorie_warnings)
        await update.message.reply_text(
            f"{warning_str}\n\nType 'yes' to keep {calories} kcal, "
            f"or enter a different target."
        )
        return CALORIE

    d["calories"] = calories
    await update.message.reply_text(
        f"{calories} kcal/day — got it.\n\n"
        "Protein target in grams? (Or type 'suggest' for a recommended amount.)"
    )
    return PROTEIN


# Calorie calculate sub-flow

async def calc_height(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    val = parse_float(update.message.text)
    if val is None or not (100 <= val <= 250):
        await update.message.reply_text("Please enter your height in cm (e.g. 165).")
        return CALC_HEIGHT
    _d(context)["height_cm"] = val
    await update.message.reply_text("And your age?")
    return CALC_AGE


async def calc_age(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    val = parse_int(update.message.text)
    if val is None or not (16 <= val <= 100):
        await update.message.reply_text("Please enter your age as a number (e.g. 28).")
        return CALC_AGE
    _d(context)["age"] = val
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("Female", callback_data="sex_female"),
        InlineKeyboardButton("Male", callback_data="sex_male"),
    ]])
    await update.message.reply_text("Female or male?", reply_markup=keyboard)
    return CALC_SEX


async def calc_sex(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    sex = query.data.removeprefix("sex_")
    _d(context)["sex"] = sex

    d = _d(context)
    calories = calculate_tdee(
        d["current_weight"], d["height_cm"], d["age"], sex, d["rate"]
    )
    d["calories"] = calories

    deficit = round(d["rate"] * 7700 / 7)
    sign = "deficit" if deficit < 0 else "surplus"
    await query.edit_message_text(
        f"Based on your stats: ~{calories} kcal/day "
        f"(includes a {abs(deficit)} kcal/day {sign} for your {d['rate']:+.1f} kg/week target).\n\n"
        "You can accept this or type a different number now.\n"
        "Protein target in grams? (Or type 'suggest'.)"
    )
    return PROTEIN


# ---------------------------------------------------------------------------
# Protein
# ---------------------------------------------------------------------------

async def receive_protein(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip().lower()
    d = _d(context)

    if text == "yes" and "pending_protein" in d:
        d["protein_g"] = d.pop("pending_protein")
        await update.message.reply_text(
            f"Confirmed — {d['protein_g']}g protein.\n\n"
            "How should I split remaining calories between carbs and fat?\n"
            "Enter a ratio like '55/45' or type 'fill' for the default 55% carbs / 45% fat."
        )
        return MACROS

    if text == "suggest":
        suggested = round(1.8 * d["current_weight"])
        d["protein_g"] = suggested
        await update.message.reply_text(
            f"Recommended for recomposition: {suggested}g protein "
            f"({1.8:.1f}g × {d['current_weight']} kg).\n\n"
            "How should I split remaining calories between carbs and fat?\n"
            "Enter a ratio like '55/45' or type 'fill' for 55% carbs / 45% fat."
        )
        return MACROS

    try:
        protein = int(text.replace(",", ""))
    except ValueError:
        await update.message.reply_text(
            "Please enter protein in grams (e.g. 120) or type 'suggest'."
        )
        return PROTEIN

    warnings = []
    if protein < 1.6 * d["current_weight"]:
        suggested = round(1.8 * d["current_weight"])
        warnings.append(
            f"That's below 1.6g/kg. For recomposition, {suggested}g+ is recommended."
        )

    if warnings:
        d["pending_protein"] = protein
        await update.message.reply_text(
            f"Note: {warnings[0]}\n\nType 'yes' to keep {protein}g, "
            f"or enter a different amount."
        )
        return PROTEIN

    d["protein_g"] = protein
    await update.message.reply_text(
        f"{protein}g protein — got it.\n\n"
        "How should I split remaining calories between carbs and fat?\n"
        "Enter a ratio like '55/45' or type 'fill' for 55% carbs / 45% fat."
    )
    return MACROS


# ---------------------------------------------------------------------------
# Macros
# ---------------------------------------------------------------------------

async def receive_macros(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    ratio = parse_ratio(update.message.text)
    if ratio is None:
        await update.message.reply_text(
            "Please enter a ratio like '55/45' or type 'fill' for the default."
        )
        return MACROS

    d = _d(context)
    carbs_pct, fat_pct = ratio
    protein_cals = d["protein_g"] * 4
    remaining = max(d["calories"] - protein_cals, 0)
    carbs_g = round(remaining * carbs_pct / 4)
    fat_g = round(remaining * fat_pct / 9)
    d["carbs_g"] = carbs_g
    d["fat_g"] = fat_g

    await update.message.reply_text(
        f"Macros set: {carbs_g}g carbs · {fat_g}g fat "
        f"({carbs_pct*100:.0f}% / {fat_pct*100:.0f}% split).\n\n"
        "Target workouts per week? (Press Enter or type 'default' for 3.)"
    )
    return WORKOUTS


# ---------------------------------------------------------------------------
# Workouts
# ---------------------------------------------------------------------------

async def receive_workouts(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    val = parse_int(update.message.text, default=3)
    if val is None or not (1 <= val <= 7):
        await update.message.reply_text(
            "Please enter a number between 1 and 7, or 'default' for 3."
        )
        return WORKOUTS
    _d(context)["workouts_per_week"] = val
    await update.message.reply_text(
        f"{val} workouts/week — noted.\n\n"
        "Daily steps target? (Type a number or 'default' for 8,000.)"
    )
    return STEPS


# ---------------------------------------------------------------------------
# Steps
# ---------------------------------------------------------------------------

async def receive_steps(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    val = parse_int(update.message.text, default=8000)
    if val is None or not (0 <= val <= 50000):
        await update.message.reply_text(
            "Please enter a step target (e.g. 8000) or 'default' for 8,000."
        )
        return STEPS
    _d(context)["steps_daily"] = val
    await update.message.reply_text(
        f"{val:,} steps/day — got it.\n\n"
        "Now let's build your Upper day (Tuesday) programme.\n"
        "List your exercises in order, comma-separated.\n"
        "Example: Bench Press, Bent-over Row, OHP, Lat Pulldown, Lateral Raise"
    )
    return UPPER_EX


# ---------------------------------------------------------------------------
# Upper exercises
# ---------------------------------------------------------------------------

async def receive_upper_ex(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    exercises = parse_exercises(update.message.text)
    if len(exercises) < 1:
        await update.message.reply_text("Please list at least one exercise.")
        return UPPER_EX

    _d(context)["upper_exercises"] = exercises
    ex_list = "\n".join(f"  {i+1}. {e}" for i, e in enumerate(exercises))
    await update.message.reply_text(
        f"Upper day ({len(exercises)} exercises):\n{ex_list}\n\n"
        "Now your Lower day (Thursday) exercises — same format.\n"
        "Note: if you list both Squat and Leg Press, I'll alternate them weekly."
    )
    return LOWER_EX


# ---------------------------------------------------------------------------
# Lower exercises
# ---------------------------------------------------------------------------

async def receive_lower_ex(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    exercises = parse_exercises(update.message.text)
    if len(exercises) < 1:
        await update.message.reply_text("Please list at least one exercise.")
        return LOWER_EX

    _d(context)["lower_exercises"] = exercises
    names_lower = {e.lower() for e in exercises}
    has_squat = any("squat" in n for n in names_lower)
    has_leg_press = any("leg press" in n for n in names_lower)

    if has_squat and has_leg_press:
        _d(context)["lower_conflict"] = True
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("Alternate weekly", callback_data="conflict_alt"),
            InlineKeyboardButton("Keep Leg Press only", callback_data="conflict_lp"),
            InlineKeyboardButton("Keep Squat only", callback_data="conflict_sq"),
        ]])
        await update.message.reply_text(
            "You've listed both Squat and Leg Press — your programme rule says they "
            "can't be in the same session. What should I do?",
            reply_markup=keyboard,
        )
        return LOWER_CONFLICT

    return await _show_confirm(update, context)


async def handle_lower_conflict(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    await query.answer()
    choice = query.data
    exercises = _d(context)["lower_exercises"]

    if choice == "conflict_lp":
        exercises = [e for e in exercises if "squat" not in e.lower()]
    elif choice == "conflict_sq":
        exercises = [e for e in exercises if "leg press" not in e.lower()]
    # "conflict_alt" — keep both, mark for alternating

    _d(context)["lower_exercises"] = exercises
    _d(context)["lower_alternates"] = (choice == "conflict_alt")

    return await _show_confirm(query, context)


# ---------------------------------------------------------------------------
# Confirm
# ---------------------------------------------------------------------------

async def _show_confirm(
    update_or_query,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    d = _d(context)
    upper = "\n".join(f"  {i+1}. {e}" for i, e in enumerate(d["upper_exercises"]))
    lower_list = d["lower_exercises"]
    if d.get("lower_alternates"):
        squat = next((e for e in lower_list if "squat" in e.lower()), "Squat")
        lp = next((e for e in lower_list if "leg press" in e.lower()), "Leg Press")
        lower_list = [f"{lp} / {squat} (alternating)" if "squat" in e.lower() or "leg press" in e.lower()
                      else e for e in lower_list]
    lower = "\n".join(f"  {i+1}. {e}" for i, e in enumerate(lower_list))

    summary = (
        f"Here's your plan:\n\n"
        f"Current weight: {d['current_weight']} kg\n"
        f"Target: {d['rate']:+.1f} kg/week\n\n"
        f"Daily targets:\n"
        f"  Calories: {d['calories']} kcal\n"
        f"  Protein:  {d['protein_g']}g\n"
        f"  Carbs:    {d['carbs_g']}g\n"
        f"  Fat:      {d['fat_g']}g\n\n"
        f"Workouts/week: {d['workouts_per_week']}\n"
        f"Steps/day:     {d['steps_daily']:,}\n\n"
        f"Upper day (Tue):\n{upper}\n\n"
        f"Lower day (Thu):\n{lower}\n\n"
        f"Pilates Sunday: done/skipped only."
    )
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("Save and start", callback_data="confirm_save"),
        InlineKeyboardButton("Start over", callback_data="confirm_restart"),
    ]])

    if hasattr(update_or_query, "edit_message_text"):
        await update_or_query.edit_message_text(summary, reply_markup=keyboard)
    else:
        await update_or_query.message.reply_text(summary, reply_markup=keyboard)
    return CONFIRM


async def handle_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    if query.data == "confirm_restart":
        context.user_data[_KEY] = {}
        await query.edit_message_text(
            "Starting over. What's your current weight in kg?"
        )
        return WEIGHT

    d = _d(context)
    try:
        async with get_session() as session:
            user_id = update.effective_user.id
            await update_user_profile(
                session, user_id,
                height_cm=d.get("height_cm"),
                age=d.get("age"),
                biological_sex=d.get("sex"),
            )
            await save_goal(
                session, user_id,
                calories=d["calories"],
                protein_g=d["protein_g"],
                carbs_g=d["carbs_g"],
                fat_g=d["fat_g"],
                workouts_per_week=d["workouts_per_week"],
                steps_daily=d["steps_daily"],
                weight_change_rate=d["rate"],
            )
            alternates_pair = None
            if d.get("lower_alternates"):
                lower_names = d["lower_exercises"]
                sq = next((e for e in lower_names if "squat" in e.lower()), None)
                lp = next((e for e in lower_names if "leg press" in e.lower()), None)
                if sq and lp:
                    alternates_pair = (sq, lp)
            await save_programme(
                session, user_id,
                upper_exercises=d["upper_exercises"],
                lower_exercises=d["lower_exercises"],
                lower_alternates_pair=alternates_pair,
            )
    except Exception:
        logger.exception("Failed to save goals for user %d", update.effective_user.id)
        await query.edit_message_text(
            "Something went wrong saving your goals. Please try /goals again."
        )
        return ConversationHandler.END

    context.user_data.pop(_KEY, None)

    await query.edit_message_text(
        "All set!\n\n"
        "What to expect each day:\n"
        "  07:30 — Morning weigh-in\n"
        "  09:00 — Breakfast log\n"
        "  12:30 — Lunch log\n"
        "  15:30 — Snack log\n"
        "  19:00 — Dinner log\n"
        "  21:30 — Step count\n\n"
        "On Tue/Thu: workout prescription at 07:35, check-in at 20:30.\n"
        "Every Sunday at 19:30: weekly review.\n\n"
        "Let's go."
    )
    return ConversationHandler.END


async def cancel_goals(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop(_KEY, None)
    await update.message.reply_text("Goal setup cancelled. Type /goals to start again.")
    return ConversationHandler.END


# ---------------------------------------------------------------------------
# Handler registration helper
# ---------------------------------------------------------------------------

def build_goals_handler(auth_filter) -> ConversationHandler:
    text = filters.TEXT & ~filters.COMMAND

    return ConversationHandler(
        entry_points=[CommandHandler("goals", goals_start, filters=auth_filter)],
        states={
            WEIGHT:         [MessageHandler(text & auth_filter, receive_weight)],
            RATE:           [MessageHandler(text & auth_filter, receive_rate)],
            CALORIE:        [MessageHandler(text & auth_filter, receive_calorie)],
            CALC_HEIGHT:    [MessageHandler(text & auth_filter, calc_height)],
            CALC_AGE:       [MessageHandler(text & auth_filter, calc_age)],
            CALC_SEX:       [CallbackQueryHandler(calc_sex, pattern="^sex_")],
            PROTEIN:        [MessageHandler(text & auth_filter, receive_protein)],
            MACROS:         [MessageHandler(text & auth_filter, receive_macros)],
            WORKOUTS:       [MessageHandler(text & auth_filter, receive_workouts)],
            STEPS:          [MessageHandler(text & auth_filter, receive_steps)],
            UPPER_EX:       [MessageHandler(text & auth_filter, receive_upper_ex)],
            LOWER_EX:       [MessageHandler(text & auth_filter, receive_lower_ex)],
            LOWER_CONFLICT: [CallbackQueryHandler(handle_lower_conflict, pattern="^conflict_")],
            CONFIRM:        [CallbackQueryHandler(handle_confirm, pattern="^confirm_")],
        },
        fallbacks=[CommandHandler("cancel", cancel_goals, filters=auth_filter)],
        persistent=True,
        name="goals_conversation",
        conversation_timeout=3600,
    )
