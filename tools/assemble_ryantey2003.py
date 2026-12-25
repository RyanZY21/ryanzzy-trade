#!/usr/bin/env python3
"""Assemble index.html for the trade library (ryantey2003).

Usage:  python3 tools/assemble_ryantey2003.py <ryanzzy-research checkout>

The trade library shares the research site's look and plumbing. This copies, from the research site's index.html,
the stylesheet, the crypto / unlock code, the Excel writer, the quick find (RZFIND) and the 腾道 / GTT trade intelligence app (tiMake), into
tools/app_ryantey2003.src.html at its /*@@...@@*/ markers, and writes index.html. Rerun it after the research site
changes those parts; the trade library's own pages live only in the .src.html file.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def between(text, start, end, keep_end=False):
    a = text.index(start)
    b = text.index(end, a)
    return text[a: b + (len(end) if keep_end else 0)]


def main(argv):
    if len(argv) != 2:
        sys.exit(__doc__)
    with open(os.path.join(argv[1], "index.html"), encoding="utf-8") as f:
        r = f.read()
    with open(os.path.join(HERE, "app_ryantey2003.src.html"), encoding="utf-8") as f:
        s = f.read()
    css = r[r.index("<style>"): r.index("</head>")]                                    # the stylesheets in <head>
    late = r.index("<style>\n/* ryantey2003 · 问资料库")                                # and the one in <body> (ask panel, audit fixes)
    css += r[late: r.index("</style>", late) + len("</style>")]
    crypto = between(r, "/* ---------- crypto:", "let mapP = null;")
    xl = between(r, "/* ---------- Excel export ---------- */", "// SMM prices: the latest") + between(r, "function xlTableTitle(", "/* ---------- chain data")
    ti = between(r, "/* ---------- trade intelligence (贸易数据 → 腾道 / GTT)", "/* ---------- chain knowledge")
    if "sessionStorage" not in crypto:
        # ryantey2003 · until the research site carries it: the login also rides along in this tab (sessionStorage
        # rz2003-session-key, same {kid, k, s, n, x}), so moving between the three libraries needs no password even
        # without "remember"; the tab's copy is tried first, then the remembered one
        for old, new in (
            ('  if (remember) { try { localStorage.setItem(STORE,',
             '  try { sessionStorage.setItem(SESSION_STORE, JSON.stringify({kid: key.kid, k: b64e(raw), s: who.s, n: who.n, x: who.x})); } catch (e) {}\n  if (remember) { try { localStorage.setItem(STORE,'),
            ('let saved = null; try { saved = JSON.parse(localStorage.getItem(STORE) || "null"); } catch (e) {}',
             'let saved = null; try { saved = JSON.parse(sessionStorage.getItem(SESSION_STORE) || "null") || JSON.parse(localStorage.getItem(STORE) || "null"); } catch (e) {}'),
            ('const forget = () => { try { localStorage.removeItem(STORE); } catch (e) {} return null; };',
             'const forget = () => { try { localStorage.removeItem(STORE); sessionStorage.removeItem(SESSION_STORE); } catch (e) {} return null; };'),
        ):
            if crypto.count(old) != 1:
                sys.exit("crypto code changed; update the session-key patch: " + old[:40])
            crypto = crypto.replace(old, new)
    find = between(r, "/* ---------- quick find and trail (shared by the three libraries)", "/* ryantey2003 · what the quick find can jump to in this library")   # RZFIND, the same block in all three libraries
    rzmap = between(r, "/* ---------- the shared map of the three libraries ---------- */", "/* ---------- end of the shared map ---------- */")   # the 环节 of the three libraries, and rzCurve
    geo = between(r, "const ALIAS = {", "/* ryantey2003 · whole pages stored encrypted")   # which countries a region name stands for in the knowledge library
    parts = {"/*@@MAP@@*/": rzmap, "/*@@GEO@@*/": geo, "/*@@CSS@@*/": css, "/*@@CRYPTO@@*/": crypto, "/*@@XL@@*/": xl, "/*@@TI@@*/": ti, "/*@@FIND@@*/": find}
    for k, v in parts.items():
        if s.count(k) != 1:
            sys.exit("marker missing or repeated: " + k)
        s = s.replace(k, v.rstrip() + "\n")
    with open(os.path.join(ROOT, "index.html"), "w", encoding="utf-8") as f:
        f.write(s)
    print("index.html: %d bytes (css %d, crypto %d, excel %d, trade app %d)" % (len(s.encode()), len(css), len(crypto), len(xl), len(ti)))


if __name__ == "__main__":
    main(sys.argv)
