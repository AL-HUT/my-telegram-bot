import asyncio
import logging
import os
import random
import re
import shutil
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputFile
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, ContextTypes, filters
)

# ==================== الإعدادات ====================
BOT_TOKEN = os.environ.get("BOT_TOKEN", "حط_التوكن_هون")
CHANNEL_URL = os.environ.get("CHANNEL_URL", "https://t.me/حط_رابط_قناة_اخوك_هون")
LATEST_VIDEO_URL = os.environ.get("LATEST_VIDEO_URL", "https://youtube.com/حط_رابط_آخر_فيديو")
ADMIN_IDS = [int(x) for x in os.environ.get("ADMIN_IDS", "").split(",") if x.strip().isdigit()]
DB_PATH = os.environ.get("DB_PATH", "bot.db")

if not BOT_TOKEN or BOT_TOKEN == "حط_التوكن_هون":
    raise SystemExit("❌ BOT_TOKEN مش محدد. حطه بمتغير البيئة BOT_TOKEN أو عدّل الكود.")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

# ==================== الثوابت ====================
LEVELS = [
    (0,   "🌱 مبتدئ"),
    (10,  "🌿 متوسط"),
    (30,  "🌳 متقدم"),
    (100, "🏆 خبير"),
]

ACHIEVEMENTS = {
    "first_quiz":      "🎓 أول إجابة صحيحة",
    "quiz_master":     "🧠 10 إجابات صحيحة",
    "first_invite":    "🤝 أول صديق",
    "five_invites":    "👥 5 أصدقاء",
    "ten_invites":     "🌟 10 أصدقاء",
    "week_streak":     "🔥 7 أيام متتالية",
    "level_mid":       "🌿 وصلت مستوى متوسط",
    "level_adv":       "🌳 وصلت مستوى متقدم",
    "level_expert":    "🏆 وصلت مستوى خبير",
    "missions_master": "📋 أكملت كل المهام اليومية",
    "wheel_lucky":     "🍀 حظ سعيد في العجلة (10+)",
}

LEVEL_ACHIEVEMENT_MAP = {
    2: "level_mid",
    3: "level_adv",
    4: "level_expert",
}

MISSIONS = {
    "view_video":   {"name": "📺 افتح آخر فيديو",         "reward": 1},
    "quiz_correct": {"name": "🧠 أجب على سؤال صحيح",      "reward": 2},
    "wheel_spin":   {"name": "🎰 لف عجلة الحظ",           "reward": 1},
    "daily_claim":  {"name": "🎁 استلم المكافأة اليومية", "reward": 1},
}

WHEEL_SEGMENTS = [
    (0, 10), (1, 25), (2, 20), (3, 15),
    (5, 12), (7, 10), (10, 6), (15, 2),
]

QUIZ = [
    {"q": "ما هو الذكاء الاصطناعي التوليدي؟",
     "options": ["نظام يولد محتوى جديد", "برنامج للحساب فقط", "متصفح إنترنت"],
     "answer": 0},
    {"q": "أي من التالي نموذج لغوي كبير؟",
     "options": ["Photoshop", "GPT", "Excel"],
     "answer": 1},
    {"q": "ما هو Prompt؟",
     "options": ["نوع ملف", "أمر أو سؤال للنموذج", "برنامج مكافح فيروسات"],
     "answer": 1},
    {"q": "أي أداة تولد صوراً من نص؟",
     "options": ["Midjourney", "Notepad", "WinRAR"],
     "answer": 0},
    {"q": "ما معنى Machine Learning؟",
     "options": ["تعلم الآلة", "تعلم اللغة", "تعلم السباحة"],
     "answer": 0},
    {"q": "ما هي الشبكة العصبية (Neural Network)؟",
     "options": ["نموذج مستوحى من الدماغ", "شبكة إنترنت", "برنامج ترجمة"],
     "answer": 0},
    {"q": "ما معنى Token في نماذج اللغة؟",
     "options": ["كلمة أو جزء كلمة", "رمز QR", "نوع ذاكرة"],
     "answer": 0},
    {"q": "أي من التالي أداة OpenAI؟",
     "options": ["ChatGPT", "Notion", "Figma"],
     "answer": 0},
    {"q": "ما هو Overfitting؟",
     "options": ["النموذج يحفظ بدل ما يتعلم", "مشكلة في الإنترنت", "نوع بيانات"],
     "answer": 0},
    {"q": "ما الفرق بين AI و ML؟",
     "options": ["AI أوسع و ML جزء منه", "ML أوسع و AI جزء منه", "نفس الشي"],
     "answer": 0},
    {"q": "أي أداة تولد فيديو من نص؟",
     "options": ["Sora", "Excel", "VLC"],
     "answer": 0},
    {"q": "ما معنى Fine-tuning؟",
     "options": ["تدريب إضافي على بيانات مخصصة", "ضبط الصوت", "مسح البيانات"],
     "answer": 0},
    {"q": "ما هو Hallucination في الذكاء الاصطناعي؟",
     "options": ["توليد معلومات خاطئة بثقة", "عطل بالكهرباء", "نوع ذاكرة"],
     "answer": 0},
    {"q": "أي لغة برمجة الأكثر استخداماً في AI؟",
     "options": ["Python", "HTML", "SQL"],
     "answer": 0},
    {"q": "ما هو Transformer؟",
     "options": ["معمارية نماذج اللغة", "محول كهرباء", "نوع قاعدة بيانات"],
     "answer": 0},
    {"q": "ما معنى API؟",
     "options": ["واجهة برمجية للتطبيقات", "نوع ملف", "نوع متصفح"],
     "answer": 0},
    {"q": "أي شركة طوّرت GPT؟",
     "options": ["OpenAI", "Google", "Apple"],
     "answer": 0},
    {"q": "ما هو Dataset؟",
     "options": ["مجموعة بيانات للتدريب", "نوع ملف صوتي", "برنامج"],
     "answer": 0},
    {"q": "أي من التالي مش نموذج ذكاء اصطناعي؟",
     "options": ["Photoshop", "Claude", "Gemini"],
     "answer": 0},
    {"q": "ما معنى NLP؟",
     "options": ["معالجة اللغة الطبيعية", "شبكة برمجية", "نظام تشغيل"],
     "answer": 0},
    {"q": "ما هو Reinforcement Learning؟",
     "options": ["التعلم بالمكافآت والعقوبات", "التعلم من الكتب", "التعلم من الصور فقط"],
     "answer": 0},
    {"q": "أي من التالي نموذج من Google؟",
     "options": ["Gemini", "Claude", "Llama"],
     "answer": 0},
    {"q": "ما معنى Embedding؟",
     "options": ["تمثيل رقمي للنص", "نوع ملف", "شاشة عرض"],
     "answer": 0},
    {"q": "ما هو GPU وأهميته في AI؟",
     "options": ["معالج رسومات يسرّع التدريب", "نوع إنترنت", "برنامج"],
     "answer": 0},
    {"q": "ما معنى Context Window؟",
     "options": ["حجم النص اللي يشتغل عليه النموذج", "نافذة المتصفح", "نوع ذاكرة"],
     "answer": 0},
]

