import os
import re
import feedparser
from urllib.parse import quote_plus
from supabase import create_client
from playwright.sync_api import sync_playwright

# 1. Connect to Supabase
supabase = create_client(
    os.environ["SUPABASE_URL"].strip(),
    os.environ["SUPABASE_SERVICE_KEY"].strip()
)

rows_to_insert = []

# 2. Signal A: Google News RSS (Free, no API key needed)
query = quote_plus('"Operation Hat Trick"')
rss_url = f"https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"
feed = feedparser.parse(rss_url)

rows_to_insert.append({
    "source": "google_news",
    "entity": "brand_overall",
    "metric_name": "rss_mentions",
    "metric_value": len(feed.entries),
    "url": rss_url
})

# 3. Signal B: Fanatics OHT Visibility Snapshot (Playwright)
fanatics_url = "https://www.fanatics.com/?query=OHT&_ref=p-XLP:m-SEARCH"
try:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )
        page.goto(fanatics_url, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(4000)  # allow dynamic badges to render
        text = page.inner_text("body").lower()
        browser.close()

    # Count urgency badges like "12 sold today" or "in 5 carts"
    sold_matches = [int(n) for n in re.findall(r"(\d+)\s+sold\s+today", text)]
    cart_matches = [int(n) for n in re.findall(r"in\s+(\d+)\s+carts?", text)]
    low_stock_count = len(re.findall(r"only\s+\d+\s+left", text))

    rows_to_insert.extend([
        {
            "source": "fanatics",
            "entity": "brand_overall",
            "metric_name": "sold_today_badges",
            "metric_value": sum(sold_matches),
            "url": fanatics_url
        },
        {
            "source": "fanatics",
            "entity": "brand_overall",
            "metric_name": "in_carts_badges",
            "metric_value": sum(cart_matches),
            "url": fanatics_url
        },
        {
            "source": "fanatics",
            "entity": "brand_overall",
            "metric_name": "low_stock_items",
            "metric_value": low_stock_count,
            "url": fanatics_url
        }
    ])
except Exception as e:
    print(f"Fanatics snapshot skipped/blocked: {e}")

# 4. Write all collected signals to Supabase
if rows_to_insert:
    response = supabase.table("oht_signals").insert(rows_to_insert).execute()
    print(f"Inserted {len(rows_to_insert)} rows into oht_signals.")
