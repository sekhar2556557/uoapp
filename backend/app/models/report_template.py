import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Boolean, Text, ForeignKey
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from app.database import Base


class ReportTemplate(Base):
    __tablename__ = "report_templates"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    template_type = Column(String(50), default="custom")  # custom, patient, organization, compliance
    template_config = Column(JSONB, default=lambda: {
        "columns": [],
        "filters": [],
        "groupings": [],
        "sorting": [],
        "charts": [],
        "aggregations": []
    })
    is_public = Column(Boolean, default=False)
    is_system = Column(Boolean, default=False)  # System templates cannot be deleted
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    user = relationship("User")
    scheduled_reports = relationship("ScheduledReport", back_populates="template", cascade="all, delete-orphan")
    report_runs = relationship("ReportRun", back_populates="template")
    
    def __repr__(self):
        return f"<ReportTemplate {self.name}>"


class ScheduledReport(Base):
    __tablename__ = "scheduled_reports"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    template_id = Column(UUID(as_uuid=True), ForeignKey("report_templates.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(100), nullable=False)
    schedule_cron = Column(String(50), nullable=False)  # cron expression
    timezone = Column(String(50), default="UTC")
    recipients = Column(JSONB, default=lambda: [])  # list of email addresses
    parameters = Column(JSONB, default=lambda: {})  # report parameters
    export_format = Column(String(20), default="pdf")  # pdf, excel, csv
    last_run_at = Column(DateTime, nullable=True)
    next_run_at = Column(DateTime, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    user = relationship("User")
    template = relationship("ReportTemplate", back_populates="scheduled_reports")
    runs = relationship("ReportRun", back_populates="scheduled_report", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<ScheduledReport {self.name}>"


class ReportRun(Base):
    __tablename__ = "report_runs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    scheduled_report_id = Column(UUID(as_uuid=True), ForeignKey("scheduled_reports.id", ondelete="SET NULL"), nullable=True)
    template_id = Column(UUID(as_uuid=True), ForeignKey("report_templates.id", ondelete="SET NULL"), nullable=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(20), default="pending")  # pending, processing, completed, failed
    file_path = Column(String(255), nullable=True)
    file_format = Column(String(20), nullable=True)
    file_size = Column(String(20), nullable=True)
    parameters = Column(JSONB, default=lambda: {})
    error_message = Column(Text, nullable=True)
    row_count = Column(String(20), nullable=True)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    scheduled_report = relationship("ScheduledReport", back_populates="runs")
    template = relationship("ReportTemplate", back_populates="report_runs")
    user = relationship("User")
    
    def __repr__(self):
        return f"<ReportRun {self.id} - {self.status}>"
