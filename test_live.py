#!/usr/bin/env python3
"""Check a deployed copy of Prob Edge (MA Cross Study + Crash Dip-Buy Study).

Usage:
    python test_live.py https://<app>.streamlit.app        (Streamlit Community Cloud)
    python test_live.py http://localhost:8599              (local)

1. Health: on *.streamlit.app this checks <url>/~/+/_stcore/health (the bare path redirects to a login page);
   elsewhere <url>/_stcore/health. A sleeping app is woken from the browser step.
2. End to end (needs Playwright + Chrome/Chromium), at iPhone portrait 390x844 and landscape 844x390:
   MA Cross Study (TSLA, Generate study -> table + PNG button), then Crash Dip-Buy Study (default TQQQ: KPIs, DCA
   comparison, charts, trade log, CSV button, forward-returns table), then the QQQ -20% preset; verifies no Streamlit
   exceptions/alerts and no sideways page overflow. Screenshots go to /workspace/sma-cross-app-test/.

Exit code 0 = health ok and (if the browser ran) every check passed.
"""
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SCREENSHOT = "/workspace/sma-cross-app-test/live_tsla.png"
CHROME = "/usr/bin/google-chrome"
WAKE_TIMEOUT_S = 5 * 60


def _get(url: str) -> tuple[int, str, str]:
    """GET without following redirects. Returns (status, body, location)."""
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": "sma-cross-study-test"})
    try:
        with opener.open(req, timeout=30) as r:
            return r.status, r.read(300).decode("utf-8", "replace").strip(), ""
    except urllib.error.HTTPError as e:
        body = e.read(300).decode("utf-8", "replace").strip() if e.fp else ""
        return e.code, body, e.headers.get("Location", "") or ""


def health(base: str) -> tuple[bool, str]:
    base = base.rstrip("/")
    host = urllib.parse.urlparse(base).netloc.lower()
    paths = ["/~/+/_stcore/health", "/_stcore/health"] if host.endswith(".streamlit.app") else ["/_stcore/health"]
    deadline = time.time() + WAKE_TIMEOUT_S
    last = ""
    while True:
        for path in paths:
            try:
                status, body, loc = _get(base + path)
            except Exception as e:  # noqa: BLE001
                last = f"{path}: error {type(e).__name__}: {e}"
                continue
            if status == 200 and body.lower() == "ok":
                return True, f"{path}: 200 ok"
            if status in (301, 302, 303, 307, 308):
                last = f"{path}: {status} redirect to {loc.split('?')[0]}"
            else:
                snippet = " ".join(body.split())[:80]
                last = f"{path}: {status} {snippet!r}"
                if "sleep" in body.lower() or "zzzz" in body.lower():
                    last += " (app looks asleep: open it in a browser and click 'Yes, get this app back up!')"
        if time.time() > deadline:
            return False, last
        print(f"  not healthy yet ({last}); retrying in 15s")
        time.sleep(15)


