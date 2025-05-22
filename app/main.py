from fastapi import FastAPI
from app.api.v1 import po
from app.api.v1 import taxonomy_mapping
from app.core.database import init_db

app = FastAPI(title="PO/WO Parser Service")

app.include_router(taxonomy_mapping.router, prefix="/api/v1/taxonomy-mapping", tags=["Taxonomy Mapping"])
app.include_router(po.router, prefix="/api/v1", tags=["PO Parser"])

@app.on_event("startup")
def on_startup():
    init_db()

# uvicorn app.main:app --reload