# ==================== الثوابت الزمنية ====================
QUIZ_ATTEMPTS_ALLOWED = 2
QUIZ_COOLDOWN = 20
QUIZ_SESSION_TTL = 3600
QUIZ_SESSIONS_MAX = 5000
START_COOLDOWN = 2
WHEEL_COOLDOWN_HOURS = 8
ERROR_NOTIFY_COOLDOWN = 60

# ==================== الكاش ====================
_answered_quizzes = {}   # (chat_id, msg_id) -> ts
_quiz_sessions = {}      # (chat_id, msg_id) -> {q_idx, correct, ts, attempts}
_last_start = {}         # user_id -> ts
_last_quiz = {}          # user_id -> ts
_last_error_notify = {}  # err_type -> ts
_last_gc = 0
_bot_username = None

_restore_lock = asyncio.Lock()

VALID_CALLBACK_PATTERN = (
    r"^(q\|\d+\|\d+|new|quiz|daily|wheel|missions|"
    r"achievements|invite|points|top|share|menu)$"
)


# ==================== مساعدات الكاش ====================
def _gc_caches():
    global _last_gc
    now = time.time()
    if now - _last_gc < 60:
        return
    _last_gc = now
    for k in list(_answered_quizzes.keys()):
        if now - _answered_quizzes[k] > QUIZ_SESSION_TTL:
            del _answered_quizzes[k]
    for k in list(_quiz_sessions.keys()):
        if now - _quiz_sessions[k]["ts"] > QUIZ_SESSION_TTL:
            del _quiz_sessions[k]
    for k in list(_last_start.keys()):
        if now - _last_start[k] > 60:
            del _last_start[k]
    for k in list(_last_quiz.keys()):
        if now - _last_quiz[k] > QUIZ_COOLDOWN * 2:
            del _last_quiz[k]


def _prune_quiz_sessions():
    if len(_quiz_sessions) <= QUIZ_SESSIONS_MAX:
        return
    items = sorted(_quiz_sessions.items(), key=lambda x: x[1]["ts"])
    to_remove = len(items) - QUIZ_SESSIONS_MAX + 500
    for k, _ in items[:to_remove]:
        _quiz_sessions.pop(k, None)
    logging.info(f"Pruned {to_remove} old quiz sessions")


def _check_start_rate(user_id):
    _gc_caches()
    now = time.time()
    if now - _last_start.get(user_id, 0) < START_COOLDOWN:
        return False
    _last_start[user_id] = now
    return True


def _can_get_quiz(user_id):
    _gc_caches()
    now = time.time()
    if now - _last_quiz.get(user_id, 0) < QUIZ_COOLDOWN:
        return False
    _last_quiz[user_id] = now
    return True


def _is_quiz_answered(chat_id, message_id):
    return (chat_id, message_id) in _answered_quizzes


def _mark_quiz_answered(chat_id, message_id):
    _answered_quizzes[(chat_id, message_id)] = time.time()


async def get_bot_username(context):
    global _bot_username
    if not _bot_username:
        me = await context.bot.get_me()
        _bot_username = me.username
    return _bot_username


# ==================== قاعدة البيانات ====================
def _connect():
    """اتصال عادي - لعمليات القراءة"""
    return sqlite3.connect(DB_PATH, timeout=30)


def _connect_atomic():
    """اتصال للعمليات الذرّية (transactions يدوية)"""
    return sqlite3.connect(DB_PATH, timeout=30, isolation_level=None)


def init_db():
    conn = _connect()
    c = conn.cursor()
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA synchronous=NORMAL")

    c.execute("""CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        points INTEGER DEFAULT 0,
        invites INTEGER DEFAULT 0,
        invited_by INTEGER,
        correct_answers INTEGER DEFAULT 0,
        last_daily TEXT,
        daily_streak INTEGER DEFAULT 0,
        last_wheel_spin TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS achievements (
        user_id INTEGER,
        achievement_id TEXT,
        achieved_at TEXT,
        PRIMARY KEY (user_id, achievement_id)
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS daily_missions (
        user_id INTEGER,
        mission_date TEXT,
        mission_id TEXT,
        completed_at TEXT,
        PRIMARY KEY (user_id, mission_date, mission_id)
    )""")
    c.execute("CREATE INDEX IF NOT EXISTS idx_users_points ON users(points DESC)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_missions_date ON daily_missions(mission_date)")

    c.execute("PRAGMA table_info(users)")
    existing_cols = {row[1] for row in c.fetchall()}
    if "last_wheel_spin" not in existing_cols:
        c.execute("ALTER TABLE users ADD COLUMN last_wheel_spin TEXT")
        logging.info("Migration: added last_wheel_spin to users")

    conn.commit()
    conn.close()


def ensure_user(user_id, username=None):
    conn = _connect()
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)",
              (user_id, username or f"user_{user_id}"))
    conn.commit()
    conn.close()


def get_level(points):
    for i in range(len(LEVELS) - 1, -1, -1):
        if points >= LEVELS[i][0]:
            return (i + 1, LEVELS[i][1])
    return (1, LEVELS[0][1])


def _safe_fromisoformat(s):
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (ValueError, TypeError):
        return None


def _now_iso():
    return datetime.now(timezone.utc).isoformat()


def _today_str():
    return datetime.now(timezone.utc).date().isoformat()


def _yesterday_str():
    return (datetime.now(timezone.utc) - timedelta(days=1)).date().isoformat()


# ==================== Helpers للعمليات الذرّية ====================
def _try_grant_achievement_tx(c, user_id, achievement_id):
    c.execute("SELECT 1 FROM achievements WHERE user_id=? AND achievement_id=?",
              (user_id, achievement_id))
    if c.fetchone():
        return None
    c.execute(
        "INSERT INTO achievements (user_id, achievement_id, achieved_at) VALUES (?, ?, ?)",
        (user_id, achievement_id, _now_iso())
    )
    return ACHIEVEMENTS.get(achievement_id)


