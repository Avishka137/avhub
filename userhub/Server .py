"""
UserHub - Flask + SocketIO Real-Time Server
Deploy to Railway / Render / Fly.io
Install: pip install flask flask-socketio flask-cors eventlet python-dotenv
Run:     python server.py  (dev)  |  gunicorn --worker-class eventlet -w 1 server:app (prod)
"""

import os
import sqlite3
import hashlib
from datetime import datetime
from flask import Flask, request, jsonify
from flask_socketio import SocketIO, emit, join_room, leave_room
from flask_cors import CORS

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'userhub-secret-change-me')
CORS(app, resources={r"/*": {"origins": "*"}})
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='eventlet',
                    ping_timeout=60, ping_interval=25)

# ── Database ──────────────────────────────────────────────────────────────────
DB_FILE = os.environ.get('DB_PATH', 'userhub.db')
ADMIN_EMAIL    = "admin@userhub.com"
ADMIN_PASSWORD = "Admin@1234"
ADMIN_NAME     = "Administrator"

def get_db():
    conn = sqlite3.connect(DB_FILE, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn

def hash_pw(pw): return hashlib.sha256(pw.encode()).hexdigest()
def verify_pw(pw, h): return hash_pw(pw) == h

def setup_db():
    conn = get_db(); c = conn.cursor()
    c.executescript("""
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
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_name TEXT NOT NULL,
            user_email TEXT NOT NULL,
            message TEXT NOT NULL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            bio TEXT,
            join_date DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS timeline_posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL,
            post_text TEXT NOT NULL,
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
        CREATE TABLE IF NOT EXISTS admin_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_email TEXT NOT NULL,
            action TEXT NOT NULL,
            target TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        );
    """)
    # Ensure admin exists
    c.execute("SELECT id FROM users WHERE email=?", (ADMIN_EMAIL,))
    if not c.fetchone():
        c.execute("INSERT INTO users (name,email,password,phone,is_admin,is_approved) VALUES (?,?,?,?,1,1)",
                  (ADMIN_NAME, ADMIN_EMAIL, hash_pw(ADMIN_PASSWORD), "0000000000"))
    conn.commit(); conn.close()

setup_db()

# ── Connected users tracker ───────────────────────────────────────────────────
online_users = {}   # sid -> {email, name}

# ═════════════════════════════════════════════════════════════════════════════
#  REST API  (used by Kivy for auth, registration, profile, admin)
# ═════════════════════════════════════════════════════════════════════════════

@app.route('/ping')
def ping(): return jsonify({'status': 'ok', 'time': str(datetime.now())})

# ── Auth ──────────────────────────────────────────────────────────────────────
@app.route('/api/register', methods=['POST'])
def register():
    d = request.json
    name = d.get('name','').strip()
    email = d.get('email','').strip().lower()
    pw = d.get('password','').strip()
    phone = d.get('phone','').strip()
    if not name or not email or not pw:
        return jsonify({'ok': False, 'error': 'missing_fields'})
    if '@' not in email:
        return jsonify({'ok': False, 'error': 'invalid_email'})
    if len(pw) < 6:
        return jsonify({'ok': False, 'error': 'short_password'})
    if email == ADMIN_EMAIL.lower():
        return jsonify({'ok': False, 'error': 'reserved_email'})
    try:
        conn = get_db()
        conn.execute("INSERT INTO users (name,email,password,phone,is_admin,is_approved) VALUES (?,?,?,?,0,0)",
                     (name, email, hash_pw(pw), phone))
        conn.commit(); conn.close()
        return jsonify({'ok': True})
    except sqlite3.IntegrityError:
        return jsonify({'ok': False, 'error': 'duplicate_email'})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)})

@app.route('/api/login', methods=['POST'])
def login():
    d = request.json
    email = d.get('email','').strip().lower()
    pw = d.get('password','').strip()
    # Admin shortcut
    if email == ADMIN_EMAIL.lower() and pw == ADMIN_PASSWORD:
        return jsonify({'ok': True, 'name': ADMIN_NAME, 'email': ADMIN_EMAIL,
                        'is_admin': True, 'is_approved': True})
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT name,password,is_admin,is_approved FROM users WHERE email=?", (email,))
    row = c.fetchone(); conn.close()
    if row and verify_pw(pw, row['password']):
        return jsonify({'ok': True, 'name': row['name'], 'email': email,
                        'is_admin': bool(row['is_admin']), 'is_approved': bool(row['is_approved'])})
    return jsonify({'ok': False, 'error': 'invalid_credentials'})

