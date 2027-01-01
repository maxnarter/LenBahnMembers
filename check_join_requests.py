import os
import sys
import requests

TOKEN = os.environ["BOT_TOKEN"]
ADMIN_CHAT_ID = os.environ["ADMIN_CHAT_ID"]
OFFSET_FILE = "offset.txt"
API = f"https://api.telegram.org/bot{TOKEN}"

ACTIVE_STATUSES = {"member", "administrator", "creator", "restricted"}
LEFT_STATUSES = {"left", "kicked"}


def safe(e) -> str:
    # убирает токен из текста ошибки (в адресе запроса он виден)
    return str(e).replace(TOKEN, "***")


def get_offset() -> int:
    if os.path.exists(OFFSET_FILE):
        with open(OFFSET_FILE) as f:
            content = f.read().strip()
            return int(content) if content else 0
    return 0


def save_offset(offset: int) -> None:
    with open(OFFSET_FILE, "w") as f:
        f.write(str(offset))


def display(user: dict) -> str:
    username = user.get("username")
    return f"@{username}" if username else user.get("first_name", "без имени")


def build_text(update: dict):
    member_update = update.get("chat_member")
    if not member_update:
        return None

    old_status = member_update["old_chat_member"]["status"]
    new_status = member_update["new_chat_member"]["status"]
    if not (old_status in ACTIVE_STATUSES and new_status in LEFT_STATUSES):
        return None

    chat = member_update["chat"]
    user = member_update["new_chat_member"]["user"]
    action = "покинул(а) канал" if new_status == "left" else "был(а) удалён(а) из канала"

    lines = [
        f"🚪 Участник {action}",
        str(chat.get("title", chat.get("id"))),
        f"Пользователь: {display(user)} (id: {user['id']})",
    ]
    by = member_update.get("from")
    if new_status == "kicked" and by and by.get("id") != user["id"]:
        lines.append(f"Удалил(а): {display(by)}")
    return "\n".join(lines)


def main() -> None:
    offset = get_offset()

    resp = requests.get(
        f"{API}/getUpdates",
        params={
            "offset": offset,
            "timeout": 0,
            "allowed_updates": '["chat_member"]',
        },
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()

    if not data.get("ok"):
        print("Telegram API error:", data, file=sys.stderr)
        sys.exit(1)

    next_offset = offset
    for update in data.get("result", []):
        text = build_text(update)
        if text:
            send = requests.post(
                f"{API}/sendMessage",
                data={"chat_id": ADMIN_CHAT_ID, "text": text},
                timeout=30,
            )
            if not send.ok:
                print("Failed to send message:", send.status_code, send.text, file=sys.stderr)
                break  # это обновление не подтверждаем: повторим при следующем запуске
        next_offset = update["update_id"] + 1

    if next_offset > offset:
        save_offset(next_offset)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("Ошибка:", safe(e), file=sys.stderr)
        sys.exit(1)
