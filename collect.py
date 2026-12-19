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

# 3. Signal B: Fanatics OHT Visibility Snapshot (Playwright + Debug)
fanatics_url = "https://www.fanatics.com/?query=OHT&_ref=p-XLP:m-SEARCH"
try:
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled"]
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 900}
        )
        page = context.new_page()
        page.goto(fanatics_url, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(6000)
        page.mouse.wheel(0, 1500)  # trigger lazy-loaded badges
        page.wait_for_timeout(2000)

        title = page.title()
        text = page.inner_text("body").lower()
        browser.close()

    # Debug output visible in GitHub Actions logs
    print("=== FANATICS DEBUG ===")
    print("Page title:", title)
    print("Body length:", len(text))
    print("Body preview (first 800 chars):", text[:800].replace("\n", " | "))
    print("======================")

    # Broader regex matching for urgency badge variations
    sold_matches = [int(n) for n in re.findall(r"(\d+)\+?\s*(?:sold|bought)\s*(?:today|in the last)", text)]
    cart_raw = re.findall(r"(?:in\s+(\d+)\+?\s*carts?|(\d+)\+?\s*(?:people|shoppers).*?cart)", text)
    cart_matches = [int(a or b) for a, b in cart_raw]
    low_stock_count = len(re.findall(r"only\s+\d+\s+left|almost\s+gone", text))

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
