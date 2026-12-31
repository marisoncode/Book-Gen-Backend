"""Dynamic, multi-subject picture-emoji enricher (uses the 3,720 cached local Twemoji SVGs).

Automatically enriches LLM-generated workbook HTML across English, Grammar, EVS,
Science, Social, and Maths headings when the LLM omits Unicode emojis — converting
picture-word lists into cream .wb-tile-grid picture cards, adding icons to concrete
vocab/MCQ/fill-blank/odd-one-out rows, and placing one tasteful icon on card headings.
"""
from __future__ import annotations

import re
from typing import List, Optional, Tuple

_HAS_EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")

# Concrete, kid-safe multi-word phrases & single nouns -> verified cached Twemoji codepoints.
# Strictly avoids abstract/ambiguous words (e.g., "trunk", "habit", "bought", "some", "many").
_PHRASE_EMOJIS: List[Tuple[str, str]] = [
    ("bunch of grapes", "🍇"),
    ("ice cream", "🍦"),
    ("school bus", "🚌"),
    ("teddy bear", "🧸"),
    ("honey bee", "🐝"),
    ("water bottle", "🧴"),
    ("birthday cake", "🎂"),
    ("fire truck", "🚒"),
    ("police car", "🚓"),
    ("paper plane", "✈️"),
    ("hot dog", "🌭"),
    ("french fries", "🍟"),
    ("polar bear", "🐻‍❄️"),
    ("green apple", "🍏"),
    ("red apple", "🍎"),
    ("lady bug", "🐞"),
    ("ladybug", "🐞"),
]

