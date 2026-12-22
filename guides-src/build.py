#!/usr/bin/env python3
"""Static builder for the Jersey Junkers(R) /guides/ resource center.

No dependencies beyond Python 3.9+.

    python3 build.py            # production build: only status=published guides are indexable/listed
    python3 build.py --preview  # also lists status=review guides (still noindex) for internal review

Inputs
  data/pricing.json     single source of truth for every Jersey Junkers price
  data/company.json     NAP, links, credentials
  data/categories.json  hub categories
  data/authors.json     real authors/reviewers (never invented)
  data/guide-index.json planning registry of every planned URL
  content/<slug>.html   one guide: JSON meta in a leading <!--meta ... --> block, then body HTML

Output: dist/guides/... plus dist/guides/sitemap-guides.xml
"""
import html
import json
import re
import shutil
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = Path(next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--out=")), str(ROOT / "dist")))
PREVIEW = "--preview" in sys.argv
INDEXABLE = {"published"}
LISTED = {"published", "review"} if PREVIEW else {"published"}

def load(name):
    return json.loads((ROOT / "data" / name).read_text())

PRICING = load("pricing.json")
COMPANY = load("company.json")
CATEGORIES = load("categories.json")
CAT_BY_KEY = {c["key"]: c for c in CATEGORIES}
AUTHORS = load("authors.json")
PLANNED = {g["slug"]: g for g in load("guide-index.json")}
SOURCES = load("sources.json")
SITE = COMPANY["site"]
IMAGES = load("images.json")
IMG_WIDTHS = (720, 1200)
IMAGE_ALT = {}

def build_image(key):
    """Resize a site photo into /guides/img/<key>-<w>.(webp|jpg). Returns (w, h) of the 1200 version."""
    info = IMAGES[key]
    out_dir = DIST / "guides" / "img"
    out_dir.mkdir(parents=True, exist_ok=True)
    src = SITE_REPO / info["src"].lstrip("/")
    try:
        from PIL import Image, ImageOps
    except ImportError:
        raise SystemExit("Guide photos need Pillow: pip install pillow")
    if not src.exists():
        raise SystemExit(f"image {key}: source not found at {src}")
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    dims = []
    for w in IMG_WIDTHS:
        r = im if im.width <= w else im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
        jpg, webp = out_dir / f"{key}-{w}.jpg", out_dir / f"{key}-{w}.webp"
        if w != IMG_WIDTHS[-1] and im.width <= w:
            dims.append(r.size)  # small photo: only the largest file is written
            continue
        if not jpg.exists():
            r.save(jpg, "JPEG", quality=80, optimize=True, progressive=True)
        if not webp.exists():
            r.save(webp, "WEBP", quality=78, method=6)
        dims.append(r.size)
    return dims

def figure(key):
    info = IMAGES[key]
    (w1, _), (w, h) = build_image(key)
    base = f"/guides/img/{key}"
    def ss(ext):
        return f"{base}-1200.{ext} {w}w" if w1 == w else f"{base}-720.{ext} {w1}w, {base}-1200.{ext} {w}w"
    return (f'<figure class="jjg-figure"><picture>'
            f'<source type="image/webp" srcset="{ss("webp")}" sizes="(max-width: 760px) 100vw, 736px">'
            f'<img src="{base}-1200.jpg" srcset="{ss("jpg")}" sizes="(max-width: 760px) 100vw, 736px" '
            f'width="{w}" height="{h}" alt="{esc(info["alt"])}" loading="lazy" decoding="async"></picture>'
            f'<figcaption>{esc(info["caption"])}</figcaption></figure>')
TAX = PRICING["sales_tax_rate"]
warnings = []

# ---------------------------------------------------------------- tokens
def money(n):
    n = float(n)
    return f"${n:,.0f}" if n == int(n) else f"${n:,.2f}"

def dig(obj, path):
    for part in path.split("."):
        obj = obj[int(part)] if isinstance(obj, list) else obj[part]
    return obj

TIERS = {t["key"]: t for t in PRICING["volume_tiers"]}
SURCH = {s["key"]: s for s in PRICING["surcharges"]}

def surcharge_text(s):
    return f"{s['percent']}%" if "percent" in s else money(s["amount"])

def ul(items, cls=""):
    c = f' class="{cls}"' if cls else ""
    return f"<ul{c}>" + "".join(f"<li>{html.escape(i)}</li>" for i in items) + "</ul>"

def tiers_table(material="junk"):
    """Load prices. {{tiers_table:carpet}} describes each load in carpet instead of junk."""
    def note(t):
        n = t.get("note", "")
        return n if material == "junk" else n.split(", or ")[0].replace("of junk", f"of {material}")
    rows = "".join(
        f"<tr><td>{html.escape(t['label'])}</td><td>{money(t['price'])}</td><td>{html.escape(note(t))}</td></tr>"
        for t in PRICING["volume_tiers"])
    return ('<div class="jjg-table-wrap"><table class="jjg-price-table"><caption>Jersey Junkers® published load prices (before tax) '
            f'<span class="jjg-source-tag jjg-tag-published">Jersey Junkers® price</span></caption><thead><tr><th scope="col">Load size</th>'
            f'<th scope="col">Price</th><th scope="col">Notes</th></tr></thead>'
            f"<tbody>{rows}</tbody></table></div>")

def surcharges_table():
    rows = "".join(f"<tr><td>{html.escape(s['label'])}</td><td>+{surcharge_text(s)}{' ' + s['unit'] if 'unit' in s else ''}</td></tr>"
                   for s in PRICING["surcharges"])
    return ('<div class="jjg-table-wrap"><table><caption>Jersey Junkers® item fees (before tax) '
            '<span class="jjg-source-tag jjg-tag-published">Jersey Junkers® price</span></caption>'
            '<thead><tr><th scope="col">Item or condition</th><th scope="col">Fee</th></tr></thead>'
            f"<tbody>{rows}</tbody></table></div>")

def render_tokens(text):
    def sub(m):
        kind, _, arg = m.group(1).partition(":")
        if kind == "price":
            return money(dig(PRICING, arg))
        if kind == "tier":
            return money(TIERS[arg]["price"])
        if kind == "surcharge":
            return surcharge_text(SURCH[arg])
        if kind == "money":
            return money(arg)
        if kind == "withtax":
            return money(round(float(arg) * (1 + TAX), 2))
        if kind == "company":
            return html.escape(str(dig(COMPANY, arg)))
        if kind == "link":
            return COMPANY["links"][arg]
        if kind == "tiers_table" and arg:
            return tiers_table(arg)
        simple = {
            "tax_rate": f"{TAX*100:.3f}%",
            "step_count": str(len(PRICING["volume_steps"])),
            "steps_list": ", ".join(money(s) for s in PRICING["volume_steps"]),
            "tiers_table": tiers_table(),
            "surcharges_table": surcharges_table(),
            "included_list": ul(PRICING["included"], "jjg-checklist"),
            "may_cost_extra_list": ul(PRICING["may_cost_extra"]),
        }
        if kind in simple:
            return simple[kind]
        raise KeyError(f"unknown token {{{{{m.group(1)}}}}}")
    return re.sub(r"\{\{([a-z_]+(?::[^}]+)?)\}\}", sub, text)

# ---------------------------------------------------------------- content
def stack_tables(body):
    """Mark tables whose text columns get squeezed on a phone. guides.css turns each row of a .jjg-stack
    table into a full-width block there, using data-label for the column names. The ARIA roles keep it a
    table for screen readers, because display:block drops the built-in ones."""
    def text(cell):
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", cell)).strip()
    def one(m):
        t = m.group(0)
        heads = [text(h) for h in re.findall(r"<th\b[^>]*>(.*?)</th>", t, flags=re.S)]
        rows = [re.findall(r"<td\b[^>]*>(.*?)</td>", r, flags=re.S) for r in re.findall(r"<tr\b.*?</tr>", t, flags=re.S)]
        if len(heads) < 3 and not any(len(text(c)) > 60 for r in rows for c in r[1:]):
            return t
        cls = "jjg-stack" if len(heads) > 2 else "jjg-stack jjg-stack-2"
        t = re.sub(r'<table class="([^"]*)"', rf'<table class="\1 {cls}"', t, count=1) if re.match(r"<table class", t) \
            else t.replace("<table", f'<table class="{cls}"', 1)
        def row(r):
            i = iter(heads)
            def cell(_):
                h = next(i)
                return f'<td role="cell" data-label="{html.escape(html.unescape(h))}"' if h else '<td role="cell"'
            return re.sub(r"<td\b", cell, r.group(0)).replace("<tr", '<tr role="row"', 1)
        t = re.sub(r"<tr\b.*?</tr>", row, t, flags=re.S)
        t = re.sub(r"<th\b", '<th role="columnheader"', t)
        t = re.sub(r"<(thead|tbody)\b", r'<\1 role="rowgroup"', t)
        return t.replace("<table", '<table role="table"', 1)
    return re.sub(r"<table\b.*?</table>", one, body, flags=re.S)

def parse(path):
    raw = path.read_text()
    m = re.match(r"\s*<!--meta\s*(\{.*?\})\s*-->", raw, re.S)
    if not m:
        raise ValueError(f"{path.name}: missing <!--meta {{...}} --> block")
    meta = json.loads(m.group(1))
    meta["slug"] = path.stem.replace("__", "/")
    meta["sources"] = [SOURCES[x] if isinstance(x, str) else x for x in meta.get("sources", [])]
    meta.setdefault("takeaways", []); meta.setdefault("faq", []); meta.setdefault("related", []); meta.setdefault("service_links", [])
    meta.setdefault("author", "jj-team"); meta.setdefault("reviewer", None); meta.setdefault("status", "review")
    meta.setdefault("published", None); meta.setdefault("updated", None); meta.setdefault("review_by", "2027-12-01")
    meta["body_src"] = raw[m.end():]
    return meta

def url_for(slug):
    return f"/guides/{slug}/" if slug else "/guides/"

GUIDES = {}
for p in sorted((ROOT / "content").glob("*.html")):
    g = parse(p)
    GUIDES[g["slug"]] = g

def live(slug):
    return slug == "" or (slug in GUIDES and GUIDES[slug]["status"] in LISTED)

def fix_internal_links(body, slug):
    """Links to guides that are not part of this build become plain text, so a deploy never ships a 404."""
    def sub(m):
        target = m.group(1)[len("/guides/"):].strip("/")
        if live(target):
            return m.group(0)
        warnings.append(f"{slug}: link to unbuilt guide /guides/{target}/ rendered as text")
        return f'<span class="jjg-pending-link">{m.group(2)}</span>'
    return re.sub(r'<a href="(/guides/[^"#]*)">(.*?)</a>', sub, body, flags=re.S)

def toc(body):
    items = re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', body, re.S)
    if len(items) < 3:
        return ""
    lis = "".join(f'<li><a href="#{i}">{re.sub("<.*?>", "", t)}</a></li>' for i, t in items)
    return f'<nav class="jjg-toc" aria-label="On this page"><p class="jjg-toc-title">On this page</p><ol>{lis}</ol></nav>'

# ---------------------------------------------------------------- page chrome
def esc(s):
    return html.escape(s or "", quote=True)

# The guides reuse the live site's own chrome: <head> analytics/fonts/CSS, promo bar, top bar, gold nav,
# mobile menu, footer and shared scripts are copied at build time from one existing page of the site repo,
# so the guides always match the site without duplicating its header/footer by hand.
SITE_REPO = Path(next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--site=")), str(ROOT.parent / "site")))
CHROME_PAGE = "what-we-take/index.html"

def extract_chrome():
    src = (SITE_REPO / CHROME_PAGE).read_text()
    head_in = src[src.index("<head>") + 6:src.index("</head>")]
    drop = [r"<title>.*?</title>", r'<meta name="description"[^>]*>', r'<link rel="canonical"[^>]*>',
            r'<meta name="robots"[^>]*>', r'<meta property="og:[^>]*>', r'<meta name="twitter:[^>]*>',
            r'<script type="application/ld\+json">.*?</script>', r"<script>UPLOADCARE.*?</script>",
            r'<script src="https://ucarecdn[^>]*></script>']
    for d in drop:
        head_in = re.sub(d, "", head_in, flags=re.S)
    head_in = re.sub(r"\n{3,}", "\n\n", head_in)
    body = src[src.index("<body>") + 6:]
    i = body.index('<div class="mm-cta">')
    top_end = body.index("</div>\n</div>", i) + len("</div>\n</div>")
    top = body[:top_end]
    # "Guides" lives in the About menu (Good to Know) and the footer Company column of the site pages themselves
    f0 = body.index("<footer")
    f1 = body.index("</footer>", f0) + len("</footer>")
    foot = body[f0:f1]
    rest = body[f1:]
    modal = re.search(r'<div class="pt-modal".*?</div>', rest, re.S)
    scripts = [m.group(0) for m in re.finditer(r"<script>.*?</script>", rest, re.S)
               if "menu-toggle" in m.group(0) or "ptermsbtn" in m.group(0)]
    if not scripts or "gtag(" not in head_in:
        raise SystemExit(f"Chrome extraction failed from {CHROME_PAGE}: check the page structure")
    foot += "\n" + (modal.group(0) if modal else "") + "\n" + "\n".join(scripts)
    return head_in, top, foot

CHROME_HEAD, CHROME_TOP, CHROME_FOOT = extract_chrome()

def tel_attrs():
    t = COMPANY["phone_tel"].lstrip("+1")
    return f'href="tel:{t}" onclick="return gtag_report_conversion(\'tel:{t}\');"'

def head(title, desc, canonical, robots, og_type="article", extra="", image=None):
    og_img = image or COMPANY["og_image"]
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
{CHROME_HEAD}
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="{robots}">
<link rel="canonical" href="{canonical}">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="Jersey Junkers">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{canonical}">
<meta property="og:image" content="{og_img}">{'<meta property="og:image:alt" content="' + esc(IMAGE_ALT.get(og_img, "")) + '">' if og_img in IMAGE_ALT else ''}
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{og_img}">
<link rel="stylesheet" href="/guides/assets/guides.css">
<script src="/guides/assets/guides.js" defer></script>
{extra}
</head>
<body>
{CHROME_TOP}
"""

def footer():
    return CHROME_FOOT + "\n</body>\n</html>\n"

def jsonld(obj):
    return f'<script type="application/ld+json">{json.dumps(obj, ensure_ascii=False)}</script>'

def breadcrumbs(trail):
    lis = "".join(
        f'<li><a href="{u}">{esc(n)}</a></li>' if u else f'<li aria-current="page">{esc(n)}</li>' for n, u in trail)
    ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, **({"item": SITE + u} if u else {})} for i, (n, u) in enumerate(trail)]}
    return f'<nav class="jjg-breadcrumbs" aria-label="Breadcrumb"><ol>{lis}</ol></nav>', ld

# Services we quote before booking (Dane 2026-12-21): these guides get
# "Request a quote" and "Call" buttons instead of booking or pricing buttons.
QUOTE_FIRST = {
    "above-ground-pool-removal-cost", "basketball-hoop-removal-cost", "built-in-removal-cost",
    "carpet-removal-cost", "construction-debris-removal-cost", "deck-removal-cost",
    "estate-cleanout-cost", "hoarding-cleanout-cost", "hot-tub-removal-cost",
    "piano-removal-cost", "pool-table-removal-cost", "riding-mower-removal-cost",
    "shed-removal-cost", "swing-set-removal-cost", "trampoline-removal-cost",
}

def is_quote_first(g):
    return g["slug"] in QUOTE_FIRST or g.get("quote_first") is True

# Plain names for the service pages, used in the one-line link under each guide's buttons.
SERVICE_PAGES = {
    "/our-services/above-ground-pool-removal/": "above-ground pool removal service",
    "/our-services/appliance-removal/": "appliance removal service",
    "/our-services/basketball-hoop-removal/": "basketball hoop removal service",
    "/our-services/billiard-table-removal/": "pool table removal service",
    "/our-services/built-in-removal/": "built-in removal service",
    "/our-services/cleanouts/": "cleanout service",
    "/our-services/construction-waste-removal/": "construction debris removal service",
    "/our-services/deck-removal/": "deck removal service",
    "/our-services/e-waste-removal/": "electronics removal service",
    "/our-services/estate-clean-outs/": "estate cleanout service",
    "/our-services/furniture-removal/": "furniture removal service",
    "/our-services/hoarding-cleanup/": "hoarding cleanout service",
    "/our-services/hot-tub-removal/": "hot tub removal service",
    "/our-services/junk-removal/": "junk removal service",
    "/our-services/riding-mower-removal/": "riding mower removal service",
    "/our-services/shed-removal/": "shed removal service",
    "/our-services/storage-unit-junk-removal/": "storage unit cleanout service",
    "/our-services/swing-set-removal/": "swing set removal service",
    "/our-services/trampoline-removal/": "trampoline removal service",
    "/commercial/": "commercial junk removal service",
    "/commercial-bulk-pickup/": "monthly bulk pickup program",
    "/locations/mercer-county-service/": "junk removal service in Mercer County",
    "/locations/middlesex-county-service/": "junk removal service in Middlesex County",
    "/locations/monmouth-county-service/": "junk removal service in Monmouth County",
    "/locations/ocean-county-service/": "junk removal service in Ocean County",
    "/locations/somerset-county-service/": "junk removal service in Somerset County",
}

def service_line(g):
    """One line linking a guide to its service page: the first service_links entry that is a service page."""
    for link in g["service_links"]:
        name = SERVICE_PAGES.get(link["href"])
        if name:
            return f'\n  <p class="jjg-cta-more">Learn more about our <a href="{link["href"]}">{name}</a>.</p>'
    return ""

def cta_block(g):
    if is_quote_first(g):
        return f"""<aside class="jjg-cta-card" aria-label="Get a quote from Jersey Junkers®">
  <p class="jjg-cta-title">Want a price for your job?</p>
  <p>Every one of these jobs is a little different, so we quote it first. Send a few photos or give us a call, and you'll have a price before we book anything. We serve Monmouth, Ocean, Middlesex, Mercer, and Somerset counties.</p>
  <div class="jjg-cta-actions">
    <a class="jjg-btn jjg-btn-primary" href="{COMPANY['links']['quote']}" data-jj-event="quote_click">Request a quote</a>
    <a class="jjg-btn" {tel_attrs()} data-jj-event="phone_click">Call {COMPANY['phone_display']}</a>
  </div>{service_line(g)}
</aside>"""
    cat = g["category"]
    if cat == "pricing":
        primary = ("View upfront pricing", COMPANY["links"]["pricing"], "pricing_click")
    elif cat in ("situational",):
        primary = ("Request an estimate", COMPANY["links"]["quote"], "quote_click")
    else:
        primary = ("See what we take", COMPANY["links"]["what_we_take"], "what_we_take_click")
    return f"""<aside class="jjg-cta-card" aria-label="Get help from Jersey Junkers®">
  <p class="jjg-cta-title">Want it gone without the lifting?</p>
  <p>Upfront pricing, two-hour arrival windows, and same- or next-day availability in Monmouth, Ocean, Middlesex, Mercer, and Somerset counties.</p>
  <div class="jjg-cta-actions">
    <a class="jjg-btn jjg-btn-primary" href="{COMPANY['links']['book']}" data-jj-event="book_click">Check availability</a>
    <a class="jjg-btn" href="{primary[1]}" data-jj-event="{primary[2]}">{primary[0]}</a>
    <a class="jjg-btn jjg-btn-link" {tel_attrs()} data-jj-event="phone_click">Call {COMPANY['phone_display']}</a>
  </div>{service_line(g)}
</aside>"""

def request_form(slug="hub"):
    """'Request a guide' form. Posts to /api/guide-request (netlify/functions/guide-request.mjs).
    Email is optional and used only for one 'it's published' message."""
    return f"""<details class="jjg-request" id="request-guide">
<summary><span class="jjg-request-q">Can't find what you need?</span> <span class="jjg-request-cta">Request a guide</span></summary>
<p>Tell us what you'd like explained. We read every request and use them to decide what to write next.</p>
<form class="jjg-request-form" data-page="{esc(slug)}" action="/api/guide-request" method="post" novalidate>
  <input type="hidden" name="page" value="{esc(slug)}">
  <label for="rq-topic">What should we write about?</label>
  <input id="rq-topic" name="topic" type="text" maxlength="200" required placeholder="e.g. How to get rid of an old piano in Ocean County">
  <label for="rq-details">Anything else we should know? <span class="jjg-optional">(optional)</span></label>
  <textarea id="rq-details" name="details" maxlength="1000" rows="3"></textarea>
  <div class="jjg-request-notify">
    <input id="rq-notify" name="notify" type="checkbox">
    <label for="rq-notify">Email me when this guide is published</label>
  </div>
  <div class="jjg-request-email">
    <label for="rq-email">Your email</label>
    <input id="rq-email" name="email" type="email" maxlength="200" autocomplete="email">
    <p class="jjg-request-consent">We'll use your email only to send one message when this guide is published. We won't add you to a mailing list, and we delete your email after that message is sent, or after 12 months if we don't write the guide. See our <a href="/privacy-policy/">privacy policy</a>.</p>
  </div>
  <div class="jjg-hp" aria-hidden="true"><label for="rq-website">Leave this empty</label><input id="rq-website" name="website" type="text" tabindex="-1" autocomplete="off"></div>
  <button class="jjg-btn jjg-btn-primary" type="submit">Send request</button>
  <p class="jjg-request-status" role="status" aria-live="polite"></p>
</form>
</details>"""

def fmt_date(d):
    if not d:
        return None
    y, m, dd = map(int, d.split("-"))
    return date(y, m, dd).strftime("%B %-d, %Y")

# ---------------------------------------------------------------- guide page
def render_guide(g):
    slug = g["slug"]
    url = url_for(slug)
    canonical = SITE + url
    indexable = g["status"] in INDEXABLE
    robots = "index, follow, max-image-preview:large" if indexable else "noindex, nofollow"
    cat = CAT_BY_KEY[g["category"]]
    body = stack_tables(fix_internal_links(render_tokens(g["body_src"]), slug))
    quick = render_tokens(g.get("quick_answer", ""))
    takeaways = [render_tokens(t) for t in g.get("takeaways", [])]
    faq = [{"q": render_tokens(f["q"]), "a": render_tokens(f["a"])} for f in g.get("faq", [])]
    author = AUTHORS[g["author"]]
    reviewer = AUTHORS.get(g.get("reviewer") or "")

    trail = [("Home", "/"), ("Guides", "/guides/"), (cat["label"], f"/guides/#{cat['key']}"), (g["title"], None)]
    if g["category"] == "about":
        trail = [("Home", "/"), ("Guides", "/guides/"), (g["title"], None)]
    crumbs_html, crumbs_ld = breadcrumbs(trail)

    article_ld = {
        "@context": "https://schema.org", "@type": "Article",
        "headline": g["title"], "description": g["description"],
        "mainEntityOfPage": canonical,
        "author": {"@type": author["type"], "name": author["name"], "url": SITE + author["url"]},
        "publisher": {"@type": "Organization", "name": "Jersey Junkers®", "url": SITE, "logo": {"@type": "ImageObject", "url": COMPANY["logo"]}},
    }
    fig_html, og_image = "", None
    if g.get("image"):
        if g["image"] not in IMAGES:
            raise SystemExit(f"{slug}: unknown image {g['image']}")
        fig_html = figure(g["image"])
        og_image = f"{SITE}/guides/img/{g['image']}-1200.jpg"
        IMAGE_ALT[og_image] = IMAGES[g["image"]]["alt"]
        article_ld["image"] = og_image
    else:
        article_ld["image"] = COMPANY["og_image"]
        warnings.append(f"{slug}: no photo yet")
    if g.get("published"):
        article_ld["datePublished"] = g["published"]
    if g.get("updated") or g.get("published"):
        article_ld["dateModified"] = g.get("updated") or g["published"]
    if reviewer:
        article_ld["reviewedBy"] = {"@type": reviewer["type"], "name": reviewer["name"]}

    draft_banner = "" if indexable else (
        '<div class="jjg-draft-banner" role="status"><strong>Draft for review.</strong> Not indexed and not linked from the live site. '
        + esc(g.get("quote_note", "")) + "</div>")

    dates = []
    if g.get("published"):
        dates.append(f'Published <time datetime="{g["published"]}">{fmt_date(g["published"])}</time>')
    if g.get("updated"):
        dates.append(f'Updated <time datetime="{g["updated"]}">{fmt_date(g["updated"])}</time>')
    if not dates:
        dates.append("Not yet published")
    byline = f'<p class="jjg-byline">By <a href="{author["url"]}">{esc(author["name"])}</a>'
    if reviewer:
        byline += f' · Reviewed by {esc(reviewer["name"])}'
    byline += " · " + " · ".join(dates) + "</p>"

    qa = f'<section class="jjg-quick-answer" aria-labelledby="quick-answer-title"><h2 id="quick-answer-title" class="jjg-qa-title">Quick answer</h2>{quick}</section>' if quick else ""
    kt = ""
    if takeaways:
        kt = '<section class="jjg-takeaways" aria-labelledby="kt-title"><h2 id="kt-title">Key takeaways</h2><ul>' + "".join(f"<li>{t}</li>" for t in takeaways) + "</ul></section>"
    faq_html = ""
    if faq:
        faq_html = '<section class="jjg-faq" aria-labelledby="faq"><h2 id="faq">Frequently asked questions</h2>' + "".join(
            f'<details><summary>{esc(f["q"])}</summary><p>{f["a"]}</p></details>' for f in faq) + "</section>"
    src_html = ""
    if g.get("sources"):
        src_html = '<details class="jjg-sources"><summary>Sources and how we check facts</summary><ol>' + "".join(
            f'<li><a href="{esc(s["url"])}" rel="noopener">{esc(s["label"])}</a>, accessed {fmt_date(s["accessed"])}</li>' for s in g["sources"]) + "</ol>{METHOD_NOTE}</details>"

    related = [r for r in g.get("related", []) if r in GUIDES and GUIDES[r]["status"] in LISTED]
    missing = [r for r in g.get("related", []) if r not in related]
    if missing:
        warnings.append(f"{slug}: related guides not yet built: {', '.join(missing)}")
    rel_html = ""
    if related:
        rel_html = '<section class="jjg-related" aria-labelledby="related"><h2 id="related">Keep reading</h2><ul class="jjg-link-list">'
        rel_html += "".join(f'<li><a href="{url_for(r)}">{esc(GUIDES[r]["title"])}</a></li>' for r in related[:3])
        rel_html += "</ul>"
        if g["category"] != "about":
            rel_html += '<p class="jjg-request-link">Have a question we haven\'t answered? <a href="/guides/all/#request-guide">Request a guide</a>.</p>'
        rel_html += "</section>"

    src_html = src_html.replace("{METHOD_NOTE}", fix_internal_links('<p class="jjg-method-note">Prices labeled “Jersey Junkers® price” come from our live pricing. Read our <a href="/guides/pricing-methodology/">pricing methodology</a> and <a href="/guides/editorial-standards/">editorial standards</a>.</p>', slug))
    method_note = fix_internal_links('<p class="jjg-method-note">Prices labeled “Jersey Junkers® price” come from our live pricing. Read our <a href="/guides/pricing-methodology/">pricing methodology</a> and <a href="/guides/editorial-standards/">editorial standards</a>.</p>', slug)
    page = head(g.get("seo_title") or g["title"], g["description"], canonical, robots, image=og_image,
                extra=jsonld(article_ld) + jsonld(crumbs_ld))
    page += f"""<main id="main" class="jjg-guide" data-guide="{esc(slug)}" data-guide-category="{g['category']}">
{draft_banner}
<div class="wrap jjg">
{crumbs_html}
<header class="jjg-guide-header">
  <p class="jjg-kicker"><a href="/guides/#{cat['key']}">{esc(cat['label'])}</a></p>
  <h1>{esc(g['title'])}</h1>
  {byline}
</header>
<div class="jjg-guide-layout">
  <aside class="jjg-guide-aside">{toc(body)}</aside>
  <article class="jjg-guide-body">
    {qa}
    {fig_html}
    {body}
    {cta_block(g) if g['category'] != 'about' else ''}
    {faq_html}
    {rel_html}
    {src_html}
  </article>
</div>
</div>
</main>
"""
    if g["category"] != "about":
        if is_quote_first(g):
            page += f'<div class="jjg-sticky-cta" aria-hidden="false"><a class="jjg-btn jjg-btn-primary" href="{COMPANY["links"]["quote"]}" data-jj-event="quote_click">Get a quote</a><a class="jjg-btn" {tel_attrs()} data-jj-event="phone_click">Call</a></div>'
        else:
            page += f'<div class="jjg-sticky-cta" aria-hidden="false"><a class="jjg-btn jjg-btn-primary" href="{COMPANY["links"]["book"]}" data-jj-event="book_click">Book your pickup</a><a class="jjg-btn" {tel_attrs()} data-jj-event="phone_click">Call</a></div>'
    page += footer()
    out = DIST / url.strip("/") / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)

# ---------------------------------------------------------------- hub
PRICING_GROUPS = [
    ("Start here", ["junk-removal-cost", "how-junk-removal-pricing-works"]),
    ("Furniture & household items", ["furniture-removal-cost", "couch-removal-cost", "mattress-removal-cost", "appliance-removal-cost",
        "refrigerator-removal-cost", "exercise-equipment-removal-cost", "piano-removal-cost", "pool-table-removal-cost", "carpet-removal-cost", "built-in-removal-cost"]),
    ("Outdoor & take-downs", ["hot-tub-removal-cost", "above-ground-pool-removal-cost", "shed-removal-cost", "deck-removal-cost",
        "swing-set-removal-cost", "trampoline-removal-cost", "basketball-hoop-removal-cost", "riding-mower-removal-cost", "construction-debris-removal-cost"]),
    ("Cleanouts", ["cleanout-cost", "storage-unit-cleanout-cost", "estate-cleanout-cost", "hoarding-cleanout-cost", "commercial-junk-removal-cost"]),
]

def render_hub():
    listed = [g for g in GUIDES.values() if g["status"] in LISTED]
    def short(g):
        m = re.match(r"How Much Does (?:an? )?(.+?) Cost(?: in New Jersey)?\?$", g["title"])
        return (m.group(1) + " Cost") if m else g["title"]
    def item(g):
        return (f'<li class="jjg-hub-item" data-title="{esc(g["title"].lower())} {esc(g["description"].lower())}">'
                f'<a href="{url_for(g["slug"])}">{esc(short(g))}</a></li>')
    def lst(items):
        return '<ul class="jjg-hub-list">' + "".join(item(g) for g in items) + "</ul>"
    featured = sorted((g for g in listed if g.get("featured")), key=lambda g: g["featured"])
    browse = [c for c in CATEGORIES if c["key"] != "about" and any(g["category"] == c["key"] for g in listed)]
    tiles = "".join(
        f'<li><a class="jjg-tile" href="#{c["key"]}"><span class="jjg-tile-title">{esc(c["label"])}</span>'
        f'<span class="jjg-tile-desc">{esc(c["blurb"])}</span>'
        f'<span class="jjg-tile-count">{sum(1 for g in listed if g["category"] == c["key"])} guides</span></a></li>' for c in browse)
    sections = ""
    for c in browse:
        items = [g for g in listed if g["category"] == c["key"]]
        if c["key"] == "pricing":
            used = set()
            inner = ""
            for label, slugs in PRICING_GROUPS:
                grp = [GUIDES[s] for s in slugs if s in GUIDES and GUIDES[s] in items]
                used.update(g["slug"] for g in grp)
                if grp:
                    inner += f'<div class="jjg-hub-group"><h3>{esc(label)}</h3>{lst(grp)}</div>'
            rest = [g for g in items if g["slug"] not in used]
            if rest:
                inner += f'<div class="jjg-hub-group"><h3>More</h3>{lst(rest)}</div>'
            body_html = f'<div class="jjg-hub-groups">{inner}</div>'
        else:
            body_html = lst(items)
        sections += (f'<section class="jjg-hub-section" id="{c["key"]}" aria-labelledby="h-{c["key"]}">'
                     f'<h2 id="h-{c["key"]}">{esc(c["label"])}</h2>{body_html}'
                     f'<p class="jjg-back-top"><a href="#guide-search">Back to top</a></p></section>')
    crumbs_html, crumbs_ld = breadcrumbs([("Home", "/"), ("Guides", None)])
    title = "Junk Removal Guides: Costs, Disposal & How-Tos | Jersey Junkers®"
    desc = "Real junk removal prices, New Jersey disposal rules, and plain-English how-tos from a Central NJ junk removal company operating since 2012."
    coll_ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": "Jersey Junkers® Guides", "url": SITE + "/guides/",
               "description": desc, "hasPart": [{"@type": "Article", "headline": g["title"], "url": SITE + url_for(g["slug"])} for g in listed if g["status"] == "published"]}
    any_published = any(g["status"] == "published" for g in GUIDES.values())
    robots = "index, follow" if any_published else "noindex, nofollow"
    PICKER = [("🛋️", "Couch", "couch-removal-cost"), ("🛏️", "Mattress", "mattress-removal-cost"), ("🪑", "Furniture", "furniture-removal-cost"),
              ("🧊", "Fridge or appliance", "appliance-removal-cost"), ("📺", "TV or electronics", "how-to-dispose-of-electronics"),
              ("🏋️", "Exercise equipment", "exercise-equipment-removal-cost"), ("🎱", "Pool table", "pool-table-removal-cost"), ("🎹", "Piano", "piano-removal-cost"),
              ("🗄️", "Built-in cabinets", "built-in-removal-cost"), ("🧶", "Carpet", "carpet-removal-cost"), ("🛞", "Tires", "how-to-dispose-of-tires"),
              ("🛁", "Hot tub", "hot-tub-removal-cost"), ("🏊", "Above-ground pool", "above-ground-pool-removal-cost"),
              ("🏚️", "Shed", "shed-removal-cost"), ("🪵", "Deck", "deck-removal-cost"), ("🛝", "Swing set", "swing-set-removal-cost"),
              ("🤸", "Trampoline", "trampoline-removal-cost"), ("🏀", "Basketball hoop", "basketball-hoop-removal-cost"), ("🚜", "Riding mower", "riding-mower-removal-cost"),
              ("🔨", "Renovation debris", "construction-debris-removal-cost"), ("🏠", "Room or house cleanout", "cleanout-cost"), ("🚗", "Garage cleanout", "garage-cleanout-guide"),
              ("🖼️", "Estate cleanout", "estate-cleanout-cost"), ("📦", "Storage unit", "storage-unit-cleanout-cost"),
              ("🧹", "Hoarding cleanup", "hoarding-cleanout-cost"), ("🏢", "Business or office", "commercial-junk-removal-cost")]
    ICON_DIR = ROOT / "icons"
    def pick_icon(i, s):
        f = ICON_DIR / f"{s}.png"
        if f.exists():
            outd = DIST / "guides" / "icons"; outd.mkdir(parents=True, exist_ok=True)
            from PIL import Image
            Image.open(f).convert("RGBA").resize((128, 128), Image.LANCZOS).save(outd / f"{s}.webp", "WEBP", quality=82, method=6)
            return f'<img class="jjg-pick-img" src="/guides/icons/{s}.webp" alt="" width="64" height="64" loading="lazy">'
        return i
    picker = "".join(f'<li><a class="jjg-pick" href="{url_for(s)}" data-jj-event="picker_click"><span class="jjg-pick-ico" aria-hidden="true">{pick_icon(i, s)}</span>{esc(l)}</a></li>'
                     for i, l, s in PICKER if s in GUIDES and GUIDES[s]["status"] in LISTED)
    tax_txt = render_tokens("{{tax_rate}}")
    jump = " · ".join(f'<a href="#{c["key"]}">{esc(c["label"])}</a>' for c in browse)
    popular = "".join(f'<li><a href="{url_for(g["slug"])}">{esc(short(g))}</a></li>' for g in featured)
    banner = '' if any_published else '<div class="jjg-draft-banner" role="status"><strong>Draft for review.</strong> The hub stays noindex until the first guide is approved.</div>'
    search_box = f"""<form class="jjg-hub-search" role="search" action="/guides/" onsubmit="return false">
  <label for="guide-search" class="jjg-sr">Search our guides</label>
  <input id="guide-search" type="search" placeholder="Search our guides" autocomplete="off">
</form>
<p class="jjg-results-count" aria-live="polite"></p>
<p class="jjg-no-results" hidden>No guide matches that yet. <a href="{url_for('all')}#request-guide">Request one</a> and we may write it.</p>"""
    flat = '<div class="jjg-hub-sections jjg-search-results" hidden><ul class="jjg-hub-list">' + "".join(item(g) for g in sorted(listed, key=lambda g: short(g))) + "</ul></div>"

    # Hub: picker, search, link to the full index
    page = head(title, desc, SITE + "/guides/", robots, og_type="website", extra=jsonld(coll_ld) + jsonld(crumbs_ld))
    hero_img = IMAGES["crew-hauling"]["src"]
    chips = "".join(f'<button type="button" class="jjg-chip" data-q="{esc(q)}">{esc(q)}</button>' for q in
                    ["couch", "hot tub", "mattress", "estate cleanout", "tires", "donate furniture"])
    page += f"""<main id="main" class="jjg-hub">
{banner}
<header class="hero photo jjg-hub-photo" style="background-image:linear-gradient(rgba(18,18,16,.62),rgba(18,18,16,.78)),url('{hero_img}')"><div class="wrap jjg">
<div class="kicker" style="color:var(--gold)">Jersey Junkers® guides</div>
<h1>What do you need to <span>get rid of?</span></h1>
<p class="lead">Costs, disposal rules, and free options in New Jersey, from a local junk removal crew.</p>
{search_box}
<div class="jjg-chips-row"><span>Try:</span>{chips}</div>
<p class="jjg-see-all"><a href="{url_for('all')}">See all our guides →</a></p>
</div></header>
<div class="wrap jjg">
{flat}
<div class="jjg-pick-block">
<h2 class="jjg-pick-head">Or tap what you have</h2>
<nav class="jjg-picker-wrap" aria-label="Choose an item"><ul class="jjg-picker">{picker}</ul></nav>
<div class="jjg-missing">
<p class="jjg-missing-head">Don't see what you're looking for?</p>
<p><a href="#guide-search" class="jjg-focus-search">Search our guides</a>, <a href="{url_for('all')}">browse all of them</a>, or <a href="{url_for('all')}?request=1#request-guide">request a guide</a> and we may write it for you.</p>
</div>
</div>
</div>
</main>
"""
    page += footer()
    (DIST / "guides").mkdir(parents=True, exist_ok=True)
    (DIST / "guides" / "index.html").write_text(page)

    # Full index: every guide by topic, with a short description
    def ditem(g):
        return (f'<li class="jjg-hub-item" data-title="{esc(g["title"].lower())} {esc(g["description"].lower())}">'
                f'<a href="{url_for(g["slug"])}">{esc(g["title"])}</a><span class="jjg-item-desc">{esc(g["description"])}</span></li>')
    all_sections = ""
    for c in browse:
        items = [g for g in listed if g["category"] == c["key"]]
        if c["key"] == "pricing":
            order = [s for _, slugs in PRICING_GROUPS for s in slugs]
            items.sort(key=lambda g: order.index(g["slug"]) if g["slug"] in order else 999)
        all_sections += (f'<section class="jjg-hub-section" id="{c["key"]}" aria-labelledby="h-{c["key"]}">'
                         f'<h2 id="h-{c["key"]}">{esc(c["label"])}</h2><p class="jjg-cat-blurb">{esc(c["blurb"])}</p>'
                         f'<ul class="jjg-desc-list">' + "".join(ditem(g) for g in items) + '</ul>'
                         f'<p class="jjg-back-top"><a href="#main">Back to top</a></p></section>')
    a_crumbs, a_crumbs_ld = breadcrumbs([("Home", "/"), ("Guides", "/guides/"), ("All guides", None)])
    a_title = "All Junk Removal Guides by Topic | Jersey Junkers®"
    a_desc = f"Every Jersey Junkers® guide in one place: {len(listed)} guides on junk removal prices, New Jersey disposal rules, comparisons, and cleanouts."
    page = head(a_title, a_desc, SITE + url_for("all"), robots, og_type="website", extra=jsonld(a_crumbs_ld))
    page += f"""<main id="main" class="jjg-hub jjg-all-page">
{banner}
<div class="wrap jjg">
{a_crumbs}
<header class="jjg-hub-hero">
  <h1>All our guides</h1>
  <p class="jjg-lede">{len(listed)} guides on what junk removal costs, how to get rid of things in New Jersey, and how to plan a cleanout.</p>
  {search_box}
  <p class="jjg-jump">Jump to: {jump}</p>
</header>
<div class="jjg-hub-sections">{all_sections}</div>
{request_form()}
<p class="jjg-hub-about">About these guides: <a href="{url_for('editorial-standards')}">how we write them</a> and <a href="{url_for('pricing-methodology')}">where our prices come from</a>.</p>
</div>
</main>
"""
    page += footer()
    (DIST / "guides" / "all").mkdir(parents=True, exist_ok=True)
    (DIST / "guides" / "all" / "index.html").write_text(page)