def _award_in_tx(c, user_id, base_pts, mission_id=None):
    c.execute("SELECT points FROM users WHERE user_id=?", (user_id,))
    old_points = c.fetchone()[0]

    total_pts = base_pts
    mission_info = None
    today = _today_str()

    if mission_id and mission_id in MISSIONS:
        c.execute("""INSERT OR IGNORE INTO daily_missions
            (user_id, mission_date, mission_id, completed_at)
            VALUES (?, ?, ?, ?)""",
            (user_id, today, mission_id, _now_iso()))
        if c.rowcount > 0:
            m = MISSIONS[mission_id]
            total_pts += m["reward"]
            mission_info = {"name": m["name"], "bonus": m["reward"]}

    if total_pts > 0:
        c.execute("UPDATE users SET points = points + ? WHERE user_id=?",
                  (total_pts, user_id))

    c.execute("SELECT points FROM users WHERE user_id=?", (user_id,))
    new_points = c.fetchone()[0]

    achievements = []

    old_lvl = get_level(old_points)[0]
    new_lvl = get_level(new_points)
    level_up = None
    if new_lvl[0] > old_lvl:
        level_up = new_lvl
        for n in range(2, new_lvl[0] + 1):
            ach_id = LEVEL_ACHIEVEMENT_MAP.get(n)
            if ach_id:
                ach = _try_grant_achievement_tx(c, user_id, ach_id)
                if ach:
                    achievements.append(ach)

    if mission_id:
        c.execute(
            "SELECT COUNT(*) FROM daily_missions WHERE user_id=? AND mission_date=?",
            (user_id, today)
        )
        if c.fetchone()[0] >= len(MISSIONS):
            ach = _try_grant_achievement_tx(c, user_id, "missions_master")
            if ach:
                achievements.append(ach)

    return {
        "pts_awarded": total_pts,
        "old": old_points,
        "new": new_points,
        "level_up": level_up,
        "achievements": achievements,
        "mission": mission_info,
    }


# ==================== العمليات الذرّية العامة ====================
def award_with_mission_atomic(user_id, base_pts, mission_id=None):
    conn = _connect_atomic()
    try:
        conn.execute("BEGIN IMMEDIATE")
        c = conn.cursor()
        c.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)",
                  (user_id, f"user_{user_id}"))
        result = _award_in_tx(c, user_id, base_pts, mission_id)
        conn.execute("COMMIT")
        if result["achievements"]:
            logging.info(f"Achievements user={user_id}: {result['achievements']}")
        return result
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        raise
    finally:
        conn.close()


def quiz_correct_atomic(user_id):
    conn = _connect_atomic()
    try:
        conn.execute("BEGIN IMMEDIATE")
        c = conn.cursor()
        c.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)",
                  (user_id, f"user_{user_id}"))

        c.execute("UPDATE users SET correct_answers = correct_answers + 1 WHERE user_id=?",
                  (user_id,))
        c.execute("SELECT correct_answers FROM users WHERE user_id=?", (user_id,))
        count = c.fetchone()[0]

        result = _award_in_tx(c, user_id, 3, "quiz_correct")

        if count == 1:
            ach = _try_grant_achievement_tx(c, user_id, "first_quiz")
            if ach:
                result["achievements"].append(ach)
        elif count == 10:
            ach = _try_grant_achievement_tx(c, user_id, "quiz_master")
            if ach:
                result["achievements"].append(ach)

        conn.execute("COMMIT")
        if result["achievements"]:
            logging.info(f"Achievements user={user_id}: {result['achievements']}")
        return result
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        raise
    finally:
        conn.close()


def claim_daily_full_atomic(user_id):
    conn = _connect_atomic()
    try:
        conn.execute("BEGIN IMMEDIATE")
        c = conn.cursor()
        c.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)",
                  (user_id, f"user_{user_id}"))

        c.execute("SELECT last_daily, daily_streak FROM users WHERE user_id=?", (user_id,))
        row = c.fetchone()
        last_daily, prev_streak = row if row else (None, 0)

        today = _today_str()
        yesterday = _yesterday_str()

        if last_daily == today:
            conn.execute("ROLLBACK")
            return None

        streak = (prev_streak or 0) + 1 if last_daily == yesterday else 1
        reward = 5 if streak >= 7 else 2

        c.execute("UPDATE users SET last_daily=?, daily_streak=? WHERE user_id=?",
                  (today, streak, user_id))

        result = _award_in_tx(c, user_id, reward, "daily_claim")
        result["reward"] = reward
        result["streak"] = streak

        if streak >= 7:
            ach = _try_grant_achievement_tx(c, user_id, "week_streak")
            if ach:
                result["achievements"].append(ach)

        conn.execute("COMMIT")
        if result["achievements"]:
            logging.info(f"Daily: user={user_id} reward={reward} "
                         f"streak={streak} achs={result['achievements']}")
        return result
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        raise
    finally:
        conn.close()


def check_wheel_cooldown(user_id):
    conn = _connect()
    c = conn.cursor()
    c.execute("SELECT last_wheel_spin FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    conn.close()

    if not row or not row[0]:
        return (True, 0)

    last = _safe_fromisoformat(row[0])
    if not last:
        return (True, 0)

    now = datetime.now(timezone.utc)
    elapsed = (now - last).total_seconds()
    cooldown = WHEEL_COOLDOWN_HOURS * 3600

    if elapsed >= cooldown:
        return (True, 0)
    return (False, int(cooldown - elapsed))


def spin_wheel():
    values, weights = zip(*WHEEL_SEGMENTS)
    return random.choices(values, weights=weights, k=1)[0]


def spin_wheel_full_atomic(user_id):
    conn = _connect_atomic()
    try:
        conn.execute("BEGIN IMMEDIATE")
        c = conn.cursor()
        c.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)",
                  (user_id, f"user_{user_id}"))

        c.execute("SELECT last_wheel_spin FROM users WHERE user_id=?", (user_id,))
        row = c.fetchone()
        prev_spin = row[0] if row else None

        now = datetime.now(timezone.utc)
        cooldown = WHEEL_COOLDOWN_HOURS * 3600

        if prev_spin:
            last = _safe_fromisoformat(prev_spin)
            if last:
                elapsed = (now - last).total_seconds()
                if elapsed < cooldown:
                    conn.execute("ROLLBACK")
                    return {"on_cooldown": True, "wait": int(cooldown - elapsed)}

        points = spin_wheel()
        c.execute("UPDATE users SET last_wheel_spin=? WHERE user_id=?",
                  (now.isoformat(), user_id))

        result = _award_in_tx(c, user_id, points, "wheel_spin")
        result["spin_points"] = points

        if points >= 10:
            ach = _try_grant_achievement_tx(c, user_id, "wheel_lucky")
            if ach:
                result["achievements"].append(ach)

        conn.execute("COMMIT")
        if result["achievements"]:
            logging.info(f"Wheel: user={user_id} +{points} "
                         f"achs={result['achievements']}")
        return result
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        raise
    finally:
        conn.close()


