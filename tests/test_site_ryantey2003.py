"""Browser tests for the Ryanzzy trade library (ryantey2003).

Run from the repository root:  python3 -m unittest discover -s tests -v
Needs:  pip3 install cryptography playwright  &&  python3 -m playwright install chromium

The tests encrypt the small fixtures in tests/fixtures_ryantey2003/ (made by the private repo's builder from fake data)
with a test password in a temporary folder; they never read or change the real data/ files.
"""
import base64
import functools
import gzip
import hashlib
import http.server
import json
import os
import shutil
import tempfile
import threading
import unittest

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FX = os.path.join(ROOT, "tests", "fixtures_ryantey2003")
RT2003 = "ryantey2003"
PASSWORD = "test-Password-2026"
b64 = lambda x: base64.b64encode(x).decode()


def make_data(folder, sub="data", key_sub=None, tweak=None):
    raw, salt, wrap_iv = os.urandom(32), os.urandom(16), os.urandom(12)
    kek = hashlib.pbkdf2_hmac("sha256", PASSWORD.encode(), salt, 600000, 32)
    key = {"generator": RT2003 + "-research-site", "v": 1, "kid": "testkid00001", "kdf": "PBKDF2-SHA256", "iter": 600000,
           "salt": b64(salt), "wrapIv": b64(wrap_iv), "wrapped": b64(AESGCM(kek).encrypt(wrap_iv, raw, None))}
    os.makedirs(os.path.join(folder, sub), exist_ok=True)
    os.makedirs(os.path.join(folder, key_sub or sub), exist_ok=True)
    with open(os.path.join(folder, key_sub or sub, "key_" + RT2003 + ".json"), "w") as f:
        json.dump(key, f)
    for src, dst in (("lib_", "lib_"), ("trade-tendata_", "page_trade-tendata_"), ("trade-gtt_", "page_trade-gtt_")):
        with open(os.path.join(FX, src + RT2003 + ".json"), "rb") as f:
            body = f.read()
        if tweak and src == "lib_":
            body = tweak(body)
        iv = os.urandom(12)
        with open(os.path.join(folder, sub, dst + RT2003 + ".enc"), "w") as f:
            json.dump({"generator": RT2003 + "-trade-lib", "v": 1, "kid": key["kid"], "iv": b64(iv), "ct": b64(AESGCM(raw).encrypt(iv, gzip.compress(body), None))}, f)
    return raw


def read_xlsx(path):
    """ryantey2003 · a downloaded .xlsx as {sheet name: rows}; numbers come back as floats, text as str, plus _core (docProps/core.xml)."""
    import re, zipfile
    import xml.etree.ElementTree as ET
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    z = zipfile.ZipFile(path)
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    out = {"_core": z.read("docProps/core.xml").decode("utf-8")}
    for i, sh in enumerate(wb.find("m:sheets", ns)):
        root = ET.fromstring(z.read("xl/worksheets/sheet%d.xml" % (i + 1)))
        rows = []
        for r in root.find("m:sheetData", ns):
            row = []
            for c in r:
                col = re.match(r"[A-Z]+", c.get("r")).group(0)
                k = 0
                for ch in col:
                    k = k * 26 + ord(ch) - 64
                while len(row) < k - 1:
                    row.append(None)
                t = c.find("m:is/m:t", ns)
                v = c.find("m:v", ns)
                row.append(t.text if t is not None else float(v.text) if v is not None else None)
            rows.append(row)
        out[sh.get("name")] = rows
    return out

class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Server:
    def __init__(self, folder):
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=folder))
        self.url = "http://127.0.0.1:%d/index.html" % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown(); self.httpd.server_close()


