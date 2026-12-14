# RivoImage

Fresh implementation of RivoCity's product-image discovery and admin-review service.

## Current build: catalogue explorer

The first working slice is a read-only catalogue explorer:
- Reads the existing universal_products, universal_product_families and universal_product_variants tables.
- Displays image coverage and products without a primary image.
- Supports search by product name, brand or barcode and paginated browsing.
- Shows pack size, variant, barcode, candidate URL state and review metadata.
- Does not write to Supabase, upload images, or change catalogue records.

## Run locally

1. Use Python 3.12 or newer.
2. Create and activate a virtual environment.
3. Install dependencies: pip install -r requirements.txt
4. Copy .env.example to .env and set SUPABASE_URL and a server-side Supabase key.
5. Start: uvicorn app.main:app --reload
6. Open http://127.0.0.1:8000. API docs are at /docs.

Credentials are used only by the backend. Never expose a service-role/secret key to browser JavaScript or commit it. Use a dedicated read-only credential where possible. This build makes GET requests only.

## Existing catalogue model

- universal_products is the source-level product identity.
- universal_product_family_members links source products to universal_product_families.
- universal_product_variants contains pack/variant identities and links to family and source product.
- Pack size, unit, product variant, packaging type and barcode must be considered when finding a product image.
- Vendor-owned products are not the master image source.

## Next stages

1. Official-brand/manufacturer-first image candidate discovery.
2. Safe image fetch and technical/visual validation.
3. Candidate staging and provenance.
4. Admin approval/rejection UI.
5. Approved-only image processing, Storage upload and catalogue linking.

No old repository code is reused. No Supabase schema changes or production writes are part of this first build.
