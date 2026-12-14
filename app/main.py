from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from app.catalogue import CatalogueClient, CatalogueError
from app.config import get_settings

@asynccontextmanager
async def lifespan(app):
    app.state.catalogue = CatalogueClient(get_settings())
    yield

app = FastAPI(title="RivoImage", version="0.1.0", lifespan=lifespan,
              description="Read-only RivoCity catalogue explorer.")
app.mount("/static", StaticFiles(directory="app/static"), name="static")

@app.get("/", include_in_schema=False)
async def dashboard():
    return FileResponse("app/static/index.html")

@app.get("/health")
async def health():
    return {"status": "ok", "service": "rivoimage", "mode": "read-only-catalogue"}

@app.get("/api/catalogue/coverage")
async def catalogue_coverage():
    try:
        return await app.state.catalogue.image_coverage()
    except CatalogueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

@app.get("/api/catalogue/missing-images")
async def missing_images(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=40, ge=1, le=100),
    search: str | None = Query(default=None, max_length=120),
):
    try:
        return await app.state.catalogue.missing_image_products(offset, limit, search)
    except CatalogueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