class SiteCase(unittest.TestCase):
    """the site served from a temporary folder with encrypted fixtures; TWEAK (bytes → bytes) changes the library before it is encrypted"""
    TWEAK = None

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        shutil.copy(os.path.join(ROOT, "index.html"), cls.tmp)
        shutil.copytree(os.path.join(ROOT, "assets"), os.path.join(cls.tmp, "assets"))
        cls.raw = make_data(cls.tmp, tweak=cls.TWEAK)
        cls.srv = Server(cls.tmp)
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close(); cls.pw.stop(); cls.srv.close(); shutil.rmtree(cls.tmp)

    def page(self, remembered=False):
        ctx = self.browser.new_context(viewport={"width": 1400, "height": 900}, accept_downloads=True)
        self.addCleanup(ctx.close)
        p = ctx.new_page()
        errs = []
        p.on("pageerror", lambda e: errs.append(str(e)))
        self.addCleanup(lambda: self.assertEqual(errs, []))
        if remembered:   # what the research site leaves behind after "在这台设备记住"
            p.goto(self.srv.url)
            p.evaluate("k => localStorage.setItem('rz2003-research-key', JSON.stringify({kid: 'testkid00001', k, s: 'owner', n: '', x: ''}))", b64(self.raw))
        return p

    def unlock(self, p, hash_=""):
        p.goto(self.srv.url + hash_)
        p.fill("#pw", PASSWORD); p.click("#goBtn")
        p.wait_for_selector("#app:not([hidden])", timeout=30000)