def add_user(user_id, username, invited_by=None):
    result = {"inviter_id": None, "achievements": [], "level_up": None, "is_new": False}
    conn = _connect_atomic()
    try:
        conn.execute("BEGIN IMMEDIATE")
        c = conn.cursor()

        valid_inviter = None
        if invited_by and invited_by != user_id:
            c.execute("SELECT 1 FROM users WHERE user_id=?", (invited_by,))
            if c.fetchone():
                valid_inviter = invited_by

        c.execute(
            "INSERT OR IGNORE INTO users (user_id, username, invited_by) VALUES (?, ?, ?)",
            (user_id, username, valid_inviter)
        )

        if c.rowcount == 0:
            c.execute(
                "UPDATE users SET username=? WHERE user_id=? "
                "AND (username IS NULL OR username LIKE 'user_%')",
                (username, user_id)
            )
            conn.execute("COMMIT")
            return result

        result["is_new"] = True

        if valid_inviter:
            c.execute("SELECT points, invites FROM users WHERE user_id=?", (valid_inviter,))
            old_points, old_invites = c.fetchone()

            c.execute(
                "UPDATE users SET points = points + 5, invites = invites + 1 WHERE user_id=?",
                (valid_inviter,)
            )

            new_points = old_points + 5
            new_invites = old_invites + 1
            result["inviter_id"] = valid_inviter

            old_lvl = get_level(old_points)[0]
            new_lvl = get_level(new_points)
            if new_lvl[0] > old_lvl:
                result["level_up"] = new_lvl
                for n in range(2, new_lvl[0] + 1):
                    ach_id = LEVEL_ACHIEVEMENT_MAP.get(n)
                    if ach_id:
                        ach = _try_grant_achievement_tx(c, valid_inviter, ach_id)
                        if ach:
                            result["achievements"].append(ach)

            for threshold, ach_id in [(1, "first_invite"),
                                       (5, "five_invites"),
                                       (10, "ten_invites")]:
                if new_invites >= threshold:
                    ach = _try_grant_achievement_tx(c, valid_inviter, ach_id)
                    if ach:
                        result["achievements"].append(ach)

        conn.execute("COMMIT")
        if valid_inviter:
            logging.info(f"New user: id={user_id} invited_by={valid_inviter}")
        else:
            logging.info(f"New user: id={user_id}")
        return result
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        raise
    finally:
        conn.close()


# ==================== قراءة البيانات ====================
def get_stats(user_id):
    conn = _connect()
    c = conn.cursor()
    c.execute(
        "SELECT points, invites, correct_answers, daily_streak FROM users WHERE user_id=?",
        (user_id,)
    )
    row = c.fetchone()
    conn.close()
    return row if row else (0, 0, 0, 0)


