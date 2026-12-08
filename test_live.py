#!/usr/bin/env python3
"""Check a deployed copy of the 50/200 SMA Cross Study.

Usage:
    python test_live.py https://<user>-sma-cross-study.hf.space

1. Health: GET <url>/_stcore/health must return 200 "ok".
   If the Space is asleep, the first request wakes it, so this retries for up to ~5 minutes.
2. End to end (needs Playwright + Chrome/Chromium): open the page at iPhone size,
   keep TSLA, click "Generate Table", check the results table has TSLA rows,
   and save a screenshot to /workspace/sma-cross-app-test/live_tsla.png.

Exit code 0 = health ok and (if the browser ran) the TSLA table rendered.
"""
import os
import sys
import time
import urllib.error
import urllib.request

SCREENSHOT = "/workspace/sma-cross-app-test/live_tsla.png"
CHROME = "/usr/bin/google-chrome"
WAKE_TIMEOUT_S = 5 * 60


def health(base: str) -> tuple[bool, str]:
    url = base.rstrip("/") + "/_stcore/health"
    deadline = time.time() + WAKE_TIMEOUT_S
    last = ""
    while True:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "sma-cross-study-test"})
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read(200).decode("utf-8", "replace").strip()
                if r.status == 200 and body.lower() == "ok":
                    return True, f"health 200 {body}"
                last = f"health {r.status} {body[:80]!r}"
        except urllib.error.HTTPError as e:
            last = f"health HTTP {e.code}"
        except Exception as e:  # noqa: BLE001
            last = f"health error {type(e).__name__}: {e}"
        if time.time() > deadline:
            return False, last
        print(f"  not healthy yet ({last}); retrying in 15s (a sleeping Space can take a minute or two to wake)")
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
            page.get_by_role("button", name="Generate Table").wait_for(timeout=120_000)
            ticker = page.get_by_label("Ticker")
            if ticker.input_value().strip().upper() != "TSLA":
                ticker.fill("TSLA")
            page.get_by_role("button", name="Generate Table").click()
            # Streamlit strips class names from HTML, so match any <table>.
            table = page.locator("table").first
            table.wait_for(timeout=120_000)
            rows = table.locator("tbody tr").all_inner_texts()
            text = table.inner_text()
            page.screenshot(path=SCREENSHOT, full_page=True)
            alerts = page.locator('[data-testid="stAlert"]').all_inner_texts()
            ok = len(rows) >= 2 and ("Golden" in text or "Death" in text)
            detail = f"{len(rows)} table rows (incl. Avg); first row: {rows[0].split() if rows else '-'}; alerts: {alerts}"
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
        return 1

    status, detail = browser_e2e(base)
    print(f"{status.upper()} browser TSLA check: {detail}")
    if status != "skipped":
        print(f"Screenshot: {SCREENSHOT}")
    if status == "skipped":
        print(
            "Fallback: health passed. Open the direct URL on a phone, enter TSLA, tap Generate Table, "
            "and confirm the table appears."
        )
    return 0 if status in ("pass", "skipped") else 1


if __name__ == "__main__":
    sys.exit(main())
