# Supu Life Bot — handoff (paste this into a new chat with the zip)
Owner writes Sinhala/Singlish. Separate from Coach Supu (repo `supun`); do not break that or the Vidya app.
- `app.py`: whole bot (webhook, crons, groups). `coach_lib.py`: copy of Coach Supu used only for `banner()` and `llm()`.
- Data: Supabase `app_data`, key `_life` under PRIMARY_ID; reads study hours and `_topic_YYYY-MM` from the same row.
- Groups: LIFE_GROUP_ID, STRIKE_GROUP_ID, GROUP_ID (Comeback). Add a tracker = one line in `TRACK`.
- Env: LIFE_BOT_TOKEN WEBHOOK_SECRET CRON_SECRET OWNER_IDS PRIMARY_ID SUPABASE_URL SUPABASE_KEY GEMINI_API_KEY + the 3 group ids.
- Status: tested only with fake Telegram/database. Never tested live.
- Ideas not built: web app, offline, food log, progress photos, habit-per-topic, multiple to-do lists.
- v2: cards.py draws on lifeos.png / strikes.png; Strikes HQ menu; Coach Supu calls /cron?t=sync (env LIFE_BOT_URL, same CRON_SECRET).