def get_user_rank(user_id):
    """يرجع ترتيب المستخدم والعدد الكلي للمستخدمين"""
    conn = _connect()
    c = conn.cursor()
    c.execute("SELECT points FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    if not row:
        conn.close()
        return None, 0
    pts = row[0]
    c.execute("SELECT COUNT(*) FROM users WHERE points > ?", (pts,))
    higher = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM users")
    total = c.fetchone()[0]
    conn.close()
    return higher + 1, total


def get_achievements(user_id):
    conn = _connect()
    c = conn.cursor()
    c.execute("SELECT achievement_id, achieved_at FROM achievements WHERE user_id=?",
              (user_id,))
    rows = c.fetchall()
    conn.close()
    return rows


def top_users(limit=10):
    conn = _connect()
    c = conn.cursor()
    c.execute("SELECT username, points, invites FROM users ORDER BY points DESC LIMIT ?",
              (limit,))
    rows = c.fetchall()
    conn.close()
    return rows


def admin_stats():
    conn = _connect()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM users")
    total = c.fetchone()[0]
    c.execute("SELECT SUM(points), SUM(invites), SUM(correct_answers) FROM users")
    sums = c.fetchone()
    c.execute("SELECT COUNT(*) FROM achievements")
    achs = c.fetchone()[0]
    today = _today_str()
    c.execute("SELECT COUNT(*) FROM daily_missions WHERE mission_date=?", (today,))
    missions_today = c.fetchone()[0]
    c.execute("SELECT COUNT(DISTINCT user_id) FROM daily_missions WHERE mission_date=?",
              (today,))
    active_today = c.fetchone()[0]
    conn.close()
    return {
        "total_users": total,
        "total_points": sums[0] or 0,
        "total_invites": sums[1] or 0,
        "total_correct": sums[2] or 0,
        "total_achievements": achs,
        "missions_today": missions_today,
        "active_today": active_today,
    }


# ==================== Formatting helpers ====================
def format_wait(seconds):
    if seconds <= 0:
        return "لحظة"
    if seconds < 60:
        return f"{seconds} ثانية"
    h = seconds // 3600
    m = (seconds % 3600) // 60
    parts = []
    if h:
        parts.append(f"{h} ساعة")
    if m:
        parts.append(f"{m} دقيقة")
    return " و ".join(parts) if parts else f"{seconds} ثانية"


def _progress_bar(done_count, total_count, length=8):
    if total_count <= 0:
        return ""
    filled = round((done_count / total_count) * length)
    return "▓" * filled + "░" * (length - filled)


def build_award_message(header, result):
    lines = []
    if header:
        lines.append(header)
    if result.get("mission"):
        m = result["mission"]
        lines.append(f"📋 مهمة يومية: {m['name']} (+{m['bonus']})")
    if result.get("level_up"):
        lines.append(f"🎉 ترقيت إلى: {result['level_up'][1]}")
    for ach in result.get("achievements", []):
        lines.append(f"🏅 إنجاز: {ach}")
    return "\n".join(lines)


def build_main_menu():
    keyboard = [
        [InlineKeyboardButton("🎬 آخر فيديو", callback_data="new"),
         InlineKeyboardButton("🧠 اختبر نفسك", callback_data="quiz")],
        [InlineKeyboardButton("🎁 مكافأة يومية", callback_data="daily"),
         InlineKeyboardButton("🎰 عجلة الحظ", callback_data="wheel")],
        [InlineKeyboardButton("📋 مهامي", callback_data="missions"),
         InlineKeyboardButton("📤 شاركني", callback_data="share")],
        [InlineKeyboardButton("🏅 إنجازاتي", callback_data="achievements"),
         InlineKeyboardButton("🔗 ادعُ أصدقاءك", callback_data="invite")],
        [InlineKeyboardButton("📊 نقاطي", callback_data="points"),
         InlineKeyboardButton("🏆 المتصدرون", callback_data="top")],
        [InlineKeyboardButton("📢 القناة", url=CHANNEL_URL)],
    ]
    return InlineKeyboardMarkup(keyboard)


def build_back_menu(extra_buttons=None):
    rows = []
    if extra_buttons:
        rows.extend(extra_buttons)
    rows.append([InlineKeyboardButton("🏠 القائمة الرئيسية", callback_data="menu")])
    return InlineKeyboardMarkup(rows)


def build_shuffled_quiz(q_idx):
    q = QUIZ[q_idx]
    indexed = list(enumerate(q["options"]))
    random.shuffle(indexed)
    correct_idx = 0
    buttons = []
    for new_idx, (orig_idx, text) in enumerate(indexed):
        if orig_idx == q["answer"]:
            correct_idx = new_idx
        buttons.append([InlineKeyboardButton(text, callback_data=f"q|{q_idx}|{new_idx}")])
    buttons.append([InlineKeyboardButton("🏠 القائمة الرئيسية", callback_data="menu")])
    return q["q"], InlineKeyboardMarkup(buttons), correct_idx


def build_missions_text(user_id):
    today = _today_str()
    conn = _connect()
    c = conn.cursor()
    c.execute("SELECT mission_id FROM daily_missions WHERE user_id=? AND mission_date=?",
              (user_id, today))
    done = {row[0] for row in c.fetchall()}
    conn.close()

    lines = ["📋 مهامك اليومية:\n"]
    completed = 0
    pending_reward = 0
    for mission_id, m in MISSIONS.items():
        if mission_id in done:
            lines.append(f"✅ {m['name']} (+{m['reward']})")
            completed += 1
        else:
            lines.append(f"⬜ {m['name']} (+{m['reward']})")
            pending_reward += m["reward"]

    total = len(MISSIONS)
    bar = _progress_bar(completed, total)
    lines.append(f"\n📊 التقدم: {bar} {completed}/{total}")
    if completed == total:
        lines.append("🎉 أكملت كل المهام اليومية! برافو 👏")
    else:
        lines.append(f"💡 باقي {total - completed} مهمة = +{pending_reward} نقاط")
    return "\n".join(lines)


def build_points_text(user_id):
    points, invites, correct, streak = get_stats(user_id)
    _, lvl_name = get_level(points)
    rank, total_users = get_user_rank(user_id)
    rank_line = f"🏅 الترتيب: #{rank} من {total_users}\n" if rank else ""
    return (
        f"📊 إحصائياتك:\n"
        f"⭐ النقاط: {points}\n"
        f"🎯 المستوى: {lvl_name}\n"
        f"{rank_line}"
        f"👥 المدعوون: {invites}\n"
        f"✅ إجابات صحيحة: {correct}\n"
        f"🔥 سلسلة: {streak} يوم"
    )


def build_top_text():
    rows = top_users()
    if not rows:
        return None
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    text = "🏆 المتصدرون:\n\n"
    for i, (uname, pts, inv) in enumerate(rows, 1):
        _, lvl_name = get_level(pts)
        display_name = (uname or 'مستخدم')[:20]
        prefix = medals.get(i, f"{i}.")
        text += f"{prefix} {display_name} {lvl_name} — ⭐ {pts} | 👥 {inv}\n"
    return text


async def build_share_payload(user, context):
    bot_username = await get_bot_username(context)
    points, invites, correct, _ = get_stats(user.id)
    _, lvl_name = get_level(points)

    bot_link = f"https://t.me/{bot_username}?start={user.id}"
    share_text = (
        f"🤖 أنا أتعلم الذكاء الاصطناعي على هذا البوت!\n\n"
        f"⭐ نقاطي: {points}\n"
        f"🎯 مستواي: {lvl_name}\n"
        f"✅ إجابات صحيحة: {correct}\n"
        f"👥 أصدقاء مدعوون: {invites}"
    )
    share_url = (
        f"https://t.me/share/url?"
        f"url={quote(bot_link, safe='')}&text={quote(share_text, safe='')}"
    )
    return (share_text, bot_link, share_url)


# ==================== Handlers موحّدة ====================
async def _handle_daily(user, reply_fn):
    ensure_user(user.id, user.first_name)
    try:
        result = claim_daily_full_atomic(user.id)
    except Exception as e:
        logging.error(f"Daily claim failed user={user.id}: {e}", exc_info=True)
        await reply_fn("⚠️ صار خطأ تقني. حاول مرة ثانية بعد شوي.",
                       reply_markup=build_back_menu())
        return

    if not result:
        await reply_fn("⏳ جبت مكافأة اليوم! ارجع بكرا 😊",
                       reply_markup=build_back_menu())
        return

    header = (f"🎁 مكافأة يومية: +{result['reward']} نقطة\n"
              f"🔥 سلسلة: {result['streak']} يوم")
    await reply_fn(build_award_message(header, result),
                   reply_markup=build_back_menu())


async def _handle_wheel(user, reply_fn):
    ensure_user(user.id, user.first_name)

    can, wait = check_wheel_cooldown(user.id)
    if not can:
        await reply_fn(f"⏳ ارجع بعد {format_wait(wait)} للفة مرة ثانية",
                       reply_markup=build_back_menu())
        return

    msg = await reply_fn("🎰 العجلة تدور...")
    await asyncio.sleep(0.6)

    try:
        result = spin_wheel_full_atomic(user.id)
    except Exception as e:
        logging.error(f"Wheel failed user={user.id}: {e}", exc_info=True)
        try:
            await msg.edit_text("⚠️ صار خطأ تقني. حاول مرة ثانية.",
                                reply_markup=build_back_menu())
        except Exception:
            pass
        return

    if result.get("on_cooldown"):
        try:
            await msg.edit_text(
                f"⏳ ارجع بعد {format_wait(result['wait'])} للفة مرة ثانية",
                reply_markup=build_back_menu()
            )
        except Exception:
            pass
        return

    points = result["spin_points"]
    if points == 0 and result.get("mission"):
        header = "😢 حظ أوفر من العجلة! لكن مهمة كملت 👇"
    elif points == 0:
        header = "😢 حظ أوفر! 0 من العجلة"
    else:
        header = f"🎉 ربحت {points} نقطة من العجلة!"

    try:
        await msg.edit_text(build_award_message(header, result),
                            reply_markup=build_back_menu())
    except Exception:
        await reply_fn(build_award_message(header, result),
                       reply_markup=build_back_menu())


async def _handle_quiz(user, reply_fn):
    ensure_user(user.id, user.first_name)
    if not _can_get_quiz(user.id):
        await reply_fn(f"⏳ استنى {QUIZ_COOLDOWN} ثانية قبل السؤال التالي",
                       reply_markup=build_back_menu())
        return

    q_idx = random.randrange(len(QUIZ))
    q_text, kb, correct_idx = build_shuffled_quiz(q_idx)
    msg = await reply_fn(f"🧠 سؤال:\n{q_text}", reply_markup=kb)

    _prune_quiz_sessions()
    _quiz_sessions[(msg.chat_id, msg.message_id)] = {
        "q_idx": q_idx,
        "correct": correct_idx,
        "ts": time.time(),
        "attempts": 0,
    }


# ==================== Command Handlers ====================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user or user.is_bot:
        return
    if not _check_start_rate(user.id):
        return

    invited_by = None
    if context.args:
        try:
            invited_by = int(context.args[0])
        except ValueError:
            pass

    display_name = user.username or user.first_name or f"user_{user.id}"

    try:
        result = add_user(user.id, display_name, invited_by)
    except Exception as e:
        logging.error(f"add_user failed user={user.id}: {e}", exc_info=True)
        await update.message.reply_text("⚠️ صار خطأ. حاول مرة ثانية.")
        return

    if result["inviter_id"]:
        try:
            text = "🎉 شخص جديد انضم عبر رابطك! +5 نقاط"
            for ach in result["achievements"]:
                text += f"\n{ach}"
            if result["level_up"]:
                text += f"\n\n🎉 ترقيت إلى: {result['level_up'][1]}"
            await context.bot.send_message(result["inviter_id"], text)
        except Exception as e:
            logging.warning(f"Couldn't notify inviter: {e}")

    points, _, _, _ = get_stats(user.id)
    _, lvl_name = get_level(points)

    greeting = (
        f"أهلاً وسهلاً {user.first_name} 👋" if result["is_new"]
        else f"أهلاً من جديد {user.first_name} 👋"
    )

    await update.message.reply_text(
        f"{greeting}\n\n"
        f"⭐ نقاطك: {points}\n"
        f"🎯 مستواك: {lvl_name}\n\n"
        "اختر من القائمة:",
        reply_markup=build_main_menu()
    )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "الأوامر المتاحة:\n"
        "/start - القائمة الرئيسية\n"
        "/new - آخر فيديو\n"
        "/quiz - اختبار AI\n"
        "/daily - مكافأة يومية\n"
        "/wheel - عجلة الحظ\n"
        "/missions - المهام اليومية\n"
        "/achievements - إنجازاتي\n"
        "/invite - رابط دعوتك\n"
        "/share - شارك نتائجك\n"
        "/points - نقاطك وترتيبك\n"
        "/top - المتصدرون\n"
        "/admin - إحصائيات البوت\n"
        "/backup - نسخة احتياطية\n"
        "/restore - استرجاع نسخة\n"
        "/help - هذه القائمة",
        reply_markup=build_back_menu()
    )


