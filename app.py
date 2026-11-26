import os, json, sqlite3, base64
from datetime import datetime, timezone
from functools import wraps
from flask import Flask, request, jsonify, session, render_template
from werkzeug.security import generate_password_hash, check_password_hash

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "health_assistant.db")
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key-before-deployment")
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
          email TEXT UNIQUE NOT NULL, phone TEXT DEFAULT '',
          password_hash TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS orders(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
          order_code TEXT UNIQUE NOT NULL, name TEXT NOT NULL, medicine_type TEXT NOT NULL,
          quantity INTEGER NOT NULL, address TEXT NOT NULL, phone TEXT NOT NULL,
          created_at INTEGER NOT NULL, eta INTEGER NOT NULL,
          FOREIGN KEY(user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS ambulance_requests(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
          request_code TEXT UNIQUE NOT NULL, kind TEXT NOT NULL, patient_name TEXT NOT NULL,
          phone TEXT NOT NULL, address TEXT NOT NULL, created_at INTEGER NOT NULL,
          vehicle TEXT NOT NULL, eta INTEGER NOT NULL,
          FOREIGN KEY(user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS chat_counts(
          user_id INTEGER PRIMARY KEY, count INTEGER NOT NULL DEFAULT 0,
          FOREIGN KEY(user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS models(
          user_id INTEGER PRIMARY KEY, model_json TEXT NOT NULL,
          updated_at TEXT NOT NULL, FOREIGN KEY(user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS chat_messages(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
          role TEXT NOT NULL, message TEXT NOT NULL, created_at TEXT NOT NULL,
          FOREIGN KEY(user_id) REFERENCES users(id)
        );
        """)

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return jsonify(error="Please sign in again."), 401
        return fn(*args, **kwargs)
    return wrapper

def current_user():
    with db() as c:
        row = c.execute("SELECT id,name,email,phone FROM users WHERE id=?", (session["user_id"],)).fetchone()
    return dict(row) if row else None

@app.get("/")
def home():
    return render_template("index.html")

@app.post("/api/register")
def register():
    data=request.get_json(force=True)
    name=str(data.get("name","")).strip()
    email=str(data.get("email","")).strip().lower()
    phone=str(data.get("phone","")).strip()
    password=str(data.get("password",""))
    if not name or "@" not in email or len(password)<6:
        return jsonify(error="Enter a valid name, email and password (at least 6 characters)."),400
    try:
        with db() as c:
            cur=c.execute("INSERT INTO users(name,email,phone,password_hash,created_at) VALUES(?,?,?,?,?)",
              (name,email,phone,generate_password_hash(password),datetime.now(timezone.utc).isoformat()))
            uid=cur.lastrowid
            c.execute("INSERT INTO chat_counts(user_id,count) VALUES(?,0)",(uid,))
        session["user_id"]=uid
        return jsonify(user=current_user()),201
    except sqlite3.IntegrityError:
        return jsonify(error="This email is already registered. Sign in instead."),409

@app.post("/api/login")
def login():
    data=request.get_json(force=True); email=str(data.get("email","")).strip().lower()
    with db() as c:
        row=c.execute("SELECT id,password_hash FROM users WHERE email=?",(email,)).fetchone()
    if not row or not check_password_hash(row["password_hash"],str(data.get("password",""))):
        return jsonify(error="Email or password is incorrect."),401
    session.clear();session["user_id"]=row["id"]
    return jsonify(user=current_user())

@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(ok=True)

@app.get("/api/me")
@login_required
def me():
    user=current_user()
    if not user: session.clear(); return jsonify(error="Session expired."),401
    return jsonify(user=user)

@app.get("/api/me/data")
@login_required
def user_data():
    uid=session["user_id"]
    with db() as c:
        orders=c.execute("SELECT order_code,name,medicine_type,quantity,address,phone,created_at,eta FROM orders WHERE user_id=? ORDER BY id DESC",(uid,)).fetchall()
        ambulances=c.execute("SELECT request_code,kind,patient_name,address,created_at,vehicle,eta FROM ambulance_requests WHERE user_id=? ORDER BY id DESC",(uid,)).fetchall()
        count=c.execute("SELECT count FROM chat_counts WHERE user_id=?",(uid,)).fetchone()
        model=c.execute("SELECT model_json FROM models WHERE user_id=?",(uid,)).fetchone()
    o=[{"id":r["order_code"],"name":r["name"],"type":r["medicine_type"],"qty":r["quantity"],"addr":r["address"],"ph":r["phone"],"t":r["created_at"],"eta":r["eta"]} for r in orders]
    a=[{"id":r["request_code"],"kind":r["kind"],"name":r["patient_name"],"addr":r["address"],"t":r["created_at"],"veh":r["vehicle"],"eta":r["eta"]} for r in ambulances]
    result={"orders":o,"amb":a,"chats":count["count"] if count else 0}
    if model:
        result["model"]=json.loads(model["model_json"])
    return jsonify(result)

@app.post("/api/orders")
@login_required
def create_order():
    d=request.get_json(force=True)
    name=str(d.get("name","")).strip();addr=str(d.get("addr","")).strip();phone=str(d.get("ph","")).strip()
    qty=int(d.get("qty",1));typ=str(d.get("type","Other"))
    if not name or not addr or len(phone)<8 or not 1<=qty<=20:
        return jsonify(error="Enter medicine name, address, valid phone and quantity from 1 to 20."),400
    import secrets
    code="MED"+str(secrets.randbelow(90000)+10000);now=int(datetime.now().timestamp()*1000)
    with db() as c:
        c.execute("INSERT INTO orders(user_id,order_code,name,medicine_type,quantity,address,phone,created_at,eta) VALUES(?,?,?,?,?,?,?,?,?)",
          (session["user_id"],code,name,typ,qty,addr,phone,now,25))
    return jsonify(ok=True,order_id=code),201

@app.post("/api/ambulances")
@login_required
def create_ambulance():
    d=request.get_json(force=True)
    name=str(d.get("name","")).strip();addr=str(d.get("addr","")).strip();phone=str(d.get("phone","")).strip();kind=str(d.get("kind","Other"))
    if not name or not addr or len(phone)<8:
        return jsonify(error="Enter patient name, phone and pickup address."),400
    import secrets, random
    code="AMB"+str(secrets.randbelow(90000)+10000);now=int(datetime.now().timestamp()*1000)
    vehicle=f"TS {random.randint(10,39)} AM {random.randint(1000,9999)}"
    with db() as c:
        c.execute("INSERT INTO ambulance_requests(user_id,request_code,kind,patient_name,phone,address,created_at,vehicle,eta) VALUES(?,?,?,?,?,?,?,?,?)",
          (session["user_id"],code,kind,name,phone,addr,now,vehicle,12))
    return jsonify(ok=True,request_id=code),201

@app.post("/api/model")
@login_required
def save_model():
    model=request.get_json(force=True)
    required={"w","b","mu","sd","base","auc","n","pos","test"}
    if not required.issubset(model): return jsonify(error="Invalid model data."),400
    with db() as c:
        c.execute("""INSERT INTO models(user_id,model_json,updated_at) VALUES(?,?,?)
          ON CONFLICT(user_id) DO UPDATE SET model_json=excluded.model_json,updated_at=excluded.updated_at""",
          (session["user_id"],json.dumps(model),datetime.now(timezone.utc).isoformat()))
    return jsonify(ok=True)

@app.post("/api/chat-count")
@login_required
def chat_count():
    with db() as c:
        c.execute("UPDATE chat_counts SET count=count+1 WHERE user_id=?",(session["user_id"],))
    return jsonify(ok=True)

def offline_reply(text, has_image=False):
    t=(text or "").lower()
    if any(x in t for x in ["face droop","arm weakness","slurred","speech trouble","cannot speak","sudden confusion","vision loss"]):
        return ("EMERGENCY. These can be signs of a stroke. Call 108 now.\\n\\n"
          "What to do now:\\n1) Call 108 (or 112) immediately.\\n2) Note when symptoms started.\\n"
          "3) Keep the person safe and still.\\n4) Give nothing to eat or drink.\\nUrgency: EMERGENCY.")
    if any(x in t for x in ["chest pain","can't breathe","breathing difficulty","unconscious","severe bleeding"]):
        return "EMERGENCY. Call 108 now. Keep the person still and seek urgent medical care. Urgency: EMERGENCY."
    if "fever" in t:
        return ("What this may be:\\nA viral infection or flu are possibilities, not a diagnosis.\\n\\n"
          "What to do now:\\n1) Rest and drink fluids.\\n2) Check your temperature.\\n"
          "3) Seek medical advice if it persists or worsens.\\n\\nSee a doctor if: fever lasts more than 3 days or severe symptoms occur.\\nUrgency: See a doctor soon.")
    if has_image:
        return "I received the photo, but image analysis is not configured on this server. Please consult a healthcare professional, especially for scans or worsening symptoms. If you have stroke signs, call 108 immediately."
    return ("What this may be:\\nI need more detail to offer general guidance. This is not a diagnosis.\\n\\n"
      "What to do now:\\n1) Describe when symptoms began.\\n2) Mention their severity and any other symptoms.\\n"
      "3) Contact a doctor if symptoms persist or worsen.\\n\\nUrgency: See a doctor soon if concerned.")

@app.post("/api/chat")
@login_required
def chat():
    d=request.get_json(force=True);text=str(d.get("text","")).strip();image_data=d.get("image")
    # Optional OpenAI integration. The website remains usable without an API key.
    api_key=os.environ.get("OPENAI_API_KEY")
    if api_key:
        try:
            from openai import OpenAI
            client=OpenAI(api_key=api_key)
            content=[{"type":"input_text","text":(
              "You are a careful health information assistant for users in India. This is not a diagnosis. "
              "Use simple language. For stroke, heart attack, severe bleeding, breathing difficulty or unconsciousness, "
              "start with EMERGENCY and tell the user to call 108/112. Never prescribe drug doses. "
              "Give: What this may be, What to do now, See a doctor if, and urgency. Keep under 220 words.\\n\\n"+(text or "Please describe this image."))}]
            if image_data and d.get("media_type","").startswith("image/"):
                content.append({"type":"input_image","image_url":f"data:{d['media_type']};base64,{image_data}"})
            response=client.responses.create(model=os.environ.get("OPENAI_MODEL","gpt-4.1-mini"),
              input=[{"role":"user","content":content}])
            reply=response.output_text
        except Exception:
            reply=offline_reply(text,bool(image_data))
    else:
        reply=offline_reply(text,bool(image_data))
    with db() as c:
        c.execute("INSERT INTO chat_messages(user_id,role,message,created_at) VALUES(?,?,?,?)",
          (session["user_id"],"user",text or "[image]",datetime.now(timezone.utc).isoformat()))
        c.execute("INSERT INTO chat_messages(user_id,role,message,created_at) VALUES(?,?,?,?)",
          (session["user_id"],"assistant",reply,datetime.now(timezone.utc).isoformat()))
    return jsonify(reply=reply)

if __name__=="__main__":
    init_db()
    app.run(host="127.0.0.1",port=5000,debug=True)
