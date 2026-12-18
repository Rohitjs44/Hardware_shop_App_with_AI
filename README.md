# Hardware Shop: Backend + App

Hardware, Electrical, Pipes aur Sanitary dukaan ke liye app. Teen roles (customer, owner, developer), AI Sathi,
bill aur GST (optional), discounts, dashboard, aur Excel se products import.

- **Backend:** FastAPI + SQLAlchemy (ye folder). Local mein SQLite, online Postgres (Neon).
- **App:** Flutter (alag folder `mobile_app_new`, is repository mein nahi). Web, Android aur Windows par chalta hai.
- **AI:** Gemini (free tier) ya Claude. Role ke hisaab se alag tools.

## Folder

```
backend
├── app
│   ├── main.py            server shuru, routers jodna, Flutter web site serve karna
│   ├── config.py          saari settings (.env se padhti hai)
│   ├── db.py              database connection
│   ├── models.py          tables
│   ├── security.py        login token aur role check
│   ├── pricing.py         discount ka hisaab (zyada wala ek hi lagta hai)
│   ├── billing.py         bill ka print HTML (A4, A5, Letter, Thermal 80, Micro 58)
│   ├── importer.py        Excel/CSV text padhna
│   ├── gst.py             GST number ka format check
│   ├── schemas*.py        request/response ke format
│   ├── ai/                agent.py (Gemini/Claude loop), tools.py (role-wise tools)
│   └── routers/           auth, products, requests, bills, discounts, dashboard, imports, ai, admin
├── static/                purana halka web app (backup), /app/ par
├── web_build/             Flutter web ka build (deploy se pehle yahan copy karte hain)
├── tests/                 pytest
├── Dockerfile, render.yaml    online deploy ke liye
└── start-backend.bat      local mein ek click se chalana
```

## Roles

| | Customer | Owner | Developer |
|---|---|---|---|
| Products dekhna, search | Haan (sale price ke saath) | Haan | Haan |
| Product add, edit, price, stock, hide | Nahi | Haan | Haan |
| Excel/CSV se products import | Nahi | Haan | Haan |
| Request bhejna, apni requests, cancel | Haan | Nahi | Nahi |
| Requests dekhna, Accept / Reject / Ready / Delivered | Nahi | Haan | Sirf dekhna |
| Bill banana aur print | Nahi (apna bill dekh sakta hai) | Haan | Nahi |
| Dashboard (sales, products, availability) | Nahi | Haan | Sirf dekhna |
| Sale / Festival discount banana | Nahi | Haan | Nahi |
| Khaas customer ka discount | Nahi (sirf apna final price dikhta hai) | Haan (sirf owner) | Nahi |
| Users, role badalna (customer / owner), PIN reset | Nahi | Nahi | Haan |
| Audit logs, AI logs | Nahi | Nahi | Haan |
| AI Sathi | Haan (apne tools) | Haan (apne tools) | Haan (apne tools) |

Developer sirf **ek** hota hai (`DEVELOPER_PHONES` ka pehla number) aur uska role koi nahi badal sakta.

## Local mein chalana (Windows)

1. **Python 3.12** install karo (installer mein "Add python.exe to PATH" tick karo).
2. Backend folder mein `.env` banao (neeche "Settings" dekho). Kam se kam ye:
   ```
   OWNER_PHONES=9999900001
   DEVELOPER_PHONES=9999900002
   STAFF_SETUP_CODE=koi-lamba-secret-code
   JWT_SECRET=koi-lambi-random-string
   ```
   `DATABASE_URL` na likho to SQLite (`dev.db`) chalega.
3. `start-backend.bat` pe double-click karo. Wo venv banata hai, packages install karta hai aur server chalata hai
   (port **8080**).
4. Browser mein `http://localhost:8080/` kholo.
   - `web_build` folder hai to Flutter app khulegi, warna purana halka web app (`/app/`).
   - `http://localhost:8080/docs` mein saari APIs hain (online ye band rehta hai).

Bina `.bat` ke: `.venv\Scripts\python.exe -m pip install -r requirements.txt`, phir
`.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8080`.

## Settings (`.env`)

