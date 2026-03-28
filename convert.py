#!/usr/bin/env python3
"""
convert.py — transforms haferlach.de mirror into a modern flat HTML site.

Each old frameset page (frameset index + left nav frame + right content frame)
gets merged into a single modern HTML file with a global sidebar.

Usage:
  python3 convert.py

Input:  source/   — original .htm files downloaded from haferlach.de
Output: site/     — converted .html files + images (ready to browse)
The shared style.css is copied into every subdirectory of site/ that needs it.
"""

import json
import re
import shutil
from pathlib import Path
from bs4 import BeautifulSoup, Comment

MIRROR_ROOT = Path("source")   # original .htm files live here
OUTPUT_ROOT = Path("site")     # converted .html files go here
STYLE_SRC = Path("style.css")


def slugify(text: str) -> str:
    """Convert nav link text to a URL-safe hyphenated filename stem."""
    text = text.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")
    text = text.replace("Ä", "ae").replace("Ö", "oe").replace("Ü", "ue")
    text = text.replace("ß", "ss")
    text = text.lower()
    text = re.sub(r'[^a-z0-9]+', '-', text)
    return text.strip('-')


# Map directory name → CSS section class name + human label
SECTION_MAP = {
    "":          ("home",      "haferlach.de"),
    "btsv":      ("btsv",      "Fußball"),
    "soccer":    ("soccer",    "Fußball"),
    "kiss":      ("kiss",      "Musik"),
    "kisstour":  ("kisstour",  "Musik"),
    "kisscover": ("kisscover", "Musik"),
    "bike":      ("bike",      "Motorräder"),
    "bikes":     ("bikes",     "Motorräder"),
    "biketour":  ("biketour",  "Motorräder"),
    "car":       ("car",       "Autos & Eisenbahn"),
    "bahn":      ("bahn",      "Autos & Eisenbahn"),
    "ahnen":     ("ahnen",     "Sonstiges"),
    "rezepte":   ("rezepte",   "Sonstiges"),
}

# ─────────────────────────────────────────────────────────────────────────────
# Global sidebar nav — collected from left nav frames during research.
# Each entry: (section_class, section_label, [(link_text, relative_href), ...])
# hrefs are relative to mirror root (haferlach.de/).
# ─────────────────────────────────────────────────────────────────────────────
NAV_SECTIONS = [
    ("btsv", "Fußball – BTSV", [
        ("BTSV Startseite",           "btsv/right_3.html"),
        ("\"Meine\" Seite",           "btsv/btsv_fans.html"),
        ("Lebenslange Dauerkarte",    "btsv/btsv_ldk.html"),
        ("Alte Eintrittskarten",      "btsv/btsv_karten.html"),
        ("Vereinsgeschichte",         "btsv/btsv_geschichte.html"),
        ("Eintracht Ente",            "btsv/btsv_ente.html"),
        ("Autokino 2020",             "btsv/btsv_kino.html"),
    ]),
    ("soccer", "Fußball – WM & EM", [
        ("WM und EM Startseite",      "soccer/right_3_1.html"),
        ("WM 2006 – Ablaufplan",      "soccer/wm_game.html"),
        ("WM 2006 – Spiel 1 Leipzig", "soccer/wm_game_1.html"),
        ("WM 2006 – Spiel 2 Berlin",  "soccer/wm_game_2.html"),
        ("WM 2006 – Frankreich/Südkorea", "soccer/wm_game_3.html"),
        ("WM 2006 – Costa Rica/Polen",    "soccer/wm_game_4.html"),
        ("WM 2006 – Spanien/Frankreich",  "soccer/wm_game_5.html"),
        ("WM 2006 – FIFA Trophäe",   "soccer/wm_trophy.html"),
        ("EM 2021 – Portugal-DE",    "soccer/em_game_1.html"),
    ]),
    ("kiss", "Musik – KISS", [
        ("KISS Startseite",           "kiss/right_2.html"),
        ("Meine KISS Story Teil 1",   "kiss/kissstory_1.html"),
        ("Meine KISS Story Teil 2",   "kiss/kissstory_2.html"),
        ("Meine KISS Sammlung",       "kiss/fan.html"),
        ("Konzerte & Tickets",        "kiss/history.html"),
        ("Window Color",              "kiss/color.html"),
        ("Bye Bye KISS",              "kiss/bye.html"),
    ]),
    ("kisstour", "Musik – KISS Tourberichte", []),   # populated from mirror
    ("kisscover", "Musik – KISS Cover Bands", []),   # populated from mirror
    ("bike", "Motorräder – Allgemein", []),          # populated from mirror
    ("bikes", "Motorräder – Eigene", []),            # populated from mirror
    ("biketour", "Motorräder – Tourberichte", []),   # populated from mirror
    ("car", "Autos", []),                            # populated from mirror
    ("bahn", "Eisenbahn", []),                       # populated from mirror
    ("ahnen", "Ahnenforschung", [
        ("Ahnen Startseite",          "ahnen/right_1.html"),
        ("Über mich",                 "ahnen/myself.html"),
        ("Familienwappen",            "ahnen/wappen.html"),
        ("Geschichte",                "ahnen/history.html"),
        ("Ahnen",                     "ahnen/ahnen.html"),
        ("Suche",                     "ahnen/suche.html"),
        ("Ahnenuhr",                  "ahnen/ahn_uhr.html"),
        ("Galerie",                   "ahnen/galerie/index.html"),
        ("Ahnentag 2009",             "ahnen/genday09.html"),
    ]),
    ("rezepte", "Rezepte", []),   # populated from mirror via directory scan
]


