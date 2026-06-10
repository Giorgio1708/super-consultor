import asyncio
import logging
import os

from dotenv import load_dotenv
from telegram.ext import Application, CallbackQueryHandler, MessageHandler, filters

from bot.group_config import init_db
from bot.handlers import handle_callback, handle_message, handle_new_member

load_dotenv(override=True)

logging.basicConfig(
    format="%(asctime)s | %(name)s | %(levelname)s | %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)


def main() -> None:
    # Python 3.12+ ya no auto-crea el event loop — hay que crearlo explícitamente
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    init_db()

    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN no está configurado en .env")

    app = (
        Application.builder()
        .token(token)
        .concurrent_updates(True)
        .build()
    )

    # Recibe todos los mensajes de texto en grupos; el handler decide internamente
    # si responder (pregunta detectada o bot etiquetado) o ignorar (staff / no es pregunta)
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND & filters.ChatType.GROUPS,
            handle_message,
        )
    )

    # Mensaje de bienvenida al ser agregado a un grupo
    app.add_handler(
        MessageHandler(
            filters.StatusUpdate.NEW_CHAT_MEMBERS,
            handle_new_member,
        )
    )

    app.add_handler(CallbackQueryHandler(handle_callback))

    logger.info("Super Consultor iniciado. Modo auto-detección de preguntas activo.")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
