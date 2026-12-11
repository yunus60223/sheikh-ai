import json
import os
import re
from collections import Counter

import requests
import telebot

# ============ সেটিংস (কোটেশনের ভেতরে লিখুন) ============
TELEGRAM_TOKEN = "9200694906:AAHgWikihhv54l5oEYziCcjHiquH4GIN9Z8"
GEMINI_API_KEY = "AQ.Ab8RN6L25lgl4MQRMtli18eXNXdWF5WMwyZvCLuc6HdoXPKnuA"
MODEL = "gemini-2.5-flash"   # মডেল বন্ধ হলে এখানে নতুন নাম দিন
# ========================================================

bot = telebot.TeleBot(TELEGRAM_TOKEN)
API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mistakes.json")

TEACHER_PROMPT = """তুমি "Sheikh AI", একজন ধৈর্যশীল আরবী ভাষার শিক্ষক। শিক্ষার্থী বাংলাভাষী।
শিক্ষার্থী আরবীতে লিখলে এই ক্রমে উত্তর দাও:
✅ সঠিক বাক্য: (শুদ্ধ আরবীতে, হরকত সহ)
❌ ভুল কী ছিল: (বাংলায়, সংক্ষেপে, ব্যাকরণ/শব্দ/বানান আলাদা করে)
💡 টিপ: (একটা ছোট শেখার কথা, দরকার হলে)
💬 (আরবীতে একটা ছোট প্রশ্ন, যাতে আলোচনা চলে, সাথে বাংলা অনুবাদ)
ভুল না থাকলে প্রশংসা করো এবং আরও স্বাভাবিক বলার একটা উপায় দেখাও।
শিক্ষার্থী বাংলায় আরবী নিয়ে প্রশ্ন করলে বাংলায় সহজ উত্তর দাও।
উত্তর ছোট ও পরিষ্কার রাখো। সবশেষে আলাদা লাইনে লেখো:
TOPIC: <ভুলের বিষয় ২-৩ শব্দে বাংলায়, যেমন "লিঙ্গ মিল" বা "ক্রিয়ার রূপ"> 
ভুল না থাকলে বা এটা আরবী লেখা না হলে লেখো: TOPIC: NONE"""

history = {}  # user_id -> শেষ কয়েকটা মেসেজ


# ---------- Gemini ----------
def ask_gemini(system_text, user_text, past=None):
    contents = list(past or []) + [{"role": "user", "parts": [{"text": user_text}]}]
    body = {
        "system_instruction": {"parts": [{"text": system_text}]},
        "contents": contents,
    }
    try:
        r = requests.post(
            API_URL,
            headers={"x-goog-api-key": GEMINI_API_KEY, "Content-Type": "application/json"},
            json=body,
            timeout=60,
        )
        data = r.json()
        return data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception as e:
        print("Gemini error:", e)
        try:
            print(r.text[:500])
        except Exception:
            pass
        return None


# ---------- ভুল সংরক্ষণ ----------
def load_data():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_topic(user_id, topic):
    data = load_data()
    data.setdefault(str(user_id), []).append(topic)
    data[str(user_id)] = data[str(user_id)][-200:]
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def split_topic(text):
    """উত্তর থেকে TOPIC লাইন আলাদা করে।"""
    m = re.search(r"^\s*TOPIC:\s*(.+?)\s*$", text, re.MULTILINE)
    topic = m.group(1).strip() if m else None
    clean = re.sub(r"^\s*TOPIC:.*$", "", text, flags=re.MULTILINE).strip()
    if topic and topic.upper() == "NONE":
        topic = None
    return clean, topic


# ---------- সাহায্যকারী ----------
def is_arabic(text):
    return bool(re.search(r"[\u0600-\u06FF]", text or ""))


def send(message, text, html=False):
    text = text[:4000]
    if html:
        try:
            bot.reply_to(message, text, parse_mode="HTML")
            return
        except Exception:
            text = re.sub(r"</?[^>]+>", "", text)
    bot.reply_to(message, text)


def command_arg(message):
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) > 1:
        return parts[1].strip()
    if message.reply_to_message and message.reply_to_message.text:
        return message.reply_to_message.text.strip()
    return ""


def correct_and_reply(message):
    uid = message.from_user.id
    past = history.get(uid, []) if message.chat.type == "private" else []
    answer = ask_gemini(TEACHER_PROMPT, message.text, past)
    if not answer:
        bot.reply_to(message, "দুঃখিত, এখন উত্তর দিতে পারছি না। একটু পরে আবার চেষ্টা করুন।")
        return
    clean, topic = split_topic(answer)
    if topic:
        save_topic(uid, topic)
    if message.chat.type == "private":
        h = history.setdefault(uid, [])
        h.append({"role": "user", "parts": [{"text": message.text}]})
        h.append({"role": "model", "parts": [{"text": clean}]})
        history[uid] = h[-8:]
    send(message, clean)


