"""Add immutable route snapshot to trips when they start."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "c4d8e2a71f90"
down_revision: Union[str, Sequence[str], None] = "a71c9e4d2b60"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "trips",
        sa.Column("route_snapshot", sa.JSON(), nullable=True),
    )
    op.add_column(
        "trips",
        sa.Column(
            "route_snapshot_created_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    # سفرهایی که در زمان اجرای Migration در حال حرکت هستند نیز
    # باید از همین لحظه نسخه فعلی مسیر خود را حفظ کنند.
    op.execute(
        """
        UPDATE trips AS t
        SET
            route_snapshot = json_build_object(
                'schema_version', 1,
                'route_id', r.id,
                'route_name', r.name,
                'direction', r.direction,
                'geometry_version', COALESCE(r.geometry_version, 0),
                'geometry', r.geometry,
                'stations', COALESCE(
                    (
                        SELECT json_agg(
                            json_build_object(
                                'route_station_id', rs.id,
                                'station_id', st.id,
                                'name', st.name,
                                'address', st.address,
                                'latitude', st.latitude,
                                'longitude', st.longitude,
                                'stop_order', rs.stop_order,
                                'estimated_minutes_from_start',
                                    rs.estimated_minutes_from_start,
                                'stop_duration_seconds',
                                    rs.stop_duration_seconds
                            )
                            ORDER BY rs.stop_order
                        )
                        FROM route_stations AS rs
                        JOIN stations AS st
                          ON st.id = rs.station_id
                        WHERE rs.route_id = r.id
                    ),
                    '[]'::json
                )
            ),
            route_snapshot_created_at =
                COALESCE(t.actual_departure_time, CURRENT_TIMESTAMP)
        FROM services AS svc
        JOIN routes AS r
          ON r.id = svc.route_id
        WHERE t.service_id = svc.id
          AND t.status = 'in_progress'
        """
    )


def downgrade() -> None:
    op.drop_column("trips", "route_snapshot_created_at")
    op.drop_column("trips", "route_snapshot")
