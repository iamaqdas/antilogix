import json
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

NEWS_URL = "https://news.google.com/rss/search?q=news+when:1h&hl=en-US&gl=US&ceid=US:en"
GOLD_URL = "https://api.gold-api.com/price/XAU"
DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "gold_prices.json"
_LOCK = threading.Lock()


def collect_recent_news(limit: int = 10) -> list:
    """Return up to `limit` general news items published in the last 30 minutes."""
    limit = max(1, min(int(limit), 10))
    request = urllib.request.Request(NEWS_URL, headers={"User-Agent": "antilogix-market-desk"})
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = response.read()

    root = ET.fromstring(payload)
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=30)
    items = []
    for node in root.findall("./channel/item"):
        published_raw = node.findtext("pubDate") or ""
        published = parsedate_to_datetime(published_raw) if published_raw else None
        if published is None or published < cutoff:
            continue
        source = node.find("source")
        items.append({
            "title": node.findtext("title") or "",
            "link": node.findtext("link") or "",
            "source": source.text if source is not None and source.text else "",
            "published_at": published.isoformat(),
        })

    items.sort(key=lambda item: item["published_at"], reverse=True)
    return items[:limit]


def fetch_gold_quote() -> dict:
    """Read the current spot price of gold in USD per troy ounce."""
    request = urllib.request.Request(GOLD_URL, headers={"User-Agent": "antilogix-market-desk"})
    with urllib.request.urlopen(request, timeout=20) as response:
        quote = json.loads(response.read().decode())
    return {
        "symbol": quote.get("symbol", "XAU"),
        "name": quote.get("name", "Gold"),
        "price_usd": quote.get("price"),
        "quoted_at": quote.get("updatedAt"),
    }


def gold_history() -> list:
    if not DATA_PATH.exists():
        return []
    with DATA_PATH.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def record_gold_price(force: bool = False) -> dict:
    """Store one gold quote. Skip the write when the last sample is under an hour old."""
    with _LOCK:
        history = gold_history()
        now = datetime.now(timezone.utc)
        if history and not force:
            last = datetime.fromisoformat(history[-1]["recorded_at"])
            if now - last < timedelta(hours=1):
                return history[-1]

        quote = fetch_gold_quote()
        entry = {
            "recorded_at": now.isoformat(),
            "price_usd": quote["price_usd"],
            "quoted_at": quote["quoted_at"],
            "symbol": quote["symbol"],
        }
        history.append(entry)
        DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
        with DATA_PATH.open("w", encoding="utf-8") as handle:
            json.dump(history, handle, indent=2)
        return entry


def start_hourly_tracker() -> None:
    """Record gold immediately, then once per hour."""

    def _loop() -> None:
        while True:
            try:
                record_gold_price(force=True)
            except Exception as exc:
                print(f"Gold tracker error: {exc}")
            time.sleep(60 * 60)

    thread = threading.Thread(target=_loop, name="gold-hourly-tracker", daemon=True)
    thread.start()
