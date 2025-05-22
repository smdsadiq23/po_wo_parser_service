from pydantic import BaseModel
from uuid import UUID
from typing import Any, Literal, Optional, List

# Pydantic input model for POST / create
class MultiMappingInput(BaseModel):
    factory_id: str
    internal_taxonomy: str  # Comma-separated
    factory_keyword: str    # Comma-separated
    mode_type: str          # Comma-separated
    regex_pattern: Optional[str] = None  # Comma-separated string input


# Pydantic model for single record read/write
class MappingOutput(BaseModel):
    internal_taxonomy: Optional[str] = None
    factory_keyword: Optional[str] = None
    mode_type: Optional[Literal["auto", "manual"]] = None
    regex_pattern: Optional[str] = None  # Single regex per record


class PODetailsCreate(BaseModel):
    factory_id: str
    creation_status: Literal["submitted", "processed"]


class PODetailsOut(BaseModel):
    rpid: UUID
    factory_id: str
    creation_status: Literal["submitted", "processed"]


# Pydantic schema for POExtractedData
class POExtractedDataSchema(BaseModel):
    rpid: UUID
    factory_id: str
    map_key: str
    map_value: Any
    po_id: str

    class Config:
        from_attributes = True
