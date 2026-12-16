#!/usr/bin/env python3
"""Generate the crawlable Philosophia quote library and its editorial hubs.

The generator deliberately publishes a small, deterministic subset of the full
catalog.  Initial publication is balanced across the selected philosophers;
later monthly releases draw from the same quality-ranked queue in batches of 20.

The generator also builds the question pages: one file in data/questions is one page.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import quote


PROJECT = Path(__file__).resolve().parent.parent
DATA = PROJECT / "data"
SITE = PROJECT / "website"
QUESTIONS = DATA / "questions"
CANONICAL = "https://philosophiaquotes.com"
APP_STORE = "https://apps.apple.com/us/app/philosophy-daily-quotes/id6746213108"
PLAY_STORE = "https://play.google.com/store/apps/details?id=com.vlsch.serenity"
CSS_VERSION = "20261216-1"
HUB_MODIFIED = "2026-12-08"

INITIAL_AUTHORS = (
    "Marcus Aurelius",
    "Seneca the Younger",
    "Epictetus",
    "Plato",
    "Aristotle",
    "Socrates",
    "Confucius",
    "Lao Tzu",
    "Friedrich Nietzsche",
    "Immanuel Kant",
    "Søren Kierkegaard",
    "René Descartes",
    "David Hume",
    "Arthur Schopenhauer",
    "Baruch Spinoza",
)

WORKS = {
    "meditations": {
        "name": "Meditations",
        "author": "Marcus Aurelius",
        "match": ("Meditations",),
        "description": (
            "Read quotes attributed to Marcus Aurelius’s Meditations with the "
            "catalog source beside every passage and prompts for reading beyond the slogan."
        ),
        "intro": (
            "Meditations is a set of private philosophical exercises rather than a polished "
            "book written for an audience. Marcus returns to judgment, social duty, mortality, "
            "and attention because those disciplines require rehearsal. The entries below keep "
            "their catalog book references visible so a memorable sentence can become the start "
            "of reading, not the end of it."
        ),
    },
    "letters-from-a-stoic": {
        "name": "Letters from a Stoic",
        "author": "Seneca the Younger",
        "match": ("Letters from a Stoic", "Moral Letters"),
        "description": (
            "Explore Seneca quotes from Letters from a Stoic, organized with source labels, "
            "practical reflection prompts, and links to related Stoic ideas."
        ),
        "intro": (
            "Seneca’s Moral Letters address Lucilius while also teaching a wider reader how to "
            "examine time, friendship, fear, wealth, and character. A short line can conceal the "
            "letter’s argument, examples, and qualifications. Use this collection to identify the "
            "source first, then return to the complete letter before treating the line as advice."
        ),
    },
    "enchiridion": {
        "name": "Enchiridion",
        "author": "Epictetus",
        "match": ("Enchiridion",),
        "description": (
            "Read Epictetus quotes from the Enchiridion with a source-first lens, practical "
            "questions, and links to Stoic themes and related passages."
        ),
        "intro": (
            "The Enchiridion is Arrian’s compact handbook drawn from Epictetus’s teaching. Its "
            "brevity makes it memorable, but also easy to flatten into motivational commands. "
            "These quote records are arranged as entry points: inspect the claim, note what is "
            "said to be within or beyond agency, and compare it with the fuller Discourses."
        ),
    },
    "republic": {
        "name": "Republic",
        "author": "Plato",
        "match": ("Republic",),
        "description": (
            "Explore Plato quotes from the Republic with source labels and context-aware "
            "questions about justice, education, knowledge, and the good life."
        ),
        "intro": (
            "Plato’s Republic is a dialogue about justice in a person and a city, education, "
            "knowledge, political order, and the form of the good. A sentence may be spoken by "
            "Socrates or another character inside a developing argument. Treat each quotation as "
            "a doorway into the dialogue and check who is speaking, to whom, and at what stage."
        ),
    },
    "nicomachean-ethics": {
        "name": "Nicomachean Ethics",
        "author": "Aristotle",
        "match": ("Nicomachean Ethics",),
        "description": (
            "Read Aristotle quotes from the Nicomachean Ethics with source notes and practical "
            "questions about virtue, habit, choice, friendship, and flourishing."
        ),
        "intro": (
            "The Nicomachean Ethics asks what human flourishing requires and develops an account "
            "of virtue shaped through choice, habit, judgment, and community. Aristotle’s claims "
            "usually depend on distinctions made across a chapter. Use these records to locate a "
            "theme, then consult a complete edition before relying on a single modern formulation."
        ),
    },
}

TOPICS = {
    "resilience": {
        "name": "Resilience and adversity",
        "keyword": "philosophy quotes about resilience",
        "terms": (
            "adversity", "suffer", "suffering", "pain", "trouble", "difficult", "hardship",
            "endure", "obstacle", "fear", "courage", "strength", "misfortune", "fate",
            "control", "power", "anger", "death",
        ),
        "description": (
            "Explore sourced philosophy quotes about resilience, adversity, courage, control, "
            "and responding carefully when circumstances are difficult."
        ),
        "lens": (
            "Read this as a claim about response under pressure, not as a promise that hardship "
            "is harmless or fully controllable. Ask which part concerns action, which part concerns "
            "judgment, and what the line might overlook in another person’s circumstances."
        ),
        "steps": (
            "Name the event without adding an interpretation.",
            "Separate the response you can choose from conditions you cannot command.",
            "Choose one proportionate action that preserves both courage and care.",
        ),
    },
    "self-knowledge": {
        "name": "Self-knowledge and judgment",
        "keyword": "philosophy quotes about self knowledge",
        "terms": (
            "know", "knowledge", "mind", "think", "thought", "reason", "judgment",
            "understand", "wisdom", "truth", "ignorance", "learn", "perception", "doubt",
            "conscious", "idea", "belief", "opinion",
        ),
        "description": (
            "Explore sourced philosophy quotes about self-knowledge, reason, judgment, truth, "
            "learning, and the limits of what we think we know."
        ),
        "lens": (
            "Treat this line as an invitation to inspect a belief. Identify what it claims we can "
            "know, what evidence would challenge it, and whether the author is describing certainty, "
            "practical judgment, or intellectual humility."
        ),
        "steps": (
            "Restate the claim in plain language without its rhetorical force.",
            "Write one reason to accept it and one serious counterexample.",
            "Decide what further reading or experience would change your view.",
        ),
    },
    "virtue": {
        "name": "Virtue and character",
        "keyword": "philosophy quotes about virtue",
        "terms": (
            "virtue", "character", "duty", "good", "evil", "justice", "moral", "right",
            "wrong", "honest", "honor", "habit", "action", "act", "conduct", "excellence",
            "responsibility", "choice",
        ),
        "description": (
            "Explore sourced philosophy quotes about virtue, character, duty, justice, habit, "
            "and the choices through which a life takes shape."
        ),
        "lens": (
            "Read this as an ethical proposal rather than a decorative maxim. Ask what kind of "
            "person or action it commends, which competing duties it leaves unstated, and how the "
            "principle would look in a small decision today."
        ),
        "steps": (
            "Name the quality or duty the line appears to value.",
            "Test it against a case where two good obligations conflict.",
            "Translate the principle into one observable action rather than an intention.",
        ),
    },
    "happiness": {
        "name": "Happiness and meaning",
        "keyword": "philosophy quotes about happiness and life",
        "terms": (
            "happy", "happiness", "joy", "life", "live", "meaning", "purpose", "desire",
            "pleasure", "content", "peace", "love", "friend", "hope", "freedom", "beautiful",
            "soul", "flourish",
        ),
        "description": (
            "Explore sourced philosophy quotes about happiness, meaning, friendship, desire, "
            "freedom, and what it may mean to live well."
        ),
        "lens": (
            "Ask what this line means by a good life: a feeling, a pattern of action, a relationship, "
            "or a judgment about value. Compare that answer with your own before turning the quote "
            "into a rule for happiness."
        ),
        "steps": (
            "Identify the good the line places at the center of life.",
            "Ask whether that good is temporary, relational, chosen, or beyond control.",
            "Try one small practice that tests the idea without demanding a guaranteed mood.",
        ),
    },
}

SCHOOL_NAMES = (
    "Stoicism",
    "Platonism",
    "Aristotelianism",
    "Existentialism",
    "Rationalism",
    "Taoism",
)

AUTHOR_SCHOOL_FALLBACK = {
    "Socrates": "Platonism",
    "Confucius": "Self-knowledge and judgment",
    "Immanuel Kant": "Rationalism",
    "David Hume": "Self-knowledge and judgment",
    "Arthur Schopenhauer": "Existentialism",
}

GUIDES = {
    "marcus-aurelius-quotes-for-daily-life.html": "Marcus Aurelius quotes for daily life",
    "plato-quotes-about-life.html": "Explore Plato on a life worth examining",
    "how-to-practice-stoicism-daily.html": "How to practice Stoicism in ordinary life",
    "daily-stoic-quotes.html": "Read daily Stoic quotes with context",
    "daily-philosophy-quotes.html": "How to make daily philosophy quotes genuinely useful",
    "how-to-start-learning-philosophy.html": "Where to start learning philosophy",
    "best-philosophy-app-for-beginners.html": "Choose the best philosophy app for a beginner",
    "iphone-philosophy-quote-widget.html": "Put a philosophy quote on your Home or Lock Screen",
}

HUB_GUIDES = {
    ("philosophers", "marcus-aurelius"): (
        "marcus-aurelius-quotes-for-daily-life.html",
        "how-to-practice-stoicism-daily.html",
        "daily-stoic-quotes.html",
    ),
    ("philosophers", "seneca-the-younger"): (
        "daily-stoic-quotes.html",
        "how-to-practice-stoicism-daily.html",
    ),
    ("philosophers", "epictetus"): (
        "how-to-practice-stoicism-daily.html",
        "daily-stoic-quotes.html",
    ),
    ("philosophers", "plato"): (
        "plato-quotes-about-life.html",
        "how-to-start-learning-philosophy.html",
    ),
    ("philosophers", "socrates"): (
        "plato-quotes-about-life.html",
        "how-to-start-learning-philosophy.html",
    ),
    ("philosophers", "aristotle"): (
        "daily-philosophy-quotes.html",
        "how-to-start-learning-philosophy.html",
        "iphone-philosophy-quote-widget.html",
    ),
    ("philosophers", "friedrich-nietzsche"): (
        "daily-philosophy-quotes.html",
        "iphone-philosophy-quote-widget.html",
    ),
    ("philosophers", "confucius"): (
        "daily-philosophy-quotes.html",
        "best-philosophy-app-for-beginners.html",
    ),
    ("philosophers", "lao-tzu"): (
        "daily-philosophy-quotes.html",
        "best-philosophy-app-for-beginners.html",
    ),
    ("philosophers", "immanuel-kant"): (
        "how-to-start-learning-philosophy.html",
        "best-philosophy-app-for-beginners.html",
    ),
    ("philosophers", "soren-kierkegaard"): (
        "how-to-start-learning-philosophy.html",
        "best-philosophy-app-for-beginners.html",
    ),
    ("philosophers", "rene-descartes"): (
        "how-to-start-learning-philosophy.html",
        "best-philosophy-app-for-beginners.html",
    ),
    ("philosophers", "david-hume"): (
        "how-to-start-learning-philosophy.html",
        "best-philosophy-app-for-beginners.html",
    ),
    ("philosophers", "arthur-schopenhauer"): (
        "how-to-start-learning-philosophy.html",
        "best-philosophy-app-for-beginners.html",
    ),
    ("philosophers", "baruch-spinoza"): (
        "how-to-start-learning-philosophy.html",
        "best-philosophy-app-for-beginners.html",
    ),
    ("works", "meditations"): (
        "marcus-aurelius-quotes-for-daily-life.html",
        "how-to-practice-stoicism-daily.html",
    ),
    ("works", "letters-from-a-stoic"): (
        "daily-stoic-quotes.html",
        "how-to-practice-stoicism-daily.html",
    ),
    ("works", "enchiridion"): (
        "how-to-practice-stoicism-daily.html",
        "daily-stoic-quotes.html",
    ),
    ("works", "republic"): (
        "plato-quotes-about-life.html",
        "how-to-start-learning-philosophy.html",
    ),
    ("works", "nicomachean-ethics"): (
        "daily-philosophy-quotes.html",
        "how-to-start-learning-philosophy.html",
    ),
    ("schools", "stoicism"): (
        "how-to-practice-stoicism-daily.html",
        "daily-stoic-quotes.html",
        "marcus-aurelius-quotes-for-daily-life.html",
    ),
    ("schools", "platonism"): (
        "plato-quotes-about-life.html",
        "how-to-start-learning-philosophy.html",
    ),
    ("schools", "aristotelianism"): (
        "daily-philosophy-quotes.html",
        "how-to-start-learning-philosophy.html",
    ),
    ("schools", "existentialism"): (
        "daily-philosophy-quotes.html",
        "how-to-start-learning-philosophy.html",
    ),
    ("schools", "rationalism"): (
        "how-to-start-learning-philosophy.html",
        "daily-philosophy-quotes.html",
    ),
    ("schools", "taoism"): (
        "daily-philosophy-quotes.html",
        "how-to-start-learning-philosophy.html",
    ),
    ("topics", "resilience"): (
        "how-to-practice-stoicism-daily.html",
        "daily-stoic-quotes.html",
        "iphone-philosophy-quote-widget.html",
    ),
    ("topics", "self-knowledge"): (
        "how-to-start-learning-philosophy.html",
        "daily-philosophy-quotes.html",
        "best-philosophy-app-for-beginners.html",
    ),
    ("topics", "virtue"): (
        "how-to-practice-stoicism-daily.html",
        "daily-philosophy-quotes.html",
        "iphone-philosophy-quote-widget.html",
    ),
    ("topics", "happiness"): (
        "daily-philosophy-quotes.html",
        "best-philosophy-app-for-beginners.html",
        "iphone-philosophy-quote-widget.html",
    ),
}

RISKY_EDITORIAL_TERMS = (
    "cognitive behavioral therapy",
    "cognitive behavioural therapy",
    "mental health",
    "treat anxiety",
    "treat depression",
    "therapy draws",
)


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def slugify(value: str) -> str:
    value = (
        value.lower()
        .replace("ø", "o")
        .replace("æ", "ae")
        .replace("œ", "oe")
        .replace("ß", "ss")
    )
    value = unicodedata.normalize("NFKD", value)
    value = re.sub(r"[^\w\s-]", "", value, flags=re.UNICODE)
    value = value.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[-\s]+", "-", value).strip("-")


def sentence_excerpt(value: str, limit: int = 170) -> str:
    value = re.sub(r"\s+", " ", value).strip()
    if len(value) <= limit:
        return value
    shortened = value[: limit + 1].rsplit(" ", 1)[0].rstrip(".,;:—- ")
    return shortened + "…"


def title_excerpt(value: str, limit: int = 58) -> str:
    value = re.sub(r"\s+", " ", value).strip().rstrip(".")
    if len(value) <= limit:
        return value
    return value[: limit + 1].rsplit(" ", 1)[0].rstrip(".,;:—- ") + "…"


def paragraphs(value: str) -> list[str]:
    blocks = [re.sub(r"\s+", " ", block).strip() for block in re.split(r"\n\s*\n", value)]
    return [block for block in blocks if block]


def safe_editorial_paragraphs(value: str) -> list[str]:
    """Keep supplied editorial copy while excluding unsupported therapy claims."""
    return [
        block
        for block in paragraphs(value)
        if not any(term in block.casefold() for term in RISKY_EDITORIAL_TERMS)
    ]


def english_translation(item: dict) -> dict:
    return next(
        (translation for translation in item.get("translations", []) if translation.get("language") == "en"),
        item.get("translations", [{}])[0],
    )


def normalize_quotes(raw: list[dict]) -> list[dict]:
    rows: list[dict] = []
    for item in raw:
        translation = english_translation(item)
        text = re.sub(r"\s+", " ", translation.get("text", "")).strip()
        author = re.sub(r"\s+", " ", translation.get("author", "")).strip()
        source = re.sub(r"\s+", " ", translation.get("source", "")).strip()
        if not text or not author or not source:
            continue
        rows.append(
            {
                "id": item["id"],
                "text": text,
                "author": author,
                "source": source,
                "likeCount": int(item.get("likeCount", 0)),
            }
        )
    return rows


def source_quality(source: str) -> int:
    lowered = source.casefold()
    if "attributed" in lowered or "various sources" in lowered:
        return -1000
    score = 0
    if any(token in lowered for token in ("book ", "part ", "letter ", "chapter ")):
        score += 45
    if re.search(r"\d", source):
        score += 18
    if lowered in {"fragments", "sayings", "works", "unknown"}:
        score -= 80
    elif "fragment" in lowered:
        score -= 35
    else:
        score += 35
    return score


def quote_score(row: dict) -> int:
    length = len(row["text"])
    length_score = 45 if 38 <= length <= 190 else 15 if 22 <= length <= 240 else -60
    punctuation_score = 8 if row["text"][-1:] in ".?!" else 0
    return min(row["likeCount"], 220) + source_quality(row["source"]) + length_score + punctuation_score


def classify_topic(text: str) -> str:
    lowered = f" {text.casefold()} "
    scores = {
        slug: sum(1 for term in topic["terms"] if re.search(rf"\b{re.escape(term)}", lowered))
        for slug, topic in TOPICS.items()
    }
    return max(TOPICS, key=lambda slug: (scores[slug], -list(TOPICS).index(slug)))


def anchor_phrase(text: str, topic_slug: str) -> str:
    words = re.findall(r"[\w’'-]+", text)
    lowered = [word.casefold().strip("’'-") for word in words]
    terms = TOPICS[topic_slug]["terms"]
    position = next((i for i, word in enumerate(lowered) if word in terms), 0)
    start = max(0, position - 3)
    end = min(len(words), start + 9)
    start = max(0, end - 9)
    return " ".join(words[start:end]).strip()


def quote_slug_map(rows: list[dict]) -> dict[str, str]:
    preliminary: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        phrase = "-".join(slugify(row["text"]).split("-")[:9])
        base = f"{slugify(row['author'])}-{phrase}"[:92].rstrip("-")
        preliminary[base].append(row)
    result: dict[str, str] = {}
    for base, matches in preliminary.items():
        for row in sorted(matches, key=lambda candidate: candidate["id"]):
            suffix = ""
            if len(matches) > 1:
                suffix = "-" + hashlib.sha1(row["id"].encode()).hexdigest()[:6]
            result[row["id"]] = base + suffix
    return result


def rank_queue(rows: list[dict]) -> list[dict]:
    seen_text: set[str] = set()
    candidates = []
    for row in rows:
        normalized = re.sub(r"[^\w]+", " ", row["text"].casefold()).strip()
        if normalized in seen_text or source_quality(row["source"]) < 0:
            continue
        if not 22 <= len(row["text"]) <= 240:
            continue
        seen_text.add(normalized)
        candidates.append(row)
    return sorted(candidates, key=lambda row: (-quote_score(row), row["author"], row["text"], row["id"]))


def initial_selection(queue: list[dict]) -> list[dict]:
    by_author: dict[str, list[dict]] = defaultdict(list)
    for row in queue:
        by_author[row["author"]].append(row)
    selected: list[dict] = []
    for author in INITIAL_AUTHORS:
        source_counts: Counter[str] = Counter()
        author_rows: list[dict] = []
        priority_work = next(
            (work for work in WORKS.values() if work["author"] == author),
            None,
        )
        if priority_work:
            for row in by_author[author]:
                if not any(
                    row["source"].casefold().startswith(match.casefold())
                    for match in priority_work["match"]
                ):
                    continue
                author_rows.append(row)
                source_counts[row["source"]] += 1
                if len(author_rows) == 3:
                    break
        for row in by_author[author]:
            if row in author_rows:
                continue
            if source_counts[row["source"]] >= 3:
                continue
            author_rows.append(row)
            source_counts[row["source"]] += 1
            if len(author_rows) == 10:
                break
        if len(author_rows) < 10:
            for row in by_author[author]:
                if row not in author_rows:
                    author_rows.append(row)
                if len(author_rows) == 10:
                    break
        if len(author_rows) != 10:
            raise RuntimeError(f"Not enough qualified quotes for {author}: {len(author_rows)}")
        selected.extend(author_rows)
    return selected


def read_data() -> tuple[list[dict], dict[str, dict], dict[str, dict], dict[str, str]]:
    quotes = normalize_quotes(json.loads((DATA / "quotes-en.json").read_text(encoding="utf-8")))
    philosophers_raw = json.loads((DATA / "philosophers-en.json").read_text(encoding="utf-8"))
    philosophies_raw = json.loads((DATA / "philosophies-en.json").read_text(encoding="utf-8"))

    philosophers: dict[str, dict] = {}
    philosopher_id_to_name: dict[str, str] = {}
    for item in philosophers_raw:
        translation = english_translation(item)
        name = translation["name"]
        philosophers[name] = {
            "id": item["id"],
            "name": name,
            "biography": translation.get("biography", ""),
        }
        philosopher_id_to_name[item["id"]] = name

    philosophies: dict[str, dict] = {}
    author_school: dict[str, str] = {}
    for item in philosophies_raw:
        translation = english_translation(item)
        name = translation["name"]
        related = [
            philosopher_id_to_name[philosopher_id]
            for philosopher_id in item.get("relatedPhilosophers", [])
            if philosopher_id in philosopher_id_to_name
        ]
        philosophies[name] = {
            "id": item["id"],
            "name": name,
            "synopsis": translation.get("synopsis", ""),
            "description": translation.get("description", ""),
            "authors": related,
        }
        for author in related:
            author_school.setdefault(author, name)
    return quotes, philosophers, philosophies, author_school


def month_key(value: date) -> str:
    return f"{value.year:04d}-{value.month:02d}"


def months_between(start_month: str, end_month: str) -> list[str]:
    year, month = map(int, start_month.split("-"))
    end_year, end_value = map(int, end_month.split("-"))
    result = []
    while (year, month) <= (end_year, end_value):
        result.append(f"{year:04d}-{month:02d}")
        month += 1
        if month == 13:
            year += 1
            month = 1
    return result


def load_or_create_manifest(queue: list[dict], requested_date: date) -> dict:
    manifest_path = DATA / "quote-publication.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        initial = initial_selection(queue)
        manifest = {
            "schemaVersion": 1,
            "initialPublicationDate": "2026-07-23",
            "initialQuoteIds": [row["id"] for row in initial],
            "monthlyBatchSize": 20,
            "monthlyBatches": [],
            "selectionPolicy": (
                "Named-source English records, de-duplicated text, useful reading length, "
                "popularity signal, source specificity, and balanced initial philosopher coverage."
            ),
        }

    start_month = manifest["initialPublicationDate"][:7]
    current_month = month_key(requested_date)
    if current_month > start_month:
        existing_months = {batch["month"] for batch in manifest["monthlyBatches"]}
        used = set(manifest["initialQuoteIds"])
        for batch in manifest["monthlyBatches"]:
            used.update(batch["quoteIds"])
        eligible = [
            row
            for row in queue
            if row["id"] not in used and row["author"] in INITIAL_AUTHORS
        ]
        for month in months_between(start_month, current_month)[1:]:
            if month in existing_months:
                continue
            batch_size = int(manifest["monthlyBatchSize"])
            chosen = eligible[:batch_size]
            if len(chosen) < batch_size:
                raise RuntimeError("The ranked quote queue is exhausted.")
            manifest["monthlyBatches"].append(
                {
                    "month": month,
                    "publishDate": f"{month}-01",
                    "quoteIds": [row["id"] for row in chosen],
                }
            )
            chosen_ids = {row["id"] for row in chosen}
            eligible = [row for row in eligible if row["id"] not in chosen_ids]

    manifest["monthlyBatches"] = sorted(manifest["monthlyBatches"], key=lambda batch: batch["month"])
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def published_ids(manifest: dict, requested_date: date) -> tuple[list[str], dict[str, str]]:
    identifiers = list(manifest["initialQuoteIds"])
    dates = {identifier: manifest["initialPublicationDate"] for identifier in identifiers}
    for batch in manifest["monthlyBatches"]:
        if batch["publishDate"] <= requested_date.isoformat():
            identifiers.extend(batch["quoteIds"])
            dates.update({identifier: batch["publishDate"] for identifier in batch["quoteIds"]})
    return identifiers, dates


def relative_path(section: str) -> str:
    return ".."


def nav(current: str, location: str) -> str:
    quote_current = ' aria-current="page"' if current == "quotes" else ""
    question_current = ' aria-current="page"' if current == "questions" else ""
    guide_current = ' aria-current="page"' if current == "guides" else ""
    faq_current = ' aria-current="page"' if current == "faq" else ""
    return f"""
    <header class="site-header">
      <div class="container nav-wrap">
        <a class="brand" href="../index.html" aria-label="Philosophia home"><img src="../assets/images/app-icon-128.webp" width="38" height="38" alt=""><span>Philosophia</span></a>
        <button class="nav-toggle" type="button" aria-expanded="false" aria-controls="site-navigation" aria-label="Open navigation"><span></span></button>
        <nav class="site-nav" id="site-navigation" aria-label="Main navigation">
          <a href="../quotes/index.html"{quote_current}>Quotes</a>
          <a href="../questions/index.html"{question_current}>Questions</a>
          <a href="../guides/index.html"{guide_current}>Guides</a>
          <a href="../faq.html"{faq_current}>FAQ</a>
          <span class="nav-store-actions" aria-label="Download Philosophia">
            <a class="button button-small" href="{APP_STORE}" data-location="{esc(location)}-header-app-store" rel="noopener">App Store</a>
            <a class="button button-small" href="{PLAY_STORE}" data-location="{esc(location)}-header-google-play" rel="noopener">Google Play</a>
          </span>
        </nav>
      </div>
    </header>"""


def footer(location: str) -> str:
    return f"""
    <footer class="site-footer">
      <div class="container footer-grid">
        <div class="footer-brand"><a class="brand" href="../index.html"><img src="../assets/images/app-icon-128.webp" width="38" height="38" alt=""><span>Philosophia</span></a><p>Daily wisdom from history’s greatest minds.</p></div>
        <div class="footer-col"><h2>Download</h2><a href="{APP_STORE}" data-location="{esc(location)}-footer-app-store" rel="noopener">App Store</a><a href="{PLAY_STORE}" data-location="{esc(location)}-footer-google-play" rel="noopener">Google Play</a></div>
        <div class="footer-col"><h2>Explore</h2><a href="../quotes/index.html">Quote library</a><a href="../philosophers/index.html">Philosophers</a><a href="../works/index.html">Works</a><a href="../schools/index.html">Schools</a><a href="../topics/index.html">Topics</a><a href="../guides/index.html">Guides</a><a href="../questions/index.html">Questions</a><a href="../faq.html">FAQ</a></div>
        <div class="footer-col"><h2>Support</h2><a href="../support.html">App support</a><a href="../careers/index.html">Careers</a><a href="../privacy-policy.html">Privacy policy</a><a href="../app-privacy.html">App privacy policy</a><a href="mailto:philosophia.application@gmail.com">Contact</a></div>
      </div>
      <div class="container footer-bottom"><span>© <span data-current-year>2026</span> VlSch.</span><span>Read the line. Follow the source.</span></div>
    </footer>"""


def store_cta(location: str, heading: str, copy: str) -> str:
    return f"""
      <section class="section section-tight" aria-labelledby="{esc(location)}-cta-title">
        <div class="container"><div class="cta-band">
          <p class="eyebrow">Carry the idea with you</p>
          <h2 id="{esc(location)}-cta-title">{esc(heading)}</h2>
          <p>{esc(copy)}</p>
          <div class="cta-store-actions" aria-label="Download Philosophia">
            <a class="button" href="{APP_STORE}" data-location="{esc(location)}-cta-app-store" rel="noopener">App Store</a>
            <a class="button" href="{PLAY_STORE}" data-location="{esc(location)}-cta-google-play" rel="noopener">Google Play</a>
          </div>
        </div></div>
      </section>"""


def head(
    *,
    title: str,
    description: str,
    canonical_path: str,
    page_type: str,
    json_ld: dict,
    robots: str = "index,follow,max-image-preview:large",
) -> str:
    canonical = CANONICAL + canonical_path
    og_type = "article" if page_type == "article" else "website"
    return f"""<!doctype html>
