# Jersey Junkers® /guides/ resource center (prototype)

Nothing here is deployed. All guides are `status: "review"` (noindex, excluded from the sitemap and from production builds).

## Build
The site repo (github.com/danedebartolo/jerseyjunkers) is static HTML on Netlify with no build step. Every guide page
reuses the site's real chrome, copied at build time from `what-we-take/index.html`: the <head> analytics (GA4, Google Ads
call conversion, Clarity), fonts, site CSS, promo bar, top bar, gold nav (plus a "Guides" link), mobile menu, footer and
shared scripts.

    python3 build.py --site=/path/to/jerseyjunkers            # production: only "published" guides
    python3 build.py --site=/path/to/jerseyjunkers --preview  # also "review" drafts (noindex, draft banner)
    python3 guides-src/build.py --site=. --out=.               # from the repo root: writes /guides/

Preview locally: build to dist/, copy the repo's images/ into dist/, then `cd dist && python3 -m http.server 8765`.

## Where things live
- `data/pricing.json`: the single source of truth for every Jersey Junkers price. Guides use tokens such as
  `{{tier:half}}`, `{{price:single_item.small.price}}`, `{{surcharge:tv_monitor}}`, `{{withtax:399}}`, `{{tiers_table}}`.
  Change a price here and rebuild; every guide updates.
- `data/company.json`: name, phone, address, credentials, site links.
- `data/authors.json`: real authors and reviewers only.
- `data/guide-index.json`: every planned URL, category and status.
- `content/<slug>.html`: one guide. A JSON `<!--meta ... -->` block (titles, description, status, dates, FAQ,
  sources, related guides, service links), then the body HTML. For nested URLs use `__` (e.g. `new-jersey__monmouth-county.html`).
- `assets/`: CSS (brand tokens at the top to swap for the live site's) and progressive-enhancement JS
  (hub search and filter; CTA click events pushed to an existing GTM dataLayer only).

## Publishing workflow
1. Draft with `status: "review"`; build with `--preview` and review.
2. When approved, set `status: "published"`, `published` (and later `updated`) dates, and a named `author`.
   The build refuses to publish a guide with TODO notes, missing dates, or the generic team author.
3. Production build, deploy `dist/guides/`, add `sitemap-guides.xml` to the sitemap index, request indexing.

Links to guides that aren't published yet render as plain text, so production never ships a 404.

## Proposed repo integration (needs Dane's approval)
1. Add this folder to the repo as `guides-src/`, and block it from being served with a `_redirects` rule
   (`/guides-src/*  /404.html  404!`).
2. Commit the built output into `/guides/`. Netlify keeps publishing the repo root, and the deploy process doesn't change.
3. On first publish: append published guide URLs to `sitemap.xml`, add a "Guides" link to the sitewide nav, and link
   service pages to their guides.
4. Done: `_redirects` sends `/above-ground-pool-removal-cost-nj/` (301) to `/guides/above-ground-pool-removal-cost/`.
