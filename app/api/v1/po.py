from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException, Body
from sqlalchemy.orm import Session
from uuid import uuid4, UUID
from typing import List, Dict, Any
import pdfplumber
from io import BytesIO
import re
from app.core.database import get_db
from app.models.taxonomy_mapping import TaxonomyMapping
from app.models.po_extracted_data import POExtractedData

router = APIRouter()

@router.post("/parse-po-and-map")
async def parse_po_and_map(
    factory_id: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    rpid = uuid4()

    file_bytes = await file.read()
    with pdfplumber.open(BytesIO(file_bytes)) as pdf:
        full_text = "\\n".join([page.extract_text() for page in pdf.pages if page.extract_text()])

    metadata = {}

    mappings: List[TaxonomyMapping] = db.query(TaxonomyMapping).filter_by(factory_id=factory_id).all()
    for m in mappings:
        key = m.internal_taxonomy
        if m.mode_type == "auto":
            if m.regex_pattern:
                try:
                    match = re.search(m.regex_pattern, full_text)
                    if match:
                        metadata[key] = match.group(1).strip()
                        print(f"[metadata] {key} → {metadata[key]}")
                    else:
                        print(f"[metadata] {key} → ❌ No match on pattern: {m.regex_pattern}")
                except Exception as e:
                    print(f"Regex error for {key}: {e}")
            elif m.factory_keyword:
                for line in full_text.splitlines():
                    if m.factory_keyword in line:
                        val = line.split(m.factory_keyword)[-1].strip().strip(":").strip()
                        metadata[key] = val
                        break
        elif m.mode_type == "manual":
            metadata[key] = m.factory_keyword

    flat_rows = []
    for page in pdf.pages:
        table = page.extract_table()
        if table and len(table) > 1:
            headers = None
            for row in table:
                if row and row[0] and "Color/Size" in row[0]:
                    headers = row
                    break
            if not headers:
                headers = table[0]

            print("Detected headers:", headers)

            raw_sizes = headers[1:]
            if raw_sizes and isinstance(raw_sizes[-1], str) and raw_sizes[-1].strip().lower() in {"total", "grand total"}:
                raw_sizes = raw_sizes[:-1]
            size_headers = [s.strip() if s else f"size_{i}" for i, s in enumerate(raw_sizes, start=1)]

            for row in table:
                if not row or len(row) < 2:
                    continue

                color = row[0].strip().lower() if row[0] else None
                if not color or color in {"total", "prepared by", "shipment date", "discharge port", "loading port"}:
                    continue

                for idx, size in enumerate(size_headers, start=1):
                    if idx >= len(row):
                        continue
                    qty = row[idx]
                    if qty and qty.replace(",", "").strip().isdigit():
                        flat_rows.append({
                            "color": color,
                            "Line Item Dimension 1": size,
                            **metadata,
                            "Line Item Quantity": qty.strip()
                        })
            break

    print("Final flattened structure ===>", flat_rows)

    if not flat_rows:
        raise HTTPException(status_code=400, detail="Failed to build flattened structure from table.")

    db.add(POExtractedData(
        rpid=rpid,
        factory_id=factory_id,
        map_val=flat_rows,
        creation_status="submitted"
    ))
    db.commit()

    return {
        "rpid": str(rpid),
        "line_items": flat_rows,
        "message": f"{len(flat_rows)} line items stored successfully"
    }


@router.get("/po-data/{rpid}")
def get_po_data(rpid: UUID, db: Session = Depends(get_db)):
    record = db.query(POExtractedData).filter_by(rpid=rpid).first()
    if not record:
        raise HTTPException(status_code=404, detail="PO data not found")
    return {
        "rpid": str(record.rpid),
        "creation_status": record.creation_status,
        "map_val": record.map_val
    }


@router.put("/po-data/{rpid}")
def update_po_data(rpid: UUID, updates: Dict[str, Any] = Body(...), db: Session = Depends(get_db)):
    record = db.query(POExtractedData).filter_by(rpid=rpid).first()
    if not record:
        raise HTTPException(status_code=404, detail="PO record not found")

    if "creation_status" in updates:
        record.creation_status = updates["creation_status"]
    if "map_val" in updates:
        record.map_val = updates["map_val"]

    db.commit()
    db.refresh(record)
    return {
        "rpid": str(record.rpid),
        "creation_status": record.creation_status,
        "map_val": record.map_val
    }