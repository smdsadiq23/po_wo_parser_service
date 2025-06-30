from pydantic import BaseModel
from uuid import UUID
from typing import Any, Literal, Optional, List
from datetime import datetime

# Pydantic input model for POST / create
class MappingItem(BaseModel):
    internal_taxonomy: str
    factory_keyword: str
    mode_type: Literal["auto", "manual"]
    regex_pattern: Optional[List[Optional[str]]] = None   


class MultiMappingInput(BaseModel):
    factory_id: str
    doc_type: Literal["po", "wo", "other"]
    format_id: str
    data: List[MappingItem]


# Pydantic model for single record read/write
class MappingOutput(BaseModel):
    rpid: Optional[UUID] = None
    internal_taxonomy: Optional[str] = None
    factory_keyword: Optional[str] = None
    mode_type: Optional[str] = None
    regex_pattern: Optional[List[str]] = None 
    

class BaseResponse(BaseModel):
    code: int = 1200
    data: List[MappingOutput]


class MappingGet(BaseModel):
    code: int = 1200
    format_ids: List[str]


class MappingPut(BaseModel):
    code: int=1200
    internal_taxonomy: Optional[str] = None
    factory_keyword: Optional[str] = None
    mode_type: Optional[str] = None
    regex_pattern: Optional[List[Optional[str]]] = None   


# # Final schema for POExtractedData
class ExtractedDataSchema(BaseModel):
    rpid: UUID
    factory_id: str
    map_value: Any
    creation_status: Literal["submitted", "processed"]
    doc_type: Literal["po", "wo", "other"]
    doc_name: str | None = None 
    created_on: datetime 
    format_id: str

    class Config:
        from_attributes = True

