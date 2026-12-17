"""SQLite-backed LLM Model Center for API and locally deployed models."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3

DB_PATH = Path(os.environ.get("NUTRI_MODEL_DB", Path(__file__).resolve().parent / "data" / "models.sqlite"))

DEFAULT_MODELS = [
    # API models (7)
    ("gpt-3.5-turbo", "api", "OpenAI 的 gpt-3.5-turbo 模型", "", "https://api.openai.com/v1", "openai", "available"),
    ("gpt-4-turbo", "api", "OpenAI 的 gpt-4-turbo 通用对话模型", "", "https://api.openai.com/v1", "openai", "available"),
    ("GLM-4-Flash", "api", "智谱 GLM-4-Flash 快速响应模型", "", "https://open.bigmodel.cn/api/paas/v4", "zhipu", "available"),
    ("GLM-4.7-Flash", "api", "智谱 GLM-4.7-Flash 轻量化推理模型", "", "https://open.bigmodel.cn/api/paas/v4", "zhipu", "available"),
    ("deepseek-v3.2", "api", "DeepSeek V3.2 通用问答与食谱生成模型", "", "https://api.deepseek.com/v1", "deepseek", "available"),
    ("gemini-2.5-pro", "api", "Google Gemini 2.5 Pro 复杂分析模型", "", "https://generativelanguage.googleapis.com/v1beta/openai", "google", "available"),
    ("kimi-k2.5", "api", "月之暗面 Kimi K2.5 长文本问答模型", "", "https://api.moonshot.cn/v1", "moonshot", "available"),
    # Local deployed models (13)
    ("Baichuan2-7B", "local", "百川 2 代 7B 本地部署模型", "", "http://127.0.0.1:11434", "Ollama / 本地部署", "available"),
    ("Baichuan2-13B", "local", "百川 2 代 13B 本地部署模型", "", "http://127.0.0.1:11434", "Ollama / 本地部署", "available"),
    ("Qwen3-8B", "local", "通义千问 Qwen3-8B 本地部署模型", "", "http://127.0.0.1:11434", "Ollama / 本地部署", "available"),
    ("Qwen3-14B", "local", "通义千问 Qwen3-14B 本地部署模型", "", "http://127.0.0.1:11434", "Ollama / 本地部署", "available"),
    ("ChatGLM3-6B", "local", "智谱 ChatGLM3-6B 本地部署模型", "", "http://127.0.0.1:11434", "Ollama / 本地部署", "available"),
    ("GLM-4-9B", "local", "智谱 GLM-4-9B 本地部署模型", "", "http://127.0.0.1:11434", "Ollama / 本地部署", "available"),
    ("Llama-3-Chinese-8B-Instruct-v3", "local", "Llama-3 中文指令微调 8B 本地模型", "", "http://127.0.0.1:11434", "Ollama / 本地部署", "available"),
    ("Qwen2.5-7B-Instruct", "local", "通义千问 Qwen2.5-7B 指令模型", "", "http://127.0.0.1:11434", "Ollama / 本地部署", "available"),
    ("Qwen2.5-14B-Instruct", "local", "通义千问 Qwen2.5-14B 指令模型", "", "http://127.0.0.1:11434", "Ollama / 本地部署", "available"),
    ("DeepSeek-R1-Distill-Qwen-7B", "local", "DeepSeek-R1 蒸馏 7B 本地推理模型", "", "http://127.0.0.1:11434", "Ollama / 本地部署", "available"),
    ("NutriGraph-KG-7B", "local", "营养知识图谱问答微调模型（7B）", "", "http://127.0.0.1:11434", "本地权重", "available"),
    ("NutriGraph-QA-8B", "local", "个性化营养食谱问答微调模型（8B）", "", "http://127.0.0.1:11434", "本地权重", "available"),
    ("NutriGraph-Recipe-7B", "local", "长尾食材食谱生成微调模型（7B）", "", "http://127.0.0.1:11434", "本地权重", "available"),
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _mask_key(api_key: str) -> str:
    if not api_key:
        return ""
    if len(api_key) <= 8:
        return "*" * len(api_key)
    return api_key[:4] + "..." + api_key[-4:]


def _serialize(row: sqlite3.Row, include_secret: bool = False) -> dict:
    item = {
        "id": row["id"],
        "name": row["name"],
        "model_type": row["model_type"],
        "description": row["description"],
        "base_url": row["base_url"],
        "provider": row["provider"],
        "status": row["status"],
        "has_api_key": bool(row["api_key"]),
        "api_key_masked": _mask_key(row["api_key"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    if include_secret:
        item["api_key"] = row["api_key"]
    return item


@contextmanager
def connect():
    db_path = Path(os.environ.get("NUTRI_MODEL_DB", str(DB_PATH)))
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(db_path, timeout=30)
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS llm_models (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            model_type TEXT NOT NULL CHECK(model_type IN ('api', 'local')),
            description TEXT NOT NULL DEFAULT '',
            api_key TEXT NOT NULL DEFAULT '',
            base_url TEXT NOT NULL DEFAULT '',
            provider TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'available' CHECK(status IN ('available', 'disabled')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS model_center_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
    """)
    seeded = db.execute("SELECT value FROM model_center_meta WHERE key='seeded'").fetchone()
    if not seeded:
        now = _now()
        db.executemany(
            """INSERT OR IGNORE INTO llm_models(name, model_type, description, api_key, base_url, provider, status, created_at, updated_at)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            [(*row, now, now) for row in DEFAULT_MODELS],
        )
        db.execute("INSERT OR REPLACE INTO model_center_meta(key, value) VALUES('seeded', '1')")
        db.commit()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _validate_payload(payload: dict, partial_secret: bool = False) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("模型参数必须是 JSON 对象")
    name = payload.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
        raise ValueError("模型名称须为 1–100 个字符")
    model_type = payload.get("model_type")
    if model_type not in ("api", "local"):
        raise ValueError("模型类型必须为 api 或 local")
    status = payload.get("status", "available")
    if status not in ("available", "disabled"):
        raise ValueError("模型状态必须为 available 或 disabled")
    description = str(payload.get("description") or "").strip()[:500]
    provider = str(payload.get("provider") or ("openai" if model_type == "api" else "Ollama / 本地部署")).strip()[:80]
    base_url = str(payload.get("base_url") or ("" if model_type == "api" else "http://127.0.0.1:11434")).strip()[:300]
    if base_url and not base_url.startswith(("https://", "http://")):
        raise ValueError("Base URL 必须以 http:// 或 https:// 开头")
    api_key = payload.get("api_key")
    if api_key is None:
        clean_key = None if partial_secret else ""
    else:
        clean_key = str(api_key).strip()[:300]
    return {
        "name": name.strip(),
        "model_type": model_type,
        "description": description,
        "api_key": clean_key,
        "base_url": base_url.rstrip("/"),
        "provider": provider,
        "status": status,
    }


def list_models(include_secret: bool = False) -> dict:
    with connect() as db:
        rows = db.execute("SELECT * FROM llm_models ORDER BY model_type ASC, id ASC").fetchall()
    items = [_serialize(row, include_secret=include_secret) for row in rows]
    api_models = [item for item in items if item["model_type"] == "api"]
    local_models = [item for item in items if item["model_type"] == "local"]
    return {
        "api_models": api_models,
        "local_models": local_models,
        "items": items,
        "summary": {
            "total": len(items),
            "api_count": len(api_models),
            "local_count": len(local_models),
            "available_count": sum(1 for item in items if item["status"] == "available"),
        },
    }


def get_model(model_id: int, include_secret: bool = False) -> dict | None:
    try:
        mid = int(model_id)
    except (TypeError, ValueError):
        return None
    with connect() as db:
        row = db.execute("SELECT * FROM llm_models WHERE id=?", (mid,)).fetchone()
    return _serialize(row, include_secret=include_secret) if row else None


def create_model(payload: dict) -> dict:
    data = _validate_payload(payload, partial_secret=False)
    now = _now()
    with connect() as db:
        if db.execute("SELECT 1 FROM llm_models WHERE name=?", (data["name"],)).fetchone():
            raise ValueError(f"模型名称“{data['name']}”已存在")
        cursor = db.execute(
            """INSERT INTO llm_models(name, model_type, description, api_key, base_url, provider, status, created_at, updated_at)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            (
                data["name"], data["model_type"], data["description"], data["api_key"] or "",
                data["base_url"], data["provider"], data["status"], now, now,
            ),
        )
        row = db.execute("SELECT * FROM llm_models WHERE id=?", (cursor.lastrowid,)).fetchone()
    return _serialize(row)


