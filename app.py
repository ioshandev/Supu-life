"""Supu Life bot: habits, quit streaks, urge SOS, to-do, body, mind, strikes."""
import os, io, json, html, asyncio, hashlib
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
os.environ.setdefault("BOT_TOKEN", TOKEN or "1:x")
import coach_lib as coach  # Coach Supu engine: countdown picture and AI
import cards
app = FastAPI()
# key: (label, step)  — add a line here to add a tracker: button, history and chart come with it
TRACK = {"pu": ("💪 Push-ups", 10), "sq": ("🦵 Squats", 10), "pl": ("🧘 Plank (s)", 30), "pull": ("🏋️ Pull-ups", 5), "situp": ("🔥 Sit-ups", 10),
         "run": ("🏃 Run km", 1), "walk": ("🚶 Walk min", 10), "read": ("📖 Pages", 5), "screen": ("📱 Screen hours", 1)}
EXERCISE = ("pu", "sq", "pl", "pull", "situp", "run", "walk")
QUOTES = ["කැමැත්ත එනකම් ඉන්න එපා. පොඩියට පටන් ගන්න.", "ඊයේ වැටුණා නම් අද නැගිටින එක තමයි වැඩේ.", "එක හොඳ පැයක් මුළු දවසම හරවනවා.", "Phone එක ඈතින්, අරමුණ ළඟින්."]
now = lambda: datetime.now(ZoneInfo("Asia/Colombo")); today = lambda: now().date(); ds = lambda d=None: str(d or today()); esc = html.escape

async def db(method="GET", **kw):
    h = {"apikey": KEY, "Authorization": f"Bearer {KEY}", "Prefer": "resolution=merge-duplicates"}
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.request(method, f"{SB}/rest/v1/app_data", headers=h, **kw); r.raise_for_status()
        return r.json() if method == "GET" else None

hid = lambda h: (h["id"], h["t"]) if isinstance(h, dict) else (h[0], h[1])

async def load():
    """One habit list for everything: the website's `habits` and `hlog`. The rest of the life data is under `_life`."""
    all_ = {x["k"]: x["v"] for x in await db(params={"tg_id": f"eq.{UID}", "select": "k,v"})}
    L = all_.get("_life") or {}
    for k, v in (("quit", {}), ("todo", []), ("days", {}), ("strikes", {}), ("topics", {}), ("msg", {})): L.setdefault(k, v)
    web = [hid(h) for h in (all_["habits"] if "habits" in all_ else coach.HAB_DEF)]
    names = dict(web)
    log_ = {d: [names[i] for i in ids if i in names] for d, ids in (all_.get("hlog") or {}).items()}
    habits = [t for _, t in web]
    for t in L.pop("habits", []):  # habits kept separately by the first version move over once
        if t not in habits: habits.append(t)
    for d, got in L.pop("log", {}).items(): log_[d] = list(dict.fromkeys(log_.get(d, []) + got))
    L["habits"], L["log"] = habits, log_
    L["_was"] = (web, {d: list(v) for d, v in (all_.get("hlog") or {}).items()}, all_)
    return L, all_

async def save(L):
    web, old_log, all_ = L["_was"]
    ids = {t: i for i, t in web}
    for t in L["habits"]:
        if t not in ids: ids[t] = "L" + hashlib.md5(t.encode()).hexdigest()[:10]
    habits = [{"id": ids[t], "t": t} for t in L["habits"]]
    known = {i for i, _ in web}
    hlog = {}
    for d in set(old_log) | set(L["log"]):  # ticks of habits we do not know are left as they were
        hlog[d] = [i for i in old_log.get(d, []) if i not in known] + [ids[t] for t in L["log"].get(d, []) if t in L["habits"]]
    stamp = datetime.utcnow().isoformat() + "Z"
    rows = [{"tg_id": UID, "k": "_life", "v": {k: v for k, v in L.items() if k not in ("habits", "log", "_was")}, "updated_at": stamp}]
    if [(h["id"], h["t"]) for h in habits] != web or "habits" not in all_: rows.append({"tg_id": UID, "k": "habits", "v": habits, "updated_at": stamp}); all_["habits"] = habits
    if hlog != old_log: rows.append({"tg_id": UID, "k": "hlog", "v": hlog, "updated_at": stamp}); all_["hlog"] = hlog
    await db("POST", json=rows)
    L["_was"] = ([(h["id"], h["t"]) for h in habits], {d: list(v) for d, v in hlog.items()}, all_)

