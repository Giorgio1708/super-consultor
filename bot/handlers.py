import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Message, Update
from telegram.constants import MessageEntityType
from telegram.ext import ContextTypes

from bot.group_config import get_consultant, is_staff_user
from bot.llm import get_answer
from bot.rag import retrieve
from bot.videos import find_exact_match, find_relevant_video

logger = logging.getLogger(__name__)

# Callback data para los botones de satisfacción
CB_YES = "feedback:yes"
CB_NO  = "feedback:no"

_KEYBOARD = InlineKeyboardMarkup(
    [[
        InlineKeyboardButton("Sí ✅", callback_data=CB_YES),
        InlineKeyboardButton("No, necesito más ayuda ❌", callback_data=CB_NO),
    ]]
)

WELCOME_MESSAGE = (
    "¡Hola! Soy el Super Consultor de Master Escala 👋\n\n"
    "Estoy aquí para resolver tus dudas del programa a cualquier hora.\n\n"
    "Escribe tu pregunta en el chat y te respondo de inmediato."
)

# Frases que típicamente INICIAN una pregunta o pedido de ayuda en español
_Q_STARTERS: tuple[str, ...] = (
    # Pronombres interrogativos
    "qué ", "qué,", "qué?",
    "cómo ", "cómo,", "cómo?", "como ",
    "cuándo ", "cuando ",
    "dónde ", "donde ",
    "cuál ", "cual ", "cuáles ", "cuales ",
    "quién ", "quien ", "quiénes ", "quienes ",
    "cuánto ", "cuanto ", "cuántos ", "cuantos ",
    "por qué ", "porqué ",
    # Preguntas indirectas frecuentes de estudiantes
    "puedo ", "podría ", "podria ", "puedes ", "pueden ",
    "debo ", "debería ", "deberia ",
    "cómo hago ", "como hago ",
    "cómo se ", "como se ",
    "alguien sabe ", "alguien puede ",
    "es posible ", "se puede ",
    "qué hago ", "que hago ", "qué pasa ", "que pasa ",
    # Expresiones de problema/necesidad
    "tengo un problema", "tengo problema",
    "tengo una duda", "tengo duda", "tengo una pregunta",
    "no me funciona", "no funciona",
    "no entiendo", "no sé ", "no se ",
    "me da error", "me sale error",
    "tuve un problema", "tuve problema",
    "necesito ayuda", "necesito saber",
    "me pueden ayudar", "me ayudan",
    # Problemas con cuentas / plataformas (muy frecuentes en dropshipping)
    "me bloquearon", "me banearon", "me suspendieron",
    "me rechazaron", "me cancelaron", "me desactivaron",
    "me cerraron", "me quitaron",
    "se me cayó", "se cayó", "se me bloqueó",
    "me cay", "me está fallando", "me está dando",
    "no me deja", "no me permite", "no me aparece",
    "me salió", "me salió un", "me aparece un",
)

# Frases que indican pregunta en CUALQUIER parte del mensaje.
# Cubren el patrón latino: saludo/contexto primero, pregunta después.
# Ejemplos: "Hola, una pregunta, puedo instalar...", "me da dudas si escalo..."
_Q_CONTAINS: tuple[str, ...] = (
    "una pregunta",
    "una duda",
    "me da duda",
    "me genera duda",
    "me aconsejar",
    "me recomiend",
    "qué me recomiend", "que me recomiend",
    "qué harías", "que harias", "qué harías", "que harias",
    "quiero saber",
    "no sé si", "no se si",
    "me avisas",
    "me pueden decir",
    "me pueden ayudar",
    "alguien me puede",
    "alguien sabe",
    # Problemas con cuentas / plataformas en medio del mensaje
    "me bloquearon", "me banearon", "me suspendieron",
    "me rechazaron", "me desactivaron", "me cerraron la cuenta",
    "cuenta bloqueada", "cuenta suspendida", "cuenta baneada",
    "no me deja", "no me permite", "no me aparece",
    "se me cayó", "se cayó la",
)


