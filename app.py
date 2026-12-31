"""Supu Life bot: habits, quit streaks, urge SOS, to-do, body, mind, strikes."""
import os, io, json, html, asyncio
from datetime import datetime, timedelta, date
from zoneinfo import ZoneInfo
import httpx
from fastapi import FastAPI, Request, HTTPException
from PIL import Image, ImageDraw, ImageFont

E = os.environ.get
TOKEN, SECRET, OWNERS = E("LIFE_BOT_TOKEN", ""), E("WEBHOOK_SECRET", ""), [int(x) for x in E("OWNER_IDS", "0").split(",") if x.strip()]
UID = int(E("PRIMARY_ID") or min(OWNERS)); SB, KEY = E("SUPABASE_URL", "").rstrip("/"), E("SUPABASE_KEY", "")
LIFE, STRIKE, COME = (int(E(n) or 0) for n in ("LIFE_GROUP_ID", "STRIKE_GROUP_ID", "GROUP_ID"))
SK = "ghostAppElite_V3_StandardBlue"; HERE = os.path.dirname(os.path.abspath(__file__))
app = FastAPI()
now = lambda: datetime.now(ZoneInfo("Asia/Colombo")); today = lambda: now().date(); ds = lambda d=None: str(d or today()); esc = html.escape

async def db(method="GET", **kw):
    h = {"apikey": KEY, "Authorization": f"Bearer {KEY}", "Prefer": "resolution=merge-duplicates"}
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.request(method, f"{SB}/rest/v1/app_data", headers=h, **kw); r.raise_for_status()
        return r.json() if method == "GET" else None

async def load():
    """Returns (life data, Coach Supu data). Life data lives under one hidden key."""
    all_ = {x["k"]: x["v"] for x in await db(params={"tg_id": f"eq.{UID}", "select": "k,v"})}
    L = all_.get("_life") or {}
    for k, v in (("habits", []), ("log", {}), ("quit", {}), ("todo", []), ("days", {}), ("strikes", {}), ("topics", {}), ("msg", {})): L.setdefault(k, v)
    return L, all_

async def save(L):
    await db("POST", json=[{"tg_id": UID, "k": "_life", "v": L, "updated_at": datetime.utcnow().isoformat() + "Z"}])

async def tg(method, files=None, **kw):
    async with httpx.AsyncClient(timeout=30) as c:
        if files: r = await c.post(f"https://api.telegram.org/bot{TOKEN}/{method}", data={k: v if isinstance(v, str) else json.dumps(v) for k, v in kw.items()}, files=files)
        else: r = await c.post(f"https://api.telegram.org/bot{TOKEN}/{method}", json=kw)
    j = r.json()
    if not j.get("ok"): raise RuntimeError(j.get("description", "telegram error"))
    return j["result"]

B = lambda t, d: {"text": t, "callback_data": d[:60]}
KB = {"keyboard": [["🏠 අද", "✅ Habits", "📝 To-do"], ["🌊 Urge SOS", "💪 Body", "🧠 Mind"], ["⚡ Strikes", "📊 Report", "⏳ Countdown"]], "resize_keyboard": True}
say = lambda chat, text, kb=None: tg("sendMessage", chat_id=chat, text=text[:4000], parse_mode="HTML", reply_markup=kb or KB)

# ---------- numbers
def study(all_, d):
    day = ((all_.get(SK) or {}).get(f"{d.year}-{d.month - 1}") or {}).get(str(d.day)) or {}
    return sum(float(v or 0) for t in day.values() for v in t.values())

def score(L, all_, d):
    k = ds(d); done = L["log"].get(k, []); todo = [t for t in L["todo"] if t["d"] == k]
    h = len(set(done) & set(L["habits"])) / len(L["habits"]) if L["habits"] else 0
    t = sum(x["ok"] for x in todo) / len(todo) if todo else 0
    slips = sum(k in q["slips"] for q in L["quit"].values())
    return max(0, round(h * 40 + t * 20 + min(study(all_, d) / 12, 1) * 40 - slips * 10))