async def new_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_user(user.id, user.first_name)

    try:
        result = award_with_mission_atomic(user.id, 0, "view_video")
    except Exception as e:
        logging.error(f"view_video failed user={user.id}: {e}", exc_info=True)
        result = None

    text = f"🎬 آخر فيديو على القناة:\n{LATEST_VIDEO_URL}\n\n📢 {CHANNEL_URL}"
    if result:
        extra = build_award_message("", result).strip()
        if extra:
            text += f"\n\n{extra}"
    await update.message.reply_text(text, reply_markup=build_back_menu())


async def quiz_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _handle_quiz(update.effective_user, update.message.reply_text)


async def daily_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _handle_daily(update.effective_user, update.message.reply_text)


async def wheel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _handle_wheel(update.effective_user, update.message.reply_text)


async def missions_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_user(user.id, user.first_name)
    await update.message.reply_text(build_missions_text(user.id),
                                    reply_markup=build_back_menu())


async def achievements_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_user(user.id, user.first_name)
    rows = get_achievements(user.id)
    if not rows:
        await update.message.reply_text(
            "🏅 ما عندك إنجازات بعد. جرّب تحل أسئلة وادعُ أصدقاءك!",
            reply_markup=build_back_menu()
        )
        return
    text = f"🏅 إنجازاتك ({len(rows)}/{len(ACHIEVEMENTS)}):\n\n"
    for ach_id, _ in rows:
        text += f"• {ACHIEVEMENTS.get(ach_id, ach_id)}\n"
    await update.message.reply_text(text, reply_markup=build_back_menu())


async def invite_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_user(user.id, user.first_name)
    bot_username = await get_bot_username(context)
    link = f"https://t.me/{bot_username}?start={user.id}"
    points, invites, _, _ = get_stats(user.id)
    await update.message.reply_text(
        f"🔗 رابط دعوتك:\n{link}\n\n"
        f"👥 عدد المدعوين: {invites}\n"
        f"⭐ نقاطك: {points}\n\n"
        "كل صديق جديد يبدأ عبر رابطك = +5 نقاط لك.",
        reply_markup=build_back_menu()
    )


async def share_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_user(user.id, user.first_name)
    share_text, bot_link, share_url = await build_share_payload(user, context)
    await update.message.reply_text(
        f"{share_text}\n\n🔗 {bot_link}",
        reply_markup=build_back_menu([
            [InlineKeyboardButton("📤 مشاركة في تيليغرام", url=share_url)],
        ])
    )


async def points_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_user(user.id, user.first_name)
    await update.message.reply_text(build_points_text(user.id),
                                    reply_markup=build_back_menu())


async def top_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = build_top_text()
    if not text:
        await update.message.reply_text("ما في متصدرين بعد 🏁",
                                        reply_markup=build_back_menu())
        return
    await update.message.reply_text(text, reply_markup=build_back_menu())


