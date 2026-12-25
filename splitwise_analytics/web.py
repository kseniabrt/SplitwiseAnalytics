"""Flask application: JSON API + single-page dashboard."""
from __future__ import annotations

import re
import threading
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
from flask import Flask, Response, jsonify, render_template, request

from . import analytics, categorizer, config
from .categorizer import Categorization, CategoryMemory, Taxonomy, normalize
from .data_loader import UNKNOWN_PAYER, DataFormatError, load_dataframe, to_export_csv

EDITABLE_FIELDS = {"AffiliatedMonth", "PaidBy", "MainCategory", "SubCategory", "Item"}
CATEGORY_FIELDS = {"MainCategory", "SubCategory", "Item"}
MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class SessionKeys:
    """API keys pasted in the UI. Memory only: never written to disk, logs or responses.

    A key is forgotten after ``config.SESSION_KEY_MINUTES`` without use, on forget(),
    or when the process stops.
    """

    def __init__(self, minutes: int | None = None, clock=time.monotonic):
        self.ttl = 60 * (minutes if minutes is not None else config.SESSION_KEY_MINUTES)
        self.clock = clock
        self._keys: dict[str, tuple[str, float]] = {}
        self._lock = threading.Lock()

    def set(self, provider: str, key: str) -> None:
        with self._lock:
            self._keys[provider] = (key, self.clock())

    def get(self, provider: str, touch: bool = True) -> str | None:
        with self._lock:
            item = self._keys.get(provider)
            if item is None:
                return None
            key, last = item
            if self.clock() - last > self.ttl:
                del self._keys[provider]
                return None
            if touch:
                self._keys[provider] = (key, self.clock())
            return key

    def minutes_left(self, provider: str) -> int | None:
        if self.get(provider, touch=False) is None:
            return None
        with self._lock:
            return max(1, round((self.ttl - (self.clock() - self._keys[provider][1])) / 60))

    def forget(self, provider: str | None = None) -> None:
        with self._lock:
            if provider:
                self._keys.pop(provider, None)
            else:
                self._keys.clear()


