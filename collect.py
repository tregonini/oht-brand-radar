import os
import re
import requests
import feedparser
from datetime import datetime, timezone
from urllib.parse import quote_plus
from supabase import create_client

# 1. Connect to Supabase
supabase = create_client(
    os.environ["SUPABASE_URL"].strip(),
    os.environ["SUPABASE_SERVICE_KEY"].strip()
)

rows_to_insert = []

# 2. Signal A: Google News RSS — Core Brand, Viral Partners, CLC Grant Leaders & Warriors Cluster
GOOGLE_NEWS_FEEDS = {
    # Core Brand & Awards
    "brand_overall": '"Operation Hat Trick"',
    "oht_awards": '"Operation Hat Trick" ("Excellence in Service" OR "award")',
    # Viral Social Partners (Oct '26 Report)
    "unc_charlotte": '("Operation Hat Trick" OR "OHT") ("UNC Charlotte" OR "49ers" OR "Niners")',
    "nebraska": '"Operation Hat Trick" "Nebraska"',
    "cincinnati": '("Operation Hat Trick" OR "OHT") ("Cincinnati" OR "Bearcats")',
    # Major CLC / Multi-Year Grant Partners
    "texas_am": '"Operation Hat Trick" "Texas A&M"',
    "virginia_tech": '"Operation Hat Trick" "Virginia Tech"',
    "michigan_state": '"Operation Hat Trick" "Michigan State"',
    "arizona": '"Operation Hat Trick" "Arizona"',
    "clemson": '"Operation Hat Trick" "Clemson"',
    "alabama": '"Operation Hat Trick" "Alabama"',
    "western_michigan": '"Operation Hat Trick" "Western Michigan"',
    "unh": '"Operation Hat Trick" ("New Hampshire" OR "UNH")',
    "nhl_bruins": '("Operation Hat Trick" OR "OHT") "Bruins"',
    # Warriors Hockey Cluster (7 FY '27 grants)
    "warriors_hockey": '"Operation Hat Trick" "Warriors Hockey"',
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

# 3. Signal B: White-Space Target States Expansion Radar (9 states to seek)
EXPANSION_STATES = {
    "state_de": '"Operation Hat Trick" ("Delaware" OR "Blue Hens")',
    "state_hi": '"Operation Hat Trick" ("Hawaii" OR "Rainbow Warriors")',
    "state_nv": '"Operation Hat Trick" ("Nevada" OR "UNLV" OR "Wolf Pack")',
    "state_nm": '"Operation Hat Trick" ("New Mexico" OR "Lobos")',
    "state_oh": '"Operation Hat Trick" ("Ohio" OR "Ohio State" OR "Buckeyes")',
    "state_or": '"Operation Hat Trick" ("Oregon" OR "Ducks" OR "Beavers")',
    "state_ri": '"Operation Hat Trick" ("Rhode Island" OR "URI")',
    "state_sd": '"Operation Hat Trick" ("South Dakota" OR "Jackrabbits")',
    "state_wv": '"Operation Hat Trick" ("West Virginia" OR "Mountaineers")',
}

for state_slug, search_query in EXPANSION_STATES.items():
    try:
        encoded = quote_plus(search_query)
        rss_url = f"https://news.google.com/rss/search?q={encoded}&hl=en-US&gl=US&ceid=US:en"
        feed = feedparser.parse(rss_url)
        count = len(feed.entries)
        print(f"Expansion Radar [{state_slug}]: {count} entries")

        rows_to_insert.append({
            "source": "expansion_radar",
            "entity": state_slug,
            "metric_name": "rss_mentions",
            "metric_value": count,
            "url": rss_url
        })
    except Exception as e:
        print(f"Expansion Radar [{state_slug}] error: {e}")

# 4. Signal C: Fanatics OHT Visibility Snapshot (Daily via ZenRows mode="auto")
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
    print("======================")

    clean_text = re.sub(r"<[^>]+>", " ", text)
    clean_text = re.sub(r"\s+", " ", clean_text)

    sold_matches = [int(n) for n in re.findall(r"(\d+)\+?\s*(?:sold|bought)\s*(?:today|in the last)", clean_text)]
    cart_raw = re.findall(r"(?:in\s+(\d+)\+?\s*carts?|(\d+)\+?\s*(?:people|shoppers).*?cart)", clean_text)
    cart_matches = [int(a or b) for a, b in cart_raw]
    low_stock_count = len(re.findall(r"only\s+\d+\s+left|almost\s+gone", clean_text))

    rows_to_insert.extend([
        {"source": "fanatics", "entity": "brand_overall", "metric_name": "sold_today_badges", "metric_value": sum(sold_matches), "url": fanatics_url},
        {"source": "fanatics", "entity": "brand_overall", "metric_name": "in_carts_badges", "metric_value": sum(cart_matches), "url": fanatics_url},
        {"source": "fanatics", "entity": "brand_overall", "metric_name": "low_stock_items", "metric_value": low_stock_count, "url": fanatics_url},
    ])
except Exception as e:
    print(f"Fanatics API fetch error: {e}")

# 5. Signal D: Lids Weekly Check (Sundays only — protects ZenRows credits)
if datetime.now(timezone.utc).weekday() == 6:  # 6 = Sunday
    lids_url = "https://www.lids.com/?query=OHT"
    try:
        lids_resp = requests.get(
            "https://api.zenrows.com/v1/",
            params={
                "apikey": os.environ["ZENROWS_API_KEY"].strip(),
                "url": lids_url,
                "mode": "auto",
                "proxy_country": "us",
                "wait": "5000",
            },
            timeout=180,
        )
        lids_text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", lids_resp.text.lower()))
        print(f"=== LIDS WEEKLY DEBUG === HTTP {lids_resp.status_code} | Len {len(lids_resp.text)}")

        lids_sold = [int(n) for n in re.findall(r"(\d+)\+?\s*(?:sold|bought)\s*(?:today|in the last)", lids_text)]
        lids_cart_raw = re.findall(r"(?:in\s+(\d+)\+?\s*carts?|(\d+)\+?\s*(?:people|shoppers).*?cart)", lids_text)
        lids_carts = [int(a or b) for a, b in lids_cart_raw]

        rows_to_insert.extend([
            {"source": "lids", "entity": "brand_overall", "metric_name": "sold_today_badges", "metric_value": sum(lids_sold), "url": lids_url},
            {"source": "lids", "entity": "brand_overall", "metric_name": "in_carts_badges", "metric_value": sum(lids_carts), "url": lids_url},
        ])
    except Exception as e:
        print(f"Lids weekly fetch error: {e}")
else:
    print("Lids weekly check skipped (runs Sundays only to conserve ZenRows credits).")

# 6. Write all collected signals to Supabase
if rows_to_insert:
    response = supabase.table("oht_signals").insert(rows_to_insert).execute()
    print(f"Inserted {len(rows_to_insert)} rows into oht_signals.")
