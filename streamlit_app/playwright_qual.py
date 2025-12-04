import re
import pandas as pd
from bs4 import BeautifulSoup
from playwright.sync_api import Playwright, sync_playwright, expect
import subprocess, time, sys, traceback
from datetime import datetime
from pathlib import Path

# Avoid importing/installing at module import time in hosted environments.
# The function will attempt to self-heal at runtime if browsers are missing.

def _scrape_with_playwright(headless: bool = True) -> pd.DataFrame:
    """Internal scraper that returns a DataFrame of the qualifying table."""
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(headless=headless)
        except Exception as e:
            msg = str(e)
            if 'Executable' in msg or 'playwright install' in msg or 'download' in msg:
                try:
                    subprocess.check_call([sys.executable, '-m', 'playwright', 'install', 'chromium'])
                    time.sleep(1)
                    browser = playwright.chromium.launch(headless=headless)
                except Exception as ie:
                    raise RuntimeError(f"Playwright browser install+launch failed: {ie}")
            else:
                raise
        context = browser.new_context()
        page = context.new_page()
        page.goto("https://www.formula1.com/")
        try:
            page.locator("iframe[title=\"SP Consent Message\"]").content_frame.get_by_role("button", name="Reject Non-Essential Cookies").click()
        except Exception:
            pass
        page.wait_for_timeout(2000)
        page.get_by_role("link", name="Results Chevron Dropdown").click()
        page.wait_for_timeout(2000)
        page.get_by_role("button", name="All").click()
        page.wait_for_timeout(2000)
        page.get_by_label("All").get_by_role("link", name="Flag of United States of America Las Vegas").click()
        page.wait_for_timeout(4000)
        page.get_by_role("button", name="Race Result").click()
        page.wait_for_timeout(5000)
        page.get_by_role("link", name="Qualifying").click()
        page.wait_for_timeout(5000)
        html = page.inner_html("#results-table")
        soup = BeautifulSoup(html, "html.parser")

        headers = [th.get_text(strip=True) for th in soup.select("thead th")]

        rows = []
        for tr in soup.select("tbody tr"):
            cells = [td.get_text(strip=True) for td in tr.select("td")]
            rows.append(cells)

        df = pd.DataFrame(rows, columns=headers)

        context.close()
        browser.close()
        return df


def scrape_grid(headless: bool = True) -> pd.DataFrame:
    """Public helper compatible with the Streamlit UI: runs the scraper and returns a DataFrame.

    Keeps the front-end simple: the UI imports `scrape_grid` and uses its returned DataFrame.
    """
    # Keep debug artifacts beside the app for easier diagnosis in deployments
    debug_dir = Path(__file__).resolve().parents[0] / 'scrape_debug'
    try:
        debug_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass

    def _write_debug(df_or_none, source, exc=None):
        ts = datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')
        try:
            meta_path = debug_dir / f'meta_{ts}.txt'
            with open(meta_path, 'w') as f:
                f.write(f"source={source}\nrows={int(df_or_none.shape[0]) if df_or_none is not None else 0}\n")
                if exc:
                    f.write('\nEXCEPTION:\n')
                    f.write(''.join(traceback.format_exception(None, exc, exc.__traceback__)))
            if df_or_none is not None:
                df_path = debug_dir / f'df_{source}_{ts}.csv'
                try:
                    df_or_none.to_csv(df_path, index=False)
                except Exception:
                    pass
        except Exception:
            pass

    try:
        df = _scrape_with_playwright(headless=headless)
        _write_debug(df, 'playwright')
        try:
            df.to_csv('qualifying_results_Vegas.csv', index=False)
        except Exception:
            pass
        return df
    except Exception as e:
        _write_debug(None, 'playwright_error', exc=e)
        raise


if __name__ == '__main__':
    df = scrape_grid(headless=True)
    print(df)