# ---------------------------------------------------------------- sitemap
def render_sitemap():
    pub = [g for g in GUIDES.values() if g["status"] in INDEXABLE]
    urls = []
    if pub:
        last = max((g.get("updated") or g.get("published") or "") for g in pub)
        urls.append(("/guides/", last))
        urls.append(("/guides/all/", last))
    urls += [(url_for(g["slug"]), g.get("updated") or g.get("published")) for g in pub]
    body = "".join(f"<url><loc>{SITE}{u}</loc>{f'<lastmod>{d}</lastmod>' if d else ''}</url>" for u, d in urls)
    (DIST / "guides" / "sitemap-guides.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>\n')

# ---------------------------------------------------------------- checks
def check(g):
    errs = []
    if g["status"] == "published":
        for f in ("published", "description", "seo_title"):
            if not g.get(f):
                errs.append(f"missing {f}")
        # quote_note is an internal review note (only shown in the draft banner).
        # Published pages must not contain any visible TODO text.
        if "TODO" in g["body_src"]:
            errs.append("has TODO in the page body")
    if len(g.get("seo_title", "")) > 70:
        warnings.append(f"{g['slug']}: title {len(g['seo_title'])} chars (>70)")
    if not 70 <= len(g.get("description", "")) <= 160:
        warnings.append(f"{g['slug']}: description {len(g['description'])} chars")
    if g["slug"] not in PLANNED and g["category"] != "about":
        warnings.append(f"{g['slug']}: not in guide-index.json")
    return errs

def main():
    if (DIST / "guides").exists():
        shutil.rmtree(DIST / "guides")
    (DIST / "guides" / "assets").mkdir(parents=True)
    for a in (ROOT / "assets").iterdir():
        shutil.copy(a, DIST / "guides" / "assets" / a.name)
    failed = False
    for g in GUIDES.values():
        errs = check(g)
        if errs:
            print(f"BLOCKED {g['slug']}: {'; '.join(errs)}")
            failed = True
            continue
        if g["status"] in LISTED:
            render_guide(g)
    render_hub()
    render_sitemap()
    built = sorted(s for s, g in GUIDES.items() if g["status"] in LISTED)
    print(f"Built {len(built)} guide pages + hub ({'preview' if PREVIEW else 'production'}): {', '.join(built)}")
    print(f"Indexable: {[s for s, g in GUIDES.items() if g['status'] in INDEXABLE] or 'none'}")
    print(f"Planned but not written: {len([s for s in PLANNED if s not in GUIDES])}")
    for w in sorted(set(warnings)):
        print("WARN", w)
    sys.exit(1 if failed else 0)

if __name__ == "__main__":
    main()
