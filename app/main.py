from fastapi import FastAPI, Depends, HTTPException
from fastapi.openapi.utils import get_openapi
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import APIKeyHeader
from typing import Optional

# Routers
from app.api.v1 import po
from app.api.v1 import wo
from app.api.v1 import taxonomy_mapping

# DB
from app.core.database import init_db

# Settings
from app.core.config import settings

app = FastAPI(title="ReaderX", docs_url="/docs", redoc_url=None)

# CORS Middleware – allow frontend origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global Bearer Auth Scheme
api_key_header = APIKeyHeader(name="Authorization", auto_error=False)

# @app.get("/secure-test", tags=["Test Autorization"])
# def secure_test(auth: Optional[str] = Depends(api_key_header)):
#     if not auth:
#         raise HTTPException(status_code=401, detail="Token missing")
#     return {"message": "Token received", "token": auth}

# Mount routers
app.include_router(taxonomy_mapping.router, prefix="/api/v1/taxonomy-mapping", tags=["Taxonomy Mapping"])
app.include_router(po.router, prefix="/api/v1", tags=["PO Parser"])
app.include_router(wo.router, prefix="/api/v1", tags=["WO Parser"])

# Initialize database (if needed)
@app.on_event("startup")
def on_startup():
    init_db()

# Custom OpenAPI schema to include Authorization header globally
def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema

    openapi_schema = get_openapi(
        title=app.title,
        version="1.0.0",
        description="PO/WO Parser Service with Bearer Auth",
        routes=app.routes,
    )

    # Add global security scheme
    openapi_schema["components"]["securitySchemes"] = {
        "BearerAuth": {
            "type": "apiKey",
            "in": "header",
            "name": "Authorization"
        }
    }

    # Apply security to all paths
    for path in openapi_schema["paths"].values():
        for operation in path.values():
            if isinstance(operation, dict) and "operationId" in operation:
                operation.setdefault("security", [{"BearerAuth": []}])

    app.openapi_schema = openapi_schema
    return app.openapi_schema


app.openapi = custom_openapi


# uvicorn app.main:app --reload