| Variable | Matlab | Default |
|---|---|---|
| `DATABASE_URL` | Postgres ka link (Neon ka link seedha paste kar sakte ho) | SQLite `dev.db` |
| `JWT_SECRET` | Login token ka secret. Lamba random rakho | kamzor default |
| `OWNER_PHONES` | Owner ke numbers, comma se alag | khali |
| `DEVELOPER_PHONES` | Developer ka number (sirf pehla chalta hai) | khali |
| `STAFF_SETUP_CODE` | Owner/developer ka password set karne ka secret code | khali (to staff register nahi hoga) |
| `AUTH_MODE` | `both` (PIN + OTP), `pin` ya `otp` | `both` |
| `DEBUG` | `true` = OTP screen par dikhta hai (sirf demo). Online `false` | `true` |
| `FAST2SMS_API_KEY` | Asli OTP SMS ke liye (Quick SMS route) | khali |
| `SMS_WEBHOOK_URL`, `SMS_WEBHOOK_TOKEN` | Doosre SMS ke liye webhook | khali |
| `SMS_DAILY_LIMIT` | 24 ghante mein max SMS (kharcha control) | 100 |
| `AI_PROVIDER` | `gemini` ya `claude` | `gemini` |
| `GEMINI_API_KEY` | aistudio.google.com se free key | khali (AI band) |
| `GEMINI_MODEL` | Gemini model ka naam | `gemini-3.5-flash` |
| `GEMINI_THINKING` | `minimal`, `low`, `medium`, `high`. Kam = tez jawab | `low` |
| `ANTHROPIC_API_KEY`, `AI_MODEL` | Sirf `AI_PROVIDER=claude` ke liye | khali |
| `AI_DAILY_LIMIT` | Ek user ke din ke max AI messages | 50 |
| `UTC_OFFSET_MINUTES` | Dashboard ke "aaj" ke liye local time (India = 330) | 330 |
| `ALLOWED_ORIGINS` | `*` (dev) ya `same-origin` (online) | `*` |
| `ENABLE_DOCS` | `/docs` chalu ya band | `true` |

`.env` ko **kabhi** GitHub par ya kisi ko mat bhejna. `.gitignore` ise rokta hai.

## Login

- **PIN (roz ka tareeka):** customer ka PIN 4 se 6 digit, owner/developer ka password kam se kam 8 characters.
  Owner/developer ke numbers ko PIN set karne ke liye `STAFF_SETUP_CODE` chahiye.
- **Naya account:** SMS chalu ho to customer ka phone OTP se verify hota hai (ek hi baar). SMS na ho to bina verify.
- **PIN bhool gaye:** SMS chalu ho to OTP se reset. Warna developer Users tab mein lock icon se reset karta hai.
- **OTP se seedha login:** sirf customer ke liye, aur sirf jab OTP asli SMS se aaye ya `DEBUG=true` demo ho.
- **5 galat koshish** par 15 minute ka lock.

## Kya kya hai

- **Products:** search, category, stock, low stock, hide. Excel se import: Products tab mein upload icon, list Copy karke Paste, pehle Preview, phir Import.
  Header: `name, category, price` zaroori; `brand, size, unit, stock, low_stock_limit, description` optional.
  Naam + brand + size same ho to purana product update hota hai.
- **Requests:** customer cart se bhejta hai, owner Accept, Ready, Delivered karta hai. Accept par stock ghat'ta hai. Price request ke time ka save rehta hai.
  Owner ko nayi request ka badge aur alert (app khula ho tab).
- **Discount:** *Sale / Festival* sabko dikhta hai (purana price kata hua). *Khaas customer* ka sirf owner dekhta hai.
  Dono ho to jo zyada hai wahi lagta hai, jodte nahi.
- **Bill:** owner request se bill banata hai, print format khud chunta hai (A4, A5, Letter, Thermal 80 mm, Micro 58 mm).
  GST optional: shop ka GST number aur % bharo to Tax Invoice (CGST/SGST), warna simple bill. Prices GST samet maane jaate hain. CA se ek baar poochh lena.
- **Dashboard:** bikri (aaj, 7, 30, 90 din), top products, availability (available, kam, khatam), stock ki keemat.
- **AI Sathi:** Hindi/Hinglish/English. Customer ko products, offers, apni requests. Owner ko bikri, stock, customers, discounts, bill.
  Likhne wale kaam (request, price, discount, bill) AI sirf proposal banata hai; **Confirm** dabane par hi hote hain.
  Customer ka AI discount ke tools tak pahunch hi nahi sakta.

## API ek nazar mein

| Hissa | Raste |
|---|---|
| Login | `/auth/register`, `/auth/login`, `/auth/reset-pin`, `/auth/change-pin`, `/auth/send-otp`, `/auth/verify-otp`, `/auth/me`, `/auth/config` |
| Products | `/categories`, `/products` (list, add, edit, `/price`, `/stock`, delete), `/products/low-stock` |
| Import | `/imports/products`, `/imports/products/template` |
| Requests | `/requests` (bhejna, list), `/requests/mine`, `/requests/{id}/status`, `/requests/{id}/cancel`, `/requests/pending-count` |
| Discount | `/discounts` (owner), `/discounts/public`, `/discounts/quote`, `/discounts/customer-search` |
| Bill | `/bills/settings`, `/bills/request/{id}`, `/bills/{id}/print-link`, `/bills/{id}/print` |
| Dashboard | `/dashboard/sales`, `/dashboard/products`, `/dashboard/availability` |
| AI | `/ai/chat`, `/ai/confirm/{id}`, `/ai/cancel/{id}`, `/ai/logs` (developer) |
| Developer | `/admin/users`, `/admin/users/{id}/role`, `/admin/users/{id}/reset-pin`, `/admin/audit-logs` |
| Server | `/health` |

