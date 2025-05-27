from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import uuid4
from typing import List, Dict, Any
import pdfplumber
from io import BytesIO
import re
from datetime import datetime

# Models and DB
from app.core.database import get_db
from app.models.taxonomy_mapping import TaxonomyMapping
from app.models.po_extracted_data import POExtractedData
from app.models.po_parsing_config import POParsingConfig

router = APIRouter()

def get_config_value(db, factory_id: str, key: str, default: str = None) -> str:
    row = db.query(POParsingConfig).filter_by(factory_id=factory_id, config_key=key).first()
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


def get_ignored_labels(db, factory_id: str) -> set:
    ignored_rows = db.query(POParsingConfig).filter_by(
        factory_id=factory_id, config_key="ignore_color_label"
    ).all()
    return {r.config_value.lower() for r in ignored_rows}


def parse_flat_table(table, header_map, metadata, ignored_labels):
    result = []
    color_idx = header_map.get("color")
    size_idx = header_map.get("size")
    qty_idx = header_map.get("qty")
    if color_idx is None or size_idx is None or qty_idx is None:
        return result

    for row in table[1:]:
        if not row or len(row) <= max(color_idx, size_idx, qty_idx):
            continue
        color = (row[color_idx] or "").strip().lower()
        qty_val = row[qty_idx]
        if color and color not in ignored_labels and is_number(qty_val):
            result.append({
                "color": row[color_idx].strip(),
                "Line Item Dimension 1": row[size_idx].strip(),
                **metadata,
                "Line Item Quantity": qty_val.strip()
            })
    return result


def parse_matrix_table(table, headers, metadata, ignored_labels):
    result = []
    raw_sizes = headers[1:]
    if raw_sizes and isinstance(raw_sizes[-1], str) and raw_sizes[-1].strip().lower() in {"total", "grand total"}:
        raw_sizes = raw_sizes[:-1]
    size_headers = [s.strip() if s else f"size_{i}" for i, s in enumerate(raw_sizes, start=1)]

    for row in table[1:]:
        if not row or len(row) < 2:
            continue
        color = row[0].strip().lower() if row[0] else None
        if not color or color in ignored_labels:
            continue
        for idx, size in enumerate(size_headers, start=1):
            if idx >= len(row):
                continue
            qty = row[idx]
            if is_number(qty):
                result.append({
                    "color": color,
                    "Line Item Dimension 1": size,
                    **metadata,
                    "Line Item Quantity": qty.strip()
                })
    return result


