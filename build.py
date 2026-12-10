"""Turns the files in content/ into the finished website in _site/.

You never need to edit this file to add or remove work.
"""
import hashlib
import re
import shutil
import sys
from html import escape
from pathlib import Path

from PIL import Image, ImageOps

try:  # lets iPhone .heic photos work
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:
    pass

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
OUT = ROOT / "_site"

IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".tif", ".tiff"}
# The tabs themselves are listed in content/tabs.txt, not here.
DEFAULT_TABS = "illustration | illustration\ndesign | design\nvideo | videos\ncontact | contact"

problems = []
destinations = {}  # page names the home page can link to

def read_text(path):
    return path.read_text(encoding="utf-8-sig").strip() if path.is_file() else ""


def read_settings():
    settings = {"name": "portfolio", "email": "", "intro": "", "bio": ""}
    for line in read_text(CONTENT / "about.txt").splitlines():
        key, found, value = line.partition(":")
        if found and key.strip().lower() in settings:
            settings[key.strip().lower()] = value.strip()
    return settings


def describe(stem):
    """'2026-11 blue chair' -> ('blue chair', '2026', '2026-11')."""
    match = re.match(r"^((?:19|20)\d\d)(?:-(\d\d))?(?:-(\d\d))?[ _-]*(.*)$", stem)
    if not match:
        return stem.replace("_", " ").strip(), "", ""
    year, month, day, title = match.groups()
    date = "-".join(part for part in (year, month, day) if part)
    return title.replace("_", " ").strip(), year, date


def ordered(paths):
    """Newest date first, then undated files A to Z."""
    paths = sorted(paths, key=lambda p: p.name.lower())
    dated = [p for p in paths if describe(p.stem)[2]]
    dated.sort(key=lambda p: describe(p.stem)[2], reverse=True)
    return dated + [p for p in paths if not describe(p.stem)[2]]


def images_in(folder):
    if not folder.is_dir():
        return []
    return ordered(p for p in folder.iterdir()
                   if p.is_file() and p.suffix.lower() in IMAGE_TYPES
                   and not p.name.startswith("."))


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "work"


def read_tabs():
    """Each line of tabs.txt is 'name shown | folder'. Line order is tab order."""
    tabs, used = [], {"index", "home"}
    for line in (read_text(CONTENT / "tabs.txt") or DEFAULT_TABS).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        label, _, folder = line.partition("|")
        label = label.strip()
        folder = folder.strip() or label
        if not label or folder.lower() == "home":
            problems.append("content/tabs.txt line: " + line)
            continue
        key, number = slug(folder), 2
        while key in used:
            key, number = "%s-%d" % (slug(folder), number), number + 1
        used.add(key)
        tabs.append({"label": label, "folder": folder, "key": key})
    return tabs


def find_folder(name):
    """The folder inside content/ with this name, ignoring capital letters."""
    return next((p for p in CONTENT.iterdir()
                 if p.is_dir() and p.name.lower() == name.lower()), None)


def process(path):
    """Make web-sized copies. Returns None (and records why) if the file is unreadable."""
    key = slug(path.stem)[:40] + "-" + hashlib.sha1(
        str(path.relative_to(CONTENT)).encode()).hexdigest()[:8]
    title, year, _ = describe(path.stem)
    work = {"title": title, "year": year, "note": read_text(path.with_suffix(".txt"))}
    try:
        with Image.open(path) as source:
            if path.suffix.lower() == ".gif":  # keep animation
                shutil.copy(path, OUT / "img" / (key + ".gif"))
                width, height = source.size
                work["full"] = work["thumb"] = "img/" + key + ".gif"
            else:
                picture = ImageOps.exif_transpose(source)
                picture = picture.convert("RGBA" if "A" in picture.getbands()
                                          or "transparency" in picture.info else "RGB")
                for label, size in (("full", 2200), ("thumb", 900)):
                    copy = picture.copy()
                    copy.thumbnail((size, size), Image.LANCZOS)
                    work[label] = "img/%s-%s.webp" % (key, label)
                    copy.save(OUT / work[label], "WEBP", quality=85)
                width, height = picture.size
    except Exception as error:  # one bad file must not stop the whole site
        problems.append("%s: %s" % (path.relative_to(ROOT), error))
        return None
    work["ratio"] = width / height
    return work


