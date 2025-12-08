"""
Single-file Flask app: stopwatch_app.py
- Register / Login (username + password)
- Stopwatch UI (start/stop/reset)
- Sends elapsed active seconds to server which stores them in SQLite

Run:
1. python3 -m venv venv
2. source venv/bin/activate   (Windows: venv\Scripts\activate)
3. pip install flask
4. python stopwatch_app.py
5. Open http://127.0.0.1:5000

Notes:
- Default SECRET_KEY is set for convenience. For production, set SECRET_KEY env var.
"""
from flask import Flask, request, session, redirect, url_for, render_template_string, g, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import os
from pathlib import Path

DB_PATH = Path(__file__).with_name("stopwatch.db")

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-key-change-this")

# --- Database helpers ---

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(str(DB_PATH))
        db.row_factory = sqlite3.Row
    return db


def init_db():
    db = get_db()
    db.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            total_seconds INTEGER NOT NULL DEFAULT 0
        )
    ''')
    db.commit()


@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()


# --- Authentication helpers ---

def current_user():
    uid = session.get('user_id')
    if not uid:
        return None
    db = get_db()
    r = db.execute('SELECT id, username, total_seconds FROM users WHERE id = ?', (uid,)).fetchone()
    return r


# --- Routes ---

@app.before_request
def ensure_db():
    # lazily create DB tables before first request
    init_db()


@app.route('/')
def index():
    user = current_user()
    if not user:
        return redirect(url_for('login'))
    # render stopwatch UI; page includes JS that reports elapsed seconds to /save_time
    return render_template_string(INDEX_HTML, username=user['username'], total_seconds=user['total_seconds'])


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        if not username or not password:
            return render_template_string(AUTH_HTML, action='register', error='Username and password required')
        db = get_db()
        try:
            db.execute('INSERT INTO users (username, password_hash) VALUES (?, ?)',
                       (username, generate_password_hash(password)))
            db.commit()
        except sqlite3.IntegrityError:
            return render_template_string(AUTH_HTML, action='register', error='Username already taken')
        return redirect(url_for('login'))
    return render_template_string(AUTH_HTML, action='register')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        db = get_db()
        r = db.execute('SELECT id, password_hash FROM users WHERE username = ?', (username,)).fetchone()
        if r and check_password_hash(r['password_hash'], password):
            session.clear()
            session['user_id'] = r['id']
            return redirect(url_for('index'))
        return render_template_string(AUTH_HTML, action='login', error='Invalid username or password')
    return render_template_string(AUTH_HTML, action='login')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


@app.route('/save_time', methods=['POST'])
def save_time():
    # Expects JSON: {"seconds": <int>}
    user = current_user()
    if not user:
        return jsonify({'error': 'unauthenticated'}), 401
    data = request.get_json() or {}
    try:
        seconds = int(data.get('seconds', 0))
    except (TypeError, ValueError):
        return jsonify({'error': 'invalid payload'}), 400
    if seconds <= 0:
        return jsonify({'ok': True, 'total_seconds': user['total_seconds']})
    db = get_db()
    db.execute('UPDATE users SET total_seconds = total_seconds + ? WHERE id = ?', (seconds, user['id']))
    db.commit()
    new_total = db.execute('SELECT total_seconds FROM users WHERE id = ?', (user['id'],)).fetchone()['total_seconds']
    return jsonify({'ok': True, 'total_seconds': new_total})


@app.route('/profile')
def profile():
    user = current_user()
    if not user:
        return redirect(url_for('login'))
    # simple JSON about user
    return jsonify({'username': user['username'], 'total_seconds': user['total_seconds']})


# --- HTML templates ---

AUTH_HTML = '''
<!doctype html>
<html>
<head>
  <title>{{ 'Register' if action=='register' else 'Login' }}</title>
  <style>
    body { font-family: Arial, sans-serif; background:#f2f2f7; display:flex; justify-content:center; padding-top:60px; }
    .card { background:white; padding:2rem; border-radius:16px; width:340px; box-shadow:0 4px 16px rgba(0,0,0,0.1); }
    h2 { margin-top:0; text-align:center; }
    input { width:100%; padding:10px; border-radius:8px; border:1px solid #ccc; margin-top:6px; }
    button { width:100%; padding:10px; margin-top:16px; border:none; border-radius:8px; background:#4f6df5; color:white; font-size:1rem; cursor:pointer; }
    a { display:block; margin-top:12px; text-align:center; color:#4f6df5; }
    .error { color:red; text-align:center; margin-bottom:8px; }
  </style>
</head>
<body>
<div class="card">
<h2>{{ 'Register' if action=='register' else 'Login' }}</h2>
{% if error %}<p class="error">{{ error }}</p>{% endif %}
<form method="post">
  <label>Username:<br><input name="username"></label><br><br>
  <label>Password:<br><input type="password" name="password"></label>
  <button type="submit">{{ 'Register' if action=='register' else 'Login' }}</button>
</form>
{% if action=='register' %}
  <a href="{{ url_for('login') }}">Already have an account? Login</a>
{% else %}
  <a href="{{ url_for('register') }}">Create an account</a>
{% endif %}
</div>
</body>
</html>
'''

INDEX_HTML = '''
<!doctype html>
<html>
<head>
<title>Stopwatch</title>
<style>
  body { font-family: Arial, sans-serif; background:#eef1f8; padding:40px; display:flex; justify-content:center; }
  .container { background:white; padding:2rem; border-radius:20px; width:420px; box-shadow:0 4px 20px rgba(0,0,0,0.1); }
  h3 { margin-top:0; text-align:center; }
  #server-total { font-weight:bold; }
  .big { font-size:3rem; text-align:center; margin:1.5rem 0; font-weight:600; }
  button { padding:0.7rem 1rem; border:none; border-radius:10px; background:#4f6df5; color:white; cursor:pointer; font-size:1rem; margin-right:0.5rem; }
  #reset { background:#888; }
  #logout { background:#d9534f; float:right; }
  .btns { text-align:center; }
</style>
</head>
<body>
<div class="container">
<h3>Welcome, {{ username }}</h3>
<p style="text-align:center;">Total recorded time: <span id="server-total">{{ total_seconds }}</span> sec</p>
<div class="big" id="display">00:00:00</div>
<div class="btns">
  <button id="start">Start</button>
  <button id="stop" disabled>Stop</button>
  <button id="reset">Reset</button>
  <button id="logout">Logout</button>
</div>
<p style="font-size:0.9rem; color:#555; margin-top:1rem; text-align:center;">Time syncs every 10 seconds and when stopped/unloaded.</p>
<script>
// (JS unchanged)
let running = false;
let elapsed = 0;
let lastTick = null;
let syncInterval = 10000;
let syncTimer = null;
function fmt(s){const h=Math.floor(s/3600);const m=Math.floor((s%3600)/60);const sec=s%60;return String(h).padStart(2,'0')+":"+String(m).padStart(2,'0')+":"+String(sec).padStart(2,'0');}
function render(){document.getElementById('display').textContent = fmt(elapsed);}
function tick(){const now=Date.now();if(lastTick){const diff=Math.floor((now-lastTick)/1000);if(diff>0){elapsed+=diff;lastTick=now;render();}} else lastTick=now;}
function startTimer(){if(running)return;running=true;lastTick=Date.now();tick();window._tickInterval=setInterval(tick,1000);document.getElementById('start').disabled=true;document.getElementById('stop').disabled=false;syncTimer=setInterval(()=>sendElapsed(false),syncInterval);} 
function stopTimer(){if(!running)return;running=false;clearInterval(window._tickInterval);clearInterval(syncTimer);lastTick=null;sendElapsed(true);document.getElementById('start').disabled=false;document.getElementById('stop').disabled=true;}
function resetTimer(){elapsed=0;render();}
async function sendElapsed(resetOnSuccess){if(elapsed<=0)return;const toSend=elapsed;elapsed=0;render();try{const resp=await fetch('/save_time',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({seconds:toSend})});if(resp.ok){const data=await resp.json();document.getElementById('server-total').textContent=data.total_seconds;}else{elapsed+=toSend;render();}}catch(e){elapsed+=toSend;render();}}
window.addEventListener('beforeunload',()=>{if(elapsed>0){try{navigator.sendBeacon('/save_time',JSON.stringify({seconds:elapsed}));}catch(e){}}});
document.getElementById('start').onclick=startTimer;
document.getElementById('stop').onclick=stopTimer;
document.getElementById('reset').onclick=resetTimer;
document.getElementById('logout').onclick=()=>{window.location='/logout'};
render();
</script>
</div>
</body>
</html>
'''

if __name__ == '__main__':
    # create DB file nearby if not exists
    if not DB_PATH.exists():
        # ensure directory exists
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(str(DB_PATH)) as conn:
            conn.execute('PRAGMA journal_mode=WAL;')
    app.run(debug=True)
