"""Initial schema

Revision ID: 001
Revises:
Create Date: 2026-06-10
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("telegram_id", sa.Integer, unique=True, nullable=False),
        sa.Column("height_cm", sa.Float),
        sa.Column("age", sa.Integer),
        sa.Column("biological_sex", sa.String(10)),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    op.create_table(
        "goals",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("calories_daily", sa.Integer, nullable=False),
        sa.Column("protein_g", sa.Integer, nullable=False),
        sa.Column("carbs_g", sa.Integer, nullable=False),
        sa.Column("fat_g", sa.Integer, nullable=False),
        sa.Column("workouts_per_week", sa.Integer, nullable=False, server_default="3"),
        sa.Column("steps_daily", sa.Integer, nullable=False, server_default="8000"),
        sa.Column("weight_change_rate", sa.Float, nullable=False),
        sa.Column("effective_from", sa.Date, nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    op.create_table(
        "goal_history",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("goals_json", sa.Text, nullable=False),
        sa.Column("reason", sa.Text),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    op.create_table(
        "weight_logs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("logged_at", sa.DateTime, nullable=False),
        sa.Column("weight_kg", sa.Float, nullable=False),
        sa.Column("source", sa.String(20), nullable=False, server_default="manual"),
        sa.Column("trend_kg", sa.Float),
        sa.Column("notes", sa.Text),
    )
    op.create_table(
        "regular_meals",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("calories", sa.Integer, nullable=False),
        sa.Column("protein_g", sa.Float, nullable=False),
        sa.Column("carbs_g", sa.Float, nullable=False),
        sa.Column("fat_g", sa.Float, nullable=False),
        sa.Column("use_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="1"),
    )
    op.create_table(
        "meal_logs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("meal_type", sa.String(20), nullable=False),
        sa.Column("logged_at", sa.DateTime, nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("calories", sa.Integer),
        sa.Column("protein_g", sa.Float),
        sa.Column("carbs_g", sa.Float),
        sa.Column("fat_g", sa.Float),
        sa.Column("photo_path", sa.Text),
        sa.Column("regular_id", sa.Integer, sa.ForeignKey("regular_meals.id")),
        sa.Column("source", sa.String(20), nullable=False, server_default="text"),
        sa.Column("mode", sa.String(20), nullable=False, server_default="normal"),
        sa.Column("llm_confidence", sa.Float),
        sa.Column("notes", sa.Text),
    )
    op.create_table(
        "exercises",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="1"),
        sa.Column("notes", sa.Text),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    op.create_table(
        "programme_entries",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("workout_type", sa.String(20), nullable=False),
        sa.Column("exercise_id", sa.Integer, sa.ForeignKey("exercises.id"), nullable=False),
        sa.Column("sort_order", sa.Integer, nullable=False),
        sa.Column("default_sets", sa.Integer, nullable=False, server_default="3"),
        sa.Column("default_reps", sa.Integer, nullable=False, server_default="10"),
        sa.Column("starting_weight_kg", sa.Float, nullable=False, server_default="20.0"),
        sa.Column("progression_kg", sa.Float, nullable=False, server_default="2.5"),
        sa.Column("lower_alternates", sa.Boolean, nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="1"),
    )
    op.create_table(
        "workouts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("scheduled_date", sa.Date, nullable=False),
        sa.Column("workout_type", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="scheduled"),
        sa.Column("notes", sa.Text),
        sa.Column("logged_at", sa.DateTime),
    )
    op.create_table(
        "workout_sets",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("workout_id", sa.Integer, sa.ForeignKey("workouts.id"), nullable=False),
        sa.Column("exercise_id", sa.Integer, sa.ForeignKey("exercises.id"), nullable=False),
        sa.Column("set_number", sa.Integer, nullable=False),
        sa.Column("target_reps", sa.Integer, nullable=False),
        sa.Column("target_weight", sa.Float, nullable=False),
        sa.Column("actual_reps", sa.Integer),
        sa.Column("actual_weight", sa.Float),
        sa.Column("completed", sa.Boolean),
    )
    op.create_table(
        "measurements",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("measured_at", sa.Date, nullable=False),
        sa.Column("measurement", sa.String(20), nullable=False),
        sa.Column("value_cm", sa.Float, nullable=False),
    )
    op.create_table(
        "progress_photos",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("taken_at", sa.Date, nullable=False),
        sa.Column("angle", sa.String(10), nullable=False),
        sa.Column("file_path", sa.Text, nullable=False),
    )
    op.create_table(
        "step_logs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("logged_date", sa.Date, nullable=False),
        sa.Column("steps", sa.Integer, nullable=False),
        sa.Column("source", sa.String(20), nullable=False, server_default="manual"),
        sa.UniqueConstraint("user_id", "logged_date", "source"),
    )
    op.create_table(
        "settings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("key", sa.String(50), nullable=False),
        sa.Column("value", sa.Text, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
        sa.UniqueConstraint("user_id", "key"),
    )
    op.create_table(
        "conversation_state",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, unique=True),
        sa.Column("flow", sa.String(50), nullable=False),
        sa.Column("step", sa.String(50), nullable=False),
        sa.Column("data_json", sa.Text),
        sa.Column("updated_at", sa.DateTime, nullable=False),
    )
    op.create_table(
        "llm_usage_log",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("call_type", sa.String(30), nullable=False),
        sa.Column("called_at", sa.DateTime, nullable=False),
        sa.Column("success", sa.Boolean, nullable=False),
        sa.Column("error_code", sa.String(20)),
    )


def downgrade() -> None:
    for table in (
        "llm_usage_log", "conversation_state", "settings", "step_logs",
        "progress_photos", "measurements", "workout_sets", "workouts",
        "programme_entries", "exercises", "meal_logs", "regular_meals",
        "weight_logs", "goal_history", "goals", "users",
    ):
        op.drop_table(table)
