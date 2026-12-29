"""Send price alerts to Telegram. Runs after main.py, once the site has the new prices."""
import json
import os
import sys
from pathlib import Path

import requests

from analysis import price_line

DATA = Path(__file__).parent / "docs" / "data.json"


def message(data, started_by_hand, repository):
    """The text to send, or None. A run started by hand always sends the current prices."""
    parts = list(data["alerts"])
    if started_by_hand:
        parts += [f"{material}: {price_line(now)} ({now['change']:+.1f}%)" for material, now in data["latest"].items()]
    if not parts:
        return None
    if repository:
        owner, name = repository.split("/")
        parts.append(f"https://{owner}.github.io/{name}/")
    return "\n\n".join(parts)


def send(text, token, chat):
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat, "text": text}, timeout=30
        )
    except requests.RequestException as e:  # the full error would print the token
        sys.exit(f"Telegram could not be reached: {type(e).__name__}")
    if not r.ok:
        sys.exit(f"Telegram refused the message: {r.json().get('description')}")


def main():
    started_by_hand = os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch"
    text = message(json.loads(DATA.read_text()), started_by_hand, os.getenv("GITHUB_REPOSITORY"))
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not text:
        print("No new big moves, so there is nothing to send.")
    elif not (token and chat):
        print(f"Telegram is not set up. The message would be:\n\n{text}")
    else:
        send(text, token, chat)
        print("Sent to Telegram.")


if __name__ == "__main__":
    main()
