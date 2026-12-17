import json
import os
from pathlib import Path
import tempfile
import unittest

import assistant_service
from core import Engine
import kg_service
import model_service


class AnnotationFeaturesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_model_db = os.environ.get("NUTRI_MODEL_DB")
        self.old_kg_db = kg_service.DB_PATH
        os.environ["NUTRI_MODEL_DB"] = str(Path(self.tmp.name) / "models.sqlite")
        kg_service.DB_PATH = Path(self.tmp.name) / "kg.sqlite"
        demo_path = Path(__file__).resolve().parent.parent / "data" / "demo.json"
        self.engine = Engine(json.loads(demo_path.read_text(encoding="utf-8")))

    def tearDown(self):
        if self.old_model_db is None:
            os.environ.pop("NUTRI_MODEL_DB", None)
        else:
            os.environ["NUTRI_MODEL_DB"] = self.old_model_db
        kg_service.DB_PATH = self.old_kg_db
        self.tmp.cleanup()

    def test_model_center_crud_and_catalog_sync(self):
        listing = model_service.list_models()
        self.assertEqual(listing["summary"]["api_count"], 7)
        self.assertEqual(listing["summary"]["local_count"], 13)

        created = model_service.create_model({
            "name": "custom-nutri-llm",
            "model_type": "api",
            "description": "测试模型",
            "api_key": "sk-test-1234567890",
            "base_url": "https://api.example.com/v1",
            "provider": "custom",
            "status": "available",
        })
        self.assertTrue(created["has_api_key"])
        self.assertIn("...", created["api_key_masked"])

        catalog = assistant_service.model_catalog()
        self.assertTrue(any(m["label"] == "custom-nutri-llm" for m in catalog["models"]))
        self.assertFalse(any(m["provider"] == "系统内置" for m in catalog["models"]))
        default_item = next(m for m in catalog["models"] if m["id"] == catalog["default"])
        self.assertIn("deepseek", default_item["label"].lower())

        updated = model_service.update_model(created["id"], {
            "name": "custom-nutri-llm-v2",
            "model_type": "api",
            "description": "更新描述",
            "api_key": "",
            "keep_existing_key": True,
            "base_url": "https://api.example.com/v1",
            "provider": "custom",
            "status": "disabled",
        })
        self.assertEqual(updated["name"], "custom-nutri-llm-v2")
        self.assertTrue(updated["has_api_key"])
        self.assertEqual(updated["status"], "disabled")

        after_delete = model_service.delete_model(created["id"])
        self.assertFalse(any(m["id"] == created["id"] for m in after_delete["items"]))

    def test_kg_validate_and_quadruple_crud(self):
        valid_csv = "head,relation,tail,confidence,evidence,source,head_type,tail_type\n菠菜,富含,铁,0.9,文献记录,测试,食材,营养素\n"
        check_ok = kg_service.validate_dataset({"filename": "ok.csv", "content": valid_csv})
        self.assertTrue(check_ok["valid"])
        self.assertEqual(check_ok["valid_rows"], 1)
        self.assertEqual(len(check_ok["preview"]), 1)

        bad_csv = "head,relation,tail,confidence\n菠菜,富含,铁,1.5\n"
        check_bad = kg_service.validate_dataset({"filename": "bad.csv", "content": bad_csv})
        self.assertFalse(check_bad["valid"])
        self.assertEqual(check_bad["error_rows"], 1)

        imported = kg_service.import_dataset({
            "filename": "ok.csv",
            "content": valid_csv,
            "dataset_name": "测试营养图谱",
            "source": "单元测试",
        })
        did = imported["dataset"]["id"]

        created = kg_service.create_triple({
            "dataset_id": did,
            "head": "豆腐",
            "relation": "搭配示例",
            "tail": "青椒",
            "confidence": 0.88,
            "head_type": "食材",
            "tail_type": "食材",
            "source": "测试录入",
            "evidence": "家常高蛋白组合",
        })
        self.assertEqual(created["head"], "豆腐")

        updated = kg_service.update_triple(created["id"], {
            "head": "豆腐",
            "relation": "推荐搭配",
            "tail": "西兰花",
            "confidence": 0.93,
            "head_type": "食材",
            "tail_type": "食材",
            "source": "测试修改",
            "evidence": "更新依据",
        })
        self.assertEqual(updated["tail"], "西兰花")

        filtered = kg_service.triples(did, q="", page=1, page_size=20, relation="推荐搭配", min_confidence=0.9)
        self.assertEqual(filtered["total"], 1)

        after_del = kg_service.delete_triple(created["id"])
        self.assertEqual(after_del["edge_count"], 1)
        self.assertTrue(len(after_del["top_entities"]) >= 1)

    def test_recipe_qa_hit_miss_and_rag_refining(self):
        # 1. KG Hit case
        hit = assistant_service.predict_recipe_qa(
            "推荐一份约 550 kcal、蛋白质 35 g、低钠 500 mg、喜欢豆腐、不吃三文鱼的食谱",
            self.engine,
        )
        self.assertTrue(hit["kg_hit"])
        self.assertTrue(len(hit["matched_recipes"]) >= 1)
        self.assertTrue(len(hit["subgraph"]["nodes"]) >= 5)
        self.assertTrue(len(hit["subgraph"]["edges"]) >= 4)
        self.assertEqual(len(hit["subgraphs"]), len(hit["matched_recipes"]))

        # 2. KG Miss case
        miss = assistant_service.predict_recipe_qa(
            "我想要能量 420 kcal、蛋白质 50 g、脂肪 8 g、低钠 200 mg、搭配黑松露和鸡胸肉的减脂增肌餐",
            self.engine,
        )
        self.assertFalse(miss["kg_hit"])
        self.assertTrue(len(miss["miss_reasons"]) >= 1)
        self.assertIsNotNone(miss["closest_recipe"])

        # 3. Refining + RAG generation
        rag = assistant_service.rag_generate_recipe(
            question=miss["question"],
            engine=self.engine,
            recipe_id=miss["closest_recipe"]["id"],
            targets={"energy_kcal": 500, "protein_g": 42, "fat_g": 12, "carbs_g": 55, "fiber_g": 4, "sodium_mg": 150},
            likes=miss["parsed"]["likes"],
            dislikes=miss["parsed"]["dislikes"],
            model_id="knowledge",
        )
        self.assertIn("generated_text", rag)
        self.assertIn("refined", rag)
        self.assertTrue(len(rag["refined"]["ingredients"]) >= 1)

    def test_parsing_energy_unit_and_compound_negation(self):
        targets, likes, dislikes = assistant_service.parse_request(
            "推荐一份约 550 kcal、蛋白质 35 g、低钠 500 mg、喜欢豆腐和羽衣甘蓝、不吃三文鱼和鸡胸肉的食谱",
            self.engine,
        )
        self.assertEqual(targets.get("energy_kcal"), 550.0)
        self.assertEqual(targets.get("protein_g"), 35.0)
        self.assertEqual(targets.get("sodium_mg"), 500.0)
        self.assertIn("tofu", likes)
        self.assertIn("kale", likes)
        self.assertIn("salmon", dislikes)
        self.assertIn("chicken", dislikes)
        self.assertNotIn("chicken", likes)

        neg_targets, _, _ = assistant_service.parse_request("不要高蛋白也不要低脂", self.engine)
        self.assertNotIn("protein_g", neg_targets)
        self.assertNotIn("fat_g", neg_targets)

    def test_kg_quadruple_feeds_recommendation_scoring(self):
        csv_data = "head,relation,tail,confidence,evidence,source,head_type,tail_type\n羽衣甘蓝,推荐搭配,鸡胸肉,0.96,测试图谱反哺,单元测试,长尾食材,食材\n"
        kg_service.import_dataset({
            "filename": "feedback.csv",
            "content": csv_data,
            "dataset_name": "反哺测试图谱",
            "source": "单元测试",
        })
        kg_edges = assistant_service._load_kg_pairing_edges()
        recs = self.engine.recommend({"energy_kcal": 550}, ["kale"], [], kg_pairs=kg_edges)
        chicken_rec = next(
            r for r in recs
            if any(p["name"] == "鸡胸肉" for p in r["ingredients"])
            and all(p["name"] != "羽衣甘蓝" for p in r["ingredients"])
        )
        self.assertTrue(any(link.get("origin") == "kg" and link["matched"] == "鸡胸肉" for link in chicken_rec["inferred_links"]))

    def test_refining_culinary_bounds_and_preference_injection(self):
        rag = assistant_service.rag_generate_recipe(
            question="我想要能量 420 kcal、蛋白质 50 g、脂肪 8 g、低钠 200 mg、喜欢羽衣甘蓝的鸡胸肉餐",
            engine=self.engine,
            recipe_id="r1",
            targets={"energy_kcal": 420, "protein_g": 50, "fat_g": 8, "sodium_mg": 200},
            likes=["kale"],
            dislikes=["salmon"],
            model_id="knowledge",
        )
        parts = {p["id"]: p["grams"] for p in rag["refined"]["ingredients"]}
        # Culinary bounds prevent extreme oil (>20g) or mushroom/veg (>250g)
        if "oil" in parts:
            self.assertLessEqual(parts["oil"], 20.0)
        for ing_id, grams in parts.items():
            self.assertLessEqual(grams, 300.0)
        # Preferred ingredient (kale) injected into refined recipe
        self.assertIn("kale", parts)

    def test_bidirectional_link_prediction_supports_tail_only_entity(self):
        import prediction_service
        csv_data = "\n".join([
            "head,relation,tail,confidence,evidence,source,head_type,tail_type",
            "菜品A,包含,菠菜,0.9,共现,测试,食谱,食材",
            "菜品A,包含,羽衣甘蓝,0.9,共现,测试,食谱,食材",
            "菠菜,搭配示例,豆腐,0.85,经典搭配,测试,食材,食材",
        ])
        imported = kg_service.import_dataset({
            "filename": "bidir.csv",
            "content": csv_data,
            "dataset_name": "双向邻域测试",
            "source": "单元测试",
        })
        did = imported["dataset"]["id"]
        task = prediction_service.create_task({
            "name": "入边长尾预测",
            "dataset_id": did,
            "target_name": "羽衣甘蓝",
            "target_type": "食材",
            "relation": "搭配示例",
            "max_candidates": 5,
        })
        self.assertTrue(any(c["tail"] == "豆腐" for c in task["candidates"]))


if __name__ == "__main__":
    unittest.main()
