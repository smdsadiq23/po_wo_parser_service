from pydantic import BaseModel
from uuid import UUID
from typing import Any, Literal, Optional, List

# Pydantic input model for POST / create
class MultiMappingInput(BaseModel):
    factory_id: str
    internal_taxonomy: str  # Comma-separated
    factory_keyword: str    # Comma-separated
    mode_type: str          # Comma-separated
    regex_pattern: Optional[List[Optional[str]]] = None


# Pydantic model for single record read/write
class MappingOutput(BaseModel):
    rpid: Optional[UUID] = None
    internal_taxonomy: Optional[str] = None
    factory_keyword: Optional[str] = None
    mode_type: Optional[Literal["auto", "manual"]] = None
    regex_pattern: Optional[List[Optional[str]]] = None


# Final schema for POExtractedData
class POExtractedDataSchema(BaseModel):
    rpid: UUID
    factory_id: str
    map_value: Any
    creation_status: Literal["submitted", "processed"]

    class Config:
        from_attributes = True