def read_html(path: Path) -> BeautifulSoup | None:
    """Read an HTML file trying utf-8 then latin-1."""
    for enc in ("utf-8", "latin-1", "cp1252"):
        try:
            text = path.read_text(encoding=enc)
            return BeautifulSoup(text, "html.parser")
        except (UnicodeDecodeError, FileNotFoundError):
            continue
    return None


def is_frameset(soup: BeautifulSoup) -> bool:
    return bool(soup.find("frameset"))


def is_left_nav(path: Path) -> bool:
    name = path.stem.lower()
    return name.startswith("left") or name == "left"


def is_right_frame(path: Path) -> bool:
    name = path.stem.lower()
    return name.startswith("right") or name == "right"


def get_frameset_frames(soup: BeautifulSoup) -> tuple[str | None, str | None]:
    """Return (left_src, right_src) from a frameset."""
    frames = soup.find_all("frame")
    left_src = right_src = None
    for frame in frames:
        name = (frame.get("name") or "").lower()
        src = frame.get("src", "")
        if "link" in name or "left" in name:
            left_src = src
        elif "recht" in name or "right" in name or "content" in name:
            right_src = src
    return left_src, right_src


def extract_body_content(soup: BeautifulSoup) -> str:
    """Extract the inner HTML of <body>, stripping old background/color attrs."""
    body = soup.find("body")
    if not body:
        return str(soup)
    # Remove old presentational body attributes
    for attr in ["background", "text", "link", "vlink", "alink", "bgcolor", "onload"]:
        if attr in body.attrs:
            del body.attrs[attr]
    return body.decode_contents()


def get_title(soup: BeautifulSoup) -> str:
    title_tag = soup.find("title")
    if title_tag and title_tag.string:
        return title_tag.string.strip()
    return "haferlach.de"


def css_path_from(html_path: Path) -> str:
    """Return relative path to style.css from the given html file's directory."""
    depth = len(html_path.relative_to(OUTPUT_ROOT).parts) - 1
    if depth == 0:
        return "style.css"
    return "../" * depth + "style.css"


def section_class_for(path: Path) -> str:
    """Determine section CSS class from the file's directory."""
    parts = path.relative_to(MIRROR_ROOT).parts
    dir_name = parts[0] if len(parts) > 1 else ""
    return SECTION_MAP.get(dir_name, ("home", ""))[0]


def fix_links(html: str, base_path: Path) -> str:
    """Remove target attributes and fix .htm → .html in href/src."""
    # Remove target="rechts" and target="_top" (case-insensitive)
    html = re.sub(r'\s+target\s*=\s*["\'](?:rechts|_top|_blank)["\']', "", html, flags=re.IGNORECASE)
    # .htm → .html in href="..." and src="..."  (only for local links, not http)
    def fix_href(m):
        full, attr, val = m.group(0), m.group(1), m.group(2)
        if val.startswith("http") or val.startswith("mailto") or val.startswith("#"):
            return full
        new_val = re.sub(r'\.htm\b', ".html", val)
        return f'{attr}="{new_val}"'
    html = re.sub(r'(href|src)="([^"]*)"', fix_href, html, flags=re.IGNORECASE)
    return html


