"""Draws on the owner's Life OS and Strikes pictures."""
import io, os, calendar
from datetime import timedelta
from PIL import Image, ImageDraw, ImageFont
H = os.path.dirname(os.path.abspath(__file__)); P, INK, W = (105, 45, 235), (30, 12, 100), (248, 245, 255)
F = lambda s: ImageFont.truetype(os.path.join(H, "bold.ttf"), s)
PRESETS = ["Exercise", "Meditation", "Study", "Water", "Sleep Early", "No Phone", "No Junk Food", "Read Book", "Focus Mode", "Avoid Bad Habits"]
BOX = [(134, 254), (265, 383), (394, 507), (517, 632), (642, 761), (771, 889), (900, 1042), (1054, 1178), (1189, 1317), (1330, 1481)]

def _put(im, dr, box, text, size, fill=INK, anchor="lm"):
    dr.rectangle(box, fill=im.getpixel((box[2], box[1])))
    x = box[0] if anchor == "lm" else box[2] if anchor == "rm" else (box[0] + box[2]) // 2
    dr.text((x, (box[1] + box[3]) // 2), text, font=F(size), fill=fill, anchor=anchor)

def _out(im):
    b = io.BytesIO(); im.save(b, "JPEG", quality=92); return b.getvalue()

def streaks(days, today):
    d, cur = today if str(today) in days else today - timedelta(1), 0
    while str(d) in days: cur += 1; d -= timedelta(1)
    best = run = 0; prev = None
    for s in sorted(days):
        x = today.fromisoformat(s); run = run + 1 if prev and (x - prev).days == 1 else 1; prev = x; best = max(best, run)
    return cur, best

def life_card(habit, days, today, study_h, strikes):
    im = Image.open(os.path.join(H, "lifeos.png")).convert("RGB"); dr = ImageDraw.Draw(im)
    i = next((n for n, p in enumerate(PRESETS) if p.lower() == habit.lower()), None)
    if i is None:  # a new habit takes the last tile with its own name
        i = 9; dr.rounded_rectangle((1334, 336, 1477, 378), 8, fill=W); dr.text((1405, 357), habit[:16], font=F(15), fill=INK, anchor="mm")
    x0, x1 = BOX[i]; dr.rounded_rectangle((x0 - 4, 279, x1 + 4, 386), 18, outline=P, width=7)
    dr.polygon([(x0 + x1) // 2 - 10, 268, (x0 + x1) // 2 + 10, 268, (x0 + x1) // 2, 280], fill=P)
    first = today.replace(day=1); done = 0
    for n in range(1, calendar.monthrange(today.year, today.month)[1] + 1):
        d = first.replace(day=n)
        if str(d) not in days: continue
        done += 1; x, y = 151 + (n - 1) * 42.1, 418 + d.weekday() * 42.6
        dr.rounded_rectangle((x - 17, y - 17, x + 17, y + 17), 8, fill=P); dr.line([(x - 8, y), (x - 2, y + 7), (x + 9, y - 7)], fill="white", width=4)
    cur, best = streaks(days, today)
    _put(im, dr, (606, 88, 730, 120), today.strftime("%b %Y"), 22)
    for box, text in (((143, 850, 290, 892), str(done)), ((530, 850, 660, 892), f"{study_h:g}h"), ((901, 850, 1050, 892), str(strikes)), ((1262, 850, 1420, 892), f"{best} Days")):
        _put(im, dr, box, text, 38)
    return _out(im)

def strike_card(name, v, today):
    im = Image.open(os.path.join(H, "strikes.png")).convert("RGB"); dr = ImageDraw.Draw(im)
    days = set(v["days"]); first = today.replace(day=1); last = calendar.monthrange(today.year, today.month)[1]
    xs = [142, 286, 428, 573, 715, 857, 997]; rows = [(335, 411), (421, 488), (498, 565), (576, 642), (652, 718), (727, 777)]
    for cell in range(42):
        r, c = divmod(cell, 7); n = cell - first.weekday() + 1; y0, y1 = rows[r]
        on = 1 <= n <= last and str(first.replace(day=n)) in days
        dr.rounded_rectangle((xs[c] - 67, y0, xs[c] + 67, y1), 14, fill=P if on else (240, 235, 255))
        if 1 <= n <= last: dr.text((xs[c], (y0 + y1) // 2), f"{n} ✓" if on else str(n), font=F(24), fill="white" if on else INK, anchor="mm")
    cur, best = streaks(days, today); month = sum(d[:7] == str(today)[:7] for d in days); resets = v.get("resets", [])
    _put(im, dr, (565, 76, 690, 108), today.strftime("%b %Y"), 22)
    _put(im, dr, (183, 100, 452, 126), name[:24], 19, P)
    _put(im, dr, (1190, 268, 1430, 345), f"{len(days)} / {v['len']}", 60, INK, "mm")
    _put(im, dr, (1255, 378, 1420, 406), f"Best: {best} Strikes", 20)
    for y, text in ((546, max(days) if days else "None Yet"), (590, resets[-1] if resets else "None Yet"), (634, f"{max(v['len'] - len(days), 0)} days left")):
        _put(im, dr, (1340, y - 16, 1483, y + 16), text, 19, INK, "rm")
    for x, text in ((145, str(len(days))), (520, str(month)), (889, f"{best} Days"), (1252, str(len(resets)))): _put(im, dr, (x, 880, x + 170, 920), text, 34)
    return _out(im)
