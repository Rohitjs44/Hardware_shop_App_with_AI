# Hardware_shop_App_with_AI
# Hardware Shop: Backend (Phase 1)

FastAPI + PostgreSQL. Auth (OTP + JWT), roles (customer / owner / developer), products CRUD, audit logs.

## Run (Docker)
    cp .env.example .env        # phones aur JWT_SECRET badlo
    docker compose up --build
    # API docs: http://localhost:8000/docs

## Run (bina Docker, SQLite)
    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    uvicorn app.main:app --reload

## Web app (Phase 3)
Server chalao aur browser mein kholo: http://localhost:8080/app/  (jo port use kiya ho wahi)
Customer, owner aur developer teeno ke screens isi mein hain. Alag install kuch nahi chahiye.

## Test
    pytest -q

## Login flow (dev)
1. `POST /auth/send-otp {"phone":"9999900001"}` -> debug mode mein `otp` response mein aata hai
2. `POST /auth/verify-otp {"phone":"...","otp":"..."}` -> `access_token`
3. Swagger mein **Authorize** dabao aur token paste karo

`OWNER_PHONES` / `DEVELOPER_PHONES` wale numbers pehli login par owner / developer ban jaate hain.

## Role rules
- Role har request par DB se padha jaata hai (token mein nahi), isliye role badalte hi turant lagu.
- Customer: sirf active products dekh sakta hai. Write endpoints par 403.
- Owner: products add/edit/price/stock/delete, low-stock.
- Developer: owner ka sab kuch + `/admin/*` (users, role change, audit logs).

## Requests (Phase 2)
- Customer: `POST /requests`, `GET /requests/mine`, `GET /requests/{id}` (sirf apni), `PATCH /requests/{id}/cancel` (sirf pending)
- Owner: `GET /requests?status=pending`, `PATCH /requests/{id}/status`
- Developer: `GET /requests` (read-only)
- Status flow: pending -> accepted -> ready -> delivered (pending se rejected bhi ho sakta hai)
- Accept karte hi stock ghat jaata hai (stock kam ho to 400). Price request ke time ka save rehta hai.

## Abhi baaki (next steps)
- Push notification (Phase 2 ka baaki)
- AI agent (`app/agent/`: loop + role-wise tools) (Phase 3)
- Real SMS OTP + Redis, Alembic migrations, rate limiting