def tag_photo_tables(body_html: str) -> str:
    """Add class='photo-table' to tables that contain images (layout tables)."""
    soup = BeautifulSoup(body_html, "html.parser")
    for table in soup.find_all("table"):
        if table.find("img"):
            classes = table.get("class", [])
            if "photo-table" not in classes:
                table["class"] = classes + ["photo-table"]
    return str(soup)


SLUG_MAP: dict[str, str] = {}  # old href (e.g. "car/23opel3.html") → new href


def build_slug_map() -> None:
    global SLUG_MAP
    SLUG_MAP = {}
    seen: dict[str, int] = {}  # (dir/slug) → count, for deduplication

    for _section_id, _label, links in NAV_SECTIONS:
        for text, old_href in links:
            if old_href.endswith("/index.html"):
                continue
            parts = old_href.rsplit("/", 1)
            old_dir = parts[0] if len(parts) > 1 else ""
            slug = slugify(text)
            key = f"{old_dir}/{slug}" if old_dir else slug
            if key in seen:
                seen[key] += 1
                slug = f"{slug}-{seen[key]}"
            else:
                seen[key] = 1
            new_href = f"{old_dir}/{slug}.html" if old_dir else f"{slug}.html"
            if new_href != old_href:
                SLUG_MAP[old_href] = new_href


def clean_img_attrs(body_html: str) -> str:
    """Remove redundant presentational attributes from img tags."""
    soup = BeautifulSoup(body_html, "html.parser")

    # Remove border="0" / border="" from every element
    for tag in soup.find_all(True):
        b = tag.get("border", None)
        if b is not None and (b == "0" or b == ""):
            del tag["border"]

    for img in soup.find_all("img"):
        img.attrs.pop("heigh", None)  # typo — ignored by all browsers
        align = img.attrs.pop("align", "").lower()
        if align == "left":
            img["style"] = "float:left;margin:0 1em 0.5em 0"
        elif align == "right":
            img["style"] = "float:right;margin:0 0 0.5em 1em"
        # align="MIDDLE", "center", etc. → just removed

    return str(soup)


def apply_slug_renames(html: str) -> str:
    """Rewrite hrefs/srcs in body HTML to use slugified filenames."""
    if not SLUG_MAP:
        return html
    for old_href, new_href in SLUG_MAP.items():
        old_file = old_href.rsplit("/", 1)[-1]
        new_file = new_href.rsplit("/", 1)[-1]
        # Replace the old filename within any path ending in it (handles relative + absolute links)
        html = re.sub(
            r'(?<=["/])' + re.escape(old_file) + r'(?=")',
            new_file, html
        )
    return html


def build_nav_section_html(section_id: str, label: str, links: list, active: bool, depth: int) -> str:
    prefix = "../" * depth
    link_items = "\n".join(
        f'          <li><a href="{prefix}{SLUG_MAP.get(href, href)}">{text}</a></li>'
        for text, href in links
    ) if links else '<li><em style="color:var(--sidebar-muted);font-size:0.8rem;padding:0.4rem 1.25rem;display:block">— keine Unterseiten —</em></li>'

    open_attr = " open" if active else ""
    return f"""
        <details class="nav-section" id="nav-{section_id}"{open_attr}>
          <summary>{label}</summary>
          <ul class="nav-links">
{link_items}
          </ul>
        </details>"""


def build_sidebar(active_section: str, depth: int) -> str:
    prefix = "../" * depth
    top_links = f"""
        <ul class="nav-links nav-top">
          <li><a href="{prefix}index.html">Startseite</a></li>
          <li><a href="{prefix}impressum.html">Impressum</a></li>
          <li><a href="{prefix}datenschutz.html">Datenschutzerklärung</a></li>
        </ul>"""

    sections_html = ""
    for section_id, label, links in NAV_SECTIONS:
        active = (section_id == active_section)
        sections_html += build_nav_section_html(section_id, label, links, active, depth)

    return f"""      <div class="sidebar-header">
        <a href="{prefix}index.html" class="sidebar-logo">haferlach<span>.de</span></a>
        <p class="sidebar-tagline">Private Homepage der Familie Haferlach</p>
      </div>
      <input type="checkbox" id="nav-toggle" class="nav-toggle">
      <label for="nav-toggle" class="nav-toggle-label">
        <span class="hamburger"><span></span><span></span><span></span></span>
        Navigation
      </label>
      <nav class="sidebar-nav" aria-label="Hauptnavigation">
        {top_links}
        {sections_html}
      </nav>"""