class TradeSiteTest(SiteCase):
    def test_wrong_password(self):
        p = self.page(); p.goto(self.srv.url)
        p.fill("#pw", "nope"); p.click("#goBtn")
        p.wait_for_function("document.querySelector('#lockMsg').textContent.includes('密码不对')", timeout=30000)
        self.assertFalse(p.is_visible("#app"))

    def test_home_cards_and_library_switch(self):
        p = self.page(); self.unlock(p)
        cards = p.locator(".rz2003-tl-card")
        self.assertEqual(cards.count(), 11)
        mod = p.locator('.rz2003-tl-card[data-p="module"]').inner_text()
        self.assertIn("150万", mod); self.assertIn("荷兰", mod); self.assertIn("2025-06", mod)
        si = p.locator('.rz2003-tl-card[data-p="silicon"]').inner_text()
        self.assertIn("65,000", si); self.assertIn("SMM", si)
        libs = p.locator("#libs a")
        self.assertEqual(libs.all_inner_texts(), ["知识库", "贸易库", "成本库"])
        self.assertEqual(libs.nth(0).get_attribute("href"), "https://ryanzy21.github.io/ryanzzy-research/")
        self.assertEqual(libs.nth(2).get_attribute("href"), "https://ryanzy21.github.io/ryanzzy-cost/")
        self.assertEqual(libs.nth(1).get_attribute("aria-current"), "page")
        self.assertIn("贸易库", p.locator(".rz2003-side .rz2003-slogan").inner_text())
        self.assertEqual(p.inner_text("[data-ryantey2003=sign]").replace("\n", ""), "贸贸易库"); self.assertTrue(p.title().startswith("贸易库"))
        self.assertEqual(p.evaluate("getComputedStyle(document.querySelector('#side')).backgroundColor"), "rgb(10, 58, 66)")
        self.assertEqual(p.locator("#view .rz2003-hero h1").inner_text(), "光储贸易库")
        self.assertEqual(p.locator("#view .rz2003-kpi").count(), 5)
        self.assertGreater(p.locator("#tickTrack a.t").count(), 0)
        p.fill("#hq", "隆基"); p.press("#hq", "Enter")
        p.wait_for_function("location.hash.startsWith('#/q/')")
        p.wait_for_selector('#view a[href="#/co/longi"]')

    def test_home_first_screen_and_big_screen_sizes(self):
        """ryantey2003 · the first row of product cards is on the first screen of a 1440x900 laptop, and type does not balloon on a 2560 screen."""
        p = self.page(); p.set_viewport_size({"width": 1440, "height": 900}); self.unlock(p)
        box = p.evaluate("(() => { const r = document.querySelector('.rz2003-tl-card').getBoundingClientRect(); return [r.top, r.bottom]; })()")
        self.assertLess(box[1], 900); self.assertGreater(box[0], 300)
        self.assertLessEqual(p.evaluate("document.querySelector('.rz2003-hero svg').getBoundingClientRect().height"), 241)
        self.assertEqual(len(set(p.evaluate("[...document.querySelectorAll('.rz2003-kpi')].map(a => Math.round(a.getBoundingClientRect().top))"))), 1)   # one row
        px = "s => parseFloat(getComputedStyle(document.querySelector(s)).fontSize)"
        p.set_viewport_size({"width": 2560, "height": 1440}); p.wait_for_timeout(300)
        self.assertLessEqual(p.evaluate(px, ".rz2003-hero h1"), 48); self.assertLessEqual(p.evaluate(px, ".rz2003-kpi b"), 40)
        self.assertLessEqual(p.evaluate(px, ".rz2003-tw td"), 15); self.assertGreaterEqual(p.evaluate(px, ".rz2003-kpi span"), 12)

    def test_remembered_key_from_research_site(self):
        p = self.page(remembered=True)
        p.goto(self.srv.url + "#/p/module"); p.reload()
        p.wait_for_selector("#app:not([hidden])", timeout=30000)
        self.assertIn("组件", p.locator("#view h1").inner_text())

    def test_product_page_links(self):
        p = self.page(); self.unlock(p, "#/p/module")
        v = p.locator("#view")
        self.assertIn("最新月 2025-06", v.inner_text())
        self.assertEqual(p.locator("#view a[data-lib=cost]").first.get_attribute("href"), "https://ryanzy21.github.io/ryanzzy-cost/#/p/module")
        self.assertEqual(p.locator('#view a[href="https://ryanzy21.github.io/ryanzzy-research/#/n/pv:module"]').count(), 1)
        self.assertEqual(p.locator('#view a[href="#/p/module/NLD"]').count() >= 1, True)
        self.assertEqual(p.locator('#view a[href="https://ryanzy21.github.io/ryanzzy-cost/#/p/module/NLD"]').count(), 1)
        self.assertIn("晶科能源", v.inner_text()); self.assertEqual(p.locator('#view a[href="#/co/jinko"]').count() >= 1, True)
        self.assertEqual(p.locator('#view a[href="https://ryanzy21.github.io/ryanzzy-research/#/e/t-pol-in"]').count(), 1)
        self.assertNotIn("不上网站", v.inner_text())

    def test_product_country_country_company(self):
        p = self.page(); self.unlock(p, "#/p/module/NLD")
        t = p.locator("#view").inner_text()
        self.assertIn("组件 → 荷兰", t); self.assertIn("荷兰自己报的进口", t)
        self.assertEqual(p.locator('#view a[href="https://ryanzy21.github.io/ryanzzy-research/#/g/NLD"]').count(), 1)
        p.goto(self.srv.url + "#/p/module/IND")
        t = p.locator("#view").inner_text()
        self.assertIn("出口到印度的企业", t); self.assertIn("印度组件 ALMM 测试政策", t); self.assertIn("组件出口 · 印度", t)
        p.goto(self.srv.url + "#/c/NLD")
        self.assertIn("中国出口到荷兰，按品目", p.locator("#view").inner_text())
        p.goto(self.srv.url + "#/co/jinko")
        t = p.locator("#view").inner_text()
        self.assertIn("晶科能源", t); self.assertIn("组件 → 印度", t)
        self.assertEqual(p.locator('#view a[href="https://ryanzy21.github.io/ryanzzy-research/#/f/c/688223"]').count(), 1)
        p.goto(self.srv.url + "#/co/688223")   # by A-share code, as the research site links
        p.wait_for_function("document.querySelector('#view h1').innerText.includes('晶科能源')")
        p.goto(self.srv.url + "#/co/600000")
        p.wait_for_selector('#view a[href="https://ryanzy21.github.io/ryanzzy-research/#/f/c/600000"]')
        p.goto(self.srv.url + "#/co")
        self.assertIn("隆基绿能", p.locator("#view").inner_text())
        self.assertIn("光伏合计", p.locator(".rz2003-tl-cmp thead").inner_text())
        p.goto(self.srv.url + "#/c")
        self.assertIn("荷兰", p.locator("#view").inner_text())

    def test_smm_series_match_the_country_exactly(self):
        """ryantey2003 · 「组件出口 · 印度尼西亚」 is Indonesia's, not India's: the text after the last 「·」 must equal the country name
        (俄罗斯联邦 is how SMM writes 俄罗斯)."""
        titles = "[...document.querySelectorAll('#view .rz2003-tl-chart h3')].map(h => h.firstChild.textContent)"
        p = self.page(); self.unlock(p, "#/p/module/IND")
        got = p.evaluate(titles)
        self.assertIn("组件出口 · 印度", got); self.assertNotIn("组件出口 · 印度尼西亚", got); self.assertNotIn("组件出口 · 印度（测试）", got)
        p.goto(self.srv.url + "#/p/module/IDN")
        got = p.evaluate(titles)
        self.assertIn("组件出口 · 印度尼西亚", got); self.assertNotIn("组件出口 · 印度", got)
        p.goto(self.srv.url + "#/c/IND")
        t = p.locator(".rz2003-tl-grp").inner_text()
        self.assertIn("工业硅出口 · 印度", t); self.assertIn("1,500", t); self.assertNotIn("印度尼西亚", t); self.assertNotIn("2,600", t)
        p.goto(self.srv.url + "#/c/RUS")
        self.assertIn("工业硅出口 · 俄罗斯联邦", p.locator(".rz2003-tl-grp").inner_text())

    def test_session_key_from_another_library(self):
        """same tab, no "remember": the research or cost library leaves the key in sessionStorage"""
        p = self.page(); p.goto(self.srv.url)
        p.evaluate("k => sessionStorage.setItem('rz2003-session-key', JSON.stringify({kid: 'testkid00001', k, s: 'owner', n: '', x: ''}))", b64(self.raw))
        p.reload(); p.wait_for_selector("#app:not([hidden])", timeout=30000)
        self.assertIsNone(p.evaluate("localStorage.getItem('rz2003-research-key')"))
        p2 = self.page(); self.unlock(p2)   # a password unlock leaves the tab's copy for the next library
        self.assertIn("testkid00001", p2.evaluate("sessionStorage.getItem('rz2003-session-key')"))
        self.assertIsNone(p2.evaluate("localStorage.getItem('rz2003-research-key')"))

    def test_grouped_by_chain_and_sub_items(self):
        p = self.page(); self.unlock(p, "#/c/NLD")
        grp = p.locator(".rz2003-tl-grp").first.inner_text()
        for t in ("光伏", "组件", "锂", "锂盐", "碳酸锂"):
            self.assertIn(t, grp)
        self.assertLess(grp.index("光伏"), grp.index("组件")); self.assertLess(grp.index("锂盐"), grp.index("碳酸锂"))
        p.goto(self.srv.url + "#/c")
        head = p.locator(".rz2003-tl-cmp thead").inner_text()
        self.assertIn("光伏合计", head); self.assertIn("锂合计", head); self.assertNotIn("碳酸锂", head)
        p.click('.rz2003-subnav a:has-text("锂")')
        p.wait_for_function("document.querySelector('.rz2003-tl-cmp thead').innerText.includes('碳酸锂')")   # hashchange redraws after the address changes
        head = p.locator(".rz2003-tl-cmp thead").inner_text()
        self.assertIn("碳酸锂", head); self.assertNotIn("组件", head)
        p.goto(self.srv.url + "#/c?s=module")
        self.assertIn("组件 ▼", p.locator(".rz2003-tl-cmp thead").inner_text())
        p.goto(self.srv.url + "#/p/lithium")
        self.assertIn("分子项", p.locator("#view").inner_text())
        p.goto(self.srv.url + "#/co/jinko")
        self.assertIn("光伏", p.locator(".rz2003-tl-grp").inner_text())

    def test_reads_data_from_the_knowledge_repository(self):
        """the hourly sync writes the trade data under /ryanzzy-research/data/trade/; that copy wins over this repo's data/"""
        tmp = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, tmp)
        site = os.path.join(tmp, "ryanzzy-trade"); os.makedirs(site)
        shutil.copy(os.path.join(ROOT, "index.html"), site); shutil.copytree(os.path.join(ROOT, "assets"), os.path.join(site, "assets"))
        make_data(site)                                                   # own data/, another key: must not be used
        mark = lambda b: b.replace('"updated":"2025-06"'.encode(), '"updated":"2099-01"'.encode())
        make_data(tmp, sub="ryanzzy-research/data/trade", key_sub="ryanzzy-research/data", tweak=mark)
        srv = Server(tmp); self.addCleanup(srv.close)
        url = srv.url.replace("/index.html", "/ryanzzy-trade/index.html")
        p = self.page(); p.goto(url); p.fill("#pw", PASSWORD); p.click("#goBtn")
        p.wait_for_selector("#app:not([hidden])", timeout=30000)
        self.assertIn("2099-01", p.locator("#synced").inner_text())
        p.goto(url + "#/x/gtt"); p.wait_for_selector("#ti-kpis .kpi", timeout=20000)

    def test_quick_find_and_trail(self):
        """ryantey2003 · the box in the top bar jumps to a product, a product × country, a country or a company here, and to whatever the
        knowledge and cost libraries listed in this tab (RZFIND comes from the knowledge library through tools/assemble)."""
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
            self.assertIn("RZFIND v1", f.read())
        p = self.page(); p.goto(self.srv.url)
        p.evaluate("""() => sessionStorage.setItem('rz2003-find-cost', JSON.stringify({v: 1, kid: 'testkid00001', t: [['TOPCon 183 组件 成本', '成本 0.62 元/W', '#/p/module/topcon-183', 'node', '']]}))""")
        self.unlock(p)
        p.keyboard.press("/"); self.assertEqual(p.evaluate("document.activeElement.id"), "q")
        p.keyboard.type("组件"); p.wait_for_timeout(400)
        rows = p.locator("#rzFind a")
        self.assertIn("组件出口", rows.first.inner_text()); self.assertIn("环比", rows.first.inner_text())   # the latest month and its change, in the list
        cost = p.locator("#rzFind a", has_text="TOPCon 183 组件 成本")
        self.assertEqual(cost.get_attribute("href"), "https://ryanzy21.github.io/ryanzzy-cost/#/p/module/topcon-183"); self.assertEqual(cost.locator(".lb").inner_text(), "成")
        p.keyboard.press("ArrowDown"); p.keyboard.press("Enter"); p.wait_for_timeout(600)
        self.assertEqual(p.evaluate("location.hash"), "#/p/module")
        self.assertEqual(p.evaluate("document.getElementById('q').value"), "")
        p.locator("#view .rz2003-head h1 .rz2003-pin").click()
        p.click("#q"); p.keyboard.type("隆基"); p.wait_for_timeout(400)
        self.assertEqual(p.locator("#rzFind a", has_text="隆基绿能").first.get_attribute("href"), "#/co/longi")
        p.keyboard.press("Enter"); p.wait_for_timeout(600)   # nothing picked: the search page, as before
        self.assertEqual(p.evaluate("decodeURIComponent(location.hash)"), "#/q/隆基")
        self.assertFalse(p.is_visible("#rzFind"))
        p.goto(self.srv.url + "#/"); p.wait_for_timeout(600)
        self.assertIn("常用", p.inner_text(".rz2003-trail")); self.assertEqual(p.locator('.rz2003-trail a[href="#/p/module"]').count(), 1)
        p.click("#hq"); p.wait_for_timeout(300); self.assertIn("常用", p.inner_text("#rzFind"))   # the home page's box is the same box
        self.assertNotIn("ryantey2003", p.inner_text("body"))
        p.click("#lockBtn"); p.wait_for_timeout(1500)
        self.assertEqual(p.evaluate("Object.keys(sessionStorage).concat(Object.keys(localStorage)).filter(k => /find|trail/.test(k))"), [])

    def test_month_parameter(self):
        p = self.page(); self.unlock(p, "#/p/module?m=2025-04")
        self.assertIn("最新月 2025-04", p.locator("#view").inner_text())

    def test_platform(self):
        p = self.page(); self.unlock(p, "#/x/gtt/module")
        p.wait_for_selector("#ti-kpis .kpi", timeout=20000)
        self.assertIn("GTT", p.locator("#view h1").inner_text())
        p.goto(self.srv.url + "#/x/tendata")
        p.wait_for_selector("#ti-kpis .kpi", timeout=20000)
        self.assertIn("腾道", p.locator("#view h1").inner_text())

    def test_excel_export(self):
        p = self.page(); self.unlock(p, "#/p/module")
        with p.expect_download() as d:
            p.locator("#view .rz2003-head [data-xl]").first.click()
        path = d.value.path()
        self.assertTrue(d.value.suggested_filename.endswith("_ryantey2003.xlsx"))
        book = read_xlsx(path)
        self.assertIn("ryantey2003", book["_core"])
        self.assertEqual(book["中国出口"][0][:2], ["月份", "金额（美元）"])
        self.assertIn(["荷兰", "NLD"], [r[:2] for r in book["目的地"]])

    def test_theme_is_shared(self):
        p = self.page(); self.unlock(p)
        before = p.evaluate("localStorage.getItem('rz2003-theme')")
        p.click("#themeBtn")
        after = p.evaluate("localStorage.getItem('rz2003-theme')")
        self.assertIn(after, ("light", "dark")); self.assertNotEqual(before, after)

    def test_phone_width(self):
        ctx = self.browser.new_context(viewport={"width": 390, "height": 844})
        self.addCleanup(ctx.close)
        p = ctx.new_page(); p.goto(self.srv.url + "#/p/module")
        p.fill("#pw", PASSWORD); p.click("#goBtn"); p.wait_for_selector("#app:not([hidden])", timeout=30000)
        self.assertLessEqual(p.evaluate("document.documentElement.scrollWidth"), 392)


