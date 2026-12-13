#!/usr/bin/env python3
"""Build the XDJ-700 2.0 EVO user manual (A4 PDF) from manual.html + manual.css.

    $PY docs/manual/make_manual.py [--date DATE] [--out DIR] [--chrome PATH] [--dpi N] [--no-pages]

Needs Python 3 (stdlib) + Pillow and Google Chrome (headless print). Optional: pdftoppm (poppler) for the page PNGs.
All paths are relative to this file: ../screenshots holds the screenshots, the PDF goes to ../../out/manual/ by default
(out/ is not part of the repository; the PDF is attached to each release under the name PDF_NAME below).

What it does
  1. inlines manual.css and every screenshot (data URIs; data-crop / data-scale crop and enlarge with Pillow),
  2. numbers the h1 / h2 headings and writes the contents (#toc),
  3. prints once with placeholder page numbers, reads the page of every heading from the PDF's named destinations
     (Chrome writes one per link target), fills them in and prints again (repeats until the numbers are stable),
  4. writes the PDF and, when pdftoppm is found, one PNG per page plus an overview sheet in <out>/pages/.
"""
import argparse, base64, html, io, os, re, shutil, subprocess, sys, tempfile, zlib
from pathlib import Path
from PIL import Image

HERE = Path(__file__).resolve().parent
SHOTS = HERE.parent / "screenshots"
PDF_NAME = "XDJ-700_2.0_EVO_Firmware_User_Manual.pdf"   # = the release asset name the builder page links to
CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
]