def streak(L, name):
    d, n = today(), 0
    if name not in L["log"].get(ds(d), []): d -= timedelta(1)
    while name in L["log"].get(ds(d), []): n += 1; d -= timedelta(1)
    return n

bar = lambda p: "▰" * round(p / 10) + "▱" * (10 - round(p / 10))
def head(t): return f"✨ <b>{t}</b> ✨\n━━━━━━━━━━━━━━\n\n"

def chart(title, vals, top):
    im = Image.open(os.path.join(HERE, "marks_bg.jpg")).convert("RGB"); dr = ImageDraw.Draw(im); f = lambda s: ImageFont.truetype(os.path.join(HERE, "bold.ttf"), s)
    ink, pur = (25, 10, 75), (100, 40, 220)
    for x0, x1, t in ((148, 360, "Supu Life"), (543, 755, title), (947, 1180, today().strftime("%Y-%m"))):
        dr.rectangle((x0, 208, x1, 230), fill=im.getpixel((x1, 208))); dr.text((x0, 219), t, font=f(19), fill=ink, anchor="lm")
    dr.rectangle((108, 357, 1212, 365), fill=im.getpixel((600, 420))); dr.rectangle((925, 290, 1222, 318), fill=im.getpixel((880, 303)))
    dr.rectangle((1112, 52, 1205, 126), fill=im.getpixel((1108, 90))); dr.rectangle((45, 334, 101, 701), fill=im.getpixel((40, 520)))
    for i in range(11): dr.text((94, 689 - i * 34.3), f"{top * i / 10:g}", font=f(20), fill=ink, anchor="rm")
    xy = [(118 + i * 36.37, 689 - min(v, top) / top * 343) for i, v in enumerate(vals)]
    if len(xy) > 1: dr.line(xy, fill=pur, width=5)
    for (x, y), v in zip(xy, vals):
        dr.ellipse((x - 7, y - 7, x + 7, y + 7), fill=pur)
        if v: dr.text((x, y - 20), f"{v:g}", font=f(15), fill=ink, anchor="mm")
    b = io.BytesIO(); im.save(b, "JPEG", quality=90); return b.getvalue()

# ---------- topics
async def topic(L, chat, name):
    k = f"{chat}|{name}"
    if k not in L["topics"]: L["topics"][k] = (await tg("createForumTopic", chat_id=chat, name=name))["message_thread_id"]; await save(L)
    return L["topics"][k]

async def board(L, chat, name, text, photo=None):
    """One message per topic, edited in place."""
    if not chat: return
    k = f"{chat}|{name}"; mid = L["msg"].get(k)
    try:
        tid = await topic(L, chat, name)
        if mid and photo: await tg("editMessageMedia", files={"p": ("c.jpg", photo)}, chat_id=str(chat), message_id=str(mid), media={"type": "photo", "media": "attach://p", "caption": text, "parse_mode": "HTML"})
        elif mid: await tg("editMessageText", chat_id=chat, message_id=mid, text=text, parse_mode="HTML")
        elif photo: L["msg"][k] = (await tg("sendPhoto", files={"photo": ("c.jpg", photo)}, chat_id=str(chat), message_thread_id=str(tid), caption=text, parse_mode="HTML"))["message_id"]
        else: L["msg"][k] = (await tg("sendMessage", chat_id=chat, message_thread_id=tid, text=text, parse_mode="HTML"))["message_id"]
    except Exception as e:
        if "not found" in str(e).lower(): L["topics"].pop(k, None); L["msg"].pop(k, None)
        elif "not modified" not in str(e): print("board", name, e)