<html lang="en-US">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{esc(title)}</title>
    <meta name="description" content="{esc(description)}">
    <meta name="robots" content="{esc(robots)}">
    <meta name="theme-color" content="#050505">
    <meta name="apple-itunes-app" content="app-id=6746213108">
    <link rel="canonical" href="{esc(canonical)}">
    <link rel="icon" type="image/png" href="../favicon.png">
    <link rel="apple-touch-icon" href="../apple-touch-icon.png">
    <link rel="stylesheet" href="../assets/css/styles.css?v={CSS_VERSION}">
    <meta property="og:type" content="{og_type}">
    <meta property="og:site_name" content="Philosophia">
    <meta property="og:title" content="{esc(title)}">
    <meta property="og:description" content="{esc(description)}">
    <meta property="og:url" content="{esc(canonical)}">
    <meta property="og:image" content="{CANONICAL}/assets/app-store/originals/social-card.png">
    <meta name="twitter:card" content="summary_large_image">
    <script type="application/ld+json">{json.dumps(json_ld, ensure_ascii=False, separators=(",", ":"))}</script>
    <script src="../assets/js/main.js?v={CSS_VERSION}" defer></script>
  </head>"""


def breadcrumb_json(items: list[tuple[str, str]]) -> dict:
    return {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": position,
                "name": name,
                "item": CANONICAL + path,
            }
            for position, (name, path) in enumerate(items, start=1)
        ],
    }


def breadcrumb_html(items: list[tuple[str, str]]) -> str:
    parts = []
    for index, (name, path) in enumerate(items):
        if index == len(items) - 1:
            parts.append(f'<span aria-current="page">{esc(name)}</span>')
        else:
            parts.append(f'<a href="..{esc(path)}">{esc(name)}</a><span>/</span>')
    return "".join(parts)


def find_school(author: str, author_school: dict[str, str]) -> str | None:
    school = author_school.get(author)
    if school in SCHOOL_NAMES:
        return school
    fallback = AUTHOR_SCHOOL_FALLBACK.get(author)
    return fallback if fallback in SCHOOL_NAMES else None


def find_work(author: str, source: str) -> str | None:
    for slug, work in WORKS.items():
        if author == work["author"] and any(
            source.casefold().startswith(match.casefold()) for match in work["match"]
        ):
            return slug
    return None


def portrait(author: str, css_class: str = "avatar", size: int = 40, alt: str = "", loading: str = "lazy") -> str:
    """The philosopher's portrait from the app (assets/images/philosophers), or nothing if there is none."""
    slug = slugify(author)
    if not (SITE / "assets" / "images" / "philosophers" / f"{slug}.webp").exists():
        return ""
    return (
        f'<img class="{css_class}" src="../assets/images/philosophers/{slug}.webp" width="{size}" height="{size}" '
        f'alt="{esc(alt)}" loading="{loading}" decoding="async">'
    )


