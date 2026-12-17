"""Deterministic portion adjustment with explicit nutrient verification."""

from __future__ import annotations

import math

from core import NUTRIENTS, Engine


def verify_recipe(engine: Engine, source: dict, grams_list: list[float], targets: dict, tolerance: float = 0.05):
    result_recipe = {
        "servings": source["servings"],
        "ingredients": [{"id": p["id"], "grams": round(g, 1)} for p, g in zip(source["ingredients"], grams_list)],
    }
    actual = engine.nutrition(result_recipe)
    deviations = {}
    for key, target in targets.items():
        if key not in NUTRIENTS or target <= 0:
            continue
        value = actual[key]
        if key == "fiber_g":
            deviations[key] = round(max(0.0, (target - value) / target), 4)
        elif key == "sodium_mg":
            deviations[key] = round(max(0.0, (value - target) / target), 4)
        else:
            deviations[key] = round(abs(value - target) / target, 4)
    max_dev = max(deviations.values()) if deviations else 0.0
    passed = all(v <= tolerance for v in deviations.values()) if deviations else True
    return actual, deviations, max_dev, passed


def _culinary_bounds(ingredient: dict, original_grams: float) -> tuple[float, float]:
    """Category-aware culinary portion bounds so oil/vegetables stay realistic."""
    cat = (ingredient.get("category") or "").lower()
    name = (ingredient.get("name") or "").lower()
    if any(w in cat or w in name for w in ("油", "脂", "酱", "调味", "盐", "oil", "sauce")):
        low = max(1.0, round(original_grams * 0.3, 1))
        high = min(20.0, max(15.0, round(original_grams * 2.0, 1)))
        return low, max(low, high)
    if any(w in cat or w in name for w in ("菜", "蔬", "菌", "菇", "vegetable", "mushroom", "kale", "spinach")):
        low = max(20.0, round(original_grams * 0.35, 1))
        high = min(250.0, max(180.0, round(original_grams * 2.0, 1)))
        return low, max(low, high)
    low = max(15.0, round(original_grams * 0.3, 1))
    high = min(300.0, max(200.0, round(original_grams * 2.2, 1)))
    return low, max(low, high)


def generate(engine: Engine, recipe_id: str, targets: dict, tolerance: float = 0.05,
             source_override: dict | None = None) -> dict:
    if source_override is not None:
        source = source_override
    else:
        if not isinstance(recipe_id, str):
            raise ValueError("请选择基础食谱")
        source = next((r for r in engine.recipes if r["id"] == recipe_id), None)
        if source is None:
            raise ValueError("基础食谱不存在")
    if not isinstance(targets, dict) or not targets:
        raise ValueError("至少填写一项营养目标")
    clean = {}
    for key, value in targets.items():
        if key not in NUTRIENTS or isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"营养目标 {key} 必须是正数")
        clean[key] = float(value)

    parts = source["ingredients"]
    original = [float(p["grams"]) for p in parts]
    vectors = [[engine.ingredients[p["id"]]["per_100g"][key] / (100 * source["servings"]) for key in NUTRIENTS] for p in parts]
    bounds = [_culinary_bounds(engine.ingredients[p["id"]], x) for p, x in zip(parts, original)]
    if any(low > high for low, high in bounds):
        raise ValueError("基础食谱克数超出优化范围")

    def values(grams):
        return {key: sum(vectors[i][j] * grams[i] for i in range(len(parts))) for j, key in enumerate(NUTRIENTS)}

    def deviations(nutrients):
        result = {}
        for key, target in clean.items():
            value = nutrients[key]
            if key == "fiber_g":
                result[key] = max(0.0, (target - value) / target)
            elif key == "sodium_mg":
                result[key] = max(0.0, (value - target) / target)
            else:
                result[key] = abs(value - target) / target
        return result

    def objective(grams):
        d = deviations(values(grams))
        # Regularizer favors practical culinary proportions when multiple solutions fit.
        return sum(x * x for x in d.values()) / len(d) + 0.004 * sum(((g - o) / max(o, 1)) ** 2 for g, o in zip(grams, original)) / len(grams)

    seeds = [original[:]]
    if "energy_kcal" in clean:
        current = values(original)["energy_kcal"]
        if current > 0:
            factor = clean["energy_kcal"] / current
            seeds.append([min(hi, max(lo, x * factor)) for x, (lo, hi) in zip(original, bounds)])
    best = min(seeds, key=objective)
    best_score = objective(best)
    steps = [0.5, 0.2, 0.1, 0.05, 0.02, 0.01]
    iterations = 0
    for step in steps:
        for _ in range(100):
            iterations += 1
            next_grams, next_score = best, best_score
            for i, amount in enumerate(best):
                for direction in (-1, 1):
                    candidate = best[:]
                    candidate[i] = min(bounds[i][1], max(bounds[i][0], amount + direction * max(original[i] * step, 0.25)))
                    score = objective(candidate)
                    if score + 1e-12 < next_score:
                        next_grams, next_score = candidate, score
            if next_grams is best:
                break
            best, best_score = next_grams, next_score
    # Displayed gram values are the values actually rechecked below.
    result_recipe = {"servings": source["servings"], "ingredients": [{"id": p["id"], "grams": round(g, 1)} for p, g in zip(parts, best)]}
    actual = engine.nutrition(result_recipe)
    d = deviations(actual)
    return {
        "source_id": recipe_id, "source_name": source["name"], "servings": source["servings"],
        "ingredients": [{"id": p["id"], "name": engine.ingredients[p["id"]]["name"], "grams": p["grams"]} for p in result_recipe["ingredients"]],
        "nutrition": actual, "targets": clean, "deviations": {key: round(value, 4) for key, value in d.items()},
        "max_deviation": round(max(d.values()), 4), "passed": all(value <= tolerance for value in d.values()),
        "tolerance": tolerance, "iterations": iterations,
        "method": "食谱模板克数优化；纤维按下限、钠按上限验算；其他指标按 ±5% 验算",
    }
