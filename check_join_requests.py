"""
Проверяет новые заявки на вступление (chat_join_request) в Telegram-канале/группе
и присылает уведомление админу в личку.

Переменные окружения (задаются в секретах GitHub Actions):
  BOT_TOKEN       — токен бота от @BotFather
  ADMIN_CHAT_ID   — твой личный chat_id (куда слать уведомления)

Оффсет (какие апдейты уже обработаны) хранится в файле offset.txt
и коммитится обратно в репозиторий workflow'ом после каждого запуска.
"""

import os
import sys
import requests

TOKEN = os.environ["BOT_TOKEN"]
ADMIN_CHAT_ID = os.environ["ADMIN_CHAT_ID"]
OFFSET_FILE = "offset.txt"
API = f"https://api.telegram.org/bot{TOKEN}"


def get_offset() -> int:
    if os.path.exists(OFFSET_FILE):
        with open(OFFSET_FILE) as f:
            content = f.read().strip()
            return int(content) if content else 0
    return 0


def save_offset(offset: int) -> None:
    with open(OFFSET_FILE, "w") as f:
        f.write(str(offset))


def main() -> None:
    offset = get_offset()

    resp = requests.get(
        f"{API}/getUpdates",
        params={
            "offset": offset,
            "timeout": 0,
            "allowed_updates": '["chat_join_request"]',
        },
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()

    if not data.get("ok"):
        print("Telegram API error:", data, file=sys.stderr)
        sys.exit(1)

    updates = data.get("result", [])
    max_update_id = offset - 1

    for update in updates:
        max_update_id = max(max_update_id, update["update_id"])

        req = update.get("chat_join_request")
        if not req:
            continue

        chat = req["chat"]
        user = req["from"]
        username = user.get("username")
        display_name = f"@{username}" if username else user.get("first_name", "без имени")

        text = (
            "🔔 Новая заявка на вступление\n"
            f"Канал: {chat.get('title', chat.get('id'))}\n"
            f"Пользователь: {display_name} (id: {user['id']})"
        )

        send = requests.post(
            f"{API}/sendMessage",
            data={"chat_id": ADMIN_CHAT_ID, "text": text},
            timeout=30,
        )
        if not send.ok:
            print("Failed to send message:", send.text, file=sys.stderr)

    if max_update_id >= offset:
        save_offset(max_update_id + 1)


if __name__ == "__main__":
    main()