def _is_question(text: str) -> bool:
    """
    Heurístico: devuelve True si el mensaje parece una pregunta o pedido de ayuda.
    Cubre dos patrones:
      1. Mensajes que EMPIEZAN con palabra de pregunta o problema.
      2. Mensajes que contienen señal de pregunta en CUALQUIER parte
         (patrón latino: saludo/contexto + pregunta en el medio).
    """
    stripped = text.strip()
    if not stripped or len(stripped) < 8:
        return False
    # Signo de pregunta — indicador más confiable
    if "?" in stripped:
        return True
    lower = stripped.lower()
    # Patrón 1: empieza con indicador de pregunta
    for starter in _Q_STARTERS:
        if lower.startswith(starter):
            return True
    # Patrón 2: señal de pregunta en cualquier parte del mensaje
    for phrase in _Q_CONTAINS:
        if phrase in lower:
            return True
    return False


def _bot_is_mentioned(message: Message, bot_username: str) -> bool:
    """Devuelve True si el bot está etiquetado explícitamente en el mensaje."""
    if not message.entities:
        return False
    return any(
        e.type == MessageEntityType.MENTION
        and message.text[e.offset : e.offset + e.length].lstrip("@").lower()
            == bot_username.lower()
        for e in message.entities
    )


def _mentions_other_user(message: Message, bot_username: str) -> bool:
    """
    Devuelve True si el mensaje etiqueta a alguien que NO es el bot.
    Cubre el patrón: estudiante le escribe al consultor y el bot debe intervenir.
    """
    if not message.entities:
        return False
    return any(
        e.type == MessageEntityType.MENTION
        and message.text[e.offset : e.offset + e.length].lstrip("@").lower()
            != bot_username.lower()
        for e in message.entities
    )


