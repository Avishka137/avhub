# UserHub — Flask Web App

A full-featured community web app with chat, DMs, profiles, and admin panel.

## Features
- ✅ User registration with admin approval
- 💬 Live chat room (auto-refreshes every 3 seconds)
- 📬 Direct messages / inbox
- 🪪 User profiles with bio and profile picture
- 🛡️ Admin panel (approve/reject/delete users, clear chat, view logs)

## Admin credentials
- Email: `admin@userhub.com`
- Password: `Admin@1234`

---

## Run locally

```bash
pip install flask werkzeug gunicorn
python app.py
```
Then open http://127.0.0.1:5000

---

## Deploy FREE on Render.com (recommended)

1. Push this folder to a **GitHub repository**
2. Go to https://render.com → Sign up free
3. Click **New → Web Service**
4. Connect your GitHub repo
5. Set these:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn app:app`
   - **Environment:** Python 3
6. Click **Deploy** — done! You get a free URL like `https://userhub.onrender.com`

> ⚠️ On Render free tier, the app sleeps after 15 minutes of inactivity and takes ~30s to wake up on next visit.

---

## Deploy FREE on Railway.app (alternative)

1. Push to GitHub
2. Go to https://railway.app → Login with GitHub
3. Click **New Project → Deploy from GitHub repo**
4. Select your repo — Railway auto-detects the Procfile
5. Done! Free $5/month credit included.

---

## Important note about the database

The app uses **SQLite** stored as `userhub.db` on the server.
On free hosting tiers, the filesystem resets on redeploy — meaning the database gets wiped.

For a **permanent database**, replace SQLite with a free cloud database:
- **Supabase** (free PostgreSQL) — I can help you set this up
