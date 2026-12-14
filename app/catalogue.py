import httpx
from app.config import Settings

PRODUCT_COLUMNS = ",".join([
    "id", "name", "brand", "manufacturer", "barcode", "unit", "weight",
    "pack_size", "product_variant", "packaging_type", "category_id",
    "image_url", "candidate_image_url", "source_url", "image_source",
    "image_license", "image_attribution", "verification_status", "data_review_status",
])

class CatalogueError(RuntimeError):
    pass

class CatalogueClient:
    """Read-only access to the existing RivoCity catalogue through Supabase REST."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.base_url = settings.supabase_url + "/rest/v1"

    def _headers(self, count=False):
        headers = {
            "apikey": self.settings.supabase_key,
            "Authorization": "Bearer " + self.settings.supabase_key,
            "Accept-Profile": self.settings.supabase_schema,
        }
        if count:
            headers["Prefer"] = "count=exact"
        return headers

    async def _get(self, table, params, count=False):
        try:
            async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
                response = await client.get(
                    self.base_url + "/" + table,
                    headers=self._headers(count),
                    params=params,
                )
                response.raise_for_status()
                return response.json(), response.headers.get("content-range")
        except (httpx.HTTPError, ValueError) as exc:
            raise CatalogueError("Supabase catalogue read failed: " + str(exc)) from exc

    async def product_by_id(self, product_id):
        rows, _ = await self._get(self.settings.catalogue_table, {"select": PRODUCT_COLUMNS, "id": "eq." + product_id, "limit": "1"})
        return rows[0] if rows else None

    async def missing_image_products(self, offset=0, limit=40, search=None):
        params = {
            "select": PRODUCT_COLUMNS,
            "image_url": "is.null",
            "order": "brand.asc.nullslast,name.asc",
            "limit": str(limit),
            "offset": str(offset),
        }
        if search:
            term = search.replace("%", r"\%").replace(",", r"\,").replace("(", r"\(").replace(")", r"\)")
            params["or"] = "(name.ilike.*" + term + "*,brand.ilike.*" + term + "*,barcode.eq." + term + ")"
        rows, content_range = await self._get(self.settings.catalogue_table, params, count=True)
        return {
            "items": rows,
            "total": _count_from_range(content_range),
            "offset": offset,
            "limit": limit,
        }

    async def image_coverage(self):
        result = {}
        for table in ("universal_products", "universal_product_families", "universal_product_variants"):
            _, image_range = await self._get(
                table, {"select": "id", "image_url": "not.is.null", "limit": "1"}, count=True
            )
            _, total_range = await self._get(table, {"select": "id", "limit": "1"}, count=True)
            total = _count_from_range(total_range)
            with_image = _count_from_range(image_range)
            result[table] = {
                "total": total,
                "with_image": with_image,
                "without_image": total - with_image if total is not None and with_image is not None else None,
            }
        return result

def _count_from_range(value):
    if not value or "/" not in value:
        return None
    raw = value.rsplit("/", 1)[-1]
    return int(raw) if raw.isdigit() else None