def generate_nav_html() -> str:
    """Generate nav.html — a standalone sidebar snippet with root-relative links."""
    top_links = """    <ul class="nav-links nav-top">
      <li><a href="/index.html">Startseite</a></li>
      <li><a href="/impressum.html">Impressum</a></li>
      <li><a href="/datenschutz.html">Datenschutzerklärung</a></li>
    </ul>"""

    sections_html = ""
    for section_id, label, links in NAV_SECTIONS:
        link_items = "\n".join(
            f'        <li><a href="/{SLUG_MAP.get(href, href)}">{text}</a></li>'
            for text, href in links
        ) if links else '        <li><em style="color:var(--sidebar-muted);font-size:0.8rem;padding:0.4rem 1.25rem;display:block">— keine Unterseiten —</em></li>'
        sections_html += f"""
    <details class="nav-section" id="nav-{section_id}">
      <summary>{label}</summary>
      <ul class="nav-links">
{link_items}
      </ul>
    </details>"""

    return f"""<div class="sidebar-header">
  <a href="/index.html" class="sidebar-logo">haferlach<span>.de</span></a>
  <p class="sidebar-tagline">Private Homepage der Familie Haferlach</p>
</div>
<input type="checkbox" id="nav-toggle" class="nav-toggle">
<label for="nav-toggle" class="nav-toggle-label">
  <span class="hamburger"><span></span><span></span><span></span></span>
  Navigation
</label>
<nav class="sidebar-nav" aria-label="Hauptnavigation">
  {top_links}
  {sections_html}
</nav>
"""


def generate_nav_js(nav_html: str) -> str:
    """Generate nav.js: fetch nav.html over HTTP, fall back to embedded HTML for file://."""
    escaped = nav_html.replace('\\', '\\\\').replace('`', '\\`').replace('${', '\\${')
    return f"""\
/* Auto-generated by convert.py */
(function () {{
  var FALLBACK = `{escaped}`;

  function injectNav(html) {{
    var sidebar = document.querySelector('.sidebar');
    if (!sidebar) return;
    sidebar.innerHTML = html;
    var cls = (document.body.className || '').split(/\\s+/)[0];
    var section = cls.replace('section-', '');
    var el = document.getElementById('nav-' + section);
    if (el) el.open = true;
  }}

  var depth = parseInt(document.body.dataset.depth || '0', 10);
  var navUrl = '../'.repeat(depth) + 'nav.html';
  fetch(navUrl)
    .then(function (r) {{ return r.text(); }})
    .then(injectNav)
    .catch(function () {{
      var prefix = '../'.repeat(depth);
      injectNav(FALLBACK.split('href="/').join('href="' + prefix));
    }});
}})();
"""


def build_page(title: str, body_content: str, active_section: str, css_rel: str, depth: int) -> str:
    nav_js_rel = ("../" * depth) + "nav.js"
    return f"""<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{title} – haferlach.de</title>
  <link rel="stylesheet" href="{css_rel}">
</head>
<body class="section-{active_section}" data-depth="{depth}">
  <div class="page">
    <aside class="sidebar"></aside>
    <main class="content">
      <div class="content-inner">
{body_content}
      </div>
    </main>
  </div>
  <script src="{nav_js_rel}"></script>
</body>
</html>
"""