async def sync(L, all_):
    t = today(); days = [t.replace(day=i) for i in range(1, t.day + 1)]
    hab = head("HABITS") + "\n".join(f"{'✅' if h in L['log'].get(ds(), []) else '⬜'} {esc(h)}   🔥{streak(L, h)}  · මාසේ {sum(h in L['log'].get(ds(d), []) for d in days)}/{t.day}" for h in L["habits"])
    q = head("BAD HABITS") + "\n\n".join(f"🛡 <b>{esc(n)}</b>\n    🔥 {(t - date.fromisoformat(v['start'])).days} දවස් · 🏆 {max(v['best'], (t - date.fromisoformat(v['start'])).days)} · ↩️ {len(v['slips'])}" for n, v in L["quit"].items())
    await board(L, LIFE, "✅ Habits", hab); await board(L, LIFE, "🚫 Bad Habits", q)
    sc = [score(L, all_, d) for d in days]
    await board(L, LIFE, "📊 Score", head("LIFE SCORE") + f"අද ➜ <b>{sc[-1]}/100</b>\n{bar(sc[-1])}", chart("Score", sc, 100))
    for key, title, top in (("pu", "💪 Push-ups", 100), ("sq", "🦵 Squats", 100), ("pl", "🧘 Plank (s)", 300), ("water", "💧 Water", 20), ("sleep", "😴 Sleep", 12), ("mood", "🧠 Mood", 5)):
        v = [L["days"].get(ds(d), {}).get(key, 0) for d in days]
        if any(v): await board(L, LIFE, title, head(title) + f"අද ➜ <b>{v[-1]:g}</b>   🏆 {max(v):g}", chart(title.split(" ", 1)[1], v, max(top, int(max(v)) + 1)))
    await save(L)

# ---------- screens
def screen(L, all_, what):
    k = ds()
    if what == "h": return head("අද HABITS") + ("Button එක ඔබලා tick කරන්න" if L["habits"] else "➕ /habit නම"), [[B(("✅ " if h in L["log"].get(k, []) else "⬜ ") + h, f"h:{i}")] for i, h in enumerate(L["habits"])]
    if what == "t": return head("TO-DO") + "➕ /todo වැඩේ", [[B(("✅ " if x["ok"] else "⬜ ") + x["t"], f"t:{i}")] for i, x in enumerate(L["todo"]) if not x["ok"] or x["d"] == k]
    d = L["days"].get(k, {})
    if what == "b": return head("BODY") + f"💪 {d.get('pu', 0)}  🦵 {d.get('sq', 0)}  🧘 {d.get('pl', 0)}s  💧 {d.get('water', 0)}  😴 {d.get('sleep', 0)}h\n\n/sleep 7", [[B("💪 +10", "a:pu:10"), B("🦵 +10", "a:sq:10")], [B("🧘 +30s", "a:pl:30"), B("💧 +1", "a:water:1")]]
    return head("MIND") + f"Mood: {d.get('mood', '—')}\n📓 {esc(d.get('journal', '/journal අද දවස ගැන'))}", [[B(e, f"m:{i}") for i, e in enumerate(("😞", "😕", "😐", "🙂", "🔥"), 1)]]

def report(L, all_):
    wk = [today() - timedelta(i) for i in range(6, -1, -1)]; sc = [score(L, all_, d) for d in wk]
    xp = sum(len(v) for v in L["log"].values()) * 10 + sum(len(s["days"]) for s in L["strikes"].values()) * 25
    return head("WEEKLY REPORT") + "<pre>" + "\n".join(f"{d:%a %d} {bar(s)} {s:3}" for d, s in zip(wk, sc)) + f"</pre>\n⭐ Average <b>{sum(sc) // 7}</b>\n📚 පාඩම් {sum(study(all_, d) for d in wk):.1f}h\n🎮 Level {xp // 500 + 1} · {xp} XP"

def home(L, all_):
    s = score(L, all_, today()); k = ds()
    strikes = "".join(f"\n⚡ {esc(n)}  Day {len(v['days'])}/{v['len']}" for n, v in L["strikes"].items() if len(v["days"]) < v["len"])
    return head(f"SUPU LIFE · {k}") + f"🎯 Score <b>{s}/100</b>\n{bar(s)}\n\n📚 {study(all_, today()):.1f}h\n✅ {len(set(L['log'].get(k, [])) & set(L['habits']))}/{len(L['habits'])} habits{strikes}"

def countdown(all_):
    left = (date.fromisoformat(str(all_.get("exam") or "2027-08-02")) - today()).days
    return head("COUNTDOWN 🍀") + f"⏳ A/L එකට\n\n<b>දවස් {left}</b>\nසති {left // 7} · මාස {left // 30}\n\n💪 එක දවසක් ඇති. අද ඒක."

