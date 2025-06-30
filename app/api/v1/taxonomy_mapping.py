from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from uuid import UUID, uuid4
from typing import List
from app.core.database import get_db
from app.models.taxonomy_mapping import TaxonomyMapping 
from app.models.schemas import MultiMappingInput, BaseResponse, MappingGet, MappingPut
from app.auth.dependencies import get_current_user

router = APIRouter()

@router.post("/", response_model=dict)
def create_multi_mapping(payload: MultiMappingInput, db: Session = Depends(get_db), user_id: str = Depends(get_current_user)):
    created = []

    for item in payload.data:
        row = TaxonomyMapping(
            rpid=uuid4(),
            factory_id=payload.factory_id,
            internal_taxonomy=item.internal_taxonomy,
            factory_keyword=item.factory_keyword,
            mode_type=item.mode_type,
            regex_pattern=item.regex_pattern,
            doc_type=payload.doc_type,
            format_id=payload.format_id
        )
        db.add(row)
        created.append({
            "internal_taxonomy": item.internal_taxonomy,
            "factory_keyword": item.factory_keyword,
            "mode_type": item.mode_type,
            "regex_pattern": item.regex_pattern
        })

    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        # Optional: check if it's due to the unique constraint
        raise HTTPException(
            status_code=400,
            detail="Duplicate mapping already exists for given factory_id, internal_taxonomy, doc_type and format_id."
        )

    return {"code": 1200, "message": f"{len(created)} mappings created", "data": created}

@router.get("/list-format_ids/{factory_id}/{doc_type}", response_model=MappingGet)
def list_format_ids(
    factory_id: str,
    doc_type: str,
    db: Session = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    format_ids = (
        db.query(TaxonomyMapping.format_id)
        .filter_by(factory_id=factory_id, doc_type=doc_type)
        .distinct()
        .all()
    )
    formats = [row.format_id for row in format_ids]
    return {
        "code": 1200,
        "format_ids": formats
    }

@router.get("/{factory_id}/{doc_type}/{format_id}", response_model=BaseResponse)
def get_factory_mappings(factory_id: str, doc_type:str, format_id:str, db: Session = Depends(get_db), user_id: str = Depends(get_current_user)):
    data = db.query(TaxonomyMapping).filter_by(factory_id=factory_id, doc_type=doc_type, format_id=format_id).all()

    return {
        "code": 1200,
        "data": data
    }

@router.put("/{factory_id}/{rpid}", response_model=MappingPut)
def update_mapping(factory_id: str, rpid: UUID, data: MappingPut, db: Session = Depends(get_db), user_id: str = Depends(get_current_user)):
    mapping = db.query(TaxonomyMapping).filter_by(factory_id=factory_id, rpid=rpid).first()
    if not mapping:
        raise HTTPException(status_code=404, detail="Mapping not found")

    update_data = data.dict(exclude_unset=True) 

    for key, value in update_data.items():
        setattr(mapping, key, value)

    db.commit()
    db.refresh(mapping)
    return mapping

@router.delete("/{factory_id}/{rpid}")
def delete_mapping(factory_id: str, rpid: UUID, db: Session = Depends(get_db), user_id: str = Depends(get_current_user)):
    mapping = db.query(TaxonomyMapping).filter_by(factory_id=factory_id, rpid=rpid).first()
    if not mapping:
        raise HTTPException(status_code=404, detail="Mapping not found")
    db.delete(mapping)
    db.commit()
    return {"code": 1200, "detail": "Mapping deleted successfully"}
