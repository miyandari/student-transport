from sqlalchemy import Column, Integer, Boolean, Float, DateTime, ForeignKey, String, UniqueConstraint
from app.database import Base


class TripAttendance(Base):
    __tablename__ = "trip_attendance"
    id = Column(Integer, primary_key=True)
    trip_id = Column(Integer, ForeignKey("trips.id"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    reservation_id = Column(Integer, ForeignKey("reservations.id"), nullable=True)
    status = Column(String(24), nullable=False, default="observing")
    consent = Column(Boolean, nullable=False, default=False)
    sample_count = Column(Integer, nullable=False, default=0)
    first_match_at = Column(DateTime(timezone=True), nullable=True)
    last_match_at = Column(DateTime(timezone=True), nullable=True)
    last_vehicle_location_id = Column(Integer, nullable=True)
    last_distance_meters = Column(Float, nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint("trip_id", "student_id", name="uq_trip_attendance_student"),)
