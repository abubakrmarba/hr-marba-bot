"""
Vercel Serverless Function — Telegram webhook orqali ishlaydigan HR bot.

Arxitektura:
- python-telegram-bot ISHLATILMAYDI (u polling/uzoq ishlaydigan jarayon uchun
  mo'ljallangan, Vercel esa har bir so'rovni alohida, qisqa muddatli
  funksiya sifatida bajaradi).
- Har bir Telegram xabari kelganda Vercel shu faylni bir marta ishga
  tushiradi, javob qaytaradi va to'xtaydi (stateless).
- Foydalanuvchining "qaysi savolda turgani" (suhbat holati) xotirada
  saqlanmaydi — buning o'rniga Google Sheets'dagi "State" nomli alohida
  varaqda saqlanadi va har so'rovda o'sha yerdan o'qib/yozib turiladi.
"""

import json
import os
from datetime import datetime
from http.server import BaseHTTPRequestHandler

import requests
import gspread
from google.oauth2.service_account import Credentials

# ------------------------------------------------------------------
# Sozlamalar
# ------------------------------------------------------------------

BOT_TOKEN = os.environ.get("BOT_TOKEN")
HR_CHAT_ID = os.environ.get("HR_CHAT_ID")
OPEN_POSITIONS = [p.strip() for p in os.environ.get("OPEN_POSITIONS", "").split(",") if p.strip()]

SPREADSHEET_ID = os.environ.get("SPREADSHEET_ID")
SHEET_NAME = os.environ.get("SHEET_NAME", "Arizalar")
STATE_SHEET_NAME = os.environ.get("STATE_SHEET_NAME", "State")
GOOGLE_CREDENTIALS_JSON = os.environ.get("GOOGLE_CREDENTIALS_JSON")

TELEGRAM_API = f"https://api.telegram.org/bot{BOT_TOKEN}"

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

APPLICATION_HEADERS = [
    "Sana",
    "Ism-familiya",
    "Tug'ilgan yil",
    "Yashash manzili",
    "Lavozim",
    "Oldingi ish joyi va oylik",
    "Kutilayotgan oylik",
    "O'zi haqida",
    "Telefon",
    "Surat file_id",
    "Telegram username",
    "Telegram ID",
]

STATE_HEADERS = ["telegram_id", "step", "data_json", "updated_at"]

# Suhbat bosqichlari tartibi
STEPS = [
    "FULL_NAME",
    "BIRTH_YEAR",
    "ADDRESS",
    "POSITION",
    "PREV_JOB",
    "SALARY",
    "ABOUT_SELF",
    "PHONE",
    "PHOTO",
    "CONFIRM",
]

_gc = None
_app_ws = None
_state_ws = None


# ------------------------------------------------------------------
# Google Sheets yordamchilari
# ------------------------------------------------------------------

def _client():
    global _gc
    if _gc is None:
        creds_info = json.loads(GOOGLE_CREDENTIALS_JSON)
        creds = Credentials.from_service_account_info(creds_info, scopes=SCOPES)
        _gc = gspread.authorize(creds)
    return _gc


def _get_or_create_ws(name, headers):
    spreadsheet = _client().open_by_key(SPREADSHEET_ID)
    try:
        ws = spreadsheet.worksheet(name)
    except gspread.WorksheetNotFound:
        ws = spreadsheet.add_worksheet(title=name, rows=1000, cols=len(headers))
        ws.append_row(headers)
        return ws
    if not ws.row_values(1):
        ws.append_row(headers)
    return ws


def _app_worksheet():
    global _app_ws
    if _app_ws is None:
        _app_ws = _get_or_create_ws(SHEET_NAME, APPLICATION_HEADERS)
    return _app_ws


def _state_worksheet():
    global _state_ws
    if _state_ws is None:
        _state_ws = _get_or_create_ws(STATE_SHEET_NAME, STATE_HEADERS)
    return _state_ws


def get_state(telegram_id):
    """Foydalanuvchining joriy holatini o'qiydi. Topilmasa None qaytaradi."""
    ws = _state_worksheet()
    cell = ws.find(str(telegram_id), in_column=1)
    if not cell:
        return None
    row = ws.row_values(cell.row)
    if len(row) < 3:
        return None
    return {
        "row": cell.row,
        "step": row[1],
        "data": json.loads(row[2]) if row[2] else {},
    }


