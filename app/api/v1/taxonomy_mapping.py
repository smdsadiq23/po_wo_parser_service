from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID, uuid4
from typing import List
from app.core.database import get_db
from app.models.taxonomy_mapping import TaxonomyMapping 
from app.models.schemas import MultiMappingInput, MappingOutput
from app.auth.dependencies import get_current_user

router = APIRouter()

@router.post("/", response_model=dict)
def create_multi_mapping(payload: MultiMappingInput, db: Session = Depends(get_db), user_id: str = Depends(get_current_user)):
    internal_taxonomies = [v.strip() for v in payload.internal_taxonomy.split(",")]
    factory_keywords = [v.strip() for v in payload.factory_keyword.split(",")]
    mode_types = [v.strip() for v in payload.mode_type.split(",")]
    regex_patterns = payload.regex_pattern if payload.regex_pattern else [None] * len(internal_taxonomies)

    if not (len(internal_taxonomies) == len(factory_keywords) == len(mode_types) == len(regex_patterns)):
        raise HTTPException(
            status_code=400,
            detail="Mismatch in number of values for internal_taxonomy, factory_keyword, mode_type, and regex_pattern"
        )

    created = []
    for i in range(len(internal_taxonomies)):
        row = TaxonomyMapping(
            rpid=uuid4(),            
            factory_id=payload.factory_id,
            internal_taxonomy=internal_taxonomies[i],
            factory_keyword=factory_keywords[i],
            mode_type=mode_types[i],
            regex_pattern=regex_patterns[i],
            doc_type=payload.doc_type
        )
        db.add(row)
        created.append({
            "internal_taxonomy": internal_taxonomies[i],
            "factory_keyword": factory_keywords[i],
            "mode_type": mode_types[i],
            "regex_pattern": regex_patterns[i]
        })

    db.commit()
    return {"message": f"{len(created)} mappings created", "data": created}

@router.get("/{factory_id}/{doc_type}", response_model=List[MappingOutput])
def get_factory_mappings(factory_id: str, doc_type:str, db: Session = Depends(get_db), user_id: str = Depends(get_current_user)):
    return db.query(TaxonomyMapping).filter_by(factory_id=factory_id, doc_type=doc_type).all()

@router.put("/{factory_id}/{rpid}", response_model=MappingOutput)
def update_mapping(factory_id: str, rpid: UUID, data: MappingOutput, db: Session = Depends(get_db), user_id: str = Depends(get_current_user)):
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
    return {"detail": "Mapping deleted successfully"}
