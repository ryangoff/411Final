from __future__ import annotations

import html


def _e(x):
    return html.escape("NULL" if x is None else str(x))


def card(s: dict, title: str, max_rows: int = 6) -> str:
    out = [f'<section class="card"><h2>{_e(title)}</h2><h3>Entities</h3><ul>']
    for en, e in s["entities"].items():
        tags = (" <i>(weak)</i>" if e["weak"] else "") + (" <i>(associative)</i>" if e["associative"] else "")
        cols = []
        for c, a in e["attributes"].items():
            t = f"{_e(c)}: {a['type']}"
            if c in e["primary_key"]:
                t = f"<u>{t}</u>"
            flags = [f for f, on in (("NOT NULL", not a.get("nullable", True)), ("UNIQUE", a.get("unique"))) if on]
            cols.append(t + (f" <small>[{', '.join(flags)}]</small>" if flags else ""))
        out.append(f"<li><b>{_e(en)}</b>{tags}: " + ", ".join(cols) + "</li>")
    out.append("</ul><h3>Relationships</h3><ul>")
    for r in s["relationships"]:
        fk = r["fk"]
        out.append(
            f"<li><b>{_e(r['name'])}</b>: {_e(r['parent'])} (1, {r['parent_participation']}) &rarr; "
            f"{_e(r['child'])} ({'1' if r['cardinality'] == '1:1' else 'N'}, {r['child_participation']})"
            f"{' <i>identifying</i>' if r['identifying'] else ''}; FK {_e(fk['table'])}({_e(', '.join(fk['columns']))}) "
            f"&rarr; {_e(fk['ref_table'])}({_e(', '.join(fk['ref_columns']))})</li>")
    out.append("</ul><h3>Sample data</h3>")
    for en, rows in s.get("data", {}).items():
        if not rows:
            continue
        cols = list(s["entities"][en]["attributes"])
        out.append(f"<table><caption>{_e(en)} ({len(rows)} rows)</caption><tr>" +
                   "".join(f"<th>{_e(c)}</th>" for c in cols) + "</tr>")
        for row in rows[:max_rows]:
            out.append("<tr>" + "".join(f"<td>{_e(row.get(c))}</td>" for c in cols) + "</tr>")
        if len(rows) > max_rows:
            out.append(f'<tr><td colspan="{len(cols)}">&hellip; {len(rows) - max_rows} more</td></tr>')
        out.append("</table>")
    out.append("</section>")
    return "\n".join(out)


PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>ER review packet</title>
<style>body{{font-family:Georgia,serif;max-width:1000px;margin:24px auto;padding:0 16px;background:#fcfcfb;color:#0b0b0b}}
.card{{border:1px solid #ccc;border-radius:6px;padding:12px 16px;margin:20px 0;page-break-inside:avoid}}
table{{border-collapse:collapse;margin:8px 0;font-size:13px}}td,th{{border:1px solid #ddd;padding:2px 6px}}
caption{{text-align:left;font-weight:bold}}li{{margin:3px 0}}h2{{margin:4px 0}}h3{{margin:10px 0 4px;font-size:15px}}</style>
</head><body><h1>ER diagram review packet</h1>
<p>For each diagram, decide whether the design (structure and sample data) is <b>correct</b> or contains a
<b>design error</b>. Record your answers in the response CSV (column <code>verdict</code>: ok / error) and,
if you think it is wrong, a short note on what is wrong. Underlined attributes are the primary key.</p>
{cards}</body></html>"""
