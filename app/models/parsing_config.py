from sqlalchemy import Column, String, Enum, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from app.core.database import Base
import uuid

class ParsingConfig(Base):
    __tablename__ = "parsing_config"

    rpid = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)    
    factory_id = Column(String, nullable=False)
    config_key = Column(String, nullable=False)
    config_value = Column(String, nullable=False)
    doc_type = Column(Enum("po", "wo", "other", name="doc_type_enum"), nullable=False)
    format_id = Column(String, nullable=False)

    __table_args__ = (
        UniqueConstraint('factory_id', 'config_key', 'config_value', 'doc_type', 'format_id', name='po_parsing_config_unique_val1_k'),
    ) 