async def tg(method, files=None, **kw):
    async with httpx.AsyncClient(timeout=30) as c:
        if files: r = await c.post(f"https://api.telegram.org/bot{TOKEN}/{method}", data={k: v if isinstance(v, str) else json.dumps(v) for k, v in kw.items()}, files=files)
        else: r = await c.post(f"https://api.telegram.org/bot{TOKEN}/{method}", json=kw)
    j = r.json()
    if not j.get("ok"): raise RuntimeError(j.get("description", "telegram error"))
    return j["result"]

B = lambda t, d: {"text": t, "callback_data": d[:60]}
KB = {"keyboard": [["⏳ Countdown", "🏠 අද", "✅ Habits"], ["🔥 Strikes HQ", "🌊 Urge SOS", "⚙️ Settings"]], "resize_keyboard": True}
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
    ex = [sum(1 for e in EXERCISE if L["days"].get(ds(d), {}).get(e)) for d in days]
    v = L["days"].get(ds(), {}); total = "\n".join(f"{TRACK[e][0]} ➜ <b>{v[e]:g}</b>" for e in EXERCISE if v.get(e))
    if any(ex): await board(L, LIFE, "🏋️ Exercise", head("EXERCISE") + (total or "අද තාම නෑ"), chart("Exercise", ex, 10))
    coach_log = all_.get("hlog") or {}; ids = {(h["id"] if isinstance(h, dict) else h[0]): (h["t"] if isinstance(h, dict) else h[1]) for h in all_.get("habits") or []}
    names = {n: {d for d, hs in L["log"].items() if n in hs} for n in L["habits"]}
    for d, hs in coach_log.items():  # ticks made on the website count too
        for i in hs:
            if i in ids: names.setdefault(ids[i], set()).add(d)
    live = sum(len(x["days"]) < x["len"] for x in L["strikes"].values())
    for name, got in names.items():
        cur, best = cards.streaks(got, t); hit = sum(ds(d) in got for d in days)
        week = " ".join(("✅ " if ds(t - timedelta(t.weekday() - i)) in got else "☐ ") + w for i, w in enumerate(("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")))
        cap = (f"⚡ <b>HABIT TRACKER</b>\n\nHABIT: <b>{esc(name)}</b>\n📅 START: {min(got) if got else ds()}\n🔥 STREAK: {cur} Days  ·  🏆 {best}\n\n📊 <b>PROGRESS</b>\n"
               f"• Completed: {hit}\n• Missed: {t.day - hit}\n• Rate: {round(hit * 100 / t.day)}%\n{bar(hit * 100 / t.day)}\n\n📆 <b>DAILY CHECK-IN</b>\n{week}\n\n<i>CONSISTENCY OVER PERFECTION.</i>\nOMEGAVX | LIFE OS")
        sig = f"{sorted(got)}{study(all_, t)}{live}"
        if L.setdefault("sig", {}).get(name) != sig:
            await board(L, LIFE, f"✅ {name}"[:60], cap, cards.life_card(name, got, t, study(all_, t), live)); L["sig"][name] = sig
    ticked = [n for n, got in names.items() if ds() in got]
    await board(L, LIFE, "📅 Daily Check-in", head(f"DAILY CHECK-IN · {ds()}") + "\n".join(f"{'✅' if n in ticked else '⬜'} {esc(n)}" for n in names) + f"\n\n🎯 {len(ticked)}/{len(names)}   📚 {study(all_, t):.1f}h")
    for name, x in L["strikes"].items():
        sig = f"{x['days']}{x.get('resets')}{ds()}"
        if L.setdefault("sig", {}).get("s:" + name) != sig:
            cur, best = cards.streaks(set(x["days"]), t)
            await board(L, STRIKE, f"⚡ {name}", head(esc(name)) + f"⏱ Duration ➜ {x['len']} days\n✅ Day {len(x['days'])}\n🔥 Streak {cur} · 🏆 {best}\n📚 {study(all_, t):.1f}h · habits {len(ticked)}\n{bar(min(len(x['days']) * 100 / x['len'], 100))}", cards.strike_card(name, x, t)); L["sig"]["s:" + name] = sig
    await save(L)

