import base64
import json
import os
import subprocess
import sys

import requests

REPO = os.environ.get("GITHUB_REPOSITORY", "khanmirzah-sketch/mehmansara-outage-monitor")
BOT_STATE_PATH = "state/bot_updates.json"
BALE_API = "https://tapi.bale.ai/bot"
BOT_USERNAME = "Mehmansara_Outage_Bot"


def github_headers(token):
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def load_bot_state(token):
    url = f"https://api.github.com/repos/{REPO}/contents/{BOT_STATE_PATH}"
    response = requests.get(url, headers=github_headers(token), timeout=25)
    if response.status_code == 404:
        return {"offset": None}, None, url
    response.raise_for_status()
    payload = response.json()
    raw = base64.b64decode(payload["content"]).decode("utf-8")
    state = json.loads(raw)
    if not isinstance(state, dict):
        raise RuntimeError("Bot update state has an invalid format.")
    offset = state.get("offset")
    if offset is not None and not isinstance(offset, int):
        raise RuntimeError("Bot update offset has an invalid format.")
    return state, payload["sha"], url


def save_bot_state(state, sha, token, url):
    content = json.dumps(state, ensure_ascii=False, indent=2) + "\n"
    payload = {
        "message": "chore: persist Bale bot update offset",
        "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
        "branch": "main",
    }
    if sha:
        payload["sha"] = sha
    response = requests.put(url, headers=github_headers(token), json=payload, timeout=25)
    response.raise_for_status()


def bale_request(token, method, *, params=None, payload=None):
    url = f"{BALE_API}{token}/{method}"
    try:
        if payload is not None:
            response = requests.post(url, json=payload, timeout=30)
        else:
            response = requests.get(url, params=params, timeout=35)
    except requests.RequestException as exc:
        raise RuntimeError(f"Bale API {method} transport error ({type(exc).__name__}).") from None
    if response.status_code >= 400:
        raise RuntimeError(f"Bale API {method} returned HTTP {response.status_code}.")
    data = response.json()
    if data.get("ok") is not True:
        # Do not include request URLs: they contain the private bot token.
        raise RuntimeError(f"Bale API method {method} failed.")
    return data.get("result")


def send_message(token, chat_id, message):
    bale_request(token, "sendMessage", payload={"chat_id": chat_id, "text": message})


def command_name(text):
    if not isinstance(text, str):
        return None
    first = text.strip().split(maxsplit=1)[0] if text.strip() else ""
    if "@" in first:
        command, username = first.split("@", 1)
        if username.lower() != BOT_USERNAME.lower():
            return None
        first = command
    return first.lower()


def run_manual_check():
    result = subprocess.run(
        [sys.executable, "monitor.py", "--manual"],
        capture_output=True,
        text=True,
        timeout=240,
        check=False,
    )
    combined = (result.stdout or "") + "\n" + (result.stderr or "")
    if result.returncode != 0:
        print("Manual outage check failed. Inspect this workflow run's monitor logs.")
        return "⚠️ اجرای بررسی دستی با خطا مواجه شد. گزارش اجرای GitHub Actions را بررسی می‌کنم."
    if "Manual fallback record sent." in combined:
        return "✅ بررسی دستی کامل شد؛ چون رکورد تازه‌ای نبود، آخرین رکورد موجود در جدول برای اطلاع شما دوباره ارسال شد."
    if "Manual empty-result notice sent." in combined:
        return "ℹ️ بررسی دستی کامل شد؛ در جدول فعلی هیچ رکوردی برای محدودهٔ هدف پیدا نشد و همین نتیجه در پیام جداگانه ارسال شد."
    if "No new or changed target-area outage records." in combined:
        return "✅ بررسی دستی کامل شد؛ خاموشی جدید یا تغییریافته‌ای برای محدودهٔ هدف پیدا نشد."
    if "Sent one Bale message containing" in combined:
        return "✅ بررسی دستی کامل شد؛ رکورد جدید یا تغییریافته شناسایی و در پیام جداگانه ارسال شد."
    return "✅ بررسی دستی کامل شد. نتیجه در گزارش اجرای GitHub Actions ثبت شده است."


def main():
    token = os.environ.get("BALE_BOT_TOKEN", "").strip()
    allowed_chat_id = os.environ.get("BALE_CHAT_ID", "").strip()
    gh_token = os.environ.get("GH_TOKEN", "").strip()
    if not token or not allowed_chat_id or not gh_token:
        raise RuntimeError("Required Bale/GitHub secrets are not configured.")

    state, sha, state_url = load_bot_state(gh_token)
    params = {"timeout": 0}
    if state.get("offset") is not None:
        params["offset"] = state["offset"]

    updates = bale_request(token, "getUpdates", params=params) or []
    if not updates:
        print("No pending Bale bot updates.")
        return

    new_offset = state.get("offset")
    check_chats = []
    help_chats = []
    for update in updates:
        update_id = update.get("update_id")
        if isinstance(update_id, int):
            new_offset = max(new_offset or 0, update_id + 1)

        message = update.get("message") or update.get("edited_message")
        if not message:
            continue
        chat = message.get("chat") or {}
        chat_id = str(chat.get("id", ""))
        if chat_id != allowed_chat_id:
            continue

        command = command_name(message.get("text", ""))
        if command == "/check":
            check_chats.append(chat_id)
        elif command in ("/start", "/help"):
            help_chats.append(chat_id)

    for chat_id in help_chats:
        send_message(
            token,
            chat_id,
            "ربات پایش خاموشی مهمانسرا فعال است.\n"
            "برای اجرای فوری بررسی، فرمان /check را ارسال کنید.\n"
            "پایش خودکار نیز طبق برنامه در حال اجراست.",
        )

    if check_chats:
        print(f"Received {len(check_chats)} authorized /check command(s).")
        reply = run_manual_check()
        for chat_id in check_chats:
            send_message(token, chat_id, reply)

    if new_offset is not None and new_offset != state.get("offset"):
        save_bot_state({"offset": new_offset}, sha, gh_token, state_url)
        print(f"Saved Bale update offset: {new_offset}.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Never print the Bale token or a request URL.
        print(f"BOT COMMAND ERROR: {type(exc).__name__}", file=sys.stderr)
        raise