_WORD_EMOJIS: dict[str, str] = {
    # Animals & insects
    "ant": "🐜", "ants": "🐜",
    "bat": "🦇", "bear": "🐻", "bee": "🐝", "bees": "🐝",
    "bird": "🐦", "birds": "🐦", "bug": "🐛", "butterfly": "🦋",
    "camel": "🐫", "cat": "🐱", "cats": "🐱", "chick": "🐥",
    "chicken": "🐔", "cow": "🐄", "cows": "🐄", "crab": "🦀",
    "crocodile": "🐊", "crow": "🐦", "deer": "🦌",
    "dog": "🐶", "dogs": "🐶", "dolphin": "🐬", "duck": "🦆",
    "eagle": "🦅", "elephant": "🐘", "elephants": "🐘",
    "fish": "🐟", "fox": "🦊", "frog": "🐸", "giraffe": "🦒",
    "goat": "🐐", "goats": "🐐", "hen": "🐔", "horse": "🐴",
    "kangaroo": "🦘", "kitten": "🐱", "lamb": "🐑", "lion": "🦁",
    "monkey": "🐵", "mouse": "🐭", "octopus": "🐙", "owl": "🦉",
    "panda": "🐼", "parrot": "🦜", "peacock": "🦚", "penguin": "🐧",
    "pig": "🐷", "puppy": "🐶", "rabbit": "🐇", "rabbits": "🐇",
    "rat": "🐀", "sheep": "🐑", "snail": "SNAIL", "snake": "🐍",
    "spider": "🕷️", "squirrel": "🐿️", "tiger": "🐯", "turtle": "🐢",
    "whale": "🐳", "wolf": "🐺", "zebra": "🦓",
    # Fruits, vegetables & food
    "apple": "🍎", "apples": "🍎", "banana": "🍌", "bananas": "🍌",
    "bread": "🍞", "burger": "🍔", "butter": "🧈", "cake": "🎂",
    "candy": "🍬", "carrot": "🥕", "carrots": "🥕", "cheese": "🧀",
    "cherry": "🍒", "chocolate": "🍫", "coconut": "🥥", "cookie": "🍪",
    "corn": "🌽", "cucumber": "🥒", "cupcake": "🧁", "donut": "🍩",
    "egg": "🥚", "eggs": "🥚", "grape": "🍇", "grapes": "🍇",
    "honey": "🍯", "juice": "🧃", "lemon": "🍋", "mango": "🥭",
    "melon": "🍈", "milk": "🥛", "mushroom": "🍄", "onion": "🧅",
    "orange": "🍊", "oranges": "🍊", "peach": "🍑", "pear": "🍐",
    "pineapple": "🍍", "pizza": "🍕", "potato": "🥔", "rice": "🍚",
    "sandwich": "🥪", "strawberry": "🍓", "sugarcane": "🎋",
    "tomato": "🍅", "watermelon": "🍉",
    # Nature, weather & sky
    "cloud": "☁️", "clouds": "☁️", "earth": "🌍", "fire": "🔥",
    "flower": "🌸", "flowers": "🌸", "forest": "🌲", "garden": "🌻",
    "leaf": "🍃", "leaves": "🍃", "moon": "🌙", "mountain": "⛰️",
    "ocean": "🌊", "plant": "🌱", "plants": "🌱", "rain": "🌧️",
    "rainbow": "🌈", "river": "🏞️", "rock": "🪨", "rose": "🌹",
    "seed": "🌱", "sky": "🌤️", "snow": "❄️", "star": "⭐",
    "stars": "⭐", "sun": "☀️", "sunflower": "🌻", "tree": "🌳",
    "trees": "🌳", "water": "💧", "wind": "💨",
    # Transport & vehicles
    "aeroplane": "✈️", "airplane": "✈️", "ambulance": "🚑",
    "bicycle": "🚲", "bike": "🚲", "boat": "⛵", "bus": "🚌",
    "car": "🚗", "helicopter": "🚁", "jet": "✈️", "plane": "✈️",
    "rocket": "🚀", "ship": "🚢", "taxi": "🚕", "train": "🚂",
    "truck": "🚚", "van": "🚐",
    # School, home & everyday objects
    "bag": "🎒", "ball": "⚽", "balloon": "🎈", "bed": "🛏️",
    "bell": "🔔", "book": "📚", "books": "📚", "box": "📦",
    "brush": "🖌️", "candle": "🕯️", "chair": "🪑", "clock": "⏰",
    "coin": "🪙", "comb": "🪮", "cup": "☕", "door": "🚪",
    "drum": "🥁", "eraser": "🧽", "fan": "🪭", "flag": "🚩",
    "fork": "🍴", "gift": "🎁", "glass": "🥛", "glasses": "👓",
    "glue": "🧴", "guitar": "🎸", "hammer": "🔨", "house": "🏠",
    "igloo": "🏠", "ink": "🖋️", "iron": "🧺", "jar": "🫙",
    "key": "🔑", "kite": "🪁", "lamp": "💡", "lock": "🔒",
    "map": "🗺️", "mirror": "🪞", "mug": "☕", "nest": "🪺",
    "net": "🥅", "notebook": "📓", "pen": "🖊️", "pencil": "✏️",
    "phone": "📱", "pot": "🍯", "present": "🎁", "ring": "💍",
    "ruler": "📏", "scissors": "✂️", "spoon": "🥄", "table": "🪑",
    "tent": "⛺", "umbrella": "☂️", "watch": "⌚", "window": "🪟",
    # Clothes
    "cap": "🧢", "coat": "🧥", "dress": "👗", "hat": "👒",
    "jacket": "🧥", "shirt": "👕", "shoe": "👟", "shoes": "👟",
    "skirt": "👗", "sock": "🧦", "socks": "🧦",
    # Body & actions (concrete visualizable ones)
    "ear": "👂", "ears": "👂", "eye": "👁️", "eyes": "👀",
    "feet": "🦶", "foot": "🦶", "hand": "✋", "hands": "🙌",
    "heart": "❤️", "nose": "👃", "sleep": "😴", "smile": "😊",
    "tooth": "🦷", "teeth": "🦷",
    # Colours & places & people
    "green": "🟢", "yellow": "🟡", "blue": "🔵", "red": "🔴",
    "pink": "🩷", "purple": "🟣",
    "school": "🏫", "hospital": "🏥", "market": "🏪", "park": "🏞️",
    "king": "👑", "queen": "👑", "pilot": "🧑‍✈️", "doctor": "🧑‍⚕️",
    "teacher": "🧑‍🏫", "friend": "🤝", "friends": "🤝", "pet": "🐾",
}
_WORD_EMOJIS["snail"] = "🐌"

