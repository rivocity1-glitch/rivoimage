import os
from urllib.parse import urlparse
import httpx

class ImageSearchError(RuntimeError):
    pass

OFFICIAL_HINTS = ("amul", "britannia", "hul", "hindustanunilever", "itcportal", "nestle", "parle", "everestspices", "tataconsumer", "dabur", "marico", "godrej")


def rank_candidate(item):
    domain = urlparse(item.get("source") or item.get("link") or "").netloc.lower().removeprefix("www.")
    score = 0
    if any(hint in domain.replace(".", "") for hint in OFFICIAL_HINTS):
        score += 30
    title = (item.get("title") or "").lower()
    if "product" in title or "500" in title or "1 l" in title or "1l" in title:
        score += 5
    if item.get("original"):
        score += 5
    return score


async def search_product_images(query: str, limit: int = 12):
    api_key = os.getenv("SERPAPI_API_KEY")
    if not api_key:
        raise ImageSearchError("Image search is not configured. Add SERPAPI_API_KEY to your local .env file and restart RivoImage.")
    params = {"engine": "google_images", "q": query, "api_key": api_key, "ijn": "0"}
    try:
        async with httpx.AsyncClient(timeout=35, follow_redirects=True) as client:
            response = await client.get("https://serpapi.com/search.json", params=params)
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ImageSearchError("Image search provider request failed: " + str(exc)) from exc
    if payload.get("error"):
        raise ImageSearchError("Image search provider: " + str(payload["error"]))
    results = []
    for item in payload.get("images_results", [])[:limit * 2]:
        image_url = item.get("original") or item.get("thumbnail")
        if not image_url or not image_url.startswith("https://"):
            continue
        results.append({
            "title": item.get("title") or "Untitled image",
            "image_url": image_url,
            "thumbnail_url": item.get("thumbnail") or image_url,
            "source_url": item.get("link") or "",
            "source_domain": urlparse(item.get("source") or item.get("link") or "").netloc,
            "width": item.get("original_width"),
            "height": item.get("original_height"),
            "provider": "Google Images via SerpApi",
        })
    results.sort(key=rank_candidate, reverse=True)
    return results[:limit]
