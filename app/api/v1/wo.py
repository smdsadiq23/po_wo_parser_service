from fastapi import APIRouter, UploadFile, File, Form, Depends, Query
from sqlalchemy.orm import Session
from uuid import uuid4
import pdfplumber
from io import BytesIO
import re
from datetime import datetime
from app.auth.dependencies import get_current_user

# Models and DB
from app.core.database import get_db
from app.models.taxonomy_mapping import TaxonomyMapping
from app.models.extracted_data import ExtractedData
from app.models.parsing_config import ParsingConfig

router = APIRouter()

def get_config_value(db, factory_id: str, doc_type: str, key: str, default: str = None) -> str:
    row = db.query(ParsingConfig).filter_by(factory_id=factory_id, doc_type=doc_type, config_key=key).first()
    return row.config_value if row else default

def is_number(value: str) -> bool:
    return value and value.replace(",", "").replace(".", "").isdigit()

def parse_date(value: str, input_format: str, output_format: str = "%Y-%m-%d") -> str:
    try:
        parsed_date = datetime.strptime(value, input_format)
        return parsed_date.strftime(output_format)
    except Exception as e:
        print(f"[DEBUG] Failed to parse date '{value}' with format '{input_format}': {e}")
        return value  # Fallback to raw value

def get_ignored_labels(db, factory_id: str, doc_type: str) -> set:
    ignored_rows = db.query(ParsingConfig).filter_by(
        factory_id=factory_id, doc_type=doc_type, config_key="ignored_label"
    ).all()
    return {r.config_value.lower() for r in ignored_rows}

def parse_matrix_table(table, headers, metadata, ignored_labels, fty_color_regex, fty_color_no_regex, fty_style_regex, fty_style_no_regex, total_po_qty):
    group_dict = {}

    raw_sizes = headers[1:]
    if raw_sizes and isinstance(raw_sizes[-1], str) and raw_sizes[-1].strip().lower() in {"total", "grand total"}:
        raw_sizes = raw_sizes[:-1]
    size_headers = [s.strip() if s else f"size_{i}" for i, s in enumerate(raw_sizes, start=1)]

    ftypolineitem = 1
    for row in table[1:]:
        if not row or len(row) < 2:
            continue

        raw_code = row[0].strip() if row[0] else ""
        qty_val = row[1].strip() if len(row) > 1 and row[1] else ""

        if not raw_code or not qty_val or not is_number(qty_val) or raw_code.lower() in ignored_labels:
            continue

        # Apply regex extraction based on config
        extracted_color = raw_code
        if fty_color_regex:
            match = re.search(fty_color_regex, raw_code)
            if match:                
                extracted_color = match.group(1).strip()
            else:
                extracted_color = "N/A"

        extracted_color_no = raw_code    
        if fty_color_no_regex:
            match = re.search(fty_color_no_regex, raw_code)
            if match:
                extracted_color_no = match.group(1).strip()
                extracted_fty_po_line_item = str(ftypolineitem)
                ftypolineitem += 1
            else:
                extracted_color_no = "N/A"

        extracted_style = raw_code
        if fty_style_regex:
            match = re.search(fty_style_regex, raw_code)
            if match:
                extracted_style = match.group(1).strip()
            else:
                extracted_style = "N/A"

        extracted_style_no = raw_code
        if fty_style_no_regex:
            match = re.search(fty_style_no_regex, raw_code)
            if match:
                extracted_style_no = match.group(1).strip()
            else:
                extracted_style_no = "N/A"

        total_po_qty = row[-1].strip() if row[-1] else "N/A"

        # Use extracted_style_no as group key
        group_key = raw_code

        if group_key not in group_dict:
            group_dict[group_key] = []

        for idx, size in enumerate(size_headers, start=1):
            if idx >= len(row):
                continue
            qty = row[idx]
            if is_number(qty):
                if len(group_dict[group_key]) == 0:
                    # First row → full data
                    item = {
                        "WO No.*": raw_code,
                        "Fty Color*": extracted_color,
                        "Fty Color No.*": extracted_color_no,
                        "Fty PO Line Item Id*": extracted_fty_po_line_item,
                        "Fty Style*": extracted_style,
                        "Fty Style No.*": extracted_style_no,
                        "Size(dim1)*": size,
                        **{k: v for k, v in metadata.items() if k not in {"Fty Color*", "Fty Color No.*", "Fty PO Line Item Id*"}},
                        "Schedule Line Item Quantity*": qty.strip(),
                        "Total_PO Schedule Line Item Quantity*": total_po_qty
                    }
                else:
                    # Subsequent rows → blank fields except required
                    item = {
                        "WO No.*": "",
                        "Fty Color*": "",
                        "Fty Color No.*": "",
                        "Fty PO Line Item Id*": "",
                        "Fty Style*": "",
                        "Fty Style No.*": "",
                        "Size(dim1)*": size,
                        "WO Line Item Id*": "",
                        "WO Document Version No.*": "",
                        "WO Document Status*": "",
                        "Factory PO Number*": "",
                        "Factory Material*": "",
                        "Schedule Line Item Quantity*": qty.strip(),
                        "Total_PO Schedule Line Item Quantity*": total_po_qty
                    }

                group_dict[group_key].append(item)

    return group_dict

def parse_matrix_based(factory_id: str, pdf, db: Session, metadata: dict, ignored_labels: set, doc_type: str, total_po_qty):
    flat_rows_dict = {}

    header_keyword = get_config_value(db, factory_id, doc_type, "table_header_match", "Color/Size")
    color_column_label = get_config_value(db, factory_id, doc_type, "table_color_column", "Color").lower()
    size_column_label = get_config_value(db, factory_id, doc_type, "table_size_column", "Size").lower()
    quantity_column_label = get_config_value(db, factory_id, doc_type, "quantity_column_label", "Qty").lower()
    fty_color_regex = get_config_value(db, factory_id, doc_type, "fty_color_regex", "Fty Color*").lower()
    fty_color_no_regex = get_config_value(db, factory_id, doc_type, "fty_color_no_regex", "Fty Color No.*").lower()    
    fty_style_regex = get_config_value(db, factory_id, doc_type, "fty_style_regex", "Fty Style*").lower()
    fty_style_no_regex = get_config_value(db, factory_id, doc_type, "fty_style_no_regex", "Fty Style No.*").lower()

    for page in pdf.pages:
        table = page.extract_table()
        if not table or len(table) <= 1:
            continue

        headers = next((row for row in table if row and any(header_keyword.lower() in (cell or "").lower() for cell in row)), table[0])

        if len(headers) == 1 and isinstance(headers[0], str):
            headers = re.split(r"\s{2,}|\n", headers[0])

        header_map = {h.strip().lower(): i for i, h in enumerate(headers) if h}

        is_flat = (
            color_column_label in header_map and
            size_column_label in header_map and
            quantity_column_label in header_map
        )

        if not is_flat:
            group_dict = parse_matrix_table(table, headers, metadata, ignored_labels,
                                            fty_color_regex, fty_color_no_regex,
                                            fty_style_regex, fty_style_no_regex,
                                            total_po_qty)
            flat_rows_dict.update(group_dict)

    return flat_rows_dict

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