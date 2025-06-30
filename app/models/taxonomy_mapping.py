# app/models/taxonomy_mapping.py
from sqlalchemy import Column, String, Enum, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID, JSONB
import uuid
from .base import Base

class TaxonomyMapping(Base):
    __tablename__ = "taxonomy_mapping"

    rpid = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    factory_id = Column(String, nullable=False)
    internal_taxonomy = Column(String, nullable=False)
    factory_keyword = Column(String, nullable=False)
    mode_type = Column(Enum("auto", "manual", name="mode_type_enum"), nullable=False)
    regex_pattern = Column(JSONB, nullable=True)
    doc_type = Column(Enum("po", "wo", "other", name="doc_type_enum"), nullable=False)
    format_id = Column(String, nullable=False)

    __table_args__ = (
        UniqueConstraint('factory_id', 'internal_taxonomy', 'doc_type', 'format_id', name='taxonomy_mapping_unique_val1_k'),
    )    