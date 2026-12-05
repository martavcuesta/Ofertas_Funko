import argparse
import getpass
import json
import os
import re
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


CHOLLOMETRO = "https://www.chollometro.com"
CATEGORY = f"{CHOLLOMETRO}/categorias/funkos"
LATEST = (f"{CHOLLOMETRO}/nuevos", f"{CHOLLOMETRO}/nuevos?page=2")
STATE = Path(__file__).with_name("estado.json")
FUNKO = re.compile(r"\bfunkos?\b", re.IGNORECASE)


class DealList(HTMLParser):
    def __init__(self):
        super().__init__()
        self.threads = {}

    def handle_starttag(self, tag, attrs):
        data = dict(attrs).get("data-vue3")
        if not data or '"ThreadMainListItemNormalizer"' not in data:
            return
        card = json.loads(data)
        if card["name"] == "ThreadMainListItemNormalizer":
            thread = card["props"]["thread"]
            self.threads[str(thread["threadId"])] = thread


def request(request, service):
    try:
        with urlopen(request, timeout=20) as response:
            body = response.read(4_000_001)
    except HTTPError as error:
        raise RuntimeError(f"{service} devolvió HTTP {error.code}.") from None
    except (URLError, TimeoutError, OSError):
        raise RuntimeError(f"No se pudo conectar con {service}.") from None
    if len(body) > 4_000_000:
        raise RuntimeError(f"La respuesta de {service} supera el tamaño esperado.")
    return body


def list_threads(url):
    page = DealList()
    page.feed(request(Request(url, headers={
        "User-Agent": "FunkoChollosMonitor/1.0",
        "Accept": "text/html",
        "Accept-Language": "es-ES,es;q=0.9",
    }), "Chollometro").decode("utf-8"))
    if not page.threads:
        raise RuntimeError(f"Chollometro no devolvió tarjetas de ofertas en {url}.")
    return page.threads


def available(thread, now):
    start = (thread.get("startDate") or {}).get("timestamp")
    end = (thread.get("endDate") or {}).get("timestamp")
    return (
        thread["type"] == "Deal"
        and thread["status"] == "Activated"
        and not (thread["isExpired"] or thread["isGone"])
        and (not start or start <= now)
        and (not end or end > now)
    )


def find_deals(now):
    category = list_threads(CATEGORY)
    matches = category.copy()
    for url in LATEST:
        for deal_id, thread in list_threads(url).items():
            if deal_id in category or FUNKO.search(thread["title"]):
                matches[deal_id] = thread
    return sorted(
        ((deal_id, thread) for deal_id, thread in matches.items() if available(thread, now)),
        key=lambda deal: (deal[1]["publishedAt"], int(deal[0])),
    )


def message(deal_id, thread):
    title = thread["title"]
    slug = quote(thread["titleSlug"], safe="-")
    lines = [f"🛍️ {title}"]
    price = thread.get("price")
    if isinstance(price, (int, float)) and price > 0:
        amount = f"{price:.2f}".replace(".", ",")
        lines.append(f"💶 {amount} €")
    store = (thread.get("merchant") or {}).get("merchantName")
    if store:
        lines.append(f"🏪 {store}")
    lines.append(f"{CHOLLOMETRO}/ofertas/{slug}-{deal_id}")
    return "\n".join(lines)


def telegram(method, payload, token=None):
    token = (token or os.environ.get("TELEGRAM_BOT_TOKEN", "")).strip()
    if not re.fullmatch(r"\d+:[A-Za-z0-9_-]+", token):
        raise RuntimeError("Configura TELEGRAM_BOT_TOKEN con el token de BotFather.")
    req = Request(
        f"https://api.telegram.org/bot{token}/{method}",
        json.dumps(payload).encode("utf-8"),
        {"Content-Type": "application/json"},
    )
    result = json.loads(request(req, "Telegram"))
    if not result.get("ok"):
        raise RuntimeError(f"Telegram rechazó {method}.")
    return result["result"]


def show_chat_ids():
    token = os.environ.get("TELEGRAM_BOT_TOKEN") or getpass.getpass("Token del bot: ")
    ids = set()
    for update in telegram("getUpdates", {"allowed_updates": ["message"]}, token):
        entry = update.get("message", {})
        chat = entry.get("chat", {})
        if chat.get("type") == "private" and entry.get("text", "").split()[:1] == ["/start"]:
            ids.add(chat["id"])
    if not ids:
        raise RuntimeError("Envía /start en el chat privado con el bot y vuelve a ejecutar este comando.")
    for chat_id in sorted(ids):
        print(f"ID de chat privado de Telegram: {chat_id}")


def save_state(state):
    temporary = STATE.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    temporary.replace(STATE)


def notify(deals, now):
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not re.fullmatch(r"-?\d+", chat_id):
        raise RuntimeError("Configura TELEGRAM_CHAT_ID con el ID numérico del chat.")

    if STATE.exists():
        state = json.loads(STATE.read_text(encoding="utf-8"))
        notified = set(state["notified_ids"])
        pending = [
            (deal_id, thread) for deal_id, thread in deals
            if deal_id not in notified and thread["publishedAt"] >= state["started_at"]
        ]
    else:
        state = {"started_at": now, "notified_ids": []}
        pending = deals[-1:]

    for deal_id, thread in pending:
        telegram("sendMessage", {
            "chat_id": int(chat_id),
            "text": message(deal_id, thread),
            "link_preview_options": {"is_disabled": True},
        })
        state["notified_ids"].append(deal_id)
        save_state(state)

    if not STATE.exists():
        save_state(state)
    print(f"Ofertas activas encontradas: {len(deals)}. Avisos enviados: {len(pending)}.")


def main():
    parser = argparse.ArgumentParser(description="Avisos de Funko de Chollometro")
    parser.add_argument("--modo", choices=("avisos", "comprobar_fuente", "obtener_chat_id"), default="avisos")
    args = parser.parse_args()
    try:
        if args.modo == "obtener_chat_id":
            show_chat_ids()
        else:
            now = int(time.time())
            deals = find_deals(now)
            if args.modo == "comprobar_fuente":
                print(f"Ofertas activas encontradas: {len(deals)}.")
                for deal_id, thread in reversed(deals[-5:]):
                    print(message(deal_id, thread), end="\n\n")
            else:
                notify(deals, now)
    except (RuntimeError, ValueError, KeyError, TypeError, OSError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