# ---------- screens
def screen(L, all_, what):
    k = ds()
    if what == "h": return head("අද HABITS") + ("Button එක ඔබලා tick කරන්න" if L["habits"] else "➕ /habit නම"), [[B(("✅ " if h in L["log"].get(k, []) else "⬜ ") + h, f"h:{i}")] for i, h in enumerate(L["habits"])]
    if what == "t": return head("TO-DO") + "➕ /todo වැඩේ", [[B(("✅ " if x["ok"] else "⬜ ") + x["t"], f"t:{i}")] for i, x in enumerate(L["todo"]) if not x["ok"] or x["d"] == k]
    d = L["days"].get(k, {}); shown = [(n, v) for n, v in TRACK.items() if n not in L.get("hide", [])]
    if what == "x": return head("TRACKERS") + "ඕන නැති ඒවා ඔබලා හංගන්න", [[B(("🚫 " if n in L.get("hide", []) else "✅ ") + v[0], f"x:{n}")] for n, v in TRACK.items()]
    if what == "b": return head("BODY") + f"💪 {d.get('pu', 0)}  🦵 {d.get('sq', 0)}  🧘 {d.get('pl', 0)}s  💧 {d.get('water', 0)}", [[B(f"{v[0]} +{v[1]}  ({d.get(n, 0):g})", f"a:{n}:{v[1]}") for n, v in shown[i:i + 2]] for i in range(0, len(shown), 2)] + [[B("⚙️ Trackers හංගන්න / පෙන්නන්න", "v:x")]]
    return head("MIND") + f"Mood: {d.get('mood', '—')}\n📓 {esc(d.get('journal', '/journal අද දවස ගැන'))}", [[B(e, f"m:{i}") for i, e in enumerate(("😞", "😕", "😐", "🙂", "🔥"), 1)]]

def report(L, all_):
    wk = [today() - timedelta(i) for i in range(6, -1, -1)]; sc = [score(L, all_, d) for d in wk]
    xp = sum(len(v) for v in L["log"].values()) * 10 + sum(len(s["days"]) for s in L["strikes"].values()) * 25
    return head("WEEKLY REPORT") + "<pre>" + "\n".join(f"{d:%a %d} {bar(s)} {s:3}" for d, s in zip(wk, sc)) + f"</pre>\n⭐ Average <b>{sum(sc) // 7}</b>\n📚 පාඩම් {sum(study(all_, d) for d in wk):.1f}h\n🎮 Level {xp // 500 + 1} · {xp} XP"

def badges(L):
    best = max([streak(L, h) for h in L["habits"]] + [0]); clean = max([(today() - date.fromisoformat(q["start"])).days for q in L["quit"].values()] + [0])
    total = lambda k: sum(d.get(k, 0) for d in L["days"].values())
    wins = sum(len(v["days"]) >= v["len"] for v in L["strikes"].values())
    rows = [(f"🔥 Habit streak {n}", best >= n) for n in (3, 7, 21, 30, 90)] + [(f"🛡 Clean {n} දවස්", clean >= n) for n in (1, 3, 7, 30, 90)]
    rows += [(f"💪 Push-ups {n}", total("pu") >= n) for n in (100, 500, 1000)] + [(f"📖 Pages {n}", total("read") >= n) for n in (50, 300)] + [("⚡ Strike එකක් ඉවරයි", wins >= 1)]
    return head("BADGES") + "\n".join(f"{'🏅' if ok else '🔒'} {n}" for n, ok in rows)

def past(L, all_):
    wk = lambda o: [today() - timedelta(o + i) for i in range(7)]
    f = lambda days: (sum(score(L, all_, d) for d in days) / 7, sum(study(all_, d) for d in days), sum(L["days"].get(ds(d), {}).get("pu", 0) for d in days))
    out = head("පරණ මම  vs  අද මම")
    for name, o in (("මේ සතිය", 0), ("ගිය සතිය", 7), ("මාසෙකට කලින්", 28)):
        a, b, c = f(wk(o)); out += f"<b>{name}</b>\n⭐ {a:.0f}/100 · 📚 {b:.1f}h · 💪 {c:g}\n{bar(a)}\n\n"
    return out

