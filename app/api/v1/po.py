from fastapi import APIRouter, UploadFile, HTTPException, File, Form, Depends, Query
from sqlalchemy.orm import Session
from uuid import uuid4
import pdfplumber
from io import BytesIO
import re
from app.auth.dependencies import get_current_user
from fastapi.responses import StreamingResponse
from app.core.database import get_db
from app.models.taxonomy_mapping import TaxonomyMapping
from app.models.extracted_data import ExtractedData
from app.utils.general_utils import get_config_value, parse_date, get_ignored_labels, fill_excel_template
from app.utils.po_utils import parse_matrix_based, parse_edi_line_items

router = APIRouter()


@router.post("/parse-po-and-map")
async def parse_po_and_map(
    factory_id: str = Form(...),
    # doc_type: str = Form(...),
    format_id: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    rpid = uuid4()
    file_bytes = await file.read()

    with pdfplumber.open(BytesIO(file_bytes)) as pdf:
        full_text = "\n".join([page.extract_text() for page in pdf.pages if page.extract_text()])

    # Step 1: Extract metadata
    metadata = {}
    mappings = db.query(TaxonomyMapping).filter_by(factory_id=factory_id, doc_type="po", format_id=format_id).all()

    # map_po_line_item_to_color_code = get_config_value(
    #     db, factory_id, "map_po_line_item_to_color_code", "False"
    # ).lower() == "true"

    for m in mappings:
        key = m.internal_taxonomy
        ftykey =  m.factory_keyword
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
                            if key == "RBT PO Document Date*":
                                input_format = get_config_value(db, factory_id, "po", "input_date_format", "%d/%m/%Y")
                                output_format = get_config_value(db, factory_id, "po", "output_date_format", "%Y-%m-%d")
                                metadata[key] = parse_date(raw_value, input_format, output_format)
                            elif key == "Confirmed Ex-Fty Date*":
                                input_format = get_config_value(db, factory_id, "po", "input_date_format", "%d/%m/%Y")
                                output_format = get_config_value(db, factory_id, "po", "output_date_format", "%Y-%m-%d")
                                metadata[key] = parse_date(raw_value, input_format, output_format)
                            else:
                                metadata[key] = raw_value
                    except Exception as e:
                        print(f"Regex error for {key}: {e}")
                # elif m.factory_keyword:
                #     for line in full_text.splitlines():
                #         if m.factory_keyword in line:
                #             val = line.split(m.factory_keyword)[-1].strip(":").strip()
                #             if re.match(r"Color No\..*", key):
                #                 metadata[key] = process_ref_no(val)
                #             elif re.match(r"PO Line-Item\..*", key):
                #                 metadata[key] = process_ref_no(val)
                #             else:
                #                 metadata[key] = val
                #             break
            elif m.mode_type == "manual":
                metadata[key] = m.factory_keyword

    # Parse based on parser type
    parser_type = get_config_value(db, factory_id, "po", "parser_type", "default")
    flat_rows = []

    if parser_type == "matrix":
        ignored_labels = get_ignored_labels(db, factory_id, "po",)
        flat_rows = parse_matrix_based(factory_id, pdf, db, metadata, ignored_labels, "po",)
    elif parser_type == "edi":
        flat_rows = parse_edi_line_items(full_text, metadata, db, factory_id, "po",)
    else:
        ignored_labels = get_ignored_labels(db, factory_id, "po",)
        flat_rows = parse_matrix_based(factory_id, pdf, db, metadata, ignored_labels, "po",)

    # Fallback if no rows found
    if not flat_rows:
        flat_rows.append({
            "Color*": "N/A",
            "Line Item Dimension 1*": "N/A",
            # **{k: v for k, v in metadata.items() if not re.match(r"Color No\..*|PO Line-Item\..*", k)},
            "Line Item Quantity*": metadata.get("po qty", "N/A")
        })

    db.add(ExtractedData(
        rpid=rpid,
        factory_id=factory_id,        
        map_val=flat_rows,
        creation_status="submitted",
        doc_type="po",
        doc_name=file.filename,
        format_id=format_id
    ))
    db.commit()

    ## Return Json Data
    # return {
    #     "rpid": str(rpid),
    #     "line_items": flat_rows,
    #     "message": f"{len(flat_rows)} line items stored successfully"
    # }  

    # # Fill Excel Template
    # excel_template_path = "templates/CognitionX_PO_Template.xlsx"
    # filled_excel = fill_excel_template(excel_template_path, flat_rows, 1, 2)

    # return StreamingResponse(
    #     BytesIO(filled_excel),
    #     media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    #     headers={
    #         "Content-Disposition": f"attachment; filename=PO_{file.filename.rsplit('.', 1)[0]}.xlsx"
    #     }
    # )

    return {
        "code": 1200,
        "rpid": str(rpid),
        "message": f"{file.filename} processed successfully"
    }    

@router.get("/list-po-extracted-data/{factory_id}")
def list_po_extracted_data(
    factory_id: str,
    db: Session = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    doc_type = "po"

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
        "code": 1200,
        "factory_id": factory_id,
        "doc_type": doc_type,
        "total_records": len(data),
        "data": data
    }


@router.get("/download-po-excel/{rpid}")
async def download_po_excel(
    rpid: str,
    db: Session = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    # Fetch stored data from DB
    result = db.query(ExtractedData).filter_by(rpid=rpid, doc_type="po").first()
    if not result:
        raise HTTPException(status_code=404, detail="No data found for this RPID")

    # Get flat rows and factory ID
    flat_rows = result.map_val
    doc_name = result.doc_name

    # Fill Excel template
    excel_template_path = "templates/CognitionX_PO_Template.xlsx"
    filled_excel = fill_excel_template(excel_template_path, flat_rows, 1, 2)

    return StreamingResponse(
        BytesIO(filled_excel),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f"attachment; filename=PO_{doc_name}.xlsx"
        }
    )