# ---------------------------------------------------------------- images
def img_data_uri(src, crop=None, scale=1, mask=None):
    path = (HERE / src).resolve()
    im = Image.open(path).convert("RGB")
    for m in (mask or "").split(";"):
        # data-mask="x0,y0,x1,y1;...": leave a cut-off UI element out of a crop: the rectangle (screen pixels) is
        # filled with the background color found most often on the pixels just around it (derived image only)
        if not m.strip():
            continue
        x0, y0, x1, y1 = (int(v) for v in m.split(","))
        ring = [im.getpixel((x, y)) for x in range(max(0, x0 - 1), min(im.width, x1 + 1))
                for y in (y0 - 1, y1) if 0 <= y < im.height]
        ring += [im.getpixel((x, y)) for y in range(max(0, y0), min(im.height, y1))
                 for x in (x0 - 1, x1) if 0 <= x < im.width]
        bg = max(set(ring), key=ring.count) if ring else (0, 0, 0)
        im.paste(bg, (x0, y0, x1, y1))
    if crop:
        x0, y0, x1, y1 = (int(v) for v in crop.split(","))
        im = im.crop((x0, y0, x1, y1))
    if scale and scale != 1:
        im = im.resize((im.width * scale, im.height * scale), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def inline_images(doc):
    def one(m):
        tag = m.group(0)
        src = re.search(r'\bsrc="([^"]+)"', tag).group(1)
        if src.startswith("data:"):
            return tag
        crop = re.search(r'\bdata-crop="([^"]+)"', tag)
        scale = re.search(r'\bdata-scale="(\d+)"', tag)
        mask = re.search(r'\bdata-mask="([^"]+)"', tag)
        uri = img_data_uri(src, crop.group(1) if crop else None, int(scale.group(1)) if scale else 1,
                           mask.group(1) if mask else None)
        tag = tag.replace('src="%s"' % src, 'src="%s"' % uri)
        if 'alt="' not in tag:
            tag = tag.replace("<img ", '<img alt="%s" ' % html.escape(Path(src).stem.replace("_", " ")), 1)
        return tag
    return re.sub(r"<img\b[^>]*>", one, doc)


def inline_css(doc):
    def one(m):
        css = (HERE / m.group(1)).read_text(encoding="utf-8")
        return "<style>\n" + css + "\n</style>"
    return re.sub(r'<link rel="stylesheet" href="([^"]+)">', one, doc)


# ---------------------------------------------------------------- headings + contents
HEAD_RE = re.compile(r"<(h[12])\b([^>]*)>(.*?)</\1>", re.S)


def number_headings(doc):
    """Add ids + numbers to h1 / h2. Returns (doc, entries[(level, id, number, text)])."""
    entries, n1, n2, used = [], 0, 0, set()

    def one(m):
        nonlocal n1, n2
        tag, attrs, inner = m.group(1), m.group(2), m.group(3)
        if 'class="title"' in attrs:
            return m.group(0)
        idm = re.search(r'\bid="([^"]+)"', attrs)
        text = re.sub(r"<[^>]+>", "", inner).strip()
        hid = idm.group(1) if idm else None
        if not hid:
            hid = re.sub(r"[^a-z0-9]+", "-", html.unescape(text).lower()).strip("-")[:40] or "s"
            base, k = hid, 2
            while hid in used:
                hid, k = "%s-%d" % (base, k), k + 1
            attrs += ' id="%s"' % hid
        used.add(hid)
        nonum, notoc = "data-nonum" in attrs, "data-notoc" in attrs
        num = ""
        if not nonum:
            if tag == "h1":
                n1, n2 = n1 + 1, 0
                num = str(n1)
            elif n1:
                n2 += 1
                num = "%d.%d" % (n1, n2)
        if tag == "h1" and nonum:
            n2 = 0
        if not notoc and not (tag == "h2" and not num):
            entries.append((1 if tag == "h1" else 2, hid, num, text))
        label = ('<span class="num">%s</span>' % num if num else "") + inner
        return "<%s%s>%s</%s>" % (tag, attrs, label, tag)

    return HEAD_RE.sub(one, doc), entries


def toc_html(entries, pages):
    out = []
    for lvl, hid, num, text in entries:
        pg = pages.get(hid, "00")
        if lvl == 1:   # one group per chapter (kept together in the two-column contents)
            out.append(("</div>" if out else "") + '<div class="grp">')
        out.append('<a class="t%d" href="#%s"><span class="n">%s</span><span class="tx">%s</span>'
                   '<span class="dots"></span><span class="pg">%s</span></a>' % (lvl, hid, num, text, pg))
    return '<nav id="toc">\n' + "\n".join(out) + ("</div>" if out else "") + "\n</nav>"


# ---------------------------------------------------------------- PDF reading (stdlib)
def pdf_objects(data):
    """{objnum: dictionary text} for the PDF's plain objects (Chrome / Skia writes no object streams)."""
    objs = {}
    for m in re.finditer(rb"(\d+) 0 obj\b", data):
        start = m.end()
        end = data.find(b"endobj", start)
        body = data[start:end if end >= 0 else None]
        s = body.find(b"stream")
        if s >= 0:
            body = body[:s]
        objs[int(m.group(1))] = body.decode("latin-1")
    return objs


def pdf_page_order(objs):
    root = None
    for body in objs.values():
        if re.search(r"/Type\s*/Catalog\b", body):
            root = int(re.search(r"/Pages\s+(\d+)\s+0\s+R", body).group(1))
            break
    order = []

    def walk(n):
        body = objs[n]
        if re.search(r"/Type\s*/Pages\b", body):
            kids = re.search(r"/Kids\s*\[([^\]]*)\]", body).group(1)
            for k in re.findall(r"(\d+)\s+0\s+R", kids):
                walk(int(k))
        else:
            order.append(n)
    walk(root)
    return order


def pdf_dest_pages(pdf_path):
    data = Path(pdf_path).read_bytes()
    objs = pdf_objects(data)
    order = pdf_page_order(objs)
    index = {n: i + 1 for i, n in enumerate(order)}
    dests = {}
    for body in objs.values():
        m = re.search(r"/Dests\s+(\d+)\s+0\s+R", body)
        if m:
            d = objs[int(m.group(1))]
            for name, page in re.findall(r"/([^\s/\[\]<>()]+)\s*\[\s*(\d+)\s+0\s+R\s*/XYZ", d):
                dests[re.sub(r"#([0-9A-Fa-f]{2})", lambda x: chr(int(x.group(1), 16)), name)] = index.get(int(page))
            break
    return dests, len(order)


# ---------------------------------------------------------------- Chrome
def find_chrome(arg):
    for c in ([arg] if arg else []) + CHROME_CANDIDATES:
        p = shutil.which(c) if not os.path.isabs(c) else (c if os.path.exists(c) else None)
        if p:
            return p
    sys.exit("make_manual: Google Chrome not found (use --chrome PATH)")


def print_pdf(chrome, html_path, pdf_path, profile):
    cmd = [chrome, "--headless", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
           "--user-data-dir=" + profile, "--no-pdf-header-footer", "--run-all-compositor-stages-before-draw",
           "--print-to-pdf=" + str(pdf_path), Path(html_path).resolve().as_uri()]
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if r.returncode != 0 or not Path(pdf_path).exists():
        sys.exit("make_manual: Chrome failed:\n" + r.stderr[-2000:])


# ---------------------------------------------------------------- page PNGs
def render_pages(pdf, outdir, dpi):
    tool = shutil.which("pdftoppm") or next((p for p in ("/opt/homebrew/bin/pdftoppm", "/usr/local/bin/pdftoppm")
                                              if os.path.exists(p)), None)
    outdir.mkdir(parents=True, exist_ok=True)
    if not tool:
        print("make_manual: pdftoppm not found, no page PNGs (install poppler)")
        return []
    subprocess.run([tool, "-r", str(dpi), "-png", str(pdf), str(outdir / "page")], check=True)
    pages = sorted(outdir.glob("page-*.png"))
    n = pdf_dest_pages(pdf)[1]
    want = len(str(n))   # pdftoppm pads the page number to the page count's digits
    stale = [p for p in pages if len(p.stem.split("-")[-1]) != want or int(p.stem.split("-")[-1]) > n]
    pages = [p for p in pages if p not in stale]
    if stale:
        print("make_manual: note: %d older page PNGs with another numbering left in %s" % (len(stale), outdir))
    if pages:   # overview sheet: every page small, 6 per row
        ims = [Image.open(p).convert("RGB") for p in pages]
        w = 220
        h = int(ims[0].height * w / ims[0].width)
        cols = 6
        rows = (len(ims) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * (w + 10) + 10, rows * (h + 10) + 10), (200, 202, 206))
        for i, im in enumerate(ims):
            sheet.paste(im.resize((w, h), Image.LANCZOS), (10 + (i % cols) * (w + 10), 10 + (i // cols) * (h + 10)))
        sheet.save(outdir / "overview.png", optimize=True)
    return pages


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--date", default="DATE", help="release date shown on the cover (default: the placeholder DATE)")
    ap.add_argument("--out", default=str(HERE.parent.parent / "out" / "manual"), help="output folder (default: ../../out/manual)")
    ap.add_argument("--chrome", default=None)
    ap.add_argument("--dpi", type=int, default=72, help="resolution of the page PNGs")
    ap.add_argument("--no-pages", action="store_true", help="skip the page PNGs")
    a = ap.parse_args()

    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    build = out / "build"
    build.mkdir(exist_ok=True)
    chrome = find_chrome(a.chrome)

    doc = (HERE / "manual.html").read_text(encoding="utf-8")
    doc = doc.replace("{{DATE}}", html.escape(a.date))
    doc = inline_css(doc)
    doc = inline_images(doc)
    doc, entries = number_headings(doc)

    pdf = out / PDF_NAME
    tmp_pdf = build / "pass.pdf"
    built = build / "manual.built.html"
    pages, npages = {}, 0
    with tempfile.TemporaryDirectory() as profile:
        for attempt in range(4):
            page_doc = re.sub(r'<nav id="toc">.*?</nav>', lambda m: toc_html(entries, pages), doc, flags=re.S)
            built.write_text(page_doc, encoding="utf-8")
            print_pdf(chrome, built, tmp_pdf, profile)
            found, npages = pdf_dest_pages(tmp_pdf)
            missing = [e[1] for e in entries if e[1] not in found]
            if missing:
                sys.exit("make_manual: no PDF destination for %s" % ", ".join(missing))
            new = {e[1]: str(found[e[1]]) for e in entries}
            if new == pages:
                break
            pages = new
        else:
            sys.exit("make_manual: page numbers did not settle")
    shutil.move(str(tmp_pdf), str(pdf))

    print("PDF: %s (%d pages)" % (pdf, npages))
    for lvl, hid, num, text in entries:
        if lvl == 1:
            print("  p.%-3s %s %s" % (pages[hid], num, html.unescape(text)))
    if not a.no_pages:
        pngs = render_pages(pdf, out / "pages", a.dpi)
        if pngs:
            print("page PNGs: %s (%d + overview.png)" % (out / "pages", len(pngs)))


if __name__ == "__main__":
    main()
