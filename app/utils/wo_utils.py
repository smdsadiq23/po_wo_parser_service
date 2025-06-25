from sqlalchemy.orm import Session
import re
from app.utils.general_utils import get_config_value, is_number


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
        has_valid_qty = any(isinstance(cell, str) and is_number(cell.strip()) for cell in row[1:])
        
        if not raw_code or not has_valid_qty or raw_code.lower() in ignored_labels:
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
    