class AppState:
    """The single in-memory dataset of this local, single-user app."""

    def __init__(self, output_dir: Path, sample_file: Path, ai_client_factory=None, ai_ask=None):
        self.output_dir = output_dir
        self.sample_file = sample_file
        self.memory = CategoryMemory(output_dir / config.CATEGORY_MEMORY_FILE)
        self.taxonomy = Taxonomy(output_dir / config.CUSTOM_CATEGORIES_FILE)
        # Test hooks: when set, they replace every provider's client factory / request function.
        self.ai_client_factory = ai_client_factory
        self.ai_ask = ai_ask
        self.session_keys = SessionKeys()
        self.lock = threading.RLock()
        self.df: pd.DataFrame | None = None
        self.participants: list[str] = []
        self.source_name = ""
        self.file_totals: dict | None = None  # the file's own total row - for a cross-check only
        self.ai_job = {"running": False, "done": 0, "total": 0, "error": None, "finished_at": None,
                       "provider": None}

    # ------------------------------------------------------------------ loading
    def load(self, source, name: str) -> None:
        df = load_dataframe(source)
        participants = df.attrs["participants"]
        categorizer.apply_categories(df, self.memory)
        with self.lock:
            self.df, self.participants, self.source_name = df, participants, name
            self.file_totals = df.attrs.get("file_totals")

    def load_sample(self) -> None:
        self.load(self.sample_file, self.sample_file.name)

    # ------------------------------------------------------------------ editing
    def update(self, row_id: int, field: str, value: str, apply_to_same: bool = True) -> list[int]:
        if field not in EDITABLE_FIELDS:
            raise ValueError(f"Field '{field}' is not editable")
        value = str(value).strip()
        with self.lock:
            df = self.df
            if row_id not in df.index:
                raise ValueError(f"Unknown row {row_id}")
            if field == "AffiliatedMonth" and not MONTH_RE.match(value):
                raise ValueError("Affiliated month must look like YYYY-MM")
            if field == "PaidBy" and value not in [*self.participants, UNKNOWN_PAYER]:
                raise ValueError(f"PaidBy must be one of {', '.join(self.participants)}")
            if field in CATEGORY_FIELDS and "/" in value:
                raise ValueError("Category names cannot contain '/'")
            if field == "MainCategory" and not value:
                raise ValueError("Category cannot be empty")

            if field in CATEGORY_FIELDS and apply_to_same:
                key = normalize(df.at[row_id, "Description"])
                rows = df.index[df["Description"].map(normalize) == key].tolist()
            else:
                rows = [row_id]
            df.loc[rows, field] = value
            if field == "MainCategory":
                # keep the sub-category valid for the new main category
                subs = self.taxonomy.as_dict().get(value, [""]) or [""]
                if df.at[row_id, "SubCategory"] not in subs:
                    df.loc[rows, "SubCategory"] = subs[0]
            if field in CATEGORY_FIELDS:
                df.loc[rows, ["Confidence", "CategorySource"]] = ["high", "user"]
                r = df.loc[row_id]
                self.taxonomy.add(r["MainCategory"], r["SubCategory"])
                if apply_to_same:
                    self.memory.put(r["Description"], Categorization(
                        r["MainCategory"], r["SubCategory"], r["Item"], "high", "user"))
            return rows

    def confirm(self, row_id: int, apply_to_same: bool = True) -> list[int]:
        """Mark a (low-confidence) categorization as correct without changing it."""
        with self.lock:
            r = self.df.loc[row_id]
            return self.update(row_id, "MainCategory", r["MainCategory"], apply_to_same)

    # ------------------------------------------------------------------ AI
    def descriptions_for_ai(self, include_confident: bool = False) -> list[str]:
        """Unique descriptions to send: not decided by the user, not already answered by an AI.

        By default only low-confidence ones (unknown items and fuzzy matches); with
        ``include_confident`` also the ones the keyword rules matched confidently.
        """
        with self.lock:
            df = self.df
            mask = ~df["CategorySource"].isin(["user", "ai"])
            if not include_confident:
                mask &= df["Confidence"] == "low"
            pending = df[mask]["Description"]
        seen, out = set(), []
        for d in pending:
            k = normalize(d)
            if k not in seen:
                seen.add(k)
                out.append(d)
        return out

    def start_ai(self, provider_id: str | None = None, forget_key_after: bool = False,
                 include_confident: bool = False) -> bool:
        provider_id = provider_id or categorizer.default_provider()
        provider = categorizer.providers().get(provider_id)
        if provider is None:
            raise ValueError(f"Unknown AI provider '{provider_id}'")
        with self.lock:
            if self.ai_job["running"]:
                return False
            todo = self.descriptions_for_ai(include_confident)
            self.ai_job = {"running": True, "done": 0, "total": len(todo), "error": None, "finished_at": None,
                           "provider": provider.label}
        threading.Thread(target=self._run_ai, args=(todo, provider, forget_key_after), daemon=True).start()
        return True

    def _run_ai(self, todo: list[str], provider, forget_key_after: bool = False) -> None:
        def progress(done, total):
            self.ai_job["done"] = done
        client_factory = self.ai_client_factory or provider.client_factory
        ask = self.ai_ask or provider.ask
        key = self.session_keys.get(provider.id)
        try:
            client = client_factory(api_key=key)
            categorizer.categorize_with_ai(todo, self.taxonomy, self.memory, client=client,
                                           ask=ask, progress=progress)
        except Exception as exc:  # surfaced to the UI - never include the key
            msg = str(exc)
            self.ai_job["error"] = msg.replace(key, "***") if key else msg
        finally:
            if forget_key_after:
                self.session_keys.forget(provider.id)
            with self.lock:
                if self.df is not None:
                    categorizer.apply_categories(self.df, self.memory)  # apply what was answered
                self.ai_job["running"] = False
                self.ai_job["finished_at"] = datetime.now().isoformat(timespec="seconds")

    # ------------------------------------------------------------------ export
    def export(self) -> tuple[bytes, str]:
        with self.lock:
            data = to_export_csv(self.df)
        stem = Path(self.source_name).stem.replace("_analytics", "") or "splitwise"
        name = f"{stem}_analytics_{datetime.now():%Y-%m-%d}.csv"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        (self.output_dir / name).write_bytes(data)
        return data, name

    def rows_json(self, row_ids: list[int] | None = None) -> list[dict]:
        with self.lock:
            out = self.df.copy() if row_ids is None else self.df.loc[row_ids].copy()
        out["Date"] = out["Date"].dt.strftime("%Y-%m-%d")
        return out.to_dict(orient="records")


