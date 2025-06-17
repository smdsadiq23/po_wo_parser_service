from fastapi import APIRouter, UploadFile, File, Form, Depends, Query
from sqlalchemy.orm import Session
from uuid import uuid4
import pdfplumber
from io import BytesIO
import re
from app.auth.dependencies import get_current_user
from app.core.database import get_db
from app.models.taxonomy_mapping import TaxonomyMapping
from app.models.extracted_data import ExtractedData
from fastapi.responses import StreamingResponse
from app.utils.general_utils import get_config_value, get_ignored_labels, generate_zip_file
from app.utils.wo_utils import parse_matrix_based

router = APIRouter()


@router.post("/parse-wo-and-map")
async def parse_wo_and_map(
    factory_id: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    rpid = uuid4()
    file_bytes = await file.read()

    with pdfplumber.open(BytesIO(file_bytes)) as pdf:
        full_text = "\n".join([page.extract_text() for page in pdf.pages if page.extract_text()])

    metadata = {}
    mappings = db.query(TaxonomyMapping).filter_by(factory_id=factory_id, doc_type="wo").all()

    for m in mappings:
        key = m.internal_taxonomy
        ftykey = m.factory_keyword
        if ftykey is not None:
            if m.mode_type == "auto":
                if m.regex_pattern:
                    pattern = m.regex_pattern[0] if isinstance(m.regex_pattern, list) else m.regex_pattern
                    if not isinstance(pattern, str):
                        print(f"[DEBUG] Skipping regex for {key} due to invalid pattern type: {type(pattern)}")
                        continue

                    try:
                        match = re.search(pattern, full_text)
                        if match:
                            raw_value = match.group(1).strip()
                            metadata[key] = raw_value
                    except Exception as e:
                        print(f"Regex error for {key}: {e}")
            elif m.mode_type == "manual":
                metadata[key] = m.factory_keyword

    parser_type = get_config_value(db, factory_id, "wo", "parser_type", "default")
    total_po_qty = get_config_value(db, factory_id, "wo", "total_po_qty", "0")  # You can set this in ParsingConfig

    flat_rows_dict = {}

    if parser_type == "matrix":
        ignored_labels = get_ignored_labels(db, factory_id, "wo")
        flat_rows_dict = parse_matrix_based(factory_id, pdf, db, metadata, ignored_labels, "wo", total_po_qty)
    elif parser_type == "edi":
        # For now fallback → treat as matrix if needed
        ignored_labels = get_ignored_labels(db, factory_id, "wo")
        flat_rows_dict = parse_matrix_based(factory_id, pdf, db, metadata, ignored_labels, "wo", total_po_qty)

    # Fallback if no rows found
    if not flat_rows_dict:
        flat_rows_dict = {
            "N/A": [{
                "Fty Color*": "N/A",
                "Size(dim1)*": "N/A",
                "Schedule Line Item Quantity*": metadata.get("po qty", "N/A"),
                "Total_PO Schedule Line Item Quantity*": total_po_qty
            }]
        }

    db.add(ExtractedData(
        rpid=rpid,
        factory_id=factory_id,
        map_val=flat_rows_dict,
        creation_status="submitted",
        doc_type="wo",
        doc_name=file.filename
    ))
    db.commit()

    # return {
    #     "rpid": str(rpid),
    #     "line_items": flat_rows_dict,
    #     "message": f"{sum(len(v) for v in flat_rows_dict.values())} line items stored successfully"
    # }

    # Generate ZIP of all WO Excel files
    excel_template_path = "templates/CognitionX_WO_Template.xlsx"
    zip_blob = generate_zip_file(excel_template_path, flat_rows_dict, 3, 4)

    # Return ZIP file
    return StreamingResponse(
        BytesIO(zip_blob),
        media_type="application/zip",
        headers={
            "Content-Disposition": f"attachment; filename={file.filename.rsplit('.', 1)[0]}_WO_Files.zip"
        }
    )


@router.post("/parse-wo-and-map-json")
async def parse_wo_and_map(
    factory_id: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    rpid = uuid4()
    file_bytes = await file.read()

    with pdfplumber.open(BytesIO(file_bytes)) as pdf:
        full_text = "\n".join([page.extract_text() for page in pdf.pages if page.extract_text()])

    metadata = {}
    mappings = db.query(TaxonomyMapping).filter_by(factory_id=factory_id, doc_type="wo").all()

    for m in mappings:
        key = m.internal_taxonomy
        ftykey = m.factory_keyword
        if ftykey is not None:
            if m.mode_type == "auto":
                if m.regex_pattern:
                    pattern = m.regex_pattern[0] if isinstance(m.regex_pattern, list) else m.regex_pattern
                    if not isinstance(pattern, str):
                        print(f"[DEBUG] Skipping regex for {key} due to invalid pattern type: {type(pattern)}")
                        continue

                    try:
                        match = re.search(pattern, full_text)
                        if match:
                            raw_value = match.group(1).strip()
                            metadata[key] = raw_value
                    except Exception as e:
                        print(f"Regex error for {key}: {e}")
            elif m.mode_type == "manual":
                metadata[key] = m.factory_keyword

    parser_type = get_config_value(db, factory_id, "wo", "parser_type", "default")
    total_po_qty = get_config_value(db, factory_id, "wo", "total_po_qty", "0")  # You can set this in ParsingConfig

    flat_rows_dict = {}

    if parser_type == "matrix":
        ignored_labels = get_ignored_labels(db, factory_id, "wo")
        flat_rows_dict = parse_matrix_based(factory_id, pdf, db, metadata, ignored_labels, "wo", total_po_qty)
    elif parser_type == "edi":
        # For now fallback → treat as matrix if needed
        ignored_labels = get_ignored_labels(db, factory_id, "wo")
        flat_rows_dict = parse_matrix_based(factory_id, pdf, db, metadata, ignored_labels, "wo", total_po_qty)

    # Fallback if no rows found
    if not flat_rows_dict:
        flat_rows_dict = {
            "N/A": [{
                "Fty Color*": "N/A",
                "Size(dim1)*": "N/A",
                "Schedule Line Item Quantity*": metadata.get("po qty", "N/A"),
                "Total_PO Schedule Line Item Quantity*": total_po_qty
            }]
        }

    db.add(ExtractedData(
        rpid=rpid,
        factory_id=factory_id,
        map_val=flat_rows_dict,
        creation_status="submitted",
        doc_type="wo",
        doc_name=file.filename
    ))
    db.commit()

    return {
        "rpid": str(rpid),
        "line_items": flat_rows_dict,
        "message": f"{sum(len(v) for v in flat_rows_dict.values())} line items stored successfully"
    }


@router.get("/list-wo-extracted-data")
def list_po_extracted_data(
    factory_id: str = Query(..., description="Factory ID to filter extracted data"),
    db: Session = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    doc_type = "wo"

    results = db.query(
        ExtractedData.rpid,
        ExtractedData.doc_name,
        ExtractedData.created_on
    ).filter(
        ExtractedData.factory_id == factory_id,
        ExtractedData.doc_type == doc_type
    ).order_by(ExtractedData.created_on.desc()).all()

    # Format result as list of dicts
    data = [
        {
            "rpid": str(row.rpid),
            "doc_name": row.doc_name,
            "created_on": row.created_on.isoformat() if row.created_on else None
        }
        for row in results
    ]

    return {
        "factory_id": factory_id,
        "doc_type": doc_type,
        "total_records": len(data),
        "data": data
    }