def school_figure(school: str | None) -> str:
    """The school's black-and-white scene from the app (assets/images/schools), or nothing if there is none."""
    if not school:
        return ""
    slug = slugify(school)
    if not (SITE / "assets" / "images" / "schools" / f"{slug}.webp").exists():
        return ""
    return (
        f'<figure class="scene-figure"><img src="../assets/images/schools/{slug}.webp" width="1000" height="400" '
        f'alt="{esc(school)}: an illustration from the Philosophia app" loading="lazy" decoding="async"></figure>'
    )


def quote_card(row: dict, link_to_author: bool = True) -> str:
    inner = (
        f'<blockquote>“{esc(row["text"])}”</blockquote>\n'
        f'          <div class="card-meta">{portrait(row["author"])}<div><span>{esc(row["author"])}</span>'
        f'<small>{esc(row["source"])}</small></div></div>'
    )
    if link_to_author:
        author_slug = slugify(row["author"])
        return f"""
        <a class="quote-card" href="../philosophers/{author_slug}.html">
          {inner}
        </a>"""
    return f"""
        <article class="quote-card quote-card-static">
          {inner}
        </article>"""


def quote_page(
    row: dict,
    slugs: dict[str, str],
    philosophers: dict[str, dict],
    author_school: dict[str, str],
    published_rows: list[dict],
    publish_date: str,
) -> str:
    slug = slugs[row["id"]]
    path = f"/quotes/{slug}.html"
    preview = title_excerpt(row["text"])
    title = f"“{preview}” — {row['author']} Quote | Philosophia"
    description = sentence_excerpt(
        f'Read “{row["text"]}” by {row["author"]}, attributed in the Philosophia catalog '
        f'to {row["source"]}, with a source lens, reflection prompts, and related ideas.',
        176,
    )
    topic_slug = classify_topic(row["text"])
    topic = TOPICS[topic_slug]
    author_slug = slugify(row["author"])
    school = find_school(row["author"], author_school)
    work_slug = find_work(row["author"], row["source"])
    author_bio = philosophers.get(row["author"], {}).get("biography", "")
    author_blocks = safe_editorial_paragraphs(author_bio)
    author_context = (
        sentence_excerpt(author_blocks[0], 520)
        if author_blocks
        else f"{row['author']} is represented in Philosophia’s English quote catalog."
    )
    anchor = anchor_phrase(row["text"], topic_slug)

    related_candidates = [
        candidate for candidate in published_rows
        if candidate["id"] != row["id"] and (
            candidate["author"] == row["author"]
            or classify_topic(candidate["text"]) == topic_slug
            or candidate["source"] == row["source"]
        )
    ]
    related_candidates.sort(
        key=lambda candidate: (
            candidate["author"] != row["author"],
            candidate["source"] != row["source"],
            -candidate["likeCount"],
            candidate["text"],
        )
    )
    related = related_candidates[:3]

    source_status = (
        "The catalog gives a named work and a more specific book, part, letter, or section label. "
        "That is a stronger starting point, but wording can still vary by translation and edition."
        if re.search(r"\b(Book|Part|Letter|Chapter)\b|\d", row["source"], re.I)
        else
        "The catalog gives a named work but not an edition, translator, page, or section. "
        "Use the title to locate the passage, then compare the surrounding argument and wording."
    )
    school_link = (
        f'<a class="detail-chip" href="../schools/{slugify(school)}.html">{esc(school)}</a>'
        if school
        else ""
    )
    work_link = (
        f'<a class="detail-chip" href="../works/{work_slug}.html">{esc(WORKS[work_slug]["name"])}</a>'
        if work_slug
        else f'<span class="detail-chip">{esc(row["source"])}</span>'
    )
    related_html = "".join(quote_card(candidate) for candidate in related)
    steps_html = "".join(f"<li>{esc(step)}</li>" for step in topic["steps"])

    json_ld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Article",
                "headline": f"{row['author']} quote from {row['source']}",
                "description": description,
                "mainEntityOfPage": CANONICAL + path,
                "datePublished": publish_date,
                "dateModified": publish_date,
                "inLanguage": "en-US",
                "author": {"@id": f"{CANONICAL}/#organization"},
                "publisher": {"@id": f"{CANONICAL}/#organization"},
                "about": [
                    {"@type": "Person", "name": row["author"]},
                    {"@type": "CreativeWork", "name": row["source"]},
                    {"@type": "Thing", "name": topic["name"]},
                ],
                "text": row["text"],
                "citation": row["source"],
            },
            breadcrumb_json(
                [
                    ("Home", "/"),
                    ("Quotes", "/quotes/"),
                    (f"{row['author']} quote", path),
                ]
            ),
        ],
    }
    return (
        head(
            title=title,
            description=description,
            canonical_path=path,
            page_type="article",
            json_ld=json_ld,
        )
        + f"""
  <body class="content-page quote-page">
    <a class="skip-link" href="#quote-content">Skip to quote</a>
    {nav("quotes", f"quote-{slug}")}
    <main id="quote-content">
      <header class="quote-hero">
        <div class="narrow">
          <nav class="breadcrumbs" aria-label="Breadcrumb">{breadcrumb_html([("Home", "/index.html"), ("Quotes", "/quotes/index.html"), (row["author"], path)])}</nav>
          <p class="eyebrow">{esc(topic["name"])}</p>
          <blockquote>“{esc(row["text"])}”</blockquote>
          <p class="quote-attribution">{portrait(row["author"], loading="eager")}<a href="../philosophers/{author_slug}.html">{esc(row["author"])}</a><span>{esc(row["source"])}</span></p>
          <div class="detail-chips"><a class="detail-chip" href="../philosophers/{author_slug}.html">{esc(row["author"])}</a>{work_link}{school_link}<a class="detail-chip" href="../topics/{topic_slug}.html">{esc(topic["name"])}</a></div>
          {school_figure(school)}
        </div>
      </header>

      <div class="container quote-layout">
        <article class="prose quote-prose">
          <section aria-labelledby="meaning-title">
            <p class="eyebrow">Interpretation</p>
            <h1 id="meaning-title">What this {esc(row["author"])} quote asks you to notice</h1>
            <p>The operative phrase is <strong>“{esc(anchor)}.”</strong> {esc(topic["lens"])}</p>
            <p>This page does not treat one sentence as a complete account of {esc(row["author"])}’s philosophy. It uses the quote as a reading prompt: identify the claim, test its limits, and follow the source before applying it as advice.</p>
          </section>

          <section class="source-lens" aria-labelledby="source-lens-title">
            <div><p class="eyebrow">Source Lens</p><h2 id="source-lens-title">Follow the attribution, not just the image.</h2></div>
            <dl>
              <div><dt>Author</dt><dd><a href="../philosophers/{author_slug}.html">{esc(row["author"])}</a></dd></div>
              <div><dt>Catalog source</dt><dd>{esc(row["source"])}</dd></div>
              <div><dt>Record</dt><dd><code>{esc(row["id"])}</code></dd></div>
              <div><dt>Reading status</dt><dd>{esc(source_status)}</dd></div>
            </dl>
            <p class="source-caution"><strong>Attribution note:</strong> Philosophia’s public record supplies the wording, author, and source label. It does not specify an edition or translator. Before academic use or republication, verify the line in a complete edition and cite that edition directly.</p>
          </section>

          <section aria-labelledby="context-title">
            <h2 id="context-title">About {esc(row["author"])}</h2>
            <p>{esc(author_context)}</p>
            <p><a class="text-link" href="../philosophers/{author_slug}.html">Read the {esc(row["author"])} profile</a></p>
          </section>

          <section aria-labelledby="reflect-title">
            <h2 id="reflect-title">A three-step reflection</h2>
            <ol>{steps_html}</ol>
            <p>Return to the exact wording after answering. If your conclusion could have been reached without reading the quote, look again for a distinction or assumption you missed.</p>
          </section>

          <section aria-labelledby="app-title">
            <h2 id="app-title">Use this quote in Philosophia</h2>
            <div class="guide-callout"><p>Find {esc(row["author"])} in the app, save the line to a {esc(topic["name"])} collection, and keep the source visible when you revisit it.</p></div>
            <p>Use a widget or notification as the reminder, then open the app when the sentence deserves more than a glance. Compare it with another quote from the same thinker or school before deciding what it means for your day.</p>
          </section>

        </article>
        <aside class="quote-aside" aria-label="Quote details">
          <div class="toc"><strong>On this page</strong><a href="#meaning-title">Interpretation</a><a href="#source-lens-title">Source Lens</a><a href="#context-title">About the philosopher</a><a href="#reflect-title">Reflection</a><a href="#app-title">Use the app</a></div>
        </aside>
      </div>

      <section class="related-section" aria-labelledby="related-quotes-title"><div class="container"><p class="eyebrow">Keep reading</p><h2 id="related-quotes-title">Related sourced quotes</h2><div class="quote-grid">{related_html}</div></div></section>
      {store_cta(f"quote-{slug}", "Keep the source attached to the thought.", "Save quotes, build collections, and explore philosophers on iOS or Android.")}
    </main>
    {footer(f"quote-{slug}")}
  </body>
</html>
"""
    )


