"""Headless check of the web UI in English, Hindi and Gujarati (developer tool, not used by the app).

Starts ReelCut on a free port with a temporary storage folder, opens the main screens in Chromium and:
- saves screenshots (desktop 1366x900 and phone 390x844, light and dark) to the output folder;
- reports accessibility problems: form fields without a label, buttons / links without a name,
  images without alt text, text below WCAG AA contrast, and elements that overflow sideways or
  break words in the middle.

    pip install playwright && python -m playwright install chromium
    python scripts/ui_check.py --out ui-shots          # exit code 1 when problems are found

Screens: Choose style, Settings, Pro (every group open), Accounts drawer.
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

AUDIT_JS = r"""
() => {
  const out = [];
  // Screen-reader-only blocks (1px, clipped) are meant to be invisible; skip them like hidden ones.
  const srOnly = (el) => { for (let e = el; e; e = e.parentElement) { const s = getComputedStyle(e); if (s.clip !== "auto" && s.position === "absolute" && e.getBoundingClientRect().width <= 1) return true; } return false; };
  const vis = (el) => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none" && !el.closest("[aria-hidden=true]") && !el.closest("dialog:not([open])") && !srOnly(el); };
  // Text drawn over a picture (caption-style samples, the preview phone) has no single background colour to test.
  const overImage = (el) => { for (let e = el; e; e = e.parentElement) { const s = getComputedStyle(e); if (s.backgroundImage.includes("url(")) return true; if (e.tagName === "IMG" || e.querySelector(":scope > img, :scope > video")) return true; const c = s.backgroundColor; if (c && !/rgba\(.*,\s*0\)$/.test(c) && c !== "transparent" && !/rgba?\([^)]*\/\s*0\)/.test(c)) return false; } return false; };
  const name = (el) => (el.getAttribute("aria-label") || "").trim() || (el.getAttribute("aria-labelledby") || "").split(" ").map((i) => (document.getElementById(i) || {}).textContent || "").join(" ").trim()
    || (el.id && [...document.querySelectorAll(`label[for="${CSS.escape(el.id)}"]`)].map((l) => l.textContent).join(" ").trim())
    || (el.closest("label") ? el.closest("label").textContent.trim() : "") || (el.getAttribute("title") || "").trim();
  const desc = (el) => el.tagName.toLowerCase() + (el.id ? "#" + el.id : "") + (el.className && typeof el.className === "string" ? "." + el.className.trim().split(/\s+/).join(".") : "");
  for (const el of document.querySelectorAll("input:not([type=hidden]):not([type=file]), select, textarea")) {
    if (vis(el) && !name(el)) out.push({ kind: "label", el: desc(el) });
  }
  for (const el of document.querySelectorAll("button, a[href], [role=button], [role=tab], summary")) {
    if (vis(el) && !(el.textContent.trim() || name(el) || el.querySelector("img[alt]:not([alt=''])"))) out.push({ kind: "name", el: desc(el) });
  }
  for (const el of document.querySelectorAll("img")) if (vis(el) && !el.hasAttribute("alt")) out.push({ kind: "alt", el: desc(el) });
  const rgb = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 }; };
  const lum = ({ r, g, b }) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  const bgOf = (el) => { let layers = []; for (let e = el; e; e = e.parentElement) { const c = rgb(getComputedStyle(e).backgroundColor); if (c && c.a > 0) { layers.push(c); if (c.a >= 1) break; } }
    let base = { r: 255, g: 255, b: 255 }; if (!layers.length || layers[layers.length - 1].a < 1) base = document.documentElement.dataset.theme === "dark" ? { r: 14, g: 14, b: 16 } : base;
    for (const c of layers.reverse()) base = { r: c.r * c.a + base.r * (1 - c.a), g: c.g * c.a + base.g * (1 - c.a), b: c.b * c.a + base.b * (1 - c.a) }; return base; };
  const seen = new Set();
  for (const el of document.querySelectorAll("body *")) {
    if (!vis(el) || ["SCRIPT", "STYLE", "svg", "path", "OPTION"].includes(el.tagName)) continue;
    const own = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    if (!own || el.closest("button:disabled, [disabled], .disabled") || overImage(el)) continue;
    const s = getComputedStyle(el); const fg = rgb(s.color); if (!fg) continue;
    if (s.backgroundImage !== "none" || parseFloat(s.opacity) < 1) continue;
    const bg = bgOf(el); const f = { r: fg.r * fg.a + bg.r * (1 - fg.a), g: fg.g * fg.a + bg.g * (1 - fg.a), b: fg.b * fg.a + bg.b * (1 - fg.a) };
    const L1 = lum(f), L2 = lum(bg), ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
    const size = parseFloat(s.fontSize), bold = parseInt(s.fontWeight) >= 700, large = size >= 24 || (bold && size >= 18.66);
    const need = large ? 3 : 4.5;
    if (ratio < need) { const k = desc(el) + "|" + s.color; if (!seen.has(k)) { seen.add(k); out.push({ kind: "contrast", el: desc(el), ratio: +ratio.toFixed(2), need, text: el.textContent.trim().slice(0, 40) }); } }
  }
  for (const el of document.querySelectorAll("body *")) {
    if (!vis(el)) continue; const s = getComputedStyle(el);
    if (el.scrollWidth > el.clientWidth + 1 && !["auto", "scroll", "hidden", "clip"].includes(s.overflowX) && el.clientWidth > 0 && !["INPUT", "SELECT", "TEXTAREA"].includes(el.tagName))
      out.push({ kind: "overflow", el: desc(el), by: el.scrollWidth - el.clientWidth });
    const r = el.getBoundingClientRect(); if (r.right > document.documentElement.clientWidth + 1 && s.position !== "fixed" && !el.closest(".drawer:not(.open)")) out.push({ kind: "offscreen", el: desc(el), by: Math.round(r.right - document.documentElement.clientWidth) });
  }
  // A word split over two lines (no hyphen): the same text node has a line break inside one word.
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n; (n = walker.nextNode());) {
    const p = n.parentElement; if (!p || !vis(p) || !n.textContent.trim()) continue;
    const words = n.textContent.split(/(\s+)/); let i = 0;
    for (const w of words) {
      if (w.trim().length > 1) { const rg = document.createRange(); rg.setStart(n, i); rg.setEnd(n, i + w.length);
        const rects = [...rg.getClientRects()].filter((x) => x.width > 0); if (rects.length > 1 && Math.abs(rects[0].top - rects[rects.length - 1].top) > 2) out.push({ kind: "word-break", el: desc(p), text: w.slice(0, 30) }); }
      i += w.length;
    }
  }
  return out;
}
"""


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def serve(port: int, storage: str) -> None:
    os.environ["REELCUT_STORAGE_DIR"] = storage
    import uvicorn

    from app.main import create_app

    threading.Thread(target=lambda: uvicorn.run(create_app(), host="127.0.0.1", port=port, log_level="error"),
                     daemon=True).start()
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            return
        except OSError:
            time.sleep(0.1)
    raise SystemExit("server did not start")


def screens(page):
    yield "style", lambda: page.click("#tabStyle")
    yield "settings", lambda: page.click("#tabSet")

    def pro():
        page.click("#tabPro")
        page.evaluate("document.querySelectorAll('.pro-group').forEach((d) => d.open = true)")
    yield "pro", pro

    def drawer():
        page.click("#acctBtn")
        page.wait_for_timeout(400)
    yield "accounts", drawer


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("ui-shots"))
    ap.add_argument("--langs", default="en,hi,gu")
    ap.add_argument("--no-shots", action="store_true")
    args = ap.parse_args()
    from playwright.sync_api import sync_playwright

    port = free_port()
    serve(port, tempfile.mkdtemp(prefix="reelcut-ui-"))
    args.out.mkdir(parents=True, exist_ok=True)
    report: dict[str, list] = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in ("light", "dark"):
            for vw, vh, dev in ((1366, 900, "desktop"), (390, 844, "phone")):
                for lang in args.langs.split(","):
                    ctx = browser.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=1,
                                              color_scheme=theme)
                    ctx.add_init_script(f"localStorage.setItem('rc-lang', '{lang}'); localStorage.setItem('rc-theme', '{theme}');")
                    page = ctx.new_page()
                    page.goto(f"http://127.0.0.1:{port}/", wait_until="networkidle")
                    page.wait_for_timeout(300)
                    for name, open_screen in screens(page):
                        open_screen()
                        page.wait_for_timeout(250)
                        key = f"{theme}-{dev}-{lang}-{name}"
                        report[key] = page.evaluate(AUDIT_JS)
                        if not args.no_shots:
                            page.screenshot(path=str(args.out / f"{key}.png"), full_page=True)
                    ctx.close()
        browser.close()
    (args.out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    total = 0
    for key, items in report.items():
        for it in items:
            total += 1
            print(key, json.dumps(it, ensure_ascii=False))
    print(f"{total} problem(s); screenshots and report.json in {args.out}")
    return 1 if total else 0


if __name__ == "__main__":
    raise SystemExit(main())
