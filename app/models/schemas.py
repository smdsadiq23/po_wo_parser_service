from pydantic import BaseModel
from uuid import UUID
from typing import Any, Literal, Optional, List

# Pydantic input model for POST / create
class MultiMappingInput(BaseModel):
    factory_id: str
    internal_taxonomy: str
    factory_keyword: str
    mode_type: Literal["auto", "manual"]
    regex_pattern: Optional[List[Optional[str]]] = None
    doc_type: Literal["po", "wo", "other"]


# Pydantic model for single record read/write
class MappingOutput(BaseModel):
    rpid: Optional[UUID] = None
    internal_taxonomy: Optional[str] = None
    factory_keyword: Optional[str] = None
    mode_type: Optional[Literal["auto", "manual"]] = None
    regex_pattern: Optional[List[Optional[str]]] = None

# # Final schema for POExtractedData
class ExtractedDataSchema(BaseModel):
    rpid: UUID
    factory_id: str
    map_value: Any
    creation_status: Literal["submitted", "processed"]
    doc_type: Literal["po", "wo", "other"]

    class Config:
        from_attributes = True
