"""
UserHub Kivy Client — Real-Time Edition
Requires: pip install kivy python-socketio[client] requests
Set SERVER_URL below to your Railway/Render deployment URL.
"""

import threading
import requests
import socketio as sio_lib

from kivy.app import App
from kivy.uix.screenmanager import Screen, ScreenManager, FadeTransition
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.core.window import Window
from kivy.uix.scrollview import ScrollView
from kivy.clock import Clock, mainthread
from kivy.uix.image import Image
from kivy.uix.popup import Popup
from kivy.uix.widget import Widget
from kivy.graphics import Color, Rectangle, RoundedRectangle, Ellipse
from kivy.metrics import dp

# ══════════════════════════════════════════════════════════════════════════════
#  ⚙️  CONFIGURATION  — change this to your deployed server URL
# ══════════════════════════════════════════════════════════════════════════════
SERVER_URL = "https://your-app.railway.app"   # ← PUT YOUR RAILWAY URL HERE
# For local testing use: SERVER_URL = "http://127.0.0.1:5000"
# ══════════════════════════════════════════════════════════════════════════════

# ── Palette ───────────────────────────────────────────────────────────────────
PRIMARY       = (0.10, 0.38, 0.78, 1)
PRIMARY_DARK  = (0.05, 0.20, 0.48, 1)
PRIMARY_LIGHT = (0.58, 0.82, 0.96, 1)
ACCENT        = (0.22, 0.52, 0.90, 1)
ACCENT2       = (0.06, 0.28, 0.62, 1)
BG_LIGHT      = (0.93, 0.95, 0.98, 1)
CARD_BG       = (1,    1,    1,    1)
TEXT_DARK     = (0.07, 0.17, 0.27, 1)
TEXT_MUTED    = (0.45, 0.55, 0.65, 1)
WHITE         = (1,    1,    1,    1)
DANGER        = (0.75, 0.15, 0.15, 1)
SUCCESS_GREEN = (0.10, 0.60, 0.25, 1)
WARNING       = (0.85, 0.55, 0.05, 1)
INBOX_COLOR   = (0.08, 0.50, 0.72, 1)
ADMIN_NAME    = "Administrator"
ADMIN_EMAIL   = "admin@userhub.com"

USER_COLORS = [
    (0.22, 0.52, 0.90, 1), (0.06, 0.70, 0.50, 1), (0.85, 0.30, 0.35, 1),
    (0.40, 0.60, 0.90, 1), (0.10, 0.60, 0.75, 1), (0.90, 0.50, 0.20, 1),
    (0.50, 0.20, 0.70, 1), (0.20, 0.75, 0.60, 1), (0.75, 0.35, 0.60, 1),
    (0.30, 0.50, 0.80, 1),
]

Window.size = (400, 700)
Window.clearcolor = BG_LIGHT

# ── Session state ─────────────────────────────────────────────────────────────
current_user        = None
current_user_email  = None
is_admin            = False
is_approved         = False
user_color_map      = {}
dm_target_email     = None
dm_target_name      = None

def get_user_color(name):
    if name not in user_color_map:
        user_color_map[name] = USER_COLORS[sum(ord(c) for c in name) % len(USER_COLORS)]
    return user_color_map[name]

# ── HTTP helpers ──────────────────────────────────────────────────────────────
def api(path, method='GET', data=None, timeout=10):
    url = f"{SERVER_URL}{path}"
    try:
        if method == 'GET':
            r = requests.get(url, timeout=timeout)
        else:
            r = requests.post(url, json=data, timeout=timeout)
        return r.json()
    except requests.exceptions.ConnectionError:
        return {'ok': False, 'error': 'connection_error'}
    except Exception as e:
        return {'ok': False, 'error': str(e)}

# ── SocketIO client (singleton) ───────────────────────────────────────────────
sio = sio_lib.Client(reconnection=True, reconnection_attempts=10,
                     reconnection_delay=2, logger=False, engineio_logger=False)
_sio_connected = False

def connect_socket():
    global _sio_connected
    if _sio_connected: return
    def _connect():
        try:
            sio.connect(SERVER_URL, transports=['websocket', 'polling'],
                        wait_timeout=10)
        except Exception as e:
            print(f"[Socket] connect error: {e}")
    threading.Thread(target=_connect, daemon=True).start()

@sio.event
def connect():
    global _sio_connected
    _sio_connected = True
    print("[Socket] Connected to server")
    if current_user_email:
        sio.emit('join', {'email': current_user_email, 'name': current_user,
                          'is_admin': is_admin, 'is_approved': is_approved})

@sio.event
def disconnect():
    global _sio_connected
    _sio_connected = False
    print("[Socket] Disconnected from server")


# ══════════════════════════════════════════════════════════════════════════════
#  UI HELPERS
# ══════════════════════════════════════════════════════════════════════════════
def make_rounded_button(text, bg_color, text_color=WHITE, height=50, radius=12):
    btn = Button(text=text, size_hint_y=None, height=dp(height),
                 background_normal='', background_color=(0, 0, 0, 0),
                 color=text_color, font_size='15sp', bold=True)
    with btn.canvas.before:
        Color(*bg_color)
        btn._bg = RoundedRectangle(pos=btn.pos, size=btn.size, radius=[dp(radius)])
    btn.bind(pos=lambda w, v: setattr(w._bg, 'pos', v),
             size=lambda w, v: setattr(w._bg, 'size', v))
    return btn

def make_card(padding=16, spacing=10):
    card = BoxLayout(orientation='vertical', padding=dp(padding),
                     spacing=dp(spacing), size_hint_y=None)
    with card.canvas.before:
        Color(0.10, 0.40, 0.80, 0.04)
        card._shadow = RoundedRectangle(pos=(card.x+dp(2), card.y-dp(2)),
                                        size=card.size, radius=[dp(14)])
        Color(*CARD_BG)
        card._bg = RoundedRectangle(pos=card.pos, size=card.size, radius=[dp(14)])
    card.bind(
        pos=lambda w, v: (setattr(w._shadow, 'pos', (v[0]+dp(2), v[1]-dp(2))),
                          setattr(w._bg, 'pos', v)),
        size=lambda w, v: (setattr(w._shadow, 'size', v), setattr(w._bg, 'size', v))
    )
    return card

def styled_input(hint, is_password=False):
    inp = TextInput(hint_text=hint, password=is_password, multiline=False,
                    size_hint_y=None, height=dp(50), background_color=(1,1,1,1),
                    foreground_color=TEXT_DARK, hint_text_color=(*TEXT_MUTED[:3], 0.6),
                    cursor_color=PRIMARY, padding=[dp(16), dp(14)], font_size='14sp',
                    background_normal='', background_active='')
    with inp.canvas.after:
        Color(*PRIMARY_LIGHT)
        inp._border = Rectangle(pos=inp.pos, size=(inp.width, dp(2)))
    inp.bind(pos=lambda w, v: setattr(w._border, 'pos', (v[0], v[1])),
             size=lambda w, v: setattr(w._border, 'size', (v[0], dp(2))))
    return inp

def section_label(text, color=ACCENT):
    lbl = Label(text=text.upper(), font_size='10sp', color=color,
                size_hint_y=None, height=dp(28), halign='left', valign='middle', bold=True)
    lbl.bind(size=lbl.setter('text_size'))
    return lbl


# ── Hero header widget ────────────────────────────────────────────────────────
class HeroHeader(Widget):
    def __init__(self, icon='👤', title='', subtitle='', bg1=PRIMARY, bg2=PRIMARY_DARK,
                 height=220, **kwargs):
        super().__init__(size_hint_y=None, height=dp(height), **kwargs)
        self.icon = icon; self.title_text = title; self.subtitle_text = subtitle
        self.bg1 = bg1; self.bg2 = bg2
        self.bind(pos=self._draw, size=self._draw)

    def _draw(self, *args):
        self.canvas.clear()
        with self.canvas:
            Color(*self.bg2); Rectangle(pos=self.pos, size=self.size)
            Color(*self.bg1, 0.55)
            Ellipse(pos=(self.x-dp(50), self.y+self.height*0.30), size=(dp(220), dp(220)))
            Color(*self.bg1, 0.40)
            Ellipse(pos=(self.x+self.width-dp(120), self.y+self.height*0.45), size=(dp(180), dp(180)))
            Color(1,1,1,0.14)
            Ellipse(pos=(self.x+self.width/2-dp(44), self.y+self.height*0.40), size=(dp(88), dp(88)))
            Color(*self.bg2)
            RoundedRectangle(pos=(self.x,self.y), size=(self.width,dp(36)), radius=[0,0,dp(30),dp(30)])

        for attr, text, font, bold, yoff, h in [
            ('_icon_lbl',  self.icon,          '36sp', True,  self.height*0.38, dp(80)),
            ('_title_lbl', self.title_text,    '22sp', True,  dp(52),          dp(34)),
            ('_sub_lbl',   self.subtitle_text, '13sp', False, dp(26),          dp(28)),
        ]:
            if not hasattr(self, attr):
                lbl = Label(font_size=font, bold=bold,
                            color=WHITE if bold else (1,1,1,0.80))
                self.add_widget(lbl); setattr(self, attr, lbl)
            lbl = getattr(self, attr)
            lbl.text = text
            lbl.pos  = (self.x, self.y + yoff)
            lbl.size = (self.width, h)
            lbl.halign = 'center'; lbl.valign = 'middle'
            lbl.text_size = lbl.size