def works_in(folder):
    return [w for w in (process(p) for p in images_in(folder)) if w]


def caption(work):
    return ", ".join(part for part in (work["title"], work["year"]) if part)


def read_options(folder):
    """options.txt lines look like 'heading: off' or 'captions: off'."""
    options = {}
    for line in read_text(folder / "options.txt").splitlines():
        key, found, value = line.partition(":")
        if found and not key.strip().startswith("#"):
            options[key.strip().lower()] = value.strip().lower()
    return options


def is_off(options, key):
    return options.get(key) in ("off", "no", "hide", "false")
    
def to_scale(value):
    """Turns '1.5' into 1.5. Returns None if it isn't a sensible number."""
    try:
        number = float(str(value).strip())
    except ValueError:
        return None
    return number if 0.1 <= number <= 5 else None


def read_sizes(folder):
    """sizes.txt lines look like 'image name | 1.5'. Bigger number = bigger image."""
    sizes = {}
    for line in read_text(folder / "sizes.txt").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, _, value = line.rpartition("|")
        number = to_scale(value)
        if name.strip() and number:
            sizes[name.strip().lower()] = number
        else:
            problems.append("%s/sizes.txt: use 'image name | number' (0.1 to 5): %s" % (folder.name, line))
    return sizes

def read_links(folder):
    """links.txt lines look like 'image name | page name'."""
    links = {}
    for line in read_text(folder / "links.txt").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, _, where = line.partition("|")
        if name.strip() and where.strip():
            links[name.strip().lower()] = where.strip()
        else:
            problems.append("%s/links.txt: use 'image name | page name': %s" % (folder.name, line))
    return links


def destination(where):
    """A page name (tab or project folder) or a full https:// link."""
    if where.lower().startswith(("http://", "https://")):
        return where
    found = destinations.get(where.lower())
    if not found:
        problems.append("home/links.txt: no page named '%s'" % where)
    return found

def scatter_look(key):
    """A repeatable 'random' size and offset for one image."""
    h = hashlib.sha1(key.encode()).digest()
    size = 0.55 + h[0] / 255 * 1.0          # 0.55x to 1.55x
    across = (h[1] / 255 - 0.5) * 80        # sideways nudge in pixels
    down = h[2] / 255 * 120 - 20            # vertical nudge in pixels
    return size, across, down

def tile(work, up="", link=None, label=None, captions=True, scale=None):
    text = label if label is not None else caption(work)
    if not captions:
        text = ""
    if link:
        attributes = 'href="%s"' % escape(link)
    else:
        attributes = 'href="%s" data-view data-caption="%s" data-note="%s"' % (
            up + work["full"], escape(text), escape(work["note"]))
    figcaption = "<figcaption>%s</figcaption>" % escape(text) if text else ""
    style = "--r:%.4f" % work["ratio"]
    if scale:
        style += ";--k:%s" % scale
    return ('<figure style="%s"><a %s><img src="%s" alt="%s" loading="lazy"></a>%s</figure>') % (
        style, attributes, up + work["thumb"],
        escape(text or work["title"] or "artwork"), figcaption)

def gallery(tiles, size=None, extra=""):
    if not tiles:
        return '<p class="empty">new work coming soon.</p>'
    scale = to_scale(size) if size else None
    style = ' style="--s:%s"' % scale if scale else ""
    return '<div class="gallery%s"%s>%s</div>' % (extra, style, "".join(tiles))

def page(settings, filename, current, body):
    up = "../" * filename.count("/")
    tabs = settings["tabs"]
    links = "".join('<a href="%s%s.html"%s>%s</a>' % (
        up, tab["key"], ' aria-current="page"' if tab["key"] == current else "",
        escape(tab["label"])) for tab in tabs)
    name = escape(settings["name"])
    title = next(("%s | %s" % (escape(t["label"]), name)
                  for t in tabs if t["key"] == current), name)
    html = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title)s</title>
