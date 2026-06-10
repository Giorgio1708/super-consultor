"""
Test crudo: hace getUpdates directo sin frameworks.
Corre durante 20 segundos y muestra todo lo que llega.
Escribe un mensaje en el grupo mientras este script corre.
"""
import asyncio
import os
from dotenv import load_dotenv
from telegram import Bot

load_dotenv(override=True)
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

async def main():
    print(f"Conectando con token: {TOKEN[:20]}...")
    async with Bot(TOKEN) as bot:
        me = await bot.get_me()
        print(f"Bot: @{me.username} (id={me.id})")
        print("Esperando updates por 30 segundos — escribe algo en el grupo ahora...")
        print("-" * 50)

        offset = None
        for i in range(15):  # 15 iteraciones x 2 segundos = 30s
            updates = await bot.get_updates(offset=offset, timeout=2, limit=10,
                                            allowed_updates=["message", "callback_query"])
            for u in updates:
                print(f"UPDATE id={u.update_id}")
                if u.message:
                    print(f"  message.chat.type  = {u.message.chat.type}")
                    print(f"  message.chat.id    = {u.message.chat.id}")
                    print(f"  message.chat.title = {u.message.chat.title}")
                    print(f"  message.text       = {u.message.text}")
                    print(f"  message.from.username = {u.message.from_user.username if u.message.from_user else 'N/A'}")
                offset = u.update_id + 1
            if not updates:
                print(f"  [{i+1}/15] sin updates...")

asyncio.run(main())
