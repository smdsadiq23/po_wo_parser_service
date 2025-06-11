from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import uuid4
from typing import List, Dict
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