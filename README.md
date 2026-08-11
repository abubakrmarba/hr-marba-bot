# HR Telegram Bot — Vercel (Webhook) versiyasi

Bu versiya oldingi (polling) botdan farqli — Vercel'ning "serverless" (bir
martalik ishga tushadigan) modeliga moslashtirilgan. Har bir Telegram
xabari kelganda Vercel funksiyani bir marta ishga tushiradi, javob beradi
va to'xtaydi. Suhbat holati (foydalanuvchi qaysi savolda turgani) Google
Sheets'dagi **"State"** nomli alohida varaqda saqlanadi.

## 1. GitHub'ga yuklash

```bash
cd hr_bot_vercel
git init
git add .
git commit -m "HR bot - Vercel webhook versiyasi"
```

GitHub'da yangi repository yarating (masalan `hr-bot-vercel`), so'ng:

```bash
git remote add origin https://github.com/FOYDALANUVCHI_NOMI/hr-bot-vercel.git
git branch -M main
git push -u origin main
```

## 2. Vercel'da loyiha yaratish

1. [vercel.com](https://vercel.com) ga o'ting, GitHub orqali kiring (Sign in with GitHub).
2. **"Add New" → "Project"** tugmasini bosing.
3. GitHub repositoriyangizni (`hr-bot-vercel`) tanlang, **"Import"** bosing.
4. Framework Preset — "Other" bo'lsa yetarli, o'zgartirish shart emas.
5. **"Environment Variables"** bo'limini oching va quyidagilarni qo'shing:

| Nomi | Qiymati |
|---|---|
| `BOT_TOKEN` | @BotFather'dan olingan token |
| `SPREADSHEET_ID` | Google Sheets jadval ID'si |
| `SHEET_NAME` | `Arizalar` |
| `STATE_SHEET_NAME` | `State` |
| `GOOGLE_CREDENTIALS_JSON` | `credentials.json` faylining **to'liq matni** (pastga qarang) |
| `HR_CHAT_ID` | (ixtiyoriy) HR guruh ID'si |
| `OPEN_POSITIONS` | (ixtiyoriy) `Backend dasturchi,Frontend dasturchi` |

**`GOOGLE_CREDENTIALS_JSON` qanday to'ldiriladi:**
`credentials.json` faylini matn muharririda oching, **butun mazmunini** (bitta qatorga tushirilgan JSON) nusxalab, shu maydonga joylashtiring. Vercel ko'p qatorli qiymatlarni ham to'g'ri qabul qiladi — shunchaki faylning ichidagi hammasini nusxalab qo'ysangiz yetarli.

6. **"Deploy"** tugmasini bosing. Bir necha soniyada loyiha joylashtiriladi va sizga `https://loyiha-nomi.vercel.app` kabi manzil beriladi.

## 3. Telegram webhook'ni ulash

Deploy tugagandan so'ng, terminalda (lokal kompyuteringizda):

```bash
pip install requests
python set_webhook.py https://loyiha-nomi.vercel.app SIZNING_BOT_TOKEN
```

Muvaffaqiyatli bo'lsa, `"ok": true` degan javob chiqadi.

## 4. Google Sheets'ni tekshiring

`credentials.json` ichidagi `client_email` manzili jadvalingizga **Editor** huquqi bilan ulashilganiga ishonch hosil qiling (avvalgi bosqichlarda buni allaqachon qilgan bo'lishingiz mumkin).

## 5. Sinab ko'ring

Telegram'da botga `/start` yuboring — endi bot noutbukingiz o'chiq bo'lsa ham, doimiy ishlab turadi, chunki Vercel serverlarida joylashgan.

## Muhim eslatmalar

- Har safar kodni o'zgartirsangiz, GitHub'ga `git push` qilishingiz kifoya — Vercel avtomatik qayta deploy qiladi.
- `set_webhook.py` faqat **bir marta** kerak (yoki domen o'zgarganda qayta ishlatiladi) — har safar deploy qilganda qayta ishga tushirish shart emas.
- Agar bot javob bermay qolsa, Vercel dashboard'da loyihangiz → **"Logs"** bo'limidan xatolarni ko'rish mumkin.
