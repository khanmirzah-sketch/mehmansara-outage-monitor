import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

TEHRAN = ZoneInfo("Asia/Tehran")
SOURCE_URL = "https://mazandbot.ir/ghaemshahr"
REPO = os.environ.get("GITHUB_REPOSITORY", "khanmirzah-sketch/mehmansara-outage-monitor")
STATE_PATH = "state/sent.json"
HEADERS = {"User-Agent": "MehmansaraOutageMonitor/1.0 (+https://github.com/" + REPO + ")"}


def normalize(value: str) -> str:
    value = value.replace("ي", "ی").replace("ك", "ک")
    value = value.replace("ۀ", "ه").replace("ة", "ه")
    value = re.sub(r"\s+", " ", value).strip()
    return value


def is_target(address: str) -> bool:
    text = normalize(address)
    if "کوی مهمانسرا" in text or "خیابان مهمانسرا" in text:
        return True
    has_20m = bool(re.search(r"(?:۲۰|20)\s*متری\s*مهمانسرا", text))
    return has_20m and "خیابان ساری" in text and "نبش مهمانسرا" in text


def fetch_events():
    response = requests.get(SOURCE_URL, headers=HEADERS, timeout=35)
    response.raise_for_status()
    if len(response.text) < 5000:
        raise RuntimeError("Source page is unexpectedly short; refusing to interpret it as an empty schedule.")

    soup = BeautifulSoup(response.text, "html.parser")
    articles = soup.select("article.ev")
    if not articles:
        raise RuntimeError("No outage records found; source structure may have changed.")

    events = []
    for article in articles:
        address_node = article.select_one(".ev-addr")
        start_raw = article.get("data-start")
        end_raw = article.get("data-end")
        day = normalize(article.get("data-day", ""))
        if not address_node or not start_raw or not end_raw or not day:
            continue
        address = normalize(address_node.get_text(" ", strip=True))
        try:
            start_ts, end_ts = int(start_raw), int(end_raw)
        except (TypeError, ValueError):
            continue
        if not address or end_ts <= start_ts:
            continue
        if is_target(address):
            events.append({
                "day": day,
                "address": address,
                "start": start_ts,
                "end": end_ts,
                "start_text": datetime.fromtimestamp(start_ts, TEHRAN).strftime("%H:%M"),
                "end_text": datetime.fromtimestamp(end_ts, TEHRAN).strftime("%H:%M"),
            })

    unique = {}
    for event in events:
        key = f'{event["day"]}|{event["start"]}|{event["end"]}|{event["address"]}'
        unique[key] = event
    return list(unique.values()), len(articles)


def load_state(token):
    url = f"https://api.github.com/repos/{REPO}/contents/{STATE_PATH}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    response = requests.get(url, headers=headers, timeout=25)
    if response.status_code == 404:
        return {"sent": []}, None, headers, url
    response.raise_for_status()
    payload = response.json()
    raw = base64_decode(payload["content"])
    state = json.loads(raw)
    if not isinstance(state, dict) or not isinstance(state.get("sent"), list):
        raise RuntimeError("Stored state file has an invalid format.")
    return state, payload["sha"], headers, url


def base64_decode(content):
    import base64
    return base64.b64decode(content).decode("utf-8")


def save_state(state, sha, headers, url):
    import base64
    content = json.dumps(state, ensure_ascii=False, indent=2) + "\n"
    payload = {
        "message": "chore: update outage notification state",
        "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
        "branch": "main",
    }
    if sha:
        payload["sha"] = sha
    response = requests.put(url, headers=headers, json=payload, timeout=25)
    if response.status_code == 409:
        raise RuntimeError("State update conflict; state was not overwritten.")
    response.raise_for_status()


def send_bale(token, chat_id, message):
    url = f"https://tapi.bale.ai/bot{token}/sendMessage"
    try:
        response = requests.post(
            url,
            json={"chat_id": chat_id, "text": message, "disable_web_page_preview": True},
            timeout=30,
        )
    except requests.RequestException as exc:
        raise RuntimeError(f"Bale sendMessage transport error ({type(exc).__name__}).") from None
    if response.status_code >= 400:
        raise RuntimeError(f"Bale sendMessage returned HTTP {response.status_code}.")
    result = response.json()
    if result.get("ok") is not True:
        raise RuntimeError(f"Bale API rejected sendMessage: {result.get('description', 'unknown error')}")


def main():
    manual_mode = "--manual" in sys.argv[1:]
    events, total = fetch_events()
    now = int(datetime.now(timezone.utc).timestamp())
    upcoming = [event for event in events if event["end"] > now]

    print(f"Source records checked: {total}")
    print(f"Target-area upcoming records: {len(upcoming)}")
    for event in upcoming:
        print(f'- {event["day"]} | {event["start_text"]}-{event["end_text"]} | {event["address"]}')

    bot_token = os.environ.get("BALE_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("BALE_CHAT_ID", "").strip()
    gh_token = os.environ.get("GH_TOKEN", "").strip()
    if not bot_token or not chat_id or not gh_token:
        print("DRY RUN: required secrets are not configured. No messages sent and state not changed.")
        return

    # A manual /check always re-sends every currently upcoming target-area
    # record, independent of deduplication state. It never changes sent.json.
    if manual_mode:
        if upcoming:
            lines = ["🔎 گزارش بررسی دستی — رکوردهای فعلی محدوده کوی مهمانسرا", ""]
            for event in sorted(upcoming, key=lambda item: (item["start"], item["address"])):
                lines.extend([
                    f'📅 {event["day"]}',
                    f'🕘 ساعت قطع: {event["start_text"]}',
                    f'🕚 ساعت وصل: {event["end_text"]}',
                    f'📍 {event["address"]}',
                    "",
                ])
            lines.append(f"منبع: {SOURCE_URL}")
            send_bale(bot_token, chat_id, "\n".join(lines).strip())
            print(f"Manual target records sent: {len(upcoming)}.")
        else:
            send_bale(
                bot_token,
                chat_id,
                "🔎 گزارش بررسی دستی\n\nدر حال حاضر هیچ رکوردِ آینده‌ای برای محدوده هدف در جدول پیدا نشد.\n"
                f"منبع: {SOURCE_URL}",
            )
            print("Manual empty-result notice sent.")
        return

    state, sha, headers, state_url = load_state(gh_token)
    sent = set(state["sent"])
    fresh = []
    for event in upcoming:
        raw_key = f'{event["day"]}|{event["start"]}|{event["end"]}|{event["address"]}'
        key = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
        if key not in sent:
            fresh.append((key, event))

    if not fresh:
        print("No new or changed target-area outage records.")
        return

    lines = ["🔌 برنامه خاموشی برق — محدوده کوی مهمانسرا", ""]
    for _, event in fresh:
        lines.extend([
            f'📅 {event["day"]}',
            f'🕘 ساعت قطع: {event["start_text"]}',
            f'🕚 ساعت وصل: {event["end_text"]}',
            f'📍 {event["address"]}',
            "",
        ])
    lines.append(f"منبع: {SOURCE_URL}")
    send_bale(bot_token, chat_id, "\n".join(lines).strip())

    sent.update(key for key, _ in fresh)
    state = {"sent": sorted(sent)[-500:]}
    save_state(state, sha, headers, state_url)
    print(f"Sent one Bale message containing {len(fresh)} new target-area record(s).")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"MONITOR ERROR: {exc}", file=sys.stderr)
        raise
