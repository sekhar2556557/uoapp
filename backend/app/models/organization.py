import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from app.database import Base


class Organization(Base):
    __tablename__ = "organizations"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False)
    type = Column(String(50), nullable=False)  # hospital, clinic, ward, unit
    parent_id = Column(UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=True)
    settings = Column(JSONB, default=lambda: {})
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    parent = relationship("Organization", remote_side=[id], backref="children")
    patients = relationship("Patient", back_populates="organization")
    
    def __repr__(self):
        return f"<Organization {self.name} ({self.type})>"