# ══════════════════════════════════════════════════════════════════════════════
#  HOME SCREEN
# ══════════════════════════════════════════════════════════════════════════════
class HomeScreen(Screen):
    def build(self):
        root = BoxLayout(orientation='vertical')
        hero = HeroHeader(icon='🌐', title='User Hub', subtitle='Connect · Chat · Share',
                          bg1=PRIMARY, bg2=PRIMARY_DARK, height=220)
        root.add_widget(hero)

        bar = BoxLayout(size_hint_y=None, height=dp(36), padding=[dp(20), dp(4)])
        with bar.canvas.before:
            Color(*PRIMARY, 0.06)
            bar._bg = Rectangle(pos=bar.pos, size=bar.size)
        bar.bind(pos=lambda w, v: setattr(w._bg, 'pos', v),
                 size=lambda w, v: setattr(w._bg, 'size', v))
        self.status_lbl = Label(text='  Not logged in', font_size='12sp',
                                color=TEXT_MUTED, halign='left', valign='middle', markup=True)
        self.status_lbl.bind(size=self.status_lbl.setter('text_size'))
        bar.add_widget(self.status_lbl); root.add_widget(bar)

        # Connection indicator
        self.conn_lbl = Label(text='🔴 Offline', font_size='10sp', color=DANGER,
                              size_hint_y=None, height=dp(20), halign='center')
        self.conn_lbl.bind(size=self.conn_lbl.setter('text_size'))
        root.add_widget(self.conn_lbl)

        scroll = ScrollView(size_hint_y=1)
        inner = BoxLayout(orientation='vertical', padding=dp(20), spacing=dp(12), size_hint_y=None)
        inner.bind(minimum_height=inner.setter('height'))

        inner.add_widget(section_label('Account'))
        row1 = BoxLayout(spacing=dp(10), size_hint_y=None, height=dp(52))
        b_reg = make_rounded_button('  Register', PRIMARY, height=52)
        b_log = make_rounded_button('  Login', ACCENT, height=52)
        b_reg.bind(on_press=lambda *_: setattr(self.manager, 'current', 'register'))
        b_log.bind(on_press=lambda *_: setattr(self.manager, 'current', 'login'))
        row1.add_widget(b_reg); row1.add_widget(b_log); inner.add_widget(row1)

        inner.add_widget(section_label('Explore'))
        b_view = make_rounded_button('  👥  Community Members', (1,1,1,1), text_color=PRIMARY_DARK, height=52)
        b_view.bind(on_press=lambda *_: setattr(self.manager, 'current', 'view'))
        inner.add_widget(b_view)
        b_chat = make_rounded_button('  💬  Chat Room', ACCENT, height=52)
        b_chat.bind(on_press=self.go_chat); inner.add_widget(b_chat)

        inner.add_widget(section_label('You'))
        b_prof = make_rounded_button('  🪪  My Profile', (1,1,1,1), text_color=PRIMARY_DARK, height=52)
        b_prof.bind(on_press=self.go_profile); inner.add_widget(b_prof)

        self.inbox_btn = make_rounded_button('  📬  Inbox', INBOX_COLOR, height=52)
        self.inbox_btn.bind(on_press=self.go_inbox)
        self.inbox_btn.opacity = 0; self.inbox_btn.disabled = True
        inner.add_widget(self.inbox_btn)

        self.pending_lbl = Label(text='', font_size='12sp', color=WARNING,
                                 size_hint_y=None, height=dp(0), halign='center', markup=True)
        self.pending_lbl.bind(size=self.pending_lbl.setter('text_size'))
        inner.add_widget(self.pending_lbl)

        self.admin_btn = make_rounded_button('  🛡️  Admin Panel', (0.50, 0.10, 0.70, 1), height=52)
        self.admin_btn.bind(on_press=lambda *_: setattr(self.manager, 'current', 'admin'))
        self.admin_btn.opacity = 0; self.admin_btn.disabled = True
        inner.add_widget(self.admin_btn)

        self.logout_btn = make_rounded_button('  Logout', DANGER, height=44)
        self.logout_btn.bind(on_press=self.do_logout)
        self.logout_btn.opacity = 0; self.logout_btn.disabled = True
        inner.add_widget(self.logout_btn)

        scroll.add_widget(inner); root.add_widget(scroll)
        self.add_widget(root)

    def on_enter(self):
        # Check server connection
        Clock.schedule_once(self._check_connection, 0.5)
        self._refresh_ui()

    def _check_connection(self, *_):
        def check():
            r = api('/ping')
            Clock.schedule_once(lambda dt: self._set_conn(r.get('ok') or r.get('status') == 'ok'), 0)
        threading.Thread(target=check, daemon=True).start()

    @mainthread
    def _set_conn(self, ok):
        if ok:
            self.conn_lbl.text = '🟢 Connected to server'
            self.conn_lbl.color = SUCCESS_GREEN
        else:
            self.conn_lbl.text = f'🔴 Cannot reach server — check SERVER_URL in app'
            self.conn_lbl.color = DANGER

    def _refresh_ui(self):
        if current_user:
            badge = '  [color=cc00cc][b]👑 ADMIN[/b][/color]' if is_admin else ''
            pb = '  [color=ffaa00]⏳ Pending[/color]' if (not is_admin and not is_approved) else ''
            self.status_lbl.text = f'✅  [color=ffc018][b]{current_user}[/b][/color]{badge}{pb}'
            self.logout_btn.opacity = 1; self.logout_btn.disabled = False
            if is_approved or is_admin:
                self.inbox_btn.opacity = 1; self.inbox_btn.disabled = False
            else:
                self.inbox_btn.opacity = 0; self.inbox_btn.disabled = True
            if not is_admin and not is_approved:
                self.pending_lbl.text = '⏳  Your account is awaiting admin approval'
                self.pending_lbl.height = dp(30)
            else:
                self.pending_lbl.text = ''; self.pending_lbl.height = dp(0)
            if is_admin:
                self.admin_btn.opacity = 1; self.admin_btn.disabled = False
                def fetch_pending(*_):
                    r = api('/api/stats')
                    p = r.get('pending', 0)
                    Clock.schedule_once(lambda dt: setattr(
                        self.admin_btn, 'text',
                        f'  🛡️  Admin Panel ({p} pending)' if p else '  🛡️  Admin Panel'
                    ), 0)
                threading.Thread(target=fetch_pending, daemon=True).start()
            else:
                self.admin_btn.opacity = 0; self.admin_btn.disabled = True
        else:
            self.status_lbl.text = 'Not logged in'
            self.logout_btn.opacity = 0; self.logout_btn.disabled = True
            self.admin_btn.opacity = 0; self.admin_btn.disabled = True
            self.inbox_btn.opacity = 0; self.inbox_btn.disabled = True
            self.pending_lbl.text = ''; self.pending_lbl.height = dp(0)

    def go_chat(self, *_):
        if not current_user: self.status_lbl.text = '⚠️  Please login first'; return
        if not is_admin and not is_approved: self.status_lbl.text = '⏳  Waiting for admin approval'; return
        self.manager.current = 'chat'

    def go_profile(self, *_):
        if current_user: self.manager.current = 'profile'
        else: self.status_lbl.text = '⚠️  Please login first'

    def go_inbox(self, *_):
        if current_user and (is_approved or is_admin): self.manager.current = 'inbox'
        else: self.status_lbl.text = '⚠️  Please login first'

    def do_logout(self, *_):
        global current_user, current_user_email, is_admin, is_approved
        if current_user_email:
            try: sio.emit('leave', {'email': current_user_email})
            except: pass
        current_user = None; current_user_email = None; is_admin = False; is_approved = False
        self._refresh_ui()