def collection_page(
    *,
    section: str,
    title: str,
    description: str,
    eyebrow: str,
    heading: str,
    lede: str,
    cards: str,
    count_label: str,
    modified: str = "",
) -> str:
    path = f"/{section}/"
    json_ld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "CollectionPage",
                "name": title,
                "description": description,
                "url": CANONICAL + path,
                "inLanguage": "en-US",
                "isPartOf": {"@id": f"{CANONICAL}/#website"},
            },
            breadcrumb_json([("Home", "/"), (heading, path)]),
        ],
    }
    if modified:
        json_ld["@graph"][0]["dateModified"] = modified
    return (
        head(
            title=title,
            description=description,
            canonical_path=path,
            page_type="website",
            json_ld=json_ld,
        )
        + f"""
  <body class="content-page library-page">
    <a class="skip-link" href="#library-content">Skip to {esc(heading.lower())}</a>
    {nav("questions" if section == "questions" else "quotes", f"{section}-index")}
    <main id="library-content">
      <header class="guide-hero hub-hero"><div class="container">
        <nav class="breadcrumbs" aria-label="Breadcrumb">{breadcrumb_html([("Home", "/index.html"), (heading, path)])}</nav>
        <p class="eyebrow">{esc(eyebrow)}</p>
        <h1>{esc(heading)}</h1>
        <p class="lede">{esc(lede)}</p>
        <div class="guide-meta"><span>{esc(count_label)}</span><span>English</span><span>Source-aware</span></div>
      </div></header>
      <section class="section"><div class="container"><div class="library-grid">{cards}</div></div></section>
      {store_cta(f"{section}-index", "Take the library with you.", "Save quotes and move between thinkers, works, and schools in Philosophia.")}
    </main>
    {footer(f"{section}-index")}
  </body>
</html>
"""
    )


def hub_page(
    *,
    section: str,
    slug: str,
    title: str,
    description: str,
    eyebrow: str,
    heading: str,
    lede: str,
    article_html: str,
    quote_rows: list[dict],
    published_date: str,
    modified_date: str = "",
    portrait_html: str = "",
    figure_html: str = "",
) -> str:
    path = f"/{section}/{slug}.html"
    cards = "".join(
        quote_card(row, link_to_author=(section != "philosophers")) for row in quote_rows[:12]
    )
    json_ld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "CollectionPage",
                "name": heading,
                "description": description,
                "url": CANONICAL + path,
                "datePublished": published_date,
                "dateModified": modified_date or published_date,
                "inLanguage": "en-US",
                "isPartOf": {"@id": f"{CANONICAL}/#website"},
            },
            breadcrumb_json(
                [("Home", "/"), (section.title(), f"/{section}/"), (heading, path)]
            ),
        ],
    }
    return (
        head(
            title=title,
            description=description,
            canonical_path=path,
            page_type="website",
            json_ld=json_ld,
        )
        + f"""
  <body class="content-page hub-page">
    <a class="skip-link" href="#hub-content">Skip to content</a>
    {nav("quotes", f"{section}-{slug}")}
    <main id="hub-content">
      <header class="guide-hero hub-hero"><div class="container">
        <nav class="breadcrumbs" aria-label="Breadcrumb">{breadcrumb_html([("Home", "/index.html"), (section.title(), f"/{section}/index.html"), (heading, path)])}</nav>
        {portrait_html}
        <p class="eyebrow">{esc(eyebrow)}</p>
        <h1>{esc(heading)}</h1>
        <p class="lede">{esc(lede)}</p>
        <div class="guide-meta"><span>{len(quote_rows)} published quotes</span><span>Source-aware collection</span></div>
        {figure_html}
      </div></header>
      <div class="container hub-layout"><article class="prose">{article_html}</article></div>
      <section class="related-section" aria-labelledby="{esc(slug)}-quotes-title"><div class="container"><p class="eyebrow">Read the records</p><h2 id="{esc(slug)}-quotes-title">Quotes in this collection</h2><div class="quote-grid">{cards}</div></div></section>
      {store_cta(f"{section}-{slug}", "Explore the complete collection in Philosophia.", "Save sourced passages and discover related thinkers on iOS or Android.")}
    </main>
    {footer(f"{section}-{slug}")}
  </body>
</html>
"""
    )


def inline_html(text: str) -> str:
    """The text of a question file as HTML: **bold**, *italic*, and [link](address)."""
    def make_link(match: re.Match[str]) -> str:
        label, url = match.group(1), match.group(2)
        attrs = ' rel="noopener"' if url.startswith(("http://", "https://")) else ""
        return f'<a href="{url}"{attrs}>{label}</a>'

    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", make_link, esc(text))
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    return re.sub(r"\*(.+?)\*", r"<em>\1</em>", text)


def guide_links(section: str, slug: str) -> str:
    """For a hub page: links to the guides that match this hub."""
    files = HUB_GUIDES.get((section, slug), ())
    if not files:
        return ""
    items = []
    for filename in files:
        if not (SITE / "guides" / filename).exists():
            raise SystemExit(f"{section}/{slug}: the guide ../guides/{filename} does not exist.")
        items.append(f'<li><a href="../guides/{filename}">{esc(GUIDES[filename])}</a></li>')
    return f'<h2 id="guides">Related guides</h2><ul>{"".join(items)}</ul>'


def read_questions() -> list[dict]:
    """The question pages, newest first. One file in data/questions is one page.

    A file starts with its settings between two "---" lines: title, description, label, published,
    school (optional, for the picture), and one "related" line for each linked page.
    The text of the page follows. Its last section is the app box.
    """
    pages = []
    for path in sorted(QUESTIONS.glob("*.md")):
        _, settings, body = path.read_text(encoding="utf-8").split("---\n", 2)
        page = {"slug": path.stem, "related": [], "body": body}
        for line in settings.splitlines():
            key, value = (part.strip() for part in line.split(":", 1))
            if key == "related":
                page["related"].append(value)
            else:
                page[key] = value
        page["heading"] = re.search(r"^# (.+)$", body, re.M).group(1)
        pages.append(page)
    return sorted(pages, key=lambda page: page["published"], reverse=True)


def question_links(questions: list[dict], section: str, slug: str) -> str:
    """For a hub page: links to the question pages that name this hub as related."""
    links = "".join(
        f'<li><a href="../questions/{page["slug"]}.html">{esc(page["heading"])}</a></li>'
        for page in questions
        if any(entry.startswith(f"../{section}/{slug}.html") for entry in page["related"])
    )
    return f'<h2 id="questions">Questions and answers</h2><ul>{links}</ul>' if links else ""


def read_questions_aeo() -> dict:
    return json.loads((DATA / "questions-aeo.json").read_text(encoding="utf-8"))


def key_facts_section(key_facts: list[dict], heading: str = "Answer overview") -> str:
    rows = "".join(
        f'<div><dt>{esc(item["term"])}</dt><dd>{inline_html(item["value"])}</dd></div>'
        for item in key_facts
    )
    return (
        '<section class="source-lens" id="key-facts" aria-labelledby="key-facts-title">'
        f'<div><p class="eyebrow">Key facts</p><h2 id="key-facts-title">{esc(heading)}</h2></div>'
        f"<dl>{rows}</dl></section>"
    )


def faq_items_html(faqs: list[dict]) -> str:
    return "".join(
        f'<details class="faq-item"><summary>{esc(item["q"])}</summary>'
        f'<div class="faq-answer"><p>{esc(item["a"])}</p></div></details>'
        for item in faqs
    )


def faq_json_ld(faqs: list[dict]) -> dict:
    return {
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": item["q"],
                "acceptedAnswer": {"@type": "Answer", "text": item["a"]},
            }
            for item in faqs
        ],
    }


def validate_question_links(slug: str, raw_text: str, by_slug: dict[str, dict]) -> None:
    for _, url in re.findall(r"\[([^\]]+)\]\(([^)\s]+)\)", raw_text):
        if url.startswith(("http://", "https://")):
            continue
        if url.startswith("../"):
            if not (SITE / url[3:]).exists():
                raise SystemExit(f"{slug}: broken in-text link {url}")
        elif url.removesuffix(".html") not in by_slug:
            raise SystemExit(f"{slug}: broken in-text question link {url}")


