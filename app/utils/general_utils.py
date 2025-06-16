
from datetime import datetime
from io import BytesIO
from openpyxl import load_workbook
from openpyxl.styles import Font
from app.models.parsing_config import ParsingConfig
import zipfile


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


def fill_excel_template(template_path: str, data: list, header_row: int, firstrow: int):

    wb = load_workbook(filename=template_path)
    ws = wb.active

    # Get header map from Excel
    header_row_idx = header_row
    header_cells = ws[header_row_idx]
    header_map = {cell.value.strip() if cell.value else None: cell.column_letter for cell in header_cells}

    # Clean up data keys to match Excel headers
    clean_data = [
        {k.strip(): v for k, v in item.items() if k and v}
        for item in data
    ]

    # Append each item to Excel
    # last_row = ws.max_row + 1
    last_row = firstrow
    for item in clean_data:
        for key, value in item.items():
            print(key + ": " +  value)            
            col_letter = header_map.get(key)
            if col_letter:
                ws[f"{col_letter}{last_row}"] = value                
        last_row += 1

    # Add "END" to first column of new last row
    first_col = next(iter(header_map.values()))  # First column letter (e.g., A)
    end_cell = ws[f"{first_col}{last_row}"]
    end_cell.value = "END"
    end_cell.font = Font(bold=True)

    # Save to buffer
    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return output.getvalue()


def generate_zip_file(template_path: str, data_dict: dict, header_row:int, first_row: int):

    zip_buffer = BytesIO()

    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for file_key, items in data_dict.items():
            excel_blob = fill_excel_template(template_path, items, header_row, first_row)
            zip_file.writestr(f"{file_key}.xlsx", excel_blob)

    zip_buffer.seek(0)
    return zip_buffer.getvalue()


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
