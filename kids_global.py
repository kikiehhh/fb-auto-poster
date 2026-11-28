"""Global-reach helpers for Kids Family: YouTube localizations (es, pt, hi, ar, id for the
English video) and caption (SRT) building. Pure functions, no network."""
from __future__ import annotations

LOCALES = ["es", "pt", "hi", "ar", "id"]

L10N = {
    "es": {
        "head": "Canciones Infantiles y Rimas para Niños",
        "brush": "Canción de Cepillarse los Dientes", "bed": "Canción para Dormir", "learn": "Canciones para Niños Pequeños",
        "intro": "¡Canciones infantiles y rimas de Kids Family! ¡Canta con Loki el oso, Naila la conejita y Syssi el pollito!",
        "songs": "Canciones:",
        "orig": "Todas las canciones, letras y música de este canal son obras originales de Kids Family. "
                "La voz y la música se crean con herramientas de computadora/IA y no usan canciones de otras personas.",
        "kids": "Este video está hecho para niños.",
        "tags": ["#CancionesInfantiles", "#RimasInfantiles", "#KidsFamily"],
    },
    "pt": {
        "head": "Músicas Infantis e Cantigas para Crianças",
        "brush": "Música de Escovar os Dentes", "bed": "Música de Dormir", "learn": "Músicas para Bebês e Crianças",
        "intro": "Músicas infantis e cantigas da Kids Family! Cante junto com Loki o urso, Naila a coelhinha e Syssi o pintinho!",
        "songs": "Músicas:",
        "orig": "Todas as músicas, letras e melodias deste canal são obras originais da Kids Family. "
                "A voz e a música são feitas com ferramentas de computador/IA e não usam músicas de outras pessoas.",
        "kids": "Este vídeo é feito para crianças.",
        "tags": ["#MusicasInfantis", "#Cantigas", "#KidsFamily"],
    },
    "hi": {
        "head": "बच्चों के गाने और नर्सरी राइम्स",
        "brush": "दाँत ब्रश करने का गाना", "bed": "सोने का गाना", "learn": "छोटे बच्चों के गाने",
        "intro": "Kids Family के बच्चों के गाने और नर्सरी राइम्स! भालू लोकी, खरगोश नायला और चूज़े सिस्सी के साथ गाइए!",
        "songs": "गाने:",
        "orig": "इस चैनल के सभी गाने, बोल और संगीत Kids Family की मौलिक रचनाएँ हैं। "
                "गायन की आवाज़ और संगीत कंप्यूटर/AI टूल से बनाए गए हैं और किसी और के गानों का इस्तेमाल नहीं किया गया है।",
        "kids": "यह वीडियो बच्चों के लिए बनाया गया है।",
        "tags": ["#बच्चोंकेगाने", "#NurseryRhymes", "#KidsFamily"],
    },
    "ar": {
        "head": "أغاني أطفال وأناشيد للأطفال",
        "brush": "أغنية تنظيف الأسنان", "bed": "أغنية وقت النوم", "learn": "أغاني للأطفال الصغار",
        "intro": "أغاني أطفال وأناشيد من Kids Family! غنّوا مع الدب لوكي والأرنبة نايلا والكتكوت سيسي!",
        "songs": "الأغاني:",
        "orig": "جميع الأغاني والكلمات والموسيقى في هذه القناة أعمال أصلية من Kids Family. "
                "الصوت والموسيقى مصنوعان بأدوات الكمبيوتر/الذكاء الاصطناعي ولا تستخدم أغاني الآخرين.",
        "kids": "هذا الفيديو مصنوع للأطفال.",
        "tags": ["#أغاني_أطفال", "#أناشيد_أطفال", "#KidsFamily"],
    },
    "id": {
        "head": "Lagu Anak & Nursery Rhymes",
        "brush": "Lagu Sikat Gigi Anak", "bed": "Lagu Tidur Bayi", "learn": "Lagu Balita",
        "intro": "Lagu anak dan nursery rhymes dari Kids Family. Nyanyi bareng Loki si beruang, Naila si kelinci, dan Syssi si anak ayam!",
        "songs": "Daftar lagu:",
        "orig": "Semua lagu, lirik, dan musik di channel ini adalah karya original Kids Family. "
                "Suara menyanyi dan musik dibuat dengan bantuan komputer/AI, dan tidak memakai lagu orang lain.",
        "kids": "Video ini dibuat untuk anak-anak.",
        "tags": ["#LaguAnak", "#NurseryRhymes", "#KidsFamily"],
    },
}


def localizations_long(songs: list[dict], timeline: list[tuple[str, str]], hooks: set[str], credit: str) -> dict:
    """Localized title/description for the English long video.

    songs: song dicts (titles stay in English, they are the real names of the songs).
    timeline: [(mm:ss, song title)]; hooks: subset of {"brush", "bed", "learn"} that apply.
    """
    out = {}
    for loc in LOCALES:
        t = L10N[loc]
        mids = [t[h] for h in ("brush", "bed", "learn") if h in hooks]
        named = [s["title"] for s in songs if s["title"] not in mids][:2]
        comps = (mids + named)[:3]
        title = ""
        while True:
            mid = ", ".join(comps)
            title = f"{t['head']} | {mid} | Kids Family" if mid else f"{t['head']} | Kids Family"
            if len(title) <= 100 or not comps:
                break
            comps = comps[:-1]
        title = title[:100]
        lines = [t["intro"], "", t["songs"]] + [f"{ts} {name}" for ts, name in timeline]
        lines += ["", t["orig"], credit, "", t["kids"], "", " ".join(t["tags"])]
        out[loc] = {"title": title, "description": "\n".join(lines)[:4900]}
    return out


def _ts(x: float) -> str:
    x = max(0.0, x)
    ms = int(round(x * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def srt_from_segments(segments: list[dict], total: float) -> str:
    """SRT from the sung lyric lines (segment offset + per-line t0/t1)."""
    cues = []
    for seg in segments:
        if seg.get("type") != "song":
            continue
        for ln in seg["plan"].get("lines", []):
            txt = (ln.get("text") or "").strip()
            if not txt:
                continue
            a = seg["t0"] + ln["t0"]
            b = min(seg["t0"] + ln["t1"] + 0.3, total)
            if a >= total or b <= a:
                continue
            cues.append((a, b, txt))
    cues.sort()
    for i in range(len(cues) - 1):          # no overlap
        if cues[i][1] > cues[i + 1][0]:
            cues[i] = (cues[i][0], max(cues[i][0] + 0.2, cues[i + 1][0] - 0.02), cues[i][2])
    return "\n".join(f"{i}\n{_ts(a)} --> {_ts(b)}\n{t}\n" for i, (a, b, t) in enumerate(cues, 1))