# ── Users ─────────────────────────────────────────────────────────────────────
@app.route('/api/users')
def get_users():
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT name,email,is_admin,created_at,is_approved FROM users WHERE email!=? ORDER BY created_at DESC",
              (ADMIN_EMAIL,))
    rows = [dict(r) for r in c.fetchall()]; conn.close()
    return jsonify(rows)

@app.route('/api/users/pending')
def get_pending():
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT name,email,created_at FROM users WHERE is_approved=0 AND email!=? ORDER BY created_at DESC",
              (ADMIN_EMAIL,))
    rows = [dict(r) for r in c.fetchall()]; conn.close()
    return jsonify(rows)

@app.route('/api/users/approved')
def get_approved():
    """All approved non-admin users (for DM picker)"""
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT name,email FROM users WHERE is_approved=1 AND email!=? ORDER BY name",
              (ADMIN_EMAIL,))
    rows = [dict(r) for r in c.fetchall()]; conn.close()
    return jsonify(rows)

@app.route('/api/users/approve', methods=['POST'])
def approve_user():
    email = request.json.get('email')
    conn = get_db()
    conn.execute("UPDATE users SET is_approved=1 WHERE email=?", (email,))
    conn.execute("INSERT INTO admin_log (admin_email,action,target) VALUES (?,?,?)",
                 (request.json.get('admin_email', ADMIN_EMAIL), 'APPROVE_USER', email))
    conn.commit(); conn.close()
    # Notify all admins via socket
    socketio.emit('admin_update', {'action': 'user_approved', 'email': email}, room='admins')
    return jsonify({'ok': True})

@app.route('/api/users/reject', methods=['POST'])
def reject_user():
    email = request.json.get('email')
    conn = get_db()
    conn.execute("UPDATE users SET is_approved=-1 WHERE email=?", (email,))
    conn.execute("INSERT INTO admin_log (admin_email,action,target) VALUES (?,?,?)",
                 (request.json.get('admin_email', ADMIN_EMAIL), 'REJECT_USER', email))
    conn.commit(); conn.close()
    socketio.emit('admin_update', {'action': 'user_rejected', 'email': email}, room='admins')
    return jsonify({'ok': True})

@app.route('/api/users/delete', methods=['POST'])
def delete_user():
    email = request.json.get('email')
    conn = get_db()
    conn.execute("DELETE FROM users WHERE email=?", (email,))
    conn.execute("DELETE FROM profiles WHERE email=?", (email,))
    conn.execute("DELETE FROM timeline_posts WHERE email=?", (email,))
    conn.execute("DELETE FROM direct_messages WHERE sender_email=? OR receiver_email=?", (email, email))
    conn.execute("INSERT INTO admin_log (admin_email,action,target) VALUES (?,?,?)",
                 (request.json.get('admin_email', ADMIN_EMAIL), 'DELETE_USER', email))
    conn.commit(); conn.close()
    socketio.emit('admin_update', {'action': 'user_deleted', 'email': email}, room='admins')
    return jsonify({'ok': True})

# ── Stats ─────────────────────────────────────────────────────────────────────
@app.route('/api/stats')
def stats():
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM users WHERE email!=?", (ADMIN_EMAIL,)); total = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM users WHERE is_approved=0 AND email!=?", (ADMIN_EMAIL,)); pending = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM messages"); msgs = c.fetchone()[0]
    conn.close()
    return jsonify({'total_users': total, 'pending': pending, 'messages': msgs})

# ── Chat messages (history) ───────────────────────────────────────────────────
@app.route('/api/messages')
def get_messages():
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT id,user_name,user_email,message,timestamp FROM messages ORDER BY timestamp DESC LIMIT 60")
    rows = [dict(r) for r in c.fetchall()]; conn.close()
    return jsonify(list(reversed(rows)))

@app.route('/api/messages/delete', methods=['POST'])
def delete_message():
    msg_id = request.json.get('id')
    conn = get_db()
    conn.execute("DELETE FROM messages WHERE id=?", (msg_id,))
    conn.commit(); conn.close()
    socketio.emit('message_deleted', {'id': msg_id}, room='chat')
    return jsonify({'ok': True})

