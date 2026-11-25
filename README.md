# SkillSwap 🧩
*The missing piece to your growth!* A skill-exchange app: list what you can teach, what you want to learn, find people by category and chat with them.

Originally a Flutter + Firebase project (university bachelor's thesis). This version is a **Python/Flask + SQLite** rewrite that runs locally with no Firebase account and no Flutter install.

## Features
Welcome / login / register (profile photo) / forgot-password with 6-digit code · category explorer with search · profile with editable skills (exchanging / want to learn) · people list per skill (VIP first) · real chat with Google Meet link and reporting · settings (location, change password, delete account) · Go Pro page · admin dashboard (manage users: ban/delete, manage reports).

## Run it
1. Install Python 3.9+ (tick "Add Python to PATH" on Windows).
2. In the VS Code terminal, inside this folder:
   ```bash
   python -m venv venv
   venv\Scripts\activate          # Windows   (macOS/Linux: source venv/bin/activate)
   pip install -r requirements.txt
   python app.py
   ```
3. Open http://127.0.0.1:5000 (the UI is a phone-sized screen; on a phone it goes full screen).

The first run creates `skillswap.db` with demo data. Delete that file to reset.

## Demo accounts
| Role | Email | Password |
|---|---|---|
| User | aya@example.com | aya12345 |
| User | sarah@example.com | sarah1234 |
| Admin | admin@skillswap.com | admin1234 |

**Forgot password:** there is no email server, so the 6-digit code is printed in the terminal where `app.py` runs. Set `SECRET_KEY` as an environment variable if you ever deploy this.

## Firebase → Python mapping
| Firebase | Now |
|---|---|
| Authentication | `users` table + hashed passwords + Flask session |
| Realtime DB `users/{uid}/profile` | `users` + `skills` tables |
| `isAdmin` flag | `users.is_admin` (set only in the database, never by the client) |
| Security rules | `@api()` / `@api(admin=True)` checks in `app.py` |
| Chat | `messages` table, refreshed every 3 s |

## Notes
Google/Facebook login buttons and calendar scheduling are visual only. "Upgrade to Pro" is a demo (no payment). Icons and fonts load from Google Fonts, so the first load needs internet.
