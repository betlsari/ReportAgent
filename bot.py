import os, json, re, time, feedparser, requests, trafilatura

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
GEMINI_KEY = os.environ.get("GEMINI_API_KEY")
GEMINI_MODELS = ["gemini-flash-lite-latest", "gemini-flash-latest"]

FEEDS = [
    "https://hnrss.org/newest?points=100",
    "https://hnrss.org/newest?q=LLM+OR+GPT+OR+Claude+OR+Gemini+OR+Llama&points=30",
    "https://github.blog/feed/",
    "https://huggingface.co/blog/feed.xml",
    "https://openai.com/news/rss.xml",
    "https://blog.google/technology/ai/rss/",
    "https://techcrunch.com/category/artificial-intelligence/feed/",
    "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
    "https://feeds.arstechnica.com/arstechnica/index",
]

INCLUDE = [
    "llm", "gpt", "claude", "gemini", "llama", "mistral", "deepseek", "qwen",
    "openai", "anthropic", "hugging face", "model", "ai agent", "agent",
    "api", "sdk", "open source", "open-source", "github", "copilot",
    "developer", "programming", "python", "javascript", "typescript", "rust",
    "framework", "release", "benchmark", "inference", "fine-tun", "rag",
    "mcp", "cursor", "ide", "compiler", "kubernetes", "docker", "database",
]
EXCLUDE = [
    "fortnite", "game", "gaming", "playstation", "xbox", "nintendo", "console",
    "iphone", "galaxy", "smartphone", "tv ", "streaming", "movie", "netflix",
    "celebrity", "election", "tesla", "spacex", "crypto", "bitcoin", "deal",
    "discount", "sale", "review:",
]

SENT_FILE = "sent.json"
sent = set(json.load(open(SENT_FILE))) if os.path.exists(SENT_FILE) else set()


def clean(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()


def matches(text, words):
    t = text.lower()
    return any(re.search(r"(?<![a-z0-9])" + re.escape(w), t) for w in words)


def is_relevant(entry):
    text = entry.title + " " + clean(entry.get("summary", ""))
    return matches(text, INCLUDE) and not matches(text, EXCLUDE)


def get_article_text(url):
    """Haber sayfasını açıp ana metni çıkarır. Olmazsa boş döner."""
    try:
        r = requests.get(
            url,
            timeout=20,
            headers={"User-Agent": "Mozilla/5.0 (compatible; NewsBot/1.0)"},
        )
        r.raise_for_status()
        text = trafilatura.extract(r.text) or ""
        return re.sub(r"\s+", " ", text)[:6000]
    except Exception as ex:
        print("Makale çekilemedi:", ex)
        return ""


candidates = []
entries = [feedparser.parse(u).entries[:40] for u in FEEDS]
for i in range(40):
    for e in entries:
        if i < len(e):
            candidates.append(e[i])

fresh = [e for e in candidates if e.link not in sent]
relevant = [e for e in fresh if is_relevant(e)]
print(f"Taranan: {len(candidates)}, yeni: {len(fresh)}, uygun: {len(relevant)}")
pick = relevant[0] if relevant else None


def summarize_tr(title, text):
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
        "Kurallar:\n"
        "- Asla okuyucudan bilgi, metin veya link isteme. 'Siteyi açamıyorum' gibi şeyler yazma.\n"
        "- Haber metni verilmemişse veya kısaysa, başlıktan ve güvendiğin genel bilgiden yola çıkarak "
        "yaz. Başlıkta olmayan ayrıntıyı uydurma.\n"
        "- Teknik terimleri gerekirse kısaca açıkla.\n"
        "- Haber metninde olmayan rakam, tarih veya isim ekleme.\n\n"
        f"Başlık: {title}\nHaber metni: {text or '(metin alınamadı, sadece başlık var)'}"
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
    article = get_article_text(pick.link)
    rss_text = clean(pick.get("content", [{}])[0].get("value", "") or pick.get("summary", ""))
    # HN gibi kaynaklarda RSS metni sadece link içerir, bu yüzden makale metni öncelikli
    text = article if len(article) > 300 else rss_text[:4000]
    limited = len(text) < 300

    try:
        body = summarize_tr(pick.title, text)
        if limited:
            body += "\n\n(Not: Haberin tam metnine ulaşılamadı, özet ağırlıklı olarak başlığa dayanıyor.)"
    except Exception as ex:
        print("Gemini hatası:", ex)
        body = pick.title

    msg = f"📰 {body}\n\n🔗 Kaynak: {pick.link}"
    r = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data={"chat_id": CHAT_ID, "text": msg},
    )
    r.raise_for_status()
    sent.add(pick.link)
    json.dump(list(sent)[-500:], open(SENT_FILE, "w"))
else:
    print("Uygun yeni haber bulunamadı.")
