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

# 2. Signal A: Google News RSS (Overall Brand + Key Partner Schools & Teams)
# Format -> "entity_slug": "Google News search query"
GOOGLE_NEWS_FEEDS = {
    "brand_overall": '"Operation Hat Trick"',
    "oht_awards": '"Operation Hat Trick" ("Excellence in Service" OR "award")',
    "penn_state": '"Operation Hat Trick" "Penn State"',
    "kentucky": '"Operation Hat Trick" "Kentucky"',
    "florida_state": '"Operation Hat Trick" "Florida State"',
    "michigan_state": '"Operation Hat Trick" "Michigan State"',
    "clemson": '"Operation Hat Trick" "Clemson"',
    "auburn": '"Operation Hat Trick" "Auburn"',
    "arizona": '"Operation Hat Trick" "Arizona"',
    "unh": '"Operation Hat Trick" ("New Hampshire" OR "UNH")',
    "nhl_bruins": '("Operation Hat Trick" OR "OHT") "Bruins"',
}

for entity_name, search_query in GOOGLE_NEWS_FEEDS.items():
    try:
        encoded = quote_plus(search_query)
        rss_url = f"https://news.google.com/rss/search?q={encoded}&hl=en-US&gl=US&ceid=US:en"
        feed = feedparser.parse(rss_url)
        count = len(feed.entries)
        print(f"Google News [{entity_name}]: {count} entries")

        rows_to_insert.append({
            "source": "google_news",
            "entity": entity_name,
            "metric_name": "rss_mentions",
            "metric_value": count,
            "url": rss_url
        })
    except Exception as e:
        print(f"Google News [{entity_name}] error: {e}")

# 3. Signal B: Reddit Mentions RSS (Graceful fallback if unavailable)
reddit_query = quote_plus('"Operation Hat Trick" OR "OHT hat"')
reddit_rss_url = f"https://www.reddit.com/search.rss?q={reddit_query}&sort=new"
try:
    reddit_resp = requests.get(
        reddit_rss_url,
        headers={"User-Agent": "oht-brand-radar/1.0 (nonprofit research tracker)"},
        timeout=15
    )
    print(f"Reddit HTTP status: {reddit_resp.status_code}")
    if reddit_resp.status_code == 200 and "<entry>" in reddit_resp.text:
        reddit_feed = feedparser.parse(reddit_resp.text)
        reddit_count = len(reddit_feed.entries)
        print(f"Reddit [brand_overall]: {reddit_count} entries")
        rows_to_insert.append({
            "source": "reddit",
            "entity": "brand_overall",
            "metric_name": "rss_mentions",
            "metric_value": reddit_count,
            "url": reddit_rss_url
        })
    else:
        print("Reddit RSS skipped (unavailable or returned no entries).")
except Exception as e:
    print(f"Reddit RSS fetch error: {e}")

# 4. Signal C: Fanatics OHT Visibility Snapshot (via ZenRows mode="auto")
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

# 5. Write all collected signals to Supabase
if rows_to_insert:
    response = supabase.table("oht_signals").insert(rows_to_insert).execute()
    print(f"Inserted {len(rows_to_insert)} rows into oht_signals.")