async def picture(chat, all_):
    try:
        img, _, _ = coach.banner(all_)
        await tg("sendPhoto", files={"photo": ("c.jpg", img.getvalue())}, chat_id=str(chat), caption=coach.home_caption(all_)[:1024], parse_mode="HTML", reply_markup={"inline_keyboard": [[B("🏠 අද", "g:home"), B("✅ Habits", "g:habits")], [B("🔥 Strikes HQ", "q:home"), B("📊 Report", "g:report")], [B("🌊 Urge SOS", "g:urge"), B("🔄 Refresh", "g:count")]]})
    except Exception as e:
        print("banner", e); await say(chat, countdown(all_))

AGENT = """You are Supu Life, a warm, direct discipline coach for a Sri Lankan A/L repeat student. Reply in simple Sinhala.
Return ONLY JSON: {"actions":[...],"reply":"short helpful answer"}. Actions: {"a":"habit","name":"<one of HABITS>"} {"a":"track","key":"<one of KEYS>","value":number}
{"a":"todo","text":"..."} {"a":"mood","value":1-5}. Record only what was clearly said. Never shame a slip.
If there is any sign of self-harm, do not coach: urge them to call 1926 now and tell someone near them."""

async def ai(chat, L, all_, text):
    if not coach.ai_on(): return await say(chat, "⚠️ GEMINI_API_KEY දාන්න")
    ctx = f"HABITS {L['habits']}\nKEYS {list(TRACK)}\nSCORE {score(L, all_, today())}\nSTRIKES {[(n, len(v['days']), v['len']) for n, v in L['strikes'].items()]}\nMESSAGE {text}"
    raw = await coach.llm(AGENT, [{"role": "user", "content": ctx}], None, 900)
    try: j = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
    except Exception: return await say(chat, esc(raw)[:3000])
    k = ds(); day = L["days"].setdefault(k, {}); saved = []
    for x in j.get("actions", [])[:15]:
        try:
            if x["a"] == "habit" and x["name"] in L["habits"]: L["log"][k] = list(dict.fromkeys(L["log"].get(k, []) + [x["name"]])); saved.append("✅ " + x["name"])
            elif x["a"] == "track" and x["key"] in TRACK and 0 < float(x["value"]) <= 100000: day[x["key"]] = day.get(x["key"], 0) + float(x["value"]); saved.append(f"{TRACK[x['key']][0]} +{float(x['value']):g}")
            elif x["a"] == "todo": L["todo"].append({"t": str(x["text"])[:50], "d": k, "ok": False}); saved.append("📝 " + str(x["text"])[:50])
            elif x["a"] in ("mood",) and 0 < float(x["value"]) <= (24 if x["a"] == "sleep" else 5): day[x["a"]] = float(x["value"]); saved.append(f"{x['a']} {x['value']}")
        except Exception: continue
    await save(L)
    await say(chat, head("SUPU COACH") + esc(str(j.get("reply", "")))[:2500] + ("\n\n💾 " + esc(" · ".join(saved)) if saved else ""))
    if saved: await sync(L, all_)

HQ = [("🎯 Challenge Center", "center"), ("🔥 Active Strikes", "active"), ("📅 Daily Check-in", "checkin"), ("📊 Analytics", "stats"), ("🏆 Milestones", "miles"),
      ("🔄 Reset History", "resets"), ("🧾 Strike Records", "records"), ("🧠 Discipline Notes", "notes"), ("⚔️ New Missions", "missions"), ("🏅 Hall of Fame", "fame")]
MISSIONS = ["Study 8h", "Exercise", "No Phone Night", "Detox", "Wake Early"]

