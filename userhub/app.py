from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, Response
from flask import send_from_directory, stream_with_context
import sqlite3, os, hashlib, shutil, json, time
from datetime import datetime
from functools import wraps
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = 'avhub-secret-key-change-in-production'

DB_FILE = 'avhub.db'
UPLOAD_FOLDER = 'static/uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024  # 5MB max

ADMIN_EMAIL    = 'admin@avhub.com'
ADMIN_PASSWORD = 'Av@251153@'
ADMIN_NAME     = 'Administrator'

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ── DB ────────────────────────────────────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

def hash_pw(pw):
    return hashlib.sha256(pw.encode()).hexdigest()

def setup_db():
    conn = get_db(); c = conn.cursor()
    c.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            phone TEXT,
            is_admin INTEGER DEFAULT 0,
            is_approved INTEGER DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS profiles (
            email TEXT PRIMARY KEY,
            bio TEXT,
            profile_pic TEXT,
            join_date DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_name TEXT NOT NULL,
            user_email TEXT NOT NULL,
            message TEXT NOT NULL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS direct_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_email TEXT NOT NULL,
            receiver_email TEXT NOT NULL,
            message TEXT NOT NULL,
            is_read INTEGER DEFAULT 0,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS timeline_posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL,
            post_text TEXT NOT NULL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS admin_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_email TEXT NOT NULL,
            action TEXT NOT NULL,
            target TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        );
    ''')
    c.execute("SELECT id FROM users WHERE email=?", (ADMIN_EMAIL,))
    if not c.fetchone():
        c.execute("INSERT INTO users (name,email,password,phone,is_admin,is_approved) VALUES (?,?,?,?,1,1)",
                  (ADMIN_NAME, ADMIN_EMAIL, hash_pw(ADMIN_PASSWORD), '0000000000'))
    conn.commit(); conn.close()

# ── Auth helpers ──────────────────────────────────────────────────────────────
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_email' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('is_admin'):
            return redirect(url_for('home'))
        return f(*args, **kwargs)
    return decorated

def approved_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('is_approved') and not session.get('is_admin'):
            flash('Your account is awaiting admin approval.', 'warning')
            return redirect(url_for('home'))
        return f(*args, **kwargs)
    return decorated

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def log_action(action, target=None):
    conn = get_db(); c = conn.cursor()
    c.execute("INSERT INTO admin_log (admin_email,action,target) VALUES (?,?,?)",
              (session.get('user_email'), action, target))
    conn.commit(); conn.close()

# ── Routes ────────────────────────────────────────────────────────────────────
@app.route('/')
def home():
    return render_template('home.html')

@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        name  = request.form['name'].strip()
        email = request.form['email'].strip().lower()
        pw    = request.form['password'].strip()
        phone = request.form.get('phone','').strip()
        if not name or not email or not pw:
            flash('All fields are required.', 'danger')
            return render_template('register.html')
        if len(pw) < 6:
            flash('Password must be at least 6 characters.', 'danger')
            return render_template('register.html')
        if email == ADMIN_EMAIL:
            flash('This email is reserved.', 'danger')
            return render_template('register.html')
        try:
            conn = get_db(); c = conn.cursor()
            c.execute("INSERT INTO users (name,email,password,phone) VALUES (?,?,?,?)",
                      (name, email, hash_pw(pw), phone))
            conn.commit(); conn.close()
            flash('Registered! Waiting for admin approval before you can log in.', 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Email already registered.', 'danger')
    return render_template('register.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        email = request.form['email'].strip().lower()
        pw    = request.form['password'].strip()
        if email == ADMIN_EMAIL and pw == ADMIN_PASSWORD:
            session.update({'user_email': ADMIN_EMAIL, 'user_name': ADMIN_NAME,
                            'is_admin': True, 'is_approved': True})
            return redirect(url_for('home'))
        conn = get_db(); c = conn.cursor()
        c.execute("SELECT * FROM users WHERE email=?", (email,))
        u = c.fetchone(); conn.close()
        if u and u['password'] == hash_pw(pw):
            if u['is_approved'] != 1:
                flash('Your account is pending admin approval.', 'warning')
                return render_template('login.html')
            session.update({'user_email': email, 'user_name': u['name'],
                            'is_admin': bool(u['is_admin']), 'is_approved': True})
            return redirect(url_for('home'))
        flash('Invalid email or password.', 'danger')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))

# ── Chat ──────────────────────────────────────────────────────────────────────
@app.route('/chat')
@login_required
@approved_required
def chat():
    return render_template('chat.html')

@app.route('/api/messages')
@login_required
@approved_required
def api_messages():
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT id, user_name, user_email, message, timestamp FROM messages ORDER BY timestamp DESC LIMIT 60")
    msgs = [dict(r) for r in c.fetchall()]
    conn.close()
    return jsonify(list(reversed(msgs)))

@app.route('/api/messages/since/<int:last_id>')
@login_required
@approved_required
def api_messages_since(last_id):
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT id, user_name, user_email, message, timestamp FROM messages WHERE id > ? ORDER BY id ASC LIMIT 30", (last_id,))
    msgs = [dict(r) for r in c.fetchall()]
    conn.close()
    return jsonify(msgs)

# ── SSE Real-time stream ──────────────────────────────────────────────────────
@app.route('/api/stream')
@login_required
@approved_required
def stream():
    def event_stream():
        try:
            conn = get_db(); c = conn.cursor()
            c.execute("SELECT COALESCE(MAX(id),0) as max_id FROM messages")
            last_id = c.fetchone()['max_id']
            conn.close()
        except:
            last_id = 0

        yield f"data: {json.dumps({'type':'connected'})}\n\n"
        deadline = time.time() + 28

        while time.time() < deadline:
            time.sleep(0.7)
            try:
                conn = get_db(); c = conn.cursor()
                c.execute("SELECT id, user_name, user_email, message, timestamp FROM messages WHERE id > ? ORDER BY id ASC LIMIT 20", (last_id,))
                msgs = [dict(r) for r in c.fetchall()]
                conn.close()
                if msgs:
                    last_id = msgs[-1]['id']
                    yield f"data: {json.dumps({'type':'messages','msgs':msgs,'last_id':last_id})}\n\n"
            except:
                pass

        yield f"data: {json.dumps({'type':'reconnect'})}\n\n"

    resp = Response(stream_with_context(event_stream()), mimetype='text/event-stream')
    resp.headers['Cache-Control'] = 'no-cache'
    resp.headers['X-Accel-Buffering'] = 'no'
    resp.headers['Connection'] = 'keep-alive'
    return resp

@app.route('/api/send', methods=['POST'])
@login_required
@approved_required
def api_send():
    msg = request.json.get('message','').strip()
    if not msg: return jsonify({'ok': False})
    conn = get_db(); c = conn.cursor()
    c.execute("INSERT INTO messages (user_name,user_email,message) VALUES (?,?,?)",
              (session['user_name'], session['user_email'], msg))
    new_id = c.lastrowid
    conn.commit(); conn.close()
    return jsonify({'ok': True, 'id': new_id})

@app.route('/api/delete_message/<int:msg_id>', methods=['POST'])
@login_required
@admin_required
def api_delete_message(msg_id):
    conn = get_db(); c = conn.cursor()
    c.execute("DELETE FROM messages WHERE id=?", (msg_id,))
    conn.commit(); conn.close()
    return jsonify({'ok': True})

@app.route('/api/clear_messages', methods=['POST'])
@login_required
@admin_required
def api_clear_messages():
    conn = get_db(); c = conn.cursor()
    c.execute("DELETE FROM messages")
    conn.commit(); conn.close()
    log_action("CLEAR_ALL_MESSAGES")
    return jsonify({'ok': True})

# ── DM real-time polling ──────────────────────────────────────────────────────
@app.route('/api/dm/since/<other_email>/<int:last_id>')
@login_required
@approved_required
def api_dm_since(other_email, last_id):
    me = session['user_email']
    conn = get_db(); c = conn.cursor()
    c.execute("""SELECT id, sender_email, message, timestamp FROM direct_messages
                 WHERE id > ? AND ((sender_email=? AND receiver_email=?) OR (sender_email=? AND receiver_email=?))
                 ORDER BY id ASC LIMIT 20""", (last_id, me, other_email, other_email, me))
    msgs = [dict(r) for r in c.fetchall()]
    if msgs:
        c.execute("UPDATE direct_messages SET is_read=1 WHERE sender_email=? AND receiver_email=? AND is_read=0",
                  (other_email, me))
        conn.commit()
    conn.close()
    return jsonify(msgs)

@app.route('/api/dm/send/<other_email>', methods=['POST'])
@login_required
@approved_required
def api_dm_send(other_email):
    msg = request.json.get('message','').strip()
    if not msg: return jsonify({'ok': False})
    conn = get_db(); c = conn.cursor()
    c.execute("INSERT INTO direct_messages (sender_email,receiver_email,message) VALUES (?,?,?)",
              (session['user_email'], other_email, msg))
    new_id = c.lastrowid
    conn.commit(); conn.close()
    return jsonify({'ok': True, 'id': new_id})

# ── Inbox / DMs ───────────────────────────────────────────────────────────────
@app.route('/inbox')
@login_required
@approved_required
def inbox():
    me = session['user_email']
    conn = get_db(); c = conn.cursor()
    c.execute("""
        SELECT other_email, MAX(timestamp) as last_time
        FROM (
            SELECT receiver_email as other_email, timestamp FROM direct_messages WHERE sender_email=?
            UNION ALL
            SELECT sender_email as other_email, timestamp FROM direct_messages WHERE receiver_email=?
        ) GROUP BY other_email ORDER BY last_time DESC
    """, (me, me))
    partners = c.fetchall()
    convs = []
    for row in partners:
        other = row['other_email']
        c.execute("SELECT name FROM users WHERE email=?", (other,))
        name_row = c.fetchone()
        other_name = name_row['name'] if name_row else other
        c.execute("""SELECT message FROM direct_messages
                     WHERE (sender_email=? AND receiver_email=?) OR (sender_email=? AND receiver_email=?)
                     ORDER BY timestamp DESC LIMIT 1""", (me, other, other, me))
        last = c.fetchone()
        c.execute("SELECT COUNT(*) as cnt FROM direct_messages WHERE sender_email=? AND receiver_email=? AND is_read=0",
                  (other, me))
        unread = c.fetchone()['cnt']
        convs.append({'email': other, 'name': other_name,
                      'last_msg': last['message'] if last else '',
                      'unread': unread})
    c.execute("SELECT name, email FROM users WHERE email != ? AND email != ? AND is_approved=1 ORDER BY name",
              (me, ADMIN_EMAIL))
    all_users = [dict(r) for r in c.fetchall()]
    conn.close()
    return render_template('inbox.html', convs=convs, all_users=all_users)

@app.route('/dm/<other_email>')
@login_required
@approved_required
def dm(other_email):
    me = session['user_email']
    conn = get_db(); c = conn.cursor()
    c.execute("UPDATE direct_messages SET is_read=1 WHERE sender_email=? AND receiver_email=?",
              (other_email, me))
    conn.commit()
    c.execute("SELECT name FROM users WHERE email=?", (other_email,))
    row = c.fetchone()
    other_name = row['name'] if row else other_email
    c.execute("""SELECT id, sender_email, message, timestamp FROM direct_messages
                 WHERE (sender_email=? AND receiver_email=?) OR (sender_email=? AND receiver_email=?)
                 ORDER BY timestamp ASC LIMIT 100""", (me, other_email, other_email, me))
    messages = [dict(r) for r in c.fetchall()]
    conn.close()
    return render_template('dm.html', messages=messages, other_email=other_email, other_name=other_name)

@app.route('/dm/<other_email>/send', methods=['POST'])
@login_required
@approved_required
def dm_send(other_email):
    msg = request.form.get('message','').strip()
    if msg:
        conn = get_db(); c = conn.cursor()
        c.execute("INSERT INTO direct_messages (sender_email,receiver_email,message) VALUES (?,?,?)",
                  (session['user_email'], other_email, msg))
        conn.commit(); conn.close()
    return redirect(url_for('dm', other_email=other_email))

# ── Profile ───────────────────────────────────────────────────────────────────
@app.route('/profile', methods=['GET','POST'])
@login_required
def profile():
    me = session['user_email']
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'bio':
            bio = request.form.get('bio','').strip()
            c.execute("INSERT INTO profiles (email,bio) VALUES (?,?) ON CONFLICT(email) DO UPDATE SET bio=?",
                      (me, bio, bio))
            conn.commit()
            flash('Bio saved!', 'success')
        elif action == 'pic':
            file = request.files.get('profile_pic')
            if file and allowed_file(file.filename):
                ext = file.filename.rsplit('.',1)[1].lower()
                filename = secure_filename(f"{me.replace('@','_').replace('.','_')}.{ext}")
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(filepath)
                c.execute("INSERT INTO profiles (email,profile_pic) VALUES (?,?) ON CONFLICT(email) DO UPDATE SET profile_pic=?",
                          (me, filename, filename))
                conn.commit()
                flash('Profile picture updated!', 'success')
        elif action == 'post':
            post_text = request.form.get('post_text','').strip()
            if post_text:
                c.execute("INSERT INTO timeline_posts (email,post_text) VALUES (?,?)", (me, post_text))
                conn.commit()
        conn.close()
        return redirect(url_for('profile'))

    c.execute("""SELECT u.name, u.phone, u.email, u.created_at, p.bio, p.profile_pic
                 FROM users u LEFT JOIN profiles p ON u.email=p.email WHERE u.email=?""", (me,))
    user = dict(c.fetchone())
    c.execute("SELECT post_text, timestamp FROM timeline_posts WHERE email=? ORDER BY timestamp DESC", (me,))
    posts = [dict(r) for r in c.fetchall()]
    c.execute("SELECT COUNT(*) as cnt FROM messages WHERE user_email=?", (me,))
    msg_count = c.fetchone()['cnt']
    c.execute("SELECT COUNT(*) as cnt FROM timeline_posts WHERE email=?", (me,))
    post_count = c.fetchone()['cnt']
    conn.close()
    return render_template('profile.html', user=user, posts=posts, msg_count=msg_count, post_count=post_count)

# ── Snake ─────────────────────────────────────────────────────────────────────
@app.route('/snake')
@login_required
def snake():
    return render_template('snake.html')

# ── Admin ─────────────────────────────────────────────────────────────────────
@app.route('/admin')
@login_required
@admin_required
def admin():
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT * FROM users WHERE email != ? ORDER BY created_at DESC", (ADMIN_EMAIL,))
    users = [dict(r) for r in c.fetchall()]
    c.execute("SELECT COUNT(*) as cnt FROM messages")
    msg_count = c.fetchone()['cnt']
    c.execute("SELECT * FROM admin_log ORDER BY timestamp DESC LIMIT 20")
    logs = [dict(r) for r in c.fetchall()]
    conn.close()
    pending  = [u for u in users if u['is_approved'] == 0]
    approved = [u for u in users if u['is_approved'] == 1]
    rejected = [u for u in users if u['is_approved'] == -1]
    return render_template('admin.html', pending=pending, approved=approved,
                           rejected=rejected, msg_count=msg_count, logs=logs,
                           total_users=len(users))

@app.route('/admin/approve/<email>')
@login_required
@admin_required
def admin_approve(email):
    conn = get_db(); c = conn.cursor()
    c.execute("UPDATE users SET is_approved=1 WHERE email=?", (email,))
    conn.commit(); conn.close()
    log_action("APPROVE_USER", email)
    flash(f'Approved {email}', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/reject/<email>')
@login_required
@admin_required
def admin_reject(email):
    conn = get_db(); c = conn.cursor()
    c.execute("UPDATE users SET is_approved=-1 WHERE email=?", (email,))
    conn.commit(); conn.close()
    log_action("REJECT_USER", email)
    flash(f'Rejected {email}', 'warning')
    return redirect(url_for('admin'))

@app.route('/admin/delete/<email>')
@login_required
@admin_required
def admin_delete(email):
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT profile_pic FROM profiles WHERE email=?", (email,))
    row = c.fetchone()
    if row and row['profile_pic']:
        try: os.remove(os.path.join(app.config['UPLOAD_FOLDER'], row['profile_pic']))
        except: pass
    for tbl in ['users','profiles','timeline_posts']:
        c.execute(f"DELETE FROM {tbl} WHERE email=?", (email,))
    c.execute("DELETE FROM direct_messages WHERE sender_email=? OR receiver_email=?", (email, email))
    c.execute("DELETE FROM messages WHERE user_email=?", (email,))
    conn.commit(); conn.close()
    log_action("DELETE_USER", email)
    flash(f'Deleted {email}', 'danger')
    return redirect(url_for('admin'))

@app.route('/admin/clear_old/<int:days>')
@login_required
@admin_required
def admin_clear_old(days):
    conn = get_db(); c = conn.cursor()
    c.execute("DELETE FROM messages WHERE timestamp < datetime('now', ?)", (f'-{days} days',))
    deleted = c.rowcount
    conn.commit(); conn.close()
    log_action(f"CLEAR_MSGS_{days}D", f"{deleted} deleted")
    flash(f'Deleted {deleted} messages older than {days} days.', 'success')
    return redirect(url_for('admin'))

if __name__ == '__main__':
    setup_db()
    app.run(debug=True, threaded=True)