# Cierre que se agrega cuando el bot responde a una pregunta dirigida al consultor
_CONSULTANT_WAITING = (
    "\n\nIgual, queda pendiente lo que te diga tu consultor cuando pueda responderte. "
    "Mientras tanto, con esta orientación puedes ir avanzando. 👍"
)


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Lógica de activación:
    1. Mensajes de usuarios staff → ignorar siempre (silenciosamente).
    2. Bot etiquetado explícitamente → responder siempre (quitar @bot del texto).
    3. Mensaje etiqueta a otro usuario (consultor) + parece pregunta → responder
       con orientación + nota "queda pendiente tu consultor".
    4. Mensaje parece pregunta sin etiquetas → responder con botones Sí/No.
    5. Cualquier otro mensaje → ignorar.
    """
    if not update.message or not update.message.text:
        return

    chat = update.effective_chat
    if chat.type not in ("group", "supergroup"):
        return

    message = update.message
    text = message.text
    bot_username = context.bot.username

    # 1. Ignorar usuarios staff/consultores (están en todos los grupos)
    sender = message.from_user
    sender_username = (sender.username or "") if sender else ""
    if sender_username and is_staff_user(sender_username):
        return

    # 2. ¿El bot fue etiquetado explícitamente?
    bot_tagged = _bot_is_mentioned(message, bot_username)

    # 3. ¿El mensaje etiqueta a otra persona (consultor u otro usuario)?
    tags_other = _mentions_other_user(message, bot_username)

    # 4. Determinar si hay que responder y cuál es el texto de la pregunta
    if bot_tagged:
        # Siempre responde; quita el @mention para no confundir al RAG.
        # Usamos las entidades de Telegram para quitar el texto exacto del mention
        # (respeta mayúsculas/minúsculas del usuario sin depender de bot_username).
        question = text
        if message.entities:
            for e in message.entities:
                if e.type == MessageEntityType.MENTION:
                    mention_text = text[e.offset : e.offset + e.length]
                    if mention_text.lstrip("@").lower() == bot_username.lower():
                        question = question.replace(mention_text, "").strip()
        if not question:
            return
    elif tags_other and _is_question(text):
        # Estudiante le preguntó al consultor — bot interviene con orientación
        question = text
    elif _is_question(text):
        # Pregunta sin etiquetas — flujo normal
        question = text
    else:
        return  # No hay nada que responder

    group_id = chat.id
    logger.info(
        "Pregunta en grupo %d (bot_tagged=%s, tags_other=%s): %s",
        group_id, bot_tagged, tags_other, question[:80],
    )

    await context.bot.send_chat_action(chat_id=group_id, action="typing")

    try:
        consultant = get_consultant(group_id) or ""
        ctx_text = retrieve(question)
        answer = await get_answer(question, ctx_text, consultant)
        consultant_mention = f"@{consultant}" if consultant else "tu consultor"
        llm_tagged_consultant = "[[CONSULTOR]]" in answer  # antes del reemplazo
        answer = answer.replace("[[CONSULTOR]]", consultant_mention)

        # Estrategia de video en dos capas:
        # 1. Match exacto (nombre de herramienta en la pregunta, ej. "releasit", "dropi"):
        #    alta confianza → se muestra incluso si el bot derivó al consultor,
        #    porque el estudiante está buscando ese recurso específicamente.
        # 2. Match semántico (≥0.65): solo cuando el bot resolvió con contenido propio.
        exact = find_exact_match(question)
        semantic = find_relevant_video(question) if not llm_tagged_consultant else None
        video = exact or semantic
    except Exception:
        logger.exception("Error al procesar pregunta en grupo %d", group_id)
        await update.message.reply_text(
            "Tuve un problema procesando tu pregunta. Intenta de nuevo en un momento."
        )
        return

    # Bloque de video relevante (se agrega a todas las respuestas cuando existe)
    # Sin parse_mode — los links son clickeables en Telegram sin formato especial
    # y evitamos que caracteres del título o del LLM rompan el parser de Markdown.
    video_block = ""
    if video:
        video_block = (
            f"\n\n📹 Para mayor detalle puedes ver este video:\n"
            f"{video['titulo']}\n{video['enlace']}"
        )

    if llm_tagged_consultant:
        await update.message.reply_text(answer + video_block)
    elif tags_other and not bot_tagged:
        await update.message.reply_text(answer + video_block + _CONSULTANT_WAITING)
    else:
        await update.message.reply_text(
            f"{answer}{video_block}\n\n¿Resolví tu duda?",
            reply_markup=_KEYBOARD,
        )


async def handle_new_member(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Envía mensaje de bienvenida cuando el bot es agregado al grupo."""
    if not update.message or not update.message.new_chat_members:
        return

    bot_id = context.bot.id
    bot_username = context.bot.username

    for member in update.message.new_chat_members:
        if member.id == bot_id:
            await update.message.reply_text(
                WELCOME_MESSAGE.format(username=bot_username)
            )
            break


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Maneja los botones Sí/No de satisfacción."""
    query = update.callback_query
    if not query:
        return

    await query.answer()

    data = query.data
    group_id = update.effective_chat.id

    # Elimina los botones para evitar presses duplicados
    await query.edit_message_reply_markup(reply_markup=None)

    if data == CB_YES:
        await query.message.reply_text(
            "¡Perfecto! Cualquier otra duda me etiquetas cuando quieras. 💪"
        )

    elif data == CB_NO:
        consultant = get_consultant(group_id)
        if consultant:
            await query.message.reply_text(
                f"Entendido, le aviso a @{consultant} para que te oriente. 👋"
            )
        else:
            await query.message.reply_text(
                "Entendido. Tu consultor te ayudará con este punto en breve."
            )
        logger.info(
            "Consultor etiquetado en grupo %d (consultant: %s)",
            group_id,
            consultant or "no configurado",
        )