def hq(L, all_, what):
    S_ = L["strikes"]; row = lambda n, v: f"⚡ <b>{esc(n)}</b>  Day {len(v['days'])}/{v['len']}\n{bar(min(len(v['days']) * 100 / v['len'], 100))}"
    join = lambda rows, empty: "\n\n".join(rows) or empty
    kb = [[B(a, "q:" + x) for a, x in HQ[i:i + 2]] for i in range(0, len(HQ), 2)] + [[B("☑️ Strike Check-in", "q:ask")]]
    if what == "center": return head("CHALLENGE CENTER") + "Mission එකක් තෝරන්න", [[B(f"{m} · {n}d", f"n:{i}:{n}") for n in (21, 31, 90)] for i, m in enumerate(MISSIONS)]
    if what == "active": t = join([row(n, v) for n, v in S_.items() if len(v["days"]) < v["len"]], "Active strikes නෑ")
    elif what == "checkin": return screen(L, all_, "h")
    elif what == "stats": t = f"⚡ Strikes {len(S_)}\n✅ Strike days {sum(len(v['days']) for v in S_.values())}\n🔄 Resets {sum(len(v.get('resets', [])) for v in S_.values())}"
    elif what == "miles": t = join([f"<b>{esc(n)}</b>\n" + "  ".join(("🏆" if len(v["days"]) >= m else "🔒") + str(m) for m in (7, 14, 21, 31)) for n, v in S_.items()], "—")
    elif what == "resets": return head("RESET HISTORY") + join([f"{esc(n)}: {', '.join(v['resets'])}" for n, v in S_.items() if v.get("resets")], "Reset නෑ"), [[B("🔄 " + n[:25], f"r:{i}")] for i, n in enumerate(S_)]
    elif what == "records": t = join([row(n, v) for n, v in S_.items()], "—")
    elif what == "notes": t = join([f"{x['d']} · {esc(x['t'])}" for x in L.get("mistakes", [])[-10:]], "📕 වැරැද්දක් button එකෙන් ලියන්න")
    elif what == "missions": return hq(L, all_, "center")
    elif what == "fame": t = join([f"🏅 {esc(n)} · best {cards.streaks(set(v['days']), today())[1]} days" for n, v in S_.items()], "—")
    else: return head("STRIKES HQ") + "DISCIPLINE • CHALLENGES • CONSISTENCY", kb
    return head(dict((x, a) for a, x in HQ)[what]) + t, [[B("⬅️ Strikes HQ", "q:home")]]

def home(L, all_):
    s = score(L, all_, today()); k = ds()
    strikes = "".join(f"\n⚡ {esc(n)}  Day {len(v['days'])}/{v['len']}" for n, v in L["strikes"].items() if len(v["days"]) < v["len"])
    return head(f"SUPU LIFE · {k}") + f"🎯 Score <b>{s}/100</b>\n{bar(s)}\n\n📚 {study(all_, today()):.1f}h\n✅ {len(set(L['log'].get(k, [])) & set(L['habits']))}/{len(L['habits'])} habits{strikes}"

def countdown(all_):
    left = (date.fromisoformat(str(all_.get("exam") or "2027-08-02")) - today()).days
    return head("COUNTDOWN 🍀") + f"⏳ A/L එකට\n\n<b>දවස් {left}</b>\nසති {left // 7} · මාස {left // 30}\n\n💪 එක දවසක් ඇති. අද ඒක."

# ---------- strike check-in (a day counts only after a tap)
sid = lambda n: hashlib.md5(n.encode()).hexdigest()[:8]
async def ask_checkin(L, chat=None):
    k = ds(); rows = []
    for n, v in L["strikes"].items():
        if len(v["days"]) >= v["len"] or k in v["days"]: continue
        v["asked"] = k
        rows.append([B(f"✅ {n[:25]}", f"c:{sid(n)}:1:{k}"), B("❌ කළේ නෑ", f"c:{sid(n)}:0:{k}")])
    if not rows: return False
    kw = {"chat_id": chat or STRIKE or UID, "text": head(f"STRIKE CHECK-IN · {k}") + "අද මේවා කළාද? එකින් එක ඔබන්න.", "parse_mode": "HTML", "reply_markup": {"inline_keyboard": rows}}
    if kw["chat_id"] == STRIKE: kw["message_thread_id"] = await topic(L, STRIKE, "📅 Check-in")
    await save(L); await tg("sendMessage", **kw); return True

async def red_alert(L, name, day):
    im = Image.new("RGB", (1000, 560), (200, 16, 32)); dr = ImageDraw.Draw(im); f = lambda s: ImageFont.truetype(os.path.join(HERE, "bold.ttf"), s)
    for y, s, t in ((180, 110, "STRIKE MISSED"), (340, 60, name[:24]), (450, 40, day)): dr.text((500, y), t, font=f(s), fill="white", anchor="mm")
    b = io.BytesIO(); im.save(b, "JPEG")
    kw = {"chat_id": str(STRIKE or UID), "caption": f"🔴🔴🔴 <b>{esc(name)}</b> · {day}\nඅද Strike එක කළේ නෑ. හෙට ආයෙ අල්ලමු.", "parse_mode": "HTML"}
    if STRIKE: kw["message_thread_id"] = str(await topic(L, STRIKE, f"⚡ {name}"))
    await tg("sendPhoto", files={"photo": ("r.jpg", b.getvalue())}, **kw)

