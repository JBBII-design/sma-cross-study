#!/usr/bin/env python3
"""Check a deployed copy of the 50/200 SMA Cross Study.

Usage:
    python test_live.py https://<app>.streamlit.app        (Streamlit Community Cloud)
    python test_live.py http://localhost:8599              (local)

1. Health: Streamlit Community Cloud serves the app inside an iframe under /~/+/,
   and the bare /_stcore/health redirects (303) to a login page. So on *.streamlit.app
   this checks <url>/~/+/_stcore/health; elsewhere it checks <url>/_stcore/health.
   If the app is asleep, curl cannot press the wake button, so the result says so.
2. End to end (needs Playwright + Chrome/Chromium): open the page at iPhone size,
   look inside iframes for the app, keep TSLA, click "Generate Table", check the
   results table has TSLA rows, and save a screenshot to
   /workspace/sma-cross-app-test/live_tsla.png. If the sleeping page is shown, it
   clicks "Yes, get this app back up!" once and waits.

Exit code 0 = health ok and (if the browser ran) the TSLA table rendered.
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
    """Returns (status, detail); status is 'pass', 'fail' or 'skipped'."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return "skipped", "Playwright is not installed in this Python environment."
    os.makedirs(os.path.dirname(SCREENSHOT), exist_ok=True)
    with sync_playwright() as p:
        kwargs = {"headless": True, "args": ["--no-sandbox"]}
        if os.path.exists(CHROME):
            kwargs["executable_path"] = CHROME
        browser = p.chromium.launch(**kwargs)
        page = browser.new_page(
            viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True
        )
        try:
            page.goto(base, wait_until="load", timeout=120_000)

            def find_app_frame(timeout_s: int):
                """Return the frame (main page or iframe) that contains 'Generate Table'."""
                end = time.time() + timeout_s
                woke = False
                while time.time() < end:
                    for fr in page.frames:
                        try:
                            if fr.get_by_role("button", name=re.compile("generate table", re.I)).count() > 0:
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
                txt = " | ".join(f.url for f in page.frames)
                return "fail", f"'Generate Table' not found in page or iframes. Frames: {txt[:300]}"

            ticker = app.get_by_label("Ticker")
            if ticker.input_value().strip().upper() != "TSLA":
                ticker.fill("TSLA")
            app.get_by_role("button", name=re.compile("generate table", re.I)).click()
            # Streamlit strips class names from HTML, so match any <table>.
            table = app.locator("table").first
            table.wait_for(timeout=120_000)
            rows = table.locator("tbody tr").all_inner_texts()
            text = table.inner_text()
            page.screenshot(path=SCREENSHOT, full_page=True)
            alerts = app.locator('[data-testid="stAlert"]').all_inner_texts()
            ok = len(rows) >= 2 and ("Golden" in text or "Death" in text)
            where = "iframe" if app != page.main_frame else "main page"
            detail = (f"{len(rows)} table rows (incl. Avg) in {where}; "
                      f"first row: {rows[0].split() if rows else '-'}; alerts: {alerts}; download_btn={app.get_by_text('Download table as PNG').count()}")
            return ("pass" if ok else "fail"), detail
        except Exception as e:  # noqa: BLE001
            try:
                page.screenshot(path=SCREENSHOT, full_page=True)
            except Exception:  # noqa: BLE001
                pass
            return "fail", f"{type(e).__name__}: {str(e)[:300]}"
        finally:
            browser.close()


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
    print(f"{status.upper()} browser TSLA check: {detail}")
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
