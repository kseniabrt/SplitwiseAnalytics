"""Three-level categorization of item descriptions.

Resolution order for every *unique* description:

1. category memory (``output/category_memory.json``): user corrections first,
   then cached AI answers, so nothing is sent to the AI twice;
2. offline keyword rules (``config.KEYWORD_RULES``);
3. on demand, the Claude API (``categorize_with_ai``).

PRIVACY: only the description strings are ever sent to the AI, deduplicated.
No dates, amounts, participants, currency or row counts leave the machine.
"""
from __future__ import annotations

import json
import re
import threading
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Callable, Iterable

import pandas as pd

from . import config


@dataclass
class Categorization:
    main: str
    sub: str
    item: str
    confidence: str  # "high" | "low"
    source: str      # "user" | "ai" | "rules" | "none"


def normalize(description: str) -> str:
    """Key used for memory lookups: lowercase, collapsed whitespace."""
    return re.sub(r"\s+", " ", str(description)).strip().lower()


def clean_item_name(description: str) -> str:
    text = re.sub(r"\s+", " ", str(description)).strip()
    return text[:1].upper() + text[1:] if text else text


# --------------------------------------------------------------------------- taxonomy
class Taxonomy:
    """Default categories (config) + user-added ones (output/custom_categories.json)."""

    def __init__(self, path: Path | None = None):
        self.path = path
        self.custom: dict[str, list[str]] = {}
        if path and path.exists():
            self.custom = json.loads(path.read_text(encoding="utf-8"))

    def as_dict(self) -> dict[str, list[str]]:
        merged = {k: list(v) for k, v in config.DEFAULT_CATEGORIES.items()}
        for main, subs in self.custom.items():
            merged.setdefault(main, [])
            for s in subs:
                if s not in merged[main]:
                    merged[main].append(s)
        return merged

    def add(self, main: str, sub: str = "") -> None:
        main, sub = main.strip(), sub.strip()
        if not main:
            raise ValueError("Category name is required")
        if main in self.as_dict() and sub in self.as_dict()[main]:
            return
        self.custom.setdefault(main, [])
        if sub not in self.custom[main]:
            self.custom[main].append(sub)
        self._save()

    def paths(self) -> list[str]:
        """'Main' or 'Main/Sub' strings - used as the AI's allowed answers."""
        return [m if s == "" else f"{m}/{s}" for m, subs in self.as_dict().items() for s in (subs or [""])]

    def _save(self) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.custom, ensure_ascii=False, indent=2), encoding="utf-8")


# --------------------------------------------------------------------------- memory
class CategoryMemory:
    """Persistent description -> categorization mapping (user + cached AI)."""

    def __init__(self, path: Path | None = None):
        self.path = path
        self._lock = threading.Lock()
        self.entries: dict[str, dict] = {}
        if path and path.exists():
            self.entries = json.loads(path.read_text(encoding="utf-8"))

    def get(self, description: str) -> Categorization | None:
        e = self.entries.get(normalize(description))
        return Categorization(**e) if e else None

    def put(self, description: str, cat: Categorization, save: bool = True) -> None:
        key = normalize(description)
        existing = self.entries.get(key)
        # Never let an AI answer overwrite a user decision.
        if existing and existing["source"] == "user" and cat.source != "user":
            return
        with self._lock:
            self.entries[key] = asdict(cat)
        if save:
            self.save()

    def save(self) -> None:
        if not self.path:
            return
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.entries, ensure_ascii=False, indent=1), encoding="utf-8")


# --------------------------------------------------------------------------- rules
def _compile_rules():
    compiled = []
    for main, sub, item, keywords in config.KEYWORD_RULES:
        for kw in keywords:
            kw_clean = kw.strip().lower()
            if len(kw_clean) <= 3:  # short keywords must be whole words ("פז", "ace", "bus")
                pattern = re.compile(rf"(?<!\w){re.escape(kw_clean)}(?!\w)")
            else:
                pattern = re.compile(re.escape(kw_clean))
            compiled.append((len(kw_clean), pattern, main, sub, item))
    # Longest keyword wins: "סופרפארם" (pharmacy) beats "סופר" (supermarket).
    compiled.sort(key=lambda r: -r[0])
    return compiled


