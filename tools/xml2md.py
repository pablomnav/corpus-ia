"""Convierte la vista XML de una pestaña de Claude Docs en el Markdown que espera builder.py.

Uso: python3 xml2md.py <resultado_de_read.json|xml> > salida.md
"""
import json, sys, xml.dom.minidom


def load(path):
    raw = open(path, encoding="utf-8").read()
    if raw.lstrip().startswith("["):
        d = json.loads(raw)
        for part in d:
            t = part.get("text", "")
            if '"xml"' in t:
                return json.JSONDecoder().raw_decode(t)[0]["data"]["xml"]
    return raw


def inline(n):
    out = []
    for c in n.childNodes:
        if c.nodeType == c.TEXT_NODE:
            out.append(c.nodeValue)
        elif c.nodeType != 1:
            continue
        elif c.tagName == "text":
            out.append(inline(c))
        elif c.tagName == "bold":
            s = inline(c)
            out.append("**" + s.strip() + "**" + (" " if s.endswith(" ") else ""))
        elif c.tagName == "italic":
            s = inline(c)
            out.append("*" + s.strip() + "*" + (" " if s.endswith(" ") else ""))
        elif c.tagName == "link":
            out.append("[" + inline(c) + "](" + c.getAttribute("href") + ")")
        elif c.tagName == "mention":
            out.append(c.getAttribute("label"))
        elif c.tagName == "comment":
            continue
        elif c.tagName in ("break", "br"):
            out.append("<br>")
        else:
            out.append(inline(c))
    return "".join(out)


def cell_text(cell):
    ps = [inline(p).strip() for p in cell.childNodes if p.nodeType == 1 and p.tagName == "paragraph"]
    return "<br>".join(x for x in ps if x).replace("|", "\\|")


def block(n, indent=0):
    if n.tagName == "paragraph":
        t = inline(n).strip()
        h = n.getAttribute("heading")
        return ("#" * int(h) + " " + t) if h else t
    if n.tagName == "list":
        lines, k = [], 0
        for li in n.childNodes:
            if li.nodeType != 1 or li.tagName != "listItem":
                continue
            k += 1
            mark = (str(k) + ".") if n.getAttribute("kind") == "ordered" else "-"
            first = True
            for c in li.childNodes:
                if c.nodeType != 1:
                    continue
                if c.tagName == "paragraph" and first:
                    lines.append(" " * indent + mark + " " + inline(c).strip())
                    first = False
                elif c.tagName == "list":
                    lines.append(block(c, indent + 3))
                elif c.tagName == "paragraph":
                    lines.append(" " * (indent + 3) + inline(c).strip())
        return "\n".join(lines)
    if n.tagName == "table":
        rows = [r for r in n.childNodes if r.nodeType == 1 and r.tagName == "row"]
        out = []
        for i, r in enumerate(rows):
            cells = [c for c in r.childNodes if c.nodeType == 1 and c.tagName == "cell"]
            out.append("| " + " | ".join(cell_text(c) for c in cells) + " |")
            if i == 0:
                out.append("| " + " | ".join("---" for _ in cells) + " |")
        return "\n".join(out)
    return inline(n).strip()


def convert(x):
    dom = xml.dom.minidom.parseString(x)
    parts = [block(c) for c in dom.documentElement.childNodes if c.nodeType == 1]
    return "\n\n".join(p for p in parts if p) + "\n"


if __name__ == "__main__":
    sys.stdout.write(convert(load(sys.argv[1])))