@app.route('/api/messages/clear', methods=['POST'])
def clear_messages():
    days = request.json.get('days')  # None = all
    conn = get_db(); c = conn.cursor()
    if days:
        c.execute("DELETE FROM messages WHERE timestamp < datetime('now', ?)", (f'-{days} days',))
    else:
        c.execute("DELETE FROM messages")
    deleted = c.rowcount
    conn.execute("INSERT INTO admin_log (admin_email,action,target) VALUES (?,?,?)",
                 (request.json.get('admin_email', ADMIN_EMAIL), f'CLEAR_MESSAGES', str(days or 'ALL')))
    conn.commit(); conn.close()
    socketio.emit('chat_cleared', {'deleted': deleted}, room='chat')
    return jsonify({'ok': True, 'deleted': deleted})

# ── Admin log ─────────────────────────────────────────────────────────────────
@app.route('/api/admin/log')
def admin_log():
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT admin_email,action,target,timestamp FROM admin_log ORDER BY timestamp DESC LIMIT 20")
    rows = [dict(r) for r in c.fetchall()]; conn.close()
    return jsonify(rows)

# ── Profile ───────────────────────────────────────────────────────────────────
@app.route('/api/profile/<email>')
def get_profile(email):
    conn = get_db(); c = conn.cursor()
    c.execute("""SELECT u.name,u.phone,u.created_at,p.bio,p.join_date
                 FROM users u LEFT JOIN profiles p ON u.email=p.email
                 WHERE u.email=?""", (email,))
    row = c.fetchone(); conn.close()
    if row: return jsonify({'ok': True, 'profile': dict(row)})
    return jsonify({'ok': False})

@app.route('/api/profile/update', methods=['POST'])
def update_profile():
    d = request.json
    email = d.get('email')
    bio = d.get('bio', '')
    conn = get_db()
    conn.execute("""INSERT OR REPLACE INTO profiles (email, bio, join_date)
                    VALUES (?, ?, COALESCE((SELECT join_date FROM profiles WHERE email=?), CURRENT_TIMESTAMP))""",
                 (email, bio, email))
    conn.commit(); conn.close()
    return jsonify({'ok': True})

# ── Timeline ──────────────────────────────────────────────────────────────────
@app.route('/api/timeline/<email>')
def get_timeline(email):
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT post_text,timestamp FROM timeline_posts WHERE email=? ORDER BY timestamp DESC", (email,))
    rows = [dict(r) for r in c.fetchall()]; conn.close()
    return jsonify(rows)

@app.route('/api/timeline/post', methods=['POST'])
def post_timeline():
    d = request.json
    conn = get_db()
    conn.execute("INSERT INTO timeline_posts (email,post_text) VALUES (?,?)",
                 (d['email'], d['text']))
    conn.commit(); conn.close()
    return jsonify({'ok': True})

# ── Direct Messages ───────────────────────────────────────────────────────────
@app.route('/api/dm/<user1>/<user2>')
def get_dm(user1, user2):
    conn = get_db(); c = conn.cursor()
    c.execute("""SELECT id,sender_email,message,timestamp FROM direct_messages
                 WHERE (sender_email=? AND receiver_email=?) OR (sender_email=? AND receiver_email=?)
                 ORDER BY timestamp ASC LIMIT 100""", (user1, user2, user2, user1))
    rows = [dict(r) for r in c.fetchall()]; conn.close()
    return jsonify(rows)

@app.route('/api/dm/conversations/<email>')
def get_conversations(email):
    conn = get_db(); c = conn.cursor()
    c.execute("""SELECT other_email, MAX(timestamp) as last_time FROM (
                     SELECT receiver_email as other_email, timestamp FROM direct_messages WHERE sender_email=?
                     UNION ALL
                     SELECT sender_email as other_email, timestamp FROM direct_messages WHERE receiver_email=?
                 ) GROUP BY other_email ORDER BY last_time DESC""", (email, email))
    partners = c.fetchall()
    result = []
    for p in partners:
        other = p['other_email']
        c.execute("""SELECT message FROM direct_messages
                     WHERE (sender_email=? AND receiver_email=?) OR (sender_email=? AND receiver_email=?)
                     ORDER BY timestamp DESC LIMIT 1""", (email, other, other, email))
        lm = c.fetchone()
        c.execute("SELECT name FROM users WHERE email=?", (other,))
        nm = c.fetchone()
        c.execute("SELECT COUNT(*) FROM direct_messages WHERE sender_email=? AND receiver_email=? AND is_read=0",
                  (other, email))
        unread = c.fetchone()[0]
        result.append({'email': other, 'name': nm['name'] if nm else other,
                       'last_msg': lm['message'] if lm else '', 'unread': unread})
    conn.close()
    return jsonify(result)