def populate_nav_from_mirror():
    """
    For sections with empty links lists (populated from mirror), read the
    left nav files from the mirror and extract links.
    """
    section_left_nav_files = {
        "kisstour":  MIRROR_ROOT / "kisstour" / "left_21.htm",
        "kisscover": MIRROR_ROOT / "kisscover" / "left_22.htm",
        "bike":      MIRROR_ROOT / "bike" / "left_9_1.htm",
        "bikes":     MIRROR_ROOT / "bikes" / "left_9_2.htm",
        "biketour":  MIRROR_ROOT / "biketour" / "left_9_3.htm",
        "car":       MIRROR_ROOT / "car" / "left_4.htm",
        "bahn":      MIRROR_ROOT / "bahn" / "left.htm",
        "rezepte":   MIRROR_ROOT / "rezepte" / "left_6.htm",
        "soccer":    MIRROR_ROOT / "soccer" / "left_3_1.htm",
    }
    skip_hrefs = {"#", "../index.htm", ""}

    for i, (section_id, label, links) in enumerate(NAV_SECTIONS):
        if links:  # already populated
            continue
        nav_file = section_left_nav_files.get(section_id)
        if not nav_file or not nav_file.exists():
            continue
        soup = read_html(nav_file)
        if not soup:
            continue
        nav_links = []

        def _skip_href(h):
            if not h or h in skip_hrefs or h.startswith("../"):
                return True
            if h.endswith("#") or h == "#":
                return True
            if "impressum" in h.lower() or "datenschutz" in h.lower():
                return True
            if "_inhalt" in h.lower():
                return True
            return False

        def _add_link(a_tag, prefix=None):
            href = a_tag.get("href", "").strip()
            if _skip_href(href):
                return
            text = a_tag.get_text(separator=" ", strip=True)
            if not text:
                return
            if prefix and not text.startswith(prefix):
                text = f"{prefix}: {text}"
            full_href = f"{section_id}/{re.sub(r'.htm$', '.html', href)}"
            nav_links.append((text, full_href))

        # Walk top-level <li> items; handle nested <ul> sub-groups
        top_ul = soup.find("ul")
        if top_ul:
            for li in top_ul.find_all("li", recursive=False):
                if li.find("h2"):
                    continue
                a = li.find("a", recursive=False)
                if not a:
                    continue
                href = a.get("href", "").strip()
                sub_ul = li.find("ul")
                if sub_ul and (href.endswith("#") or href == "#"):
                    # Anchor-only parent = group header; walk its children
                    group_name = a.get_text(separator=" ", strip=True)
                    for sub_li in sub_ul.find_all("li", recursive=False):
                        sub_a = sub_li.find("a")
                        if sub_a:
                            _add_link(sub_a, prefix=group_name)
                else:
                    _add_link(a)

        # Fallback: if left nav had no usable links, scan the directory for content pages
        if not nav_links:
            nav_links = scan_dir_for_nav(section_id)

        # For tour/listing sections: deduplicate by href, then sort by year in link text
        if section_id in ("biketour", "kisstour", "bahn"):
            seen = {}
            for text, href in nav_links:
                if href not in seen:
                    seen[href] = text
            nav_links = [(text, href) for href, text in seen.items()]
            def year_key(item):
                m = re.search(r'\b(19\d{2}|20\d{2})\b', item[0])
                return int(m.group(1)) if m else 9999
            nav_links.sort(key=year_key)

        NAV_SECTIONS[i] = (section_id, label, nav_links)


def scan_dir_for_nav(section_id: str) -> list:
    """
    For sections where the left nav has no usable links (e.g. all href="#"),
    scan the section directory for content pages and use their h1 as the label.
    Skips left/right/frameset/impressum/datenschutz files.
    """
    section_dir = MIRROR_ROOT / section_id
    if not section_dir.exists():
        return []
    skip_stems = {"impressum", "datenschutz", f"{section_id}_inhalt", "index"}
    skip_prefixes = ("left", "right")
    nav_links = []
    for htm in sorted(section_dir.glob("*.htm")):
        name = htm.stem.lower()
        if name in skip_stems or any(name.startswith(p) for p in skip_prefixes):
            continue
        soup = read_html(htm)
        if not soup or is_frameset(soup):
            continue
        h1 = soup.find("h1")
        title = h1.get_text(strip=True) if h1 else get_title(soup)
        if not title or title == "haferlach.de":
            continue
        nav_links.append((title, f"{section_id}/{htm.stem}.html"))
    return nav_links


