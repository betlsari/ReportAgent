import os, json, feedparser, requests

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]


FEEDS = [
    "https://hnrss.org/frontpage",
    "https://techcrunch.com/feed/",
    "https://www.theverge.com/rss/index.xml",
    "https://feeds.arstechnica.com/arstechnica/index",
    "https://github.blog/feed/",
    "https://webrazzi.com/feed"
    
]
SENT_FILE = "sent.json"

sent = set(json.load(open(SENT_FILE))) if os.path.exists(SENT_FILE) else set()

# Her kaynaktan sırayla birer haber alarak çeşitlilik sağla
candidates = []
entries = [feedparser.parse(u).entries[:10] for u in FEEDS]
for i in range(10):
    for e in entries:
        if i < len(e):
            candidates.append(e[i])

pick = next((e for e in candidates if e.link not in sent), None)

if pick:
    text = f"📰 {pick.title}\n\n{pick.link}"
    r = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data={"chat_id": CHAT_ID, "text": text},
    )
    r.raise_for_status()
    sent.add(pick.link)
    json.dump(list(sent)[-500:], open(SENT_FILE, "w"))