_RULES = _compile_rules()
# Fuzzy pass only uses named items (merchants/brands) with long-enough keywords,
# so generic words like "חלב" never fuzzy-match.
_FUZZY = [(len(kw.strip()), None, main, sub, item, kw.strip().lower())
          for main, sub, item, kws in config.KEYWORD_RULES if item
          for kw in kws if len(kw.strip()) >= config.FUZZY_MIN_KEYWORD_LEN]


def _fuzzy_rule(text: str):
    """Best rule whose keyword is *almost* in the text (typos), or None.

    Compares each keyword with every same-length run of words in the text,
    with and without spaces ("1/2חינם" ~ "1/2 חינם").
    """
    words = text.split()
    best, best_ratio = None, config.FUZZY_MIN_RATIO
    for length, _, main, sub, item, kw in _FUZZY:
        n = len(kw.split())
        windows = {" ".join(words[i:i + n]) for i in range(max(1, len(words) - n + 1))} | {text}
        for w in windows:
            ratio = max(SequenceMatcher(None, kw, w).ratio(),
                        SequenceMatcher(None, kw.replace(" ", ""), w.replace(" ", "")).ratio())
            if ratio > best_ratio or (ratio == best_ratio and best is None):
                best, best_ratio = (main, sub, item), ratio
    return best


def categorize_by_rules(description: str) -> Categorization:
    text = normalize(description)
    for _, pattern, main, sub, item in _RULES:
        if pattern.search(text):
            return Categorization(main, sub, item or clean_item_name(description), "high", "rules")
    fuzzy = _fuzzy_rule(text)
    if fuzzy:
        main, sub, item = fuzzy
        return Categorization(main, sub, item or clean_item_name(description), "low", "rules")
    return Categorization(config.UNCATEGORIZED, "", clean_item_name(description), "low", "none")


def categorize_one(description: str, memory: CategoryMemory | None) -> Categorization:
    if memory is not None:
        remembered = memory.get(description)
        if remembered:
            return remembered
    return categorize_by_rules(description)


def apply_categories(df: pd.DataFrame, memory: CategoryMemory | None,
                     only_missing: bool = False) -> pd.DataFrame:
    """Fill MainCategory/SubCategory/Item/Confidence/CategorySource in place.

    Rows whose category was set by the user in this dataset are kept as-is.
    """
    cache: dict[str, Categorization] = {}
    for idx, row in df.iterrows():
        if row["CategorySource"] == "user":
            continue
        if only_missing and row["MainCategory"]:
            continue
        key = normalize(row["Description"])
        if key not in cache:
            cache[key] = categorize_one(row["Description"], memory)
        c = cache[key]
        df.at[idx, "MainCategory"], df.at[idx, "SubCategory"], df.at[idx, "Item"] = c.main, c.sub, c.item
        df.at[idx, "Confidence"], df.at[idx, "CategorySource"] = c.confidence, c.source
    return df


# --------------------------------------------------------------------------- AI (Claude)
AI_SYSTEM_PROMPT = """You categorize household expense descriptions from a shared-expenses app \
used by a household in Israel. Descriptions are short, in Hebrew or English, typed quickly on a phone.

Read each one as an Israeli would:
- Most are names of Israeli businesses (supermarket and grocery chains, bakeries, cafes, \
restaurant chains, pharmacies, home and clothing stores), often shortened to the first word \
of the name: "ניצת" = ניצת הדובדבן (Nitzat HaDuvdevan, a grocery chain), "טרנזיט" = Transit \
(a restaurant), "שייק" = a shake bar (restaurant), "קוק&בייק" = Cook & Bake (kitchen/baking store).
- Expect typos of one or two letters, often letters that sound or look alike \
(ח/י, כ/ק, ט/ת, ם/ן): "חצי יינן" = חצי חינם (Hatzi Hinam), "הום בנטר" = הום סנטר.
- English may be a transliteration or abbreviation: "stop mrt" = Stop Market, \
"alixprs" = AliExpress, "yoch" = Yochananof, "delek" = fuel.
- Plain product words (חלב, לחם, eggs) are groceries.

For each description return:
- path: one of the allowed category paths, exactly as written. Use "Other" only if nothing fits.
- item: a short canonical name for the business / brand / repetitive item, so different \
spellings of the same thing get the same name. Use the business's well-known English name \
when it has one (e.g. "Hatzi Hinam", "Nitzat HaDuvdevan", "Super-Pharm"); otherwise keep a \
cleaned version of the original wording (Hebrew stays Hebrew).
- confident: true when you recognize the business or the meaning is clear; false when you \
are guessing (unknown name, ambiguous word, unclear abbreviation).

Return one result per input id."""


