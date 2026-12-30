#!/usr/bin/env python3
"""Constructor del Lector del corpus IA.

Convierte las exportaciones Markdown de las pestañas del doc "Corpus IA y GenAI"
en los datos de la página (bloque <script id="corpus">) y deja el resto de la
página intacto. La página publicada es su propia plantilla.

Uso habitual (sesión programada):
  1. Exportar cada pestaña del doc con la herramienta de Claude Docs `export`
     (format "markdown"). Los resultados quedan en el registro de la sesión.
  2. python3 -I builder.py --js corpus.js
     (lee las exportaciones del registro de la sesión en ~/.claude/projects)
  3. Publicar corpus.js y los ficheros nuevos de newsletters/ como ficheros del
     artefacto, sin tocar index.html.

Opciones: --md DIR usa ficheros .md de una carpeta en lugar del registro.
          --embed-self vuelve a copiar este script dentro de la página.
"""
import argparse, base64, datetime, glob, html, json, os, re, sys

try:
    import markdown
    from markdown.extensions.toc import slugify_unicode
except ImportError:  # pragma: no cover
    sys.exit("Falta el paquete 'markdown' de Python (pip install markdown).")

CLOSE = "<" + "/script>"
# "Panel" y "Fuentes y filtro" son pestañas internas: no salen en la web.
REF_TABS = ["Panel", "Glosario", "Tesis y mercado", "Newsletters", "Fuentes y filtro", "Sobre este libro"]

# Etiquetas antiguas de referencias cruzadas -> título actual del capítulo.
STALE = [
    ("3. LLM por dentro", "2. Cómo funcionan los modelos"),
    ("LLM por dentro", "2. Cómo funcionan los modelos"),
    ("2. Las nueve capas", "6. Anatomía de la cadena de valor"),
    ("7. Capas y valor", "7. Dónde se concentra el valor"),
    ("8. Transversales", "13. Datos, seguridad y gobierno"),
    ("6. Chips y hardware", "8. Economía del cómputo"),
    ("4. Tipos de modelos", "3. Tipos de modelos y multimodalidad"),
    ("5. Agentes", "5. Del modelo al sistema"),
    ("(ver Agentes)", "(ver 5. Del modelo al sistema)"),
    ("en Agentes;", "en 5. Del modelo al sistema;"),
    ("El resto de esta pestaña", "El resto de este capítulo"),
    ("Esta pestaña las ordena", "Este capítulo las ordena"),
    ("número de la pestaña Estructura", "número de capa del capítulo 6"),
    ("la subpestaña Capas y valor", "el capítulo Capas y valor"),
    ("se mantienen en pestañas separadas", "se mantienen en capítulos separados"),
    ("Esta pestaña explica", "Este capítulo explica"),
    ("\\~", "~"),
]
STALE_RE = [
    (re.compile(r"(?<!\. )Capas y valor"), "7. Dónde se concentra el valor"),
    (re.compile(r"(?<!\. )Chips y hardware"), "8. Economía del cómputo"),
    (re.compile(r"(?<!\d\. )Tipos de modelos(?! y multimodalidad)"), "3. Tipos de modelos y multimodalidad"),
]