## Tests

```
.venv\Scripts\python.exe -m pytest -q
```
Tests SQLite use karte hain aur asli Gemini ya SMS nahi chhoote (nakli jawab).

## Flutter app

Alag folder `mobile_app_new`. Windows par **Developer Mode** On hona chahiye (`start ms-settings:developers`).

```
cd mobile_app_new
flutter pub get
flutter run -d chrome          # backend alag chalta rahe (port 8080)
flutter analyze
```
Icon: `assets/hardware_shop_icon.png` se `dart run flutter_launcher_icons`.
Bill kholne ke liye `url_launcher` package juda hua hai.

**Web build (online ke liye):**
```
flutter build web --release
Remove-Item -Recurse -Force ..\backend\web_build -ErrorAction SilentlyContinue
Copy-Item build\web ..\backend\web_build -Recurse
```
Backend `web_build` dekhte hi usi ko site bana deta hai (app aur API ek hi link par).

## Online deploy (Neon + Render, free)

1. **Neon** (neon.com): free project banao, connection string copy karo.
2. `web_build` bana ke backend mein copy karo (upar).
3. Backend folder ko **private** GitHub repo mein push karo. `git status` mein `.env` aur `.venv` **nahi** dikhne chahiye.
4. **Render** (render.com): New, Blueprint, repo chuno. `render.yaml` padha jaata hai. Ye poochhe jaayenge:
   `DATABASE_URL` (Neon ka link), `STAFF_SETUP_CODE`, `OWNER_PHONES`, `DEVELOPER_PHONES`, `GEMINI_API_KEY`, `FAST2SMS_API_KEY` (khali ho sakta hai).
5. Link khulne par **Naya account / PIN set karo** se developer aur owner ka password set karo (setup code se).
6. Phone par link kholo, menu se **Add to Home screen**.

Dhyaan rakho:
- Render ka free server 15 minute idle rehne par so jaata hai, agli request par lagbhag ek minute lagta hai. Paid plan par nahi sota.
- Render ka apna free Postgres 30 din mein expire hota hai, isliye Neon use karo.
- Free plan mein apne aap backup nahi hota. Products ka Excel apne paas rakho.
- Online `DEBUG=false` aur `ENABLE_DOCS=false` rakho (`render.yaml` mein pehle se hain).

## Aam dikkatein

| Dikkat | Hal |
|---|---|
| `py` ya `python` nahi mila | Python 3.12 install karo, PATH tick karke, naya terminal kholo |
| PowerShell "running scripts is disabled" | `cmd` use karo ya `.venv\Scripts\python.exe -m ...` seedha chalao |
| `No module named pip` ya `uvicorn` | Folder galat hai ya venv adhura. `.venv` hata ke `start-backend.bat` dobara chalao |
| Port 8000 band (WinError 10013) | Hum 8080 use karte hain |
| `.env` ki line 4 parse nahi hui | `.env` mein sirf `NAAM=value` lines rakho, `=` ke aas-paas space nahi |
| Owner/developer login par customer dikha | `.env` ke numbers dekho, server restart karo, `[roles]` wali line terminal mein check karo |
| Flutter: "Building with plugins requires symlink support" | Windows Developer Mode On karo |
| Flutter: `url_launcher` error | `flutter pub add url_launcher`, phir app poori band karke dobara chalao |
| `pubspec.yaml` "Unexpected child" | `flutter_launcher_icons:` sabse bahar, left se shuru hona chahiye |
| App "Server se connect nahi ho paya" | Server chalu hai? `http://localhost:8080/health` kholo. Terminal ki error dekho |
| AI dheema ya jawab nahi | Terminal ki `[AI] ...` lines dekho, developer ke `/ai/logs` mein `latency_ms`, `steps`, `error`. `GEMINI_THINKING=minimal` try karo |
| SMS nahi gaya | Terminal mein `SMS nahi gaya` ke saath error. `FAST2SMS_API_KEY` aur wallet check karo |

## Suraksha ki list

- [ ] `.env` kabhi GitHub par nahi, `.gitignore` mein hai
- [ ] `JWT_SECRET` lamba aur random
- [ ] `STAFF_SETUP_CODE` sirf tumhe pata
- [ ] Online `DEBUG=false`, `ENABLE_DOCS=false`
- [ ] API keys (Gemini, Fast2SMS) kisi ko nahi bheji
- [ ] Repository **private**