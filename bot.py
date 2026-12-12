import os, json, re, time, feedparser, requests

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
GEMINI_KEY = os.environ.get("GEMINI_API_KEY")
GEMINI_MODELS = ["gemini-flash-lite-latest", "gemini-flash-latest"]

FEEDS = [
    "https://hnrss.org/frontpage",
    "https://techcrunch.com/feed/",
    "https://www.theverge.com/rss/index.xml",
    "https://feeds.arstechnica.com/arstechnica/index",
    "https://github.blog/feed/",
]
SENT_FILE = "sent.json"

sent = set(json.load(open(SENT_FILE))) if os.path.exists(SENT_FILE) else set()

candidates = []
entries = [feedparser.parse(u).entries[:10] for u in FEEDS]
for i in range(10):
    for e in entries:
        if i < len(e):
            candidates.append(e[i])

pick = next((e for e in candidates if e.link not in sent), None)


def summarize_tr(title, desc):
    prompt = (
        "Aşağıdaki teknoloji haberini Türkçeye çevirip sade bir dille açıkla.\n"
        "Sadece şu formatta, düz metin olarak yaz (markdown, yıldız, kalın yazı kullanma):\n"
        "Satır 1: Türkçe başlık\n"
        "Boş satır\n"
        "Sonra 2-3 cümle: haber ne anlatıyor ve neden önemli. "
        "Teknik terimleri gerekirse kısaca açıkla.\n\n"
        f"Başlık: {title}\nÖzet: {desc}"
    )
    last_error = None
    for model in GEMINI_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for attempt in range(2):
            try:
                r = requests.post(
                    url,
                    headers={"x-goog-api-key": GEMINI_KEY, "Content-Type": "application/json"},
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                    timeout=90,
                )
                r.raise_for_status()
                return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            except Exception as ex:
                last_error = ex
                print(f"{model} deneme {attempt + 1} başarısız: {ex}")
                time.sleep(5)
    raise last_error


if pick:
    desc = re.sub(r"<[^>]+>", " ", pick.get("summary", ""))[:1500]
    try:
        body = summarize_tr(pick.title, desc)
    except Exception as ex:
        print("Gemini hatası:", ex)
        body = pick.title   # özet alınamazsa en azından İngilizce başlık gider

    text = f"📰 {body}\n\n🔗 Kaynak: {pick.link}"
    r = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data={"chat_id": CHAT_ID, "text": text},
    )
    r.raise_for_status()
    sent.add(pick.link)
    json.dump(list(sent)[-500:], open(SENT_FILE, "w"))