async def on_check(L, all_, q):
    _, h, yes, day = q["data"].split(":")
    name = next((n for n in L["strikes"] if sid(n) == h), None)
    if not name: return
    v = L["strikes"][name]; missed = v.setdefault("missed", []); was = day in missed
    if yes == "1":
        if day not in v["days"]: v["days"].append(day)
        if was: missed.remove(day)
    else:
        if day in v["days"]: v["days"].remove(day)
        if not was: missed.append(day); await red_alert(L, name, day)
    await save(L)
    kw = {"chat_id": q["message"]["chat"]["id"], "text": f"{'✅' if yes == '1' else '🔴'} {name} · {day}"}
    if q["message"].get("is_topic_message"): kw["message_thread_id"] = q["message"]["message_thread_id"]
    await tg("sendMessage", **kw); await sync(L, all_)

# ---------- input
async def on_message(m):
    chat = m["chat"]["id"]
    if m["chat"]["type"] != "private" or m["from"]["id"] not in OWNERS: return
    text = (m.get("text") or m.get("caption") or "").strip(); w = text.split(maxsplit=1); cmd = w[0].lower() if w else ""; arg = w[1].strip() if len(w) > 1 else ""
    if m.get("message_id"):
        try: await tg("setMessageReaction", chat_id=chat, message_id=m["message_id"], reaction=[{"type": "emoji", "emoji": "🔥" if m.get("photo") else "👍"}])
        except Exception as e: print(e)
    L, all_ = await load(); k = ds()
    if m.get("photo"):
        live = {n: v for n, v in L["strikes"].items() if len(v["days"]) < v["len"]}
        names = [n for n in live if n.lower() in text.lower()]
        if not live: return await say(chat, "මුලින් ➕ Strike ඔබන්න")
        if not names:  # no strike named: keep the photo, mark nothing, ask
            if COME:
                mt = all_.get("_topic_" + k[:7]) or await topic(L, COME, "📸 " + k[:7])
                await tg("sendPhoto", chat_id=COME, message_thread_id=mt, photo=m["photo"][-1]["file_id"], caption=esc(text) or k)
            await save(L)
            if not await ask_checkin(L, chat): await say(chat, "✅ අද Strikes ඔක්කොම mark කරලා")
            return
        for name in names:
            v = live[name]
            if k not in v["days"]: v["days"].append(k)
            cap = head(f"⚡ {esc(name)} · DAY {len(v['days'])}/{v['len']}") + f"📅 {today():%d %b %Y}\n{bar(len(v['days']) / v['len'] * 100)}\n📝 {esc(text) or '—'}\n\n" + ("🏆 STRIKE එක ඉවරයි! සුපිරි!" if len(v["days"]) >= v["len"] else "🔥 දිගටම!")
            pid = m["photo"][-1]["file_id"]
            if STRIKE: await tg("sendPhoto", chat_id=STRIKE, message_thread_id=await topic(L, STRIKE, f"⚡ {name}"), photo=pid, caption=cap, parse_mode="HTML")
            if COME:
                mt = all_.get("_topic_" + k[:7]) or await topic(L, COME, "📸 " + k[:7])
                try: await tg("sendPhoto", chat_id=COME, message_thread_id=mt, photo=pid, caption=cap, parse_mode="HTML")
                except Exception as e: await say(chat, f"⚠️ Comeback: {e}")
        await save(L); return await say(chat, "✅ " + " · ".join(f"{n} Day {len(live[n]['days'])}" for n in names))
    asks = {"➕ Strike": ("/strike", "Strike එකේ නමයි දවස් ගාණයි. උදා: Study 30"), "➕ Habit": ("/habit", "Habit එකේ නම"),
            "➕ Bad habit": ("/quit", "නවත්තන්න ඕන දේ"), "➕ To-do": ("/todo", "කරන්න ඕන වැඩේ"), "📕 වැරැද්දක්": ("/mistake", "මොකද වුණේ? ඊළඟ පාර මොකද කරන්නේ?")}
    if text in asks:
        L["ask"] = asks[text][0]; await save(L); return await say(chat, "✍️ " + asks[text][1])
    if L.get("ask") and text and not text.startswith("/") and text not in sum(KB["keyboard"], []):
        cmd, arg = L["ask"], text
    L.pop("ask", None)
    if text == "📜 History":
        rows = [(x["d"], "📕 " + x["t"]) for x in L.get("mistakes", [])] + [(d, "↩️ Slip · " + n) for n, q in L["quit"].items() for d in q["slips"]]
        await save(L); return await say(chat, head("HISTORY") + ("\n\n".join(f"<b>{d}</b>\n{esc(t)}" for d, t in sorted(rows)[-15:]) or "තාම මොකුත් නෑ"))
    if text == "⚙️ Settings":
        menu = ["➕ Strike", "➕ Habit", "➕ Bad habit", "➕ To-do", "📝 To-do", "📕 වැරැද්දක්", "📜 History", "💪 Body", "🧠 Mind", "🏅 Badges", "⏪ පරණ මම", "💡 Why", "📊 Report"]
        return await say(chat, head("SETTINGS"), {"inline_keyboard": [[B(x, "k:" + x) for x in menu[i:i + 2]] for i in range(0, len(menu), 2)] + [[B("📂 10 habits එකතු කරන්න", "g:ten")]]})
    if text == "🔥 Strikes HQ":
        t, kb = hq(L, all_, "home"); return await say(chat, t, {"inline_keyboard": kb})
    views = {"✅ Habits": "h", "📝 To-do": "t", "💪 Body": "b", "🧠 Mind": "m"}
    if text in views: t, kb = screen(L, all_, views[text]); return await say(chat, t, {"inline_keyboard": kb})
    if cmd == "/habit" and arg: L["habits"] = list(dict.fromkeys(L["habits"] + [arg[:40]]))
    elif cmd == "/mistake" and arg: L.setdefault("mistakes", []).append({"d": k, "t": arg[:500]})
    elif cmd == "/todo" and arg: L["todo"] = L["todo"][-60:] + [{"t": arg[:50], "d": k, "ok": False}]
    elif cmd == "/quit" and arg: L["quit"].setdefault(arg[:30], {"start": k, "best": 0, "slips": []})
    elif cmd == "/remove" and arg: L["habits"] = [h for h in L["habits"] if h != arg]; L["quit"].pop(arg, None); L["strikes"].pop(arg, None)
    elif cmd == "/strike" and len(arg.rsplit(" ", 1)) == 2 and arg.rsplit(" ", 1)[1].isdigit():
        n, days = arg.rsplit(" ", 1); L["strikes"].setdefault(n[:30], {"len": min(int(days), 365), "days": []})
        if STRIKE: await topic(L, STRIKE, f"⚡ {n[:30]}")
    elif cmd == "/journal" and arg: L["days"].setdefault(k, {})["journal"] = arg[:1000]  # private: never posted to a group
    elif text == "🌊 Urge SOS" or cmd == "/urge":
        L.setdefault("urges", []).append({"d": k, "h": now().hour}); await save(L)
        return await say(chat, head("URGE SOS") + (f"💡 <i>{esc(L['why'])}</i>\n\n" if L.get("why") else "") + "මේක රැල්ලක්. පහු වෙනවා.\n\n1️⃣ Phone එක තියලා කාමරෙන් එළියට\n2️⃣ මූණ හෝදලා වතුර බොන්න\n3️⃣ විනාඩි 10ක් ඇවිදින්න", {"inline_keyboard": [[B("💪 ජයගත්තා", "u:1"), B("↩️ Slip", "u:0")]]})
    elif text == "⚡ Strikes": return await say(chat, head("STRIKES") + ("\n".join(f"⚡ {esc(n)}  Day {len(v['days'])}/{v['len']}\n{bar(len(v['days']) / v['len'] * 100)}" for n, v in L["strikes"].items()) or "➕ /strike නම 30"))
    elif text == "📊 Report": return await say(chat, report(L, all_))
    elif text == "⏳ Countdown" or cmd == "/start": return await picture(chat, all_)
    elif text == "🏅 Badges": return await say(chat, badges(L))
    elif text == "⏪ පරණ මම": return await say(chat, past(L, all_))
    elif cmd == "/why" and arg: L["why"] = arg[:600]
    elif text == "💡 Why": return await say(chat, head("ඇයි මම මේක කරන්නේ") + esc(L.get("why") or "/why ඔයාගේ හේතුව ලියන්න"))
    elif text == "🏠 අද": return await say(chat, home(L, all_))
    elif cmd == "/setup":
        for n in ("🧭 Guide", "✅ Habits", "🚫 Bad Habits", "📊 Score", "💪 Push-ups", "🦵 Squats", "🧘 Plank (s)", "💧 Water", "🧠 Mood"): 
            if LIFE: await topic(L, LIFE, n)
    elif text and not text.startswith("/"): return await ai(chat, L, all_, text)
    else:
        return await say(chat, head("SUPU LIFE") + "💬 නිකන්ම කියන්න: අද push-ups 30ක් කළා\n/why හේතුව\n/setup · /habit නම · /quit නම\n/todo වැඩේ · /strike නම 30\n/journal … · /remove නම\n📸 Photo = strike day")
    await save(L); await sync(L, all_); await say(chat, "✅ හරි")