def _ai_schema(paths: list[str]) -> dict:
    return {
        "type": "object",
        "properties": {
            "results": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "integer"},
                        "path": {"type": "string", "enum": paths},
                        "item": {"type": "string"},
                        "confident": {"type": "boolean"},
                    },
                    "required": ["id", "path", "item", "confident"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["results"],
        "additionalProperties": False,
    }


class AIError(RuntimeError):
    pass


NO_CREDENTIALS_MSG = ("No Claude API key for this session. Paste your key in the AI dialog (create one at "
                      "https://platform.claude.com/keys/api-keys); it is kept in memory only.")


def credentials_available() -> bool:
    """Best-effort check (no network): an env credential or an `ant auth login` profile on disk."""
    import os
    if any(os.environ.get(v) for v in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE")):
        return True
    dirs = [Path(os.environ["ANTHROPIC_CONFIG_DIR"])] if os.environ.get("ANTHROPIC_CONFIG_DIR") else []
    if os.environ.get("APPDATA"):
        dirs.append(Path(os.environ["APPDATA"]) / "Anthropic")
    dirs.append(Path.home() / ".config" / "anthropic")
    return any((d / "credentials").is_dir() and any((d / "credentials").iterdir()) for d in dirs)


def default_ai_client(api_key: str | None = None):
    """Claude client. A session key (kept in memory only) wins over environment credentials."""
    try:
        import anthropic
    except ImportError as exc:  # pragma: no cover
        raise AIError("The 'anthropic' package is not installed (pip install -r requirements.txt).") from exc
    return anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()


def build_user_message(descriptions: list[str], paths: list[str]) -> str:
    """The only content sent to any AI: allowed category paths + numbered description strings."""
    numbered = "\n".join(f"{i}: {d}" for i, d in enumerate(descriptions))
    return "Allowed category paths:\n" + "\n".join(paths) + "\n\nDescriptions (id: text):\n" + numbered


def _ask_claude(client, descriptions: list[str], paths: list[str]) -> dict[int, dict]:
    """One request: a numbered list of description strings -> {id: result}."""
    import anthropic

    user_msg = build_user_message(descriptions, paths)
    try:
        response = client.beta.messages.create(
            model=config.AI_MODEL,
            max_tokens=config.AI_MAX_TOKENS,
            system=AI_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_msg}],
            output_config={"effort": config.AI_EFFORT,
                           "format": {"type": "json_schema", "schema": _ai_schema(paths)}},
            # Server-side fallback: if the model declines, the API retries on a
            # recommended fallback model inside the same call.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError as exc:
        raise AIError("Claude rejected the API key. Check the key, then click Forget key and paste it again.") from exc
    except anthropic.RateLimitError as exc:
        raise AIError("Claude API rate limit reached; try again in a minute.") from exc
    except anthropic.APIStatusError as exc:
        raise AIError(f"Claude API error ({exc.status_code}): {exc.message}") from exc
    except anthropic.APIConnectionError as exc:
        raise AIError("Could not reach the Claude API (network error).") from exc
    except TypeError as exc:  # raised by the SDK when no credential is configured
        if "authentication" in str(exc).lower():
            raise AIError(NO_CREDENTIALS_MSG) from exc
        raise

    if response.stop_reason == "refusal":
        raise AIError("The model declined to categorize this batch.")
    if response.stop_reason == "max_tokens":
        raise AIError("AI response was truncated; lower AI_BATCH_SIZE in config.py.")
    text = next((b.text for b in response.content if b.type == "text"), "")
    data = json.loads(text)
    return {r["id"]: r for r in data["results"]}


def categorize_with_ai(descriptions: Iterable[str], taxonomy: Taxonomy, memory: CategoryMemory,
                       client=None, ask: Callable | None = None,
                       progress: Callable[[int, int], None] | None = None) -> dict[str, Categorization]:
    """Categorize unique descriptions with Claude, batch by batch, caching in memory.

    ``ask`` can be injected for tests: ask(client, descriptions, paths) -> {id: result}.
    """
    ask = ask or _ask_claude
    unique = list(dict.fromkeys(d.strip() for d in descriptions if str(d).strip()))
    if not unique:
        return {}
    client = client if client is not None else default_ai_client()
    paths = taxonomy.paths()
    results: dict[str, Categorization] = {}
    size = config.AI_BATCH_SIZE
    for start in range(0, len(unique), size):
        batch = unique[start:start + size]
        answers = ask(client, batch, paths)
        for i, desc in enumerate(batch):
            a = answers.get(i)
            if not a:
                continue
            main, _, sub = a["path"].partition("/")
            cat = Categorization(main, sub, a["item"].strip() or clean_item_name(desc),
                                 "high" if a["confident"] else "low", "ai")
            results[desc] = cat
            memory.put(desc, cat, save=False)
        memory.save()
        if progress:
            progress(min(start + size, len(unique)), len(unique))
    return results