# ---------- a fuller fake library (ryantey2003): 26 months, 20 destinations, a month whose ranking differs from the 12-month ranking ----------
def month_list(start, n):
    y, m = int(start[:4]), int(start[5:])
    out = []
    for _ in range(n):
        out.append("%04d-%02d" % (y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


GM = month_list("2024-05", 26)          # GTT months 2024-05 … 2026-06
LAST = 24                               # 2026-05: the last complete month; 2026-06 is partial
# destination → dollars a month; the 12-month ranking follows this order
DEST = [("NLD", 3.0e6), ("BRA", 2.6e6), ("PAK", 2.4e6), ("SAU", 2.0e6), ("PHL", 1.5e6), ("ARE", 1.0e6), ("ESP", 9e5), ("AUS", 8e5), ("JPN", 7e5), ("DEU", 6e5),
        ("FRA", 5e5), ("ITA", 4.5e5), ("POL", 4e5), ("GBR", 3.5e5), ("TUR", 3e5), ("IND", 2.5e5), ("USA", 2e5), ("ZAF", 1.5e5), ("CHL", 1e5), ("IDN", 5e4)]
SPIKE = {"SAU": 2.0, "ARE": 2.5, "NLD": 0.9, "BRA": 0.5, "PAK": 0.25}   # the latest complete month only: 沙特, 荷兰, 阿联酋, 菲律宾, 巴西 lead it


def dest_value(iso, i):
    """dollars China declared to `iso` in month index i: 80% of the base up to a year before the latest month, the base after, a twist in the latest month"""
    base = dict(DEST)[iso]
    return round(base * (0.8 if i <= LAST - 12 else 0.3 if i > LAST else SPIKE.get(iso, 1.0) if i == LAST else 1.0))


def rich(body):
    d = json.loads(body)
    n = len(GM)
    rows = lambda f, kg=2.5: [[i, f(i), round(f(i) / kg), f(i), round(f(i) / kg)] for i in range(n)]
    cnx = {iso: rows(lambda i, iso=iso: dest_value(iso, i)) for iso, _ in DEST}
    cnx["_"] = rows(lambda i: sum(dest_value(iso, i) for iso, _ in DEST))
    li = {"lithium": 8e5, "lithium/283691": 5e5, "lithium/282520": 3e5}
    d["gtt"] = {"months": GM, "partial": {"module": [GM[-1]], "lithium": [GM[-1]]},
                "cnx": dict({"module": cnx}, **{k: {"NLD": rows(lambda i, v=v: round(v), kg=(20 if k.endswith("691") else 16)), "_": rows(lambda i, v=v: round(v), kg=(20 if k.endswith("691") else 16))} for k, v in li.items()}),
                "imp": {"module": {}}}
    d["asof"] = {"gtt": GM[-1], "gttCn": {"module": GM[LAST], "lithium": GM[LAST]}, "smm": "2026-06-24", "tendata": "2026-06"}
    d["updated"] = "2026-06"
    return json.dumps(d, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


class TradeHabitsTest(SiteCase):
    """ryantey2003 · how the pages answer the everyday questions (the latest month's top destinations, …), on the fuller fake library"""
    TWEAK = staticmethod(rich)

    def dest_names(self, p, k=5):
        return p.evaluate("k => [...document.querySelectorAll('.rz2003-lt tbody tr')].filter(r => !r.hidden).slice(0, k).map(r => r.cells[1].innerText.trim())", k)

    def test_destinations_by_month_or_by_12_months(self):
        by_month, by_year = ["沙特阿拉伯", "荷兰", "阿联酋", "菲律宾", "巴西"], ["荷兰", "巴西", "巴基斯坦", "沙特阿拉伯", "菲律宾"]
        p = self.page(); self.unlock(p)
        self.assertIn("5 月前五：" + "、".join(by_month), p.locator('.rz2003-tl-card[data-p="module"]').inner_text())
        p.goto(self.srv.url + "#/p/module")
        self.assertEqual(self.dest_names(p), by_month)                       # ranked like the home card
        row = p.locator(".rz2003-lt tbody tr").first.inner_text().split()
        self.assertEqual(row[:2], ["1", "沙特阿拉伯"]); self.assertIn("▲100.0%", row); self.assertIn("▲150.0%", row)   # 环比 4.0 / 2.0, 同比 4.0 / 1.6
        self.assertEqual(p.evaluate("[...document.querySelectorAll('.rz2003-lt tbody tr')].filter(r => !r.hidden).length"), 15)
        self.assertNotIn("印度", self.dest_names(p, 15))                      # the 16th by 12 months, the 16th in the month
        p.click('.rz2003-lt [data-lt-chip="m12"]')
        self.assertEqual(self.dest_names(p), by_year)
        self.assertEqual(p.get_attribute('.rz2003-lt th[data-lt-col="m12"]', "aria-sort"), "descending")
        p.reload(); p.wait_for_selector(".rz2003-lt tbody tr")                # the choice is remembered on this device
        self.assertEqual(self.dest_names(p), by_year)
        self.assertEqual(p.get_attribute('.rz2003-lt [data-lt-chip="m12"]', "aria-pressed"), "true")
        p.click(".rz2003-lt [data-lt-more]")
        self.assertEqual(p.evaluate("[...document.querySelectorAll('.rz2003-lt tbody tr')].filter(r => !r.hidden).length"), 20)
        p.fill(".rz2003-lt [data-lt-find]", "印度")
        self.assertEqual(p.evaluate("[...document.querySelectorAll('.rz2003-lt tbody tr')].filter(r => !r.hidden).map(r => r.cells[0].innerText + ' ' + r.cells[1].innerText.trim())"), ["16 印度", "20 印度尼西亚"])
        p.fill(".rz2003-lt [data-lt-find]", "")
        p.click('.rz2003-lt th [data-lt-sort="yoy"]')                         # a column name sorts too; again turns it round
        self.assertEqual(self.dest_names(p, 2), ["阿联酋", "沙特阿拉伯"])
        p.click('.rz2003-lt th [data-lt-sort="yoy"]')
        self.assertEqual(self.dest_names(p, 1), ["巴基斯坦"])
        with p.expect_download() as dl:                                       # the table's own Excel keeps every destination, in dollars
            p.click(".rz2003-lt .rz2003-lt-bar [data-xl]")
        book = read_xlsx(dl.value.path())
        self.assertEqual(len(book["目的地"]), 21); self.assertIn(["沙特阿拉伯", "SAU", "中东", 4000000.0], [r[:4] for r in book["目的地"]])


if __name__ == "__main__":
    unittest.main()