def save_state(telegram_id, step, data):
    """Foydalanuvchi holatini yozadi (bor bo'lsa yangilaydi, yo'q bo'lsa qo'shadi)."""
    ws = _state_worksheet()
    cell = ws.find(str(telegram_id), in_column=1)
    row_values = [str(telegram_id), step, json.dumps(data, ensure_ascii=False), datetime.now().isoformat()]
    if cell:
        ws.update(f"A{cell.row}:D{cell.row}", [row_values])
    else:
        ws.append_row(row_values)


def clear_state(telegram_id):
    ws = _state_worksheet()
    cell = ws.find(str(telegram_id), in_column=1)
    if cell:
        ws.delete_rows(cell.row)


def append_application(data, telegram_id, username):
    ws = _app_worksheet()
    ws.append_row(
        [
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            data.get("full_name", ""),
            data.get("birth_year", ""),
            data.get("address", ""),
            data.get("position", ""),
            data.get("prev_job", ""),
            data.get("salary", ""),
            data.get("about_self", ""),
            data.get("phone", ""),
            data.get("photo_file_id", ""),
            f"@{username}" if username else "",
            telegram_id,
        ],
        value_input_option="USER_ENTERED",
    )


# ------------------------------------------------------------------
# Telegram yordamchilari
# ------------------------------------------------------------------

def send_message(chat_id, text, reply_markup=None, remove_keyboard=False):
    payload = {"chat_id": chat_id, "text": text}
    if reply_markup is not None:
        payload["reply_markup"] = json.dumps(reply_markup)
    elif remove_keyboard:
        payload["reply_markup"] = json.dumps({"remove_keyboard": True})
    requests.post(f"{TELEGRAM_API}/sendMessage", json=payload, timeout=10)


def send_photo(chat_id, file_id, caption=None):
    payload = {"chat_id": chat_id, "photo": file_id}
    if caption:
        payload["caption"] = caption
    requests.post(f"{TELEGRAM_API}/sendPhoto", json=payload, timeout=10)


def position_keyboard():
    if not OPEN_POSITIONS:
        return None
    buttons = [[p] for p in OPEN_POSITIONS]
    buttons.append(["Boshqa lavozim"])
    return {"keyboard": buttons, "resize_keyboard": True, "one_time_keyboard": True}


def phone_keyboard():
    return {
        "keyboard": [[{"text": "📱 Raqamimni yuborish", "request_contact": True}]],
        "resize_keyboard": True,
        "one_time_keyboard": True,
    }


def confirm_keyboard():
    return {"keyboard": [["Ha", "Yo'q"]], "resize_keyboard": True, "one_time_keyboard": True}


# ------------------------------------------------------------------
# Suhbat bosqichlari — har biri (chat_id, data, matn/update) qabul qiladi
# va (keyingi_bosqich, data) qaytaradi. Javob xabarini o'zi yuboradi.
# ------------------------------------------------------------------

def step_full_name(chat_id, data, msg):
    text = (msg.get("text") or "").strip()
    if len(text) < 3:
        send_message(chat_id, "Iltimos, to'liq ism-familiyangizni kiriting (kamida 3 belgi).")
        return "FULL_NAME", data
    data["full_name"] = text
    send_message(chat_id, f"Rahmat, {text}! Tug'ilgan yilingizni kiriting (masalan: 1998):")
    return "BIRTH_YEAR", data


def step_birth_year(chat_id, data, msg):
    text = (msg.get("text") or "").strip()
    if not text.isdigit() or not (1940 <= int(text) <= 2015):
        send_message(chat_id, "Iltimos, tug'ilgan yilingizni to'g'ri raqamda kiriting (masalan: 1998).")
        return "BIRTH_YEAR", data
    data["birth_year"] = text
    send_message(chat_id, "Yashash manzilingizni yozing (viloyat/shahar, tuman):")
    return "ADDRESS", data