async def admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text("⛔ هذا الأمر للمشرفين فقط")
        return
    s = admin_stats()
    await update.message.reply_text(
        f"📊 إحصائيات البوت:\n\n"
        f"👥 المستخدمون: {s['total_users']}\n"
        f"⭐ مجموع النقاط: {s['total_points']}\n"
        f"🔗 مجموع الدعوات: {s['total_invites']}\n"
        f"✅ إجابات صحيحة: {s['total_correct']}\n"
        f"🏅 إنجازات محققة: {s['total_achievements']}\n"
        f"📋 مهام مكتملة اليوم: {s['missions_today']}\n"
        f"🔥 نشطين اليوم: {s['active_today']}"
    )


async def backup_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text("⛔ هذا الأمر للمشرفين فقط")
        return

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_path = f"bot_backup_{ts}.db"

    try:
        conn = _connect()
        # حماية من حقن المسارات في VACUUM INTO
        safe_path = re.sub(r"[^A-Za-z0-9_.\-/]", "", backup_path).replace("'", "''")
        conn.execute(f"VACUUM INTO '{safe_path}'")
        conn.close()

        await update.message.reply_document(
            document=InputFile(backup_path, filename=f"bot_backup_{ts}.db"),
            caption=f"📦 نسخة احتياطية {ts}\n✅ نسخة كاملة ومتسقة"
        )
    except Exception as e:
        logging.error(f"Backup failed: {e}", exc_info=True)
        await update.message.reply_text(f"❌ فشل النسخ الاحتياطي: {e}")
    finally:
        try:
            if os.path.exists(backup_path):
                os.remove(backup_path)
        except OSError:
            pass


async def restore_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text("⛔ هذا الأمر للمشرفين فقط")
        return
    if not update.message.reply_to_message or not update.message.reply_to_message.document:
        await update.message.reply_text("↩️ اعمل Reply على ملف bot.db مع كتابة /restore")
        return
    doc = update.message.reply_to_message.document
    if not doc.file_name or not doc.file_name.endswith(".db"):
        await update.message.reply_text("⚠️ الملف لازم يكون من نوع .db")
        return

    async with _restore_lock:
        tmp_path = f"{DB_PATH}.tmp"
        bak_path = f"{DB_PATH}.bak"
        try:
            file = await context.bot.get_file(doc.file_id)
            await file.download_to_drive(tmp_path)

            test_conn = sqlite3.connect(tmp_path)
            try:
                integrity = test_conn.execute("PRAGMA integrity_check").fetchone()
                if not integrity or integrity[0] != "ok":
                    raise Exception(f"DB corrupted: {integrity}")
                test_conn.execute(
                    "SELECT points, invites, correct_answers, daily_streak, "
                    "last_wheel_spin FROM users LIMIT 1"
                )
                test_conn.execute("SELECT 1 FROM achievements LIMIT 1")
                test_conn.execute("SELECT 1 FROM daily_missions LIMIT 1")
            finally:
                test_conn.close()

            if os.path.exists(DB_PATH):
                shutil.copy(DB_PATH, bak_path)

            for suffix in ["-wal", "-shm"]:
                p = DB_PATH + suffix
                if os.path.exists(p):
                    try:
                        os.remove(p)
                    except OSError as e:
                        logging.warning(f"Couldn't remove {p}: {e}")

            os.replace(tmp_path, DB_PATH)
            init_db()

            _answered_quizzes.clear()
            _quiz_sessions.clear()
            _last_start.clear()
            _last_quiz.clear()

            await update.message.reply_text(
                "✅ تم استرجاع قاعدة البيانات بنجاح.\n"
                "⚠️ يُنصح بإعادة تشغيل البوت لضمان عمل كل شيء بشكل صحيح."
            )
        except Exception as e:
            logging.error(f"Restore failed: {e}", exc_info=True)
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
            if os.path.exists(bak_path) and not os.path.exists(DB_PATH):
                try:
                    shutil.copy(bak_path, DB_PATH)
                    init_db()
                    logging.info("Restored from backup after failed restore")
                except Exception:
                    pass
            await update.message.reply_text(
                "❌ فشل الاسترجاع. تأكد أن الملف نسخة صحيحة من bot.db"
            )