@app.route('/api/dm/read', methods=['POST'])
def mark_read():
    d = request.json
    conn = get_db()
    conn.execute("UPDATE direct_messages SET is_read=1 WHERE sender_email=? AND receiver_email=?",
                 (d['other_email'], d['my_email']))
    conn.commit(); conn.close()
    return jsonify({'ok': True})

# ═════════════════════════════════════════════════════════════════════════════
#  SOCKET.IO EVENTS  (real-time chat + DMs)
# ═════════════════════════════════════════════════════════════════════════════

@socketio.on('connect')
def on_connect():
    print(f"[WS] Client connected: {request.sid}")

@socketio.on('disconnect')
def on_disconnect():
    user = online_users.pop(request.sid, None)
    if user:
        socketio.emit('user_offline', {'email': user['email'], 'name': user['name']}, room='chat')
    print(f"[WS] Client disconnected: {request.sid}")

@socketio.on('join')
def on_join(data):
    """Called after login. data = {email, name, is_admin, is_approved}"""
    email = data.get('email')
    name  = data.get('name')
    online_users[request.sid] = {'email': email, 'name': name}

    join_room('chat')
    join_room(f'user_{email}')   # private room for DMs / notifications

    if data.get('is_admin'):
        join_room('admins')

    # Tell everyone this user is online
    emit('user_online', {'email': email, 'name': name}, room='chat')
    # Send current online list to the newly joined user
    emit('online_list', [v for v in online_users.values()], to=request.sid)
    print(f"[WS] {name} joined chat")

@socketio.on('leave')
def on_leave(data):
    email = data.get('email')
    leave_room('chat')
    leave_room(f'user_{email}')
    online_users.pop(request.sid, None)
    emit('user_offline', {'email': email}, room='chat')

@socketio.on('send_message')
def on_send_message(data):
    """data = {user_name, user_email, message}"""
    user_name  = data.get('user_name', '')
    user_email = data.get('user_email', '')
    message    = data.get('message', '').strip()
    if not message: return

    # Save to DB
    conn = get_db(); c = conn.cursor()
    c.execute("INSERT INTO messages (user_name,user_email,message) VALUES (?,?,?)",
              (user_name, user_email, message))
    msg_id = c.lastrowid
    timestamp = str(datetime.now())
    conn.commit(); conn.close()

    # Broadcast to everyone in 'chat' room immediately
    socketio.emit('new_message', {
        'id': msg_id,
        'user_name': user_name,
        'user_email': user_email,
        'message': message,
        'timestamp': timestamp
    }, room='chat')

@socketio.on('delete_message')
def on_delete_message(data):
    """Admin only. data = {id}"""
    msg_id = data.get('id')
    conn = get_db()
    conn.execute("DELETE FROM messages WHERE id=?", (msg_id,))
    conn.commit(); conn.close()
    socketio.emit('message_deleted', {'id': msg_id}, room='chat')

@socketio.on('send_dm')
def on_send_dm(data):
    """data = {sender_email, sender_name, receiver_email, message}"""
    sender_email   = data.get('sender_email')
    sender_name    = data.get('sender_name')
    receiver_email = data.get('receiver_email')
    message        = data.get('message', '').strip()
    if not message: return

    conn = get_db(); c = conn.cursor()
    c.execute("INSERT INTO direct_messages (sender_email,receiver_email,message) VALUES (?,?,?)",
              (sender_email, receiver_email, message))
    msg_id = c.lastrowid
    timestamp = str(datetime.now())
    conn.commit(); conn.close()

    payload = {
        'id': msg_id,
        'sender_email': sender_email,
        'sender_name': sender_name,
        'receiver_email': receiver_email,
        'message': message,
        'timestamp': timestamp
    }
    # Send to receiver's private room
    socketio.emit('new_dm', payload, room=f'user_{receiver_email}')
    # Echo back to sender too (so their own DM screen updates)
    socketio.emit('new_dm', payload, room=f'user_{sender_email}')

@socketio.on('typing')
def on_typing(data):
    """data = {user_name, room} — broadcast typing indicator"""
    emit('user_typing', {'user_name': data.get('user_name')},
         room=data.get('room', 'chat'), include_self=False)

# ═════════════════════════════════════════════════════════════════════════════
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    print(f"🚀 UserHub server starting on port {port}")
    socketio.run(app, host='0.0.0.0', port=port, debug=False)