# ══════════════════════════════════════════════════════════════════════════════
#  REGISTER
# ══════════════════════════════════════════════════════════════════════════════
class RegisterScreen(Screen):
    def build(self):
        root = BoxLayout(orientation='vertical')
        hero = HeroHeader(icon='✏️', title='Create Account', subtitle='Join the community',
                          bg1=ACCENT, bg2=PRIMARY_DARK, height=190)
        root.add_widget(hero)
        scroll = ScrollView(size_hint_y=1)
        form = BoxLayout(orientation='vertical', padding=dp(20), spacing=dp(12), size_hint_y=None)
        form.bind(minimum_height=form.setter('height'))
        self.name_in  = styled_input('👤  Full Name')
        self.email_in = styled_input('📧  Email Address')
        self.pass_in  = styled_input('🔒  Password (min 6 chars)', True)
        self.phone_in = styled_input('📱  Phone Number')
        for w in [self.name_in, self.email_in, self.pass_in, self.phone_in]: form.add_widget(w)
        notice = Label(text='ℹ️  Admin must approve your account before you can chat.',
                       font_size='11sp', color=TEXT_MUTED, size_hint_y=None, height=dp(40),
                       halign='center', valign='middle')
        notice.bind(size=notice.setter('text_size')); form.add_widget(notice)
        self.msg = Label(text='', color=DANGER, size_hint_y=None, height=dp(28),
                         font_size='12sp', halign='center')
        self.msg.bind(size=self.msg.setter('text_size')); form.add_widget(self.msg)
        row = BoxLayout(spacing=dp(10), size_hint_y=None, height=dp(52))
        b = make_rounded_button('  Register', PRIMARY, height=52)
        bb = make_rounded_button('  Back', (1,1,1,1), text_color=PRIMARY_DARK, height=52)
        b.bind(on_press=self.do_register)
        bb.bind(on_press=lambda *_: setattr(self.manager, 'current', 'home'))
        row.add_widget(b); row.add_widget(bb); form.add_widget(row)
        scroll.add_widget(form); root.add_widget(scroll); self.add_widget(root)

    def do_register(self, *_):
        name  = self.name_in.text.strip()
        email = self.email_in.text.strip().lower()
        pw    = self.pass_in.text.strip()
        phone = self.phone_in.text.strip()
        if not name or not email or not pw:
            self.msg.color = DANGER; self.msg.text = '⚠️  Please fill all required fields'; return
        if '@' not in email:
            self.msg.color = DANGER; self.msg.text = '⚠️  Invalid email'; return
        if len(pw) < 6:
            self.msg.color = DANGER; self.msg.text = '⚠️  Password too short (min 6)'; return
        self.msg.color = TEXT_MUTED; self.msg.text = '⏳  Registering...'

        def _reg():
            r = api('/api/register', 'POST', {'name': name, 'email': email, 'password': pw, 'phone': phone})
            def _done(dt):
                if r.get('ok'):
                    self.msg.color = SUCCESS_GREEN
                    self.msg.text = '🎉  Registered! Waiting for admin approval.'
                    for inp in [self.name_in, self.email_in, self.pass_in, self.phone_in]: inp.text = ''
                    Clock.schedule_once(lambda dt2: setattr(self.manager, 'current', 'login'), 2)
                else:
                    err = r.get('error', '')
                    self.msg.color = DANGER
                    if err == 'duplicate_email': self.msg.text = '⚠️  Email already registered'
                    elif err == 'connection_error': self.msg.text = '⚠️  Cannot reach server'
                    else: self.msg.text = f'⚠️  {err}'
            Clock.schedule_once(_done, 0)
        threading.Thread(target=_reg, daemon=True).start()


# ══════════════════════════════════════════════════════════════════════════════
#  LOGIN
# ══════════════════════════════════════════════════════════════════════════════
class LoginScreen(Screen):
    def build(self):
        root = BoxLayout(orientation='vertical')
        hero = HeroHeader(icon='🔑', title='Welcome Back', subtitle='Sign in to your account',
                          bg1=PRIMARY, bg2=PRIMARY_DARK, height=200)
        root.add_widget(hero)
        scroll = ScrollView(size_hint_y=1)
        form = BoxLayout(orientation='vertical', padding=dp(24), spacing=dp(14), size_hint_y=None)
        form.bind(minimum_height=form.setter('height'))
        self.email_in = styled_input('📧  Email Address')
        self.pass_in  = styled_input('🔒  Password', True)
        form.add_widget(self.email_in); form.add_widget(self.pass_in)
        self.msg = Label(text='', color=DANGER, size_hint_y=None, height=dp(36),
                         font_size='12sp', halign='center')
        self.msg.bind(size=self.msg.setter('text_size')); form.add_widget(self.msg)
        row = BoxLayout(spacing=dp(10), size_hint_y=None, height=dp(52))
        b = make_rounded_button('  Login', PRIMARY, height=52)
        bb = make_rounded_button('  Back', PRIMARY_LIGHT, text_color=PRIMARY_DARK, height=52)
        b.bind(on_press=self.do_login)
        bb.bind(on_press=lambda *_: setattr(self.manager, 'current', 'home'))
        row.add_widget(b); row.add_widget(bb); form.add_widget(row)
        scroll.add_widget(form); root.add_widget(scroll); self.add_widget(root)

    def do_login(self, *_):
        global current_user, current_user_email, is_admin, is_approved
        email = self.email_in.text.strip()
        pw    = self.pass_in.text.strip()
        self.msg.color = TEXT_MUTED; self.msg.text = '⏳  Logging in...'

        def _login():
            r = api('/api/login', 'POST', {'email': email, 'password': pw})
            def _done(dt):
                global current_user, current_user_email, is_admin, is_approved
                if r.get('ok'):
                    current_user       = r['name']
                    current_user_email = r['email']
                    is_admin           = r['is_admin']
                    is_approved        = r['is_approved']
                    # Join socket room
                    connect_socket()
                    try:
                        sio.emit('join', {'email': current_user_email, 'name': current_user,
                                          'is_admin': is_admin, 'is_approved': is_approved})
                    except: pass
                    self.msg.color = SUCCESS_GREEN
                    if is_admin: self.msg.text = f'✅  Welcome back, {current_user}! 👑'
                    elif is_approved: self.msg.text = f'✅  Welcome back, {current_user}!'
                    else:
                        self.msg.color = WARNING
                        self.msg.text  = '⏳  Logged in. Awaiting admin approval.'
                    Clock.schedule_once(lambda dt2: setattr(self.manager, 'current', 'home'), 1.2)
                else:
                    err = r.get('error', '')
                    self.msg.color = DANGER
                    if err == 'connection_error': self.msg.text = '⚠️  Cannot reach server'
                    else: self.msg.text = '⚠️  Invalid email or password'
            Clock.schedule_once(_done, 0)
        threading.Thread(target=_login, daemon=True).start()


# ══════════════════════════════════════════════════════════════════════════════
#  VIEW USERS
# ══════════════════════════════════════════════════════════════════════════════
class ViewUsersScreen(Screen):
    def build(self):
        root = BoxLayout(orientation='vertical')
        hero = HeroHeader(icon='👥', title='Community', subtitle='All approved members',
                          bg1=ACCENT, bg2=PRIMARY_DARK, height=180)
        root.add_widget(hero)
        inner = BoxLayout(orientation='vertical', padding=dp(16), spacing=dp(8))
        self.stats_lbl = Label(text='', font_size='12sp', color=TEXT_MUTED,
                               size_hint_y=None, height=dp(28), halign='left')
        self.stats_lbl.bind(size=self.stats_lbl.setter('text_size'))
        inner.add_widget(self.stats_lbl)
        self.scroll = ScrollView(size_hint_y=1)
        self.user_layout = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(8))
        self.user_layout.bind(minimum_height=self.user_layout.setter('height'))
        self.scroll.add_widget(self.user_layout); inner.add_widget(self.scroll)
        b_back = make_rounded_button('  Back to Home', (1,1,1,1), text_color=PRIMARY_DARK, height=48)
        b_back.bind(on_press=lambda *_: setattr(self.manager, 'current', 'home'))
        inner.add_widget(b_back); root.add_widget(inner); self.add_widget(root)

    def on_enter(self):
        self.user_layout.clear_widgets()
        self.stats_lbl.text = '⏳  Loading...'
        def _fetch():
            r = api('/api/users')
            Clock.schedule_once(lambda dt: self._show(r), 0)
        threading.Thread(target=_fetch, daemon=True).start()

    @mainthread
    def _show(self, users):
        self.user_layout.clear_widgets()
        approved = [u for u in users if u.get('is_approved') == 1]
        self.stats_lbl.text = f'👥  {len(approved)} approved member{"s" if len(approved)!=1 else ""}'
        avatars = ['🧑','👩','🧔','👱','🧕','👲','🧑‍💻','👩‍💼','🧑‍🎨','👩‍🔬']
        for i, u in enumerate(approved):
            card = make_card(padding=12, spacing=6); card.size_hint_y = None; card.height = dp(68)
            row = BoxLayout(spacing=dp(12))
            av = Label(text=avatars[i % len(avatars)], font_size='22sp',
                       size_hint=(None,None), size=(dp(44),dp(44)))
            with av.canvas.before:
                Color(*PRIMARY, 0.15); Ellipse(pos=av.pos, size=av.size)
            av.bind(pos=lambda w,v: setattr(w.canvas.before.children[-1],'pos',v))
            info = BoxLayout(orientation='vertical')
            n_lbl = Label(text=u['name'], font_size='14sp', bold=True, color=TEXT_DARK,
                          halign='left', valign='middle')
            n_lbl.bind(size=n_lbl.setter('text_size'))
            e_lbl = Label(text=u['email'], font_size='11sp', color=TEXT_MUTED, halign='left', valign='middle')
            e_lbl.bind(size=e_lbl.setter('text_size'))
            info.add_widget(n_lbl); info.add_widget(e_lbl)
            row.add_widget(av); row.add_widget(info)
            card.add_widget(row); self.user_layout.add_widget(card)


