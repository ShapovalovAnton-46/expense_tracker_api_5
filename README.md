# Лабораторна робота №5 — Мікросервісна декомпозиція

## 1. Архітектура

Проєкт розділений на два автономні сервіси:

- **User Service** (`8002`, gRPC `50051`) — реєстрація, облікові дані, Argon2id, видача JWT HS256, перевірка токена та ролі.
- **Expense Service** (`8003`) — категорії, рахунки, депозити, записи витрат, REST та JSON-RPC 2.0.
- **User DB** (`5434` на хості) — тільки таблиця `users`.
- **Expense DB** (`5435` на хості) — `categories`, `accounts`, `records`.

У Expense DB навмисно немає зовнішнього ключа до User DB: це незалежні сховища. `user_id` у Expense Service є ідентифікатором власника, який перевіряється через User Service.

## 1.1. Архітектурна та sequence-діаграми

### Загальна архітектура

```mermaid
flowchart LR
    C[Bruno / Postman / Frontend]
    U[User Service\nREST + gRPC Server]
    E[Expense Service\nREST + JSON-RPC]
    UDB[(User PostgreSQL)]
    EDB[(Expense PostgreSQL)]
    C -- REST: register / login --> U
    C -- REST / JSON-RPC 2.0 --> E
    E -- gRPC over HTTP/2 + Metadata JWT --> U
    U --> UDB
    E --> EDB
```

### Послідовність створення витрати

```mermaid
sequenceDiagram
    participant C as Client
    participant E as Expense Service
    participant U as User Service
    participant DB as Expense DB
    C->>E: POST /record або POST /rpc
    E->>U: ValidateToken(token) + authorization metadata
    U->>U: gRPC RBAC Interceptor
    U->>U: Перевірка підпису, exp та актуальної ролі
    U-->>E: is_valid, user_id, roles
    E->>E: Перевірка власника та ролі
    E->>DB: Перевірка категорії/рахунку, списання, INSERT record
    DB-->>E: Створений запис
    E-->>C: REST або JSON-RPC result
```

## 2. Запуск у Windows PowerShell

Перейдіть у корінь проєкту та створіть `.env`:

```powershell
Copy-Item .env.example .env
```

Згенеруйте секрет JWT і вставте його в `.env` (не менше 32 байтів):

```powershell
$bytes = New-Object byte[] 48
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$rng.GetBytes($bytes)
$secret = [Convert]::ToBase64String($bytes)
$rng.Dispose()
$secret
```

Запустіть сервіси:

```powershell
docker compose up --build -d
docker compose ps
docker compose logs -f user-service expense-service
```

Порти:
- User REST: http://127.0.0.1:8002
- User gRPC: `127.0.0.1:50051`
- Expense REST + JSON-RPC: http://127.0.0.1:8003
- Swagger User: http://127.0.0.1:8002/docs
- Swagger Expense: http://127.0.0.1:8003/docs

## 3. Сценарій перевірки

1. У Bruno виконайте `01-register.yml` один раз.
2. Виконайте `02-login.yml`, скопіюйте `access_token` із відповіді у змінну `accessToken` середовища `local`.
3. Створіть категорію (`03`).
4. Отримайте рахунок (`04`) та поповніть його (`05`).
5. Створіть витрату через REST (`06`) або JSON-RPC single (`08`).
6. Перевірте batch JSON-RPC (`09`). Запит містить два незалежні виклики `create_record`.
7. Перевірте `07` та health-запити `11`–`12`.

Для чистого повторного запуску тестового середовища (УВАГА: видаляє обидві БД):

```powershell
docker compose down -v
docker compose up --build -d
```

### Призначення адміністратора для демонстрації RBAC

Після реєстрації користувача можна призначити йому роль `admin` командою:

```powershell
docker compose exec user-service python -m user_service.promote_admin anton
```

Після зміни ролі потрібно виконати `02-login.yml` повторно, оскільки попередній JWT містить стару роль.

## 4. gRPC та Protobuf

Контракт: `proto/auth.proto`. Під час побудови Docker-образів `grpcio-tools` генерує Python stubs у `generated/` із цього контракту. Expense Service синхронно викликає `AuthService.ValidateToken` і передає `authorization: Bearer <JWT>` у gRPC Metadata. У Bruno є окремий gRPC-запит `13-grpc-validate-token.yml`; він використовує копію контракту `bruno_collection/proto/auth.proto`.

На стороні User Service `RBACServerInterceptor` перевіряє токен і дозволену роль до виконання RPC handler. У сервісі також перевіряються підпис, строк дії токена та актуальна роль із User DB.

## 5. JSON-RPC 2.0

`POST /rpc` підтримує:
- одиночний JSON-RPC запит;
- batch-масив;
- стандартні коди `-32600` (Invalid Request), `-32601` (Method not found), `-32602` (Invalid params);
- notification без `id` (відповідь не повертається);
- `create_record` та `list_records`.

Приклад batch:

```json
[
  {"jsonrpc":"2.0","method":"create_record","params":{"user_id":1,"category_id":1,"amount":"10.00"},"id":1},
  {"jsonrpc":"2.0","method":"create_record","params":{"user_id":1,"category_id":1,"amount":"15.50"},"id":2}
]
```

## 6. Ізоляція даних

`user-db` і `expense-db` — два окремі PostgreSQL сервіси, кожен зі своїм volume і власним набором таблиць. Expense Service не підключається до User DB напряму: для перевірки ідентичності/ролі використовується тільки gRPC.

## 7. Обмеження та примітки

- Для навчального Docker Compose використовується незашифрований gRPC у внутрішній Docker-мережі. Для production потрібні TLS/mTLS, secrets manager та політики мережевого доступу.
- Реєстрація створює користувача; створення його рахунку виконується в Expense Service окремим адміністративним/онбордингом кроком. Для першого користувача після реєстрації створіть рахунок вручну SQL або скористайтесь одноразовою операцією bootstrap, описаною нижче.

### Початкове створення рахунку

Після реєстрації та отримання JWT виконайте запит `04-get-account.yml`. Expense Service створить рахунок із нульовим балансом у власній БД, якщо його ще немає. Це ідемпотентне локальне provisioning без прямого доступу до User DB.

## 8. Перевірка окремих БД

```powershell
docker compose exec user-db psql -U expense_user -d users_db -c "\dt"
docker compose exec expense-db psql -U expense_user -d expenses_db -c "\dt"
```
