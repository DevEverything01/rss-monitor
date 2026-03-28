#!/usr/bin/env python3
import json
import time
import logging
import hashlib
import signal
import sys
from pathlib import Path
from datetime import datetime, timezone

import feedparser
import requests

BASE_DIR = Path(__file__).parent
CONFIG_PATH = BASE_DIR / "config.json"
SENT_DB_PATH = BASE_DIR / "sent.json"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("rss_monitor")

running = True


def signal_handler(sig, frame):
    global running
    log.info("Received stop signal, shutting down...")
    running = False


signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)


def load_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def load_sent_db():
    if SENT_DB_PATH.exists():
        with open(SENT_DB_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_sent_db(db):
    with open(SENT_DB_PATH, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2)


def item_id(entry):
    guid = entry.get("id") or entry.get("link") or entry.get("title", "")
    return hashlib.md5(guid.encode("utf-8")).hexdigest()


def match_keywords(text, keywords):
    if not keywords:
        return True
    text_lower = text.lower()
    return any(kw.lower() in text_lower for kw in keywords)


def match_categories(entry, allowed_categories):
    if not allowed_categories:
        return True
    entry_cats = [
        t.get("term", "").lower()
        for t in entry.get("tags", [])
    ]
    return any(c.lower() in entry_cats for c in allowed_categories)


def send_telegram(bot_token, chat_id, text):
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": False,
    }
    try:
        resp = requests.post(url, json=payload, timeout=15)
        if resp.status_code != 200:
            log.error("TG send failed [%s]: %s", resp.status_code, resp.text)
            return False
        return True
    except Exception as e:
        log.error("TG send error: %s", e)
        return False


def format_message(feed_name, entry):
    title = entry.get("title", "No Title")
    link = entry.get("link", "")
    author = entry.get("author", "")
    cats = [t.get("term", "") for t in entry.get("tags", [])]
    cat_str = " | ".join(cats) if cats else ""

    lines = []
    lines.append(f"<b>📢 {feed_name}</b>")
    if cat_str:
        lines.append(f"[{cat_str}]")
    lines.append(f"<b>{title}</b>")
    if author:
        lines.append(f"👤 {author}")
    if link:
        lines.append(f'🔗 <a href="{link}">查看原文</a>')
    return "\n".join(lines)


def fetch_feed(url):
    try:
        resp = requests.get(url, timeout=20, headers={
            "User-Agent": "Mozilla/5.0 (compatible; RSSMonitor/1.0)"
        })
        resp.raise_for_status()
        return feedparser.parse(resp.content)
    except Exception as e:
        raise RuntimeError(f"HTTP fetch failed: {e}")


def check_feed(feed_cfg, tg_cfg, sent_db):
    name = feed_cfg["name"]
    url = feed_cfg["url"]
    keywords = feed_cfg.get("keywords", [])
    categories = feed_cfg.get("categories", [])

    log.info("Checking feed: %s", name)
    try:
        feed = fetch_feed(url)
    except Exception as e:
        log.error("Failed to fetch %s: %s", name, e)
        return 0

    if feed.bozo and not feed.entries:
        log.warning("Feed %s parse error: %s", name, feed.bozo_exception)
        return 0

    feed_key = hashlib.md5(url.encode()).hexdigest()
    if feed_key not in sent_db:
        sent_db[feed_key] = []

    sent_ids = set(sent_db[feed_key])
    new_count = 0

    for entry in reversed(feed.entries):
        eid = item_id(entry)
        if eid in sent_ids:
            continue

        if not match_categories(entry, categories):
            sent_ids.add(eid)
            continue

        title = entry.get("title", "")
        desc = entry.get("summary", "")
        search_text = f"{title} {desc}"

        if not match_keywords(search_text, keywords):
            sent_ids.add(eid)
            continue

        msg = format_message(name, entry)
        if tg_cfg["bot_token"] and tg_cfg["chat_id"]:
            if send_telegram(tg_cfg["bot_token"], tg_cfg["chat_id"], msg):
                log.info("Sent: %s", title[:60])
                new_count += 1
                time.sleep(0.5)
            else:
                log.warning("Failed to send: %s", title[:60])
                continue
        else:
            log.info("[DRY RUN] %s", title[:60])
            new_count += 1

        sent_ids.add(eid)

    sent_db[feed_key] = list(sent_ids)[-2000:]
    return new_count


def cleanup_sent_db(sent_db, max_per_feed=2000):
    for key in sent_db:
        if len(sent_db[key]) > max_per_feed:
            sent_db[key] = sent_db[key][-max_per_feed:]


def main():
    config = load_config()
    tg_cfg = config["telegram"]
    interval = config.get("check_interval", 120)

    if not tg_cfg["bot_token"] or not tg_cfg["chat_id"]:
        log.warning("TG bot_token/chat_id not set, running in DRY RUN mode")

    log.info("RSS Monitor started. Interval: %ds", interval)
    log.info("Feeds: %s", ", ".join(f["name"] for f in config["feeds"] if f.get("enabled", True)))

    sent_db = load_sent_db()

    first_run = not SENT_DB_PATH.exists() or all(len(v) == 0 for v in sent_db.values())
    if first_run:
        log.info("First run detected, marking existing items as seen...")
        for feed_cfg in config["feeds"]:
            if not feed_cfg.get("enabled", True):
                continue
            try:
                feed = fetch_feed(feed_cfg["url"])
                feed_key = hashlib.md5(feed_cfg["url"].encode()).hexdigest()
                sent_db[feed_key] = [item_id(e) for e in feed.entries]
                log.info("Marked %d items as seen for %s", len(feed.entries), feed_cfg["name"])
            except Exception as e:
                log.error("Error on first run for %s: %s", feed_cfg["name"], e)
        save_sent_db(sent_db)
        log.info("First run complete, will only notify new items from now on.")

    while running:
        config = load_config()
        tg_cfg = config["telegram"]

        total = 0
        for feed_cfg in config["feeds"]:
            if not feed_cfg.get("enabled", True):
                continue
            total += check_feed(feed_cfg, tg_cfg, sent_db)

        cleanup_sent_db(sent_db)
        save_sent_db(sent_db)

        if total > 0:
            log.info("Sent %d new items this round", total)

        for _ in range(interval):
            if not running:
                break
            time.sleep(1)

    log.info("RSS Monitor stopped.")


if __name__ == "__main__":
    main()
