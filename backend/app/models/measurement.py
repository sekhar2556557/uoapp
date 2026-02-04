import uuid
from datetime import datetime, date
from sqlalchemy import Column, String, DateTime, Boolean, Numeric, Text, Date, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.database import Base


class Measurement(Base):
    __tablename__ = "measurements"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    patient_id = Column(String(50), nullable=False, index=True)
    measurement_type = Column(String(20), nullable=False)  # urine_output, fluid_input
    volume_ml = Column(Numeric(10, 2), nullable=False)
    color_code = Column(String(20), nullable=True)  # pale_straw, transparent_yellow, dark_yellow, amber, orange, brown
    container_type = Column(String(50), nullable=True)  # measuring_cup, urinal, bedpan, catheter_bag
    image_path = Column(String(255), nullable=True)
    confidence_score = Column(Numeric(5, 2), nullable=True)
    aruco_calibrated = Column(Boolean, default=False)
    notes = Column(Text, nullable=True)
    measured_at = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    user = relationship("User", back_populates="measurements")
    
    def __repr__(self):
        return f"<Measurement {self.id} - {self.measurement_type}: {self.volume_ml}ml>"


class FluidBalance(Base):
    __tablename__ = "fluid_balance"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    patient_id = Column(String(50), nullable=False, index=True)
    date = Column(Date, nullable=False, default=date.today)
    total_input_ml = Column(Numeric(10, 2), default=0)
    total_output_ml = Column(Numeric(10, 2), default=0)
    balance_ml = Column(Numeric(10, 2), default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    user = relationship("User", back_populates="fluid_balances")
    
    def __repr__(self):
        return f"<FluidBalance {self.patient_id} - {self.date}: {self.balance_ml}ml>"
