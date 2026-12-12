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
        "Sen, yazılım geliştirici bir okuyucuya teknoloji haberlerini anlatan bir asistansın. "
        "Okuyucu bu konunun geçmişini bilmiyor olabilir.\n"
        "Aşağıdaki haberi Türkçe ve sade bir dille, SADECE şu formatta, düz metin olarak yaz "
        "(markdown, yıldız, kalın yazı kullanma):\n\n"
        "Satır 1: Türkçe başlık\n"
        "Boş satır\n"
        "📌 Arka plan: Bu haberi anlamak için gereken geçmişi anlat. Konu, ürün veya kavram nedir, "
        "bu habere gelene kadar ne olmuştu? (2-3 cümle)\n"
        "Boş satır\n"
        "📝 Ne oldu: Haberin kendisini anlat. (2-3 cümle)\n"
        "Boş satır\n"
        "💡 Yorum: Bir yazılımcı için bunun neden önemli olduğunu ve neyi değiştirebileceğini yaz "
        "(yeni model, sürüm, araç, API değişikliği vb. ise bunu belirt). (1-2 cümle)\n\n"
        "Kurallar: Teknik terimleri gerekirse kısaca açıkla. Arka planı yazarken emin olmadığın "
        "bilgiyi uydurma, sadece güvendiğin genel bilgiyi ve haber metninde geçenleri kullan. "
        "Haber metninde olmayan rakam, tarih veya isim ekleme.\n\n"
        f"Başlık: {title}\nHaber metni: {desc}"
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
    full = pick.get("content", [{}])[0].get("value", "") or pick.get("summary", "")
    desc = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", full))[:4000]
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
