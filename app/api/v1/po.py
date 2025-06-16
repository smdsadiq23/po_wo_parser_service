from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from uuid import uuid4
# from typing import List, Dict
import pdfplumber
from io import BytesIO
import re
from datetime import datetime
from app.auth.dependencies import get_current_user
from fastapi.responses import StreamingResponse
from openpyxl import load_workbook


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


def fill_excel_template(template_path: str, data: list):

    wb = load_workbook(filename=template_path)
    ws = wb.active

    # Get header map from Excel
    header_row_idx = 1
    header_cells = ws[header_row_idx]
    header_map = {cell.value.strip() if cell.value else None: cell.column_letter for cell in header_cells}

    # Clean up data keys to match Excel headers
    clean_data = [
        {k.strip(): v for k, v in item.items() if k and v}
        for item in data
    ]

    # Append each item to Excel
    # last_row = ws.max_row + 1
    last_row = 2
    print(last_row)
    for item in clean_data:       
        for key, value in item.items():
            col_letter = header_map.get(key)
            if col_letter:
                print(last_row)
                ws[f"{col_letter}{last_row}"] = value
        last_row += 1

    # Save to buffer
    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return output.getvalue()


# def process_ref_no(ref_no: str) -> list:
#     if not ref_no:
#         return []

#     # Stop at first space
#     ref_no = ref_no.split(" ", 1)[0]

#     # Split by comma
#     segments = ref_no.split(",")

#     if not segments:
#         return []

#     # First segment: take last 5 chars
#     first_segment = segments[0][-5:]
#     formatted_codes = [first_segment]

#     prefix = first_segment[0]
#     for seg in segments[1:]:
#         cleaned_seg = seg.strip()
#         if cleaned_seg:
#             formatted_code = f"{prefix}{cleaned_seg[:4]}"
#             formatted_codes.append(formatted_code)

#     return formatted_codes


def parse_matrix_table(table, headers, metadata, ignored_labels, color_regex, color_no_regex, style_regex, style_no_regex):
    result = []

    raw_sizes = headers[1:]
    if raw_sizes and isinstance(raw_sizes[-1], str) and raw_sizes[-1].strip().lower() in {"total", "grand total"}:
        raw_sizes = raw_sizes[:-1]
    size_headers = [s.strip() if s else f"size_{i}" for i, s in enumerate(raw_sizes, start=1)]

    polineitem = 1
    for row in table[1:]:
        if not row or len(row) < 2:
            continue

        raw_code = row[0].strip() if row[0] else ""
        qty_val = row[1].strip() if len(row) > 1 and row[1] else ""

        if not raw_code or not qty_val or not is_number(qty_val) or raw_code.lower() in ignored_labels:
            continue

        # Apply regex extraction based on config
        extracted_color = raw_code
        if color_regex:
            match = re.search(color_regex, raw_code)
            if match:                
                extracted_color = match.group(1).strip()
            else:
                extracted_color = "N/A"

        extracted_color_no = raw_code    
        if color_no_regex:
            match = re.search(color_no_regex, raw_code)
            if match:
                extracted_color_no = match.group(1).strip()
                extracted_po_line_item = str(polineitem)
                polineitem += 1
            else:
                extracted_color_no = "N/A"

        # extracted_po_line_item = raw_code
        # if po_line_item_regex:
        #     match = re.search(po_line_item_regex, raw_code)
        #     if match:
        #         extracted_po_line_item = match.group(1).strip()
        #     else:
        #         extracted_po_line_item = "N/A"

        extracted_style = raw_code
        if style_regex:
            match = re.search(style_regex, raw_code)
            if match:
                extracted_style = match.group(1).strip()
            else:
                extracted_style = "N/A"

        extracted_style_no = raw_code
        if style_no_regex:
            match = re.search(style_no_regex, raw_code)
            if match:
                extracted_style_no = match.group(1).strip()
            else:
                extracted_style_no = "N/A"                                

        for idx, size in enumerate(size_headers, start=1):
            if idx >= len(row):
                continue
            qty = row[idx]
            if is_number(qty):
                item = {
                    "Color*": extracted_color,
                    "Color No.*": extracted_color_no,
                    "PO Line-Item*": extracted_po_line_item,
                    "Style*": extracted_style,
                    "Style No.*": extracted_style_no,
                    "Line Item Dimension 1*": size,
                    **{k: v for k, v in metadata.items() if k not in {"Color*", "Color No.*", "PO Line-Item*"}},
                    "Line Item Quantity*": qty.strip(),
                }
                result.append(item)

    return result