# ══════════════════════════════════════════════════════════════════════════════
#  CHAT ROOM — Real-time via SocketIO
# ══════════════════════════════════════════════════════════════════════════════
class ChatScreen(Screen):
    def build(self):
        root = FloatLayout()

        # ── Chat UI ───────────────────────────────────────────────────────────
        self.chat_ui = BoxLayout(orientation='vertical', size_hint=(1,1))
        hero = HeroHeader(icon='💬', title='Chat Room', subtitle='Real-time · Live',
                          bg1=ACCENT, bg2=PRIMARY_DARK, height=150)
        self.chat_ui.add_widget(hero)

        chat_inner = BoxLayout(orientation='vertical',
                               padding=[dp(12),dp(4),dp(12),dp(4)], spacing=dp(6))
        top_row = BoxLayout(size_hint_y=None, height=dp(22))
        self.online_lbl = Label(text='', font_size='10sp', color=SUCCESS_GREEN,
                                halign='left', valign='middle')
        self.online_lbl.bind(size=self.online_lbl.setter('text_size'))
        top_row.add_widget(self.online_lbl); chat_inner.add_widget(top_row)

        self.scroll = ScrollView(size_hint_y=1)
        self.chat_layout = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(6))
        self.chat_layout.bind(minimum_height=self.chat_layout.setter('height'))
        self.scroll.add_widget(self.chat_layout); chat_inner.add_widget(self.scroll)

        # Typing indicator
        self.typing_lbl = Label(text='', font_size='10sp', color=TEXT_MUTED,
                                size_hint_y=None, height=dp(18), halign='left')
        self.typing_lbl.bind(size=self.typing_lbl.setter('text_size'))
        chat_inner.add_widget(self.typing_lbl)

        input_card = make_card(padding=8, spacing=6)
        input_card.size_hint_y = None; input_card.height = dp(56)
        input_row = BoxLayout(spacing=dp(8))
        self.msg_input = TextInput(
            hint_text='Type a message...', multiline=False,
            background_color=(1,1,1,1), background_normal='', background_active='',
            foreground_color=(0.05,0.10,0.25,1), hint_text_color=(0.55,0.60,0.70,1),
            cursor_color=PRIMARY, padding=[dp(14),dp(13)], font_size='14sp')
        self.msg_input.bind(text=self._on_typing)
        send_btn = make_rounded_button('Send', PRIMARY, height=44, radius=22)
        send_btn.size_hint_x = 0.28; send_btn.bind(on_press=self.send_message)
        input_row.add_widget(self.msg_input); input_row.add_widget(send_btn)
        input_card.add_widget(input_row); chat_inner.add_widget(input_card)

        b_back = make_rounded_button('  Back', (1,1,1,1), text_color=PRIMARY_DARK, height=44)
        b_back.bind(on_press=lambda *_: setattr(self.manager, 'current', 'home'))
        chat_inner.add_widget(b_back)
        self.chat_ui.add_widget(chat_inner)
        root.add_widget(self.chat_ui)

        # ── Access denied overlay ─────────────────────────────────────────────
        self.access_denied = BoxLayout(orientation='vertical', padding=dp(30), spacing=dp(16),
                                       size_hint=(1,1))
        with self.access_denied.canvas.before:
            Color(*BG_LIGHT)
            self.access_denied._bg = Rectangle(pos=self.access_denied.pos, size=self.access_denied.size)
        self.access_denied.bind(
            pos=lambda w,v: setattr(w._bg,'pos',v),
            size=lambda w,v: setattr(w._bg,'size',v))
        self.access_denied.add_widget(Label(text='⏳', font_size='48sp', size_hint_y=None, height=dp(70)))
        self.access_denied.add_widget(Label(
            text='Your account is pending\nadmin approval.',
            font_size='16sp', bold=True, color=WARNING, halign='center', size_hint_y=None, height=dp(60)))
        ad_back = make_rounded_button('  Back to Home', (1,1,1,1), text_color=PRIMARY_DARK, height=48)
        ad_back.bind(on_press=lambda *_: setattr(self.manager, 'current', 'home'))
        self.access_denied.add_widget(ad_back)
        self.access_denied.opacity = 0; self.access_denied.disabled = True
        root.add_widget(self.access_denied)

        self._messages = []   # local cache {id, user_name, user_email, message, timestamp}
        self.add_widget(root)

    def on_enter(self):
        if not current_user or (not is_admin and not is_approved):
            self.chat_ui.opacity = 0; self.chat_ui.disabled = True
            self.access_denied.opacity = 1; self.access_denied.disabled = False
            return
        self.access_denied.opacity = 0; self.access_denied.disabled = True
        self.chat_ui.opacity = 1; self.chat_ui.disabled = False

        # Register real-time handlers
        sio.on('new_message',    self._on_new_message)
        sio.on('message_deleted', self._on_message_deleted)
        sio.on('chat_cleared',   self._on_chat_cleared)
        sio.on('user_online',    self._on_user_online)
        sio.on('user_offline',   self._on_user_offline)
        sio.on('online_list',    self._on_online_list)
        sio.on('user_typing',    self._on_user_typing)

        # Load history from server
        self._fetch_history()

    def on_leave(self):
        # Unregister handlers to avoid duplicate calls on other screens
        for ev in ['new_message','message_deleted','chat_cleared','user_online','user_offline','online_list','user_typing']:
            try: sio.handlers.pop(f'/{ev}', None)
            except: pass
        try: sio.on('new_message', None)
        except: pass

    def _fetch_history(self):
        def _f():
            r = api('/api/messages')
            if isinstance(r, list):
                Clock.schedule_once(lambda dt: self._set_messages(r), 0)
        threading.Thread(target=_f, daemon=True).start()

    @mainthread
    def _set_messages(self, msgs):
        self._messages = msgs
        self._render()

    def _on_new_message(self, data):
        Clock.schedule_once(lambda dt: self._append_message(data), 0)

    @mainthread
    def _append_message(self, data):
        self._messages.append(data)
        if len(self._messages) > 60:
            self._messages = self._messages[-60:]
        self._render()

    def _on_message_deleted(self, data):
        Clock.schedule_once(lambda dt: self._remove_message(data['id']), 0)

    @mainthread
    def _remove_message(self, msg_id):
        self._messages = [m for m in self._messages if m.get('id') != msg_id]
        self._render()

    def _on_chat_cleared(self, data):
        Clock.schedule_once(lambda dt: self._clear_messages(), 0)

    @mainthread
    def _clear_messages(self):
        self._messages = []; self._render()

    def _on_user_online(self, data):
        Clock.schedule_once(lambda dt: self._update_online_lbl(f'🟢 {data.get("name","")} joined'), 0)

    def _on_user_offline(self, data):
        Clock.schedule_once(lambda dt: self._update_online_lbl(f'⭕ {data.get("name","")} left'), 0)

    def _on_online_list(self, data):
        names = ', '.join(u.get('name','?') for u in data)
        Clock.schedule_once(lambda dt: self._update_online_lbl(f'🟢 Online: {names}'), 0)

    @mainthread
    def _update_online_lbl(self, text):
        self.online_lbl.text = text
        Clock.schedule_once(lambda dt: setattr(self.online_lbl, 'text', '🟢 Live'), 3)

    def _on_user_typing(self, data):
        name = data.get('user_name', '')
        if name != current_user:
            Clock.schedule_once(lambda dt: self._show_typing(name), 0)

    @mainthread
    def _show_typing(self, name):
        self.typing_lbl.text = f'{name} is typing...'
        Clock.unschedule(self._clear_typing)
        Clock.schedule_once(self._clear_typing, 2)

    def _clear_typing(self, *_): self.typing_lbl.text = ''

    def _on_typing(self, instance, value):
        if value:
            try: sio.emit('typing', {'user_name': current_user, 'room': 'chat'})
            except: pass

    def _render(self):
        self.chat_layout.clear_widgets()
        for msg in self._messages:
            user_name  = msg.get('user_name', '')
            user_email = msg.get('user_email', '')
            message    = msg.get('message', '')
            timestamp  = msg.get('timestamp', '')
            msg_id     = msg.get('id')
            is_me      = (user_email == current_user_email)
            time_str   = str(timestamp)[11:16]
            user_color = get_user_color(user_name)

            outer = BoxLayout(size_hint_y=None, height=dp(70), padding=[dp(6),dp(4)])
            bubble = BoxLayout(orientation='vertical', size_hint_y=None,
                               padding=[dp(12),dp(8)], spacing=dp(2))
            bubble.height = dp(60)

            if is_me:
                with bubble.canvas.before:
                    Color(*PRIMARY)
                    bubble._bg = RoundedRectangle(pos=bubble.pos, size=bubble.size,
                                                  radius=[dp(16),dp(16),dp(4),dp(16)])
                name_color = (0.8,0.9,1.0,1); msg_color = WHITE
            else:
                with bubble.canvas.before:
                    Color(*user_color, 0.20)
                    bubble._bg = RoundedRectangle(pos=bubble.pos, size=bubble.size,
                                                  radius=[dp(16),dp(16),dp(16),dp(4)])
                name_color = user_color; msg_color = TEXT_DARK
            bubble.bind(pos=lambda w,v: setattr(w._bg,'pos',v),
                        size=lambda w,v: setattr(w._bg,'size',v))

            admin_badge = ' 👑' if user_name == ADMIN_NAME else ''
            dot = '🔵' if is_me else '●'
            n_lbl = Label(text=f'{dot} {user_name}{admin_badge}', font_size='11sp', bold=True,
                          color=name_color, size_hint_y=None, height=dp(20),
                          halign='left', valign='middle')
            n_lbl.bind(size=n_lbl.setter('text_size'))

            msg_row = BoxLayout(size_hint_y=None, height=dp(26))
            m_lbl = Label(text=f'{message}  [{time_str}]', font_size='13sp',
                          color=msg_color, halign='left', valign='middle')
            m_lbl.bind(size=m_lbl.setter('text_size'))
            msg_row.add_widget(m_lbl)

            if is_admin and msg_id:
                mid = msg_id
                del_btn = Button(text='✕', font_size='11sp', size_hint=(None,None), size=(dp(24),dp(24)),
                                 background_color=(0.8,0.1,0.1,0.7), background_normal='', color=WHITE)
                del_btn.bind(on_press=lambda b, i=mid: self._delete_msg(i))
                msg_row.add_widget(del_btn)

            bubble.add_widget(n_lbl); bubble.add_widget(msg_row)
            outer.add_widget(bubble); self.chat_layout.add_widget(outer)

        self.scroll.scroll_y = 0

    def _delete_msg(self, msg_id):
        try: sio.emit('delete_message', {'id': msg_id})
        except: pass

    def send_message(self, *_):
        msg = self.msg_input.text.strip()
        if not msg: return
        try:
            sio.emit('send_message', {
                'user_name': current_user,
                'user_email': current_user_email,
                'message': msg
            })
            self.msg_input.text = ''
        except Exception as e:
            print(f"Send error: {e}")