def step_address(chat_id, data, msg):
    text = (msg.get("text") or "").strip()
    data["address"] = text
    kb = position_keyboard()
    if kb:
        send_message(chat_id, "Qaysi lavozimga nomzod bo'lasiz? Ro'yxatdan tanlang:", reply_markup=kb)
    else:
        send_message(chat_id, "Qaysi lavozimga nomzod bo'lasiz? Lavozim nomini yozing:", remove_keyboard=True)
    return "POSITION", data


def step_position(chat_id, data, msg):
    text = (msg.get("text") or "").strip()
    if text == "Boshqa lavozim" or not text:
        send_message(chat_id, "Qiziqqan lavozim nomini yozing:", remove_keyboard=True)
        return "POSITION", data
    data["position"] = text
    send_message(
        chat_id,
        "Oldin qayerda ishlagansiz? Ish joyingiz va oyligingiz haqida ma'lumot bering.\n\n"
        "Masalan: \"ABC MChJ, sotuv menejeri, 3 000 000 so'm, 1 yil 6 oy\"\n\n"
        "Agar ish tajribangiz bo'lmasa, \"Tajribam yo'q\" deb yozing.",
        remove_keyboard=True,
    )
    return "PREV_JOB", data


def step_prev_job(chat_id, data, msg):
    data["prev_job"] = (msg.get("text") or "").strip()
    send_message(chat_id, "Biz bilan ishlash jarayonida qancha oylikka ishlamoqchisiz? (so'mda, masalan: 5 000 000)")
    return "SALARY", data


def step_salary(chat_id, data, msg):
    data["salary"] = (msg.get("text") or "").strip()
    send_message(chat_id, "O'zingiz haqingizda ma'lumot bering: sudlanmaganmisiz, oilalimisiz — yozib qoldiring.")
    return "ABOUT_SELF", data


def step_about_self(chat_id, data, msg):
    data["about_self"] = (msg.get("text") or "").strip()
    send_message(
        chat_id,
        "Siz bilan bog'lanishimiz uchun telefon raqamingizni qoldiring.\n"
        "Pastdagi tugma orqali yuborishingiz mumkin, yoki qo'lda yozing (masalan: +998901234567):",
        reply_markup=phone_keyboard(),
    )
    return "PHONE", data


def step_phone(chat_id, data, msg):
    contact = msg.get("contact")
    if contact:
        phone = contact.get("phone_number", "")
    else:
        phone = (msg.get("text") or "").strip()
    if len(phone) < 7:
        send_message(chat_id, "Iltimos, to'g'ri telefon raqam kiriting.")
        return "PHONE", data
    data["phone"] = phone
    send_message(chat_id, "Endi o'zingizning suratingizni (fotosuratingizni) yuboring.", remove_keyboard=True)
    return "PHOTO", data


def step_photo(chat_id, data, msg):
    photos = msg.get("photo")
    if not photos:
        send_message(chat_id, "Iltimos, surat (fotosurat) yuboring.")
        return "PHOTO", data
    data["photo_file_id"] = photos[-1]["file_id"]

    summary = (
        "Ma'lumotlaringizni tekshiring:\n\n"
        f"👤 Ism: {data['full_name']}\n"
        f"🎂 Tug'ilgan yil: {data['birth_year']}\n"
        f"🏠 Manzil: {data['address']}\n"
        f"💼 Lavozim: {data['position']}\n"
        f"🧳 Oldingi ish joyi: {data['prev_job']}\n"
        f"💰 Kutilayotgan oylik: {data['salary']}\n"
        f"📝 O'zi haqida: {data['about_self']}\n"
        f"📞 Telefon: {data['phone']}\n"
        f"📸 Surat: Yuborildi\n\n"
        "Hammasi to'g'rimi? (Ha / Yo'q)"
    )
    send_message(chat_id, summary, reply_markup=confirm_keyboard())
    return "CONFIRM", data