# Heading cue -> single tasteful section icon badge
_HEADING_BADGES: List[Tuple[str, str]] = [
    ("look and say", "👀"),
    ("look and listen", "👂"),
    ("circle and write", "✏️"),
    ("let's talk", "💬"),
    ("let’s talk", "💬"),
    ("think and talk", "💭"),
    ("think and tell", "💭"),
    ("remember", "💡"),
    ("dictation", "✍️"),
    ("meanings", "📖"),
    ("opposites", "🔄"),
    ("fill in the blank", "✏️"),
    ("phonic", "🔊"),
    ("ted talk", "🎤"),
    ("aeroplane", "✈️"),
    ("challenge", "🏆"),
    ("story starter", "📝"),
    ("creative thinking", "🎨"),
    ("multiple choice", "🔘"),
    ("write the articles", "✏️"),
    ("frame sentence", "✍️"),
    ("write a paragraph", "📝"),
    ("self-check", "⭐"),
    ("check yourself", "⭐"),
    ("what to do", "📋"),
    ("share your", "🤝"),
    ("sort the word", "🧺"),
    ("jump", "🎯"),
    ("connect", "🔗"),
    ("answer the question", "❓"),
    ("try this", "✨"),
    ("compare", "⚖️"),
    ("order number", "📊"),
    ("spot the", "🔍"),
    ("puzzle", "🧩"),
    ("count", "🔢"),
    ("project", "✂️"),
    ("my ", "📘"),
]

_WORD_RE = re.compile(r"[a-zA-Z]+")


def _strip_tags(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).strip()


def _lookup_emoji_for_text(text: str) -> Optional[str]:
    low = (text or "").strip().lower()
    if not low:
        return None
    for phrase, em in _PHRASE_EMOJIS:
        if re.search(rf"\b{re.escape(phrase)}\b", low):
            return em
    for w in _WORD_RE.findall(low):
        if w in _WORD_EMOJIS:
            return _WORD_EMOJIS[w]
    return None


def _lookup_exact_word_emoji(phrase: str) -> Optional[str]:
    clean = re.sub(r"^['\"\u2018\u2019\u201c\u201d\s.,!?;:()\-]+|['\"\u2018\u2019\u201c\u201d\s.,!?;:()\-]+$", "", phrase or "").strip().lower()
    if not clean:
        return None
    for ph, em in _PHRASE_EMOJIS:
        if clean == ph:
            return em
    return _WORD_EMOJIS.get(clean)


def _heading_badge(title_plain: str) -> Optional[str]:
    low = (title_plain or "").strip().lower()
    for cue, em in _HEADING_BADGES:
        if cue in low:
            return em
    return None