async def on_tap(q):
    if q["from"]["id"] not in OWNERS: return
    await tg("answerCallbackQuery", callback_query_id=q["id"]); chat = q["message"]["chat"]["id"]
    kind, _, val = q["data"].partition(":")
    words = {"home": "🏠 අද", "habits": "✅ Habits", "report": "📊 Report", "urge": "🌊 Urge SOS", "count": "⏳ Countdown"}
    if kind == "k" or (kind == "g" and val in words):
        return await on_message({"chat": {"id": chat, "type": "private"}, "from": q["from"], "text": val if kind == "k" else words[val]})
    L, all_ = await load()
    if kind == "c": return await on_check(L, all_, q)
    if q["data"] == "q:ask":
        if not await ask_checkin(L, chat): await say(chat, "✅ Check-in කරන්න strike නෑ")
        return
    if kind in ("q", "n", "r") or q["data"] == "g:ten":
        if kind == "n":
            i, n = val.split(":"); name = f"{MISSIONS[int(i)]} {n}"; L["strikes"].setdefault(name, {"len": int(n), "days": []}); val = "active"
        if kind == "r" and int(val) < len(L["strikes"]):
            v = list(L["strikes"].values())[int(val)]; v.setdefault("resets", []).append(ds()); v["days"] = []; val = "resets"
        if kind == "g":
            L["habits"] = list(dict.fromkeys(L["habits"] + cards.PRESETS)); val = "checkin"
        t, kb = hq(L, all_, val); await save(L); await say(chat, t, {"inline_keyboard": kb}); return await sync(L, all_)
    k = ds(); a = q["data"].split(":"); view = None
    day = L["days"].setdefault(k, {})
    if a[0] == "h" and int(a[1]) < len(L["habits"]):
        name = L["habits"][int(a[1])]; done = L["log"].setdefault(k, []); done.remove(name) if name in done else done.append(name); view = "h"
    elif a[0] == "t" and int(a[1]) < len(L["todo"]): x = L["todo"][int(a[1])]; x["ok"] = not x["ok"]; x["d"] = k; view = "t"
    elif a[0] == "a": day[a[1]] = day.get(a[1], 0) + int(a[2]); view = "b"
    elif a[0] == "v": view = "x"
    elif a[0] == "x":
        hide = L.setdefault("hide", []); hide.remove(a[1]) if a[1] in hide else hide.append(a[1]); view = "x"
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
    if t == "sync": await sync(L, all_); return {"ok": True}
    if t == "am":
        y = ds(today() - timedelta(1))
        for n, v in L["strikes"].items():  # asked yesterday and never confirmed
            if v.get("asked") == y and y not in v["days"] and y not in v.setdefault("missed", []):
                v["missed"].append(y); await red_alert(L, n, y)
        await save(L)
        await picture(UID, all_); await say(UID, "💬 " + QUOTES[today().toordinal() % len(QUOTES)]); txt, kb = screen(L, all_, "h"); await say(UID, "🌅 " + txt, {"inline_keyboard": kb})
    else:
        await say(UID, home(L, all_) + "\n\n🌙 /journal එකක් ලියන්න")
        if COME:
            await board(L, COME, f"🌙 {ds()}", home(L, all_))
        await sync(L, all_)
        await ask_checkin(L)
    return {"ok": True}
