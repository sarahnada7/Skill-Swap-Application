"""SkillSwap backend: Flask + SQLite (replaces Firebase Auth + Realtime Database)."""
import os, random, sqlite3, time
from functools import wraps
from flask import Flask, g, jsonify, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-me-in-production")
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "skillswap.db")
CODES = {}  # email -> (code, expiry)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL,
  full_name TEXT NOT NULL, description TEXT DEFAULT '', avatar TEXT, location TEXT DEFAULT '',
  is_admin INTEGER DEFAULT 0, banned INTEGER DEFAULT 0, vip INTEGER DEFAULT 0, last_seen REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS skills(user_id INTEGER REFERENCES users(id) ON DELETE CASCADE, kind TEXT, name TEXT);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, sender INTEGER REFERENCES users(id) ON DELETE CASCADE,
  receiver INTEGER REFERENCES users(id) ON DELETE CASCADE, text TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY, reporter INTEGER REFERENCES users(id) ON DELETE CASCADE,
  reported INTEGER REFERENCES users(id) ON DELETE CASCADE, reason TEXT, status TEXT DEFAULT 'open');
"""
# name, email, password, admin, avatar, minutes since last seen, exchange, learn, description
SEED = [
  ("Admin", "admin@skillswap.com", "admin1234", 1, "p1", 0, [], [], ""),
  ("Aya Tachache", "aya@example.com", "aya12345", 0, "p4", 54, ["Cooking"], ["Programming", "Languages"], "professional chef,fan of Oriental cuisine"),
  ("Sarah Chadli", "sarah@example.com", "sarah1234", 0, "p3", 20, ["Music"], ["Cooking"], "Guitar teacher"),
  ("Mohamed MN", "mohamed@example.com", "mohamed123", 0, "p2", 0, ["Programming"], ["Photography"], "Software developer"),
  ("Fella Ahmedkhoudja", "fella@example.com", "fella1234", 0, "p5", 60, ["Languages"], ["Music"], "French & English tutor"),
  ("Aymen BK", "aymen@example.com", "aymen1234", 0, "p1", 60, ["Photography"], ["Design"], "Photographer"),
]

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db

@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d: d.close()

def init_db():
    with app.app_context():
        d = db(); d.executescript(SCHEMA)
        if not d.execute("SELECT 1 FROM users").fetchone():
            for n, e, p, adm, av, _, ex, le, desc in SEED:
                c = d.execute("INSERT INTO users(email,password,full_name,description,avatar,is_admin) VALUES(?,?,?,?,?,?)",
                              (e, generate_password_hash(p), n, desc, f"/static/img/{av}.png", adm))
                for k, lst in (("exchange", ex), ("learn", le)):
                    d.executemany("INSERT INTO skills VALUES(?,?,?)", [(c.lastrowid, k, s) for s in lst])
            uid = {r["email"]: r["id"] for r in d.execute("SELECT id,email FROM users")}
            now = time.time()
            for i, (a, b, t) in enumerate([("aya", "sarah", "Hey! I saw you offer guitar lessons 🎸"), ("sarah", "aya", "Hey! Yes, I'd be happy to help 😄"),
                                           ("aya", "sarah", "Awesome! When are you available this week?"), ("sarah", "aya", "I'm free on Wednesday and Friday afternoons."),
                                           ("aya", "sarah", "Does Friday at 3 PM work for you?"), ("sarah", "aya", "Perfect! I'll send you the Meet link."),
                                           ("aya", "sarah", "Thank you so much! Looking forward to it 🙌"),
                                           ("mohamed", "aya", "Hi Aya, ready to swap cooking for coding?"), ("fella", "aya", "Bonjour Aya!"), ("aymen", "aya", "Hello!")]):
                d.execute("INSERT INTO messages(sender,receiver,text,ts) VALUES(?,?,?,?)", (uid[a + "@example.com"], uid[b + "@example.com"], t, now - 3600 + i * 60))
            d.executemany("INSERT INTO reports(reporter,reported,reason) VALUES(?,?,?)",
                          [(uid["aya@example.com"], uid["fella@example.com"], "Spam"), (uid["sarah@example.com"], uid["aymen@example.com"], "Inappropriate content")])
        for r in SEED:  # keep demo "last seen" fresh at every start
            d.execute("UPDATE users SET last_seen=? WHERE email=? AND is_admin=0", (time.time() - r[5] * 60, r[1]))
        d.commit()

def seen(ts):
    m = int((time.time() - (ts or 0)) // 60)
    return "Online" if m < 2 else f"Online {m} min ago" if m < 60 else f"Online {m // 60}h ago" if m < 1440 else f"Last seen {m // 1440}d ago"

def uj(r, full=True):
    d = {"id": r["id"], "full_name": r["full_name"], "avatar": r["avatar"], "vip": r["vip"], "status": seen(r["last_seen"]),
         "online": (time.time() - (r["last_seen"] or 0)) < 120, "description": r["description"]}
    if full:
        s = db().execute("SELECT kind,name FROM skills WHERE user_id=?", (r["id"],)).fetchall()
        d.update(email=r["email"], is_admin=r["is_admin"], location=r["location"], banned=r["banned"],
                 exchange=[x["name"] for x in s if x["kind"] == "exchange"], learn=[x["name"] for x in s if x["kind"] == "learn"])
    return d

def api(admin=False):
    def deco(f):
        @wraps(f)
        def w(*a, **k):
            u = db().execute("SELECT * FROM users WHERE id=? AND banned=0", (session.get("uid"),)).fetchone()
            if not u: return jsonify(error="Please log in"), 401
            if admin and not u["is_admin"]: return jsonify(error="Admins only"), 403
            db().execute("UPDATE users SET last_seen=? WHERE id=?", (time.time(), u["id"])); db().commit()
            return f(u, *a, **k)
        return w
    return deco

def bad(msg, code=400): return jsonify(error=msg), code
def good_pw(p): return len(p) >= 8 and any(c.isdigit() for c in p)

@app.route("/")
def index(): return render_template("index.html")

@app.post("/api/register")
def register():
    j = request.get_json(silent=True) or {}
    name, email, pw = (j.get("full_name") or "").strip(), (j.get("email") or "").strip().lower(), j.get("password") or ""
    if not name or "@" not in email: return bad("Please enter your name and a valid email")
    if not good_pw(pw): return bad("Password must be at least 8 characters with numbers")
    if pw != j.get("confirm"): return bad("Passwords do not match")
    if db().execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone(): return bad("Email already registered")
    c = db().execute("INSERT INTO users(email,password,full_name,avatar,last_seen) VALUES(?,?,?,?,?)",
                     (email, generate_password_hash(pw), name, j.get("avatar") or "/static/img/profile_girl.png", time.time()))
    db().commit(); session["uid"] = c.lastrowid
    return jsonify(uj(db().execute("SELECT * FROM users WHERE id=?", (c.lastrowid,)).fetchone()))

@app.post("/api/login")
def login():
    j = request.get_json(silent=True) or {}
    u = db().execute("SELECT * FROM users WHERE email=?", ((j.get("email") or "").strip().lower(),)).fetchone()
    if not u or not check_password_hash(u["password"], j.get("password") or ""): return bad("Invalid credentials", 401)
    if u["banned"]: return bad("This account has been suspended", 403)
    session["uid"] = u["id"]
    return jsonify(uj(u))

@app.post("/api/logout")
def logout(): session.clear(); return jsonify(ok=True)

@app.post("/api/forgot")
def forgot():
    email = ((request.get_json(silent=True) or {}).get("email") or "").strip().lower()
    code = f"{random.randint(0, 999999):06d}"; CODES[email] = (code, time.time() + 600)
    print(f"\n[SkillSwap] Password reset code for {email}: {code}\n")  # no email server: the code appears in the terminal
    return jsonify(ok=True)

@app.post("/api/reset")
def reset():
    j = request.get_json(silent=True) or {}; email = (j.get("email") or "").strip().lower()
    code, exp = CODES.get(email, (None, 0))
    if not code or code != (j.get("code") or "").strip() or time.time() > exp: return bad("Invalid or expired code")
    if not good_pw(j.get("password") or ""): return bad("Password must be at least 8 characters with numbers")
    db().execute("UPDATE users SET password=? WHERE email=?", (generate_password_hash(j["password"]), email)); db().commit()
    CODES.pop(email, None)
    return jsonify(ok=True)

@app.get("/api/me")
def me():
    u = db().execute("SELECT * FROM users WHERE id=? AND banned=0", (session.get("uid"),)).fetchone()
    return jsonify(uj(u) if u else None)

@app.put("/api/profile")
@api()
def profile(u):
    j = request.get_json(silent=True) or {}
    for f in ("full_name", "description", "avatar", "location"):
        if f in j: db().execute(f"UPDATE users SET {f}=? WHERE id=?", (j[f], u["id"]))
    for kind in ("exchange", "learn"):
        if kind in j:
            db().execute("DELETE FROM skills WHERE user_id=? AND kind=?", (u["id"], kind))
            db().executemany("INSERT INTO skills VALUES(?,?,?)", [(u["id"], kind, s.strip()) for s in dict.fromkeys(j[kind]) if s.strip()])
    db().commit()
    return jsonify(uj(db().execute("SELECT * FROM users WHERE id=?", (u["id"],)).fetchone()))

@app.post("/api/password")
@api()
def password(u):
    j = request.get_json(silent=True) or {}
    if not check_password_hash(u["password"], j.get("old") or ""): return bad("Current password is wrong")
    if not good_pw(j.get("new") or ""): return bad("Password must be at least 8 characters with numbers")
    db().execute("UPDATE users SET password=? WHERE id=?", (generate_password_hash(j["new"]), u["id"])); db().commit()
    return jsonify(ok=True)

@app.delete("/api/me")
@api()
def delete_me(u):
    db().execute("DELETE FROM users WHERE id=?", (u["id"],)); db().commit(); session.clear()
    return jsonify(ok=True)

@app.post("/api/vip")
@api()
def vip(u):  # demo only: no real payment
    db().execute("UPDATE users SET vip=1 WHERE id=?", (u["id"],)); db().commit()
    return jsonify(ok=True)

@app.get("/api/people")
@api()
def people(u):
    q = request.args.get("skill", "")
    rows = db().execute("""SELECT DISTINCT u.* FROM users u JOIN skills s ON s.user_id=u.id AND s.kind='exchange'
        WHERE s.name=? AND u.id!=? AND u.banned=0 AND u.is_admin=0 ORDER BY u.vip DESC, u.full_name""", (q, u["id"])).fetchall()
    return jsonify([uj(r, False) for r in rows])

@app.get("/api/chats")
@api()
def chats(u):
    rows = db().execute("""SELECT u.*, MAX(m.ts) t FROM messages m JOIN users u ON u.id=CASE WHEN m.sender=? THEN m.receiver ELSE m.sender END
        WHERE (m.sender=? OR m.receiver=?) AND u.banned=0 GROUP BY u.id ORDER BY t DESC""", (u["id"],) * 3).fetchall()
    return jsonify([uj(r, False) for r in rows])

@app.route("/api/messages/<int:other>", methods=["GET", "POST"])
@api()
def messages(u, other):
    o = db().execute("SELECT * FROM users WHERE id=? AND banned=0", (other,)).fetchone()
    if not o: return bad("User not found", 404)
    if request.method == "POST":
        t = ((request.get_json(silent=True) or {}).get("text") or "").strip()[:2000]
        if t: db().execute("INSERT INTO messages(sender,receiver,text,ts) VALUES(?,?,?,?)", (u["id"], other, t, time.time())); db().commit()
        return jsonify(ok=True)
    m = db().execute("SELECT * FROM messages WHERE (sender=? AND receiver=?) OR (sender=? AND receiver=?) ORDER BY ts",
                     (u["id"], other, other, u["id"])).fetchall()
    return jsonify(user=uj(o, False), messages=[{"mine": x["sender"] == u["id"], "text": x["text"]} for x in m])

@app.post("/api/report")
@api()
def report(u):
    j = request.get_json(silent=True) or {}
    db().execute("INSERT INTO reports(reporter,reported,reason) VALUES(?,?,?)", (u["id"], j.get("user_id"), (j.get("reason") or "Other")[:200])); db().commit()
    return jsonify(ok=True)

@app.get("/api/admin/users")
@api(admin=True)
def a_users(u):
    return jsonify([uj(r) for r in db().execute("SELECT * FROM users WHERE is_admin=0 ORDER BY full_name")])

@app.post("/api/admin/users/<int:i>/ban")
@api(admin=True)
def a_ban(u, i):
    db().execute("UPDATE users SET banned=1-banned WHERE id=? AND is_admin=0", (i,)); db().commit()
    return jsonify(ok=True)

@app.delete("/api/admin/users/<int:i>")
@api(admin=True)
def a_del(u, i):
    db().execute("DELETE FROM users WHERE id=? AND is_admin=0", (i,)); db().commit()
    return jsonify(ok=True)

@app.get("/api/admin/reports")
@api(admin=True)
def a_reports(u):
    rows = db().execute("""SELECT r.id, r.reason, a.full_name reporter, b.full_name reported FROM reports r
        JOIN users a ON a.id=r.reporter JOIN users b ON b.id=r.reported WHERE r.status='open'""").fetchall()
    return jsonify([dict(r) for r in rows])

@app.post("/api/admin/reports/<int:i>/review")
@api(admin=True)
def a_review(u, i):
    db().execute("UPDATE reports SET status='reviewed' WHERE id=?", (i,)); db().commit()
    return jsonify(ok=True)

init_db()
if __name__ == "__main__":
    app.run(debug=True)