def walk(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from walk(v)


def from_transcripts(root):
    pat = re.compile(r'"name":"((?:[^"\\]|\\.)*)","mime":"text/markdown","format":"markdown".*?"bytes_b64":"([A-Za-z0-9+/=]+)"')
    files = sorted(glob.glob(os.path.join(root, "**", "*.jsonl"), recursive=True), key=os.path.getmtime)
    out = {}
    for f in files:
        with open(f, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if "bytes_b64" not in line:
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                for s in walk(rec):
                    if '"bytes_b64"' not in s:
                        continue
                    for m in pat.finditer(s):
                        name = json.loads('"' + m.group(1) + '"')
                        out[name[:-3] if name.endswith(".md") else name] = base64.b64decode(m.group(2)).decode("utf-8")
    return out


def from_dir(d):
    out = {}
    for p in glob.glob(os.path.join(d, "*.md")):
        out[os.path.basename(p)[:-3]] = open(p, encoding="utf-8").read()
    return out


def cells(line):
    line = line.strip()
    if not (line.startswith("|") and line.endswith("|")):
        return None
    parts = re.split(r"(?<!\\)\|", line[1:-1])
    return [p.strip().replace("\\|", "|") for p in parts]


def tables(md):
    """Devuelve [(encabezado_previo, cabecera, filas)] de las tablas Markdown."""
    res, lines, heading = [], md.split("\n"), ""
    i = 0
    while i < len(lines):
        l = lines[i]
        if l.startswith("#"):
            heading = l.lstrip("#").strip()
        c = cells(l)
        if c and i + 1 < len(lines) and re.match(r"^\|\s*:?-{3}", lines[i + 1].strip()):
            head, rows, i = c, [], i + 2
            while i < len(lines) and cells(lines[i]):
                rows.append(cells(lines[i]))
                i += 1
            res.append((heading, head, rows))
            continue
        i += 1
    return res


def inline(md_text):
    h = markdown.markdown(md_text)
    return re.sub(r"^<p>|</p>$", "", h.strip())


def plain(md_text):
    t = re.sub(r"\[([^\]]+)\]\((?:<[^>]+>|[^)]+)\)", r"\1", md_text)
    t = re.sub(r"[*_`#>|]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def fix_refs(md):
    # Claude Docs exporta las sublistas con 2-3 espacios; Python-Markdown necesita 4.
    md = re.sub(r"(?m)^ {2,3}(?=[-*+] |\d+\. )", "    ", md)
    for a, b in STALE:
        md = md.replace(a, b)
    for rx, b in STALE_RE:
        md = rx.sub(b, md)
    return md


def render(md):
    md = re.sub(r"&#91;embedded content(?::[^\n\]]*)?\\\]", '\n\n<div class="visual" data-visual="capas"></div>\n\n', md)
    md = re.sub(r"^[*_]*Diagram: Nueve capas[^\n]*\n(?:\s*\n)?(?:9 · Usuarios[^\n]*\n(?:[^\n]+\n)*)?", '\n<div class="visual" data-visual="capas"></div>\n\n', md, flags=re.M)
    md = re.sub(r"<script.*?" + CLOSE, "", md, flags=re.S | re.I)
    conv = markdown.Markdown(extensions=["tables", "sane_lists", "toc", "fenced_code"],
                             extension_configs={"toc": {"slugify": slugify_unicode}})
    out = conv.convert(md)
    toc = [{"id": t["id"], "name": html.unescape(t["name"])} for t in conv.toc_tokens]
    return out, toc


def split_h1(md):
    m = re.match(r"\s*#\s+(.+)\n", md)
    if not m:
        return "", md
    return m.group(1).strip(), md[m.end():]


def search_blocks(md):
    blocks, head = [], ""
    for para in re.split(r"\n\s*\n", md):
        p = para.strip()
        if not p:
            continue
        if p.startswith("#"):
            head = p.lstrip("#").strip()
            continue
        txt = plain(p)
        if txt:
            blocks.append([head, txt[:1200]])
    return blocks


ANNEX_RE = re.compile(r"(?ms)^## (Anexo ([A-Z])\. [^\n]+)\n(.*?)(?=^## |\Z)")
# Ficha «Dato a fecha de…»: desde su título hasta el siguiente. La web la muestra plegada.
FICHA_RE = re.compile(r"(?ms)^#### Dato a fecha[^\n]*\n.*?(?=^#{1,4} |\Z)")


def reading_words(md):
    return len(plain(FICHA_RE.sub("", md)).split())


def build(mds, today):
    hub = mds.get("Estructura", "")
    data = {"generated": today, "chapters": [], "annexes": [], "parts": [], "ref": {}, "home": {}}
    seen = set()
    part = ""
    for _, head, rows in tables(hub):
        if not head or head[0].lower() != "parte":
            continue
        for r in rows:
            r += [""] * (4 - len(r))
            if r[0]:
                part = r[0]
            title, num = r[2], r[1]
            if title not in mds:
                continue
            seen.add(title)
            if part not in data["parts"]:
                data["parts"].append(part)
            h1, body = split_h1(fix_refs(mds[title]))
            for title_a, letter, md_a in ANNEX_RE.findall(body):
                md_a = re.sub(r"(?m)^### ", "## ", md_a)
                html_a, toc_a = render(md_a)
                data["annexes"].append({
                    "num": letter, "slug": "anexo-" + letter.lower(), "parent": "cap-" + num.lower(),
                    "title": title_a.strip(), "h1": title_a.strip(), "question": "", "html": html_a,
                    "toc": toc_a, "words": reading_words(md_a), "search": search_blocks(md_a)})
            body = ANNEX_RE.sub("", body)
            body_html, toc = render(body)
            data["chapters"].append({
                "num": num, "slug": "cap-" + num.lower(), "title": title, "h1": h1 or title,
                "part": part, "question": r[3], "html": body_html, "toc": toc,
                "words": reading_words(body), "search": search_blocks(body)})
    for name in sorted(mds):
        if name in seen or name in REF_TABS or name == "Estructura" or NL_RE.match(name):
            continue
        m = re.match(r"^(\d+b?)\. ", name)
        if not m:
            continue
        h1, body = split_h1(fix_refs(mds[name]))
        body_html, toc = render(body)
        if "Otros" not in data["parts"]:
            data["parts"].append("Otros")
        data["chapters"].append({"num": m.group(1), "slug": "cap-" + m.group(1).lower(), "title": name,
                                 "h1": h1 or name, "part": "Otros", "question": "", "html": body_html,
                                 "toc": toc, "words": len(plain(body).split()), "search": search_blocks(body)})

    # Portada a partir del hub
    h1, body = split_h1(hub)
    paras = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    intro = []
    for p in paras:
        if p.startswith("#"):
            break
        intro.append(inline(p))
    data["home"]["intro"] = "\n\n".join(intro)
    ideas = re.search(r"## (?:Tres|Cuatro|Cinco|Seis|Siete) ideas[^\n]*\n\n((?:\d+\..*\n?)+)", hub)
    data["home"]["ideas"] = [inline(re.sub(r"^\d+\.\s*", "", l)) for l in ideas.group(1).strip().split("\n")] if ideas else []
    routes = re.search(r"## Rutas de lectura\n\n((?:- .*\n?)+)", hub)
    data["home"]["routes"] = [inline(l[2:]) for l in routes.group(1).strip().split("\n")] if routes else []
    # Test de portada: pregunta, opciones (la buena lleva «(correcta)»), explicación y capítulos
    test = []
    sec = re.search(r"(?ms)^## Test de portada\n(.*?)(?=^## |\Z)", hub)
    for part, q, rest in re.findall(r"(?ms)^### Parte ([IV]+)\. ([^\n]+)\n(.*?)(?=^### |\Z)", sec.group(1) if sec else ""):
        opts = [o.strip() for o in re.findall(r"(?m)^[-*] +(.+)$", rest)]
        ok = [i for i, o in enumerate(opts) if o.endswith("(correcta)")]
        why = re.search(r"(?ms)^Por qué: (.*?) Capítulos: ([\d, ]+)\.", rest)
        if len(ok) != 1 or not why:
            raise SystemExit("Test de portada mal formado en: " + q)
        opts[ok[0]] = opts[ok[0]][:-len("(correcta)")].strip()
        why_text = why.group(1).strip()
        test.append({"part": part, "q": plain(q).strip(), "options": [plain(o).strip() for o in opts], "ok": ok[0],
                     "why": why_text[:1].upper() + why_text[1:], "ch": [n.strip() for n in why.group(2).split(",")]})
    data["home"]["test"] = test
    rev = re.search(r"Última revisión: ([^.]+)\. Próxima revisión: ([^.]+)\.", hub)
    data["home"]["review"] = {"last": rev.group(1), "next": rev.group(2)} if rev else {}

    # Cuadro de mando (capítulo 19)
    kpis = []
    for name, md in mds.items():
        for _, head, rows in tables(md):
            if head and head[0] == "Indicador" and ("Lectura actual en el corpus" in head or "Última lectura" in head):
                for r in rows:
                    r += [""] * (5 - len(r))
                    kpis.append({"name": r[0], "value": inline(r[1]), "source": inline(r[2]), "freq": r[3], "chap": r[4]})
    data["home"]["kpis"] = kpis

    # Nueve capas (capítulo 6) y veredicto por capa (capítulo 7)
    layers, verdicts = {}, {}
    for name, md in mds.items():
        for _, head, rows in tables(md):
            if len(head) > 2 and head[0] == "Capa" and head[1] == "Qué es":
                for r in rows:
                    m = re.match(r"(\d)\s*·\s*(.+)", r[0])
                    if m:
                        layers[int(m.group(1))] = {"n": int(m.group(1)), "name": m.group(2).strip(),
                                                   "what": inline(r[1]), "who": inline(r[2])}
            if len(head) > 2 and head[0] == "Capa" and "Veredicto hoy" in head:
                for r in rows:
                    m = re.match(r"(\d)\s+(.+)", r[0])
                    if m:
                        verdicts[int(m.group(1))] = {"verdict": plain(r[1]), "why": plain(r[2])}
    for k, v in verdicts.items():
        layers.setdefault(k, {"n": k, "name": "", "what": "", "who": ""}).update(v)
    data["home"]["layers"] = [layers[k] for k in sorted(layers)]

    # Referencias
    g = mds.get("Glosario", "")
    gh1, gbody = split_h1(g)
    gintro = re.split(r"\n\s*\n", gbody.strip())[0] if gbody.strip() else ""
    terms = []
    for block, head, rows in tables(g):
        for r in rows:
            r += [""] * (5 - len(r))
            terms.append({"block": block, "term": r[0], "def": inline(r[1]), "why": inline(r[2]),
                          "layer": r[3], "link": inline(r[4])})
    data["ref"]["glosario"] = {"title": "Glosario", "intro": inline(gintro), "terms": terms}

    t = mds.get("Tesis y mercado", "")
    th1, tbody = split_h1(t)
    theses = []
    for _, head, rows in tables(t):
        for r in rows:
            r += [""] * (5 - len(r))
            theses.append({"date": r[0], "who": inline(r[1]), "thesis": inline(r[2]), "impl": inline(r[3]), "src": inline(r[4])})
    tparas = [p for p in re.split(r"\n\s*\n", tbody.strip()) if p and not p.startswith("|")]
    data["ref"]["tesis"] = {"title": "Tesis y mercado", "intro": inline(tparas[0]) if tparas else "",
                            "note": inline(tparas[-1]) if len(tparas) > 1 else "", "items": theses}

    n = mds.get("Newsletters", "")
    news = []
    for _, head, rows in tables(n):
        for r in rows:
            r += [""] * (3 - len(r))
            code = re.search(r"(\d{4}-W\d{2})", r[1])
            doc = re.search(r"\]\((?:<)?(https?://[^)>\s]+)", r[1])
            news.append({"date": r[0], "title": inline(r[1]), "gist": inline(r[2]),
                         "code": code.group(1) if code else "", "doc": doc.group(1) if doc else "",
                         "label": re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", r[1])})
    data["ref"]["newsletters"] = {"title": "Newsletters", "items": news}

    h1x, bx = split_h1(mds["Sobre este libro"])
    hx, tocx = render(bx)
    data["ref"]["sobre"] = {"title": "Sobre este libro", "h1": h1x or "Sobre este libro", "html": hx,
                            "toc": tocx, "search": search_blocks(bx)}
    data["ref"]["glosario"]["search"] = [[x["block"], plain(x["term"] + ": " + re.sub("<[^>]+>", "", x["def"]))] for x in terms]
    return data


def text_of(chapter):
    t = chapter["title"] + " " + re.sub(r"<[^>]+>", "", chapter["html"])
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def read_corpus(path):
    raw = open(path, encoding="utf-8").read().strip().rstrip(";")
    return json.loads(raw[len("window.CORPUS="):].replace("<\\/", "</"))


def stamp_chapters(data, prev, today):
    """La fecha de cada capítulo solo cambia si cambia su texto."""
    old = {c["slug"]: c for c in prev.get("chapters", []) + prev.get("annexes", [])}
    for c in data["chapters"] + data["annexes"]:
        o = old.get(c["slug"])
        same = o is not None and o.get("updated") and text_of(o) == text_of(c)
        c["updated"] = o["updated"] if same else today


NL_RE = re.compile(r"^Newsletter IA\s*·\s*(\d{4}-W\d{2})")


def build_newsletters(mds):
    out = {}
    for name, md in mds.items():
        m = NL_RE.match(name)
        if not m:
            continue
        h1, body = split_h1(md.replace("\\~", "~"))
        body = re.sub(r"^\s*[A-Z][a-z]{2} \d{1,2}, \d{4} · @\S+\s*\n", "", body)
        # La mención del autor junto a la fecha nunca se publica.
        body = re.sub(r"\A(\s*[^\n]{0,40}?)[ \t]*·[ \t]*@[^\n]*", r"\1", body)
        html_, toc = render(body)
        out[m.group(1)] = {"code": m.group(1), "title": h1 or name, "html": html_, "toc": toc,
                           "search": search_blocks(body)}
    return out


def inject(page, data, self_src=None):
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    page, n = re.subn(r'(<script id="corpus" type="application/json">).*?(' + CLOSE + ")",
                      lambda m: m.group(1) + blob + m.group(2), page, count=1, flags=re.S)
    if n != 1:
        sys.exit("No se encontró el bloque <script id=\"corpus\"> en la plantilla.")
    if self_src is not None:
        safe = self_src.replace(CLOSE, "<\\/script>")
        page = re.sub(r'(<script id="builder-src" type="text/plain">).*?(' + CLOSE + ")",
                      lambda m: m.group(1) + "\n" + safe + "\n" + m.group(2), page, count=1, flags=re.S)
    return page


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--template")
    ap.add_argument("--out")
    ap.add_argument("--js", help="escribe los datos como corpus.js (modo habitual)")
    ap.add_argument("--nl-dir", default="newsletters", help="carpeta para los ficheros de cada newsletter")
    ap.add_argument("--md")
    ap.add_argument("--prev", help="corpus.js publicado, para conservar la fecha de cada capítulo (por defecto, --js)")
    ap.add_argument("--sin-previo", action="store_true", help="fecha todos los capítulos hoy (solo la primera vez)")
    ap.add_argument("--transcripts", default=os.path.expanduser("~/.claude/projects"))
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    ap.add_argument("--embed-self", action="store_true")
    a = ap.parse_args()
    mds = from_dir(a.md) if a.md else from_transcripts(a.transcripts)
    mds = {k: fix_refs(v) for k, v in mds.items()}
    need = ["Estructura", "Glosario", "Sobre este libro"]
    miss = [x for x in need if x not in mds]
    if miss:
        sys.exit("Faltan exportaciones: " + ", ".join(miss))
    data = build(mds, a.date)
    prev = a.prev or a.js
    if prev and os.path.exists(prev):
        stamp_chapters(data, read_corpus(prev), a.date)
    elif a.sin_previo or a.template:
        stamp_chapters(data, {}, a.date)
    else:
        sys.exit("Falta el corpus.js publicado (--prev): sin él se perdería la fecha de cada capítulo.")
    nls = build_newsletters(mds)
    if nls:
        os.makedirs(a.nl_dir, exist_ok=True)
        for code, nl in nls.items():
            blob = json.dumps(nl, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
            with open(os.path.join(a.nl_dir, code + ".js"), "w", encoding="utf-8") as fh:
                fh.write("window.NL=window.NL||{};window.NL[" + json.dumps(code) + "]=" + blob + ";\n")
        print("Newsletters generadas: " + ", ".join(os.path.join(a.nl_dir, c + ".js") for c in sorted(nls)))
    if a.js:
        blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        open(a.js, "w", encoding="utf-8").write("window.CORPUS=" + blob + ";\n")
    if not a.template:
        print("OK: %d capítulos, %d términos, %d newsletters, %d pestañas leídas" % (
            len(data["chapters"]), len(data["ref"]["glosario"]["terms"]), len(data["ref"]["newsletters"]["items"]), len(mds)))
        return
    page = open(a.template, encoding="utf-8").read()
    src = open(os.path.abspath(__file__), encoding="utf-8").read() if a.embed_self else None
    open(a.out, "w", encoding="utf-8").write(inject(page, data, src))
    print("OK: %d capítulos, %d términos, %d newsletters, %d pestañas leídas" % (
        len(data["chapters"]), len(data["ref"]["glosario"]["terms"]), len(data["ref"]["newsletters"]["items"]), len(mds)))


if __name__ == "__main__":
    main()
