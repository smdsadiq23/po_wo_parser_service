from fastapi import FastAPI, Depends, Header, HTTPException
from fastapi.openapi.utils import get_openapi
from fastapi.security import APIKeyHeader
from app.api.v1 import po
from app.api.v1 import wo
from app.api.v1 import taxonomy_mapping
from app.core.database import init_db

app = FastAPI(title="ReaderX")

# Swagger auth setup: Define Authorization header as an API Key
api_key_header = APIKeyHeader(name="Authorization", auto_error=False)

@app.get("/secure-test")
def secure_test(auth: str = Depends(api_key_header)):
    if not auth:
        raise HTTPException(status_code=401, detail="Token missing")
    return {"message": "Token received", "token": auth}

# Mount API routers
app.include_router(taxonomy_mapping.router, prefix="/api/v1/taxonomy-mapping", tags=["Taxonomy Mapping"])
app.include_router(po.router, prefix="/api/v1", tags=["PO Parser"])
app.include_router(wo.router, prefix="/api/v1", tags=["WO Parser"])

@app.on_event("startup")
def on_startup():
    init_db()

# Custom OpenAPI schema to include the Authorization header globally
def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema
    openapi_schema = get_openapi(
        title=app.title,
        version="1.0.0",
        description="Document Parser with Auth Header",
        routes=app.routes,
    )
    openapi_schema["components"]["securitySchemes"] = {
        "BearerAuth": {
            "type": "apiKey",
            "in": "header",
            "name": "Authorization"
        }
    }
    for path in openapi_schema["paths"].values():
        for operation in path.values():
            operation["security"] = [{"BearerAuth": []}]
    app.openapi_schema = openapi_schema
    return app.openapi_schema

app.openapi = custom_openapi


# uvicorn app.main:app --reload