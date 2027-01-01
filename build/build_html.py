"""
build_html.py — regenerate index.html from /data/ CSVs + build/static_assets/.
Reads cv_style.css and cv_script.js verbatim; all dynamic content comes from CSVs.
"""
import base64, json, mimetypes, pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from utils import load_all_data, get_profile, parse_semicolon, clean_url, newest_first, press_by_n, TAXONOMY, CAT_LABELS

ROOT   = pathlib.Path(__file__).parent.parent
ASSETS = pathlib.Path(__file__).parent / "static_assets"
OUT    = ROOT / "index.html"


# ── helpers ────────────────────────────────────────────────────────────────

def _e(s):
    """HTML-escape."""
    return str(s).replace("&","&amp;").replace("<","&lt;").replace(">","&gt;").replace('"','&quot;')

def _q(s):
    """JSON-safe string (escape backslash and single-quote)."""
    return str(s).replace("\\","\\\\").replace('"','\\"')

def _yes(value):
    return str(value or "").strip().lower() == "yes"

def _public_email_records(profile):
    candidates = []
    if _yes(profile.get("email_professional_public_visible", "yes")):
        candidates.append(("Mayo Email", profile.get("email_professional", "")))
    if _yes(profile.get("email_personal_public_visible", "no")):
        candidates.append(("Personal Email", profile.get("email_personal", "")))

    seen = set()
    records = []
    for label, email in candidates:
        email = str(email or "").strip()
        key = email.lower()
        if email and key not in seen:
            seen.add(key)
            records.append((label, email))
    return records

def _public_emails(profile):
    return [email for _, email in _public_email_records(profile)]

def _primary_public_email(profile):
    emails = _public_emails(profile)
    return emails[0] if emails else ""

def _email_parts(email):
    return (str(email).split("@") + [""])[:2]

def _email_link(email, text="[loading]", extra_class="", keep_content=False):
    email_u, email_d = _email_parts(email)
    classes = " ".join(c for c in ["cf-email", extra_class] if c)
    keep = ' data-keep-content="true"' if keep_content else ""
    return f'<a href="#" class="{_e(classes)}" data-u="{_e(email_u)}" data-d="{_e(email_d)}"{keep}>{_e(text)}</a>'


# ── SVG icons ──────────────────────────────────────────────────────────────

ICONS = {
    "scholar": '<svg aria-hidden="true" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M12 3 2.5 8 12 13l9.5-5L12 3z"/><path d="M5 11.2V16c0 1.9 3.1 3.5 7 3.5s7-1.6 7-3.5v-4.8l-7 3.7-7-3.7z"/></svg>',
    "pubmed":  '<svg aria-hidden="true" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="2.5" fill="none" stroke="currentColor" stroke-width="1.6"/><text x="12" y="15.5" text-anchor="middle" font-size="6.7" font-weight="700" stroke="none" fill="currentColor">PM</text></svg>',
    "orcid":   '<svg aria-hidden="true" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.7"/><text x="12" y="16" text-anchor="middle" font-size="8.8" font-weight="700" stroke="none" fill="currentColor">iD</text></svg>',
    "scopus":  '<svg aria-hidden="true" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.7"/><text x="12" y="16" text-anchor="middle" font-size="10" font-weight="700" stroke="none" fill="currentColor">S</text></svg>',
    "wos":     '<svg aria-hidden="true" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.7"/><text x="12" y="15.6" text-anchor="middle" font-size="7.2" font-weight="700" stroke="none" fill="currentColor">WoS</text></svg>',
    "researchgate": '<svg aria-hidden="true" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="3" fill="none" stroke="currentColor" stroke-width="1.7"/><text x="12" y="15.8" text-anchor="middle" font-size="7.2" font-weight="700" stroke="none" fill="currentColor">RG</text></svg>',
    "linkedin":'<svg aria-hidden="true" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M20.447 20.452h-3.554v-5.569c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 7.433c-1.144 0-2.063-.926-2.063-2.065 0-1.138.92-2.063 2.063-2.063 1.14 0 2.064.925 2.064 2.063 0 1.139-.925 2.065-2.064 2.065zm1.782 13.019H3.555V9h3.564v11.452zM22.225 0H1.771C.792 0 0 .774 0 1.729v20.542C0 23.227.792 24 1.771 24h20.451C23.2 24 24 23.227 24 22.271V1.729C24 .774 23.2 0 22.222 0h.003z"/></svg>',
    "github":  '<svg aria-hidden="true" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"/></svg>',
    "email": '<svg aria-hidden="true" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14" rx="2" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="m4.5 7 7.5 6 7.5-6" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>',
}

LOGO_DIRS = [
    ROOT / "assets" / "logos",
    ROOT / "assets",
    ROOT / "images",
    ROOT / "img",
    ROOT / "public",
    ROOT / "static",
    ASSETS / "logos",
    ASSETS,
]
LOGO_SUFFIXES = {".svg", ".png", ".jpg", ".jpeg", ".webp"}
SOCIAL_LOGO_NAMES = {
    "scholar": ["google-scholar", "google_scholar", "googlescholar", "scholar"],
    "pubmed": ["pubmed", "ncbi"],
    "orcid": ["orcid"],
    "scopus": ["scopus"],
    "wos": ["web-of-science", "webofscience", "web_of_science", "wos"],
    "researchgate": ["researchgate", "research-gate", "research_gate"],
    "linkedin": ["linkedin", "linked-in", "linked_in"],
    "github": ["github", "git-hub", "git_hub"],
    "email": ["email", "mail"],
}
_SOCIAL_LOGO_CACHE = {}

def _norm_name(value):
    return "".join(ch for ch in str(value).lower() if ch.isalnum())

def _iter_logo_files():
    for directory in LOGO_DIRS:
        if not directory.exists():
            continue
        for path in sorted(directory.rglob("*")):
            if path.is_file() and path.suffix.lower() in LOGO_SUFFIXES:
                yield path

def _find_social_logo(key):
    if key in _SOCIAL_LOGO_CACHE:
        return _SOCIAL_LOGO_CACHE[key]

    wanted = {_norm_name(name) for name in SOCIAL_LOGO_NAMES.get(key, [key])}
    files = list(_iter_logo_files())
    for path in files:
        if _norm_name(path.stem) in wanted:
            _SOCIAL_LOGO_CACHE[key] = path
            return path
    for path in files:
        stem = _norm_name(path.stem)
        if any(name and name in stem for name in wanted):
            _SOCIAL_LOGO_CACHE[key] = path
            return path

    _SOCIAL_LOGO_CACHE[key] = None
    return None

def _local_logo_markup(key):
    path = _find_social_logo(key)
    if not path:
        return ""
    mime = mimetypes.guess_type(str(path))[0] or "image/svg+xml"
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    src = f"data:{mime};base64,{data}"
    return f'<img class="social-icon-img" src="{_e(src)}" alt="" aria-hidden="true" loading="lazy" decoding="async">'

def _icon_markup(key):
    return _local_logo_markup(key) or ICONS.get(key, "")

def _icon_btn(href, title, key, extra_class="", mail=False):
    if not href or href == "#":
        return ""
    icon = _icon_markup(key)
    cls = f"social-icon-btn {key} {extra_class}".strip()
    target = "" if mail else ' target="_blank"'
    rel = "" if mail else ' rel="noopener noreferrer"'
    return f'<a href="{_e(href)}"{target} class="{cls}" title="{_e(title)}" aria-label="{_e(title)}"{rel}>{icon}<span class="sr-only">{_e(title)}</span></a>'

def _email_icon_btn(email):
    if not email:
        return ""
    email_u, email_d = _email_parts(email)
    icon = _icon_markup("email")
    return f'<a href="#" class="social-icon-btn email cf-email" data-u="{_e(email_u)}" data-d="{_e(email_d)}" data-keep-content="true" title="Email" aria-label="Email">{icon}<span class="sr-only">Email</span></a>'


def _dedupe_labels(labels, limit=6):
    out = []
    seen = set()
    for label in labels:
        text = " ".join(str(label or "").strip().split())
        if not text:
            continue
        key = text.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(text)
        if limit and len(out) >= limit:
            break
    return out


def _tag_chips_html(labels, class_name, handler_name, limit=6):
    chips = []
    for label in _dedupe_labels(labels, limit=limit):
        chips.append(
            f'<button type="button" class="{_e(class_name)}" data-tag="{_e(label)}" '
            f'onclick="{handler_name}(event,this)">{_e(label)}</button>'
        )
    return "".join(chips)


# ── section generators ─────────────────────────────────────────────────────

