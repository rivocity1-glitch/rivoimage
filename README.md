# RivoImage

Fresh implementation of RivoCity's product-image discovery and admin-review service.

## Mission

Read the existing RivoCity Supabase catalogue, discover product-packaging images from official brand/manufacturer sources first, validate candidates, and place them in an admin review queue. **Nothing is written to the production catalogue or Storage until an administrator explicitly approves a candidate.**

This repository is being built from zero. No code or implementation is copied from the previous catalogue-image engine.

## Existing database inspected (read-only)

Supabase project: `fduolwqvevmkgmicyviy` (`rivodatabase`, ap-south-1, PostgreSQL 17).

Relevant existing tables and observed row counts:

| Table | Rows | Image-related fields / role |
|---|---:|---|
| `universal_products` | 53,382 | Canonical source product records; includes brand, manufacturer, barcode, pack size, variant, packaging type, `image_url`, `candidate_image_url`, `source_url`, image provenance and review fields |
| `universal_product_families` | 70,438 | Family-level catalogue records; includes name, brand, manufacturer and `image_url` |
| `universal_product_variants` | 90,989 | Pack/variant records; includes family reference, source product reference, SKU, barcode, pack size, variant, `image_url` |
| `universal_product_images` | 2 | Existing image relation table; links image URLs to `universal_product_id` with primary/source metadata |
| `universal_product_family_members` | 53,382 | Maps source universal products into families |
| `product_categories` | 158 | 22 top-level departments and 136 child categories |

Image coverage from the read-only count query:

- `universal_products`: 78 have `image_url`; 53,304 do not. 36,630 have `candidate_image_url`; 37,078 have `source_url`.
- `universal_product_variants`: 36,708 have `image_url`; 54,281 do not.
- `universal_product_families`: 22,882 have `image_url`; 47,556 do not.

These are database counts, not a claim that the populated URLs are valid, current, rights-cleared, or visually correct.

## Data model rules

1. Treat `universal_products` as the source-level product identity and retain its UUID as the discovery target.
2. Respect the family/variant graph:
   - `universal_product_family_members.source_universal_product_id` -> `universal_products.id`
   - `universal_product_family_members.family_id` -> `universal_product_families.id`
   - `universal_product_variants.universal_product_id` -> `universal_product_families.id`
   - `universal_product_variants.source_universal_product_id` -> `universal_products.id`
3. Pack size, unit, product variant, packaging type and barcode are part of image identity. Do not match a 500 ml pack to a 1 L pack.
4. Vendor-owned `products` are not the master image source. Approved master imagery must not be independently copied into vendor-specific records.
5. Preserve existing images. Never replace an existing image automatically.

## Discovery and review workflow

1. Read catalogue records in bounded, resumable batches.
2. Skip products already having a valid approved primary image, unless an admin explicitly requests re-review.
3. Build search queries from brand + exact product name + pack size + variant + barcode where available.
4. Search official manufacturer/brand product pages and official media/product assets first. Other sources are lower priority and must carry provenance and usage-rights evidence.
5. Collect multiple candidates with source page URL, direct image URL, source domain, image dimensions, MIME type, transparency/white-background assessment, detected pack text, and confidence signals.
6. Reject unsafe URLs, redirects to untrusted hosts, non-image responses, tiny images, malformed files, and candidates with pack-size/brand mismatches.
7. Show candidates to an administrator with the catalogue identity and side-by-side previews.
8. Admin actions: approve one candidate, reject, request more candidates, or mark no suitable image. Record reviewer, timestamp, and decision.
9. Only after approval: fetch the approved source under strict network-safety controls, process a standardized derivative (prefer original white/transparent product photography; do not fabricate packaging), upload to the configured Supabase Storage bucket, then link it to the correct master record in a separately authorized write step.
10. Keep source URL, image URL, source domain, rights/permission evidence, attribution, content hash, processing metadata, reviewer and approval audit trail.

## Image quality policy

- Prefer clean product-only photography on a pure white (#FFFFFF) or transparent background.
- Preserve package artwork, labels, colours, proportions and readable text.
- Do not use lifestyle banners, collages, watermarked images, retailer UI screenshots, or visually similar but wrong pack sizes.
- Do not remove a real package background if that would alter the product or create misleading edges. White-background normalization is permitted only after approval and must preserve the original source.
- Never infer that an image is free to reuse merely because it is publicly visible on an official website. Store source and rights status; require the appropriate permission/licence or documented internal authorization before production publication.

## Safety and access

- Initial database integration is read-only.
- No schema changes, table writes, Storage uploads, or catalogue updates during the discovery-only phase.
- Keep Supabase credentials server-side. Never expose a service-role/secret key in browser code or commit secrets.
- Use least-privilege credentials and read-only SQL for catalogue inspection.
- Enforce URL/SSRF protections, DNS/IP checks, content-type and file-size limits, and safe image decoding.
- The Supabase schema inspection reported 69 public tables with RLS disabled, including sensitive commerce tables and `universal_product_images`. This is a critical existing database security issue. RLS must be reviewed table-by-table with correct policies; enabling it indiscriminately could break the existing applications. RivoImage must not attempt to fix or alter those policies automatically.

## Initial implementation milestones

- [ ] Define the application architecture and environment configuration.
- [ ] Implement a read-only Supabase catalogue adapter.
- [ ] Implement batch selection and image-coverage reporting.
- [ ] Implement official-domain-first candidate discovery.
- [ ] Implement candidate metadata, validation and confidence scoring.
- [ ] Implement an admin review UI and durable review queue (writes only to a separately approved RivoImage-owned queue).
- [ ] Implement the explicitly approved upload/link workflow.
- [ ] Add tests for exact variant matching, URL safety, provenance, approval gates and non-destructive updates.

## Current status

Repository initialized with this design document only. Database inspection so far was read-only; no production data or schema has been modified.