# ---------- input
async def on_message(m):
    chat = m["chat"]["id"]
    if m["chat"]["type"] != "private" or m["from"]["id"] not in OWNERS: return
    text = (m.get("text") or m.get("caption") or "").strip(); w = text.split(maxsplit=1); cmd = w[0].lower() if w else ""; arg = w[1].strip() if len(w) > 1 else ""
    L, all_ = await load(); k = ds()
    if m.get("photo"):
        live = {n: v for n, v in L["strikes"].items() if len(v["days"]) < v["len"]}
        name = next((n for n in live if n.lower() in text.lower()), next(iter(live)) if len(live) == 1 else None)
        if not name: return await say(chat, "Strike එකේ නම caption එකට දාන්න: " + ", ".join(live) if live else "මුලින් /strike නම 30")
        v = live[name]
        if k not in v["days"]: v["days"].append(k)
        cap = head(f"⚡ {esc(name)} · DAY {len(v['days'])}/{v['len']}") + f"📅 {today():%d %b %Y}\n{bar(len(v['days']) / v['len'] * 100)}\n📝 {esc(text) or '—'}\n\n" + ("🏆 STRIKE එක ඉවරයි! සුපිරි!" if len(v["days"]) >= v["len"] else "🔥 දිගටම!")
        pid = m["photo"][-1]["file_id"]
        if STRIKE: await tg("sendPhoto", chat_id=STRIKE, message_thread_id=await topic(L, STRIKE, f"⚡ {name}"), photo=pid, caption=cap, parse_mode="HTML")
        if COME:
            mt = all_.get("_topic_" + k[:7]) or await topic(L, COME, "📸 " + k[:7])
            try: await tg("sendPhoto", chat_id=COME, message_thread_id=mt, photo=pid, caption=cap, parse_mode="HTML")
            except Exception as e: await say(chat, f"⚠️ Comeback: {e}")
        await save(L); return await say(chat, f"✅ Day {len(v['days'])}/{v['len']}")
    views = {"✅ Habits": "h", "📝 To-do": "t", "💪 Body": "b", "🧠 Mind": "m"}
    if text in views: t, kb = screen(L, all_, views[text]); return await say(chat, t, {"inline_keyboard": kb})
    if cmd == "/habit" and arg: L["habits"] = list(dict.fromkeys(L["habits"] + [arg[:40]]))
    elif cmd == "/todo" and arg: L["todo"] = L["todo"][-60:] + [{"t": arg[:50], "d": k, "ok": False}]
    elif cmd == "/quit" and arg: L["quit"].setdefault(arg[:30], {"start": k, "best": 0, "slips": []})
    elif cmd == "/remove" and arg: L["habits"] = [h for h in L["habits"] if h != arg]; L["quit"].pop(arg, None); L["strikes"].pop(arg, None)
    elif cmd == "/strike" and len(arg.rsplit(" ", 1)) == 2 and arg.rsplit(" ", 1)[1].isdigit():
        n, days = arg.rsplit(" ", 1); L["strikes"].setdefault(n[:30], {"len": min(int(days), 365), "days": []})
        if STRIKE: await topic(L, STRIKE, f"⚡ {n[:30]}")
    elif cmd == "/sleep" and arg.replace(".", "", 1).isdigit(): L["days"].setdefault(k, {})["sleep"] = min(float(arg), 24)
    elif cmd == "/journal" and arg: L["days"].setdefault(k, {})["journal"] = arg[:1000]  # private: never posted to a group
    elif text == "🌊 Urge SOS" or cmd == "/urge":
        L.setdefault("urges", []).append({"d": k, "h": now().hour}); await save(L)
        return await say(chat, head("URGE SOS") + "මේක රැල්ලක්. පහු වෙනවා.\n\n1️⃣ Phone එක තියලා කාමරෙන් එළියට\n2️⃣ මූණ හෝදලා වතුර බොන්න\n3️⃣ විනාඩි 10ක් ඇවිදින්න", {"inline_keyboard": [[B("💪 ජයගත්තා", "u:1"), B("↩️ Slip", "u:0")]]})
    elif text == "⚡ Strikes": return await say(chat, head("STRIKES") + ("\n".join(f"⚡ {esc(n)}  Day {len(v['days'])}/{v['len']}\n{bar(len(v['days']) / v['len'] * 100)}" for n, v in L["strikes"].items()) or "➕ /strike නම 30"))
    elif text == "📊 Report": return await say(chat, report(L, all_))
    elif text == "⏳ Countdown": return await say(chat, countdown(all_))
    elif text == "🏠 අද": return await say(chat, home(L, all_))
    elif cmd == "/setup":
        for n in ("🧭 Guide", "✅ Habits", "🚫 Bad Habits", "📊 Score", "💪 Push-ups", "🦵 Squats", "🧘 Plank (s)", "💧 Water", "😴 Sleep", "🧠 Mood"): 
            if LIFE: await topic(L, LIFE, n)
    else:
        return await say(chat, head("SUPU LIFE") + "/setup · /habit නම · /quit නම\n/todo වැඩේ · /strike නම 30\n/sleep 7 · /journal … · /remove නම\n📸 Photo = strike day")
    await save(L); await sync(L, all_); await say(chat, "✅ හරි")