def browser_e2e(base: str) -> tuple[str, str]:
    """Returns (status, detail). Runs MA Cross Study (TSLA) and Crash Dip-Buy Study (TQQQ, QQQ preset) at iPhone
    portrait 390x844 and landscape 844x390, then checks for Streamlit exceptions and page-wide horizontal overflow."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return "skipped", "Playwright is not installed in this Python environment."
    os.makedirs(os.path.dirname(SCREENSHOT), exist_ok=True)
    notes, failed = [], False
    with sync_playwright() as p:
        kwargs = {"headless": True, "args": ["--no-sandbox"]}
        if os.path.exists(CHROME):
            kwargs["executable_path"] = CHROME
        browser = p.chromium.launch(**kwargs)
        try:
            for vname, (w, h) in (("portrait", (390, 844)), ("landscape", (844, 390))):
                page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=2, is_mobile=True, has_touch=True)
                try:
                    page.goto(base, wait_until="load", timeout=120_000)

                    def find_app_frame(timeout_s: int):
                        end = time.time() + timeout_s
                        woke = False
                        while time.time() < end:
                            for fr in page.frames:
                                try:
                                    if fr.get_by_text("Crash Dip-Buy Study", exact=True).count() > 0:
                                        return fr
                                    wake = fr.get_by_role("button", name="Yes, get this app back up!")
                                    if not woke and wake.count() > 0:
                                        wake.first.click()
                                        woke = True
                                        print("  sleeping page found: clicked 'Yes, get this app back up!'")
                                except Exception:  # noqa: BLE001
                                    pass
                            page.wait_for_timeout(2000)
                        return None

                    app = find_app_frame(180)
                    if app is None:
                        page.screenshot(path=SCREENSHOT, full_page=True)
                        return "fail", "app not found in page or iframes: " + " | ".join(f.url for f in page.frames)[:300]
                    # 1) MA Cross Study
                    t = app.get_by_label("Ticker")
                    if t.input_value().strip().upper() != "TSLA":
                        t.fill("TSLA")
                    app.get_by_role("button", name=re.compile("generate study", re.I)).click()
                    app.locator("table").first.wait_for(timeout=120_000)
                    ma_text = app.locator("table").first.inner_text()
                    ma_ok = "Golden" in ma_text or "Death" in ma_text
                    app.get_by_text("Download table as PNG").first.wait_for(timeout=60_000)
                    png_btn = app.get_by_text("Download table as PNG").count()
                    # 2) Crash Dip-Buy Study (default TQQQ)
                    app.get_by_text("Crash Dip-Buy Study", exact=True).first.click()
                    app.get_by_text("Total invested").first.wait_for(timeout=120_000)
                    page.wait_for_timeout(3000)
                    body = app.locator("body").inner_text()
                    cd_ok = all(k in body for k in ("TOTAL INVESTED", "NEXT BUY TRIGGER", "Crash-Only vs. Monthly DCA",
                                                    "Trade log", "Forward returns after each crash buy", "Trimmed Mean"))
                    csv_btn = app.get_by_text("Download trade log (CSV)").count()
                    charts = app.locator(".js-plotly-plot").count()
                    # 3) preset: QQQ -20% -> 5 buys expected as of the 2026-12 data (just report the count)
                    app.get_by_text("QQQ -20% ($2k)", exact=True).first.click()
                    page.wait_for_timeout(6000)
                    body2 = app.locator("body").inner_text()
                    m = re.search(r"TOTAL BUYS\s+(\d+)", body2)
                    exc = app.locator('[data-testid="stException"]').count()
                    alerts = app.locator('[data-testid="stAlert"]').all_inner_texts()
                    overflow = app.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
                    shot = SCREENSHOT.replace(".png", f"_{vname}.png")
                    page.screenshot(path=shot)
                    ok = ma_ok and cd_ok and csv_btn and charts >= 2 and exc == 0 and not alerts and overflow <= 2
                    failed = failed or not ok
                    notes.append(f"{vname}: MA table ok={ma_ok} png_btn={png_btn}; crash ok={cd_ok} csv_btn={csv_btn} plotly_charts={charts}; "
                                 f"QQQ-20% preset buys={m.group(1) if m else '?'}; exceptions={exc} alerts={alerts} x-overflow={overflow}px")
                finally:
                    page.close()
        except Exception as e:  # noqa: BLE001
            return "fail", f"{type(e).__name__}: {str(e)[:300]} | " + " || ".join(notes)
        finally:
            browser.close()
    return ("fail" if failed else "pass"), " || ".join(notes)


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    base = sys.argv[1].strip()
    if not base.startswith("http"):
        base = "https://" + base

    ok, msg = health(base)
    print(("PASS " if ok else "FAIL ") + msg)
    if not ok:
        print("  Continuing with the browser check (it can click the wake button if the app is asleep).")

    status, detail = browser_e2e(base)
    print(f"{status.upper()} browser check (portrait + landscape): {detail}")
    if status != "skipped":
        print(f"Screenshot: {SCREENSHOT}")
    if status == "skipped":
        print(
            "Fallback: health passed. Open the direct URL on a phone, enter TSLA, tap Generate Table, "
            "and confirm the table appears."
        )
    if status == "pass" or (status == "skipped" and ok):
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