<link rel="stylesheet" href="%(up)sstyle.css">
</head>
<body>
<header><a class="name" href="%(up)sindex.html">%(name)s</a><nav>%(links)s</nav></header>
<main>
%(body)s
</main>
<script src="%(up)ssite.js"></script>
</body>
</html>
""" % {"title": title, "up": up, "name": name, "links": links, "body": body}
    (OUT / filename).write_text(html, encoding="utf-8")


def section(settings, tab):
    """A gallery page. Each folder inside it becomes its own project page."""
    name = tab["key"]
    folder = find_folder(tab["folder"])
    tiles = []
    options = read_options(folder) if folder else {}
    sizes = read_sizes(folder) if folder else {}
    show = not is_off(options, "captions")
    projects = ordered(p for p in folder.iterdir() if p.is_dir()) if folder else []
    for project in projects:
        works = works_in(project)
        if not works:
            continue
        title, year, _ = describe(project.name)
        label = ", ".join(part for part in (title, year) if part)
        filename = "projects/%s-%s.html" % (name, slug(project.name))
        destinations[project.name.lower()] = filename
        destinations[title.lower()] = filename
        cover = next((w for w in works if w["title"].lower() == "cover"), works[0])
        tiles.append(tile(cover, link=filename, label=label + " →", captions=show,
                          scale=sizes.get(title.lower())))
        about = read_text(project / "about.txt")
        hide_cover = cover["title"].lower() == "cover"
        if hide_cover:
            cover["title"] = ""  # "cover" is an instruction, not a caption
        project_options = read_options(project)
        project_sizes = read_sizes(project)
        embed_html, used = embeds(project, works, project_sizes, project_options)
        rest = [tile(w, up="../", captions=not is_off(project_options, "captions"),
                     scale=project_sizes.get(w["title"].lower()))
                for w in works if w["thumb"] not in used and not (hide_cover and w is cover)]
        heading = "" if is_off(project_options, "heading") else "<h1>%s</h1>" % escape(label)
        body = '%s%s%s%s' % (
            heading,
            '<p class="about">%s</p>' % escape(about) if about else "",
            embed_html,
            gallery(rest, project_options.get("size")) if rest else "")
        page(settings, filename, name, body)
    works = works_in(folder) if folder else []
    tiles += [tile(w, captions=show, scale=sizes.get(w["title"].lower())) for w in works]
    page(settings, name + ".html", name, gallery(tiles, options.get("size")))
    return works


def video_embed(link):
    youtube = re.search(r"(?:youtu\.be/|[?&]v=|/embed/|/shorts/|/live/)([\w-]{11})", link)
    if youtube and "youtu" in link:
        return "https://www.youtube-nocookie.com/embed/" + youtube.group(1)
    vimeo = re.search(r"vimeo\.com/(?:video/)?(\d+)(?:/(\w+))?", link)
    if vimeo:
        private = "?h=" + vimeo.group(2) if vimeo.group(2) else ""
        return "https://player.vimeo.com/video/" + vimeo.group(1) + private
    return None


def embeds(folder, works, sizes, options):
    """Each line of embed.txt is 'link | title' or 'link | title | image name'.
    With an image name, the image becomes a clickable card. Without, the site is embedded."""
    blocks, used, cards = [], set(), []
    for line in read_text(folder / "embed.txt").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [part.strip() for part in line.split("|")]
        link = parts[0]
        title = parts[1] if len(parts) > 1 else ""
        cover_name = parts[2] if len(parts) > 2 else ""
        if not link.lower().startswith(("http://", "https://")):
            problems.append("%s/embed.txt: needs a full link starting with https://: %s" % (folder.name, line))
            continue
        cover = next((w for w in works if cover_name and w["title"].lower() == cover_name.lower()), None)
        if cover_name and not cover:
            problems.append("%s/embed.txt: no image named '%s'" % (folder.name, cover_name))
        if cover:
            used.add(cover["thumb"])
            card = tile(cover, up="../", link=link, label=(title + " ↗") if title else "",
                        scale=sizes.get(cover["title"].lower()))
            cards.append(card.replace("<a ", '<a target="_blank" rel="noopener" ', 1))
            continue
        source = video_embed(link) or link
        blocks.append(
            '<figure class="embed"><iframe src="%s" title="%s" loading="lazy" '
            'style="width:100%%;height:75vh;min-height:480px;border:0" allowfullscreen></iframe>'
            '<figcaption>%s <a href="%s" target="_blank" rel="noopener">open in a new tab ↗</a>'
            '</figcaption></figure>' % (escape(source), escape(title or "embedded website"),
                                       escape(title), escape(link)))
    if cards:
        scale = to_scale(options.get("size")) if options.get("size") else None
        style = ' style="--s:%s"' % scale if scale else ""
        blocks.append('<div class="gallery cards"%s>%s</div>' % (style, "".join(cards)))
    return "".join(blocks), used
    
    def videos(settings, tab):
        blocks = []
    for line in read_text(CONTENT / "videos.txt").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        link, _, title = line.partition("|")
        source = video_embed(link.strip())
        if not source:
            problems.append("content/videos.txt: not a YouTube or Vimeo link: " + line)
            continue
        title = escape(title.strip())
        blocks.append('<figure class="video"><iframe src="%s" title="%s" loading="lazy" '
                      'allow="fullscreen; picture-in-picture" allowfullscreen></iframe>'
                      '<figcaption>%s</figcaption></figure>' % (source, title or "video", title))
    page(settings, tab["key"] + ".html", tab["key"],
         "".join(blocks) or '<p class="empty">new work coming soon.</p>')


def contact_page(settings, tab):
    contact = ""
    folder = find_folder("contact")
    for work in works_in(folder)[:1] if folder else []:
        contact += '<img class="portrait" src="%s" alt="">' % work["full"]
    if settings["bio"]:
        contact += '<p class="about">%s</p>' % escape(settings["bio"])
    if settings["email"]:
        contact += '<p class="about"><a href="mailto:%s">%s</a></p>' % (
            escape(settings["email"]), escape(settings["email"]))
    page(settings, tab["key"] + ".html", tab["key"], contact)


def main():
    if not CONTENT.is_dir():
        sys.exit("There is no 'content' folder next to build.py. Re-upload it (see Part 1 of the guide).")
    shutil.rmtree(OUT, ignore_errors=True)
    (OUT / "img").mkdir(parents=True)
    (OUT / "projects").mkdir()
    for asset in ("style.css", "site.js"):
        shutil.copy(ROOT / "theme" / asset, OUT / asset)
    settings = read_settings()
    settings["tabs"] = read_tabs()

    for tab in settings["tabs"]:
        destinations[tab["label"].lower()] = tab["key"] + ".html"
        destinations[tab["folder"].lower()] = tab["key"] + ".html"
    latest = []
    contact_tab = None
    for tab in settings["tabs"]:
        kind = tab["folder"].lower()
        if kind == "videos":
            videos(settings, tab)
        elif kind == "contact":
            contact_tab = tab
        else:
            latest += section(settings, tab)

    featured = works_in(CONTENT / "home") or latest[:12]
    intro = '<p class="about">%s</p>' % escape(settings["intro"]) if settings["intro"] else ""
    home_options = read_options(CONTENT / "home")
    home_sizes = read_sizes(CONTENT / "home")
    home_links = read_links(CONTENT / "home")
    names = {w["title"].lower() for w in featured}
    for name in home_links:
        if name not in names:
            problems.append("home/links.txt: no home image named '%s'" % name)
    scatter = home_options.get("layout") == "scatter"
    seed = home_options.get("seed", "")
    home_tiles = []
    for w in featured:
        key = w["title"].lower()
        where = home_links.get(key)
        target = destination(where) if where else None
        scale = home_sizes.get(key)
        look = ""
        if scatter:
            random_scale, across, down = scatter_look(key + seed)
            scale = scale or random_scale
            look = "--dx:%.0f;--dy:%.0f;" % (across, down)
        if target:
            card = tile(w, link=target, label="", captions=False, scale=scale)
            if target.startswith("http"):
                card = card.replace("<a ", '<a target="_blank" rel="noopener" ', 1)
        else:
            card = tile(w, captions=False, scale=scale)
        home_tiles.append(card.replace('<figure style="', '<figure style="' + look, 1))
    page(settings, "index.html", "home", intro + gallery(
        home_tiles, home_options.get("size"), " scatter" if scatter else ""))
    if contact_tab:
        contact_page(settings, contact_tab)

    for problem in problems:
        # "::warning::" makes GitHub show this on the run's summary page
        print("::warning::Skipped " + problem)
    print("Website built.")


if __name__ == "__main__":
    main()
