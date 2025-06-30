from sqlalchemy import Column, String, JSON, Enum, DateTime
from sqlalchemy.dialects.postgresql import UUID
import uuid
from datetime import datetime, timezone
from .base import Base

class ExtractedData(Base):
    __tablename__ = "extracted_data"

    rpid = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    factory_id = Column(String, nullable=False)
    # map_key = Column(String, nullable=False)    
    map_val = Column(JSON, nullable=False)
    creation_status = Column(Enum("submitted", "processed", name="po_creation_status_enum"), nullable=False)
    doc_type = Column(Enum("po", "wo", "other", name="doc_type_enum"), nullable=False)
    doc_name = Column(String, nullable=False) 
    created_on = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    format_id = Column(String, nullable=False) 