def parse_edi_line_items(full_text, metadata, db: Session, factory_id: str):
    line_items = []

    # Fetch EDI-specific regex pattern
    regex_pattern = get_config_value(db, factory_id, "edi_regex_pattern")
    if not regex_pattern:
        print("[DEBUG] No EDI regex pattern found.")
        return line_items

    # Fetch EDI field mappings (group index per field)
    edi_mappings = {}
    rows = db.query(POParsingConfig).filter(
        POParsingConfig.factory_id == factory_id,
        POParsingConfig.config_key.like("edi_field_%")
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

    # Fetch output key names dynamically
    output_keys = {
        "color": get_config_value(db, factory_id, "output_key_color", "color"),
        "size": get_config_value(db, factory_id, "output_key_size", "Line Item Dimension 1"),
        "qty": get_config_value(db, factory_id, "output_key_qty", "Line Item Quantity")
    }

    # Extract lines using dynamic regex
    lines = re.findall(regex_pattern, full_text, re.MULTILINE)

    if not lines:
        print("[DEBUG] No EDI lines matched with regex.")
        return line_items

    print(f"[DEBUG] Found {len(lines)} EDI line items.")

    for groups in lines:
        item = {**metadata}  # Start with metadata

        for key, idx in edi_mappings.items():
            try:
                value = groups[idx].strip()
                if key == "color":
                    item[output_keys["color"]] = value
                elif key == "size":
                    item[output_keys["size"]] = value
                elif key == "qty":
                    item[output_keys["qty"]] = value
                else:
                    display_name = key.title().replace("_", " ")
                    item[display_name] = value
            except IndexError:
                item[key] = "N/A"

        line_items.append(item)

    return line_items


def parse_matrix_based(factory_id: str, pdf, db: Session, metadata: dict, ignored_labels: set):
    flat_rows = []

    header_keyword = get_config_value(db, factory_id, "table_header_match", "Color/Size")
    color_column_label = get_config_value(db, factory_id, "table_color_column", "Color").lower()
    size_column_label = get_config_value(db, factory_id, "table_size_column", "Size").lower()
    quantity_column_label = get_config_value(db, factory_id, "quantity_column_label", "Qty").lower()

    for page_number, page in enumerate(pdf.pages):
        print(f"[DEBUG] Parsing Page {page_number + 1}")
        table = page.extract_table()
        if not table or len(table) <= 1:
            continue

        headers = None
        for row in table:
            if row and any(header_keyword.lower() in (cell or "").lower() for cell in row):
                headers = row
                break
        if not headers:
            headers = table[0]

        # Split single-cell header if required
        if headers and len(headers) == 1 and isinstance(headers[0], str):
            print("[DEBUG repr] Header content repr:", repr(headers[0]))
            headers = re.split(r"\s{2,}|\n", headers[0])
            print("[DEBUG] Split headers:", headers)

        header_map = {h.strip().lower(): idx for idx, h in enumerate(headers) if h}

        # Detect flat or matrix layout
        is_flat = (
            color_column_label in header_map and
            size_column_label in header_map and
            quantity_column_label in header_map
        )

        if is_flat:
            flat_rows.extend(parse_flat_table(table, header_map, metadata, ignored_labels))
        else:
            flat_rows.extend(parse_matrix_table(table, headers, metadata, ignored_labels))

    return flat_rows


@router.post("/parse-po-and-map")
async def parse_po_and_map(
    factory_id: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    rpid = uuid4()
    file_bytes = await file.read()
    with pdfplumber.open(BytesIO(file_bytes)) as pdf:
        full_text = "\n".join([page.extract_text() for page in pdf.pages if page.extract_text()])

    # Step 1: Extract metadata from full_text
    metadata = {}

    mappings = db.query(TaxonomyMapping).filter_by(factory_id=factory_id).all()
    for m in mappings:
        key = m.internal_taxonomy
        if m.mode_type == "auto":
            if m.regex_pattern:
                try:
                    match = re.search(m.regex_pattern, full_text)
                    if match:
                        raw_value = match.group(1).strip()
                        
                        # Handle date fields dynamically
                        if key == "RBT PO Document Date*":
                            input_format = get_config_value(db, factory_id, "input_date_format", "%d/%m/%Y")
                            output_format = get_config_value(db, factory_id, "output_date_format", "%Y-%m-%d")
                            metadata[key] = parse_date(raw_value, input_format, output_format)
                        elif key == "Confirmed Ex-Fty Date*":
                            input_format = get_config_value(db, factory_id, "input_date_format", "%d/%m/%Y")
                            output_format = get_config_value(db, factory_id, "output_date_format", "%Y-%m-%d")
                            metadata[key] = parse_date(raw_value, input_format, output_format)                            
                        else:
                            metadata[key] = raw_value
                except Exception as e:
                    print(f"Regex error for {key}: {e}")
            elif m.factory_keyword:
                for line in full_text.splitlines():
                    if m.factory_keyword in line:
                        val = line.split(m.factory_keyword)[-1].strip(":").strip()
                        metadata[key] = val
                        break
        elif m.mode_type == "manual":
            metadata[key] = m.factory_keyword

    parser_type = get_config_value(db, factory_id, "parser_type", "default")

    flat_rows = []

    if parser_type == "matrix":
        ignored_labels = get_ignored_labels(db, factory_id)
        flat_rows = parse_matrix_based(factory_id, pdf, db, metadata, ignored_labels)

    elif parser_type == "edi":
        flat_rows = parse_edi_line_items(full_text, metadata, db, factory_id)

    else:
        ignored_labels = get_ignored_labels(db, factory_id)
        flat_rows = parse_matrix_based(factory_id, pdf, db, metadata, ignored_labels)

    if not flat_rows:
        flat_rows.append({
            "color": "N/A",
            "Line Item Dimension 1": "N/A",
            **metadata,
            "Line Item Quantity": metadata.get("po qty", "N/A")
        })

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