def parse_matrix_based(factory_id: str, pdf, db: Session, metadata: dict, ignored_labels: set, doc_type: str):
    flat_rows = []

    header_keyword = get_config_value(db, factory_id, doc_type, "table_header_match", "Color/Size")
    color_column_label = get_config_value(db, factory_id, doc_type, "table_color_column", "Color").lower()
    size_column_label = get_config_value(db, factory_id, doc_type, "table_size_column", "Size").lower()
    quantity_column_label = get_config_value(db, factory_id, doc_type, "quantity_column_label", "Qty").lower()
    color_regex = get_config_value(db, factory_id, doc_type, "color_regex", "Color*").lower()
    color_no_regex = get_config_value(db, factory_id, doc_type, "color_no_regex", "Color No.*").lower()
    # po_line_item_regex = get_config_value(db, factory_id, "po_line_item_regex", "PO Line-Item*").lower()
    style_regex = get_config_value(db, factory_id, doc_type, "style_regex", "Style*").lower()
    style_no_regex = get_config_value(db, factory_id, doc_type, "style_no_regex", "Style No.*").lower()

    for page in pdf.pages:
        table = page.extract_table()
        if not table or len(table) <= 1:
            continue

        headers = next((row for row in table if row and any(header_keyword.lower() in (cell or "").lower() for cell in row)), table[0])

        # Handle single-cell headers
        if len(headers) == 1 and isinstance(headers[0], str):
            headers = re.split(r"\s{2,}|\n", headers[0])

        header_map = {h.strip().lower(): i for i, h in enumerate(headers) if h}

        is_flat = (
            color_column_label in header_map and
            size_column_label in header_map and
            quantity_column_label in header_map
        )

        if is_flat:
            flat_rows.extend(parse_flat_table(table, header_map, metadata, ignored_labels))
        else:
            flat_rows.extend(parse_matrix_table(table, headers, metadata, ignored_labels, color_regex, color_no_regex, style_regex, style_no_regex))

    return flat_rows


def parse_flat_table(table, header_map, metadata, ignored_labels):
    result = []
    color_idx = header_map.get("color")
    size_idx = header_map.get("size")
    qty_idx = header_map.get("qty")
    if None in (color_idx, size_idx, qty_idx):
        return result

    for row in table[1:]:
        if not row or max(color_idx, size_idx, qty_idx) >= len(row):
            continue
        color = row[color_idx].strip().lower()
        if not color or color in ignored_labels:
            continue
        result.append({
            "Color*": row[color_idx].strip(),
            "Line Item Dimension 1*": row[size_idx].strip(),
            **metadata,
            "Line Item Quantity*": row[qty_idx].strip()
        })

    return result

def parse_edi_line_items(full_text, metadata, db: Session, factory_id: str, doc_type: str):
    line_items = []

    # Fetch EDI-specific regex pattern from DB
    regex_pattern = get_config_value(db, factory_id, doc_type, "edi_regex_pattern")
    if not regex_pattern:
        print("[DEBUG] No EDI regex pattern found.")
        return line_items

    # Fetch EDI field mappings (group index per field)
    edi_mappings = {}
    rows = db.query(ParsingConfig).filter(
        ParsingConfig.factory_id == factory_id,
        ParsingConfig.doc_type == doc_type,
        ParsingConfig.config_key.like("edi_field_%")
    ).all()

    for row in rows:
        key = row.config_key.replace("edi_field_", "")
        try:
            index = int(row.config_value)
            edi_mappings[key] = index
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid EDI field index for {row.config_key}")

    if not edi_mappings:
        print("[DEBUG] No EDI field mappings found.")
        return line_items

    # Match lines using regex
    lines = re.findall(regex_pattern, full_text, re.MULTILINE)
    if not lines:
        print("[DEBUG] No EDI lines matched with regex.")
        return line_items

    print(f"[DEBUG] Found {len(lines)} EDI line items.")

    # Output key mapping
    output_keys = {
        "color": get_config_value(db, factory_id, doc_type, "output_key_color", "Color*"),
        "size": get_config_value(db, factory_id, doc_type, "output_key_size", "Line Item Dimension 1*"),
        "qty": get_config_value(db, factory_id, doc_type, "output_key_qty", "Line Item Quantity*")
    }

    # Build each item
    for groups in lines:
        item = {**metadata}
        for key, idx in edi_mappings.items():
            try:
                value = groups[idx].strip()
                item[output_keys.get(key, key.title().replace("_", " "))] = value
            except IndexError:
                item[key] = "N/A"
        line_items.append(item)

    return line_items


@router.post("/parse-po-and-map")
async def parse_po_and_map(
    factory_id: str = Form(...),
    # doc_type: str = Form(...),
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
    mappings = db.query(TaxonomyMapping).filter_by(factory_id=factory_id, doc_type="po").all()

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
        doc_name=file.filename
    ))
    db.commit()

    # Fill Excel Template
    excel_template_path = "templates/CognitionX_PO_Template.xlsx"
    filled_excel = fill_excel_template(excel_template_path, flat_rows)

    return StreamingResponse(
        BytesIO(filled_excel),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f"attachment; filename=PO_{factory_id}_{uuid4()}.xlsx"
        }
    )

@router.get("/list-po-extracted-data")
def list_po_extracted_data(
    factory_id: str = Query(..., description="Factory ID to filter extracted data"),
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
        "factory_id": factory_id,
        "doc_type": doc_type,
        "total_records": len(data),
        "data": data
    }