def _head(css: str, profile: dict, education_df=None) -> str:
    canonical = profile.get("canonical_url", "https://sorrad.github.io/RezaShahriarirad_CV/")
    desc = profile.get(
        "meta_description",
        "Academic CV of Reza Shahriarirad, M.D., Research Fellow in the Department of Surgery – Surgical Innovation at Mayo Clinic, with work in surgical innovation, artificial intelligence and computer vision, digital health, and patient-centered surgical outcomes.",
    )
    title = "Reza Shahriarirad, M.D. - Academic CV"
    same_as = [
        profile.get("scholar_url", ""),
        profile.get("pubmed_url", ""),
        profile.get("orcid_url", ""),
        profile.get("scopus_url", ""),
        profile.get("wos_url", ""),
        profile.get("researchgate_url", ""),
        profile.get("linkedin_url", ""),
        profile.get("github_url", ""),
    ]
    person = {
        "@context": "https://schema.org",
        "@type": "Person",
        "name": "Reza Shahriarirad",
        "honorificSuffix": "M.D.",
        "jobTitle": profile.get("title", "Research Fellow"),
        "affiliation": {
            "@type": "Organization",
            "name": profile.get("institution", "Department of Surgery – Surgical Innovation, Mayo Clinic"),
        },
        "worksFor": {"@type": "Organization", "name": "Mayo Clinic", "url": "https://www.mayoclinic.org/"},
        "url": canonical,
        "description": desc,
        "sameAs": [url for url in same_as if url],
    }
    # Degree-granting institutions (not secondary school) for search engines.
    alumni = []
    if education_df is not None:
        for row in education_df.to_dict("records"):
            degree = str(row.get("degree", ""))
            if "diploma" in degree.lower():
                continue
            org = str(row.get("org", "")).split("·")[0].strip()
            if org and org not in alumni:
                alumni.append(org)
    if alumni:
        person["alumniOf"] = [{"@type": "CollegeOrUniversity", "name": org} for org in alumni]
    topics = [t.strip() for t in str(profile.get("research_interests", "")).split("·") if t.strip()]
    if topics:
        person["knowsAbout"] = topics
    if (ROOT / "assets" / "headshot.jpg").exists():
        person["image"] = canonical.rstrip("/") + "/assets/headshot.jpg"
    public_email = _primary_public_email(profile)
    if public_email:
        person["email"] = public_email
    # Link previews: prefer the generated 1200x630 card, fall back to the headshot.
    card = ROOT / "assets" / "social-card.png"
    if card.exists():
        og_image = canonical.rstrip("/") + "/assets/social-card.png"
        twitter_card = "summary_large_image"
        og_image_tags = (
            f'\n<meta property="og:image" content="{_e(og_image)}">'
            '\n<meta property="og:image:width" content="1200">'
            '\n<meta property="og:image:height" content="630">'
            f'\n<meta property="og:image:alt" content="Reza Shahriarirad, M.D. — {_e(profile.get("title", "Research Fellow"))}, Mayo Clinic">'
            f'\n<meta name="twitter:image" content="{_e(og_image)}">'
        )
    else:
        og_image = canonical.rstrip("/") + "/assets/headshot.jpg" if (ROOT / "assets" / "headshot.jpg").exists() else ""
        twitter_card = "summary"
        og_image_tags = (
            f'\n<meta property="og:image" content="{_e(og_image)}">'
            f'\n<meta name="twitter:image" content="{_e(og_image)}">'
        ) if og_image else ""
    favicon = (
        "data:image/svg+xml,"
        "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E"
        "%3Crect width='64' height='64' fill='%230A0F1A'/%3E"
        "%3Cpath d='M10 22V10h12M42 10h12v12M54 42v12H42M22 54H10V42' fill='none' stroke='%2322D3EE' stroke-width='4'/%3E"
        "%3Ctext x='32' y='41' text-anchor='middle' font-family='Menlo,Consolas,monospace' font-size='22' font-weight='700' fill='%23E6EDF5'%3ERS%3C/text%3E"
        "%3C/svg%3E"
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{_e(title)}</title>
<meta name="description" content="{_e(desc)}">
<meta name="author" content="Reza Shahriarirad, M.D.">
<meta name="theme-color" content="#0A0F1A">
<link rel="canonical" href="{_e(canonical)}">
<link rel="icon" href="{favicon}">
<script>(function(d){{d.classList.add('js');try{{var t=localStorage.getItem('cv-theme');if(!t&&window.matchMedia&&matchMedia('(prefers-color-scheme: dark)').matches)t='dark';if(t==='dark')d.setAttribute('data-theme','dark')}}catch(e){{}}}})(document.documentElement)</script>
<meta property="og:title" content="{_e(title)}">
<meta property="og:description" content="{_e(desc)}">
<meta property="og:type" content="profile">
<meta property="og:url" content="{_e(canonical)}">
<meta name="twitter:card" content="{twitter_card}">
<meta name="twitter:title" content="{_e(title)}">
<meta name="twitter:description" content="{_e(desc)}">{og_image_tags}
<link rel="preload" href="assets/fonts/inter-latin-wght-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="assets/fonts/space-grotesk-latin-wght-normal.woff2" as="font" type="font/woff2" crossorigin>
<script type="application/ld+json">
{json.dumps(person, ensure_ascii=False, indent=2)}
</script>
<style>
{css}
</style>
</head>
<body>
<a class="skip-link" href="#main">Skip to content</a>"""


def _nav(has_grants: bool = False) -> str:
    html = """
<!-- NAV -->
<nav>
  <a class="nav-logo" href="#main" aria-label="Reza Shahriarirad, M.D. — back to top">reza_shahriarirad</a>
  <ul class="nav-links">
    <li><a href="#about">About</a></li>
    <li><a href="#research">Research</a></li>
    <li><a href="#experience">Experience</a></li>
    <li><a href="#leadership">Leadership</a></li>
    <li><a href="#publications">Publications</a></li>
    <li><a href="#awards">Awards</a></li>
    <li><a href="#grants">Grants</a></li>
    <li><a href="#patents">Patents</a></li>
    <li><a href="#reviewer">Editorial</a></li>
    <li><a href="#presentations">Presentations</a></li>
    <li><a href="#opensource">Open Source</a></li>
    <li><a href="#hobbies">Hobbies</a></li>
    <li><a href="#references">References</a></li>
  </ul>
  <button class="theme-toggle" type="button" id="theme-toggle" aria-label="Switch to dark theme" aria-pressed="false">
    <svg class="icon-moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/></svg>
    <svg class="icon-sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>
  </button>
  <button class="hamburger" type="button" onclick="toggleMenu()" aria-label="Toggle navigation menu" aria-controls="mobile-menu" aria-expanded="false"><span></span><span></span><span></span></button>
</nav>
<div class="mobile-menu" id="mobile-menu" aria-label="Mobile navigation">
  <a href="#about" onclick="closeMenu()">About</a>
  <a href="#research" onclick="closeMenu()">Research</a>
  <a href="#experience" onclick="closeMenu()">Experience</a>
  <a href="#leadership" onclick="closeMenu()">Leadership</a>
  <a href="#publications" onclick="closeMenu()">Publications</a>
  <a href="#awards" onclick="closeMenu()">Awards</a>
  <a href="#grants" onclick="closeMenu()">Grants</a>
  <a href="#patents" onclick="closeMenu()">Patents</a>
  <a href="#reviewer" onclick="closeMenu()">Editorial</a>
  <a href="#presentations" onclick="closeMenu()">Presentations</a>
  <a href="#opensource" onclick="closeMenu()">Open Source</a>
  <a href="#hobbies" onclick="closeMenu()">Hobbies</a>
  <a href="#references" onclick="closeMenu()">References</a>
</div>"""
    if not has_grants:
        html = html.replace('    <li><a href="#grants">Grants</a></li>\n', "")
        html = html.replace('  <a href="#grants" onclick="closeMenu()">Grants</a>\n', "")
    return html


def _output_curve_svg(pubs_df) -> str:
    """Cumulative publications by year as a small inline SVG (Direction A hero).

    Cumulative rather than per-year: it is equally true, always rises, and
    doesn't read as a decline when yearly volume shifts toward fewer,
    larger studies.
    """
    years = []
    for value in pubs_df.get("year", []):
        try:
            years.append(int(str(value).strip()))
        except ValueError:
            continue
    if not years:
        return ""
    first, last = min(years), max(years)
    span = list(range(first, last + 1))
    counts = {y: years.count(y) for y in span}
    cum, total = [], 0
    for y in span:
        total += counts[y]
        cum.append(total)
    w, h = 520, 150
    step = (w - 16) / max(1, len(span) - 1)
    px = lambda i: 8 + i * step
    py = lambda v: h - 14 - (v / cum[-1]) * (h - 34)
    pts = " ".join(f"{px(i):.1f},{py(v):.1f}" for i, v in enumerate(cum))
    area = f"8,{h - 14} {pts} {px(len(span) - 1):.1f},{h - 14}"
    tick_years = sorted({first, last} | {y for y in span if (y - first) % 3 == 0})
    ticks = "".join(
        f'<text x="{px(span.index(y)):.1f}" y="{h}" class="tick">\u2019{str(y)[2:]}</text>' for y in tick_years
    )
    lx, ly = px(len(span) - 1), py(cum[-1])
    return (
        f'<svg viewBox="-22 -26 564 186" class="spark" role="img" '
        f'aria-label="Cumulative publications {first} to {last}, reaching {cum[-1]}">'
        '<defs><linearGradient id="spark-fill" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#22D3EE" stop-opacity=".28"/>'
        '<stop offset="1" stop-color="#22D3EE" stop-opacity="0"/></linearGradient></defs>'
        f'<line x1="8" y1="{h - 14}" x2="{w - 8}" y2="{h - 14}" class="axis"/>'
        f'<polygon points="{area}" fill="url(#spark-fill)"/>'
        f'<polyline points="{pts}" class="line"/>'
        f'<rect x="{lx - 5:.1f}" y="{ly - 5:.1f}" width="10" height="10" class="marker"/>'
        f'<text x="{lx - 12:.1f}" y="{ly - 10:.1f}" text-anchor="end" class="ann">n={cum[-1]}</text>'
        f"{ticks}</svg>"
    )


_LATEST_AWARD_WORDS = re.compile(r"award|distinction|best|prize|winner", re.I)


def _latest(data) -> str:
    """Three newest highlights for the hero, computed from the CSVs on every build:
    the newest award (first row of awards.csv), the newest publication, and the
    newest recognised talk (venue mentions an award), else the newest talk."""
    def ym(r):
        try:
            year = int(str(r.get("year", "")).strip()[:4])
        except ValueError:
            year = 0
        return (year, _month_num(r.get("month", "")))

    items = []
    awards = data.get("awards")
    if awards is not None and len(awards):
        a = awards.iloc[0]
        items.append(("award", str(a.get("year", "")).strip(), a.get("title", ""), a.get("org", ""), str(a.get("url", "")).strip()))
    pubs = data.get("publications")
    if pubs is not None and len(pubs):
        p = max(pubs.to_dict("records"), key=ym)
        date = " ".join(x for x in (str(p.get("month", "")).strip(), str(p.get("year", "")).strip()) if x)
        items.append(("paper", date, p.get("title", ""), p.get("journal", ""), str(p.get("url", "")).strip()))
    pres = data.get("presentations")
    if pres is not None and len(pres):
        rows = pres.to_dict("records")
        honoured = [r for r in rows if _LATEST_AWARD_WORDS.search(str(r.get("venue", "")))]
        t = max(honoured or rows, key=ym)
        venue = str(t.get("venue", ""))
        meeting, _, honour = venue.partition(" · ")
        # Lead with the honour so it survives the one-line truncation.
        sub = f'{honour} · {str(t.get("conference", "")).strip() or meeting}' if honour else venue
        presenter = str(t.get("presenter", "") or "").strip()
        if presenter:
            sub += f" · presented by {presenter}"
        items.append(("talk", _pres_month_year(t), t.get("title", ""), sub, "#presentations"))
    if not items:
        return ""
    cells = []
    for kind, date, title, sub, url in items:
        ext = url.startswith("http")
        attrs = f' href="{_e(url)}"' + (' target="_blank" rel="noopener noreferrer"' if ext else '') if url else ''
        tag = "a" if url else "div"
        cells.append(
            f'<{tag} class="hl hl-{kind}"{attrs}>'
            f'<span class="hl-k">{kind} · {_e(date)}</span>'
            f'<span class="hl-t">{_e(title)}</span>'
            f'<span class="hl-s">{_e(sub)}</span></{tag}>'
        )
    return (
        '\n  <div class="hero-latest" aria-label="Latest highlights">'
        '<span class="hl-label">latest</span>' + "".join(cells) + '</div>'
    )


def _hero(profile: dict, pub_count: int, photo_b64: str, pubs_df=None, latest_html: str = "") -> str:
    cites   = profile.get("citations_cached", "3248")
    hindex  = profile.get("h_index_cached",   "24")
    senior  = profile.get("last_auth", "")
    public_email = _primary_public_email(profile)
    email_cta = _email_link(public_email, "get_in_touch", "btn-outline", keep_content=True) if public_email else ""
    try:
        cites_fmt = f"{int(cites):,}"
    except Exception:
        cites_fmt = cites
    lede = profile.get("hero_lede", "").strip() or (
        f"{profile.get('title', 'Research Fellow')}, {profile.get('institution', 'Mayo Clinic')}."
    )
    orcid = profile.get("orcid", "").strip()
    curve = _output_curve_svg(pubs_df) if pubs_df is not None else ""
    senior_cell = (
        f'<div class="hm"><div class="hm-v" id="hero-senior">{_e(senior)}</div><div class="hm-k">senior-author papers</div></div>'
        if str(senior).strip() else ""
    )
    curve_cell = f'<div class="hm hm-curve"><div class="hm-k">cumulative output</div>{curve}</div>' if curve else ""
    return f"""
<!-- HERO (Direction A: computer-vision signature) -->
<div class="hero">
  <div class="hero-grid"></div>
  <div class="hero-content">
    <div class="hero-left">
      <!-- EDIT: Hero eyebrow text -->
      <div class="hero-eyebrow">physician-scientist / surgical innovation / mayo clinic</div>
      <h1>Reza<br>Shahriarirad, <span class="hero-title-accent">M.D.</span></h1>
      <!-- EDIT: hero_lede in data/profile.csv -->
      <p class="hero-lede">{_e(lede)}</p>
      <div class="hero-meta">orcid {_e(orcid)} · rochester, mn</div>
      <div class="hero-cta">
        <a href="#research" class="btn-primary">view_research &rarr;</a>
        <details class="dl-menu" id="cv-download">
          <summary class="btn-pdf" aria-label="Download CV: choose full CV or compact resume">
            <svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><path d="M19 9h-4V3H9v6H5l7 7 7-7zM5 18v2h14v-2H5z" fill="currentColor"/></svg>
            download_cv
            <svg class="dl-caret" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><path d="M7 10l5 5 5-5z" fill="currentColor"/></svg>
          </summary>
          <div class="dl-list">
            <a href="Shahriarirad_Reza_CV.pdf" target="_blank" rel="noopener noreferrer">
              <span class="dl-title">Full CV</span>
              <span class="dl-sub">Complete academic record · PDF</span>
            </a>
            <a href="Shahriarirad_Reza_Resume.pdf" target="_blank" rel="noopener noreferrer">
              <span class="dl-title">Compact Resume</span>
              <span class="dl-sub">One-page summary · PDF</span>
            </a>
          </div>
        </details>
        {email_cta}
      </div>
    </div>
    <div class="hero-right">
      <figure class="det">
        <img id="cv-headshot" class="hero-photo" src="data:image/jpeg;base64,{photo_b64}" alt="Dr. Reza Shahriarirad">
        <span class="det-box" aria-hidden="true"><i></i><i></i><i></i><i></i></span>
        <span class="det-scan" aria-hidden="true"></span>
        <span class="det-tag" aria-hidden="true">physician_scientist 0.99</span>
        <span class="det-tag2" aria-hidden="true">mayo_clinic</span>
      </figure>
    </div>
  </div>
  <div class="hero-metrics">
    <div class="hm"><div class="hm-v" id="hero-pubs">{pub_count}</div><div class="hm-k">publications</div></div>
    <div class="hm"><div class="hm-v" id="hero-cites">{cites_fmt}</div><div class="hm-k">citations</div></div>
    <div class="hm"><div class="hm-v" id="hero-hindex">{hindex}</div><div class="hm-k">h-index</div></div>
    {senior_cell}
    {curve_cell}
  </div>{latest_html}
</div>"""


def _about(profile: dict) -> str:
    bio1 = profile.get("bio_paragraph_1", "")
    bio2 = profile.get("bio_paragraph_2", "")
    irb_count = profile.get("irb_count", "30")

    # Research tags mapped to taxonomy cat keys
    tags_data = [
        ("Plastic & Reconstructive Surgery",   "plastic"),
        ("Bariatric Surgery",                  "bariatric"),
        ("Orthopaedic Surgery",                "ortho"),
        ("Thoracic Surgery",                   "thoracic"),
        ("Vascular Surgery",                   "vascular"),
        ("GI & Colorectal Surgery",            "gi"),
        ("Surgical AI & Innovation",           "machine_learning"),
    ]
    tags_html = "\n".join(
        f'          <span class="research-tag" data-cat="{cat}">{label}</span>'
        for label, cat in tags_data
    )

    email_records = _public_email_records(profile)
    primary_email = email_records[0][1] if email_records else ""
    loc  = f"{profile.get('city_state','Rochester, MN')}, USA"
    langs    = profile.get("languages", "English (Fluent) · Farsi (Native)")
    res_int  = profile.get("research_interests","Surgery · Minimally Invasive Surgery · Artificial Intelligence")
    contact_rows = []
    for label, email in email_records:
        contact_rows.append(f'<div class="contact-item"><span>{_e(label)}</span>{_email_link(email)}</div>')
    if _yes(profile.get("phone_public_visible", "no")) and profile.get("phone"):
        contact_rows.append(f'<div class="contact-item"><span>Phone</span><span>{_e(profile.get("phone",""))}</span></div>')
    contact_rows.extend([
        f'<div class="contact-item"><span>Location</span><span>{_e(loc)}</span></div>',
        f'<div class="contact-item"><span>Research Interests</span><span>{_e(res_int)}</span></div>',
        f'<div class="contact-item"><span>Languages</span><span>{_e(langs)}</span></div>',
    ])
    contact_html = "\n        ".join(contact_rows)

    icons_html = "\n        ".join([
        _icon_btn(profile.get("scholar_url","#"),     "Google Scholar",  "scholar"),
        _icon_btn(profile.get("pubmed_url","#"),       "PubMed / NCBI",   "pubmed"),
        _icon_btn(profile.get("orcid_url","#"),        "ORCID",           "orcid"),
        _icon_btn(profile.get("scopus_url","#"),       "Scopus",          "scopus"),
        _icon_btn(profile.get("wos_url","#"),          "Web of Science",  "wos"),
        _icon_btn(profile.get("researchgate_url","#"), "ResearchGate",    "researchgate"),
        _icon_btn(profile.get("linkedin_url","#"),     "LinkedIn",        "linkedin"),
        _icon_btn(profile.get("github_url","#"),       "GitHub",          "github"),
        _email_icon_btn(primary_email),
    ])

    return f"""
<!-- ABOUT -->
<div id="about">
<div class="section-wrap">
  <div class="section-label">Profile</div>
  <h2>About</h2>
  <div class="about-grid">
    <div class="about-text">
      <!-- EDIT: About paragraph 1 -->
      <p>{bio1}</p>
      <!-- EDIT: About paragraph 2 -->
      <p>{bio2}</p>
      <div style="margin:1.8rem 0 0">
        <div class="section-label" style="margin-bottom:.8rem">Ongoing Research at Mayo Clinic</div>
        <!-- EDIT: Mayo Clinic / IRB research description paragraph -->
        <p class="about-ongoing">{_e(profile.get("irb_description", f"Since joining the Department of Surgery – Surgical Innovation, I have been involved in more than {irb_count} IRB-approved research projects spanning a broad range of surgical specialties."))}</p>
        <!-- EDIT: Research specialty tags list -->
        <div class="research-grid">
{tags_html}
        </div>
      </div>
    </div>
    <div>
      <div class="contact-block">
        <h3>Contact</h3>
        {contact_html}
      </div>
      <div class="social-icons" style="margin-top:1rem;justify-content:flex-start">
        {icons_html}
      </div>
    </div>
  </div>
</div>
</div>"""


_LOGO_SIZE_LIMIT = 40_000  # bytes; embed small logos, reference larger local assets (keeps index.html lean)

def _logo_img_from_path(p, org_name="", class_name="timeline-logo"):
    alt = _e(f"{org_name} logo" if org_name else "Institution logo")
    if p.stat().st_size > _LOGO_SIZE_LIMIT:
        try:
            rel = p.relative_to(ROOT).as_posix()
        except ValueError:
            print(f"[build_html] WARNING: logo_file '{p.name}' is larger than {_LOGO_SIZE_LIMIT} bytes and cannot be referenced from the site root; using fallback initials.")
            return ""
        print(f"[build_html] WARNING: logo_file '{p.name}' is larger than {_LOGO_SIZE_LIMIT} bytes; referencing local asset '{rel}' instead of embedding.")
        return f'<img class="{_e(class_name)}" src="{_e(rel)}" alt="{alt}" loading="lazy" decoding="async">'
    mime = mimetypes.guess_type(str(p))[0] or "image/png"
    data = base64.b64encode(p.read_bytes()).decode("ascii")
    return f'<img class="{_e(class_name)}" src="data:{mime};base64,{data}" alt="{alt}" decoding="async">'

def _institutional_logo(logo_file, org_name="", class_name="timeline-logo"):
    """Return a local logo image, embedding small files and referencing larger ones."""
    if not logo_file or not str(logo_file).strip():
        return ""
    fname = str(logo_file).strip()
    for directory in LOGO_DIRS:
        p = directory / fname
        if p.exists() and p.is_file():
            return _logo_img_from_path(p, org_name, class_name)
    wanted_stem = _norm_name(pathlib.Path(fname).stem)
    for p in _iter_logo_files():
        if _norm_name(p.stem) == wanted_stem:
            return _logo_img_from_path(p, org_name, class_name)
    print(f"[build_html] WARNING: logo_file '{fname}' was not found; using fallback initials.")
    return ""


def _initials_from_text(text, max_chars=4):
    words = [
        word
        for word in re.split(r"[^A-Za-z0-9]+", str(text or ""))
        if word and word.lower() not in {"and", "of", "the", "for"}
    ]
    if not words:
        return "CV"
    initials = "".join(word[0].upper() for word in words[:max_chars])
    return initials[:max_chars] or words[0][:max_chars].upper()


def _logo_placeholder(initials, org_name="", color="", class_name="timeline-logo-placeholder"):
    text = str(initials or "").strip() or _initials_from_text(org_name)
    color_value = str(color or "").strip() or "#4a607e"
    long_class = " placeholder-long" if len(text) > 4 else ""
    label = _e(f"{org_name} logo placeholder" if org_name else "Logo placeholder")
    return (
        f'<div class="{_e(class_name + long_class)}" style="background:{_e(color_value)};color:#fff" '
        f'role="img" aria-label="{label}">{_e(text)}</div>'
    )


def _experience(exp_df, edu_df, skills_comp_df, skills_inter_df, skills_research_df=None, aff_df=None) -> str:
    # A row can carry another organisation's logo (the A-Star Lab appointment is
    # held at Mayo Clinic), so name the image after the logo's owner when known.
    logo_owner = {}
    if aff_df is not None and len(aff_df):
        for _, a in aff_df.iterrows():
            key = str(a.get("logo_file", "")).strip().lower()
            if key and str(a.get("name", "")).strip():
                logo_owner.setdefault(key, str(a.get("name", "")).strip())

    def _logo_el(row, org_key="org"):
        logo_file = str(row.get("logo_file", "")).strip()
        org_name = str(row.get(org_key, "")).strip()
        img = _institutional_logo(logo_file, logo_owner.get(logo_file.lower(), org_name))
        if img:
            return img
        return _logo_placeholder(row.get("logo_initials", ""), org_name, row.get("logo_color", ""))

    def timeline_item(row):
        logo = _logo_el(row, "org")
        desc_html = f'\n          <div class="timeline-desc">{_e(row["desc"])}</div>' if row.get("desc","").strip() else ""
        return f"""        <!-- EDIT: Each timeline entry role description -->
        <div class="timeline-item">
          <div class="timeline-period">{_e(row["period"])}</div>
          <div class="timeline-header">
            {logo}
            <div>
              <div class="timeline-role">{_e(row["role"])}</div>
              <div class="timeline-org">{_e(row["org"])}</div>
            </div>
          </div>{desc_html}
        </div>"""

    def edu_item(row):
        logo = _logo_el(row, "org")
        return f"""        <div class="timeline-item">
          <div class="timeline-period">{_e(row["period"])}</div>
          <div class="timeline-header">
            {logo}
            <div>
              <div class="timeline-role">{_e(row["degree"])}</div>
              <div class="timeline-org">{_e(row["org"])}</div>
            </div>
          </div>
        </div>"""

    exp_items = "\n".join(timeline_item(r) for _, r in exp_df.iterrows())
    edu_items = "\n".join(edu_item(r) for _, r in edu_df.iterrows())

    def _skill_name(r):
        url = str(r.get("url","")).strip()
        name = _e(r["name"])
        return f'<a href="{_e(url)}" target="_blank">{name}</a>' if url else name

    comp_rows = "\n".join(
        f'          <div class="skill-item"><span>{_skill_name(r)}</span><span class="skill-level">{_e(r["level"])}</span></div>'
        for _, r in skills_comp_df.iterrows()
    )
    # Core tools show by default as chips; tier=more items (and all proficiency
    # levels) live under the "All skills" disclosure.
    core_tools = [r for _, r in skills_comp_df.iterrows() if str(r.get("tier", "core")).strip().lower() != "more"]
    core_chips = "".join(f'<span class="skill-chip">{_skill_name(r)}</span>' for r in core_tools)
    inter_rows = "\n".join(
        f'          <div class="skill-item">{_e(r["name"])}</div>'
        for _, r in skills_inter_df.iterrows()
    )
    research_chips = ""
    if skills_research_df is not None:
        research_chips = "".join(f'<span class="skill-chip">{_e(r["name"])}</span>' for _, r in skills_research_df.iterrows())

    # Lab affiliations section
    aff_section = ""
    if aff_df is not None and len(aff_df) > 0:
        if "show_in_experience" in aff_df.columns:
            show = aff_df[aff_df["show_in_experience"].str.strip().str.lower() == "yes"]
        else:
            show = aff_df
        aff_cards = []
        for _, r in show.iterrows():
            name = _e(r.get("name", ""))
            url = str(r.get("url", "")).strip()
            name_html = f'<a href="{_e(url)}" target="_blank" rel="noopener noreferrer">{name}</a>' if url else name
            hide_meta = str(r.get("hide_meta", "")).strip().lower() == "yes"
            display_detail = str(r.get("display_detail", "")).strip()
            role = str(r.get("role", "")).strip()
            role_display = display_detail if hide_meta and display_detail else role
            role_html = f'<div class="lab-card-role">{_e(role_display)}</div>' if role_display else ""
            detail_html = (
                f'<div class="lab-card-detail">{_e(display_detail)}</div>'
                if display_detail and not (hide_meta and display_detail)
                else ""
            )
            if not hide_meta:
                meta = " · ".join(x for x in [
                    str(r.get("institution", "")).strip(),
                    str(r.get("period", "")).strip(),
                ] if x)
                meta_html = f'<div class="lab-card-inst">{_e(meta)}</div>' if meta else ""
            else:
                meta_html = ""
            logo_img = _institutional_logo(r.get("logo_file", ""), str(r.get("name", "")), "lab-card-logo")
            logo_html = logo_img or _logo_placeholder(
                r.get("logo_initials", ""),
                str(r.get("name", "")),
                r.get("logo_color", ""),
                "lab-card-logo-placeholder",
            )
            link_url_2 = str(r.get("link_url_2", "")).strip()
            links_html = ""
            if link_url_2:
                link_label_2 = str(r.get("link_label_2", "")).strip() or "More"
                chips = []
                if url:
                    chips.append(f'<a href="{_e(url)}" target="_blank" rel="noopener noreferrer" class="ref-link">Website &#8599;</a>')
                chips.append(f'<a href="{_e(link_url_2)}" target="_blank" rel="noopener noreferrer" class="ref-link">{_e(link_label_2)} &#8599;</a>')
                links_html = f'<div class="lab-card-links">{"".join(chips)}</div>'
            aff_cards.append(f"""      <div class="lab-card">
        {logo_html}
        <div class="lab-card-body">
          <div class="lab-card-name">{name_html}</div>
          {role_html}
          {detail_html}
          {meta_html}
          {links_html}
        </div>
      </div>""")
        if aff_cards:
            aff_section = f"""
  <div>
    <div class="lab-affiliations-heading"><h3>Lab Affiliations</h3></div>
    <div class="lab-cards-grid">
{''.join(aff_cards)}
    </div>
  </div>"""

    return f"""
<!-- EXPERIENCE -->
<div class="section-alt" id="experience">
<div class="section-wrap">
  <div class="section-label">Career</div>
  <h2>Experience &amp; Education</h2>
  <div class="timeline-grid">
    <div>
      <div class="timeline-col"><h3>Professional Experience</h3></div>
      <div class="timeline">
{exp_items}
      </div>
    </div>
    <div>
      <div class="timeline-col"><h3>Education</h3></div>
      <div class="timeline">
{edu_items}
      </div>
      <div class="timeline-col" style="margin-top:2.5rem"><h3>Skills</h3></div>
      <div class="skills-compact">
        {f'<div class="skill-group"><h3>Research &amp; Analytical</h3><div class="skill-chips">{research_chips}</div></div>' if research_chips else ''}
        <div class="skill-group"><h3>Tools</h3><div class="skill-chips">{core_chips}</div></div>
      </div>
      <details class="skills-more">
        <summary>All skills &amp; proficiency levels</summary>
        <div class="skills-grid">
          <div class="skill-group">
            <h3>Technical &amp; Software</h3>
{comp_rows}
          </div>
          <div class="skill-group">
            <h3>Interpersonal</h3>
{inter_rows}
          </div>
        </div>
      </details>
    </div>
  </div>{aff_section}
</div>
</div>"""


def _leadership(leadership_df) -> str:
    groups = {"teaching": [], "service": []}
    for _, r in leadership_df.iterrows():
        kind = str(r.get("kind", "") or "").strip().lower()
        cards = groups["teaching" if kind == "teaching" else "service"]
        url = str(r.get("url", "") or "").strip()
        title_html = (
            f'<a href="{_e(url)}" target="_blank" rel="noopener" style="color:inherit;text-decoration:none">{_e(r["title"])} ↗</a>'
            if url else _e(r["title"])
        )
        # EDIT: Leadership card description
        cards.append(f"""  <!-- EDIT: Leadership card description -->
  <div class="leadership-card">
    <div class="leadership-period">{_e(r["period"])}</div>
    <div class="leadership-title">{title_html}</div>
    <div class="leadership-org">{_e(r["org"])}</div>
    <div class="leadership-desc">{_e(r["desc"])}</div>
  </div>""")
    return f"""
<!-- LEADERSHIP -->
<div id="leadership">
<div class="section-wrap">
  <div class="section-label">Leadership &amp; Service</div>
  <h2>Leadership, Teaching &amp; Service</h2>
{"".join(
    f'''  <h3 class="leadership-group">{label}</h3>
  <div class="leadership-grid">
{"".join(groups[key])}
  </div>
''' for key, label in (("teaching", "Teaching &amp; Mentorship"), ("service", "Service &amp; Community")) if groups[key])}
</div>
</div>"""


def _dropdown_html(btn_id, panel_id, default_label, options, option_values=None):
    """Render a custom multi-select dropdown."""
    if option_values is None:
        option_values = [o.lower().replace(" ","_").replace("/","").replace("&","").replace("-","") for o in options]
    opts_html = "\n".join(
        f'        <div class="custom-dropdown-option" data-value="{_e(val)}" role="option" tabindex="0" aria-selected="false">'
        f'<input type="checkbox" value="{_e(val)}" aria-label="{_e(label)}"><span class="opt-label">{_e(label)}</span></div>'
        for label, val in zip(options, option_values)
    )
    return f"""      <div class="custom-dropdown">
        <button class="custom-dropdown-btn" id="{btn_id}" type="button" aria-haspopup="listbox" aria-expanded="false" aria-controls="{panel_id}">
          <span class="dropdown-label" data-default="{_e(default_label)}">{_e(default_label)}</span>
          <span class="custom-dropdown-arrow">&#9660;</span>
        </button>
        <div class="custom-dropdown-panel" id="{panel_id}" role="listbox" aria-multiselectable="true">
{opts_html}
        </div>
      </div>"""


def _theme_filter_keys(filter_value: str) -> set:
    """Topic keys a theme filter covers: 'group:ai' -> every sub-key in that group."""
    value = str(filter_value or "").strip()
    if value.startswith("group:"):
        return set(TAXONOMY.get(value.split(":", 1)[1], {}).get("subs", {}))
    return {value} if value else set()


def _count_matching(df, keys: set) -> int:
    if df is None or not keys:
        return 0
    return sum(1 for cats in df.get("cat", []) if keys & set(parse_semicolon(cats)))


def _author_role_label(tags: str) -> str:
    tag_set = set(parse_semicolon(tags))
    for tag, label in (("first", "First author"), ("co-first", "Co-first author"), ("last", "Senior author")):
        if tag in tag_set:
            return label
    return ""


def _research(data) -> str:
    """Research themes: what the work is about, with counts, flagship papers and projects."""
    themes = data.get("research_themes")
    if themes is None or len(themes) == 0:
        return ""
    pubs, pres = data["publications"], data.get("presentations")
    by_n = {str(r["n"]).strip(): r for r in pubs.to_dict("records")}

    flagship_html = _flagship(data, by_n)
    cards, venues, covered = [], [], set()
    for t in themes.to_dict("records"):
        keys = _theme_filter_keys(t.get("filter", ""))
        covered |= keys
        n_papers, n_talks = _count_matching(pubs, keys), _count_matching(pres, keys)
        items = []
        for n in parse_semicolon(t.get("papers", ""))[:3]:
            p = by_n.get(str(n).strip())
            if not p:
                continue
            title = _e(p["title"])
            url = clean_url(p.get("url", ""))
            title_html = f'<a href="{_e(url)}" target="_blank" rel="noopener noreferrer">{title}</a>' if url else title
            meta = " · ".join(x for x in (_e(p.get("journal", "")), _e(p.get("year", "")), _author_role_label(p.get("tags", ""))) if x)
            items.append(f'<li><span class="theme-paper-title">{title_html}</span><span class="theme-paper-meta">{meta}</span></li>')
            journal = str(p.get("journal", "")).strip()
            if journal and journal not in venues:
                venues.append(journal)
        projects = "".join(f'<span class="theme-chip">{_e(x)}</span>' for x in parse_semicolon(t.get("projects", "")))
        label = str(t.get("label", "") or "").strip() or "_".join(str(t.get("title", "")).lower().split()[:2]).replace("&", "and")
        stats = f'{n_papers} paper{"s" if n_papers != 1 else ""}'
        if n_talks:
            stats += f' · {n_talks} talk{"s" if n_talks != 1 else ""}'
        link = (
            f'<button type="button" class="theme-link" data-filter="{_e(t.get("filter", ""))}">'
            f'view_{"all_" if n_papers > 1 else ""}{n_papers}_paper{"s" if n_papers != 1 else ""} &rarr;</button>'
        ) if n_papers else ""
        cards.append(f"""    <article class="theme-card">
      <span class="theme-cls">{_e(label)} · {stats}</span>
      <h3 class="theme-title">{_e(t.get("title", ""))}</h3>
      <p class="theme-summary">{_e(t.get("summary", ""))}</p>
      <ul class="theme-papers">{''.join(items)}</ul>
      {f'<div class="theme-projects">{projects}</div>' if projects else ''}
      {link}
    </article>""")

    # Topics outside the themes, so the larger earlier bodies of work stay one click away.
    counts = {}
    for cats in pubs.get("cat", []):
        for key in parse_semicolon(cats):
            if key not in covered and key in CAT_LABELS:
                counts[key] = counts.get(key, 0) + 1
    broader = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:7]
    broader_html = "".join(
        f'<button type="button" class="research-tag theme-broader-tag" data-cat="{_e(k)}">{_e(CAT_LABELS[k])} <span>{v}</span></button>'
        for k, v in broader
    )
    venues_html = " <span aria-hidden=\"true\">·</span> ".join(f"<span>{_e(v)}</span>" for v in venues[:6])
    return f"""
<!-- RESEARCH THEMES -->
<div class="research-band" id="research">
<div class="section-wrap">
  <div class="section-label">Research</div>
  <h2>Research Themes</h2>
  <p class="research-venues"><span class="research-venues-label">Recent work in</span> {venues_html}</p>
  <div class="theme-grid">
{chr(10).join(cards)}
  </div>{flagship_html}
  <div class="theme-broader"><span class="theme-broader-label">Broader and earlier work</span>{broader_html}</div>
</div>
</div>"""


_FLAGSHIP_ICONS = {
    # Small line drawings in the site's style; replaced by a real figure when
    # the row names an image in assets/projects/.
    "frame": '<svg viewBox="0 0 120 72" aria-hidden="true"><rect x="6" y="8" width="108" height="56" class="fi-dim"/><path d="M22 20v-6h10M88 14h10v6M98 52v6H88M32 58H22v-6" class="fi-a"/><rect x="36" y="24" width="30" height="24" class="fi-a"/><rect x="72" y="30" width="22" height="18" class="fi-b"/><text x="37" y="21" class="fi-t">go</text><text x="73" y="27" class="fi-t fi-tb">no-go</text></svg>',
    "steps": '<svg viewBox="0 0 120 72" aria-hidden="true"><path d="M8 62h104" class="fi-dim"/><rect x="12" y="46" width="18" height="16" class="fi-a"/><rect x="38" y="36" width="18" height="26" class="fi-a"/><rect x="64" y="24" width="18" height="38" class="fi-a"/><rect x="90" y="12" width="18" height="50" class="fi-b"/><text x="15" y="43" class="fi-t">0</text><text x="41" y="33" class="fi-t">1</text><text x="67" y="21" class="fi-t">2</text><text x="93" y="9" class="fi-t fi-tb">3</text></svg>',
    "ecg": '<svg viewBox="0 0 120 72" aria-hidden="true"><path d="M6 60h108M6 36h108M6 12h108" class="fi-dim"/><path d="M6 40h22l5-8 5 8h8l4 12 6-40 6 34 4-6h10l5-7 5 7h24" class="fi-a"/><circle cx="58" cy="12" r="3" class="fi-b"/></svg>',
}


def _flagship(data, pubs_by_n) -> str:
    """Flagship project cards: problem, approach, result, with paper/code links."""
    df = data.get("flagship")
    if df is None or not len(df):
        return ""
    cards = []
    for _, r in df.iterrows():
        if not _yes(r.get("public_visible", "yes")):
            continue
        image = str(r.get("image", "")).strip()
        image_path = ROOT / "assets" / "projects" / image if image else None
        if image_path and image_path.is_file():
            figure = f'<img src="assets/projects/{_e(image)}" alt="{_e(str(r.get("name", "")).strip())} figure" loading="lazy" decoding="async">'
        else:
            figure = _FLAGSHIP_ICONS.get(str(r.get("icon", "")).strip().lower(), _FLAGSHIP_ICONS["frame"])
        rows = []
        for key, label in (("problem", "problem"), ("approach", "approach"), ("result", "result")):
            text = str(r.get(key, "")).strip()
            if text:
                rows.append(f'<div class="fl-row"><dt>{label}</dt><dd>{_e(text)}</dd></div>')
        links = []
        pub = pubs_by_n.get(str(r.get("paper", "")).strip())
        if pub is not None and clean_url(str(pub.get("url", "")).strip()):
            links.append(f'<a class="fl-link" href="{_e(clean_url(str(pub.get("url", "")).strip()))}" target="_blank" rel="noopener noreferrer">paper ↗</a>')
        for key, label in (("code_url", "code ↗"), ("demo_url", "demo ↗")):
            url = str(r.get(key, "")).strip()
            if url:
                links.append(f'<a class="fl-link" href="{_e(url)}" target="_blank" rel="noopener noreferrer">{label}</a>')
        stories = press_by_n(data).get(str(r.get("paper", "")).strip(), [])
        press_html = (
            f'<div class="fl-press"><span class="fl-press-k">in the news</span>{_press_links_html(stories, "fl-press-link")}</div>'
            if stories else ""
        )
        status = str(r.get("status", "")).strip()
        cards.append(f"""    <article class="fl-card">
      <div class="fl-figure">{figure}</div>
      <div class="fl-body">
        {f'<span class="fl-status">{_e(status.lower())}</span>' if status else ''}
        <h4 class="fl-name">{_e(str(r.get("name", "")).strip())}</h4>
        <p class="fl-tagline">{_e(str(r.get("tagline", "")).strip())}</p>
        <dl class="fl-rows">{"".join(rows)}</dl>
        {f'<div class="fl-links">{"".join(links)}</div>' if links else ''}
        {press_html}
      </div>
    </article>""")
    if not cards:
        return ""
    return f"""
  <h3 class="fl-heading">Flagship projects</h3>
  <div class="fl-grid">
{chr(10).join(cards)}
  </div>"""


_PUB_TYPE_LABELS = {
    "original": "Original Article",
    "review": "Review / Meta-analysis",
    "case": "Case Report",
    "letter": "Letter",
}
PUBS_INITIAL_SHOW = 25  # keep in sync with SHOW in cv_script.js


def _press_links_html(items, cls="pub-press-link") -> str:
    return "".join(
        f'<a class="{cls}" href="{_e(url)}" target="_blank" rel="noopener noreferrer">{_e(outlet)} ↗</a>'
        for outlet, url in items
    )


def _pub_items_html(pubs_df, press=None) -> str:
    """Every publication as plain HTML, newest first.

    The list is in the page source so search engines, AI crawlers and visitors
    without JavaScript see all of it. cv_script.js re-renders the same markup
    when filters are used.
    """
    items = []
    for idx, r in enumerate(newest_first(pubs_df.to_dict("records"))):
        type_key = str(r.get("type", "")).strip().lower()
        month, year = str(r.get("month", "")).strip(), str(r.get("year", "")).strip()
        ym = f"{month} {year}".strip()
        badge = (
            f'<span class="pub-type-badge badge-{_e(type_key if type_key in _PUB_TYPE_LABELS else "original")}">'
            f'{_e(_PUB_TYPE_LABELS.get(type_key, type_key))}</span>'
        )
        star = (
            '<span class="pub-star-badge" title="Featured publication" aria-label="Featured publication">&#9733;</span>'
            if _yes(r.get("featured", "")) else ""
        )
        title = _e(str(r.get("title", "")).strip())
        url = clean_url(str(r.get("url", "")).strip())
        title_html = (
            f'<a href="{_e(url)}" target="_blank" rel="noopener noreferrer">{title}</a>'
            if url.lower().startswith(("http://", "https://")) else title
        )
        authors = re.sub(r"(Shahriarirad R\*?)", r"<b>\1</b>", _e(str(r.get("authors", "")).strip()))
        hidden = " pub-hidden" if idx >= PUBS_INITIAL_SHOW else ""
        stories = (press or {}).get(str(r.get("n", "")).strip(), [])
        press_html = (
            f'<div class="pub-actions"><span class="pub-press"><span class="pub-press-k">in the news</span>'
            f'{_press_links_html(stories)}</span></div>' if stories else ""
        )
        items.append(
            f'<div class="pub-item{hidden}">'
            f'<div class="pub-year-col">{_e(ym)}{badge}{star}</div>'
            f'<div><div class="pub-title">{title_html}</div>'
            f'<div class="pub-authors">{authors}</div>'
            f'<div class="pub-journal"><em>{_e(str(r.get("journal", "")).strip())}</em></div>{press_html}</div>'
            f'</div>'
        )
    return "\n".join(items)


def _publications_section(pubs_df, press=None) -> str:
    total = len(pubs_df)
    shown = min(total, PUBS_INITIAL_SHOW)
    pub_items = _pub_items_html(pubs_df, press)
    type_dropdown = _dropdown_html(
        "pub-type-btn", "pub-type-panel", "All Types",
        ["Original Articles", "Reviews & Meta-analyses", "Case Reports", "Letters / Editorials"],
        ["original", "review", "case", "letter"]
    )
    auth_dropdown = _dropdown_html(
        "pub-auth-btn", "pub-auth-panel", "All Roles",
        ["1st Author", "2nd / Co-first", "Corresponding Author", "Last / Senior Author"],
        ["first", "co-first", "corresponding", "last"]
    )

    # Build topic filter tree from taxonomy
    topic_tree = ""
    for grp_key in sorted(TAXONOMY.keys()):
        grp = TAXONOMY[grp_key]
        subs_html = "\n".join(
            f'            <button class="filter-btn filter-sub-btn" type="button" aria-pressed="false" onclick="filterPubs(event,\'{sub_key}\',this,\'cat\')" data-cat="{sub_key}" data-main="{grp_key}">{_e(sub_label)}</button>'
            for sub_key, sub_label in sorted(grp["subs"].items(), key=lambda x: x[1])
        )
        topic_tree += f"""
        <div class="filter-main-group">
          <button class="filter-btn filter-main-btn" type="button" aria-pressed="false" onclick="filterPubsMain(event,this)" data-group="{grp_key}">
            <span>{_e(grp['label'])}</span><span class="filter-caret">&#9658;</span>
          </button>
          <div class="filter-sub-group" id="grp-{grp_key}" style="display:none">
{subs_html}
          </div>
        </div>"""

    return f"""
<!-- PUBLICATIONS -->
<div class="section-alt" id="publications">
<div class="section-wrap">
  <div class="section-label">Research Output</div>
  <h2>Publications</h2>
  <p class="pub-note pub-author-note" id="pub-author-note">* denotes corresponding author. My name is highlighted in bold.</p>

  <div class="pub-controls">
    <!-- Left: filter sidebar -->
    <div class="pub-filter-sidebar">
      <div class="pub-filter-group">
        <button class="filter-btn" type="button"
          style="width:100%;background:var(--gold);color:#fff;border-color:var(--gold);font-weight:500;text-align:center"
          onclick="resetPubFilters(event)" aria-label="Reset all publication filters">&#8635; Reset filters</button>
      </div>
      <div class="pub-filter-group">
        <span class="pub-filter-group-label">Article Type</span>
{type_dropdown}
      </div>
      <div class="pub-filter-group">
        <span class="pub-filter-group-label">Authorship</span>
{auth_dropdown}
      </div>
      <div class="pub-filter-group">
        <span class="pub-filter-group-label">Topic</span>
        <button class="filter-btn active" type="button" aria-pressed="true" onclick="filterPubs(event,'all',this,'cat')" id="cat-all-btn">All Topics</button>
{topic_tree}
      </div>
    </div>
    <!-- Right: search + list -->
    <div class="pub-list-wrap">
      <div class="pub-years" id="pub-years" hidden>
        <div class="pub-years-head"><span class="pub-years-title">papers per year</span><span class="pub-years-hint">select a year to filter</span></div>
        <div class="pub-years-bars" role="group" aria-label="Publications per year. Select a year to filter the list."></div>
      </div>
      <div class="search-row">
        <label class="search-shell" for="pub-search">
          <span id="pub-search-prefix" class="search-filter-prefix" hidden></span>
          <input class="pub-search search-input" type="search" id="pub-search" aria-label="Search publications" placeholder="Search title, author, journal, keyword..."
            oninput="handlePubSearchInput(this.value)">
        </label>
        <div id="pub-count" class="pub-count">Showing {shown} of {total}</div>
      </div>
      <div class="pub-list" id="pub-list">
{pub_items}
      </div>
    </div><!-- /pub-list-wrap -->
  </div><!-- /pub-controls -->
  <div style="text-align:center;padding:2rem 0 0" id="pub-more">
    <button class="btn-outline" type="button" onclick="showAllPubs(event)" style="border-color:var(--navy);color:var(--navy)">Show all publications</button>
  </div>
</div>
</div>"""


def _awards(awards_df) -> str:
    cards = []
    for _, r in awards_df.iterrows():
        url = r.get("url","").strip()
        title_html = (
            f'<a href="{_e(url)}" target="_blank" style="color:inherit;text-decoration:none">{_e(r["title"])} ↗</a>'
            if url else _e(r["title"])
        )
        cards.append(f"""    <div class="award-card">
      <div class="award-year">{_e(r["year"])}</div>
      <div class="award-title">{title_html}</div>
      <div class="award-org">{_e(r["org"])}</div>
    </div>""")
    return f"""
<!-- AWARDS -->
<div id="awards">
<div class="section-wrap">
  <div class="section-label">Recognition</div>
  <h2>Awards &amp; Honours</h2>
  <div class="awards-grid">
{''.join(cards)}
  </div>
</div>
</div>"""


def _visible_rows(df) -> list:
    """Rows of an optional CSV, minus any marked public_visible=no."""
    if df is None or not len(df):
        return []
    return [r for _, r in df.iterrows()
            if str(r.get("public_visible", "")).strip().lower() not in ("no", "false", "0")
            and str(r.get("title", "")).strip()]


def _linked_title(title, url) -> str:
    url = str(url or "").strip()
    if not url:
        return _e(title)
    return f'<a href="{_e(url)}" target="_blank" rel="noopener" style="color:inherit;text-decoration:none">{_e(title)} ↗</a>'


def _grants(grants_df) -> str:
    """Grants & Funding. Renders nothing until data/grants.csv has a visible row."""
    rows = _visible_rows(grants_df)
    if not rows:
        return ""
    items = []
    for r in rows:
        meta = " &nbsp;·&nbsp; ".join(
            _e(str(r.get(k, "")).strip()) for k in ("funder", "role", "amount") if str(r.get(k, "")).strip()
        )
        status = str(r.get("status", "")).strip()
        badge = f' <span class="entry-badge">{_e(status)}</span>' if status else ""
        items.append(f"""    <div class="patent-item">
      <div class="patent-date">{_e(str(r.get("period", "")).strip())}</div>
      <div>
        <div class="patent-title">{_linked_title(r.get("title", ""), r.get("url", ""))}{badge}</div>
        <div class="patent-id">{meta}</div>
      </div>
    </div>""")
    return f"""
<!-- GRANTS -->
<div id="grants">
<div class="section-wrap section-wrap-follow">
  <div class="section-label">Funding</div>
  <h2>Grants &amp; Funding</h2>
  <div class="patent-list">
{''.join(items)}
  </div>
</div>
</div>"""


def _invited_talks(talks_df) -> str:
    """Invited talks block for the top of Presentations; empty until there is data."""
    rows = _visible_rows(talks_df)
    if not rows:
        return ""
    items = []
    for r in rows:
        meta = " &nbsp;·&nbsp; ".join(
            _e(str(r.get(k, "")).strip()) for k in ("kind", "host", "location") if str(r.get(k, "")).strip()
        )
        items.append(f"""    <div class="patent-item">
      <div class="patent-date">{_e(str(r.get("date", "")).strip())}</div>
      <div>
        <div class="patent-title">{_linked_title(r.get("title", ""), r.get("url", ""))}</div>
        <div class="patent-id">{meta}</div>
      </div>
    </div>""")
    return f"""  <div class="invited-talks" id="invited-talks">
    <h3 class="subsection-title">Invited Talks <span class="subsection-count">{len(rows)}</span></h3>
    <div class="patent-list">
{''.join(items)}
    </div>
  </div>
"""


_PATENT_ISSUER_LABELS = {"IR": "Iranian Patent", "US": "US Patent", "EP": "European Patent"}

def _patents(patents_df) -> str:
    items = []
    for _, r in patents_df.iterrows():
        issuer_raw = str(r.get("issuer", "")).strip()
        issuer_label = _PATENT_ISSUER_LABELS.get(issuer_raw.upper(), issuer_raw or "Patent")
        status = str(r.get("status", "")).strip() or "Issued"
        date = str(r.get("date", "")).strip()
        issued = f"{status} {date}".strip()
        items.append(f"""    <div class="patent-item">
      <div class="patent-date">{_e(date)}</div>
      <div>
        <div class="patent-title">{_e(r["title"])}</div>
        <div class="patent-id">{_e(issuer_label)} No. {_e(r["number"])} &nbsp;·&nbsp; {_e(issued)}</div>
      </div>
    </div>""")
    return f"""
<!-- PATENTS -->
<div class="section-alt" id="patents">
<div class="section-wrap">
  <div class="section-label">Innovation</div>
  <h2>Patents &amp; Innovations</h2>
  <div class="patent-list">
{''.join(items)}
  </div>
</div>
</div>"""


def _journal_pills_html(journals_df) -> str:
    """Journals reviewed for, featured ones first; the rest sit behind "show all"."""
    if journals_df is None or not len(journals_df):
        return ""
    rows = journals_df.to_dict("records")
    featured = [r for r in rows if str(r.get("featured", "")).strip().lower() == "yes"]
    ordered = featured + [r for r in rows if r not in featured] if featured else rows
    pills = []
    for idx, r in enumerate(ordered):
        more = " more-item" if featured and idx >= len(featured) else ""
        name = _e(str(r.get("name", "")).strip())
        url = str(r.get("url", "")).strip()
        if url:
            pills.append(f'<a href="{_e(url)}" target="_blank" rel="noopener noreferrer" class="journal-pill{more}">{name} ↗</a>')
        else:
            pills.append(f'<span class="journal-pill{more}">{name}</span>')
    return "".join(pills)


def _editorial(editorial_df, profile: dict, journals_df=None) -> str:
    journal_pills = _journal_pills_html(journals_df)
    editor_items = []
    for _, r in editorial_df.iterrows():
        url = r.get("url","").strip()
        journal_html = (
            f'<a href="{_e(url)}" target="_blank">{_e(r["journal"])} ↗</a>'
            if url else _e(r["journal"])
        )
        editor_items.append(f"""      <div class="editor-item">
        <span class="editor-role">{_e(r["role"])}</span>
        <span class="editor-journal">{journal_html}</span>
        <span class="editor-period">{_e(r["period"])}</span>
      </div>""")
    peer_reviews  = profile.get("peer_reviews",       "149")
    manuscripts   = profile.get("manuscripts_reviewed","129")
    journals_cnt  = profile.get("journals_reviewed",   "67")
    return f"""
<!-- EDITORIAL & PEER REVIEW: one section, two distinct panels -->
<div id="reviewer">
<div class="section-wrap">
  <div class="section-label">Editorial Activity</div>
  <h2>Editorial &amp; Peer Review</h2>
  <div class="ed-grid">
    <section class="ed-panel ed-panel-editor" aria-labelledby="ed-editor-h">
      <span class="ed-kicker">editor</span>
      <h3 id="ed-editor-h" class="ed-h">Editorial Roles</h3>
      <div class="editor-list">
{''.join(editor_items)}
      </div>
    </section>
    <section class="ed-panel ed-panel-reviewer" aria-labelledby="ed-reviewer-h">
      <span class="ed-kicker">reviewer</span>
      <h3 id="ed-reviewer-h" class="ed-h">Peer Review</h3>
      <div class="reviewer-stats">
        <div><div class="reviewer-stat-num">{_e(peer_reviews)}</div><div class="reviewer-stat-label">Peer Reviews</div></div>
        <div><div class="reviewer-stat-num">{_e(manuscripts)}</div><div class="reviewer-stat-label">Manuscripts</div></div>
        <div><div class="reviewer-stat-num">{_e(journals_cnt)}</div><div class="reviewer-stat-label">Journals</div></div>
      </div>
      <h4 class="ed-sub">Journals reviewed for</h4>
      <div class="journal-grid is-collapsed" id="journal-grid">{journal_pills}</div>
    </section>
  </div>
</div>
</div>"""


_MONTH_ORD = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

def _month_num(value):
    return _MONTH_ORD.get(str(value or "").strip()[:3].lower(), 0)

def _pres_month_year(row):
    """Uniform 'Mon YYYY' display; falls back to year, then raw date."""
    month = str(row.get("month", "")).strip()
    year = str(row.get("year", "")).strip()
    if month and year:
        return f"{month} {year}"
    if year:
        return year
    return str(row.get("date", "")).strip()


def _presentations(pres_df, invited_html: str = "") -> str:
    # Newest first: sort by year then month, descending. Stable sort keeps the
    # original CSV order among entries that share the same month and year.
    rows = list(pres_df.to_dict("records"))
    rows.sort(
        key=lambda r: (
            int(str(r.get("year", "0")).strip() or 0),
            _month_num(r.get("month", "")),
        ),
        reverse=True,
    )
    items = []
    for r in rows:
        cats = parse_semicolon(r.get("cat",""))
        seen = set(); cats_u = [c for c in cats if not (c in seen or seen.add(c))]
        data_cats = ",".join(cats_u)
        keywords = parse_semicolon(r.get("keywords", ""))
        data_keywords = " ".join(keywords)
        cat_labels = " ".join(CAT_LABELS.get(c, c) for c in cats_u)
        type_cls  = r.get("type","poster").strip().lower()
        type_lbl  = type_cls.capitalize()
        tag_labels = (
            keywords
            + [CAT_LABELS.get(c, c) for c in cats_u]
            + [type_lbl, r.get("conference", ""), r.get("location", "")]
        )
        tags_html = _tag_chips_html(tag_labels, "pres-tag-chip", "applyPresSearchTag")
        search_text = " ".join([
            str(r.get("title", "")),
            str(r.get("venue", "")),
            str(r.get("conference", "")),
            str(r.get("location", "")),
            data_keywords,
            cat_labels,
            " ".join(tag_labels),
            str(r.get("presenter", "")),
        ])
        presenter = str(r.get("presenter", "") or "").strip()
        presenter_html = (
            f'<div class="pres-presenter">Presented by {_e(presenter)}</div>' if presenter else ""
        )
        items.append(f"""    <div class="pres-item" data-type="{_e(type_cls)}" data-location="{_e(r.get('location',''))}" data-cats="{_e(data_cats)}" data-keywords="{_e(data_keywords)}" data-search="{_e(search_text)}">
      <div class="pres-date-col">
        <span class="pres-year-txt">{_e(_pres_month_year(r))}</span>
        <span class="pres-type {type_cls}">{type_lbl}</span>
      </div>
      <div>
        <div class="pres-title">{_e(r.get('title',''))}</div>
        <div class="pres-venue">{_e(r.get('venue',''))}</div>
        <div class="pres-location">{_e(r.get('location',''))}</div>
        {presenter_html}
        <div class="pres-tags-row">{tags_html}</div>
      </div>
    </div>""")

    pres_type_dropdown = _dropdown_html(
        "pres-type-btn", "pres-type-panel", "All Types",
        ["Poster", "Oral"],
        ["poster", "oral"]
    )
    locations = sorted({
        str(r.get("location", "")).strip()
        for _, r in pres_df.iterrows()
        if str(r.get("location", "")).strip()
    })
    pres_loc_dropdown = _dropdown_html(
        "pres-loc-btn", "pres-loc-panel", "All Locations",
        locations,
        locations
    )

    # Presentations topic tree (same taxonomy)
    pres_topic_tree = ""
    for grp_key in sorted(TAXONOMY.keys()):
        grp = TAXONOMY[grp_key]
        subs_html = "\n".join(
            f'            <button class="filter-btn filter-sub-btn" type="button" aria-pressed="false" onclick="filterPres(event,\'cat\',\'{sub_key}\',this)" data-cat="{sub_key}" data-main="{grp_key}">{_e(sub_label)}</button>'
            for sub_key, sub_label in sorted(grp["subs"].items(), key=lambda x: x[1])
        )
        pres_topic_tree += f"""
        <div class="filter-main-group">
          <button class="filter-btn filter-main-btn" type="button" aria-pressed="false" onclick="filterPresMain(event,this)" data-group="{grp_key}">
            <span>{_e(grp['label'])}</span><span class="filter-caret">&#9658;</span>
          </button>
          <div class="filter-sub-group" id="pgrp-{grp_key}" style="display:none">
{subs_html}
          </div>
        </div>"""

    return f"""
<!-- PRESENTATIONS -->
<div class="section-alt" id="presentations">
<div class="section-wrap">
  <div class="section-label">Academic Engagements</div>
  <h2>Presentations</h2>
{invited_html}  <div class="pres-controls">
    <!-- Left: filter sidebar -->
    <div class="pres-filter-sidebar">
      <div class="pres-filter-group">
        <button class="filter-btn" type="button"
          style="width:100%;background:var(--gold);color:#fff;border-color:var(--gold);font-weight:500;text-align:center"
          id="pres-reset" aria-label="Reset all presentation filters" onclick="resetPresFilters(event)">&#8635; Reset filters</button>
      </div>
      <div class="pres-filter-group">
        <span class="pub-filter-group-label">Type</span>
{pres_type_dropdown}
      </div>
      <div class="pres-filter-group">
        <span class="pub-filter-group-label">Location</span>
{pres_loc_dropdown}
      </div>
      <div class="pres-filter-group">
        <span class="pub-filter-group-label">Topic</span>
{pres_topic_tree}
      </div>
    </div>
    <!-- Right: search + list -->
    <div class="pres-list-wrap">
      <div class="search-row">
        <label class="search-shell" for="pres-search">
          <span id="pres-search-prefix" class="search-filter-prefix" hidden></span>
          <input class="pres-search search-input" type="search" id="pres-search" aria-label="Search presentations" placeholder="Search title or conference..."
            oninput="filterPresSearch(this.value)">
        </label>
        <div id="pres-count" class="pub-count">{len(pres_df)} presentations</div>
      </div>
      <div class="pres-list" id="pres-list">
{''.join(items)}
      </div>
      <div class="pres-more-wrap" id="pres-more">
        <button class="btn-outline" type="button" onclick="togglePresMore(event)" style="border-color:var(--navy);color:var(--navy)">Show more presentations</button>
      </div>
    </div>
  </div></div>
</div>
</div>"""


def _open_source(profile: dict) -> str:
    github_url = profile.get("github_url", "").strip()
    github_user = profile.get("github_username", "").strip() or "SoRRad"
    github_icon = ICONS.get("github", "")
    github_card = ""
    if github_url:
        github_card = f"""  <div class="github-profile-row">
    <div class="repo-card repo-profile-card">
      <div class="repo-card-header repo-profile-heading">
        <span class="repo-card-icon github-profile-icon">{github_icon}</span>
        <span class="repo-card-name">GitHub Profile</span>
      </div>
      <div class="repo-links">
        <a href="{_e(github_url)}" target="_blank" rel="noopener noreferrer" class="repo-link primary" aria-label="View GitHub profile">View on GitHub &#8599;</a>
      </div>
    </div>
  </div>"""

    return f"""
<!-- OPEN SOURCE MODELS -->
<div id="opensource">
<div class="section-wrap">
  <div class="section-label">Open Science</div>
  <h2>Open Source Models &amp; Code</h2>
  <p style="font-size:.9rem;color:var(--text-muted);margin-bottom:1.8rem;line-height:1.85;max-width:680px">Open-source code, models, and academic software projects — all publicly available at github.com/{_e(github_user)}.</p>
{github_card}
  <div class="repos-grid" id="repos-grid"></div>
</div>
</div>"""


def _hobbies(hobbies_df) -> str:
    cards = []
    for _, r in hobbies_df.iterrows():
        name_esc = _e(r["name"])
        cards.append(f"""    <div class="hobby-card">
      <div class="hobby-icon">{r["icon"]}</div>
      <div><div class="hobby-name">{name_esc}</div><div class="hobby-desc">{_e(r["desc"])}</div></div>
    </div>""")
    return f"""
<!-- HOBBIES -->
<div class="section-alt" id="hobbies">
<div class="section-wrap">
  <div class="section-label">Personal</div>
  <h2>Extracurricular &amp; Hobbies</h2>
  <div class="hobbies-grid">
{''.join(cards)}
  </div>
</div>
</div>"""


REFS_INITIAL_SHOW = 3


def _references_section(refs_df=None) -> str:
    cards = []
    rows = refs_df.to_dict("records") if refs_df is not None else []
    for idx, r in enumerate(rows):
        links = []
        for n in ("1", "2"):
            label = str(r.get(f"link_label_{n}", "")).strip()
            url = str(r.get(f"link_url_{n}", "")).strip()
            if label and url:
                links.append(f'<a href="{_e(url)}" target="_blank" rel="noopener noreferrer" class="ref-link">{_e(label)} ↗</a>')
        more = " more-item" if idx >= REFS_INITIAL_SHOW else ""
        cards.append(
            f'<div class="ref-card{more}">'
            f'<div class="ref-name">{_e(str(r.get("name", "")).strip())}</div>'
            f'<div class="ref-role">{_e(str(r.get("role", "")).strip())}<br>'
            f'<em style="font-size:.73rem">{_e(str(r.get("inst", "")).strip())}</em></div>'
            f'<div class="ref-links" style="margin-top:.7rem">{"".join(links)}</div>'
            f'</div>'
        )
    return f"""
<!-- REFERENCES -->
<div id="references">
<div class="section-wrap">
  <div class="section-label">Professional Network</div>
  <h2>References</h2>
  <div class="refs-grid is-collapsed" id="refs-grid">{"".join(cards)}</div>
</div>
</div>"""


def _analytics(profile: dict) -> str:
    """Privacy-friendly visit counts (GoatCounter: no cookies, no consent banner).

    Off unless profile.csv sets analytics_goatcounter to your GoatCounter site
    code, e.g. 'rezashahriarirad' for https://rezashahriarirad.goatcounter.com.
    """
    code = str(profile.get("analytics_goatcounter", "") or "").strip().lower()
    if not code:
        return ""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", code):
        print(f"[build_html] WARNING: analytics_goatcounter '{code}' is not a valid GoatCounter code; analytics left off.")
        return ""
    return (
        f'<script data-goatcounter="https://{code}.goatcounter.com/count" '
        'async src="https://gc.zgo.at/count.js"></script>'
    )


def _footer(profile: dict) -> str:
    profile_links = []
    for label, href in [
        ("Google Scholar", profile.get("scholar_url", "")),
        ("PubMed", profile.get("pubmed_url", "")),
        ("ORCID", profile.get("orcid_url", "")),
        ("Scopus", profile.get("scopus_url", "")),
        ("Web of Science", profile.get("wos_url", "")),
        ("ResearchGate", profile.get("researchgate_url", "")),
        ("LinkedIn", profile.get("linkedin_url", "")),
        ("GitHub", profile.get("github_url", "")),
    ]:
        if href:
            profile_links.append(f'<a href="{_e(href)}" target="_blank" rel="noopener noreferrer">{_e(label)}</a>')
    for label, email in _public_email_records(profile):
        profile_links.append(_email_link(email, label, keep_content=True))
    footer_links_html = "\n    ".join(profile_links)
    footer_institution = "Department of Surgery - Surgical Innovation"

    return f"""
<!-- BACK TO TOP -->
<button class="back-to-top" id="back-to-top" type="button" aria-label="Back to top" title="Back to top">
  <svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><path d="M12 5 4 13h5v6h6v-6h5l-8-8z"/></svg>
</button>
<!-- FOOTER -->
<footer>
  <div class="footer-name">{_e(profile.get('name','Reza Shahriarirad, M.D.'))}</div>
  <!-- EDIT: Footer tagline -->
  <div class="footer-note">{_e(profile.get('title','Research Fellow'))} · {_e(footer_institution)} · {_e(profile.get('city_state','Rochester, MN'))}</div>
  <div class="footer-divider"></div>
  <div class="footer-links">
    {footer_links_html}
  </div>
</footer>"""


# ── JS data generators ─────────────────────────────────────────────────────

def _category_labels_js() -> str:
    payload = {
        **CAT_LABELS,
        **{grp_key: grp["label"] for grp_key, grp in TAXONOMY.items()},
    }
    return "const categoryLabels = " + json.dumps(payload, ensure_ascii=False, sort_keys=True) + ";"


def _pubs_js(pubs_df, citations_df=None, press=None) -> str:
    """Generate const publications=[...] from the CSV."""
    # Optional per-paper citation counts (data/citations.csv, refreshed weekly).
    cites = {}
    if citations_df is not None and len(citations_df):
        for _, c in citations_df.iterrows():
            value = str(c.get("citations", "")).strip()
            if value.isdigit():
                cites[str(c.get("n", "")).strip()] = int(value)
    entries = []
    for _, r in pubs_df.iterrows():
        n_raw = str(r.get("n", "")).strip()
        entries.append({
            "n": int(n_raw) if n_raw.isdigit() else 0,
            "year": str(r.get("year", "")).strip(),
            "month": str(r.get("month", "")).strip(),
            "type": str(r.get("type", "")).strip().lower(),
            "tags": [t.lower() for t in parse_semicolon(r.get("tags", ""))],
            "cat": [c.lower() for c in parse_semicolon(r.get("cat", ""))],
            "title": str(r.get("title", "")).strip(),
            "authors": str(r.get("authors", "")).strip(),
            "journal": str(r.get("journal", "")).strip(),
            "url": clean_url(str(r.get("url", "")).strip()),
            "keywords": parse_semicolon(r.get("keywords", "")),
            "highlight_topics": [h.lower() for h in parse_semicolon(r.get("highlight_topics", ""))],
            "featured": "yes" if _yes(r.get("featured", "")) else "",
        })
        if cites.get(n_raw):
            entries[-1]["cites"] = cites[n_raw]
        if (press or {}).get(n_raw):
            entries[-1]["press"] = [{"o": o, "u": u} for o, u in press[n_raw]]
    return "const publications = " + json.dumps(entries, ensure_ascii=False, separators=(",", ":")) + ";"


def _repos_js(repos_df) -> str:
    entries = []
    for _, r in repos_df.iterrows():
        entries.append(
            f'{{name:"{_q(r.get("name",""))}",language:"{_q(r.get("language",""))}",desc:"{_q(r.get("desc",""))}",url:"{_q(r.get("url",""))}",demo:"{_q(r.get("demo",""))}",paper:"{_q(r.get("paper",""))}",icon:"{_q(r.get("icon",""))}" }}'
        )
    if not entries:
        return "const openSourceRepos = [];"
    return "const openSourceRepos=[\n  " + ",\n  ".join(entries) + "\n];"


def _affiliations_js(aff_df) -> str:
    if aff_df is None or len(aff_df) == 0:
        return "const affiliations = [];"
    entries = []
    for _, r in aff_df.iterrows():
        if r.get("show_in_experience","yes").strip().lower() != "yes":
            continue
        entries.append(
            f'{{org_key:"{_q(r.get("org_key",""))}",name:"{_q(r.get("name",""))}",role:"{_q(r.get("role",""))}",pi_name:"{_q(r.get("pi_name",""))}",pi_title:"{_q(r.get("pi_title",""))}",institution:"{_q(r.get("institution",""))}",url:"{_q(r.get("url",""))}",logo_file:"{_q(r.get("logo_file",""))}",period:"{_q(r.get("period",""))}",desc:"{_q(r.get("desc",""))}" }}'
        )
    if not entries:
        return "const affiliations = [];"
    return "const affiliations=[\n  " + ",\n  ".join(entries) + "\n];"


# ── main ───────────────────────────────────────────────────────────────────

def main():
    data    = load_all_data()
    profile = get_profile(data)

    css = (ASSETS / "cv_style.css").read_text(encoding="utf-8")
    js  = (ASSETS / "cv_script.js").read_text(encoding="utf-8")
    photo_b64 = base64.b64encode((ROOT / "assets" / "headshot.jpg").read_bytes()).decode("ascii")

    # Count publications excluding blank/comment rows
    pub_count = len(data["publications"])

    # affiliations data (optional)
    aff_df = data.get("affiliations", None)

    parts = [
        _head(css, profile, data["education"]),
        _nav(has_grants=bool(_visible_rows(data.get("grants")))),
        '<main id="main" tabindex="-1">',
        _hero(profile, pub_count, photo_b64, data["publications"], _latest(data)),
        _about(profile),
        _research(data),
        _experience(data["experience"], data["education"],
                    data["skills_computing"], data["skills_interpersonal"],
                    data.get("skills_research", None), aff_df),
        _leadership(data["leadership"]),
        _publications_section(data["publications"], press_by_n(data)),
        _awards(data["awards"]),
        _grants(data.get("grants")),
        _patents(data["patents"]),
        _editorial(data["editorial"], profile, data["journals"]),
        _presentations(data["presentations"], _invited_talks(data.get("invited_talks"))),
        _open_source(profile),
        _hobbies(data["hobbies"]),
        _references_section(data["references"]),
        "</main>",
        _footer(profile),
        '\n<script>',
        _category_labels_js(),
        _pubs_js(data["publications"], data.get("citations"), press_by_n(data)),
        _repos_js(data["open_source"]),
        js,
        "</script>",
        _analytics(profile),
        "\n</body>\n</html>",
    ]

    OUT.write_text("\n".join(parts), encoding="utf-8")
    print(f"  Generated {OUT.relative_to(ROOT)}  ({OUT.stat().st_size:,} bytes)")
    print(f"  Publications in output: {pub_count}")


if __name__ == "__main__":
    main()