def update_model(model_id: int, payload: dict) -> dict:
    try:
        mid = int(model_id)
    except (TypeError, ValueError) as exc:
        raise ValueError("模型编号无效") from exc
    data = _validate_payload(payload, partial_secret=True)
    now = _now()
    with connect() as db:
        existing = db.execute("SELECT * FROM llm_models WHERE id=?", (mid,)).fetchone()
        if not existing:
            raise ValueError("模型不存在")
        if db.execute("SELECT 1 FROM llm_models WHERE name=? AND id<>?", (data["name"], mid)).fetchone():
            raise ValueError(f"模型名称“{data['name']}”已被占用")
        api_key = existing["api_key"] if data["api_key"] in (None, "") and payload.get("keep_existing_key", True) else (data["api_key"] or "")
        db.execute(
            """UPDATE llm_models
               SET name=?, model_type=?, description=?, api_key=?, base_url=?, provider=?, status=?, updated_at=?
               WHERE id=?""",
            (
                data["name"], data["model_type"], data["description"], api_key,
                data["base_url"], data["provider"], data["status"], now, mid,
            ),
        )
        row = db.execute("SELECT * FROM llm_models WHERE id=?", (mid,)).fetchone()
    return _serialize(row)


def delete_model(model_id: int) -> dict:
    try:
        mid = int(model_id)
    except (TypeError, ValueError) as exc:
        raise ValueError("模型编号无效") from exc
    with connect() as db:
        existing = db.execute("SELECT 1 FROM llm_models WHERE id=?", (mid,)).fetchone()
        if not existing:
            raise ValueError("模型不存在")
        db.execute("DELETE FROM llm_models WHERE id=?", (mid,))
    return list_models()