def step_confirm(chat_id, data, msg, telegram_id, username):
    text = (msg.get("text") or "").strip().lower()
    if text not in ("ha", "да", "yes"):
        send_message(chat_id, "Bekor qilindi. Qaytadan boshlash uchun /start buyrug'ini yuboring.", remove_keyboard=True)
        return "DONE", data

    try:
        append_application(data, telegram_id, username)
    except Exception:
        send_message(
            chat_id,
            "Kechirasiz, arizangizni saqlashda texnik xatolik yuz berdi. "
            "Birozdan so'ng qayta urinib ko'ring yoki HR bilan bog'laning.",
            remove_keyboard=True,
        )
        return "DONE", data

    send_message(chat_id, "✅ Arizangiz qabul qilindi! Tez orada siz bilan bog'lanamiz.\n\nRahmat!", remove_keyboard=True)

    if HR_CHAT_ID:
        contact_line = f"Telegram: @{username}" if username else f"Telegram ID: {telegram_id}"
        notify = (
            "🆕 Yangi ariza!\n\n"
            f"👤 {data['full_name']}\n"
            f"🎂 {data['birth_year']}\n"
            f"🏠 {data['address']}\n"
            f"💼 {data['position']}\n"
            f"🧳 Oldingi ish joyi: {data['prev_job']}\n"
            f"💰 Kutilgan oylik: {data['salary']}\n"
            f"📝 O'zi haqida: {data['about_self']}\n"
            f"📞 {data['phone']}\n"
            f"{contact_line}"
        )
        send_message(HR_CHAT_ID, notify)
        if data.get("photo_file_id"):
            send_photo(HR_CHAT_ID, data["photo_file_id"])

    return "DONE", data


STEP_HANDLERS = {
    "FULL_NAME": step_full_name,
    "BIRTH_YEAR": step_birth_year,
    "ADDRESS": step_address,
    "POSITION": step_position,
    "PREV_JOB": step_prev_job,
    "SALARY": step_salary,
    "ABOUT_SELF": step_about_self,
    "PHONE": step_phone,
    "PHOTO": step_photo,
}


# ------------------------------------------------------------------
# Asosiy webhook handler (Vercel shu klassni chaqiradi)
# ------------------------------------------------------------------

def process_update(update):
    message = update.get("message")
    if not message:
        return

    chat_id = message["chat"]["id"]
    telegram_id = message["from"]["id"]
    username = message["from"].get("username", "")
    text = message.get("text", "")

    if text == "/start":
        data = {}
        save_state(telegram_id, "FULL_NAME", data)
        send_message(
            chat_id,
            "Assalomu alaykum! 👋\n\n"
            "Bu bot orqali bizga ish uchun ariza topshirishingiz mumkin.\n"
            "Jarayon bir necha oddiy savoldan iborat va 2 daqiqa vaqt oladi.\n\n"
            "Boshlaymizmi? Iltimos, to'liq ism-familiyangizni yozing:",
            remove_keyboard=True,
        )
        return

    if text == "/cancel":
        clear_state(telegram_id)
        send_message(chat_id, "Jarayon bekor qilindi. Qaytadan boshlash uchun /start yuboring.", remove_keyboard=True)
        return

    state = get_state(telegram_id)
    if not state:
        send_message(chat_id, "Boshlash uchun /start buyrug'ini yuboring.")
        return

    step = state["step"]
    data = state["data"]

    if step == "CONFIRM":
        next_step, data = step_confirm(chat_id, data, message, telegram_id, username)
    elif step in STEP_HANDLERS:
        next_step, data = STEP_HANDLERS[step](chat_id, data, message)
    else:
        next_step = "DONE"

    if next_step == "DONE":
        clear_state(telegram_id)
    else:
        save_state(telegram_id, next_step, data)


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            content_length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(content_length) if content_length else b"{}"
            update = json.loads(raw_body.decode("utf-8"))
            process_update(update)
        except Exception as e:
            # Xatolik bo'lsa ham Telegram'ga 200 qaytaramiz, aks holda
            # Telegram xabarni qayta-qayta yuborishga urinaveradi.
            print(f"XATOLIK: {e}")

        self.send_response(200)
        self.send_header("Content-type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"ok": True}).encode("utf-8"))

    def do_GET(self):
        # Brauzerdan ochib tekshirish uchun oddiy javob
        self.send_response(200)
        self.send_header("Content-type", "text/plain")
        self.end_headers()
        self.wfile.write("HR bot webhook ishlayapti.".encode("utf-8"))