def question_page(page: dict, questions: list[dict], questions_aeo: dict) -> str:
    slug = page["slug"]
    path = f"/questions/{slug}.html"
    page_aeo = questions_aeo["pages"][slug]
    modified_date = max(page["published"], questions_aeo["updated"])
    page_title = page["title"] if page["title"].endswith("| Philosophia") else f'{page["title"]} | Philosophia'
    text, _, app_box = page["body"].rpartition("\n## ")
    app_blocks = [block.strip() for block in app_box.split("\n\n") if block.strip()]
    if len(app_blocks) != 3 or not app_blocks[2].startswith("**Button:**"):
        raise SystemExit(f"{slug}: the last section must be a heading, one paragraph, and the Button line.")

    article, toc = [], ['<a href="#key-facts">Key facts</a>']
    key_facts_inserted = False
    for block in (block.strip() for block in text.split("\n\n")):
        if not block or block.startswith("# "):
            continue  # The title is at the top of the page.
        if block.startswith("## "):
            anchor = slugify(block[3:])
            toc.append(f'<a href="#{anchor}">{esc(block[3:])}</a>')
            article.append(f'<h2 id="{anchor}">{esc(block[3:])}</h2>')
        elif block.startswith(">"):
            lines = [line[1:].strip() for line in block.splitlines()]
            quote = " ".join(line for line in lines if line and not line.startswith("— "))
            source = "".join(line[2:].replace("*", "") for line in lines if line.startswith("— "))
            cite = f"<cite>{esc(source)}</cite>" if source else ""
            article.append(f'<blockquote class="pullquote">“{esc(quote)}”{cite}</blockquote>')
        elif block.startswith("- "):
            items = "".join(f"<li>{inline_html(line[2:])}</li>" for line in block.splitlines())
            article.append(f"<ul>{items}</ul>")
        elif block.startswith("**Short answer:**"):
            article.append(f'<div class="answer-box"><p>{inline_html(block)}</p></div>')
            article.append(
                key_facts_section(page_aeo["keyFacts"], page_aeo.get("overviewTitle", "Answer overview"))
            )
            key_facts_inserted = True
        else:
            article.append(f"<p>{inline_html(block)}</p>")

    if not key_facts_inserted:
        article.insert(
            0,
            key_facts_section(page_aeo["keyFacts"], page_aeo.get("overviewTitle", "Answer overview")),
        )

    article.append(
        f'<h2 id="faq">Frequently asked questions</h2><div class="faq-list">{faq_items_html(page_aeo["faqs"])}</div>'
    )
    toc.append('<a href="#faq">FAQ</a>')

    by_slug = {other["slug"]: other for other in questions}
    validate_question_links(slug, text, by_slug)
    for fact in page_aeo["keyFacts"]:
        validate_question_links(slug, fact["value"], by_slug)
    cards = []
    for entry in page["related"]:
        target, _, label = (part.strip() for part in entry.partition("|"))
        if target.startswith("../"):
            if not (SITE / target[3:]).exists():
                raise SystemExit(f"{slug}: the related page {target} does not exist.")
            kind = target.split("/")[1].rstrip("s").title()
        else:
            other = by_slug.get(target.removesuffix(".html"))
            if not other:
                continue  # That question page is not published yet. The link comes with it.
            kind, label = other["label"], other["heading"]
        cards.append(
            f'<a class="related-card" href="{esc(target)}"><small>{esc(kind)}</small><h2>{esc(label)}</h2></a>'
        )
    related = (
        '<section class="related-section" aria-labelledby="related-title"><div class="container">'
        '<p class="eyebrow">Continue exploring</p><h2 id="related-title">Related pages</h2>'
        f'<div class="related-grid">{"".join(cards)}</div></div></section>'
        if cards
        else ""
    )

    json_ld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Article",
                "headline": page["heading"],
                "description": page["description"],
                "image": f"{CANONICAL}/assets/app-store/originals/social-card.png",
                "mainEntityOfPage": CANONICAL + path,
                "datePublished": page["published"],
                "dateModified": modified_date,
                "inLanguage": "en-US",
                "author": {"@id": f"{CANONICAL}/#organization"},
                "publisher": {"@id": f"{CANONICAL}/#organization"},
            },
            faq_json_ld(page_aeo["faqs"]),
            breadcrumb_json([("Home", "/"), ("Questions", "/questions/"), (page["label"], path)]),
        ],
    }
    crumbs = [("Home", "/index.html"), ("Questions", "/questions/index.html"), (page["label"], path)]
    updated = date.fromisoformat(modified_date).strftime("%B %-d, %Y")
    return (
        head(
            title=page_title,
            description=page["description"],
            canonical_path=path,
            page_type="article",
            json_ld=json_ld,
        )
        + f"""
  <body class="content-page">
    <a class="skip-link" href="#question-content">Skip to the answer</a>
    {nav("questions", f"question-{slug}")}
    <main id="question-content">
      <header class="guide-hero"><div class="container">
        <nav class="breadcrumbs" aria-label="Breadcrumb">{breadcrumb_html(crumbs)}</nav>
        <p class="eyebrow">{esc(page["label"])}</p>
        <h1>{esc(page["heading"])}</h1>
        <div class="guide-meta"><span>Quotes with sources</span><span>Updated {updated}</span></div>
        {school_figure(page.get("school"))}
      </div></header>
      <div class="container guide-layout">
        <article class="prose">{"".join(article)}</article>
        <aside class="guide-sidebar" aria-label="On this page"><nav class="toc"><strong>On this page</strong>{"".join(toc)}</nav></aside>
      </div>
      {related}
      {store_cta(f"question-{slug}", app_blocks[0], app_blocks[1])}
    </main>
    {footer(f"question-{slug}")}
  </body>
</html>
"""
    )


def questions_hub_page(questions: list[dict], questions_aeo: dict) -> str:
    data = json.loads((DATA / "philosophical-questions.json").read_text(encoding="utf-8"))
    sections = data["sections"]
    hub_aeo = questions_aeo["hub"]
    live_authors = set(INITIAL_AUTHORS)
    modified = max(
        [data.get("updated", HUB_MODIFIED), questions_aeo["updated"]] + [q["published"] for q in questions]
    )
    updated_label = date.fromisoformat(modified).strftime("%B %-d, %Y")
    by_slug = {page["slug"]: page for page in questions}
    for fact in hub_aeo["keyFacts"]:
        validate_question_links("questions-hub", fact["value"], by_slug)
    path = "/questions/"
    title = "28 Philosophical Questions to Think About, With Quotes | Philosophia"
    description = (
        "28 classic philosophical questions on meaning, ethics, knowledge, free will, and society. "
        "Each question pairs with an audited quote and its exact source work."
    )
    toc_links = ['<a href="#key-facts">Key facts</a>']
    prose_parts = [
        '<div class="answer-box"><p><strong>Short answer:</strong> Philosophical questions examine meaning, morality, truth, free will, and society—topics that facts alone cannot settle. Below are 28 classic questions grouped by branch, each paired with one audited quote and its exact work, followed by 9 sourced quote answers.</p></div>',
        key_facts_section(hub_aeo["keyFacts"], hub_aeo.get("overviewTitle", "Collection overview")),
    ]
    num = 0
    for sec_idx, sec in enumerate(sections):
        toc_links.append(f'<a href="#{esc(sec["id"])}">{esc(sec["title"])}</a>')
        prose_parts.append(f'<h2 id="{esc(sec["id"])}">{esc(sec["title"])}</h2>')
        prose_parts.append(f'<p>{esc(sec["intro"])}</p>')
        if sec.get("image"):
            prose_parts.append(
                f'<figure class="branch-figure"><img src="../assets/images/schools/{esc(sec["image"])}" '
                f'width="1000" height="400" alt="{esc(sec.get("imageAlt", sec["title"]))}" '
                f'loading="lazy" decoding="async"></figure>'
            )
        for item in sec["items"]:
            num += 1
            author = item["author"]
            if author in live_authors:
                author_html = f'<a href="../philosophers/{slugify(author)}.html">{esc(author)}</a>'
            else:
                author_html = esc(author)
            prose_parts.append(f'<h3>{num}. {esc(item["question"])}</h3>')
            prose_parts.append(f'<p>{esc(item["prompt"])}</p>')
            prose_parts.append(
                f'<blockquote class="pullquote">“{esc(item["quote"])}”'
                f'<cite>{author_html}, {esc(item["source"])}</cite></blockquote>'
            )
        if sec_idx == 2:
            prose_parts.append(
                '<div class="guide-callout"><p>New to these traditions? Follow our '
                '<a href="../guides/how-to-start-learning-philosophy.html">beginner philosophy guide</a>, '
                'browse the <a href="../schools/index.html">schools of philosophy</a>, or read one '
                'sourced quote each morning in Philosophia.</p></div>'
            )

    toc_links.append(f'<a href="#sourced-answers">{len(questions)} sourced quote answers</a>')
    toc_links.append('<a href="#faq">FAQ</a>')
    question_cards = "".join(
        f'<a class="library-card" href="{page["slug"]}.html"><span>{esc(page["label"])}</span>'
        f'<h2>{esc(page["heading"])}</h2><p>{esc(page["description"])}</p><small>Read the answer →</small></a>'
        for page in questions
    )
    item_list = [
        {
            "@type": "ListItem",
            "position": pos,
            "name": page["heading"],
            "url": f"{CANONICAL}/questions/{page['slug']}.html",
        }
        for pos, page in enumerate(questions, start=1)
    ]
    json_ld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "CollectionPage",
                "name": title,
                "description": description,
                "url": CANONICAL + path,
                "dateModified": modified,
                "inLanguage": "en-US",
                "isPartOf": {"@id": f"{CANONICAL}/#website"},
                "mainEntity": {
                    "@type": "ItemList",
                    "name": "Sourced Quote Answers",
                    "numberOfItems": len(questions),
                    "itemListElement": item_list,
                },
            },
            faq_json_ld(hub_aeo["faqs"]),
            breadcrumb_json([("Home", "/"), ("Philosophical questions", path)]),
        ],
    }
    return (
        head(
            title=title,
            description=description,
            canonical_path=path,
            page_type="website",
            json_ld=json_ld,
        )
        + f"""
  <body class="content-page">
    <a class="skip-link" href="#questions-content">Skip to philosophical questions</a>
    {nav("questions", "questions-index")}
    <main id="questions-content">
      <header class="guide-hero hub-hero"><div class="container">
        <nav class="breadcrumbs" aria-label="Breadcrumb">{breadcrumb_html([("Home", "/index.html"), ("Questions", path)])}</nav>
        <p class="eyebrow">Philosophical questions</p>
        <h1>{num} philosophical questions to think about</h1>
        <p class="lede">Big questions on meaning, ethics, truth, free will, and society—each paired with one audited quote and the exact work it comes from.</p>
        <div class="guide-meta"><span>{num} open questions</span><span>{len(questions)} sourced answers</span><span>Audited quotes</span><span>Updated {updated_label}</span></div>
      </div></header>
      <div class="container guide-layout">
        <article class="prose">{"".join(prose_parts)}</article>
        <aside class="guide-sidebar" aria-label="On this page"><nav class="toc"><strong>On this page</strong>{"".join(toc_links)}</nav></aside>
      </div>
      <section class="related-section" id="sourced-answers" aria-labelledby="sourced-answers-title"><div class="container">
        <p class="eyebrow">Quote checks and topic answers</p>
        <h2 id="sourced-answers-title">Sourced answers to specific quote questions</h2>
        <div class="library-grid">{question_cards}</div>
      </div></section>
      <section class="section section-tight hub-faq" id="faq" aria-labelledby="questions-faq-title"><div class="container">
        <p class="eyebrow">Questions FAQ</p>
        <h2 id="questions-faq-title">Frequently asked questions</h2>
        <div class="faq-list">{faq_items_html(hub_aeo["faqs"])}</div>
      </div></section>
      {store_cta("questions-index", "Keep one real philosophical thought in your day.", "Get one sourced quote each morning as a notification or widget, and explore 26 schools of philosophy in Philosophia.")}
    </main>
    {footer("questions-index")}
  </body>
</html>
"""
    )


def read_careers() -> dict:
    return json.loads((DATA / "careers.json").read_text(encoding="utf-8"))