def create_app(output_dir: Path | None = None, sample_file: Path | None = None,
               ai_client_factory=None, ai_ask=None) -> Flask:
    root = Path(__file__).resolve().parent
    app = Flask(__name__, template_folder=str(root / "templates"), static_folder=str(root / "static"))
    app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024
    app.json.sort_keys = False  # keep category order: it decides each category's fixed chart color
    state = AppState(Path(output_dir or config.OUTPUT_DIR), Path(sample_file or config.SAMPLE_DATA_FILE),
                     ai_client_factory, ai_ask)
    state.load_sample()
    app.extensions["state"] = state

    def error(msg: str, code: int = 400):
        return jsonify({"error": msg}), code

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/data")
    def data():
        return jsonify({"source": state.source_name, "participants": state.participants,
                        "taxonomy": state.taxonomy.as_dict(), "rows": state.rows_json(),
                        "ai_model": config.AI_MODEL})

    @app.post("/api/upload")
    def upload():
        f = request.files.get("file")
        if not f or not f.filename:
            return error("No file uploaded")
        if not f.filename.lower().endswith(".csv"):
            return error("Please upload a .csv file exported from Splitwise or SplitwiseAnalytics")
        try:
            state.load(f.read(), f.filename)
        except DataFormatError as exc:
            return error(str(exc))
        return jsonify({"ok": True, "rows": len(state.df), "source": state.source_name})

    @app.post("/api/load-sample")
    def load_sample():
        state.load_sample()
        return jsonify({"ok": True, "rows": len(state.df)})

    @app.post("/api/update")
    def update():
        body = request.get_json(force=True)
        try:
            rows = state.update(int(body["row_id"]), body["field"], body.get("value", ""),
                                bool(body.get("apply_to_same", True)))
        except (KeyError, ValueError) as exc:
            return error(str(exc))
        return jsonify({"ok": True, "rows": state.rows_json(rows), "taxonomy": state.taxonomy.as_dict()})

    @app.post("/api/confirm")
    def confirm():
        body = request.get_json(force=True)
        try:
            rows = state.confirm(int(body["row_id"]), bool(body.get("apply_to_same", True)))
        except (KeyError, ValueError) as exc:
            return error(str(exc))
        return jsonify({"ok": True, "rows": state.rows_json(rows), "taxonomy": state.taxonomy.as_dict()})

    @app.post("/api/categories")
    def add_category():
        body = request.get_json(force=True)
        main, sub = str(body.get("main", "")).strip(), str(body.get("sub", "")).strip()
        if not main or "/" in main or "/" in sub:
            return error("Category name is required and cannot contain '/'")
        state.taxonomy.add(main, sub)
        return jsonify({"ok": True, "taxonomy": state.taxonomy.as_dict()})

    @app.get("/api/dashboard")
    def dashboard():
        cats = [c for c in request.args.get("categories", "").split(",") if c]
        with state.lock:
            df = state.df.copy()
        return jsonify(analytics.dashboard(df, state.participants, request.args.get("start"),
                                           request.args.get("end"), cats,
                                           request.args.get("perspective", analytics.TOTAL),
                                           state.file_totals))

    @app.get("/api/ai/preview")
    def ai_preview():
        provs = [{"id": p.id, "label": p.label, "model": p.model,
                  "session_key": state.session_keys.minutes_left(p.id) is not None,
                  "session_minutes_left": state.session_keys.minutes_left(p.id),
                  "env_credentials": p.credentials(),
                  "credentials_help": p.credentials_help, "privacy_note": p.privacy_note, "key_url": p.key_url}
                 for p in categorizer.providers().values()]
        include = request.args.get("include_confident") == "1"
        return jsonify({"descriptions": state.descriptions_for_ai(include),
                        "confident_count": len(state.descriptions_for_ai(True)) - len(state.descriptions_for_ai(False)),
                        "providers": provs,
                        "default_provider": categorizer.default_provider()})

    @app.post("/api/ai/start")
    def ai_start():
        body = request.get_json(silent=True) or {}
        try:
            started = state.start_ai(body.get("provider"), bool(body.get("forget_key_after", False)),
                                     bool(body.get("include_confident", False)))
        except ValueError as exc:
            return error(str(exc))
        if not started:
            return error("AI categorization is already running", 409)
        return jsonify({"ok": True, **state.ai_job})

    @app.post("/api/ai/key")
    def ai_set_key():
        body = request.get_json(silent=True) or {}
        provider, key = str(body.get("provider", "")), str(body.get("key", "")).strip()
        if provider not in categorizer.providers():
            return error(f"Unknown AI provider '{provider}'")
        if len(key) < 10 or any(c.isspace() for c in key):
            return error("That doesn't look like an API key (paste the whole key, no spaces).")
        state.session_keys.set(provider, key)
        return jsonify({"ok": True, "minutes": config.SESSION_KEY_MINUTES})  # never echo the key

    @app.post("/api/ai/forget")
    def ai_forget_key():
        body = request.get_json(silent=True) or {}
        state.session_keys.forget(body.get("provider"))
        return jsonify({"ok": True})

    @app.get("/api/ai/status")
    def ai_status():
        return jsonify(state.ai_job)

    @app.get("/api/download")
    def download():
        data, name = state.export()
        return Response(data, mimetype="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    return app
