"""
Botni Vercel'dagi webhook manziliga bog'lash uchun skript.
Deploy qilingandan KEYIN, faqat BIR MARTA ishga tushiriladi.

Ishlatish:
    python set_webhook.py https://sizning-loyihangiz.vercel.app BOT_TOKEN

Yoki muhit o'zgaruvchisidan token olish uchun:
    python set_webhook.py https://sizning-loyihangiz.vercel.app
(bu holda BOT_TOKEN muhit o'zgaruvchisi kerak)
"""

import os
import sys

import requests


def main():
    if len(sys.argv) < 2:
        print("Ishlatish: python set_webhook.py <vercel-url> [bot-token]")
        sys.exit(1)

    vercel_url = sys.argv[1].rstrip("/")
    bot_token = sys.argv[2] if len(sys.argv) > 2 else os.environ.get("BOT_TOKEN")

    if not bot_token:
        print("XATO: bot-token ko'rsatilmadi (argument sifatida yoki BOT_TOKEN orqali).")
        sys.exit(1)

    webhook_url = f"{vercel_url}/api/webhook"
    api_url = f"https://api.telegram.org/bot{bot_token}/setWebhook"

    resp = requests.post(api_url, json={"url": webhook_url})
    print(resp.json())

    if resp.json().get("ok"):
        print(f"\n✅ Webhook muvaffaqiyatli o'rnatildi: {webhook_url}")
    else:
        print("\n❌ Xatolik yuz berdi, yuqoridagi javobni tekshiring.")


if __name__ == "__main__":
    main()