STAR_ICON = (
    '<svg class="vacancy-icon" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">'
    '<path fill="currentColor" d="M8 1.2l2.06 4.18 4.61.67-3.34 3.25.79 4.59L8 11.72 3.88 13.89l.79-4.59-3.34-3.25 4.61-.67L8 1.2z"/>'
    "</svg>"
)
PIN_ICON = (
    '<svg class="vacancy-icon" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">'
    '<path fill="currentColor" d="M8 1.2A4.8 4.8 0 0 0 3.2 6c0 3.55 4.17 8.15 4.35 8.34a.6.6 0 0 0 .9 0C8.63 14.15 12.8 9.55 12.8 6A4.8 4.8 0 0 0 8 1.2zm0 6.5A1.7 1.7 0 1 1 8 4.3a1.7 1.7 0 0 1 0 3.4z"/>'
    "</svg>"
)


REMOTE_COUNTRIES = (
    "United States",
    "United Kingdom",
    "Canada",
    "Germany",
    "Poland",
    "Ukraine",
    "Netherlands",
    "France",
    "Spain",
    "Italy",
    "Romania",
    "Czechia",
    "Portugal",
    "Ireland",
)


def parse_job_salary(salary_text: str) -> dict | None:
    match = re.search(r"\$([\d,]+)\s*[–-]\s*\$([\d,]+)\s+per\s+(year|hour)\b", salary_text, re.I)
    if not match:
        return None
    min_val = int(match.group(1).replace(",", ""))
    max_val = int(match.group(2).replace(",", ""))
    unit = "YEAR" if match.group(3).lower() == "year" else "HOUR"
    return {
        "@type": "MonetaryAmount",
        "currency": "USD",
        "value": {
            "@type": "QuantitativeValue",
            "minValue": min_val,
            "maxValue": max_val,
            "unitText": unit,
        },
    }


def job_employment_types(fmt: str) -> list[str]:
    lower = fmt.lower()
    types = []
    if "part-time" in lower:
        types.append("PART_TIME")
    if any(word in lower for word in ("contract", "freelance", "project", "per-video", "per-release")):
        types.append("CONTRACTOR")
    return types or ["CONTRACTOR"]


def career_mailto(email: str, role_title: str | None = None) -> str:
    if role_title:
        subject = f"Application: {role_title} — CV"
        body = (
            "Hello,\n\n"
            f"Role: {role_title}\n"
            "Availability & expected rate: \n"
            "Portfolio / links: \n"
            "Short note: \n\n"
            "(Attach your CV before sending.)"
        )
    else:
        subject = "Open Application — CV"
        body = (
            "Hello,\n\n"
            "Role / specialty: \n"
            "Availability & expected rate: \n"
            "Portfolio / links: \n"
            "Short note: \n\n"
            "(Attach your CV before sending.)"
        )
    return f"mailto:{email}?subject={quote(subject)}&body={quote(body)}"


def filter_checkboxes(group: str, options: list[tuple[str, int]]) -> str:
    rows = []
    for value, count in options:
        rows.append(
            f'<label class="filter-option">'
            f'<input type="checkbox" data-career-filter="{esc(group)}" value="{esc(value)}">'
            f'<span class="filter-box" aria-hidden="true"></span>'
            f'<span class="filter-label">{esc(value)}</span>'
            f'<span class="filter-count">({count})</span>'
            f"</label>"
        )
    return "".join(rows)


def vacancy_meta_html(role: dict, include_format: bool = True) -> str:
    lines = []
    if role.get("level"):
        lines.append(f'<span>{STAR_ICON}{esc(role["level"])}</span>')
    loc_text = f'{role["location"]} · {role["format"]}' if include_format else role["location"]
    lines.append(f"<span>{PIN_ICON}{esc(loc_text)}</span>")
    return "".join(lines)


def careers_hub_page(careers_data: dict) -> str:
    email = careers_data["email"]
    updated = careers_data["updated"]
    roles = careers_data["roles"]
    categories = careers_data["categories"]
    path = "/careers/"
    title = f"Remote Tech, Mobile & Marketing Jobs ({len(roles)} Open Vacancies) | Philosophia"
    description = (
        f"Browse {len(roles)} remote freelance, project, and part-time vacancies across mobile engineering, "
        "web development, design, growth marketing, content, and QA. Transparent USD ranges; direct CV email."
    )

    cat_options = [(c, sum(1 for r in roles if r["category"] == c)) for c in categories]

    cards_html = []
    item_list = []
    for pos, role in enumerate(roles, start=1):
        search_blob = " ".join(
            [
                role["title"],
                role["category"],
                role.get("level", ""),
                role["format"],
                role["location"],
                " ".join(role["requirements"]),
            ]
        ).lower()
        cards_html.append(
            f'<a class="vacancy-card" href="{esc(role["slug"])}.html" '
            f'data-career-card '
            f'data-category="{esc(role["category"])}" '
            f'data-search="{esc(search_blob)}">'
            f'<div class="vacancy-top">'
            f'<span class="vacancy-cat">{esc(role["category"])}</span>'
            f'<h2>{esc(role["title"])}</h2>'
            f'<p class="vacancy-salary">{esc(role["salary"])}</p>'
            f"</div>"
            f'<div class="vacancy-foot">'
            f'<div class="vacancy-meta">{vacancy_meta_html(role, include_format=True)}</div>'
            f'<span class="vacancy-badge">{esc(role["badge"])}</span>'
            f"</div>"
            f"</a>"
        )
        item_list.append(
            {
                "@type": "ListItem",
                "position": pos,
                "name": role["title"],
                "url": f"{CANONICAL}/careers/{role['slug']}.html",
            }
        )

    general_mailto = career_mailto(email)
    hub_faqs = [
        (
            "Are all open vacancies 100% remote?",
            "Yes. Every listed role is 100% remote and asynchronous, open to specialists worldwide across freelance, project, contract, and part-time formats.",
        ),
        (
            "How are compensation ranges listed?",
            "Every vacancy displays a transparent USD compensation range based on European mid-market benchmarks (per year pro-rata, per hour, or per video).",
        ),
        (
            "How do I apply for an open role?",
            f"Open any vacancy page to review full requirements and send your CV, portfolio links, and expected rate directly to {email}.",
        ),
    ]
    hub_faq_html = "".join(
        f'<details class="faq-item"><summary>{esc(q)}</summary>'
        f'<div class="faq-answer"><p>{esc(a)}</p></div></details>'
        for q, a in hub_faqs
    )
    json_ld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "CollectionPage",
                "name": title,
                "description": description,
                "url": CANONICAL + path,
                "dateModified": updated,
                "inLanguage": "en-US",
                "isPartOf": {"@id": f"{CANONICAL}/#website"},
                "mainEntity": {
                    "@type": "ItemList",
                    "name": "Open Remote Vacancies",
                    "numberOfItems": len(roles),
                    "itemListElement": item_list,
                },
            },
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": q,
                        "acceptedAnswer": {"@type": "Answer", "text": a},
                    }
                    for q, a in hub_faqs
                ],
            },
            breadcrumb_json([("Home", "/"), ("Careers", path)]),
        ],
    }
    return (
        head(
            title=title,
            description=description,
            canonical_path=path,
            page_type="website",
            json_ld=json_ld,
        )
        + f"""
  <body class="content-page careers-page">
    <a class="skip-link" href="#careers-content">Skip to open vacancies</a>
    {nav("", "careers-index")}
    <main id="careers-content">
      <header class="guide-hero careers-hero"><div class="careers-wrap">
        <nav class="breadcrumbs" aria-label="Breadcrumb">{breadcrumb_html([("Home", "/index.html"), ("Careers", path)])}</nav>
        <p class="eyebrow">Careers</p>
        <h1>Open remote vacancies</h1>
        <p class="lede">{len(roles)} remote freelance, project, and part-time roles across mobile engineering, web, design, growth, content, and QA—with transparent USD ranges and direct CV email.</p>
      </div></header>

      <section class="careers-section" aria-label="Vacancies and filters">
        <div class="careers-wrap careers-board" data-careers-board>
          <aside class="careers-sidebar" aria-label="Filter vacancies">
            <details class="careers-filters-wrap" open data-careers-filters>
              <summary class="careers-filters-toggle">Filters</summary>
              <div class="careers-filters-body">
                <div class="filter-search">
                  <label class="visually-hidden" for="career-search">Search vacancies</label>
                  <input id="career-search" type="search" placeholder="Search role or skill…" autocomplete="off" data-career-search>
                </div>
                <fieldset class="filter-group">
                  <legend>Category</legend>
                  {filter_checkboxes("category", cat_options)}
                </fieldset>
                <button class="filter-reset" type="button" hidden data-career-reset>Clear all filters</button>
              </div>
            </details>
          </aside>

          <div class="careers-main">
            <div class="careers-toolbar">
              <p class="careers-count" data-career-count aria-live="polite">Showing <strong>{len(roles)}</strong> of {len(roles)} vacancies</p>
              <button class="filter-reset" type="button" hidden data-career-reset>Clear filters</button>
            </div>
            <div class="vacancy-grid" data-vacancy-grid>{"".join(cards_html)}</div>
            <div class="careers-empty cta-band" hidden data-careers-empty>
              <p class="eyebrow">No exact match</p>
              <h2>No vacancies match these filters.</h2>
              <p>Clear your filters to browse all {len(roles)} roles, or email your CV directly to <a class="text-link" href="{esc(general_mailto)}">{esc(email)}</a>.</p>
              <div class="career-actions">
                <button class="button" type="button" data-career-reset>Show all vacancies</button>
                <a class="button button-secondary" href="{esc(general_mailto)}">Send open application</a>
              </div>
            </div>

            <div class="cta-band careers-open-box">
              <p class="eyebrow">Open application</p>
              <h2>Don’t see your exact role?</h2>
              <p>Send your CV, links to past work, and expected rate to <a class="text-link" href="{esc(general_mailto)}">{esc(email)}</a>.</p>
              <div class="career-actions">
                <a class="button" href="{esc(general_mailto)}">Send CV by email</a>
                <button class="button button-secondary" type="button" data-copy-email="{esc(email)}">Copy email address</button>
              </div>
            </div>

            <section class="careers-faq" aria-labelledby="careers-faq-title">
              <p class="eyebrow">Hiring FAQ</p>
              <h2 id="careers-faq-title">Common questions</h2>
              <div class="faq-list">{hub_faq_html}</div>
            </section>
          </div>
        </div>
      </section>
    </main>
    {footer("careers-index")}
  </body>
</html>
"""
    )