# ══════════════════════════════════════════════════════════════════════════════
#  INBOX
# ══════════════════════════════════════════════════════════════════════════════
class InboxScreen(Screen):
    def build(self):
        root = BoxLayout(orientation='vertical')
        hero = HeroHeader(icon='📬', title='Inbox', subtitle='Private messages',
                          bg1=INBOX_COLOR, bg2=PRIMARY_DARK, height=160)
        root.add_widget(hero)
        inner = BoxLayout(orientation='vertical', padding=dp(14), spacing=dp(10))
        new_btn = make_rounded_button('✉️  Start New Conversation', PRIMARY, height=48)
        new_btn.bind(on_press=self.show_picker); inner.add_widget(new_btn)
        inner.add_widget(section_label('Conversations', INBOX_COLOR))
        self.scroll = ScrollView(size_hint_y=1)
        self.conv_layout = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(8))
        self.conv_layout.bind(minimum_height=self.conv_layout.setter('height'))
        self.scroll.add_widget(self.conv_layout); inner.add_widget(self.scroll)
        b_back = make_rounded_button('  Back to Home', (1,1,1,1), text_color=PRIMARY_DARK, height=46)
        b_back.bind(on_press=lambda *_: setattr(self.manager, 'current', 'home'))
        inner.add_widget(b_back); root.add_widget(inner); self.add_widget(root)

        # Register DM notification handler
        sio.on('new_dm', self._on_new_dm)

    def _on_new_dm(self, data):
        # Refresh conversations if inbox is showing
        if self.manager.current == 'inbox':
            Clock.schedule_once(lambda dt: self.load_conversations(), 0)

    def on_enter(self): self.load_conversations()

    def load_conversations(self):
        if not current_user_email: return
        def _f():
            r = api(f'/api/dm/conversations/{current_user_email}')
            if isinstance(r, list):
                Clock.schedule_once(lambda dt: self._show_convs(r), 0)
        threading.Thread(target=_f, daemon=True).start()

    @mainthread
    def _show_convs(self, convs):
        self.conv_layout.clear_widgets()
        if not convs:
            lbl = Label(text='No conversations yet.\nTap "Start New Conversation" to message someone!',
                        font_size='13sp', color=TEXT_MUTED, halign='center',
                        size_hint_y=None, height=dp(80))
            lbl.bind(size=lbl.setter('text_size')); self.conv_layout.add_widget(lbl); return

        for c in convs:
            fl = FloatLayout(size_hint_y=None, height=dp(74))
            card_bg = Widget(size_hint=(1,1))
            with card_bg.canvas:
                Color(*CARD_BG)
                card_bg._bg = RoundedRectangle(pos=card_bg.pos, size=card_bg.size, radius=[dp(14)])
            card_bg.bind(pos=lambda w,v: setattr(w._bg,'pos',v),
                         size=lambda w,v: setattr(w._bg,'size',v))
            fl.add_widget(card_bg)

            row = BoxLayout(spacing=dp(12), padding=[dp(12),dp(10)], size_hint=(1,1))
            u_col = get_user_color(c['name'])
            av = Label(text=c['name'][0].upper(), font_size='18sp', bold=True, color=WHITE,
                       size_hint=(None,None), size=(dp(46),dp(46)))
            with av.canvas.before:
                Color(*u_col, 0.85); av._circ = Ellipse(pos=av.pos, size=av.size)
            av.bind(pos=lambda w,v: setattr(w._circ,'pos',v),
                    size=lambda w,v: setattr(w._circ,'size',v))
            tc = BoxLayout(orientation='vertical', spacing=dp(2))
            nm = c['name'] + (f'  [{c["unread"]} new]' if c.get('unread') else '')
            n_lbl = Label(text=nm, font_size='14sp', bold=True,
                          color=INBOX_COLOR if c.get('unread') else TEXT_DARK,
                          halign='left', valign='middle', size_hint_y=None, height=dp(28))
            n_lbl.bind(size=n_lbl.setter('text_size'))
            prev = c.get('last_msg','')
            prev = prev[:36]+'…' if len(prev)>36 else prev
            p_lbl = Label(text=prev, font_size='11sp', color=TEXT_MUTED,
                          halign='left', valign='middle', size_hint_y=None, height=dp(22))
            p_lbl.bind(size=p_lbl.setter('text_size'))
            tc.add_widget(n_lbl); tc.add_widget(p_lbl)
            row.add_widget(av); row.add_widget(tc)
            fl.add_widget(row)

            tap = Button(size_hint=(1,1), background_normal='', background_color=(0,0,0,0))
            em_c = c['email']; nm_c = c['name']
            tap.bind(on_press=lambda b, em=em_c, nm=nm_c: self.open_dm(em,nm))
            fl.add_widget(tap); self.conv_layout.add_widget(fl)

    def open_dm(self, email, name):
        global dm_target_email, dm_target_name
        dm_target_email = email; dm_target_name = name
        self.manager.current = 'dm'

    def show_picker(self, *_):
        def _f():
            r = api('/api/users/approved')
            users = [u for u in r if u['email'] != current_user_email] if isinstance(r, list) else []
            Clock.schedule_once(lambda dt: self._open_picker(users), 0)
        threading.Thread(target=_f, daemon=True).start()

    @mainthread
    def _open_picker(self, users):
        if not users:
            lbl = Label(text='No users to message yet.', color=TEXT_MUTED,
                        font_size='13sp', size_hint_y=None, height=dp(50))
            self.conv_layout.clear_widgets(); self.conv_layout.add_widget(lbl); return
        content = BoxLayout(orientation='vertical', padding=dp(12), spacing=dp(8))
        content.add_widget(Label(text='Select a user to message:', color=TEXT_DARK,
                                 font_size='14sp', size_hint_y=None, height=dp(36), halign='center'))
        scroll = ScrollView(size_hint_y=1)
        ulist = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(8))
        ulist.bind(minimum_height=ulist.setter('height'))
        popup = Popup(title='New Message', content=content, size_hint=(0.88,0.75))
        for u in users:
            btn = make_rounded_button(f'  {u["name"]}', PRIMARY_DARK, height=50)
            em_c = u['email']; nm_c = u['name']
            def go(b, em=em_c, nm=nm_c): popup.dismiss(); self.open_dm(em,nm)
            btn.bind(on_press=go); ulist.add_widget(btn)
        scroll.add_widget(ulist); content.add_widget(scroll)
        can = make_rounded_button('Cancel', (1,1,1,1), text_color=PRIMARY_DARK, height=44)
        can.bind(on_press=popup.dismiss); content.add_widget(can)
        popup.open()