def convert_file(htm_path: Path) -> Path | None:
    """
    Convert a single .htm file to a modern .html.
    Returns the output path, or None if skipped.
    """
    if is_left_nav(htm_path):
        return None  # skip left nav frames

    soup = read_html(htm_path)
    if not soup:
        return None

    # Determine output path (.htm → .html) under OUTPUT_ROOT, applying slug renames
    rel = htm_path.relative_to(MIRROR_ROOT).with_suffix(".html")
    rel_str = str(rel).replace("\\", "/")
    if rel_str in SLUG_MAP:
        new_rel = Path(SLUG_MAP[rel_str])
        out_path = OUTPUT_ROOT / new_rel
        depth = len(new_rel.parts) - 1
    else:
        out_path = OUTPUT_ROOT / rel
        depth = len(rel.parts) - 1
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if is_frameset(soup):
        # For frameset pages, use the right frame's content
        _, right_src = get_frameset_frames(soup)
        if right_src:
            right_path = htm_path.parent / right_src
            right_soup = read_html(right_path)
            if right_soup:
                soup = right_soup  # use right frame content
        elif not right_src:
            return None  # can't determine content

    title = get_title(soup)
    body_content = extract_body_content(soup)
    body_content = fix_links(body_content, htm_path)
    body_content = apply_slug_renames(body_content)
    body_content = tag_photo_tables(body_content)
    body_content = clean_img_attrs(body_content)
    active_section = section_class_for(htm_path)
    css_rel = css_path_from(out_path)

    page_html = build_page(title, body_content, active_section, css_rel, depth)
    out_path.write_text(page_html, encoding="utf-8")
    return out_path


IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".ico", ".svg", ".webp"}


def copy_images():
    """Copy all image files from source/ to site/, preserving directory structure."""
    copied = 0
    for src in MIRROR_ROOT.rglob("*"):
        if src.suffix.lower() in IMAGE_EXTS:
            dest = OUTPUT_ROOT / src.relative_to(MIRROR_ROOT)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            copied += 1
    print(f"  Copied {copied} images")


def copy_stylesheets():
    """Copy style.css to site/ root and all subdirectories that contain HTML."""
    if not STYLE_SRC.exists():
        print(f"WARNING: {STYLE_SRC} not found — skipping stylesheet copy")
        return
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    dest_root = OUTPUT_ROOT / "style.css"
    shutil.copy2(STYLE_SRC, dest_root)
    print(f"  Copied style.css → {dest_root}")
    for subdir in OUTPUT_ROOT.iterdir():
        if subdir.is_dir() and any(subdir.glob("*.html")):
            shutil.copy2(STYLE_SRC, subdir / "style.css")
            print(f"  Copied style.css → {subdir / 'style.css'}")


def convert_all():
    if not MIRROR_ROOT.exists():
        print(f"ERROR: Source directory {MIRROR_ROOT} not found.")
        print("Run: wget --mirror --convert-links --adjust-extension --page-requisites --no-parent --directory-prefix=mirror https://haferlach.de/")
        print("Then: mv mirror/haferlach.de source && find source -name '*.htm' ... (see README)")
        return

    print("Step 1: Populating nav from mirror left-nav files...")
    populate_nav_from_mirror()
    build_slug_map()
    print(f"  Built slug map: {len(SLUG_MAP)} renames")

    print("Step 1b: Writing nav.html and nav.js...")
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    nav_html = generate_nav_html()
    (OUTPUT_ROOT / "nav.html").write_text(nav_html, encoding="utf-8")
    (OUTPUT_ROOT / "nav.js").write_text(generate_nav_js(nav_html), encoding="utf-8")
    print(f"  Wrote {OUTPUT_ROOT / 'nav.html'} and {OUTPUT_ROOT / 'nav.js'}")

    print("Step 2: Copying images and style.css...")
    copy_images()
    copy_stylesheets()

    print("Step 3: Converting HTML files...")
    converted = skipped = errors = 0

    for htm_path in sorted(MIRROR_ROOT.rglob("*.htm")):
        try:
            result = convert_file(htm_path)
            if result:
                converted += 1
                print(f"  ✓ {result.relative_to(OUTPUT_ROOT)}")
            else:
                skipped += 1
        except Exception as e:
            errors += 1
            print(f"  ✗ {htm_path.relative_to(MIRROR_ROOT)}: {e}")

    print(f"\nDone: {converted} converted, {skipped} skipped, {errors} errors")
    print(f"Open: mirror/haferlach.de/index.html")


if __name__ == "__main__":
    convert_all()