def career_role_page(role: dict, careers_data: dict) -> str:
    email = careers_data["email"]
    updated = careers_data["updated"]
    roles = careers_data["roles"]
    offer_items = list(role.get("offer") or careers_data["defaultOffer"])
    if role["salary"].endswith("per year"):
        comp_line = f"Compensation: {role['salary']} (pro-rata for part-time or fixed-scope engagements)."
    else:
        comp_line = f"Compensation: {role['salary']}."
    offer_items = [comp_line] + offer_items
    slug = role["slug"]
    path = f"/careers/{slug}.html"
    title = f"{role['title']} — Remote ({role['salary']}) | Careers"
    level_prefix = f"{role['level']} level, " if role.get("level") else ""
    description = sentence_excerpt(
        f"Remote {role['title']} ({level_prefix}{role['salary']}, {role['format']}, {role['location']}). "
        f"{role['about']} Apply by email to {email}.",
        165,
    )
    role_mailto = career_mailto(email, role["title"])
    requirements_html = "".join(f"<li>{esc(item)}</li>" for item in role["requirements"])
    nice_to_have_html = "".join(f"<li>{esc(item)}</li>" for item in role["niceToHave"])
    responsibilities_html = "".join(f"<li>{esc(item)}</li>" for item in role["responsibilities"])
    offer_html = "".join(f"<li>{esc(item)}</li>" for item in offer_items)
    checklist_html = "".join(f"<li>{esc(item)}</li>" for item in role["applyChecklist"])

    hero_chips = []
    if role.get("level"):
        hero_chips.append(f'<span>{STAR_ICON}{esc(role["level"])}</span>')
    hero_chips.append(f'<span class="career-salary-chip">{esc(role["salary"])}</span>')
    hero_chips.append(f'<span>{PIN_ICON}{esc(role["location"])} · {esc(role["format"])}</span>')
    hero_chips.append(f'<span class="vacancy-badge">{esc(role["badge"])}</span>')

    facts_rows = [
        ("Role", role["title"]),
        ("Category", role["category"]),
    ]
    if role.get("level"):
        facts_rows.append(("Seniority", role["level"]))
    facts_rows.extend(
        [
            ("Compensation", role["salary"]),
            ("Work format", "100% Remote · Asynchronous"),
            ("Engagement", role["format"]),
            ("Location", role["location"]),
            ("Apply via email", email),
        ]
    )
    facts_html = "".join(
        f'<div><dt>{esc(label)}</dt><dd>'
        + (f'<a href="{esc(role_mailto)}">{esc(val)}</a>' if label == "Apply via email" else esc(val))
        + "</dd></div>"
        for label, val in facts_rows
    )

    role_faqs = [
        (
            f"Is the {role['title']} role 100% remote?",
            f"Yes. The {role['title']} position is 100% remote and asynchronous, open to candidates worldwide ({role['format']}).",
        ),
        (
            f"What is the compensation range for {role['title']}?",
            f"The listed compensation range is {role['salary']}"
            + (" (scaled pro-rata for part-time or project engagements)." if role["salary"].endswith("per year") else "."),
        ),
        (
            f"How do I apply for {role['title']}?",
            f"Send your CV, portfolio or work links, and availability directly to {email} with the role title in the subject line.",
        ),
    ]
    role_faq_html = "".join(
        f'<details class="faq-item"><summary>{esc(q)}</summary>'
        f'<div class="faq-answer"><p>{esc(a)}</p></div></details>'
        for q, a in role_faqs
    )

    other_roles = [candidate for candidate in roles if candidate["slug"] != slug]
    other_roles.sort(key=lambda candidate: (candidate["category"] != role["category"], candidate["title"]))
    related_cards = "".join(
        f'<a class="vacancy-card vacancy-card-compact" href="{esc(candidate["slug"])}.html">'
        f'<div class="vacancy-top"><span class="vacancy-cat">{esc(candidate["category"])}</span>'
        f'<h2>{esc(candidate["title"])}</h2>'
        f'<p class="vacancy-salary">{esc(candidate["salary"])}</p></div>'
        f'<div class="vacancy-foot"><div class="vacancy-meta">'
        f'{vacancy_meta_html(candidate, include_format=False)}'
        f'</div><span class="vacancy-badge">{esc(candidate["badge"])}</span></div></a>'
        for candidate in other_roles[:2]
    )

    job_description_html = (
        f"<p>{esc(role['about'])}</p>"
        f"<h3>Requirements</h3><ul>{requirements_html}</ul>"
        f"<h3>Nice to have</h3><ul>{nice_to_have_html}</ul>"
        f"<h3>Responsibilities</h3><ul>{responsibilities_html}</ul>"
        f"<h3>What we offer</h3><ul>{offer_html}</ul>"
    )
    job_posting = {
        "@type": "JobPosting",
        "title": role["title"],
        "description": job_description_html,
        "occupationalCategory": role["category"],
        "identifier": {
            "@type": "PropertyValue",
            "name": "Philosophia",
            "value": slug,
        },
        "datePosted": updated,
        "validThrough": "2027-06-13T23:59:59Z",
        "employmentType": job_employment_types(role["format"]),
        "hiringOrganization": {
            "@type": "Organization",
            "name": "Philosophia",
            "sameAs": f"{CANONICAL}/",
            "logo": f"{CANONICAL}/assets/app-store/originals/app-icon.png",
        },
        "jobLocationType": "TELECOMMUTE",
        "applicantLocationRequirements": [
            {"@type": "Country", "name": country} for country in REMOTE_COUNTRIES
        ],
        "directApply": True,
    }
    base_salary = parse_job_salary(role["salary"])
    if base_salary:
        job_posting["baseSalary"] = base_salary

    json_ld = {
        "@context": "https://schema.org",
        "@graph": [
            job_posting,
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": q,
                        "acceptedAnswer": {"@type": "Answer", "text": a},
                    }
                    for q, a in role_faqs
                ],
            },
            {
                "@type": "WebPage",
                "name": role["title"],
                "description": description,
                "url": CANONICAL + path,
                "dateModified": updated,
                "inLanguage": "en-US",
                "isPartOf": {"@id": f"{CANONICAL}/#website"},
            },
            breadcrumb_json([("Home", "/"), ("Careers", "/careers/"), (role["shortTitle"], path)]),
        ],
    }
    crumbs = [("Home", "/index.html"), ("Careers", "/careers/index.html"), (role["shortTitle"], path)]
    summary_level = f" ({role['level']} level)" if role.get("level") else ""
    return (
        head(
            title=title,
            description=description,
            canonical_path=path,
            page_type="website",
            json_ld=json_ld,
        )
        + f"""
  <body class="content-page career-detail-page">
    <a class="skip-link" href="#career-content">Skip to vacancy details</a>
    {nav("", f"career-{slug}")}
    <main id="career-content">
      <header class="guide-hero"><div class="container">
        <nav class="breadcrumbs" aria-label="Breadcrumb">{breadcrumb_html(crumbs)}</nav>
        <p class="eyebrow">{esc(role["category"])}</p>
        <h1>{esc(role["title"])}</h1>
        <div class="guide-meta career-meta-chips">{"".join(hero_chips)}</div>
        <div class="career-actions">
          <a class="button" href="#apply">Apply for this role</a>
          <a class="button button-secondary" href="index.html">All open vacancies</a>
        </div>
      </div></header>
      <div class="container guide-layout">
        <article class="prose">
          <div class="answer-box"><p><strong>Summary:</strong> Remote {esc(role["title"])}{esc(summary_level)} · {esc(role["salary"])} · {esc(role["format"])} · {esc(role["location"])}. Send your CV directly to <a href="{esc(role_mailto)}">{esc(email)}</a>.</p></div>

          <h2 id="about">About the role</h2>
          <p>{esc(role["about"])}</p>

          <section class="source-lens" id="key-facts" aria-labelledby="key-facts-title">
            <div><p class="eyebrow">Key details</p><h2 id="key-facts-title">Role overview</h2></div>
            <dl>{facts_html}</dl>
          </section>

          <h2 id="requirements">Requirements</h2>
          <ul>{requirements_html}</ul>

          <h2 id="nice-to-have">Nice to have</h2>
          <ul>{nice_to_have_html}</ul>

          <h2 id="responsibilities">Responsibilities</h2>
          <ul>{responsibilities_html}</ul>

          <h2 id="offer">What we offer</h2>
          <ul>{offer_html}</ul>

          <h2 id="faq">Role FAQ</h2>
          <div class="faq-list">{role_faq_html}</div>

          <h2 id="apply">How to apply</h2>
          <p>Send your CV by email to <a href="{esc(role_mailto)}">{esc(email)}</a>. Including these details helps us review faster:</p>
          <ul>{checklist_html}</ul>
          <div class="cta-band career-apply-box">
            <p class="eyebrow">Direct email</p>
            <p>Email your CV to <strong>{esc(email)}</strong> with the role title in the subject line.</p>
            <div class="career-actions">
              <a class="button" href="{esc(role_mailto)}">Send CV by email</a>
              <button class="button button-secondary" type="button" data-copy-email="{esc(email)}">Copy email address</button>
            </div>
          </div>
        </article>
        <aside class="guide-sidebar" aria-label="On this page"><nav class="toc"><strong>On this page</strong><a href="#about">About the role</a><a href="#key-facts">Role overview</a><a href="#requirements">Requirements</a><a href="#nice-to-have">Nice to have</a><a href="#responsibilities">Responsibilities</a><a href="#offer">What we offer</a><a href="#faq">Role FAQ</a><a href="#apply">How to apply</a></nav></aside>
      </div>
      <section class="related-section" aria-labelledby="other-roles-title"><div class="container">
        <p class="eyebrow">More vacancies</p>
        <h2 id="other-roles-title">Other open vacancies</h2>
        <div class="vacancy-grid">{related_cards}</div>
        <p class="career-back-link"><a class="text-link" href="index.html">← Browse all {len(roles)} open vacancies</a></p>
      </div></section>
    </main>
    {footer(f"career-{slug}")}
  </body>
</html>
"""
    )