# ══════════════════════════════════════════════════════════════════════════════
#  DM SCREEN — Real-time via SocketIO
# ══════════════════════════════════════════════════════════════════════════════
class DMScreen(Screen):
    def build(self):
        root = BoxLayout(orientation='vertical')
        self.hero = HeroHeader(icon='💌', title='Direct Message', subtitle='Private conversation',
                               bg1=ACCENT2, bg2=PRIMARY_DARK, height=148)
        root.add_widget(self.hero)
        inner = BoxLayout(orientation='vertical', padding=[dp(10),dp(4),dp(10),dp(4)], spacing=dp(6))
        self.scroll = ScrollView(size_hint_y=1)
        self.msg_layout = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(8))
        self.msg_layout.bind(minimum_height=self.msg_layout.setter('height'))
        self.scroll.add_widget(self.msg_layout); inner.add_widget(self.scroll)
        input_card = make_card(padding=8, spacing=6); input_card.size_hint_y=None; input_card.height=dp(56)
        input_row = BoxLayout(spacing=dp(8))
        self.msg_input = TextInput(hint_text='Write a private message...', multiline=False,
                                   background_color=(1,1,1,1), background_normal='', background_active='',
                                   foreground_color=(0.05,0.10,0.25,1), hint_text_color=(0.55,0.60,0.70,1),
                                   cursor_color=INBOX_COLOR, padding=[dp(14),dp(13)], font_size='14sp')
        send_btn = make_rounded_button('Send', INBOX_COLOR, height=44, radius=22)
        send_btn.size_hint_x = 0.28; send_btn.bind(on_press=self.send_message)
        input_row.add_widget(self.msg_input); input_row.add_widget(send_btn)
        input_card.add_widget(input_row); inner.add_widget(input_card)
        b_back = make_rounded_button('  ← Back to Inbox', (1,1,1,1), text_color=PRIMARY_DARK, height=44)
        b_back.bind(on_press=lambda *_: setattr(self.manager, 'current', 'inbox'))
        inner.add_widget(b_back); root.add_widget(inner); self.add_widget(root)

    def on_enter(self):
        if dm_target_name:
            self.hero.title_text = f'💌  {dm_target_name}'; self.hero._draw()
        # Mark read
        if dm_target_email and current_user_email:
            threading.Thread(target=lambda: api('/api/dm/read', 'POST',
                             {'my_email': current_user_email, 'other_email': dm_target_email}),
                             daemon=True).start()
        # Register real-time handler for this conversation
        sio.on('new_dm', self._on_new_dm)
        self._fetch_messages()

    def on_leave(self):
        try: sio.on('new_dm', None)
        except: pass

    def _on_new_dm(self, data):
        # Only update if this DM belongs to current conversation
        se = data.get('sender_email'); re = data.get('receiver_email')
        if (se == current_user_email and re == dm_target_email) or \
           (se == dm_target_email and re == current_user_email):
            Clock.schedule_once(lambda dt: self._fetch_messages(), 0)

    def _fetch_messages(self):
        if not current_user_email or not dm_target_email: return
        def _f():
            r = api(f'/api/dm/{current_user_email}/{dm_target_email}')
            if isinstance(r, list):
                Clock.schedule_once(lambda dt: self._render(r), 0)
        threading.Thread(target=_f, daemon=True).start()

    @mainthread
    def _render(self, messages):
        self.msg_layout.clear_widgets()
        if not messages:
            lbl = Label(text=f'Start your conversation with {dm_target_name} 👋',
                        font_size='13sp', color=TEXT_MUTED, halign='center',
                        size_hint_y=None, height=dp(60))
            lbl.bind(size=lbl.setter('text_size')); self.msg_layout.add_widget(lbl); return

        for msg in messages:
            is_me = (msg['sender_email'] == current_user_email)
            time_str = str(msg.get('timestamp',''))[11:16]
            outer = BoxLayout(size_hint_y=None, height=dp(70), padding=[dp(6),dp(4)])
            bubble = BoxLayout(orientation='vertical', size_hint_y=None,
                               padding=[dp(12),dp(8)], spacing=dp(2))
            bubble.height = dp(60)
            if is_me:
                with bubble.canvas.before:
                    Color(*INBOX_COLOR)
                    bubble._bg = RoundedRectangle(pos=bubble.pos, size=bubble.size,
                                                  radius=[dp(16),dp(16),dp(4),dp(16)])
                name_color=(0.75,0.92,1.0,1); msg_color=WHITE; sender_name=current_user or 'Me'
            else:
                oc = get_user_color(dm_target_name or '')
                with bubble.canvas.before:
                    Color(*oc, 0.18)
                    bubble._bg = RoundedRectangle(pos=bubble.pos, size=bubble.size,
                                                  radius=[dp(16),dp(16),dp(16),dp(4)])
                name_color=oc; msg_color=TEXT_DARK; sender_name=dm_target_name or 'User'
            bubble.bind(pos=lambda w,v: setattr(w._bg,'pos',v),
                        size=lambda w,v: setattr(w._bg,'size',v))
            n_lbl = Label(text=sender_name, font_size='11sp', bold=True, color=name_color,
                          size_hint_y=None, height=dp(18), halign='left', valign='middle')
            n_lbl.bind(size=n_lbl.setter('text_size'))
            m_lbl = Label(text=f'{msg["message"]}  [{time_str}]', font_size='13sp',
                          color=msg_color, halign='left', valign='middle',
                          size_hint_y=None, height=dp(26))
            m_lbl.bind(size=m_lbl.setter('text_size'))
            bubble.add_widget(n_lbl); bubble.add_widget(m_lbl)
            outer.add_widget(bubble); self.msg_layout.add_widget(outer)
        self.scroll.scroll_y = 0

    def send_message(self, *_):
        msg = self.msg_input.text.strip()
        if not msg: return
        try:
            sio.emit('send_dm', {
                'sender_email': current_user_email,
                'sender_name': current_user,
                'receiver_email': dm_target_email,
                'message': msg
            })
            self.msg_input.text = ''
        except Exception as e:
            print(f"DM send error: {e}")


