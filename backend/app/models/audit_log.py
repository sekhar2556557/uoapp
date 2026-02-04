import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Text, ForeignKey
from sqlalchemy.dialects.postgresql import UUID, JSONB
from app.database import Base


class AuditLog(Base):
    __tablename__ = "audit_logs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action = Column(String(50), nullable=False)  # view, export, create, update, delete, login, logout
    resource_type = Column(String(50), nullable=False)  # patient, measurement, alert, report, etc.
    resource_id = Column(String(100), nullable=True)
    details = Column(JSONB, default=lambda: {})
    ip_address = Column(String(45), nullable=True)  # IPv4 or IPv6
    user_agent = Column(Text, nullable=True)
    session_id = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    
    def __repr__(self):
        return f"<AuditLog {self.action} on {self.resource_type}>"


class AnalyticsDaily(Base):
    """Pre-aggregated daily analytics for performance."""
    __tablename__ = "analytics_daily"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    date = Column(DateTime, nullable=False, index=True)
    organization_id = Column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True)
    metrics = Column(JSONB, default=lambda: {
        "patient_count": 0,
        "measurement_count": 0,
        "total_input_ml": 0,
        "total_output_ml": 0,
        "avg_balance_ml": 0,
        "alert_count_green": 0,
        "alert_count_amber": 0,
        "alert_count_red": 0,
        "aki_risk_count": 0,
        "avg_confidence_score": 0,
        "unique_patients": 0,
        "measurements_by_type": {},
        "measurements_by_color": {},
        "alerts_by_type": {}
    })
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f"<AnalyticsDaily {self.date}>"
