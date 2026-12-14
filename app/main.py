from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from app.catalogue import CatalogueClient, CatalogueError
from app.config import get_settings
from app.image_search import ImageSearchError, search_product_images
from app.review_queue import save_candidates, list_candidates, decide_candidate

@asynccontextmanager
async def lifespan(app):
    app.state.catalogue = CatalogueClient(get_settings())
    yield

app = FastAPI(title="RivoImage", version="0.2.0", lifespan=lifespan,
              description="RivoCity product image discovery and admin review.")
app.mount("/static", StaticFiles(directory="app/static"), name="static")

class DecisionBody(BaseModel):
    decision: str

@app.get("/", include_in_schema=False)
async def dashboard():
    return FileResponse("app/static/index.html")

@app.get("/health")
async def health():
    return {"status": "ok", "service": "rivoimage", "mode": "catalogue-read-only; image-candidates-local-review"}

@app.get("/api/catalogue/coverage")
async def catalogue_coverage():
    try:
        return await app.state.catalogue.image_coverage()
    except CatalogueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

@app.get("/api/catalogue/missing-images")
async def missing_images(offset: int = Query(default=0, ge=0),
                         limit: int = Query(default=40, ge=1, le=100),
                         search: str | None = Query(default=None, max_length=120)):
    try:
        return await app.state.catalogue.missing_image_products(offset, limit, search)
    except CatalogueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

@app.post("/api/images/search/{product_id}")
async def discover_images(product_id: str):
    try:
        product = await app.state.catalogue.product_by_id(product_id)
        if not product:
            raise HTTPException(status_code=404, detail="Product not found in master catalogue.")
        # The catalogue's brand field may contain a product-line label
        # (e.g. "7 Oils in One"), not the manufacturer. Prioritize the full
        # product name and use manufacturer only when it adds new information.
        name = " ".join(str(product.get("name") or "").split())
        manufacturer = " ".join(str(product.get("manufacturer") or "").split())
        pack = " ".join(str(product.get("pack_size") or product.get("weight") or "").split())
        identity = name
        if manufacturer and manufacturer.lower() not in identity.lower():
            identity = (manufacturer + " " + identity).strip()
        if pack and pack.lower() not in identity.lower():
            identity = (identity + " " + pack).strip()
        query = identity
        discovery = await search_product_images(query, limit=24)
        saved = save_candidates(product["id"], product.get("name") or "Unnamed product", discovery["candidates"])
        return {"product": product, "query": discovery["query"], "search_url": discovery["search_url"], "provider": discovery.get("provider"), "search_errors": discovery.get("search_errors", []), "count": len(saved), "candidates": saved}
    except ImageSearchError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except CatalogueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

@app.get("/api/images/candidates")
async def get_candidates(product_id: str | None = None):
    return {"items": list_candidates(product_id)}

@app.post("/api/images/candidates/{candidate_id}/decision")
async def review_candidate(candidate_id: str, body: DecisionBody):
    try:
        result = decide_candidate(candidate_id, body.decision)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Candidate not found or already reviewed.")
    return result
