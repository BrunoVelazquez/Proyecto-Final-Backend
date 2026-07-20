# Email Notification on Analysis Complete — Implementation Plan

## Background

There are **two** analysis endpoints that run the heavy ML inference pipeline:

| App | File | Endpoint | Description |
|-----|------|----------|-------------|
| FastAPI | `main.py` | `POST /analizar` | Default model (best.pt) |
| FastAPI | `custom_router.py` | `POST /custom/analizar` | User-supplied .pt model |

Both endpoints:
1. Accept images + GPS log (custom also accepts a `.pt` file)
2. Run YOLOv8 inference in a `ThreadPoolExecutor`
3. Return a GeoJSON `FeatureCollection` synchronously

The goal: **after `asyncio.gather(*tareas)` completes successfully**, send an email to the user who made the request, containing a summary of the analysis results.

---

## Architecture Decision

> [!IMPORTANT]
> The FastAPI app (`main.py`) and the Django app (`manage.py`) are **two separate processes** sharing the same database. The email will be sent **from the FastAPI side**, using Python's built-in `smtplib` (or `aiosmtplib` for async) — no Django dependency needed.

### Why not go through Django?
- FastAPI doesn't import Django's `settings` or email backend
- Adding a Django import would create a circular/complex dependency
- `smtplib` / `aiosmtplib` is simpler and self-contained

### Who is "the authenticated user"?
The `/analizar` endpoints are currently **unauthenticated**. We need to:
1. Add JWT extraction to FastAPI (reusing the same `JWT_SECRET_KEY` from `settings.py` / `.env`)
2. Decode the token to get the user's email
3. Send the email after inference completes

---

## Proposed Changes

---

### 1. New environment variables (`.env`)

```diff
+ EMAIL_HOST=smtp.gmail.com
+ EMAIL_PORT=587
+ EMAIL_USE_TLS=True
+ EMAIL_HOST_USER=tu_cuenta@gmail.com
+ EMAIL_HOST_PASSWORD=tu_app_password_de_16_caracteres
+ EMAIL_FROM=tu_cuenta@gmail.com
+ JWT_SECRET_KEY=<same value as in Django settings>
+ JWT_ALGORITHM=HS256
```

> [!NOTE]
> For Gmail you need an **App Password** (not your regular password).  
> Go to → Google Account → Security → 2-Step Verification → App Passwords.  
> For other providers (Outlook, SendGrid, etc.) adjust `EMAIL_HOST` and `EMAIL_PORT`.

---

### 2. [NEW] `email_service.py` (project root, alongside `main.py`)

A self-contained async email module. No Django dependency.

**Responsibilities:**
- Load SMTP config from environment
- Compose a styled HTML email with the analysis summary
- Send it asynchronously using `aiosmtplib` so it doesn't block the event loop

**Key function signature:**
```python
async def send_analysis_complete_email(
    recipient_email: str,
    recipient_name: str,
    image_count: int,
    total_detections: int,
    detections_by_class: dict[str, int],
    model_name: str,
) -> None:
    ...
```

**Email content:**
- Subject: `"✅ Análisis completado — {image_count} imágenes procesadas"`
- Body (HTML):
  - Greeting with user name
  - Summary table: images processed, total detections, model used
  - Breakdown of detections by class
  - Link back to the frontend dashboard

---

### 3. [NEW] `jwt_fastapi.py` (project root)

A FastAPI dependency that extracts and validates the JWT from the `Authorization: Bearer` header — mirroring the logic in `users/jwt_utils.py` but without importing Django.

```python
# jwt_fastapi.py

import os
import jwt
from fastapi import Header, HTTPException

JWT_SECRET    = os.environ.get('JWT_SECRET_KEY', '')
JWT_ALGORITHM = os.environ.get('JWT_ALGORITHM', 'HS256')

class TokenUser:
    def __init__(self, sub: str, email: str, name: str):
        self.id    = sub
        self.email = email
        self.name  = name

def get_current_user(authorization: str = Header(default='')) -> TokenUser:
    """
    FastAPI dependency.
    Extracts and validates the JWT. Returns a TokenUser.
    Raises HTTP 401 if missing or invalid.
    """
    if not authorization.startswith('Bearer '):
        raise HTTPException(status_code=401, detail='Authorization header missing.')
    token = authorization.split(' ', 1)[1]
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail='Token expired.')
    except jwt.InvalidTokenError as e:
        raise HTTPException(status_code=401, detail=f'Invalid token: {e}')
    return TokenUser(
        sub=payload['sub'],
        email=payload['email'],
        name=payload['name'],
    )
```

---

### 4. [MODIFY] `main.py` — `/analizar` endpoint

