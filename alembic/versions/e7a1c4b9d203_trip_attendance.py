"""Add optional proximity attendance and review records."""
from alembic import op
import sqlalchemy as sa

revision = "e7a1c4b9d203"
down_revision = "d6e4f1a2b903"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "trip_attendance",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("trip_id", sa.Integer(), sa.ForeignKey("trips.id"), nullable=False),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
        sa.Column("reservation_id", sa.Integer(), sa.ForeignKey("reservations.id"), nullable=True),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("consent", sa.Boolean(), nullable=False),
        sa.Column("sample_count", sa.Integer(), nullable=False),
        sa.Column("first_match_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_match_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_vehicle_location_id", sa.Integer(), nullable=True),
        sa.Column("last_distance_meters", sa.Float(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("trip_id", "student_id", name="uq_trip_attendance_student"),
    )
    op.create_index("ix_trip_attendance_trip_id", "trip_attendance", ["trip_id"])
    op.create_index("ix_trip_attendance_student_id", "trip_attendance", ["student_id"])


def downgrade():
    op.drop_index("ix_trip_attendance_student_id", table_name="trip_attendance")
    op.drop_index("ix_trip_attendance_trip_id", table_name="trip_attendance")
    op.drop_table("trip_attendance")
