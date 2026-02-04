import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Numeric, ForeignKey
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from app.database import Base


class Prediction(Base):
    __tablename__ = "predictions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id = Column(String(50), ForeignKey("patients.patient_id", ondelete="CASCADE"), nullable=False, index=True)
    model_type = Column(String(50), nullable=False)  # aki_risk, deterioration, readmission
    model_version = Column(String(20), default="1.0")
    score = Column(Numeric(5, 4), nullable=False)  # 0.0000 to 1.0000
    risk_level = Column(String(20), nullable=False)  # low, moderate, high, critical
    factors = Column(JSONB, default=lambda: [])  # Contributing factors
    recommendations = Column(JSONB, default=lambda: [])  # Suggested actions
    input_data = Column(JSONB, default=lambda: {})  # Data used for prediction
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    expires_at = Column(DateTime, nullable=True)
    
    # Relationships
    patient = relationship("Patient", back_populates="predictions")
    
    def __repr__(self):
        return f"<Prediction {self.model_type} for {self.patient_id}: {self.risk_level}>"
    
    @property
    def is_expired(self):
        if self.expires_at:
            return datetime.utcnow() > self.expires_at
        return False


class ExportJob(Base):
    """Track export job status for async exports."""
    __tablename__ = "export_jobs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    export_type = Column(String(50), nullable=False)  # excel, csv, fhir, pdf
    status = Column(String(20), default="pending")  # pending, processing, completed, failed
    parameters = Column(JSONB, default=lambda: {})
    file_path = Column(String(255), nullable=True)
    file_size = Column(String(20), nullable=True)
    row_count = Column(String(20), nullable=True)
    error_message = Column(String(500), nullable=True)
    progress = Column(Numeric(5, 2), default=0)  # 0-100
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=True)  # Auto-delete after this time
    
    def __repr__(self):
        return f"<ExportJob {self.export_type} - {self.status}>"