**Changes:**
- Import `Depends`, `get_current_user`, `send_analysis_complete_email`
- Add `current_user: TokenUser = Depends(get_current_user)` as a parameter
- After `asyncio.gather(*tareas)` succeeds, aggregate stats from results and dispatch email with `asyncio.create_task()` (fire-and-forget — doesn't delay the response)

```python
# After successful gather:

# Aggregate stats for email
total_images     = len(results)
total_detections = sum(r['total_detections'] for r in results)
detections_by_class: dict[str, int] = {}
for r in results:
    for det in r['detections']:
        cls = det.get('category', 'unknown')
        detections_by_class[cls] = detections_by_class.get(cls, 0) + 1
model_name = results[0]['model_name'] if results else 'unknown'

# Fire-and-forget email (does not delay the JSON response)
asyncio.create_task(
    send_analysis_complete_email(
        recipient_email=current_user.email,
        recipient_name=current_user.name,
        image_count=total_images,
        total_detections=total_detections,
        detections_by_class=detections_by_class,
        model_name=model_name,
    )
)

geojson = build_geojson(list(results))
return JSONResponse(content=geojson)
```

---

### 5. [MODIFY] `custom_router.py` — `/custom/analizar` endpoint

Same pattern as above. The only difference is the model name comes from the uploaded `.pt` filename.

---

### 6. [MODIFY] `requirements.txt`

```diff
+ aiosmtplib>=3.0
+ PyJWT>=2.8        # already added, verify it's present
```

> [!NOTE]
> `aiosmtplib` is the async SMTP library. It wraps the standard `smtplib` protocol inside Python's asyncio event loop, so sending the email never blocks a worker thread.

---

## Complete Flow Diagram

```
Frontend                   FastAPI /analizar              Email Service
   │                             │                              │
   │  POST /analizar             │                              │
   │  Authorization: Bearer ...  │                              │
   ├────────────────────────────►│                              │
   │                             │  Decode JWT                  │
   │                             │  → user.email, user.name     │
   │                             │                              │
   │                             │  Run inference (blocking)    │
   │                             │  ThreadPoolExecutor          │
   │                             │  asyncio.gather(...)         │
   │                             │                              │
   │                             │  Build GeoJSON               │
   │                             │  asyncio.create_task(email)──►
   │  200 GeoJSON ◄──────────────│                              │
   │                             │                         SMTP send
   │                             │                         → user inbox
```

> The email is dispatched **after** the GeoJSON is returned — the user gets the response immediately and the email arrives a few seconds later.

---

## File Summary

| Action | File | What changes |
|--------|------|-------------|
| **[NEW]** | `email_service.py` | Async SMTP email composer + sender |
| **[NEW]** | `jwt_fastapi.py` | FastAPI JWT dependency (no Django) |
| **[MODIFY]** | `main.py` | Add JWT auth + fire email after inference |
| **[MODIFY]** | `custom_router.py` | Same — add JWT auth + fire email |
| **[MODIFY]** | `requirements.txt` | Add `aiosmtplib` |
| **[MODIFY]** | `.env` | Add SMTP + JWT env vars |
| **[MODIFY]** | `.env.example` | Document the new vars |

---

## Verification Plan

### Manual — SMTP config test
```python
# Run standalone to confirm SMTP creds work before wiring into FastAPI
python -c "
import asyncio, aiosmtplib, os
from email.message import EmailMessage

async def test():
    msg = EmailMessage()
    msg['From']    = os.environ['EMAIL_FROM']
    msg['To']      = 'tu@correo.com'
    msg['Subject'] = 'Test SMTP'
    msg.set_content('Funciona')
    await aiosmtplib.send(msg,
        hostname=os.environ['EMAIL_HOST'],
        port=int(os.environ['EMAIL_PORT']),
        username=os.environ['EMAIL_HOST_USER'],
        password=os.environ['EMAIL_HOST_PASSWORD'],
        start_tls=True)
    print('OK')
asyncio.run(test())
"
```

### Manual — Full endpoint test
1. Login via `POST /api/auth/login` → get `access_token`
2. Call `/analizar` with `Authorization: Bearer <token>` + images + GPS log
3. Confirm 200 response with GeoJSON arrives immediately
4. Confirm email arrives in inbox within ~10 seconds

### Edge cases covered
| Case | Behaviour |
|------|-----------|
| Invalid / expired token | HTTP 401 before inference starts (no wasted compute) |
| SMTP failure | Logged as a warning; **does not affect the GeoJSON response** |
| Inference exception | HTTP 500; email is **not** sent |
| 0 detections | Email still sent with "0 detecciones encontradas" |

---

## Open Questions

> [!IMPORTANT]
> **1. Make auth optional or required?**  
> Currently `/analizar` is unauthenticated. Should unauthenticated calls still work (skip email) or should we **require** a token from now on?

> [!NOTE]
> **2. Email provider preference?**  
> The plan uses SMTP (Gmail App Password by default). Do you have a preference for a transactional provider like **SendGrid**, **Resend**, or **Mailgun**? These offer free tiers and better deliverability — the implementation would swap `aiosmtplib` for an HTTP call to their API.

> [!NOTE]
> **3. Email language**  
> The email body will be in Spanish to match the rest of the app. Confirm if you want English instead.
