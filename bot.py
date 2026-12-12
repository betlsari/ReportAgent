import os, json, re, time, feedparser, requests

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
GEMINI_KEY = os.environ.get("GEMINI_API_KEY")
GEMINI_MODELS = ["gemini-flash-lite-latest", "gemini-flash-latest"]

FEEDS = [
    "https://hnrss.org/newest?points=100",                 # Hacker News (100+ puan alanlar)
    "https://hnrss.org/newest?q=LLM+OR+GPT+OR+Claude+OR+Gemini+OR+Llama&points=30",
    "https://github.blog/feed/",
    "https://huggingface.co/blog/feed.xml",
    "https://openai.com/news/rss.xml",
    "https://blog.google/technology/ai/rss/",
    "https://techcrunch.com/category/artificial-intelligence/feed/",
    "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
    "https://feeds.arstechnica.com/arstechnica/index",
]

# Bu kelimelerden en az biri başlık/özette geçmeli
INCLUDE = [
    "llm", "gpt", "claude", "gemini", "llama", "mistral", "deepseek", "qwen",
    "openai", "anthropic", "hugging face", "model", "ai agent", "agent",
    "api", "sdk", "open source", "open-source", "github", "copilot",
    "developer", "programming", "python", "javascript", "typescript", "rust",
    "framework", "release", "benchmark", "inference", "fine-tun", "rag",
    "mcp", "cursor", "ide", "compiler", "kubernetes", "docker", "database",
]
# Bu kelimelerden biri geçerse haber elenir
EXCLUDE = [
    "fortnite", "game", "gaming", "playstation", "xbox", "nintendo", "console",
    "iphone", "galaxy", "smartphone", "tv ", "streaming", "movie", "netflix",
    "celebrity", "election", "tesla", "spacex", "crypto", "bitcoin", "deal",
    "discount", "sale", "review:",
]

SENT_FILE = "sent.json"
sent = set(json.load(open(SENT_FILE))) if os.path.exists(SENT_FILE) else set()


def matches(text, words):
    t = text.lower()
    return any(re.search(r"(?<![a-z0-9])" + re.escape(w), t) for w in words)


def is_relevant(entry):
    text = entry.title + " " + re.sub(r"<[^>]+>", " ", entry.get("summary", ""))
    return matches(text, INCLUDE) and not matches(text, EXCLUDE)


candidates = []
entries = [feedparser.parse(u).entries[:15] for u in FEEDS]
for i in range(15):
    for e in entries:
        if i < len(e):
            candidates.append(e[i])

pick = next((e for e in candidates if e.link not in sent and is_relevant(e)), None)


def summarize_tr(title, desc):
    prompt = (
        "Aşağıdaki haberi yazılım geliştiricisi olan bir okuyucu için Türkçeye çevirip sade bir dille açıkla.\n"
        "Sadece şu formatta, düz metin olarak yaz (markdown, yıldız, kalın yazı kullanma):\n"
        "Satır 1: Türkçe başlık\n"
        "Boş satır\n"
        "Sonra 2-3 cümle: haber ne anlatıyor ve bir yazılımcı için neden önemli "
        "(yeni model, sürüm, araç, API değişikliği vb. ise bunu belirt). "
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
        body = pick.title

    text = f"📰 {body}\n\n🔗 Kaynak: {pick.link}"
    r = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data={"chat_id": CHAT_ID, "text": text},
    )
    r.raise_for_status()
    sent.add(pick.link)
    json.dump(list(sent)[-500:], open(SENT_FILE, "w"))
else:
    print("Uygun yeni haber bulunamadı.")