async def on_tap(q):
    if q["from"]["id"] not in OWNERS: return
    await tg("answerCallbackQuery", callback_query_id=q["id"]); L, all_ = await load(); k = ds(); a = q["data"].split(":"); view = None
    day = L["days"].setdefault(k, {})
    if a[0] == "h" and int(a[1]) < len(L["habits"]):
        name = L["habits"][int(a[1])]; done = L["log"].setdefault(k, []); done.remove(name) if name in done else done.append(name); view = "h"
    elif a[0] == "t" and int(a[1]) < len(L["todo"]): x = L["todo"][int(a[1])]; x["ok"] = not x["ok"]; x["d"] = k; view = "t"
    elif a[0] == "a": day[a[1]] = day.get(a[1], 0) + int(a[2]); view = "b"
    elif a[0] == "m": day["mood"] = int(a[1]); view = "m"
    elif a[0] == "u":
        if a[1] == "0":
            for v in L["quit"].values():
                v["best"] = max(v["best"], (today() - date.fromisoformat(v["start"])).days); v["start"] = k; v["slips"].append(k)
        await say(q["message"]["chat"]["id"], "💪 සුපිරි! ඒක ලොකු ජයක්." if a[1] == "1" else "💙 කිව්ව එක හොඳයි. කලින් හොඳ දවස් නැති වෙන්නේ නෑ. ආයෙ පටන් ගමු.")
    await save(L)
    if view:
        t, kb = screen(L, all_, view)
        try: await tg("editMessageText", chat_id=q["message"]["chat"]["id"], message_id=q["message"]["message_id"], text=t, parse_mode="HTML", reply_markup={"inline_keyboard": kb})
        except Exception as e: print(e)
    await sync(L, all_)

@app.post("/webhook")
async def webhook(request: Request):
    if not SECRET or request.headers.get("x-telegram-bot-api-secret-token") != SECRET: raise HTTPException(401)
    u = await request.json()
    try:
        if "message" in u: await on_message(u["message"])
        elif "callback_query" in u: await on_tap(u["callback_query"])
    except Exception as e:
        print("error", repr(e)); await say(UID, f"⚠️ {esc(str(e))[:300]}")
    return {"ok": True}

@app.get("/cron")
async def cron(request: Request, t: str = "am"):
    if request.headers.get("authorization") != f"Bearer {E('CRON_SECRET')}": raise HTTPException(401)
    L, all_ = await load()
    if t == "am":
        await say(UID, countdown(all_)); txt, kb = screen(L, all_, "h"); await say(UID, "🌅 " + txt, {"inline_keyboard": kb})
    else:
        await say(UID, home(L, all_) + "\n\n🌙 /journal එකක් ලියන්න")
        if COME:
            await board(L, COME, f"🌙 {ds()}", home(L, all_))
        await sync(L, all_)
    return {"ok": True}
