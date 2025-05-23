from sqlalchemy import Column, String
from sqlalchemy.dialects.postgresql import UUID
from app.core.database import Base
import uuid

class POParsingConfig(Base):
    __tablename__ = "po_parsing_config"

    rpid = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    factory_id = Column(String, nullable=False)
    config_key = Column(String, nullable=False)
    config_value = Column(String, nullable=False)