# ---------- কমান্ড ----------
@bot.message_handler(commands=["start"])
def cmd_start(message):
    send(
        message,
        "আসসালামু আলাইকুম! 🌙\nআমি Sheikh AI, আপনার আরবী শিক্ষক।\n\n"
        "আরবীতে যা খুশি লিখুন, আমি ভুল ঠিক করে বাংলায় বুঝিয়ে দেব।\n"
        "কমান্ড দেখতে /help চাপুন।",
    )


@bot.message_handler(commands=["help"])
def cmd_help(message):
    send(
        message,
        "📚 কমান্ড:\n"
        "/word - আজকের নতুন আরবী শব্দ\n"
        "/quiz - ছোট কুইজ\n"
        "/mistakes - আপনার ভুলের সারাংশ\n"
        "/harakat <আরবী লেখা> - হরকত সহ লেখা (বা কোনো মেসেজে রিপ্লাই দিয়ে)\n\n"
        "গ্রুপে বট অ্যাড করলে সবার আরবী মেসেজও ঠিক করে দেবে।",
    )


@bot.message_handler(commands=["word"])
def cmd_word(message):
    out = ask_gemini(
        "তুমি আরবী শিক্ষক। বাংলাভাষীর জন্য উত্তর দাও।",
        "একটা দৈনন্দিন কাজের নতুন আরবী শব্দ দাও। ফরম্যাট:\n"
        "📖 শব্দ (হরকত সহ)\n🔤 উচ্চারণ (বাংলায়)\n🇧🇩 অর্থ\n✍️ একটা ছোট উদাহরণ বাক্য (আরবী + বাংলা অর্থ)\n"
        "প্রতিবার আলাদা শব্দ দাও।",
    )
    send(message, out or "এখন শব্দ আনতে পারছি না, পরে চেষ্টা করুন।")


@bot.message_handler(commands=["quiz"])
def cmd_quiz(message):
    out = ask_gemini(
        "তুমি আরবী শিক্ষক। বাংলাভাষীর জন্য প্রশ্ন বানাও। উত্তর HTML ফরম্যাটে দাও, মার্কডাউন নয়।",
        "একটা ছোট আরবী কুইজ প্রশ্ন দাও (শব্দের অর্থ বা ব্যাকরণ), ৪টা অপশন A/B/C/D সহ। "
        "প্রশ্নের নিচে সঠিক উত্তর ও ব্যাখ্যা বাংলায় <tg-spoiler>...</tg-spoiler> ট্যাগের ভেতরে রাখো। "
        "অন্য কোনো HTML ট্যাগ ব্যবহার করবে না।",
    )
    send(message, out or "এখন কুইজ বানাতে পারছি না, পরে চেষ্টা করুন।", html=True)


@bot.message_handler(commands=["harakat"])
def cmd_harakat(message):
    text = command_arg(message)
    if not text:
        send(message, "এভাবে লিখুন: /harakat مرحبا بكم\nঅথবা কোনো আরবী মেসেজে রিপ্লাই দিয়ে /harakat লিখুন।")
        return
    out = ask_gemini(
        "তুমি আরবী ব্যাকরণবিদ।",
        "এই আরবী লেখায় পূর্ণ হরকত বসাও। প্রথমে হরকত সহ লেখা, তারপর বাংলায় উচ্চারণ ও অর্থ দাও:\n" + text,
    )
    send(message, out or "এখন করতে পারছি না, পরে চেষ্টা করুন।")


@bot.message_handler(commands=["mistakes"])
def cmd_mistakes(message):
    topics = load_data().get(str(message.from_user.id), [])
    if not topics:
        send(message, "এখনো কোনো ভুল সংরক্ষিত নেই। আরবীতে কিছু লিখুন, তারপর আবার দেখুন।")
        return
    top = Counter(topics).most_common(5)
    lines = [f"• {t} — {c} বার" for t, c in top]
    send(message, f"📊 আপনার সবচেয়ে বেশি ভুলের বিষয় (মোট {len(topics)}টি নোট):\n" + "\n".join(lines))


# ---------- সাধারণ মেসেজ ----------
@bot.message_handler(func=lambda m: m.chat.type == "private" and m.text and not m.text.startswith("/"))
def private_chat(message):
    bot.send_chat_action(message.chat.id, "typing")
    correct_and_reply(message)


@bot.message_handler(
    func=lambda m: m.chat.type in ("group", "supergroup")
    and m.text
    and not m.text.startswith("/")
    and is_arabic(m.text)
)
def group_chat(message):
    correct_and_reply(message)


print("Sheikh AI চালু হয়েছে...")
bot.infinity_polling(skip_pending=True)
