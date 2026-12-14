"""Free product-packshot discovery using public image-search pages.

Search providers are best-effort and may change or rate-limit requests.
Returned results are unverified candidates; admin review is required.
"""
import html
import json
import re
from html.parser import HTMLParser
from urllib.parse import quote_plus, urlparse

import httpx

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
)


class ImageSearchError(RuntimeError):
    pass


def _domain(url: str) -> str:
    return urlparse(url).netloc.lower().removeprefix("www.")


def _is_direct_image(url: str) -> bool:
    path = urlparse(url).path.lower()
    return url.startswith("https://") and any(
        path.endswith(ext) for ext in (".jpg", ".jpeg", ".png", ".webp")
    )


def _rank(item: dict) -> int:
    trusted_domains = (
        "amul.com", "britannia.co.in", "hul.co.in", "itcportal.com",
        "nestle.in", "parleproducts.com", "everestspices.com",
        "tataconsumer.com", "dabur.com", "marico.com", "godrej.com",
    )
    domain = item.get("source_domain", "")
    score = 100 if any(domain == d or domain.endswith("." + d) for d in trusted_domains) else 0
    title = (item.get("title") or "").lower()
    if any(term in title for term in ("front", "pack", "product", "500 ml", "500ml", "1 l", "1l")):
        score += 10
    if item.get("image_url"):
        score += 5
    return score


class VqdParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.vqd = None

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if value and "vqd" in value:
                match = re.search(r"vqd=([^&\\\"']+)", value)
                if match:
                    self.vqd = match.group(1)

    def handle_data(self, data):
        if self.vqd is None:
            match = re.search(r"vqd=['\\\"]([^'\\\"]+)['\\\"]", data)
            if match:
                self.vqd = match.group(1)


class BingImageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.results = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag != "a" or "iusc" not in attrs.get("class", "") or not attrs.get("m"):
            return
        try:
            data = json.loads(html.unescape(attrs["m"]))
        except (ValueError, TypeError):
            return
        image_url = data.get("murl")
        source_url = data.get("purl") or ""
        if not image_url or not image_url.startswith("https://"):
            return
        self.results.append({
            "title": data.get("t") or "Product image candidate",
            "image_url": image_url,
            "thumbnail_url": data.get("turl") or image_url,
            "source_url": source_url,
            "source_domain": _domain(source_url or image_url),
            "width": data.get("w"),
            "height": data.get("h"),
            "provider": "Bing Images public results",
            "is_direct_image": _is_direct_image(image_url),
        })


async def _search_duckduckgo(client: httpx.AsyncClient, query: str, limit: int):
    landing_url = "https://duckduckgo.com/?q=" + quote_plus(query) + "&iax=images&ia=images"
    landing = await client.get(landing_url)
    landing.raise_for_status()
    parser = VqdParser()
    parser.feed(landing.text)
    vqd = parser.vqd
    if not vqd:
        match = re.search(r"vqd=['\\\"]([^'\\\"]+)['\\\"]", landing.text)
        vqd = match.group(1) if match else None
    if not vqd:
        return [], landing_url

    response = await client.get(
        "https://duckduckgo.com/i.js",
        params={"l": "us-en", "o": "json", "q": query, "vqd": vqd, "f": ",,,,,", "p": "1"},
        headers={"Referer": landing_url},
    )
    response.raise_for_status()
    payload = response.json()
    results = []
    for item in payload.get("results", []):
        image_url = item.get("image") or item.get("thumbnail")
        source_url = item.get("url") or item.get("source") or ""
        if not image_url or not image_url.startswith("https://"):
            continue
        results.append({
            "title": item.get("title") or "Product image candidate",
            "image_url": image_url,
            "thumbnail_url": item.get("thumbnail") or image_url,
            "source_url": source_url,
            "source_domain": _domain(source_url or image_url),
            "width": item.get("width"),
            "height": item.get("height"),
            "provider": "DuckDuckGo Images",
            "is_direct_image": _is_direct_image(image_url),
        })
    return results[:limit], landing_url


async def _search_bing(client: httpx.AsyncClient, query: str, limit: int):
    search_url = "https://www.bing.com/images/search?q=" + quote_plus(query)
    response = await client.get(search_url, headers={"Referer": "https://www.bing.com/"})
    response.raise_for_status()
    parser = BingImageParser()
    parser.feed(response.text)
    return parser.results[:limit], search_url


def _relevant_results(results: list[dict], query: str) -> list[dict]:
    """Remove obvious visual-search collisions, such as a digit used as clipart."""
    ignored = {"product", "packaging", "front", "view", "packshot", "isolated", "white", "background", "ml", "gm", "one"}
    terms = {t.lower() for t in re.findall(r"[A-Za-z]{3,}", query) if t.lower() not in ignored}
    bad = {"clipart", "illustration", "font", "typeface", "wallpaper", "numeral", "golden", "metallic", "numero"}
    product_terms = {"emami", "hair", "oil", "oils", "damage", "control"}
    kept = []
    for item in results:
        title_terms = set(re.findall(r"[a-z]{3,}", (item.get("title") or "").lower()))
        if title_terms & bad:
            continue
        overlap = terms & title_terms
        # Search-engine titles often omit the manufacturer. Accept a clear
        # product-category/name match, but reject generic numeric artwork.
        if overlap & product_terms or len(overlap) >= 2:
            kept.append(item)
    return kept


async def search_product_images(query: str, limit: int = 24):
    image_query = f'{query} product bottle packaging front view'
    headers = {"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"}
    timeout = httpx.Timeout(25.0, connect=10.0)
    errors = []
    search_url = "https://duckduckgo.com/?q=" + quote_plus(image_query) + "&iax=images&ia=images"
    results = []

    async with httpx.AsyncClient(
        timeout=timeout, follow_redirects=True, headers=headers
    ) as client:
        # Try DuckDuckGo first, then Bing if DDG returns no extractable images
        # or blocks the request. A zero-result DDG response must not stop fallback.
        try:
            results, search_url = await _search_duckduckgo(client, image_query, limit)
        except (httpx.HTTPError, ValueError, json.JSONDecodeError) as exc:
            errors.append("DuckDuckGo: " + str(exc))

        if not results:
            try:
                results, search_url = await _search_bing(client, image_query, limit)
            except (httpx.HTTPError, ValueError) as exc:
                errors.append("Bing: " + str(exc))

    results = _relevant_results(results, query)
    results.sort(key=_rank, reverse=True)
    provider = results[0].get("provider") if results else "No relevant product images found"
    return {
        "query": image_query,
        "search_url": search_url,
        "count": len(results[:limit]),
        "candidates": results[:limit],
        "provider": provider,
        "search_errors": errors,
    }
