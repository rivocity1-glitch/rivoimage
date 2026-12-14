"""Free, keyless image discovery.

Uses public DuckDuckGo HTML search results plus Wikimedia Commons' public API.
No paid search API, API key, account, or browser automation is required.
Search results are unverified leads; the admin must inspect product identity and rights.
"""
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse, quote_plus
import re
import httpx

USER_AGENT = "RivoImage/0.3 (+local product image research)"
OFFICIAL_DOMAINS = {
    "amul.com": ("amul.com",),
    "britannia.co.in": ("britannia.co.in",),
    "hul.co.in": ("hul.co.in", "hul.co.in"),
    "itcportal.com": ("itcportal.com",),
    "nestle.in": ("nestle.in",),
    "parleproducts.com": ("parleproducts.com",),
    "everestspices.com": ("everestspices.com",),
    "tataconsumer.com": ("tataconsumer.com",),
    "dabur.com": ("dabur.com",),
    "marico.com": ("marico.com",),
    "godrej.com": ("godrej.com",),
}

class ImageSearchError(RuntimeError):
    pass

class SearchResultParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.results = []
        self._anchor = None
        self._capture = False
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and "result__a" in attrs.get("class", ""):
            self._anchor = {"url": attrs.get("href", ""), "title": ""}
            self._capture = True
    def handle_data(self, data):
        if self._capture and self._anchor is not None:
            self._anchor["title"] += data
    def handle_endtag(self, tag):
        if tag == "a" and self._capture and self._anchor is not None:
            if self._anchor["url"]:
                self.results.append(self._anchor)
            self._anchor = None
            self._capture = False

class ImageMetaParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.images = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            prop = (a.get("property") or a.get("name") or "").lower()
            if prop in ("og:image", "og:image:url", "twitter:image", "twitter:image:src") and a.get("content"):
                self.images.append(a["content"])
        elif tag == "img":
            src = a.get("src") or a.get("data-src")
            if src:
                self.images.append(src)

def _domain(url):
    return urlparse(url).netloc.lower().removeprefix("www.")

def _is_official_domain(domain):
    return any(domain == root or domain.endswith("." + root) for root in OFFICIAL_DOMAINS)

def _unique(items):
    seen, out = set(), []
    for item in items:
        url = item.get("image_url")
        if url and url not in seen:
            seen.add(url)
            out.append(item)
    return out

async def _ddg_pages(client, query, limit):
    url = "https://html.duckduckgo.com/html/?q=" + quote_plus(query)
    response = await client.get(url)
    response.raise_for_status()
    parser = SearchResultParser()
    parser.feed(response.text)
    return parser.results[:limit]

async def _page_images(client, page):
    url = page["url"]
    if not url.startswith("http"):
        return []
    try:
        response = await client.get(url)
        response.raise_for_status()
        parser = ImageMetaParser()
        parser.feed(response.text[:2_000_000])
        candidates = []
        for raw in parser.images:
            image_url = urljoin(str(response.url), raw.strip())
            if not image_url.startswith("https://"):
                continue
            if any(x in image_url.lower() for x in ("logo", "icon", "sprite", "avatar", "banner")):
                continue
            candidates.append({
                "title": page.get("title") or "Product image candidate",
                "image_url": image_url,
                "thumbnail_url": image_url,
                "source_url": str(response.url),
                "source_domain": _domain(str(response.url)),
                "width": None,
                "height": None,
                "provider": "DuckDuckGo HTML + public product page metadata",
            })
        return candidates[:4]
    except (httpx.HTTPError, ValueError):
        return []

async def _commons_images(client, query, limit):
    endpoint = "https://commons.wikimedia.org/w/api.php"
    params = {
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": query, "gsrnamespace": "6", "gsrlimit": str(limit),
        "prop": "imageinfo", "iiprop": "url|size|extmetadata",
    }
    try:
        response = await client.get(endpoint, params=params)
        response.raise_for_status()
        pages = response.json().get("query", {}).get("pages", {})
    except (httpx.HTTPError, ValueError):
        return []
    out = []
    for page in pages.values():
        info = (page.get("imageinfo") or [{}])[0]
        image_url = info.get("url")
        if not image_url or not image_url.startswith("https://"):
            continue
        meta = info.get("extmetadata") or {}
        license_name = (meta.get("LicenseShortName") or {}).get("value", "")
        out.append({
            "title": page.get("title", "Wikimedia Commons image"),
            "image_url": image_url,
            "thumbnail_url": info.get("thumburl") or image_url,
            "source_url": "https://commons.wikimedia.org/wiki/" + quote_plus(page.get("title", "").replace(" ", "_")),
            "source_domain": "commons.wikimedia.org",
            "width": info.get("width"),
            "height": info.get("height"),
            "license": re.sub("<[^>]+>", "", license_name),
            "provider": "Wikimedia Commons public API",
        })
    return out

async def search_product_images(query: str, limit: int = 12):
    headers = {"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"}
    timeout = httpx.Timeout(20.0, connect=10.0)
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True, headers=headers) as client:
            # Search known official brand domains first; then broader public web results.
            queries = []
            for domain in OFFICIAL_DOMAINS:
                if domain.split(".")[0] in query.lower().replace(" ", ""):
                    queries.append(f"site:{domain} {query} product")
                    break
            queries.append(query + " product packaging")
            pages = []
            for q in queries:
                try:
                    pages.extend(await _ddg_pages(client, q, 8))
                except httpx.HTTPError:
                    continue
            page_candidates = []
            seen_pages = set()
            for page in pages:
                page_url = page.get("url", "")
                if page_url.startswith("http") and page_url not in seen_pages:
                    seen_pages.add(page_url)
                    page_candidates.extend(await _page_images(client, page))
                if len(page_candidates) >= limit * 2:
                    break
            commons = await _commons_images(client, query + " packaging", limit)
            candidates = _unique(page_candidates + commons)
            # Official domain candidates first, then Commons, then other public pages.
            candidates.sort(key=lambda x: (
                0 if _is_official_domain(x["source_domain"]) else
                1 if x["source_domain"] == "commons.wikimedia.org" else 2,
                -(int(x.get("width") or 0) * int(x.get("height") or 0)),
            ))
            return candidates[:limit]
    except httpx.HTTPError as exc:
        raise ImageSearchError("Free public image discovery failed: " + str(exc)) from exc
