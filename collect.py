import os
import re
import requests
import feedparser
from urllib.parse import quote_plus
from supabase import create_client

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

# 3. Signal B: Fanatics OHT Visibility Snapshot (via ZenRows mode="auto")
fanatics_url = "https://www.fanatics.com/?query=OHT&_ref=p-XLP:m-SEARCH"
try:
    resp = requests.get(
        "https://api.zenrows.com/v1/",
        params={
            "apikey": os.environ["ZENROWS_API_KEY"].strip(),
            "url": fanatics_url,
            "mode": "auto",
            "proxy_country": "us",
            "wait": "5000",
        },
        timeout=180,
    )
    text = resp.text.lower()
    print("=== FANATICS DEBUG ===")
    print("HTTP status:", resp.status_code, "| Body length:", len(text))
    print("Preview:", text[:400].replace("\n", " | "))
    print("======================")

    # Strip HTML tags so split text like "<span>12</span> sold today" reads cleanly
    clean_text = re.sub(r"<[^>]+>", " ", text)
    clean_text = re.sub(r"\s+", " ", clean_text)

    # Print sample snippets to verify exact badge wording
    print("Sold snippets:", re.findall(r".{0,25}(?:sold today|bought).{0,25}", clean_text)[:5])
    print("Cart snippets:", re.findall(r".{0,25}in \d+.*?cart.{0,25}", clean_text)[:5])
    print("Low stock snippets:", re.findall(r".{0,20}(?:only \d+ left|almost gone).{0,20}", clean_text)[:5])

    # Run regex against the cleaned text
    sold_matches = [int(n) for n in re.findall(r"(\d+)\+?\s*(?:sold|bought)\s*(?:today|in the last)", clean_text)]
    cart_raw = re.findall(r"(?:in\s+(\d+)\+?\s*carts?|(\d+)\+?\s*(?:people|shoppers).*?cart)", clean_text)
    cart_matches = [int(a or b) for a, b in cart_raw]
    low_stock_count = len(re.findall(r"only\s+\d+\s+left|almost\s+gone", clean_text))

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
        },
    ])
except Exception as e:
    print(f"Fanatics API fetch error: {e}")

# 4. Write all collected signals to Supabase
if rows_to_insert:
    response = supabase.table("oht_signals").insert(rows_to_insert).execute()
    print(f"Inserted {len(rows_to_insert)} rows into oht_signals.")