def enrich_picture_emojis_html(raw_html: str, is_math: bool = False) -> str:
    """Enriches workbook HTML with verified local Twemoji picture cues (dynamic across all subjects)."""
    if not raw_html:
        return raw_html
    out = raw_html

    # Pass 1: Add one crisp icon badge at the start of section <h3> headings (safe for ALL subjects including Maths)
    def _add_h3_badge(hm: re.Match) -> str:
        attrs = hm.group(1) or ""
        inner = hm.group(2)
        if _HAS_EMOJI_RE.search(inner) or "<img" in inner.lower() or "<svg" in inner.lower():
            return hm.group(0)
        badge = _heading_badge(_strip_tags(inner))
        if not badge:
            return hm.group(0)
        # Put badge cleanly after any leading number pill or exercise number ("1 ", "6. ")
        return f'<h3{attrs}><span class="wb-h3-emoji">{badge}</span> {inner}</h3>'

    out = re.sub(r"<h3\b([^>]*)>(.*?)</h3>", _add_h3_badge, out, flags=re.IGNORECASE | re.DOTALL)

    # For Maths/Abacus, keep headings lively but NEVER add random noun emojis into counting/math problems
    if is_math:
        return out

    # Pass 2: Auto-fill blank Picture cells in "Picture | Word" tables (e.g. P03 Circle and Write)
    def _fill_pic_table(tm: re.Match) -> str:
        tbl = tm.group(0)
        if not re.search(r"<th\b[^>]*>\s*picture\s*</th>", tbl, flags=re.IGNORECASE):
            return tbl

        def _fix_row(rm: re.Match) -> str:
            row = rm.group(0)
            tds = list(re.finditer(r"(<td\b[^>]*>)(.*?)(</td>)", row, flags=re.IGNORECASE | re.DOTALL))
            if len(tds) >= 2 and not _strip_tags(tds[0].group(2)) and "<img" not in tds[0].group(2).lower():
                em = _lookup_exact_word_emoji(_strip_tags(tds[1].group(2)))
                if em:
                    start, end = tds[0].start(2), tds[0].end(2)
                    return row[:start] + em + row[end:]
            return row

        return re.sub(r"<tr\b[^>]*>.*?</tr>", _fix_row, tbl, flags=re.IGNORECASE | re.DOTALL)

    out = re.sub(r"<table\b[^>]*>.*?</table>", _fill_pic_table, out, flags=re.IGNORECASE | re.DOTALL)

    # Pass 3: Convert short concrete picture-word <ul>/<ol> lists (3-6 items, no blanks/radios) into cream .wb-tile-grid cards!
    def _upgrade_word_list_to_tiles(lm: re.Match) -> str:
        inner = lm.group(2)
        if any(tok in inner.lower() for tok in ("wb-blank", "wb-radio", "wb-chk", "write-lines", "wb-draw-box", "<img", "<svg")):
            return lm.group(0)
        items = re.findall(r"<li\b[^>]*>(.*?)</li>", inner, flags=re.IGNORECASE | re.DOTALL)
        if not (3 <= len(items) <= 6):
            return lm.group(0)
        mapped: List[Tuple[str, str]] = []
        hits = 0
        for it in items:
            txt = _strip_tags(it)
            if not txt or len(txt.split()) > 3:
                return lm.group(0)
            em = _lookup_exact_word_emoji(txt) or _lookup_emoji_for_text(txt)
            if em:
                hits += 1
            mapped.append((txt, em or ""))
        if hits < 3:
            return lm.group(0)
        tiles = "".join(
            f'<div class="wb-tile"><div class="wb-tile-pic">{em}</div><div class="wb-tile-lbl">{txt}</div></div>'
            for txt, em in mapped
        )
        return f'<div class="wb-tile-grid">{tiles}</div>'

    out = re.sub(r"<(ul|ol)\b[^>]*>(.*?)</\1>", _upgrade_word_list_to_tiles, out, flags=re.IGNORECASE | re.DOTALL)

    # Pass 3b: Replace repeated generic placeholder emoji (e.g. '👂' stamped on every phonics word) with concrete picture emojis
    def _fix_repeated_list_icon(lm: re.Match) -> str:
        open_tag, inner, close_tag = lm.group(1), lm.group(2), lm.group(3)
        if inner.count("👂") < 3:
            return lm.group(0)

        def _swap_ear(im: re.Match) -> str:
            li_attrs, li_in = im.group(1) or "", im.group(2)
            if "👂" not in li_in:
                return im.group(0)
            word_plain = _strip_tags(li_in.replace("👂", ""))
            em = _lookup_exact_word_emoji(word_plain)
            if em:
                rep = f'<span class="wb-li-emoji-sm">{em}</span>'
                return f'<li{li_attrs}>{li_in.replace("👂", rep, 1)}</li>'
            return im.group(0)

        return open_tag + re.sub(r"<li\b([^>]*)>(.*?)</li>", _swap_ear, inner, flags=re.IGNORECASE | re.DOTALL) + close_tag

    out = re.sub(r"(<(?:ul|ol)\b[^>]*>)(.*?)(</(?:ul|ol)>)", _fix_repeated_list_icon, out, flags=re.IGNORECASE | re.DOTALL)

    # Pass 4: Enrich remaining <li> items (odd-one-out strips, MCQ/fill-blank concrete nouns, and short phonics/dictation word items)
    def _enrich_li(im: re.Match) -> str:
        attrs = im.group(1) or ""
        inner = im.group(2)
        low_in = inner.lower()
        if _HAS_EMOJI_RE.search(inner) or "<img" in low_in or "<svg" in low_in:
            return im.group(0)
        if "wb-chk" in low_in or "write-lines" in low_in or "wb-tile" in low_in or "wb-emoji-strip" in low_in:
            return im.group(0)
        plain = _strip_tags(inner)
        if not plain:
            return im.group(0)

        # 4a. Comma-separated odd-one-out row (e.g., "apple, orange, ball, egg")
        if "," in plain and "wb-blank" not in low_in and "wb-radio" not in low_in:
            parts = [p.strip().rstrip(".") for p in plain.split(",") if p.strip()]
            if 3 <= len(parts) <= 5 and all(len(p.split()) <= 2 for p in parts):
                chips: List[Tuple[str, str]] = []
                hits = 0
                for p in parts:
                    em = _lookup_exact_word_emoji(p)
                    if em:
                        hits += 1
                    chips.append((p, em or ""))
                if hits >= 3:
                    strip = "".join(
                        f'<span class="wb-emoji-chip">{em} <span>{p}</span></span>' if em else f'<span class="wb-emoji-chip"><span>{p}</span></span>'
                        for p, em in chips
                    )
                    return f'<li{attrs}>{inner}<div class="wb-emoji-strip">{strip}</div></li>'

        # 4b. Single-quoted target noun in MCQ/exercise ("Which article goes before 'elephant'?")
        m_q = re.search(r"['\u2018]([a-zA-Z\s]{2,20})['\u2019]", plain)
        if m_q:
            em = _lookup_exact_word_emoji(m_q.group(1)) or _lookup_emoji_for_text(m_q.group(1))
            if em:
                return f'<li{attrs}><span class="wb-li-row"><span>{inner}</span><span class="wb-li-emoji">{em}</span></span></li>'

        # 4c. Fill-in-the-blank row ("____ ant", "rabbit ____", "____ bunch of grapes")
        if "wb-blank" in low_in:
            word_only = _strip_tags(re.sub(r'<span\s+class="wb-blank"[^>]*>.*?</span>', "", inner, flags=re.IGNORECASE | re.DOTALL))
            # Skip multi-word sentences like "Nibbling is my habit" unless they hit a clean target noun
            if len(word_only.split()) <= 4:
                em = _lookup_exact_word_emoji(word_only) or _lookup_emoji_for_text(word_only)
                if em:
                    return f'<li{attrs}><span class="wb-li-row"><span>{inner}</span><span class="wb-li-emoji">{em}</span></span></li>'

        # 4d. Short standalone vocabulary / dictation / phonics word ("bee", "orange", "sheep", "carrot")
        if len(plain.split()) <= 2 and not plain.lower().startswith("page "):
            em = _lookup_exact_word_emoji(plain)
            if em:
                return f'<li{attrs}>{inner} <span class="wb-li-emoji-sm">{em}</span></li>'

        return im.group(0)

    out = re.sub(r"<li\b([^>]*)>(.*?)</li>", _enrich_li, out, flags=re.IGNORECASE | re.DOTALL)
    return out