def generate(
    requested_date: date,
    rows: list[dict],
    philosophers: dict[str, dict],
    philosophies: dict[str, dict],
    author_school: dict[str, str],
) -> tuple[int, int, int, int]:
    queue = rank_queue(rows)
    questions = read_questions()
    questions_aeo = read_questions_aeo()
    careers_data = read_careers()
    manifest = load_or_create_manifest(queue, requested_date)
    identifiers, publication_dates = published_ids(manifest, requested_date)
    by_id = {row["id"]: row for row in rows}
    published = [by_id[identifier] for identifier in identifiers if identifier in by_id]
    slugs = quote_slug_map(rows)
    generated_dirs = ("quotes", "philosophers", "works", "schools", "topics", "questions", "careers")
    for directory in generated_dirs:
        destination = SITE / directory
        destination.mkdir(parents=True, exist_ok=True)
        for old_page in destination.glob("*.html"):
            old_page.unlink()

    quote_cards = "".join(
        quote_card(row, link_to_author=True) for row in sorted(
            published, key=lambda candidate: (-candidate["likeCount"], candidate["author"])
        )
    )
    (SITE / "quotes" / "index.html").write_text(
        collection_page(
            section="quotes",
            title="Sourced Philosophy Quotes Library | Philosophia",
            description=(
                "Browse sourced philosophy quotes by author, work, school, and topic. "
                "Each quote keeps its author and catalog source visible."
            ),
            eyebrow="Source Lens library",
            heading="Philosophy quotes worth following to the source.",
            lede=(
                "Begin with a memorable line, inspect its catalog attribution, "
                "and continue into the thinker, work, school, or topic behind it."
            ),
            cards=quote_cards,
            count_label=f"{len(published)} sourced quotes",
            modified=HUB_MODIFIED,
        ),
        encoding="utf-8",
    )

    by_author: dict[str, list[dict]] = defaultdict(list)
    for row in published:
        by_author[row["author"]].append(row)

    author_cards = []
    for author in INITIAL_AUTHORS:
        profile = philosophers[author]
        author_slug = slugify(author)
        author_quotes = sorted(
            by_author[author], key=lambda candidate: (-candidate["likeCount"], candidate["text"])
        )
        school = find_school(author, author_school)
        biography_html = "".join(
            f"<p>{esc(block)}</p>"
            for block in safe_editorial_paragraphs(profile["biography"])
        )
        links = [
            '<a class="detail-chip" href="../quotes/index.html">Quote library</a>',
        ]
        if school:
            links.append(
                f'<a class="detail-chip" href="../schools/{slugify(school)}.html">{esc(school)}</a>'
            )
        article_html = f"""
          <div class="answer-box"><p>{esc(sentence_excerpt(profile["biography"], 320))}</p></div>
          <div class="detail-chips">{''.join(links)}</div>
          <h2 id="life-and-work">Life, work, and philosophical context</h2>
          {biography_html}
          <h2 id="read-carefully">How to read {esc(author)} quotes carefully</h2>
          <p>Start with the source label attached to each record. Locate the complete work, identify the speaker and surrounding argument, and compare translations where wording differs. A quotation can introduce a question; it cannot replace the text that gives the question its shape.</p>
          <p>Save passages by theme rather than by fame. A focused collection makes agreements, tensions, and repeated concepts easier to see than one undifferentiated list of favorites.</p>"""
        (SITE / "philosophers" / f"{author_slug}.html").write_text(
            hub_page(
                section="philosophers",
                slug=author_slug,
                title=f"{author} Quotes, Biography, and Sources | Philosophia",
                description=sentence_excerpt(
                    f"Explore {author} quotes with source labels, a detailed biography, "
                    "historical context, reflection prompts, and links to related philosophy.",
                    176,
                ),
                eyebrow="Philosopher profile",
                heading=f"{author}: quotes, life, and sources",
                lede=sentence_excerpt(profile["biography"], 300),
                article_html=article_html
                + guide_links("philosophers", author_slug)
                + question_links(questions, "philosophers", author_slug),
                quote_rows=author_quotes,
                published_date="2026-07-23",
                modified_date=HUB_MODIFIED,
                portrait_html=portrait(author, "avatar avatar-large", 112, f"Portrait of {author}", "eager"),
            ),
            encoding="utf-8",
        )
        author_cards.append(
            f"""<a class="library-card" href="{author_slug}.html">{portrait(author, size=44)}<span>Philosopher</span><h2>{esc(author)}</h2><p>{esc(sentence_excerpt(profile["biography"], 150))}</p><small>{len(author_quotes)} published quotes →</small></a>"""
        )

    (SITE / "philosophers" / "index.html").write_text(
        collection_page(
            section="philosophers",
            title="Philosophers: Biographies, Quotes, and Sources | Philosophia",
            description=(
                "Explore 15 philosopher profiles with detailed biographies, source-aware "
                "quote collections, schools of thought, and practical reading prompts."
            ),
            eyebrow="People behind the ideas",
            heading="Philosophers",
            lede=(
                "Meet the thinkers behind the quotations. Each profile connects biography, "
                "philosophical context, source labels, and the passages published in this library."
            ),
            cards="".join(author_cards),
            count_label=f"{len(INITIAL_AUTHORS)} philosopher hubs",
            modified=HUB_MODIFIED,
        ),
        encoding="utf-8",
    )

    work_cards = []
    for work_slug, work in WORKS.items():
        work_quotes = [
            row for row in published
            if row["author"] == work["author"]
            and any(row["source"].casefold().startswith(match.casefold()) for match in work["match"])
        ]
        work_quotes.sort(key=lambda candidate: (-candidate["likeCount"], candidate["text"]))
        article_html = f"""
          <div class="answer-box"><p>{esc(work["intro"])}</p></div>
          <h2 id="source-lens">How to use the Source Lens</h2>
          <p>Source labels in the public catalog identify the work, and some identify a book or section. They do not identify an edition, translator, or page. Use the label as a locator, then verify the wording and context in the edition you actually cite.</p>
          <ol><li>Open the complete work and locate the passage or nearest matching formulation.</li><li>Read the surrounding chapter, letter, or exchange.</li><li>Record the translator, edition, and stable section number before sharing it as a quotation.</li></ol>
          <h2 id="read-in-app">Build a work-based collection</h2>
          <p>Save these passages together in Philosophia, then group your notes by recurring question rather than by how motivational a sentence sounds. A work-based collection helps a reader see development, disagreement, and qualification across multiple passages.</p>"""
        (SITE / "works" / f"{work_slug}.html").write_text(
            hub_page(
                section="works",
                slug=work_slug,
                title=f"{work['name']} Quotes by {work['author']} | Philosophia",
                description=work["description"],
                eyebrow="Work and source hub",
                heading=f"{work['name']} quotes",
                lede=work["intro"],
                article_html=article_html
                + guide_links("works", work_slug)
                + question_links(questions, "works", work_slug),
                quote_rows=work_quotes,
                published_date="2026-07-23",
                modified_date=HUB_MODIFIED,
            ),
            encoding="utf-8",
        )
        work_cards.append(
            f"""<a class="library-card" href="{work_slug}.html"><span>Primary work</span><h2>{esc(work["name"])}</h2><p>{esc(work["description"])}</p><small>{len(work_quotes)} published quotes →</small></a>"""
        )

    (SITE / "works" / "index.html").write_text(
        collection_page(
            section="works",
            title="Philosophy Works and Sourced Quote Collections | Philosophia",
            description=(
                "Browse philosophy quote collections by work, including Meditations, Republic, "
                "the Enchiridion, Letters from a Stoic, and Nicomachean Ethics."
            ),
            eyebrow="Follow the citation",
            heading="Works",
            lede=(
                "Move from isolated quotations to the books, dialogues, letters, and handbooks "
                "that give them context."
            ),
            cards="".join(work_cards),
            count_label=f"{len(WORKS)} work hubs",
            modified=HUB_MODIFIED,
        ),
        encoding="utf-8",
    )

    school_cards = []
    for school_name in SCHOOL_NAMES:
        school = philosophies[school_name]
        school_slug = slugify(school_name)
        related_authors = set(school["authors"])
        school_quotes = [row for row in published if row["author"] in related_authors]
        school_quotes.sort(key=lambda candidate: (-candidate["likeCount"], candidate["author"]))
        description_blocks = safe_editorial_paragraphs(school["description"])
        article_html = f"""
          <div class="answer-box"><p>{esc(school["synopsis"])}</p></div>
          <h2 id="overview">What is {esc(school_name)}?</h2>
          {''.join(f"<p>{esc(block)}</p>" for block in description_blocks)}
          <h2 id="read-school">Read across the school</h2>
          <p>No school is reducible to one modern slogan. Compare passages from its associated thinkers, note historical differences, and use the linked source records to continue into complete texts.</p>"""
        (SITE / "schools" / f"{school_slug}.html").write_text(
            hub_page(
                section="schools",
                slug=school_slug,
                title=f"{school_name}: Ideas, Philosophers, and Quotes | Philosophia",
                description=sentence_excerpt(
                    f"Learn about {school_name}, its core ideas and philosophers, then explore "
                    "source-aware quotes with practical reading prompts.",
                    176,
                ),
                eyebrow="School of thought",
                heading=f"{school_name}: ideas and quotes",
                lede=school["synopsis"],
                article_html=article_html
                + guide_links("schools", school_slug)
                + question_links(questions, "schools", school_slug),
                quote_rows=school_quotes,
                published_date="2026-07-23",
                modified_date=HUB_MODIFIED,
                figure_html=school_figure(school_name),
            ),
            encoding="utf-8",
        )
        school_cards.append(
            f"""<a class="library-card" href="{school_slug}.html"><span>School of thought</span><h2>{esc(school_name)}</h2><p>{esc(school["synopsis"])}</p><small>{len(school_quotes)} published quotes →</small></a>"""
        )

    (SITE / "schools" / "index.html").write_text(
        collection_page(
            section="schools",
            title="Schools of Philosophy: Ideas, Thinkers, and Quotes | Philosophia",
            description=(
                "Explore Stoicism, Platonism, Aristotelianism, Existentialism, Rationalism, "
                "and Taoism through clear overviews, thinkers, and sourced quotes."
            ),
            eyebrow="Traditions and debates",
            heading="Schools of philosophy",
            lede=(
                "Use each school as a map, not a label. Read its history, meet related thinkers, "
                "and compare source-aware quotations across a shared tradition."
            ),
            cards="".join(school_cards),
            count_label=f"{len(SCHOOL_NAMES)} school hubs",
            modified=HUB_MODIFIED,
        ),
        encoding="utf-8",
    )

    topic_cards = []
    for topic_slug, topic in TOPICS.items():
        topic_quotes = [
            row for row in published if classify_topic(row["text"]) == topic_slug
        ]
        topic_quotes.sort(key=lambda candidate: (-candidate["likeCount"], candidate["author"]))
        article_html = f"""
          <div class="answer-box"><p>{esc(topic["lens"])}</p></div>
          <h2 id="read-theme">How to read quotes on this theme</h2>
          <p>Begin by identifying what the author means by the central term. Philosophers may use the same word for different questions, and a translation may conceal that difference. The source attached to each record is the route to the surrounding argument.</p>
          <ol>{''.join(f"<li>{esc(step)}</li>" for step in topic["steps"])}</ol>
          <h2 id="compare">Compare, do not merely collect</h2>
          <p>Save two passages that agree and one that resists them. Write down the disagreement in your own words. A useful thematic collection should make thought more precise, not simply make every author sound alike.</p>"""
        (SITE / "topics" / f"{topic_slug}.html").write_text(
            hub_page(
                section="topics",
                slug=topic_slug,
                title=f"{topic['name']} Philosophy Quotes With Sources | Philosophia",
                description=topic["description"],
                eyebrow="Philosophy topic",
                heading=f"Philosophy quotes about {topic['name'].lower()}",
                lede=topic["description"],
                article_html=article_html
                + guide_links("topics", topic_slug)
                + question_links(questions, "topics", topic_slug),
                quote_rows=topic_quotes,
                published_date="2026-07-23",
                modified_date=HUB_MODIFIED,
            ),
            encoding="utf-8",
        )
        topic_cards.append(
            f"""<a class="library-card" href="{topic_slug}.html"><span>Topic</span><h2>{esc(topic["name"])}</h2><p>{esc(topic["description"])}</p><small>{len(topic_quotes)} published quotes →</small></a>"""
        )

    (SITE / "topics" / "index.html").write_text(
        collection_page(
            section="topics",
            title="Philosophy Quotes by Topic, With Sources | Philosophia",
            description=(
                "Browse source-aware philosophy quotes about resilience, self-knowledge, virtue, "
                "happiness, meaning, judgment, courage, and character."
            ),
            eyebrow="Questions that cross traditions",
            heading="Philosophy quote topics",
            lede=(
                "Compare how different thinkers approach the same human question, while keeping "
                "each quote connected to its author and catalog source."
            ),
            cards="".join(topic_cards),
            count_label=f"{len(TOPICS)} topic hubs",
            modified=HUB_MODIFIED,
        ),
        encoding="utf-8",
    )

    for page in questions:
        (SITE / "questions" / f"{page['slug']}.html").write_text(
            question_page(page, questions, questions_aeo), encoding="utf-8"
        )
    (SITE / "questions" / "index.html").write_text(
        questions_hub_page(questions, questions_aeo),
        encoding="utf-8",
    )

    for role in careers_data["roles"]:
        (SITE / "careers" / f"{role['slug']}.html").write_text(
            career_role_page(role, careers_data),
            encoding="utf-8",
        )
    (SITE / "careers" / "index.html").write_text(
        careers_hub_page(careers_data),
        encoding="utf-8",
    )

    release_summary = {
        "generatedAt": requested_date.isoformat(),
        "publishedQuoteCount": len(published),
        "hubCount": len(INITIAL_AUTHORS) + len(WORKS) + len(SCHOOL_NAMES) + len(TOPICS),
        "quoteIds": [row["id"] for row in published],
        "quotePages": [],
        "manualBatchSize": manifest["monthlyBatchSize"],
        "catalogQuoteCount": len(rows),
    }
    (SITE / "assets" / "data").mkdir(parents=True, exist_ok=True)
    (SITE / "assets" / "data" / "quote-library.json").write_text(
        json.dumps(release_summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return len(published), release_summary["hubCount"], len(questions), len(careers_data["roles"])


def write_sitemap(today: date) -> int:
    canonical_pattern = re.compile(r'<link rel="canonical" href="([^"]+)"')
    modified_pattern = re.compile(r'"dateModified"\s*:\s*"(\d{4}-\d{2}-\d{2})"')
    noindex_pattern = re.compile(r'<meta\s+name="robots"\s+content="[^"]*noindex', re.I)
    urls = []
    for page in sorted(SITE.rglob("*.html")):
        text = page.read_text(encoding="utf-8")
        if noindex_pattern.search(text):
            continue
        match = canonical_pattern.search(text)
        if match:
            # A page that changed after the release date gives its own date.
            modified_dates = modified_pattern.findall(text)
            urls.append((match.group(1), max([today.isoformat(), *modified_dates])))
    entries = "\n".join(
        f"  <url><loc>{esc(url)}</loc><lastmod>{lastmod}</lastmod></url>" for url, lastmod in urls
    )
    sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{entries}\n"
        "</urlset>\n"
    )
    (SITE / "sitemap.xml").write_text(sitemap, encoding="utf-8")
    return len(urls)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--publish-due",
        metavar="YYYY-MM-DD",
        default=date.today().isoformat(),
        help="Generate every batch due on or before this date (default: today).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    requested_date = date.fromisoformat(args.publish_due)
    rows, philosophers, philosophies, author_school = read_data()
    quote_count, hub_count, question_count, career_count = generate(
        requested_date, rows, philosophers, philosophies, author_school
    )
    sitemap_count = write_sitemap(requested_date)
    print(
        f"Generated {quote_count} sourced quotes (in hubs/library), {hub_count} editorial hubs, {question_count} question pages, "
        f"{career_count} career pages (+ index), 6 collection indexes, and a {sitemap_count}-URL sitemap."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
