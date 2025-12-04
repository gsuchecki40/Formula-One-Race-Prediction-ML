import re
import pandas as pd
from bs4 import BeautifulSoup
from playwright.sync_api import Playwright, sync_playwright, expect

import os, subprocess
os.system("playwright install --with-deps")

def _scrape_with_playwright(headless: bool = True) -> pd.DataFrame:
    """Internal scraper that returns a DataFrame of the qualifying table."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=headless)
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
    df = _scrape_with_playwright(headless=headless)
    # also write a local CSV for convenience (app expects `qualifying_results_Vegas.csv` in some places)
    try:
        df.to_csv("qualifying_results_Vegas.csv", index=False)
    except Exception:
        pass
    return df


if __name__ == '__main__':
    df = scrape_grid(headless=True)
    print(df)
