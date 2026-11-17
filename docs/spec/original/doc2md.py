"""Convert a Claude Docs prose XML read to Markdown (one-off helper)."""
import json, sys
import xml.etree.ElementTree as ET

def inline(el):
    out = []
    if el.text and el.tag in ("text",):
        pass
    for ch in el:
        if ch.tag == "text":
            out.append(run(ch))
        elif ch.tag == "date":
            out.append(ch.get("value"))
        elif ch.tag == "mention":
            out.append("@" + (ch.get("name") or ch.get("label") or "someone"))
        else:
            out.append(run(ch))
    return "".join(out)

def run(el):
    s = (el.text or "") + "".join(run(c) + (c.tail or "") for c in el)
    if el.tag == "bold": return f"**{s}**"
    if el.tag == "italic": return f"*{s}*"
    if el.tag == "code": return f"`{s}`"
    if el.tag == "link": return f"[{s}]({el.get('href')})"
    return s

def block(el, depth=0):
    t = el.tag
    if t == "paragraph":
        txt = inline(el)
        lvl = el.get("heading")
        return ("#" * int(lvl) + " " + txt) if lvl else txt
    if t == "codeBlock":
        code = "".join(c.text or "" for c in el.iter("text"))
        return f"```{el.get('language') or ''}\n{code}\n```"
    if t == "embed":
        return f"> **[Figure: {el.get('caption')}]** Interactive diagram in the web doc ({el.get('ref')}); not copied."
    if t == "list":
        kind = el.get("kind")
        lines = []
        for i, item in enumerate(el.findall("listItem"), 1):
            mark = {"ordered": f"{i}.", "check": "- [x]" if item.get("checked") == "true" else "- [ ]"}.get(kind, "-")
            parts = [block(c, depth + 1) for c in item]
            first, rest = parts[0], parts[1:]
            lines.append("    " * depth + f"{mark} {first}")
            for r in rest:
                lines.append("\n".join("    " * (depth + 1) + l if l else l for l in r.split("\n")) if not r.lstrip().startswith(("-", "1.")) else r)
        return "\n".join(lines)
    if t == "table":
        rows = []
        for row in el.findall("row"):
            cells = [" <br> ".join(block(p).replace("|", "\\|") for p in cell) for cell in row.findall("cell")]
            rows.append("| " + " | ".join(cells) + " |")
        rows.insert(1, "|" + " --- |" * len(el.find("row").findall("cell")))
        return "\n".join(rows)
    raise ValueError(t)

d = json.load(open(sys.argv[1]))
root = ET.fromstring(d["data"]["xml"])
print("\n\n".join(block(b) for b in root) + "\n")
