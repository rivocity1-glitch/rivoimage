# RivoImage

Independent, local-first product-image discovery and admin review for RivoCity.

## Current features

- Read-only access to the existing Supabase master catalogue.
- Search catalogue products by name, brand and barcode.
- Free, keyless image discovery using public DuckDuckGo HTML search results and the Wikimedia Commons public API.
- Searches known manufacturer domains first when the brand is recognised, then broader public web results.
- Extracts public page image metadata (Open Graph, Twitter image and image elements).
- Stores candidate records and approve/reject decisions in a local SQLite review queue.
- No paid search API, API key, subscription, SerpApi or Google API is required.

## Run locally

1. Use Python 3.14 (or another supported Python 3.12+ release).
2. Create and activate a virtual environment.
3. Install dependencies: `python -m pip install -r requirements.txt`
4. Copy `.env.example` to `.env` and set `SUPABASE_URL` and a server-side Supabase key.
5. Start: `python -m uvicorn app.main:app --reload`
6. Open http://127.0.0.1:8000. API docs are at /docs.

Only Supabase connection settings are required. Image discovery itself does not need credentials. The local SQLite review database is created automatically under `data/`.

## How image discovery works

1. RivoImage builds a search query from brand, manufacturer, exact product name, pack size, weight, unit, variant, packaging type and barcode.
2. It tries a recognised manufacturer's public domain first where possible.
3. It searches public DuckDuckGo HTML results, opens public result pages, and extracts image URLs from metadata and image tags.
4. It also queries Wikimedia Commons for potentially relevant media and records the displayed licence label where available.
5. Candidates are ranked with likely official domains first, Commons next, then other public pages.
6. The admin inspects each candidate and records approve/reject locally.

## Important limitations

- Search results are leads, not verified product matches. Check brand, exact pack size, variant, packaging and image quality.
- A source domain match is a heuristic, not proof of official ownership.
- Wikimedia Commons licensing metadata must be checked against the original licence terms and attribution requirements.
- Publicly reachable images are not automatically free to reuse. Respect website terms, robots directives, copyright and rate limits. Do not bypass blocks or sign-in controls.
- Free public HTML search can change or rate-limit requests. If a source blocks access, RivoImage should report that and stop rather than evade it.
- Approving a candidate currently records a local review decision only. It does not upload to Supabase Storage or change catalogue image fields.
- No production image is overwritten or published automatically.

## Existing catalogue model

- `universal_products` is the source-level product identity.
- `universal_product_family_members` links source products to `universal_product_families`.
- `universal_product_variants` contains pack/variant identities and links to family and source product.
- Pack size, unit, product variant, packaging type and barcode must be considered when finding a product image.
- Vendor-owned products are not the master image source.

No Supabase schema changes are part of this build.
