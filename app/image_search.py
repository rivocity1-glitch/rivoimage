"""Free front-facing product packshot discovery using DuckDuckGo Images.

No API keys or paid search providers. Results are unverified candidates; admin review is required.
"""
import json
import re
from html.parser import HTMLParser
from urllib.parse import quote_plus, urlparse, parse_qs\nimport html
import httpx

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"

class ImageSearchError(RuntimeError):
    pass

class VqdParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.vqd = None
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        for key in ("value", "content"):
            value = attrs.get(key, "")
            if value and "vqd" in value:
                match = re.search(r"vqd=([^&\\\"]+)", value)
                if match:
                    self.vqd = match.group(1)
        if tag == "script":
            return
    def handle_data(self, data):
        if self.vqd:
            return
        match = re.search(r"vqd=['\"]([^'\"]+)['\"]", data)
        if match:
            self.vqd = match.group(1)

def _domain(url):
    return urlparse(url).netloc.lower().removeprefix("www.")

def _is_direct_image(url):
    path = urlparse(url).path.lower()
    return url.startswith("https://") and any(path.endswith(ext) for ext in (".jpg", ".jpeg", ".png", ".webp"))

def _rank(item):
    domain = item.get("source_domain", "")
    score = 0
    if domain in {"amul.com", "britannia.co.in", "hul.co.in", "itcportal.com", "nestle.in",
                  "parleproducts.com", "everestspices.com", "tataconsumer.com", "dabur.com",
                  "marico.com", "godrej.com"} or any(domain.endswith("." + d) for d in
                  ("amul.com", "britannia.co.in", "hul.co.in", "itcportal.com", "nestle.in",
                   "parleproducts.com", "everestspices.com", "tataconsumer.com", "dabur.com",
                   "marico.com", "godrej.com")):
        score += 100
    title = (item.get("title") or "").lower()
    if any(x in title for x in ("front", "pack", "product", "500 ml", "500ml", "1 l", "1l")):
        score += 10
    if item.get("image_url"):
        score += 5
    return score


class BingImageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.results = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and "iusc" in attrs.get("class", "") and attrs.get("m"):
            try:
                data = json.loads(html.unescape(attrs["m"]))
                image_url = data.get("murl")
                source_url = data.get("purl") or ""
                if image_url and image_url.startswith("https://"):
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
            except (ValueError, TypeError):
                return

async def _bing_image_search(client, query, limit):
    url = "https://www.bing.com/images/search?q=" + quote_plus(query)
    response = await client.get(url, headers={"Referer": "https://www.bing.com/"})
    response.raise_for_status()
    parser = BingImageParser()
    parser.feed(response.text)
    return parser.results[:limit], url

async def search_product_images(query: str, limit: int = 24):
    # Force the desired asset style: isolated front-facing product packshot.
    image_query = f"{query} front view product packshot isolated white background"
    headers = {"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"}
    timeout = httpx.Timeout(25.0, connect=10.0)
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True, headers=headers) as client:
            landing_url = "https://duckduckgo.com/?q=" + quote_plus(image_query) + "&iax=images&ia=images"
            landing = await client.get(landing_url)
            landing.raise_for_status()
            parser = VqdParser()
            parser.feed(landing.text)
            vqd = parser.vqd
            if not vqd:
                # DuckDuckGo sometimes embeds the token in a script attribute.
                match = re.search(r"vqd=['\"]([^'\"]+)['\"]", landing.text)
                vqd = match.group(1) if match else None
            if not vqd:
                return {"query": image_query, "search_url": landing_url, "count": 0, "candidates": []}
            params = {"l": "us-en", "o": "json", "q": image_query, "vqd": vqd,
                      "f": ",,,,,", "p": "1"}
            response = await client.get("https://duckduckgo.com/i.js", params=params,
                                        headers={"Referer": landing_url})
            response.raise_for_status()
            payload = response.json()
    except ImageSearchError:
        raise
    except (httpx.HTTPError, ValueError) as exc:
        raise ImageSearchError("Free DuckDuckGo Images search failed: " + str(exc)) from exc

    results = []
    for item in payload.get("results", []):
        image_url = item.get("image") or item.get("thumbnail")
        source_url = item.get("url") or item.get("source")
        if not image_url or not image_url.startswith("https://"):
            continue
        results.append({
            "title": item.get("title") or "Product image candidate",
            "image_url": image_url,
            "thumbnail_url": item.get("thumbnail") or image_url,
            "source_url": source_url or "",
            "source_domain": _domain(source_url or image_url),
            "width": item.get("width"),
            "height": item.get("height"),
            "provider": "DuckDuckGo Images (free public search)",
            "is_direct_image": _is_direct_image(image_url),
        })
    results.sort(key=_rank, reverse=True)
    return {
        "query": image_query,
        "search_url": landing_url,
        "count": len(results[:limit]),
        "candidates": results[:limit],\n        "provider": results[0].get("provider") if results else "No image results returned",
    }