# ══════════════════════════════════════════════════════════════════════════════
#  ADMIN SCREEN
# ══════════════════════════════════════════════════════════════════════════════
class AdminScreen(Screen):
    def build(self):
        root = BoxLayout(orientation='vertical')
        top_bar = BoxLayout(size_hint_y=None, height=dp(48), padding=[dp(12),dp(6)], spacing=dp(10))
        with top_bar.canvas.before:
            Color(0.25,0.05,0.40,1)
            top_bar._bg = Rectangle(pos=top_bar.pos, size=top_bar.size)
        top_bar.bind(pos=lambda w,v: setattr(w._bg,'pos',v), size=lambda w,v: setattr(w._bg,'size',v))
        back_btn = make_rounded_button('← Home', (0.40,0.10,0.60,1), WHITE, height=36, radius=8)
        back_btn.size_hint=(None,1); back_btn.width=dp(110)
        back_btn.bind(on_press=lambda *_: setattr(self.manager,'current','home'))
        top_lbl = Label(text='🛡️  Admin Panel', font_size='15sp', bold=True, color=WHITE,
                        halign='center', valign='middle')
        top_lbl.bind(size=top_lbl.setter('text_size'))
        top_bar.add_widget(back_btn); top_bar.add_widget(top_lbl); root.add_widget(top_bar)

        hero = HeroHeader(icon='🛡️', title='Admin Dashboard', subtitle='Approve · Manage · Control',
                          bg1=(0.50,0.10,0.70,1), bg2=(0.25,0.05,0.40,1), height=140)
        root.add_widget(hero)

        scroll = ScrollView(size_hint_y=1)
        inner = BoxLayout(orientation='vertical', padding=dp(16), spacing=dp(12), size_hint_y=None)
        inner.bind(minimum_height=inner.setter('height'))

        # Stats
        stats_card = make_card(padding=14, spacing=8); stats_card.size_hint_y=None; stats_card.height=dp(80)
        stats_row = BoxLayout(spacing=dp(10))
        self.users_stat  = Label(text='👥\n—', font_size='13sp', bold=True, color=PRIMARY, halign='center', valign='middle')
        self.msgs_stat   = Label(text='💬\n—', font_size='13sp', bold=True, color=ACCENT,  halign='center', valign='middle')
        self.pend_stat   = Label(text='⏳\n—', font_size='13sp', bold=True, color=WARNING, halign='center', valign='middle')
        for l in [self.users_stat, self.msgs_stat, self.pend_stat]:
            l.bind(size=l.setter('text_size')); stats_row.add_widget(l)
        stats_card.add_widget(stats_row); inner.add_widget(stats_card)

        # Pending
        inner.add_widget(section_label('⏳  Pending Approvals', WARNING))
        self.pending_sv = ScrollView(size_hint_y=None, height=dp(220))
        self.pending_layout = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(6))
        self.pending_layout.bind(minimum_height=self.pending_layout.setter('height'))
        self.pending_sv.add_widget(self.pending_layout); inner.add_widget(self.pending_sv)

        # All users
        inner.add_widget(section_label('👥  User Management'))
        self.users_sv = ScrollView(size_hint_y=None, height=dp(240))
        self.users_layout = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(6))
        self.users_layout.bind(minimum_height=self.users_layout.setter('height'))
        self.users_sv.add_widget(self.users_layout); inner.add_widget(self.users_sv)

        # Clear chats
        inner.add_widget(section_label('🗑️  Clear Old Chats'))
        clr_card = make_card(padding=12, spacing=8); clr_card.size_hint_y=None; clr_card.height=dp(160)
        clr_card.add_widget(Label(text='Delete messages older than:', font_size='13sp', color=TEXT_DARK,
                                  halign='left', valign='middle', size_hint_y=None, height=dp(26)))
        clr_row = BoxLayout(spacing=dp(8), size_hint_y=None, height=dp(44))
        for days,lbl in [(1,'1 Day'),(7,'7 Days'),(30,'30 Days')]:
            btn = make_rounded_button(lbl, (0.60,0.20,0.20,1), height=40, radius=8)
            d=days; btn.bind(on_press=lambda b,d=d: self.clear_old(d)); clr_row.add_widget(btn)
        clr_card.add_widget(clr_row)
        b_all = make_rounded_button('🗑️  Delete ALL Messages', DANGER, height=44)
        b_all.bind(on_press=self.clear_all); clr_card.add_widget(b_all)
        self.clr_lbl = Label(text='', font_size='11sp', color=SUCCESS_GREEN,
                             size_hint_y=None, height=dp(24), halign='center')
        self.clr_lbl.bind(size=self.clr_lbl.setter('text_size')); clr_card.add_widget(self.clr_lbl)
        inner.add_widget(clr_card)

        # Logs
        inner.add_widget(section_label('📋  Recent Admin Actions'))
        self.logs_sv = ScrollView(size_hint_y=None, height=dp(150))
        self.logs_layout = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(4))
        self.logs_layout.bind(minimum_height=self.logs_layout.setter('height'))
        self.logs_sv.add_widget(self.logs_layout); inner.add_widget(self.logs_sv)

        b_back = make_rounded_button('  ← Back to Home', (1,1,1,1), text_color=PRIMARY_DARK, height=50)
        b_back.bind(on_press=lambda *_: setattr(self.manager,'current','home')); inner.add_widget(b_back)

        # Register admin socket updates
        sio.on('admin_update', self._on_admin_update)

        scroll.add_widget(inner); root.add_widget(scroll); self.add_widget(root)

    def _on_admin_update(self, data):
        Clock.schedule_once(lambda dt: self.load_all(), 0)

    def on_enter(self): self.load_all()

    def load_all(self):
        def _f():
            stats   = api('/api/stats')
            pending = api('/api/users/pending')
            users   = api('/api/users')
            logs    = api('/api/admin/log')
            Clock.schedule_once(lambda dt: self._render(stats, pending, users, logs), 0)
        threading.Thread(target=_f, daemon=True).start()

    @mainthread
    def _render(self, stats, pending, users, logs):
        self.users_stat.text  = f'👥\n{stats.get("total_users","—")} Users'
        self.msgs_stat.text   = f'💬\n{stats.get("messages","—")} Msgs'
        self.pend_stat.text   = f'⏳\n{stats.get("pending","—")} Pending'
        self._render_pending(pending if isinstance(pending, list) else [])
        self._render_users(users if isinstance(users, list) else [])
        self._render_logs(logs if isinstance(logs, list) else [])

    def _render_pending(self, pending):
        self.pending_layout.clear_widgets()
        if not pending:
            self.pending_layout.add_widget(Label(text='✅  No pending approvals.', color=SUCCESS_GREEN,
                                                  font_size='13sp', size_hint_y=None, height=dp(44))); return
        for u in pending:
            card = BoxLayout(size_hint_y=None, height=dp(62), spacing=dp(8), padding=[dp(10),dp(6)])
            with card.canvas.before:
                Color(0.95,0.75,0.10,0.12)
                card._bg = RoundedRectangle(pos=card.pos, size=card.size, radius=[dp(8)])
            card.bind(pos=lambda w,v: setattr(w._bg,'pos',v), size=lambda w,v: setattr(w._bg,'size',v))
            info = BoxLayout(orientation='vertical', spacing=dp(2))
            n = Label(text=f'⏳  {u["name"]}', font_size='13sp', bold=True, color=TEXT_DARK,
                      halign='left', valign='middle', size_hint_y=None, height=dp(24))
            n.bind(size=n.setter('text_size'))
            e = Label(text=u['email'], font_size='10sp', color=TEXT_MUTED,
                      halign='left', valign='middle', size_hint_y=None, height=dp(18))
            e.bind(size=e.setter('text_size'))
            info.add_widget(n); info.add_widget(e); card.add_widget(info)
            btns = BoxLayout(orientation='vertical', spacing=dp(4), size_hint=(None,1), width=dp(130))
            ap = make_rounded_button('✅ Approve', SUCCESS_GREEN, height=24, radius=6); ap.font_size='12sp'
            rj = make_rounded_button('❌ Reject',  DANGER,        height=24, radius=6); rj.font_size='12sp'
            em = u['email']
            ap.bind(on_press=lambda b,em=em: self._approve(em))
            rj.bind(on_press=lambda b,em=em: self._reject(em))
            btns.add_widget(ap); btns.add_widget(rj); card.add_widget(btns)
            self.pending_layout.add_widget(card)

    def _approve(self, email):
        def _f(): api('/api/users/approve','POST',{'email':email,'admin_email':current_user_email})
        threading.Thread(target=_f,daemon=True).start()
        Clock.schedule_once(lambda dt: self.load_all(), 0.5)

    def _reject(self, email):
        def _f(): api('/api/users/reject','POST',{'email':email,'admin_email':current_user_email})
        threading.Thread(target=_f,daemon=True).start()
        Clock.schedule_once(lambda dt: self.load_all(), 0.5)

    def _render_users(self, users):
        self.users_layout.clear_widgets()
        if not users:
            self.users_layout.add_widget(Label(text='No users registered yet.', color=TEXT_MUTED,
                                                size_hint_y=None, height=dp(40))); return
        for u in users:
            card = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(4))
            with card.canvas.before:
                Color(*ACCENT, 0.06)
                card._bg = RoundedRectangle(pos=card.pos, size=card.size, radius=[dp(8)])
            card.bind(pos=lambda w,v: setattr(w._bg,'pos',v), size=lambda w,v: setattr(w._bg,'size',v))
            row = BoxLayout(size_hint_y=None, height=dp(56), spacing=dp(10), padding=[dp(8),dp(4)])
            col = BoxLayout(orientation='vertical', spacing=dp(2))
            icon = '✅' if u.get('is_approved')==1 else ('❌' if u.get('is_approved')==-1 else '⏳')
            n = Label(text=f'{icon} {u["name"]}', font_size='13sp', bold=True, color=TEXT_DARK,
                      halign='left', valign='middle', size_hint_y=None, height=dp(24))
            n.bind(size=n.setter('text_size'))
            e = Label(text=u['email'], font_size='10sp', color=TEXT_MUTED,
                      halign='left', valign='middle', size_hint_y=None, height=dp(18))
            e.bind(size=e.setter('text_size'))
            col.add_widget(n); col.add_widget(e); row.add_widget(col)
            del_btn = make_rounded_button('🗑 Remove', DANGER, height=40, radius=8)
            del_btn.size_hint_x = 0.30
            em = u['email']; del_btn.bind(on_press=lambda b,em=em: self._confirm_delete(em))
            row.add_widget(del_btn); card.add_widget(row)
            if u.get('created_at'):
                ml = Label(text=f'  Joined: {str(u["created_at"])[:10]}', font_size='9sp', color=TEXT_MUTED,
                           halign='left', valign='middle', size_hint_y=None, height=dp(16))
                ml.bind(size=ml.setter('text_size')); card.add_widget(ml)
            self.users_layout.add_widget(card)

    def _confirm_delete(self, email):
        content = BoxLayout(orientation='vertical', padding=dp(16), spacing=dp(12))
        content.add_widget(Label(text=f'Remove user?\n{email}\n\n⚠️ All data will be deleted.',
                                 color=TEXT_DARK, halign='center', font_size='13sp'))
        row = BoxLayout(spacing=dp(10), size_hint_y=None, height=dp(48))
        yes = make_rounded_button('Yes, Remove', DANGER, height=44)
        no  = make_rounded_button('Cancel', (1,1,1,1), text_color=PRIMARY_DARK, height=44)
        row.add_widget(yes); row.add_widget(no)
        content.add_widget(row)
        popup = Popup(title='Confirm', content=content, size_hint=(0.88,0.40))
        def do(*_):
            def _f(): api('/api/users/delete','POST',{'email':email,'admin_email':current_user_email})
            threading.Thread(target=_f,daemon=True).start()
            popup.dismiss()
            Clock.schedule_once(lambda dt: self.load_all(), 0.5)
        yes.bind(on_press=do); no.bind(on_press=popup.dismiss); popup.open()

    def clear_old(self, days):
        def _f():
            r = api('/api/messages/clear','POST',{'days':days,'admin_email':current_user_email})
            deleted = r.get('deleted',0)
            Clock.schedule_once(lambda dt: self._set_clr(f'✅  {deleted} message(s) removed (>{days}d old)'), 0)
        threading.Thread(target=_f,daemon=True).start()

    def clear_all(self, *_):
        content = BoxLayout(orientation='vertical', padding=dp(16), spacing=dp(12))
        content.add_widget(Label(text='Delete ALL messages?\nThis cannot be undone!',
                                 color=DANGER, halign='center', font_size='14sp'))
        row = BoxLayout(spacing=dp(10), size_hint_y=None, height=dp(48))
        yes = make_rounded_button('Yes, Delete All', DANGER, height=44)
        no  = make_rounded_button('Cancel', (1,1,1,1), text_color=PRIMARY_DARK, height=44)
        row.add_widget(yes); row.add_widget(no); content.add_widget(row)
        popup = Popup(title='Confirm', content=content, size_hint=(0.85,0.35))
        def do(*_):
            def _f(): api('/api/messages/clear','POST',{'days':None,'admin_email':current_user_email})
            threading.Thread(target=_f,daemon=True).start()
            popup.dismiss()
        yes.bind(on_press=do); no.bind(on_press=popup.dismiss); popup.open()

    @mainthread
    def _set_clr(self, msg):
        self.clr_lbl.text = msg
        Clock.schedule_once(lambda dt: setattr(self.clr_lbl,'text',''), 3)

    def _render_logs(self, logs):
        self.logs_layout.clear_widgets()
        if not logs:
            self.logs_layout.add_widget(Label(text='No admin actions yet.', color=TEXT_MUTED,
                                               size_hint_y=None, height=dp(40))); return
        for log in logs:
            lbl = Label(text=f'{log["action"]} → {log.get("target","N/A")} [{str(log.get("timestamp",""))[-8:-3]}]',
                        font_size='9sp', color=ACCENT, halign='left', valign='middle',
                        size_hint_y=None, height=dp(28))
            lbl.bind(size=lbl.setter('text_size')); self.logs_layout.add_widget(lbl)


