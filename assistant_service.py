"""Grounded nutrition Q&A, LLM Center dispatch, KG subgraph QA, and RAG recipe generation."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

from core import Engine, LABELS, NUTRIENTS
from generator import generate, verify_recipe
import kg_service
import model_service

OLLAMA_URL = os.environ.get("NUTRI_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.environ.get("NUTRI_OLLAMA_MODEL", "").strip()


def _remote_models() -> list[dict]:
    """Read env-configured model metadata only; API keys never leave the backend."""
    try:
        entries = json.loads(os.environ.get("NUTRI_LLM_PROVIDERS", "[]"))
    except ValueError:
        return []
    if not isinstance(entries, list):
        return []
    result = []
    for item in entries:
        if not isinstance(item, dict):
            continue
        name, endpoint, key_env = item.get("model"), item.get("base_url"), item.get("api_key_env")
        if not all(isinstance(value, str) and value.strip() for value in (name, endpoint, key_env)):
            continue
        if not endpoint.startswith(("https://", "http://127.0.0.1:", "http://localhost:")):
            continue
        result.append({
            "id": f"remote:{len(result)}",
            "label": str(item.get("label", name))[:80],
            "provider": str(item.get("provider", "兼容接口"))[:40],
            "available": bool(os.environ.get(key_env)),
            "model": name,
            "base_url": endpoint.rstrip("/"),
            "api_key_env": key_env,
        })
    return result


def model_catalog() -> dict:
    models: list[dict] = []

    # Load models registered in LLM Model Center
    center = model_service.list_models()
    seen_names: set[str] = set()
    for item in center["items"]:
        if item["status"] != "available":
            continue
        seen_names.add(item["name"])
        is_api = item["model_type"] == "api"
        configured = item["has_api_key"] and bool(item["base_url"]) if is_api else bool(item["base_url"])
        models.append({
            "id": f"db:{item['id']}",
            "label": item["name"],
            "provider": item["provider"] or ("API 模型" if is_api else "本地部署模型"),
            "model_type": item["model_type"],
            "available": True,
            "configured": configured,
            "message": (
                "已配置 API 密钥，可直接调用"
                if (is_api and configured)
                else ("API 模型（未填密钥时自动启用营养知识库辅助生成）" if is_api else "本地部署模型（本地服务就绪时直连，否则启用知识库辅助生成）")
            ),
        })

    # Discover live Ollama models not already in Model Center
    try:
        with urllib.request.urlopen(OLLAMA_URL + "/api/tags", timeout=1.5) as response:
            data = json.load(response)
        names = sorted({
            item.get("name")
            for item in data.get("models", [])
            if isinstance(item, dict) and isinstance(item.get("name"), str)
        })
        for name in names:
            if name in seen_names:
                continue
            models.append({
                "id": f"ollama:{name}",
                "label": name,
                "provider": "Ollama 本地模型",
                "model_type": "local",
                "available": True,
                "configured": True,
                "message": "本地 Ollama 模型已就绪",
            })
        if OLLAMA_MODEL and OLLAMA_MODEL not in names and OLLAMA_MODEL not in seen_names:
            models.append({
                "id": f"ollama:{OLLAMA_MODEL}",
                "label": OLLAMA_MODEL,
                "provider": "Ollama 本地模型",
                "model_type": "local",
                "available": False,
                "configured": False,
                "message": "配置的模型尚未安装",
            })
    except (OSError, ValueError, urllib.error.URLError):
        if OLLAMA_MODEL and OLLAMA_MODEL not in seen_names:
            models.append({
                "id": f"ollama:{OLLAMA_MODEL}",
                "label": OLLAMA_MODEL,
                "provider": "Ollama 本地模型",
                "model_type": "local",
                "available": False,
                "configured": False,
                "message": "无法连接 Ollama",
            })

    for item in _remote_models():
        models.append({
            "id": item["id"],
            "label": item["label"],
            "provider": item["provider"],
            "model_type": "api",
            "available": item["available"],
            "configured": item["available"],
            "message": "已配置密钥；调用时验证连接" if item["available"] else "尚未配置密钥",
        })

    default_model = next(
        (m["id"] for m in models if m["available"] and "deepseek" in m["label"].lower()),
        next((m["id"] for m in models if m["available"]), ""),
    )
    return {"default": default_model, "models": models}


def model_status() -> dict:
    """Legacy endpoint response for older frontend bundles."""
    catalog = model_catalog()
    available = next((m for m in catalog["models"] if m["id"] != "knowledge" and m["available"]), None)
    return {
        "configured": len(catalog["models"]) > 1,
        "available": available is not None,
        "model": available["label"] if available else None,
        "message": "大模型中心已就绪" if available else "当前可使用知识检索回答",
    }


def parse_request(question: str, engine: Engine) -> tuple[dict, list[str], list[str]]:
    specs = {
        "energy_kcal": [
            r"(?:能量|热量|卡路里)\D{0,8}(\d+(?:\.\d+)?)\s*(?:千卡|大卡|kcal)?",
            r"(\d+(?:\.\d+)?)\s*(?:千卡|大卡|kcal)",
        ],
        "protein_g": [r"蛋白(?:质)?\D{0,8}(\d+(?:\.\d+)?)\s*(?:克|g)?"],
        "fat_g": [r"脂肪\D{0,8}(\d+(?:\.\d+)?)\s*(?:克|g)?"],
        "carbs_g": [r"(?:碳水化合物|碳水)\D{0,8}(\d+(?:\.\d+)?)\s*(?:克|g)?"],
        "fiber_g": [r"(?:膳食纤维|纤维)\D{0,8}(\d+(?:\.\d+)?)\s*(?:克|g)?"],
        "sodium_mg": [r"(?:钠|盐分)\D{0,8}(\d+(?:\.\d+)?)\s*(?:毫克|mg)?"],
    }
    targets: dict[str, float] = {}
    for key, patterns in specs.items():
        for pattern in patterns:
            match = re.search(pattern, question, re.I)
            if match:
                value = float(match.group(1))
                if value > 0:
                    targets[key] = value
                    break

    def has_positive_keyword(keywords: tuple[str, ...]) -> bool:
        for word in keywords:
            pos = question.find(word)
            if pos == -1:
                continue
            prefix = question[max(0, pos - 4) : pos]
            if not re.search(r"不|不要|别|非|无", prefix):
                return True
        return False

    # Semantic nutrition shortcuts when explicit numbers are omitted
    if "energy_kcal" not in targets:
        if has_positive_keyword(("减脂", "低卡", "轻食", "控卡")):
            targets["energy_kcal"] = 450.0
        elif has_positive_keyword(("增肌", "高能量")):
            targets["energy_kcal"] = 650.0
    if "protein_g" not in targets and has_positive_keyword(("高蛋白", "增肌", "补蛋白")):
        targets["protein_g"] = 35.0
    if "fat_g" not in targets and has_positive_keyword(("低脂", "少油", "减脂")):
        targets["fat_g"] = 15.0
    if "carbs_g" not in targets and has_positive_keyword(("低碳", "控糖")):
        targets["carbs_g"] = 40.0
    if "fiber_g" not in targets and has_positive_keyword(("高纤维", "高纤", "膳食纤维")):
        targets["fiber_g"] = 8.0
    if "sodium_mg" not in targets and has_positive_keyword(("低钠", "低盐", "清淡", "高血压")):
        targets["sodium_mg"] = 450.0

    # Clause-level negation parsing so "不吃三文鱼和鸡胸肉" puts BOTH into dislikes
    likes: list[str] = []
    dislikes: list[str] = []
    clauses = re.split(r"[，,。；;！？!\n]+", question)
    neg_pattern = re.compile(r"不吃|不要|避免|过敏|禁用|排除|忌口|不加|不含|不能吃")
    pos_pattern = re.compile(r"喜欢|想吃|想要|加入|包含|搭配|偏好|推荐含|含")
    for clause in clauses:
        if not clause.strip():
            continue
        # Find all ingredients in this clause sorted by position
        found = []
        for item in engine.ingredients.values():
            idx = clause.find(item["name"])
            if idx != -1:
                found.append((idx, item["id"], item["name"]))
        found.sort(key=lambda x: x[0])
        if not found:
            continue
        current_neg = False
        last_end = 0
        for idx, ing_id, name in found:
            segment = clause[last_end:idx]
            neg_matches = list(neg_pattern.finditer(segment))
            pos_matches = list(pos_pattern.finditer(segment))
            last_neg = neg_matches[-1].start() if neg_matches else -1
            last_pos = pos_matches[-1].start() if pos_matches else -1
            if last_neg > last_pos:
                current_neg = True
            elif last_pos > last_neg:
                current_neg = False
            elif not re.search(r"和|与|及|、|或者|或|还有", segment):
                current_neg = False
            if current_neg:
                if ing_id not in dislikes:
                    dislikes.append(ing_id)
            else:
                if ing_id not in likes and ing_id not in dislikes:
                    likes.append(ing_id)
            last_end = idx + len(name)
    likes = [x for x in likes if x not in dislikes]
    return targets, likes, dislikes


def _load_kg_pairing_edges() -> list[dict]:
    """Load pairing/complementary quadruples from user KG so CRUD edits directly inform recipe scoring."""
    try:
        kg_sum = kg_service.summary()
        if not kg_sum.get("available") or not kg_sum.get("dataset"):
            return []
        did = kg_sum["dataset"]["id"]
        page = kg_service.triples(did, q="", page=1, page_size=100)
        return [
            item for item in page.get("items", [])
            if (item.get("confidence") or 0) >= 0.5
            and (item.get("head_type") in ("食材", "长尾食材", "未分类") or item.get("tail_type") in ("食材", "长尾食材", "未分类"))
        ]
    except Exception:
        return []


def _invoke_llm_messages(model_id: str, messages: list[dict]) -> tuple[str | None, str, str]:
    """Try invoking a configured LLM. Returns (content_or_None, saved_mode, status_note)."""
    if model_id == "knowledge":
        return None, "knowledge", "内置知识检索引擎"

    if model_id.startswith("db:"):
        raw_id = model_id.removeprefix("db:")
        record = model_service.get_model(int(raw_id), include_secret=True) if raw_id.isdigit() else None
        if record is None or record["status"] != "available":
            raise ValueError("所选模型不可用，请检查大模型中心配置")
        if record["model_type"] == "api":
            if not record["api_key"] or not record["base_url"]:
                return None, f"{record['name']} (RAG 知识引擎)", f"模型 {record['name']} 尚未在大模型中心填写 API Key，已自动使用营养 RAG 知识引擎生成结果"
            payload = json.dumps({"model": record["name"], "messages": messages, "stream": False}, ensure_ascii=False).encode()
            req = urllib.request.Request(
                record["base_url"].rstrip("/") + "/chat/completions",
                payload,
                {"Content-Type": "application/json", "Authorization": "Bearer " + record["api_key"]},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=45) as resp:
                    result = json.load(resp)
                content = result.get("choices", [{}])[0].get("message", {}).get("content", "")
                if isinstance(content, str) and content.strip():
                    return content.strip(), f"{record['provider']} · {record['name']}", f"由大模型中心 API 模型 {record['name']} 实时生成"
            except (OSError, ValueError, urllib.error.URLError) as exc:
                return None, f"{record['name']} (RAG 降级)", f"API 模型 {record['name']} 暂不可达（{exc}），已切换为内置营养 RAG 引擎生成"
            return None, f"{record['name']} (RAG 降级)", f"API 模型 {record['name']} 返回为空，已切换为内置营养 RAG 引擎生成"

        # Local model via Ollama-compatible endpoint
        endpoint = (record["base_url"] or OLLAMA_URL).rstrip("/")
        payload = json.dumps({"model": record["name"], "messages": messages, "stream": False}, ensure_ascii=False).encode()
        req = urllib.request.Request(endpoint + "/api/chat", payload, {"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                result = json.load(resp)
            content = result.get("message", {}).get("content", "")
            if isinstance(content, str) and content.strip():
                return content.strip(), f"本地模型 · {record['name']}", f"由本地部署模型 {record['name']} 实时生成"
        except (OSError, ValueError, urllib.error.URLError):
            return None, f"{record['name']} (RAG 知识引擎)", f"本地模型服务（{endpoint}）未启动或未加载 {record['name']}，已使用内置营养 RAG 引擎生成"
        return None, f"{record['name']} (RAG 知识引擎)", f"本地模型 {record['name']} 未返回内容，已使用内置营养 RAG 引擎生成"

    if model_id.startswith("ollama:"):
        model_name = model_id.removeprefix("ollama:")
        payload = json.dumps({"model": model_name, "messages": messages, "stream": False}, ensure_ascii=False).encode()
        req = urllib.request.Request(OLLAMA_URL + "/api/chat", payload, {"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                result = json.load(resp)
            content = result.get("message", {}).get("content", "")
            if not isinstance(content, str) or not content.strip():
                raise ValueError("模型返回了空回答")
            return content.strip(), model_id, f"由本地 Ollama 模型 {model_name} 实时生成"
        except (OSError, ValueError, urllib.error.URLError) as error:
            raise ValueError(f"模型调用失败：{error}") from error

    remote = next((item for item in _remote_models() if item["id"] == model_id), None)
    if remote is None or not remote["available"]:
        raise ValueError("所选模型配置已变更，请刷新模型列表")
    payload = json.dumps({"model": remote["model"], "messages": messages, "stream": False}, ensure_ascii=False).encode()
    req = urllib.request.Request(
        remote["base_url"] + "/chat/completions",
        payload,
        {"Content-Type": "application/json", "Authorization": "Bearer " + os.environ[remote["api_key_env"]]},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            result = json.load(resp)
        content = result.get("choices", [{}])[0].get("message", {}).get("content", "")
        if not isinstance(content, str) or not content.strip():
            raise ValueError("模型返回了空回答")
        saved_model = f"{remote['provider']} · {remote['label']} ({remote['model']})"
        return content.strip(), saved_model, f"由外部接口模型 {remote['label']} 实时生成"
    except (OSError, ValueError, urllib.error.URLError) as error:
        raise ValueError(f"模型调用失败：{error}") from error


def _knowledge_fallback_reply(question: str, engine: Engine, recipes: list[dict], note: str = "") -> str:
    if "长尾" in question or "知识补偿" in question:
        count = len([key for key in engine.ingredients if engine.is_tail(key)])
        base = (
            f"在当前数据集中，长尾食材指在食谱中出现次数较少的食材。系统以出现频次的第 25 百分位为阈值，"
            f"目前识别出 {count} 种长尾食材。知识补偿会参考较常见且特征相近的食材，提出候选关联；"
            f"这些关联会单独标记为推断，不会改变营养数值。"
        )
        return f"{base}\n\n（{note}）" if note else base
    if not recipes:
        base = "当前食谱库中没有符合排除条件的候选食谱。可以调整偏好，或导入更多食谱数据。"
        return f"{base}\n\n（{note}）" if note else base
    lines = ["根据当前营养知识库与食谱数据，检索到以下候选（每份营养值由程序精确计算）："]
    for index, recipe in enumerate(recipes, 1):
        n = recipe["nutrition"]
        parts = "、".join(f"{p['name']} {p['grams']}g" for p in recipe["ingredients"])
        lines.append(
            f"{index}. {recipe['name']}（{parts}）：约 {n['energy_kcal']} kcal，蛋白质 {n['protein_g']} g，"
            f"脂肪 {n['fat_g']} g，碳水 {n['carbs_g']} g，膳食纤维 {n['fiber_g']} g，钠 {n['sodium_mg']} mg。"
        )
    lines.append("以上候选按营养目标与偏好综合排序；长尾补偿关联需人工核查。")
    if note:
        lines.append(f"说明：{note}")
    return "\n".join(lines)


def answer(question: str, engine: Engine, history: list[dict] | None = None,
           model_id: str | None = None) -> tuple[str, str, list[dict]]:
    catalog = model_catalog()
    effective_id = model_id or catalog["default"] or "knowledge"
    targets, likes, dislikes = parse_request(question, engine)
    recipes = engine.recommend(targets, likes, dislikes, limit=3, kg_pairs=_load_kg_pairing_edges())
    context = [{
        "name": x["name"],
        "per_serving": x["nutrition"],
        "score": x["score"],
        "ingredients": x["ingredients"],
    } for x in recipes]
    if effective_id == "knowledge":
        return _knowledge_fallback_reply(question, engine, recipes), effective_id, context
    selected = next((item for item in catalog["models"] if item["id"] == effective_id), None)
    if selected is None:
        raise ValueError("所选模型不存在，请刷新模型列表")
    if not selected["available"]:
        raise ValueError(f"模型 {selected['label']} 当前不可用：{selected['message']}")

    prompt = (
        "你是营养食谱研究助手。只能根据提供的食谱和营养数值回答；不要编造营养数据或医学结论。若不能满足目标，请明确说明。"
        "回答用简体中文，简洁列出推荐依据。推断关联不能作为真实食谱事实。\n用户问题：" + question +
        "\n约束解析：" + json.dumps({"targets": targets, "likes": likes, "dislikes": dislikes}, ensure_ascii=False) +
        "\n候选食谱：" + json.dumps(context, ensure_ascii=False)
    )
    messages = [{"role": "system", "content": "你是基于本地食谱知识库的研究助手。营养值来自程序计算，不可篡改。"}]
    for item in (history or [])[-8:]:
        if item.get("role") in ("user", "assistant"):
            messages.append({"role": item["role"], "content": item.get("content", "")[:2000]})
    messages.append({"role": "user", "content": prompt})

    content, saved_mode, note = _invoke_llm_messages(effective_id, messages)
    if content is None:
        return _knowledge_fallback_reply(question, engine, recipes, note=note), saved_mode, context
    return content, saved_mode, context


def _collect_uploaded_kg_evidence(keywords: list[str], limit: int = 8) -> list[dict]:
    """Query uploaded uncertain KG datasets for triples mentioning target ingredients/recipes."""
    if not keywords:
        return []
    try:
        kg_sum = kg_service.summary()
        if not kg_sum.get("available") or not kg_sum.get("dataset"):
            return []
        dataset_id = kg_sum["dataset"]["id"]
        seen: set[int] = set()
        collected: list[dict] = []
        for kw in keywords[:6]:
            if not kw:
                continue
            page = kg_service.triples(dataset_id, kw, 1, 5)
            for item in page.get("items", []):
                if item["id"] not in seen:
                    seen.add(item["id"])
                    collected.append(item)
                if len(collected) >= limit:
                    return collected
        return collected
    except Exception:
        return []


def _build_recipe_subgraph(question: str, recipe: dict | None, targets: dict, likes_names: list[str],
                           dislikes_names: list[str], uploaded_triples: list[dict]) -> dict:
    """Build an interactive attribute/entity subgraph for KG QA visualization (inspired by GIS QA attribute graph)."""
    nodes: list[dict] = []
    edges: list[dict] = []
    node_ids: set[str] = set()

    def add_node(nid: str, label: str, ntype: str, attrs: dict | None = None):
        if nid not in node_ids:
            node_ids.add(nid)
            nodes.append({"id": nid, "label": label, "type": ntype, "attrs": attrs or {}})

    if recipe is None:
        return {"focus": None, "nodes": [], "edges": []}

    focus_id = f"recipe::{recipe['id']}"
    add_node(focus_id, recipe["name"], "食谱", {
        "综合匹配分": recipe["score"],
        "营养适配分": recipe["nutrition_score"],
        "偏好匹配分": recipe["preference_score"],
        "份数": f"{recipe['servings']} 份",
    })

    for part in recipe["ingredients"]:
        is_tail = part["name"] in recipe.get("tail_ingredients", [])
        ing_id = f"ingredient::{part['name']}"
        add_node(ing_id, part["name"], "长尾食材" if is_tail else "食材", {
            "用量": f"{part['grams']} g",
            "类型": "长尾食材" if is_tail else "常规食材",
            "是否偏好": "是" if part["name"] in likes_names else "否",
        })
        edges.append({
            "id": f"e-ing-{part['name']}",
            "source": focus_id,
            "target": ing_id,
            "relation": f"包含 {part['grams']}g",
            "kind": "observed",
        })

    for key in NUTRIENTS:
        val = recipe["nutrition"][key]
        target_val = targets.get(key)
        label_name = LABELS[key].split(" ")[0]
        unit = LABELS[key].split(" ")[1] if " " in LABELS[key] else ""
        attr_id = f"nutrient::{key}"
        attrs = {"当前每份": f"{val} {unit}"}
        if target_val is not None:
            attrs["用户目标"] = f"{target_val} {unit}"
        add_node(attr_id, f"{label_name} {val}{unit}", "营养属性", attrs)
        edges.append({
            "id": f"e-nut-{key}",
            "source": focus_id,
            "target": attr_id,
            "relation": "目标对齐" if target_val is not None else "营养值",
            "kind": "target" if target_val is not None else "attribute",
        })

    for link in recipe.get("inferred_links", []):
        req_id = f"tail::{link['requested']}"
        add_node(req_id, link["requested"], "长尾食材", {"角色": "用户偏好（长尾补偿）", "补偿分数": link["score"]})
        matched_id = f"ingredient::{link['matched']}"
        if matched_id in node_ids:
            edges.append({
                "id": f"e-comp-{link['requested']}-{link['matched']}",
                "source": req_id,
                "target": matched_id,
                "relation": f"长尾补偿 ({link['score']:.2f})",
                "kind": "inferred",
            })

    for triple in uploaded_triples[:4]:
        h_id = f"kg::{triple['head']}"
        t_id = f"kg::{triple['tail']}"
        # Reuse ingredient node if name matches
        if f"ingredient::{triple['head']}" in node_ids:
            h_id = f"ingredient::{triple['head']}"
        else:
            add_node(h_id, triple["head"], triple.get("head_type") or "营养实体", {"来源": triple["source"]})
        if f"ingredient::{triple['tail']}" in node_ids:
            t_id = f"ingredient::{triple['tail']}"
        else:
            add_node(t_id, triple["tail"], triple.get("tail_type") or "营养实体", {"来源": triple["source"]})
        edges.append({
            "id": f"e-kg-{triple['id']}",
            "source": h_id,
            "target": t_id,
            "relation": f"{triple['relation']} ({int((triple.get('confidence') or 0) * 100)}%)",
            "kind": "kg",
        })

    return {"focus": focus_id, "nodes": nodes, "edges": edges}


def predict_recipe_qa(question: str, engine: Engine, overrides: dict | None = None) -> dict:
    """Parse personalized nutrition QA, search KG subgraph, and determine KG hit vs miss."""
    if not isinstance(question, str) or not question.strip():
        raise ValueError("请输入个性化的营养问题")
    clean_q = question.strip()
    targets, likes, dislikes = parse_request(clean_q, engine)

    # Apply optional user refinements from UI
    if isinstance(overrides, dict):
        if isinstance(overrides.get("targets"), dict):
            targets = {
                k: float(v)
                for k, v in overrides["targets"].items()
                if k in NUTRIENTS and v not in (None, "") and float(v) > 0
            }
        if isinstance(overrides.get("likes"), list):
            likes = [x for x in overrides["likes"] if isinstance(x, str) and x in engine.ingredients]
        if isinstance(overrides.get("dislikes"), list):
            dislikes = [x for x in overrides["dislikes"] if isinstance(x, str) and x in engine.ingredients]

    likes_names = [engine.ingredients[x]["name"] for x in likes if x in engine.ingredients]
    dislikes_names = [engine.ingredients[x]["name"] for x in dislikes if x in engine.ingredients]

    # Detect unindexed ingredients explicitly mentioned in question (triggers KG miss cleanly)
    unknown_mentions: list[str] = []
    for match in re.findall(r"(?:想要|想吃|加入|包含|搭配|用)([\u4e00-\u9fff]{2,6}?)(?:做|的|食谱|餐|菜|，|,|。|、|$)", clean_q):
        token = match.strip()
        if not token or any(w in token for w in ("高蛋白", "低脂", "低钠", "低卡", "减脂", "增肌", "健康", "营养", "清淡", "一份", "一道")):
            continue
        if not any(token in ing["name"] or ing["name"] in token for ing in engine.ingredients.values()):
            unknown_mentions.append(token)

    candidates = engine.recommend(targets, likes, dislikes, limit=5, kg_pairs=_load_kg_pairing_edges())

    # Evaluate whether the top candidate truly satisfies the personalized query in KG
    miss_reasons: list[str] = []
    kg_hit = False
    best = candidates[0] if candidates else None

    if not candidates:
        miss_reasons.append("剔除禁忌/排除食材后，当前营养知识图谱中没有可用的候选食谱。")
    else:
        # Check target deviations
        exceeded: list[str] = []
        for key, target in targets.items():
            actual = best["nutrition"][key]
            if key == "sodium_mg":
                if actual > target * 1.25:
                    exceeded.append(f"{LABELS[key]} 实际 {actual} 高于上限 {target}")
            elif key == "fiber_g":
                if actual < target * 0.75:
                    exceeded.append(f"{LABELS[key]} 实际 {actual} 低于下限 {target}")
            else:
                if abs(actual - target) / target > 0.35:
                    exceeded.append(f"{LABELS[key]} 实际 {actual} 与目标 {target} 偏差超过 35%")

        if exceeded:
            miss_reasons.append("现有营养知识图谱食谱与解析出的营养目标差距较大：" + "；".join(exceeded[:3]) + "。")
        if likes and best["preference_score"] <= 0:
            miss_reasons.append(f"现有食谱均未直接包含偏好食材（{'、'.join(likes_names)}），且无足够置信度的长尾补偿路径。")
        if unknown_mentions:
            miss_reasons.append(f"问题中提到的食材/需求（{'、'.join(unknown_mentions)}）尚未在当前营养 KG 节点中建立完整食谱映射。")

        kg_hit = len(miss_reasons) == 0 and (best["nutrition_score"] >= 0.72 if targets else True)
        if not kg_hit and not miss_reasons:
            miss_reasons.append(f"最接近食谱“{best['name']}”的营养匹配分仅为 {best['nutrition_score']:.2f}，未达到 KG 直接作答阈值（0.72）。")

    keywords = likes_names + ([p["name"] for p in best["ingredients"]] if best else [])
    uploaded_triples = _collect_uploaded_kg_evidence(keywords)
    subgraphs = {}
    if kg_hit:
        for cand in candidates:
            cand_keywords = likes_names + [p["name"] for p in cand["ingredients"]]
            cand_triples = _collect_uploaded_kg_evidence(cand_keywords, limit=6)
            subgraphs[cand["id"]] = _build_recipe_subgraph(clean_q, cand, targets, likes_names, dislikes_names, cand_triples)
    subgraph = subgraphs.get(best["id"], {"focus": None, "nodes": [], "edges": []}) if (kg_hit and best) else {"focus": None, "nodes": [], "edges": []}

    semantic_elements = {
        "what": "个性化营养食谱匹配与生成",
        "how": "、".join(f"{LABELS[k]}={v}" for k, v in targets.items()) if targets else "默认均衡营养目标",
        "preferences": likes_names,
        "exclusions": dislikes_names,
        "unknown_mentions": unknown_mentions,
    }

    if kg_hit and best:
        answer_summary = (
            f"已为你匹配到现成食谱「{best['name']}」（综合匹配 {best['score']:.2f}，"
            f"营养匹配 {best['nutrition_score']:.2f}，口味匹配 {best['preference_score']:.2f}）。"
            f"每份约 {best['nutrition']['energy_kcal']} kcal、蛋白质 {best['nutrition']['protein_g']} g、"
            f"脂肪 {best['nutrition']['fat_g']} g、碳水 {best['nutrition']['carbs_g']} g、"
            f"膳食纤维 {best['nutrition']['fiber_g']} g、钠 {best['nutrition']['sodium_mg']} mg。"
        )
    else:
        answer_summary = (
            "现有食谱库中没有完全符合全部条件的现成食谱。建议进入下一步「调整克重并生成」，"
            "在最接近的基础食谱上自动调整每种食材用量，再由大模型生成定制食谱。"
        )

    return {
        "question": clean_q,
        "parsed": {
            "targets": targets,
            "likes": likes,
            "likes_names": likes_names,
            "dislikes": dislikes,
            "dislikes_names": dislikes_names,
            "semantic_elements": semantic_elements,
        },
        "kg_hit": kg_hit,
        "miss_reasons": miss_reasons,
        "answer_summary": answer_summary,
        "matched_recipes": candidates if kg_hit else [],
        "closest_recipe": best,
        "fallback_candidates": candidates[:3],
        "subgraph": subgraph,
        "subgraphs": subgraphs,
        "kg_evidence": uploaded_triples,
    }


def rag_generate_recipe(
    question: str,
    engine: Engine,
    recipe_id: str,
    targets: dict,
    likes: list[str] | None = None,
    dislikes: list[str] | None = None,
    model_id: str | None = None,
    custom_grams: dict[str, float] | None = None,
) -> dict:
    """Refine ingredient grams to hit nutrition targets and feed RAG context to LLM to synthesize final recipe."""
    effective_model_id = model_id or model_catalog()["default"] or "knowledge"
    clean_targets = {
        k: float(v)
        for k, v in (targets or {}).items()
        if k in NUTRIENTS and v not in (None, "") and float(v) > 0
    }
    if not clean_targets:
        clean_targets = {"energy_kcal": 550.0, "protein_g": 35.0, "fat_g": 20.0, "carbs_g": 60.0, "fiber_g": 8.0, "sodium_mg": 500.0}

    recipe = next((r for r in engine.recipes if r["id"] == recipe_id), None)
    if recipe is None:
        raise ValueError("基础食谱不存在")

    # Build a working recipe that respects dislikes and injects requested liked ingredients if absent
    dislikes_set = set(dislikes or [])
    working_parts = [dict(p) for p in recipe["ingredients"] if p["id"] not in dislikes_set]
    if not working_parts:
        working_parts = [dict(p) for p in recipe["ingredients"]]
    injected_names: list[str] = []
    if not custom_grams:
        existing_ids = {p["id"] for p in working_parts}
        for like_id in (likes or []):
            if like_id in engine.ingredients and like_id not in existing_ids and like_id not in dislikes_set and len(working_parts) < 6:
                ing = engine.ingredients[like_id]
                cat = (ing.get("category") or "").lower()
                init_g = 10.0 if any(w in cat or w in ing["name"] for w in ("油", "脂", "酱")) else (70.0 if any(w in cat for w in ("菜", "蔬", "菌")) else 90.0)
                working_parts.append({"id": like_id, "grams": init_g})
                existing_ids.add(like_id)
                injected_names.append(ing["name"])
    working_recipe = {
        "id": recipe["id"],
        "name": recipe["name"] + (f"（融入{'+'.join(injected_names)}）" if injected_names else ""),
        "servings": recipe["servings"],
        "ingredients": working_parts,
    }

    if custom_grams and isinstance(custom_grams, dict):
        # Match user-provided custom grams (including previously injected ingredients)
        custom_parts = []
        for ing_id, val in custom_grams.items():
            if ing_id in engine.ingredients:
                custom_parts.append({"id": ing_id, "grams": round(max(1.0, float(val)), 1)})
        if custom_parts:
            working_recipe["ingredients"] = custom_parts
        grams_list = [p["grams"] for p in working_recipe["ingredients"]]
        nutrition, deviations, max_dev, passed = verify_recipe(engine, working_recipe, grams_list, clean_targets)
        refined = {
            "source_id": recipe["id"],
            "source_name": working_recipe["name"],
            "servings": working_recipe["servings"],
            "ingredients": [
                {"id": p["id"], "name": engine.ingredients[p["id"]]["name"], "grams": g}
                for p, g in zip(working_recipe["ingredients"], grams_list)
            ],
            "nutrition": nutrition,
            "targets": clean_targets,
            "deviations": deviations,
            "max_deviation": round(max_dev, 4),
            "passed": passed,
            "tolerance": 0.05,
            "iterations": 0,
            "method": "用户手动精调克重 + 逐项营养验算",
        }
    else:
        refined = generate(engine, recipe_id, clean_targets, source_override=working_recipe)

    likes_names = [engine.ingredients[x]["name"] for x in (likes or []) if x in engine.ingredients]
    dislikes_names = [engine.ingredients[x]["name"] for x in (dislikes or []) if x in engine.ingredients]
    ing_names = [p["name"] for p in refined["ingredients"]]
    kg_evidence = _collect_uploaded_kg_evidence(likes_names + ing_names, limit=6)

    rag_context = {
        "user_question": question or "按目标生成个性化营养食谱",
        "nutrition_targets": clean_targets,
        "likes": likes_names,
        "dislikes": dislikes_names,
        "base_recipe": refined["source_name"],
        "refined_ingredients": refined["ingredients"],
        "verified_nutrition": refined["nutrition"],
        "target_passed": refined["passed"],
        "kg_triples": [
            f"{t['head']} -{t['relation']}-> {t['tail']}（置信度 {int((t['confidence'] or 0)*100)}%）"
            for t in kg_evidence
        ],
    }

    prompt = (
        "你是专业个性化营养食谱生成助手。系统在营养知识图谱中未找到直接匹配的食谱，"
        "已完成食材克重精调（Refining）与营养验算。请严格依据以下 RAG 上下文中的精准克重和营养数值生成一份中文食谱方案，"
        "包含：1）推荐食谱标题与定位；2）精准食材清单（禁止擅自改动克重）；3）简要烹饪步骤；4）营养达标分析与偏好/禁忌说明。\n"
        + json.dumps(rag_context, ensure_ascii=False, indent=2)
    )
    messages = [
        {"role": "system", "content": "你是营养食谱 RAG 生成助手。所有营养数值和克重必须严格以程序验算结果为准，禁止编造。"},
        {"role": "user", "content": prompt},
    ]

    llm_text, saved_mode, status_note = _invoke_llm_messages(effective_model_id, messages)
    if llm_text is None:
        parts_lines = "\n".join(f"- {p['name']}：{p['grams']} g" for p in refined["ingredients"])
        nut = refined["nutrition"]
        target_status = "六项营养目标全部通过（偏差均在 ±5% 容差内）" if refined["passed"] else f"已逼近目标（当前最大约束偏差 {refined['max_deviation']*100:.1f}%）"
        pref_text = f"偏好食材：{'、'.join(likes_names)}" if likes_names else "偏好食材：无特别指定"
        excl_text = f"已排除禁忌：{'、'.join(dislikes_names)}" if dislikes_names else "排除食材：无"
        evidence_lines = (
            "\n".join(f"- {line}" for line in rag_context["kg_triples"])
            if rag_context["kg_triples"]
            else "- 已依据营养成分表及基础食谱共现关系构建配比"
        )
        llm_text = (
            f"【定制食谱】{refined['source_name']}（精调版）\n\n"
            f"1. 需求核对\n"
            f"- 饮食需求：{rag_context['user_question']}\n"
            f"- {pref_text}；{excl_text}\n"
            f"- 验算结果：{target_status}\n\n"
            f"2. 调整后的食材用量（{refined['servings']} 份）\n"
            f"{parts_lines}\n\n"
            f"3. 每份精确营养值\n"
            f"- 能量：{nut['energy_kcal']} kcal | 蛋白质：{nut['protein_g']} g | 脂肪：{nut['fat_g']} g\n"
            f"- 碳水化合物：{nut['carbs_g']} g | 膳食纤维：{nut['fiber_g']} g | 钠：{nut['sodium_mg']} mg\n\n"
            f"4. 建议烹饪方式\n"
            f"- 主料按调整后的克重称量清洗；采用少油快炒、清蒸或水煮方式保留膳食纤维与蛋白质，控制用盐量以满足低钠要求。\n\n"
            f"5. 营养参考依据\n"
            f"{evidence_lines}"
        )

    return {
        "refined": refined,
        "rag_context": rag_context,
        "generated_text": llm_text,
        "model_used": saved_mode,
        "llm_status": status_note,
    }