# --------------------------------------------------------------------------- AI (Gemini)
NO_GEMINI_KEY_MSG = ("No Gemini API key for this session. Paste your key in the AI dialog (create a free key "
                     "at https://aistudio.google.com/apikey); it is kept in memory only.")


def gemini_credentials_available() -> bool:
    import os
    return bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))


def default_gemini_client(api_key: str | None = None):
    """Gemini client. A session key (kept in memory only) wins over GEMINI_API_KEY / GOOGLE_API_KEY."""
    try:
        from google import genai
    except ImportError as exc:  # pragma: no cover
        raise AIError("The 'google-genai' package is not installed (pip install -r requirements.txt).") from exc
    try:
        return genai.Client(api_key=api_key) if api_key else genai.Client()
    except ValueError as exc:
        raise AIError(NO_GEMINI_KEY_MSG) from exc


def _ask_gemini(client, descriptions: list[str], paths: list[str], sleep: Callable[[float], None] | None = None
                ) -> dict[int, dict]:
    """One Gemini request with JSON-schema output. Retries free-tier rate limits (429) with backoff."""
    import time

    from google.genai import errors

    sleep = sleep or time.sleep
    request_config = {
        "system_instruction": AI_SYSTEM_PROMPT,
        "response_mime_type": "application/json",
        "response_json_schema": _ai_schema(paths),
    }
    for attempt in range(config.GEMINI_MAX_RETRIES + 1):
        try:
            response = client.models.generate_content(
                model=config.GEMINI_MODEL, contents=build_user_message(descriptions, paths), config=request_config)
            break
        except errors.APIError as exc:
            if exc.code == 429 and attempt < config.GEMINI_MAX_RETRIES:
                sleep(config.GEMINI_RETRY_SECONDS * (2 ** attempt))
                continue
            if exc.code == 429:
                raise AIError("Gemini free-tier rate limit reached (requests per minute or per day). "
                              "Wait a bit and click AI categorize again; finished batches are kept.") from exc
            if exc.code in (400, 401, 403) and "key" in str(exc).lower():
                raise AIError("Gemini rejected the API key. Check the key (new keys can take a minute to "
                              "activate), then click Forget key and paste it again.") from exc
            raise AIError(f"Gemini API error ({exc.code}): {exc}") from exc
    text = response.text or ""
    if not text.strip():
        raise AIError("Gemini returned an empty answer for this batch (it may have been blocked).")
    data = json.loads(text)
    return {r["id"]: r for r in data["results"]}


# --------------------------------------------------------------------------- providers
@dataclass
class Provider:
    id: str
    label: str
    model: str
    credentials: Callable[[], bool]
    credentials_help: str
    client_factory: Callable
    ask: Callable
    privacy_note: str
    key_url: str


def providers() -> dict[str, Provider]:
    return {
        "claude": Provider("claude", "Claude (Anthropic)", config.AI_MODEL, credentials_available,
                           NO_CREDENTIALS_MSG, default_ai_client, _ask_claude,
                           "Paid API usage. Anthropic does not train on API inputs by default.",
                           "https://platform.claude.com/keys/api-keys"),
        "gemini": Provider("gemini", "Gemini (Google, free tier)", config.GEMINI_MODEL,
                           gemini_credentials_available, NO_GEMINI_KEY_MSG, default_gemini_client, _ask_gemini,
                           "Free tier: Google may use the sent item names to improve its products.",
                           "https://aistudio.google.com/apikey"),
    }


def default_provider() -> str:
    """Configured provider, else the first one with credentials, else Claude."""
    import os
    chosen = os.environ.get("SPLITWISE_AI_PROVIDER", "").lower()
    all_p = providers()
    if chosen in all_p:
        return chosen
    return next((p.id for p in all_p.values() if p.credentials()), "claude")