# ══════════════════════════════════════════════════════════════════════════════
#  PROFILE SCREEN
# ══════════════════════════════════════════════════════════════════════════════
class ProfileScreen(Screen):
    def build(self):
        root = BoxLayout(orientation='vertical')
        self.hero = HeroHeader(icon='🪪', title='My Profile', subtitle='Your personal space',
                               bg1=PRIMARY, bg2=PRIMARY_DARK, height=190)
        root.add_widget(self.hero)
        scroll = ScrollView(size_hint_y=1)
        form = BoxLayout(orientation='vertical', padding=dp(16), spacing=dp(10), size_hint_y=None)
        form.bind(minimum_height=form.setter('height'))

        info_card = make_card(); info_card.size_hint_y=None; info_card.height=dp(120)
        top_row = BoxLayout(spacing=dp(14), size_hint_y=None, height=dp(70))
        self.av_lbl = Label(text='👤', font_size='36sp', size_hint=(None,None), size=(dp(60),dp(60)))
        with self.av_lbl.canvas.before:
            Color(*PRIMARY, 0.15); self.av_bg = Ellipse(pos=self.av_lbl.pos, size=self.av_lbl.size)
        self.av_lbl.bind(pos=lambda w,v: setattr(self.av_bg,'pos',v),
                         size=lambda w,v: setattr(self.av_bg,'size',v))
        top_row.add_widget(self.av_lbl)
        details = BoxLayout(orientation='vertical', spacing=dp(4))
        self.name_lbl  = Label(text='—', font_size='15sp', bold=True, color=TEXT_DARK, halign='left', valign='top')
        self.email_lbl = Label(text='—', font_size='11sp', color=TEXT_MUTED, halign='left', valign='top')
        self.phone_lbl = Label(text='—', font_size='11sp', color=TEXT_MUTED, halign='left', valign='top')
        for l in [self.name_lbl, self.email_lbl, self.phone_lbl]:
            l.bind(size=l.setter('text_size')); details.add_widget(l)
        top_row.add_widget(details); info_card.add_widget(top_row)
        self.join_lbl = Label(text='📅 Member since —', font_size='10sp', color=TEXT_MUTED,
                              halign='left', valign='middle', size_hint_y=None, height=dp(28))
        self.join_lbl.bind(size=self.join_lbl.setter('text_size')); info_card.add_widget(self.join_lbl)
        form.add_widget(info_card)

        bio_card = make_card(); bio_card.size_hint_y=None; bio_card.height=dp(160)
        bio_card.add_widget(Label(text='Bio', font_size='13sp', bold=True, color=PRIMARY,
                                  size_hint_y=None, height=dp(28), halign='left', valign='middle'))
        self.bio_input = TextInput(hint_text='Tell the community about yourself...',
                                   background_color=(0.92,0.95,1.00,1), foreground_color=TEXT_DARK,
                                   size_hint_y=None, height=dp(80), padding=[dp(10),dp(8)], font_size='13sp')
        bio_card.add_widget(self.bio_input)
        save_bio_btn = make_rounded_button('  Save Bio', ACCENT, height=38, radius=8)
        save_bio_btn.bind(on_press=self.save_bio); bio_card.add_widget(save_bio_btn)
        form.add_widget(bio_card)

        tl_card = make_card(); tl_card.size_hint_y=None; tl_card.height=dp(300)
        tl_card.add_widget(Label(text='My Timeline', font_size='14sp', bold=True, color=PRIMARY,
                                  size_hint_y=None, height=dp(30), halign='left', valign='middle'))
        post_row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        self.tl_input = TextInput(hint_text='Share something...', multiline=False,
                                  background_color=(0.92,0.95,1.00,1), foreground_color=TEXT_DARK,
                                  hint_text_color=(*TEXT_MUTED[:3],0.6), padding=[dp(10),dp(10)], font_size='13sp')
        post_btn = make_rounded_button('Post', ACCENT, height=44, radius=8)
        post_btn.size_hint_x=0.28; post_btn.bind(on_press=self.post_timeline)
        post_row.add_widget(self.tl_input); post_row.add_widget(post_btn)
        tl_card.add_widget(post_row)
        self.tl_sv = ScrollView(size_hint_y=1)
        self.tl_layout = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(6))
        self.tl_layout.bind(minimum_height=self.tl_layout.setter('height'))
        self.tl_sv.add_widget(self.tl_layout); tl_card.add_widget(self.tl_sv)
        form.add_widget(tl_card)

        b_back = make_rounded_button('  Back to Home', (1,1,1,1), text_color=PRIMARY_DARK, height=50)
        b_back.bind(on_press=lambda *_: setattr(self.manager,'current','home')); form.add_widget(b_back)
        scroll.add_widget(form); root.add_widget(scroll); self.add_widget(root)

    def on_enter(self):
        if not current_user or not current_user_email: return
        def _f():
            r = api(f'/api/profile/{current_user_email}')
            tl = api(f'/api/timeline/{current_user_email}')
            Clock.schedule_once(lambda dt: self._render(r, tl), 0)
        threading.Thread(target=_f, daemon=True).start()

    @mainthread
    def _render(self, r, tl):
        if r.get('ok') and r.get('profile'):
            p = r['profile']
            self.hero.title_text = p.get('name', current_user); self.hero._draw()
            self.name_lbl.text  = p.get('name','—')
            self.email_lbl.text = current_user_email
            self.phone_lbl.text = p.get('phone') or 'Not set'
            jd = p.get('join_date') or p.get('created_at') or '—'
            self.join_lbl.text  = f'📅  Since {str(jd)[:10]}'
            self.bio_input.text = p.get('bio') or ''
        self._render_timeline(tl if isinstance(tl, list) else [])

    def _render_timeline(self, posts):
        self.tl_layout.clear_widgets()
        if not posts:
            self.tl_layout.add_widget(Label(text='No posts yet — share your first thought! 💙',
                                             color=TEXT_MUTED, font_size='12sp',
                                             size_hint_y=None, height=dp(50))); return
        for post in posts:
            row = BoxLayout(size_hint_y=None, height=dp(58), spacing=dp(8), padding=[dp(4),dp(4)])
            with row.canvas.before:
                Color(*ACCENT,0.08); row._bg=RoundedRectangle(pos=row.pos,size=row.size,radius=[dp(8)])
            row.bind(pos=lambda w,v: setattr(w._bg,'pos',v), size=lambda w,v: setattr(w._bg,'size',v))
            col = BoxLayout(orientation='vertical')
            t_lbl = Label(text=post.get('post_text',''), font_size='13sp', color=TEXT_DARK,
                          halign='left', valign='middle')
            t_lbl.bind(size=t_lbl.setter('text_size'))
            d_lbl = Label(text=str(post.get('timestamp',''))[:16], font_size='10sp', color=TEXT_MUTED,
                          halign='left', valign='middle', size_hint_y=None, height=dp(18))
            d_lbl.bind(size=d_lbl.setter('text_size'))
            col.add_widget(t_lbl); col.add_widget(d_lbl); row.add_widget(col)
            self.tl_layout.add_widget(row)

    def save_bio(self, *_):
        def _f(): api('/api/profile/update','POST',{'email':current_user_email,'bio':self.bio_input.text.strip()})
        threading.Thread(target=_f,daemon=True).start()
        self.bio_input.hint_text = '✅  Saved!'
        Clock.schedule_once(lambda dt: setattr(self.bio_input,'hint_text','Tell the community about yourself...'), 2)

    def post_timeline(self, *_):
        text = self.tl_input.text.strip()
        if not text: return
        self.tl_input.text = ''
        def _f():
            api('/api/timeline/post','POST',{'email':current_user_email,'text':text})
            tl = api(f'/api/timeline/{current_user_email}')
            Clock.schedule_once(lambda dt: self._render_timeline(tl if isinstance(tl,list) else []), 0)
        threading.Thread(target=_f,daemon=True).start()


# ══════════════════════════════════════════════════════════════════════════════
#  APP
# ══════════════════════════════════════════════════════════════════════════════
class UserHubApp(App):
    def build(self):
        self.title = 'User Hub — Real-Time'
        sm = ScreenManager(transition=FadeTransition(duration=0.2))
        for cls, name in [
            (HomeScreen,      'home'),
            (RegisterScreen,  'register'),
            (LoginScreen,     'login'),
            (ViewUsersScreen, 'view'),
            (ChatScreen,      'chat'),
            (ProfileScreen,   'profile'),
            (AdminScreen,     'admin'),
            (InboxScreen,     'inbox'),
            (DMScreen,        'dm'),
        ]:
            s = cls(name=name); s.build(); sm.add_widget(s)

        # Start socket connection in background
        connect_socket()
        return sm

if __name__ == '__main__':
    UserHubApp().run()