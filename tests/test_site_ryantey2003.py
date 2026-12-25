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
        self.assertIn("6.50万", si); self.assertIn("出口量", si); self.assertIn("SMM", si); self.assertIn("出口额", mod)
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
        self.assertIn("晶科能源", t); self.assertIn("1\t印度\t光伏 · 组件\t150.0\t100.0%\t180.0", t)   # destination, product, 12 months, share, since 2025-01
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
        self.assertIn("所选月 2025-04", p.locator("#view").inner_text())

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


TM = month_list("2025-01", 18)          # Tendata months 2025-01 … 2026-06, the last one partial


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
                "imp": {"module": {"NLD": [[i, 2000000, 700000, 1600000, 600000] for i in range(n)], "DEU": [[i, 1000000, 400000, 500000, 200000] for i in range(LAST)]}}}
    line = lambda name, u, f="月", months=GM[LAST - 3:LAST + 1], v=(20.0, 21.0, 22.0, 24.6): {"f": f, "id": "t-" + name, "k": "bar", "m": "进出口", "n": name, "u": u, "p": [[m, x] for m, x in zip(months, v)]}
    d["smm"]["module"] = [line("组件出口 · 印度", "GW", v=(0.2, 0.3, 0.27, 0.34)), line("组件出口（季度，GW）", "吨", "季", ["2025-09", "2025-12", "2026-03"], (50.0, 60.0, 54.5)),
                          line("中国组件月度出口量", "GW"), line("组件出口量（千克）", "吨", v=(900000.0, 950000.0, 880000.0, 1010000.0)), line("组件出口 · 荷兰", "GW", v=(1.5, 1.6, 1.7, 1.8))] + [line("组件月度测试 %d" % j, "GW") for j in range(1, 7)]
    for j, iso in enumerate([c for c in sorted(d["countries"]) if c not in dict(DEST) and c != "CHN"][:30]):   # 30 small buyers of lithium salts
        d["gtt"]["cnx"]["lithium"][iso] = rows(lambda i, j=j: 3000 - 50 * j, kg=20)
    d["asof"] = {"gtt": GM[-1], "gttCn": {"module": GM[LAST], "lithium": GM[LAST]}, "smm": "2026-06-24", "tendata": "2026-06"}
    d["updated"] = "2026-06"
    # Tendata: Pakistan every month, India's feed runs dry after 2026-01, Saudi Arabia declares weights only, nobody ships to the Netherlands
    td = [["module", i, "CHN", "PAK", 0, 700000, 200000] for i in range(18)] + [["module", i, "VNM", "PAK", 1, 300000, 0] for i in range(18)]
    td += [["module", i, "CHN", "IND", 0, 900000 if i <= 12 else 9000, 0] for i in range(17)] + [["module", 12, "CHN", "IND", 1, 400000, 0]]
    td += [["module", i, "CHN", "SAU", 0, 0, 5000000] for i in range(17)]
    si = lambda name, f: {"f": "月", "id": "t-" + name, "k": "bar", "m": "进出口", "n": name, "u": "吨", "p": [[GM[i], f(i)] for i in range(LAST + 1)]}
    d["smm"]["silicon"] = [si("工业硅月度出口量", lambda i: 60000.0 if i == LAST else 40000.0 if i <= LAST - 12 else 50000.0), si("工业硅出口 · 印度", lambda i: 5000.0), si("工业硅出口 · 日本", lambda i: 9000.0), si("工业硅出口 · 俄罗斯联邦", lambda i: 1000.0)]
    d["smm"]["aux"] = [line("银粉出口量（总计）", "吨", v=(0.3, 0.2, 0.5, 0.2)), line("光伏玻璃出口量（海关）", "吨", v=(200000.0, 190000.0, 220000.0, 210000.0))]
    d["smm"]["ore"] = [line("锂精矿月度进口量（总计）", "吨", v=(500000.0, 550000.0, 580000.0, 600000.0))]
    d["policy"] += [{"c": ["USA" if j % 2 == 0 else "NLD"], "d": "2026-05-%02d" % (j + 1), "id": "t-%d" % j, "p": ["module"], "r": ["测试"], "s": "测试", "t": "测试条目 %d" % j, "y": "note" if j % 3 else "meeting"} for j in range(8)]
    d["td"] = {"ex": d["td"]["ex"], "months": TM, "partial": {"module": [TM[-1]]}, "rows": td}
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

    def test_tendata_gaps_are_dashes_not_zeros(self):
        """ryantey2003 · a feed that ran dry shows its own last full month and says so; no weight or no money is 「—」; no exporter data is said in words."""
        sec = "t => { const s = [...document.querySelectorAll('#view .rz2003-sec')].find(x => x.innerText.includes(t)); let n = s.nextElementSibling; while (n && !n.matches('.rz2003-tw, .rz2003-note')) n = n.nextElementSibling; return [s.innerText, n.innerText]; }"
        p = self.page(); self.unlock(p, "#/p/module/IND")
        head, body = p.evaluate(sec, "出口到印度的企业")
        self.assertIn("印度的数据到 2026-01，之后未齐", head); self.assertIn("2026-01（万美元）", body); self.assertIn("40.0", body); self.assertNotIn("重量", body)
        p.goto(self.srv.url + "#/p/module/PAK")
        head, body = p.evaluate(sec, "出口到巴基斯坦的企业")
        self.assertNotIn("未齐", head); self.assertIn("2026-05（万美元）", body)
        self.assertEqual(body.split("隆基绿能")[1].split()[:4], ["越南", "30.0", "360.0", "—"])       # money, no weight
        p.goto(self.srv.url + "#/p/module/SAU")
        head, body = p.evaluate(sec, "出口到沙特阿拉伯的企业")
        self.assertIn("只报了重量，没有金额", head); self.assertNotIn("美元", body); self.assertIn("60,000", body)   # 12 × 5,000 吨
        p.goto(self.srv.url + "#/c/SAU")
        note = p.inner_text("[data-ryantey2003=no-exporters]")
        self.assertIn("只有重量，没有金额", note); self.assertIn("巴基斯坦", note); self.assertEqual(p.locator('[data-ryantey2003=no-exporters] a[href="#/p/module/SAU"]').count(), 1)
        p.goto(self.srv.url + "#/c/NLD")
        note = p.inner_text("[data-ryantey2003=no-exporters]")
        self.assertIn("没有出口到荷兰的企业级数据", note); self.assertEqual(p.locator('[data-ryantey2003=no-exporters] a[href="#/x/tendata/module"]').count(), 1)

    def test_phone_text_and_tables(self):
        """ryantey2003 · 390 px: no text under 12px on the site's own pages, two product cards a row before the map, the name column stays while a table slides."""
        ctx = self.browser.new_context(viewport={"width": 390, "height": 844}); self.addCleanup(ctx.close)
        p = ctx.new_page(); p.goto(self.srv.url); p.fill("#pw", PASSWORD); p.click("#goBtn"); p.wait_for_selector("#app:not([hidden])", timeout=30000)
        small = """() => [...document.querySelectorAll('#view *')].filter(e => (e.offsetParent || e.ownerSVGElement) && !e.closest('.rz2003-mon') && [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim()) && parseFloat(getComputedStyle(e).fontSize) < 11.99).map(e => e.outerHTML.slice(0, 80))"""
        for h, probe in (("#/", ".rz2003-tl-cards"), ("#/p/module", "[data-lt-chip]"), ("#/p/module/PAK", ".rz2003-metrics"), ("#/c", ".rz2003-tl-cmp"), ("#/c/NLD", ".rz2003-tl-grp"), ("#/co/jinko", ".rz2003-tl-grp"), ("#/about", ".rz2003-tl-about")):
            p.goto(self.srv.url + h); p.wait_for_selector(probe); p.wait_for_timeout(120)
            self.assertEqual(p.evaluate(small), [], h); self.assertLessEqual(p.evaluate("document.documentElement.scrollWidth"), 390, h)
        p.goto(self.srv.url + "#/"); p.wait_for_selector(".rz2003-tl-card")
        tops = p.evaluate("[...document.querySelectorAll('.rz2003-tl-card')].slice(0, 2).map(c => Math.round(c.getBoundingClientRect().top))"); self.assertEqual(tops[0], tops[1])
        self.assertTrue(p.evaluate("!!(document.querySelector('.rz2003-tl-cards').compareDocumentPosition(document.querySelector('.rz2003-tl-map')) & 4)"))
        p.goto(self.srv.url + "#/p/module"); p.wait_for_selector("[data-lt-chip]"); p.wait_for_timeout(150)
        tw = ".rz2003-lt .rz2003-tw"
        self.assertTrue(p.evaluate("s => document.querySelector(s).classList.contains('more')", tw))        # a fade says there is more to the right
        p.evaluate("s => { const b = document.querySelector(s); b.scrollLeft = 9999; }", tw); p.wait_for_timeout(150)
        self.assertFalse(p.evaluate("s => document.querySelector(s).classList.contains('more')", tw))
        self.assertLess(p.evaluate("s => { const b = document.querySelector(s); return b.querySelector('tbody td:nth-child(2)').getBoundingClientRect().left - b.getBoundingClientRect().left; }", tw), 4)

    def test_jump_row_and_every_smm_group(self):
        """ryantey2003 · the product page has a jump row under the bar; SMM groups come monthly first, quarterly next, single countries last, and all of them open in place."""
        p = self.page(); self.unlock(p, "#/p/module")
        self.assertEqual([x.split()[0] for x in p.locator(".rz2003-jump [data-jump]").all_inner_texts()], ["目的地", "进口国", "出口企业", "SMM", "政策"])
        p.click('[data-jump="s-smm"]'); p.wait_for_function("document.querySelector('[data-jump=s-smm]').getAttribute('aria-current') === 'true'")
        top = p.evaluate("[document.getElementById('s-smm').getBoundingClientRect().top, document.querySelector('.rz2003-jump').getBoundingClientRect().bottom]")
        self.assertGreaterEqual(top[0], top[1]); self.assertLess(p.evaluate("document.querySelector('.rz2003-jump').getBoundingClientRect().top"), 130)
        titles = "[...document.querySelectorAll('#view .rz2003-tl-chart h3')].filter(h => h.innerText.includes('SMM') && h.offsetParent).map(h => h.firstChild.textContent)"
        first = p.evaluate(titles)
        self.assertEqual(first[:4], ["中国组件月度出口量", "组件出口量", "组件月度测试 1", "组件月度测试 2"])     # 「（千克）」 left out: the unit shown is 吨
        self.assertEqual(len(first), 8); self.assertEqual(p.inner_text("[data-smm-all]"), "显示全部 11 组")
        p.click("[data-smm-all]"); p.wait_for_function("document.querySelectorAll('.rz2003-smm-rest svg').length === 3")
        self.assertEqual(p.evaluate(titles)[-3:], ["组件出口（季度）", "组件出口 · 印度", "组件出口 · 荷兰"])
        p.click("[data-smm-all]"); self.assertEqual(len(p.evaluate(titles)), 8)

    def test_quantities_in_gw(self):
        """ryantey2003 · SMM's GW beside GTT's dollars: the tile, dollars per W, the home card, a column by destination; small numbers keep their decimals."""
        p = self.page(); self.unlock(p)
        self.assertIn("24.6 GW", p.inner_text('.rz2003-tl-card[data-p="module"]')); self.assertNotIn("GW", p.inner_text('.rz2003-tl-card[data-p="lithium"]'))
        p.goto(self.srv.url + "#/p/module"); p.wait_for_selector("[data-lt-chip]")
        tiles = p.inner_text(".rz2003-metrics")
        self.assertIn("24.6 GW", tiles); self.assertIn("环比 ▲11.8%", tiles)
        usd = sum(dest_value(iso, LAST) for iso, _ in DEST)
        self.assertIn("折合 %.3f 美元/W" % (usd / 24.6e9), tiles)
        self.assertIn("出口量（GW）", p.inner_text(".rz2003-lt thead"))
        cell = "iso => { const r = [...document.querySelectorAll('.rz2003-lt tbody tr')].find(r => r.innerHTML.includes('#/p/module/' + iso)); return r.cells[5].textContent; }"
        self.assertEqual([p.evaluate(cell, x) for x in ("NLD", "IND", "SAU")], ["1.80", "0.34", "—"])
        p.click('.rz2003-lt th [data-lt-sort="gw"]'); self.assertEqual(self.dest_names(p, 2), ["荷兰", "印度"])
        self.assertIn("24.6", p.evaluate("[...document.querySelectorAll('#s-smm ~ .rz2003-tl-grid2 .el')].map(t => t.textContent)"))
        p.goto(self.srv.url + "#/p/module/IND"); p.wait_for_function("document.querySelector('#view h1').innerText.includes('印度')")
        self.assertIn("0.34 GW", p.inner_text(".rz2003-metrics"))
        self.assertIn("0.34", p.evaluate("[...document.querySelectorAll('#view .rz2003-tl-chart .el')].map(t => t.textContent)"))
        p.goto(self.srv.url + "#/p/module/SAU"); p.wait_for_function("document.querySelector('#view h1').innerText.includes('沙特')")
        self.assertNotIn("GW", p.inner_text(".rz2003-metrics"))

    def test_policy_chips(self):
        """ryantey2003 · policies: 政策 first, six cards then all of them, chips by type and by country; the home tile opens the whole list."""
        shown = "[...document.querySelectorAll('.rz2003-polbox .rz2003-card')].filter(a => a.offsetParent).map(a => a.querySelector('h3').textContent)"
        p = self.page(); self.unlock(p, "#/p/module")
        got = p.evaluate(shown); self.assertEqual(len(got), 6); self.assertEqual(got[0], "印度组件 ALMM 测试政策"); self.assertEqual(got[1], "测试条目 7")
        p.click("[data-pol-more]"); self.assertEqual(len(p.evaluate(shown)), 9)
        p.click('[data-pol-y="meeting"]'); self.assertEqual(p.evaluate(shown), ["测试条目 6", "测试条目 3", "测试条目 0"])
        p.click('[data-pol-c="USA"]'); self.assertEqual(p.evaluate(shown), ["测试条目 6", "测试条目 0"])
        p.click('[data-pol-c="IND"]'); self.assertEqual(p.evaluate(shown), []); self.assertIn("没有条目", p.inner_text(".rz2003-polbox"))
        p.click('[data-pol-y=""]'); self.assertEqual(p.evaluate(shown), ["印度组件 ALMM 测试政策"])
        p.goto(self.srv.url + "#/"); p.wait_for_selector(".rz2003-kpi"); p.click('.rz2003-kpi[href="#/about?to=pol"]'); p.wait_for_selector("#s-pol")
        self.assertIn("展开全部 10 条", p.inner_text(".rz2003-polbox")); p.wait_for_timeout(100)
        self.assertLess(abs(p.evaluate("document.getElementById('s-pol').getBoundingClientRect().top") - 130), 60)

    def test_home_cards_say_what_they_measure(self):
        """ryantey2003 · products GTT does not cover are read by a named series; 出口额 / 出口量 / 进口量 stands by the name, 吨 from 10,000 up in 万; full rows."""
        p = self.page(); p.set_viewport_size({"width": 1440, "height": 900}); self.unlock(p)
        aux, ore = p.inner_text('.rz2003-tl-card[data-p="aux"]'), p.inner_text('.rz2003-tl-card[data-p="ore"]')
        self.assertIn("光伏玻璃出口量（海关）", aux); self.assertIn("21.00万", aux); self.assertIn("出口量", aux)
        self.assertIn("进口量", ore); self.assertIn("60.00万", ore); self.assertNotIn("出口", ore)
        tape = p.locator("#tickTrack .grp").first
        self.assertIn("锂矿：锂精矿月度进口量（总计）", tape.locator('a[href="#/p/ore"]').get_attribute("title")); self.assertIn("进口", tape.locator('a[href="#/p/ore"]').inner_text())
        rights = p.evaluate("(() => { const b = document.querySelector('.rz2003-tl-cards').getBoundingClientRect().right, m = {}; for (const c of document.querySelector('.rz2003-tl-cards').children) { const r = c.getBoundingClientRect(); m[Math.round(r.top)] = Math.max(m[Math.round(r.top)] || 0, r.right); } return Object.values(m).map(x => Math.round(b - x)); })()")
        self.assertTrue(rights and all(abs(x) <= 1 for x in rights), rights)

    def test_how_far_each_source_reaches(self):
        """ryantey2003 · the directory's foot, the page titles and 刷新 all say how far each source reaches and when GTT comes next."""
        p = self.page(); self.unlock(p, "#/p/module")
        foot = p.inner_text("#synced"); self.assertRegex(foot, r"GTT 到 2026-05，下次约 \d{1,2} 月 23 日"); self.assertIn("腾道齐全到 2026-05", foot); self.assertIn("SMM 06-24 取数", foot)
        line = p.inner_text("[data-ryantey2003=asof]")
        for t in ("GTT 到 2026-05", "腾道齐全到 2026-05", "SMM 06-24 取数"):
            self.assertIn(t, line)
        p.goto(self.srv.url + "#/p/aux"); p.wait_for_function("document.querySelector('#view h1').innerText.includes('辅材')")
        self.assertEqual(p.inner_text("[data-ryantey2003=asof]").strip(), "SMM 06-24 取数")
        p.goto(self.srv.url + "#/co/jinko"); p.wait_for_function("document.querySelector('#view h1').innerText.includes('晶科')")
        self.assertEqual(p.inner_text("[data-ryantey2003=asof]").strip(), "腾道齐全到 2026-05")
        p.click("#refreshBtn"); p.wait_for_function("document.getElementById('synced').innerText.includes('已经是最新的：GTT 到 2026-05')")
        # the 23rd rolls over at the end of the year; the page's own function, given a date
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
            src = [x for x in f.read().splitlines() if x.startswith("const gttNext =")][0]
        got = p.evaluate("() => { %s return [[2026, 11, 24], [2026, 11, 23], [2027, 0, 5]].map(d => gttNext(new Date(...d))); }" % src)
        self.assertEqual(got, ["约 1 月 23 日", "约 12 月 23 日", "约 1 月 23 日"])

    def test_importers_count_twelve_months_of_their_own(self):
        """ryantey2003 · a country that has reported one month less is summed to its own last month (12 months, not 11) and says so; months nobody declared are 「未报」."""
        p = self.page(); self.unlock(p, "#/p/module")
        row = "n => { let t = document.getElementById('s-imp').nextElementSibling; while (!t.querySelector('tbody')) t = t.nextElementSibling; return [...t.querySelectorAll('tbody tr')].map(r => [...r.cells].map(c => c.innerText.trim())).find(r => r[0] === n); }"
        self.assertEqual(p.evaluate(row, "德国"), ["德国", "1,200", "600", "50.0%", "2026-04"])
        self.assertEqual(p.evaluate(row, "荷兰"), ["荷兰", "2,400", "1,920", "80.0%", "2026-05"])
        self.assertEqual(p.locator("#view .rz2003-late").all_inner_texts(), ["2026-04"])
        p.goto(self.srv.url + "#/p/module/DEU"); p.wait_for_function("document.querySelector('#view h1').innerText.includes('德国')")
        self.assertIn("未报", p.evaluate("[...document.querySelectorAll('#view .rz2003-chart text')].map(t => t.textContent)")); self.assertEqual(p.locator("#view .rz2003-chart .na").count(), 1)
        p.goto(self.srv.url + "#/c/DEU"); p.wait_for_selector(".rz2003-tl-grp")
        self.assertIn("德国报的进口到 2026-04", p.inner_text("#view"))

    def test_search_words_and_names_in_the_address(self):
        """ryantey2003 · two words find a product × country; a whole name comes before a longer one; an address with a name shows the results for it."""
        links = "[...document.querySelectorAll('#view .rz2003-tl-links a')].map(a => a.getAttribute('href'))"
        p = self.page(); self.unlock(p, "#/q/" + "沙特 组件")
        p.wait_for_function("document.querySelector('#view h1').innerText.includes('沙特')"); self.assertEqual(p.evaluate(links)[0], "#/p/module/SAU")
        for h, first in (("#/q/印度", "#/c/IND"), ("#/q/ind", "#/c/IND"), ("#/c/印度", "#/c/IND"), ("#/co/隆基绿能", "#/co/longi"), ("#/co/LONGi", "#/co/longi"), ("#/p/碳酸锂", "#/p/lithium"), ("#/p/module/印度", "#/p/module/IND")):
            p.goto(self.srv.url + "#/about"); p.wait_for_selector("#s-pol"); p.goto(self.srv.url + h)
            p.wait_for_function("document.querySelector('#view h1').innerText.includes('搜索')"); self.assertEqual(p.evaluate(links)[0], first, h)
        p.goto(self.srv.url + "#/c/ind"); p.wait_for_function("document.querySelector('#view h1').innerText.trim() === '印度'")   # a code in small letters opens the page
        p.goto(self.srv.url + "#/q/没有的词"); p.wait_for_function("document.querySelector('#view').innerText.includes('没有找到')")

    def test_cost_links_say_what_they_open(self):
        """ryantey2003 · 「中国成本 →」, not 到岸成本, and none for the products the cost library does not have."""
        p = self.page(); self.unlock(p, "#/p/module")
        a = p.locator('.rz2003-lt a[data-lib=cost]').first
        self.assertEqual(a.inner_text(), "中国成本 →"); self.assertIn("到岸成本还没做", a.get_attribute("title")); self.assertNotIn("到岸成本", p.inner_text("#view"))
        p.goto(self.srv.url + "#/p/ore"); p.wait_for_function("document.querySelector('#view h1').innerText.includes('锂矿')")
        self.assertEqual(p.locator("#view a[data-lib=cost]").count(), 0)
        p.goto(self.srv.url + "#/p/silicon"); p.wait_for_function("document.querySelector('#view h1').innerText.includes('工业硅')")
        self.assertEqual(p.locator("#view a[data-lib=cost]").inner_text(), "看成本 →")

    def test_switch_product_or_country_in_place(self):
        p = self.page(); self.unlock(p, "#/p/module/NLD?m=2026-03")
        self.assertEqual(p.input_value("#swCountry"), "荷兰"); self.assertEqual(p.locator("#swProd option").all_inner_texts(), ["组件", "锂盐"])
        self.assertEqual(p.locator("#swList option").first.get_attribute("value"), "巴西")                      # by size, the one shown left out
        p.click("#swCountry"); self.assertEqual(p.input_value("#swCountry"), ""); p.keyboard.type("印度"); p.keyboard.press("Enter")
        p.wait_for_function("location.hash === '#/p/module/IND?m=2026-03' && document.querySelector('#view h1').innerText.includes('印度')")
        p.click("#swCountry"); p.keyboard.type("neth"); p.keyboard.press("Enter")
        p.wait_for_function("location.hash === '#/p/module/NLD?m=2026-03' && document.querySelector('#view h1').innerText.includes('荷兰')")
        p.select_option("#swProd", "lithium"); p.wait_for_function("location.hash === '#/p/lithium/NLD?m=2026-03' && document.querySelector('#view h1').innerText.includes('锂盐 → 荷兰')")
        p.click("#swCountry"); p.keyboard.type("没有"); p.keyboard.press("Enter"); p.click("#view h1")
        self.assertEqual(p.input_value("#swCountry"), "荷兰"); self.assertEqual(p.evaluate("location.hash"), "#/p/lithium/NLD?m=2026-03")

    def test_products_read_from_smm_alone(self):
        """ryantey2003 · 工业硅 and the like: numbers of the lead series, a table by country, national series drawn, the others in a list opened one by one."""
        p = self.page(); self.unlock(p, "#/p/silicon")
        tiles = p.inner_text(".rz2003-metrics"); self.assertIn("工业硅出口量 · 2026-05", tiles); self.assertIn("6.00 万吨", tiles); self.assertIn("环比 ▲20.0%", tiles); self.assertIn("同比 ▲50.0%", tiles)
        self.assertIn("年内累计（1–5 月）", tiles); self.assertIn("26.00 万吨", tiles)            # 4 × 5 + 6
        row = lambda k: p.locator(".rz2003-lt tbody tr").nth(k).locator("td").all_inner_texts()
        self.assertEqual(row(0)[:3], ["1", "日本", "9,000"]); self.assertEqual(row(0)[5:7], ["10.80", "60.0%"]); self.assertEqual(row(1)[1], "印度")
        self.assertEqual(p.locator('.rz2003-lt a[href="#/p/silicon/RUS"]').count(), 1)              # 俄罗斯联邦 is 俄罗斯
        self.assertEqual(p.locator("#view .rz2003-tl-chart svg").count(), 1)                         # only the national series is drawn
        ls = ".rz2003-smls details:not([hidden])"
        self.assertEqual(p.locator(ls).count(), 3); p.fill("[data-smls]", "印度"); self.assertEqual(p.locator(ls).count(), 1)
        p.click(ls + " summary"); p.wait_for_selector(".rz2003-smls details[open] svg")
        with p.expect_download() as dl:
            p.locator("#view .rz2003-head [data-xl]").first.click()
        book = read_xlsx(dl.value.path()); self.assertEqual(book["分国别 工业硅出口"][1][:3], ["日本", "JPN", 9000.0]); self.assertEqual(len(book["SMM海关指标"][0]), 5)

    def test_map_readout_labels_and_company_destinations(self):
        """ryantey2003 · the map: round class limits, names on the five largest, a readout on hover and on the first tap; a company's destinations with share, bar and map."""
        p = self.page(); self.unlock(p, "#/p/module"); fig = "#view .rz2003-tl-map"
        self.assertEqual(sorted(p.evaluate("s => [...document.querySelectorAll(s + ' .lb text')].map(t => t.textContent)", fig)), sorted(["荷兰", "巴西", "巴基斯坦", "沙特阿拉伯", "菲律宾"]))
        limits = p.evaluate("s => [...document.querySelectorAll(s + ' .rz2003-tl-scale span')].slice(0, 5).map(x => x.innerText.trim())", fig)
        self.assertTrue(all(__import__('re').fullmatch(r"[<≥]? ?[125]0*(万|亿)(–[125]0*(万|亿))?", x) for x in limits), limits)
        size = p.evaluate("s => { const t = document.querySelector(s + ' .lb text'); return t.getBoundingClientRect().height; }", fig); self.assertGreaterEqual(size, 11.5); self.assertLess(size, 24)
        p.locator(fig).scroll_into_view_if_needed(); b = p.locator(fig + ' [data-r="2"]').bounding_box(); p.mouse.move(b["x"] + b["width"] * .6, b["y"] + b["height"] * .4)
        tip = p.inner_text(fig + " .rz2003-tip"); self.assertIn("巴西", tip); self.assertIn("第 2 大", tip); self.assertRegex(tip, r"占 \d+\.\d%")
        p.mouse.move(5, 400); self.assertFalse(p.is_visible(fig + " .rz2003-tip"))
        p.goto(self.srv.url + "#/co/jinko"); p.wait_for_function("document.querySelector('#view h1').innerText.includes('晶科')")
        rows = p.evaluate("[...document.querySelectorAll('.rz2003-lt tbody tr')].map(r => [...r.cells].slice(1, 6).map(c => c.innerText.trim()))")
        self.assertEqual([r[0] for r in rows], ["巴基斯坦", "印度", "沙特阿拉伯"]); self.assertEqual(rows[0][2:4], ["840.0", "53.7%"]); self.assertEqual(rows[2][2:5], ["—", "—", "—"])
        self.assertIn("晶科能源的出口目的地", p.inner_text(fig))
        ctx = self.browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True); self.addCleanup(ctx.close)
        q = ctx.new_page(); q.goto(self.srv.url + "#/p/module"); q.fill("#pw", PASSWORD); q.click("#goBtn"); q.wait_for_selector(fig + " .lb text", state="attached")
        q.locator(fig).scroll_into_view_if_needed(); q.wait_for_timeout(200); b = q.locator(fig + ' [data-r="2"]').bounding_box(); at = (b["x"] + b["width"] * .6, b["y"] + b["height"] * .4)
        q.touchscreen.tap(*at); q.wait_for_timeout(150); self.assertIn("巴西", q.inner_text(fig + " .rz2003-tip")); self.assertEqual(q.evaluate("location.hash"), "#/p/module")   # first tap: the readout
        q.touchscreen.tap(*at); q.wait_for_function("location.hash === '#/p/module/BRA'")                                                                                       # second: the page

    def test_exporter_table_says_its_scope(self):
        p = self.page(); self.unlock(p, "#/p/module")
        note = p.locator("#s-co + p"); self.assertIn("按集团归并，只含中国发货", note.inner_text()); self.assertEqual(note.locator('a[href="#/x/tendata/module"]').count(), 1)

    def test_a_click_on_a_row_does_not_change_the_order(self):
        p = self.page(); self.unlock(p, "#/p/module")
        before = self.dest_names(p)
        p.locator(".rz2003-lt tbody td.no").first.click(); p.click(".rz2003-lt [data-lt-find]")
        self.assertEqual(self.dest_names(p), before); self.assertIsNone(p.evaluate("localStorage.getItem('rz2003-tl-destsort2')"))

    def test_month_control(self):
        """ryantey2003 · the month a page is read at is picked in the page head or on a bar, goes along to the next page and shows in the breadcrumb."""
        p = self.page(); self.unlock(p, "#/p/module")
        tile = ".rz2003-metrics .rz2003-metric"
        self.assertIn("最新月 2026-05", p.locator(tile).first.inner_text()); self.assertEqual(p.input_value("#monSel"), str(LAST))
        self.assertEqual(p.locator("#monSel option").count(), LAST + 1)          # the partial month cannot be picked
        p.click("[data-ryantey2003=month] button >> nth=0")
        p.wait_for_function("location.hash === '#/p/module?m=2026-04' && document.querySelector('.rz2003-metric').innerText.includes('所选月 2026-04')")
        self.assertIn("2026-04", p.inner_text("#crumb")); self.assertEqual(p.locator("#view .mk").count(), 1)
        self.assertIn("截至 2026-04", p.locator(tile).last.inner_text())
        p.click('.rz2003-lt a[href="#/p/module/NLD?m=2026-04"]')                  # the month goes along
        p.wait_for_function("document.querySelector('#view h1').innerText.includes('荷兰')")
        self.assertIn("2026-04", p.locator(tile).first.inner_text())
        p.click('#view .rz2003-tl-links a[href="#/c/NLD?m=2026-04"]'); p.wait_for_function("document.querySelector('#view h1').innerText.trim() === '荷兰'")
        self.assertIn("所选月", p.inner_text(".rz2003-tl-grp thead"))
        p.click("[data-ryantey2003=month] .now"); p.wait_for_function("location.hash === '#/c/NLD' && document.querySelector('.rz2003-tl-grp thead').innerText.includes('最新月')")
        p.goto(self.srv.url + "#/p/module"); p.wait_for_function("document.querySelector('.rz2003-metric').innerText.includes('最新月 2026-05')")
        box = p.locator("#view .bars g").nth(10).bounding_box()                  # a click on a bar picks its month; the partial one does nothing
        p.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        p.wait_for_function("m => location.hash === '#/p/module?m=' + m && document.querySelector('.rz2003-metric').innerText.includes('所选月 ' + m)", arg=GM[10])
        box = p.locator("#view .bars g").nth(LAST + 1).bounding_box(); p.mouse.click(box["x"] + box["width"] / 2, box["y"]); p.wait_for_timeout(200)
        self.assertEqual(p.evaluate("location.hash"), "#/p/module?m=" + GM[10])
        p.select_option("#monSel", str(LAST)); p.wait_for_function("location.hash === '#/p/module'")
        self.assertEqual(p.evaluate("Object.values(JSON.parse(JSON.stringify(localStorage))).concat(Object.values(sessionStorage)).filter(v => /m=20/.test(v)).length"), 0)   # recent pages are kept without the month

    def test_comparison_table_header_find_and_memory(self):
        """ryantey2003 · 国家对比: row numbers, the first 30 of 50, a region and a find box, the header under the bar while scrolling, 品目 and the sort remembered."""
        names = "[...document.querySelectorAll('.rz2003-tl-cmp tbody tr')].filter(r => !r.hidden).map(r => r.cells[0].innerText + ' ' + r.cells[1].innerText.trim())"
        p = self.page(); self.unlock(p, "#/c")
        got = p.evaluate(names); self.assertEqual(len(got), 30); self.assertEqual(got[0], "1 荷兰")
        self.assertEqual(p.inner_text(".rz2003-lt-more"), "显示全部 50 个国家和地区")
        p.evaluate("scrollTo(0, 700)"); p.wait_for_timeout(150)
        top = p.evaluate("[document.querySelector('.rz2003-tl-cmp thead th').getBoundingClientRect().top, document.querySelector('.rz2003-subnav').getBoundingClientRect().bottom]")
        self.assertAlmostEqual(top[0], top[1], delta=2)                                        # the header sits right under the 品目 row
        p.evaluate("scrollTo(0, 0)")
        p.click('[data-lt-regc="中东"]')
        got = p.evaluate(names); self.assertEqual([x.split()[1] for x in got][:2], ["沙特阿拉伯", "阿联酋"]); self.assertFalse(p.is_visible(".rz2003-lt-more"))
        p.click(".rz2003-tl-cmp th a:has-text('组件')")
        p.wait_for_function("location.hash === '#/c?ch=all&s=module' && document.querySelector('.rz2003-tl-cmp thead').innerText.includes('组件 ▼')")
        self.assertEqual(p.locator(".rz2003-tl-cmp th.sk").count(), 1)
        self.assertEqual(p.get_attribute('[data-lt-regc="中东"]', "aria-pressed"), "true")      # the region stays when only the sort changes
        p.goto(self.srv.url + "#/c?ch=pv&s=module"); p.goto(self.srv.url + "#/"); p.wait_for_selector(".rz2003-hero")
        p.click('#nav a[data-nav="#/c"]'); p.wait_for_selector(".rz2003-tl-cmp")                # back through the directory: the same view
        self.assertIn("组件 ▼", p.inner_text(".rz2003-tl-cmp thead")); self.assertNotIn("锂盐", p.inner_text(".rz2003-tl-cmp thead"))
        self.assertEqual(p.get_attribute('[data-lt-regc=""]', "aria-pressed"), "true")          # a new visit starts with every region
        p.click(".rz2003-subnav a:has-text('全部')"); p.wait_for_function("document.querySelector('.rz2003-tl-cmp thead').innerText.includes('锂盐')")
        p.fill(".rz2003-lt [data-lt-find]", "印度")
        self.assertEqual(p.evaluate(names), ["16 印度", "20 印度尼西亚"])

    def test_back_returns_to_the_place_and_sorting_does_not_jump(self):
        p = self.page(); self.unlock(p, "#/p/module")
        go = "y => scrollTo({top: y, behavior: 'instant'})"
        p.evaluate(go, 700); p.evaluate("document.querySelector('#view a[href=\"#/p/module/NLD\"]').click()")
        p.wait_for_function("document.querySelector('#view h1').innerText.includes('荷兰')"); self.assertEqual(p.evaluate("scrollY"), 0)       # a new page starts at the top
        p.go_back(); p.wait_for_function("document.querySelector('#view h1').innerText.includes('组件 · 贸易')"); p.wait_for_timeout(100)
        self.assertAlmostEqual(p.evaluate("scrollY"), 700, delta=6)
        p.reload(); p.wait_for_selector("#lock:not([hidden]), #app:not([hidden])"); p.wait_for_selector(".rz2003-metrics"); p.wait_for_timeout(100)
        self.assertAlmostEqual(p.evaluate("scrollY"), 700, delta=6)
        p.goto(self.srv.url + "#/c"); p.wait_for_selector(".rz2003-tl-cmp"); p.evaluate(go, 300)
        p.evaluate("[...document.querySelectorAll('.rz2003-tl-cmp th a')].find(a => a.innerText.includes('组件')).click()")
        p.wait_for_function("document.querySelector('.rz2003-tl-cmp thead').innerText.includes('组件 ▼')"); p.wait_for_timeout(100)
        self.assertAlmostEqual(p.evaluate("scrollY"), 300, delta=6)


if __name__ == "__main__":
    unittest.main()