# ==================== Callback Handler ====================
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query or not query.data:
        return

    _gc_caches()
    data = query.data
    user = query.from_user

    # ---------- إجابات الاختبار ----------
    if data.startswith("q|"):
        if not query.message:
            await query.answer("⚠️ لا يمكن معالجة هذا الآن", show_alert=True)
            return

        chat_id = query.message.chat_id
        msg_id = query.message.message_id

        if _is_quiz_answered(chat_id, msg_id):
            await query.answer("✅ انتهى هذا السؤال!", show_alert=False)
            return

        session = _quiz_sessions.get((chat_id, msg_id))
        if not session:
            await query.answer("⚠️ انتهت صلاحية السؤال. اطلب سؤال جديد.",
                               show_alert=True)
            return

        try:
            _, q_idx_str, choice_str = data.split("|")
            q_idx, chosen = int(q_idx_str), int(choice_str)
        except (ValueError, IndexError):
            await query.answer("⚠️ بيانات غير صالحة", show_alert=True)
            return

        if q_idx != session["q_idx"]:
            await query.answer("⚠️ سؤال غير صالح", show_alert=True)
            return

        is_correct = (chosen == session["correct"])

        if is_correct:
            try:
                result = quiz_correct_atomic(user.id)
            except Exception as e:
                logging.error(f"Quiz award failed: {e}", exc_info=True)
                await query.answer("⚠️ صار خطأ. جرّب مرة ثانية.", show_alert=True)
                return

            _mark_quiz_answered(chat_id, msg_id)
            _quiz_sessions.pop((chat_id, msg_id), None)

            try:
                await query.edit_message_reply_markup(reply_markup=None)
            except Exception:
                pass

            try:
                await query.answer("✅ صح!")
            except Exception:
                pass

            msg_text = build_award_message("✅ صح! +3 نقاط", result)
            next_kb = build_back_menu([
                [InlineKeyboardButton("🧠 سؤال جديد", callback_data="quiz")]
            ])
            try:
                await query.message.reply_text(msg_text, reply_markup=next_kb)
            except Exception as e:
                logging.warning(f"Couldn't send quiz result: {e}")

        else:
            session["attempts"] = session.get("attempts", 0) + 1

            if session["attempts"] >= QUIZ_ATTEMPTS_ALLOWED:
                _mark_quiz_answered(chat_id, msg_id)
                _quiz_sessions.pop((chat_id, msg_id), None)

                try:
                    await query.edit_message_reply_markup(reply_markup=None)
                except Exception:
                    pass

                try:
                    await query.answer("❌ خلصت محاولاتك!", show_alert=True)
                except Exception:
                    pass

                q = QUIZ[session["q_idx"]]
                correct_text = q["options"][q["answer"]]
                next_kb = build_back_menu([
                    [InlineKeyboardButton("🧠 سؤال جديد", callback_data="quiz")]
                ])
                try:
                    await query.message.reply_text(
                        f"💡 الجواب الصح: {correct_text}\n\nجرّب سؤال جديد 👇",
                        reply_markup=next_kb
                    )
                except Exception:
                    pass
            else:
                remaining = QUIZ_ATTEMPTS_ALLOWED - session["attempts"]
                try:
                    await query.answer(
                        f"❌ خطأ! باقي {remaining} محاولة",
                        show_alert=True
                    )
                except Exception:
                    pass
        return

    # ---------- باقي الأزرار ----------
    try:
        await query.answer()
    except Exception:
        pass

    if data == "menu":
        ensure_user(user.id, user.first_name)
        points, _, _, _ = get_stats(user.id)
        _, lvl_name = get_level(points)
        await query.message.reply_text(
            f"🏠 القائمة الرئيسية\n\n"
            f"⭐ نقاطك: {points}\n"
            f"🎯 مستواك: {lvl_name}\n\n"
            "اختر من القائمة:",
            reply_markup=build_main_menu()
        )

    elif data == "new":
        ensure_user(user.id, user.first_name)
        try:
            result = award_with_mission_atomic(user.id, 0, "view_video")
        except Exception as e:
            logging.error(f"view_video failed: {e}", exc_info=True)
            result = None
        text = f"🎬 آخر فيديو:\n{LATEST_VIDEO_URL}\n\n📢 {CHANNEL_URL}"
        if result:
            extra = build_award_message("", result).strip()
            if extra:
                text += f"\n\n{extra}"
        await query.message.reply_text(text, reply_markup=build_back_menu())

    elif data == "quiz":
        await _handle_quiz(user, query.message.reply_text)

    elif data == "daily":
        await _handle_daily(user, query.message.reply_text)

    elif data == "wheel":
        await _handle_wheel(user, query.message.reply_text)

    elif data == "missions":
        ensure_user(user.id, user.first_name)
        await query.message.reply_text(build_missions_text(user.id),
                                       reply_markup=build_back_menu())

    elif data == "achievements":
        ensure_user(user.id, user.first_name)
        rows = get_achievements(user.id)
        if not rows:
            await query.message.reply_text("🏅 ما عندك إنجازات بعد!",
                                           reply_markup=build_back_menu())
            return
        text = f"🏅 إنجازاتك ({len(rows)}/{len(ACHIEVEMENTS)}):\n\n"
        for ach_id, _ in rows:
            text += f"• {ACHIEVEMENTS.get(ach_id, ach_id)}\n"
        await query.message.reply_text(text, reply_markup=build_back_menu())

    elif data == "invite":
        ensure_user(user.id, user.first_name)
        bot_username = await get_bot_username(context)
        link = f"https://t.me/{bot_username}?start={user.id}"
        points, invites, _, _ = get_stats(user.id)
        await query.message.reply_text(
            f"🔗 رابط دعوتك:\n{link}\n\n"
            f"👥 المدعوون: {invites}\n⭐ نقاطك: {points}",
            reply_markup=build_back_menu()
        )

    elif data == "share":
        ensure_user(user.id, user.first_name)
        share_text, bot_link, share_url = await build_share_payload(user, context)
        await query.message.reply_text(
            f"{share_text}\n\n🔗 {bot_link}",
            reply_markup=build_back_menu([
                [InlineKeyboardButton("📤 مشاركة في تيليغرام", url=share_url)],
            ])
        )

    elif data == "points":
        ensure_user(user.id, user.first_name)
        await query.message.reply_text(build_points_text(user.id),
                                       reply_markup=build_back_menu())

    elif data == "top":
        text = build_top_text()
        if not text:
            await query.message.reply_text("ما في متصدرين بعد 🏁",
                                           reply_markup=build_back_menu())
            return
        await query.message.reply_text(text, reply_markup=build_back_menu())


# ==================== Error Handler ====================
async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    logging.error(f"Error: {context.error}", exc_info=context.error)

    if not ADMIN_IDS:
        return

    now = time.time()
    err_type = type(context.error).__name__

    if now - _last_error_notify.get(err_type, 0) < ERROR_NOTIFY_COOLDOWN:
        return
    _last_error_notify[err_type] = now

    bot_me = _bot_username or "البوت"
    msg = f"⚠️ خطأ في البوت @{bot_me}:\n{err_type}: {str(context.error)[:300]}"
    for admin in ADMIN_IDS:
        try:
            await context.bot.send_message(admin, msg)
        except Exception:
            pass


# ==================== Main ====================
def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()

    PRIVATE = filters.ChatType.PRIVATE

    app.add_handler(CommandHandler("start", start, filters=PRIVATE))
    app.add_handler(CommandHandler("help", help_cmd, filters=PRIVATE))
    app.add_handler(CommandHandler("new", new_video, filters=PRIVATE))
    app.add_handler(CommandHandler("quiz", quiz_cmd, filters=PRIVATE))
    app.add_handler(CommandHandler("daily", daily_cmd, filters=PRIVATE))
    app.add_handler(CommandHandler("wheel", wheel_cmd, filters=PRIVATE))
    app.add_handler(CommandHandler("missions", missions_cmd, filters=PRIVATE))
    app.add_handler(CommandHandler("achievements", achievements_cmd, filters=PRIVATE))
    app.add_handler(CommandHandler("invite", invite_cmd, filters=PRIVATE))
    app.add_handler(CommandHandler("share", share_cmd, filters=PRIVATE))
    app.add_handler(CommandHandler("points", points_cmd, filters=PRIVATE))
    app.add_handler(CommandHandler("top", top_cmd, filters=PRIVATE))
    app.add_handler(CommandHandler("admin", admin_cmd, filters=PRIVATE))
    app.add_handler(CommandHandler("backup", backup_cmd, filters=PRIVATE))
    app.add_handler(CommandHandler("restore", restore_cmd, filters=PRIVATE))
    app.add_handler(CallbackQueryHandler(
        button_handler,
        pattern=VALID_CALLBACK_PATTERN,
        filters=PRIVATE
    ))
    app.add_error_handler(error_handler)

    print("🤖 البوت يعمل...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
