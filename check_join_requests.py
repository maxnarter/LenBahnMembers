"""
Проверяет новые заявки на вступление (chat_join_request) и уходы участников
(chat_member) из Telegram-канала/группы, присылает уведомление админу в личку.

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
            "allowed_updates": '["chat_join_request", "chat_member"]',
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

    # Статусы, которые считаем "активным участником"
    ACTIVE_STATUSES = {"member", "administrator", "creator", "restricted"}
    # Статусы, которые считаем "покинул канал"
    LEFT_STATUSES = {"left", "kicked"}

    for update in updates:
        max_update_id = max(max_update_id, update["update_id"])
        text = None

        # --- Заявка на вступление ---
        req = update.get("chat_join_request")
        if req:
            chat = req["chat"]
            user = req["from"]
            username = user.get("username")
            display_name = f"@{username}" if username else user.get("first_name", "без имени")

            text = (
                "🔔 Новая заявка на вступление\n"
                f"{chat.get('title', chat.get('id'))}\n"
                f"-"
                f"Пользователь: {display_name} (id: {user['id']})"
            )

        # --- Изменение статуса участника (в т.ч. выход из канала) ---
        member_update = update.get("chat_member")
        if member_update:
            old_status = member_update["old_chat_member"]["status"]
            new_status = member_update["new_chat_member"]["status"]

            if old_status in ACTIVE_STATUSES and new_status in LEFT_STATUSES:
                chat = member_update["chat"]
                user = member_update["new_chat_member"]["user"]
                username = user.get("username")
                display_name = f"@{username}" if username else user.get("first_name", "без имени")

                action = "покинул(а) канал" if new_status == "left" else "был(а) удалён(а) из канала"

                text = (
                    f"🚪 Участник {action}\n"
                    f"{chat.get('title', chat.get('id'))}\n"
                    f"-"
                    f"Пользователь: {display_name} (id: {user['id']})"
                )

        if not text:
            continue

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
