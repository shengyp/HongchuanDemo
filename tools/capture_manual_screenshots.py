"""Capture 34 live UI screenshots across all 5 functional modules for the operation manual."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import time

PYDEPS = Path(r"D:\第三个工作\.pydeps")
if PYDEPS.exists():
    sys.path.insert(0, str(PYDEPS))

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "docs" / "功能模块截图_2026-12"
OUT_DIR.mkdir(parents=True, exist_ok=True)
BASE_URL = os.environ.get("NUTRI_URL", "http://127.0.0.1:8765")
CHROME_EXE = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
SAMPLE_CSV = ROOT / "templates" / "食材知识三元组.csv"


def shot(page, name: str, full_page: bool = False):
    page.wait_for_timeout(450)
    target = OUT_DIR / name
    page.screenshot(path=str(target), full_page=full_page)
    print(f"[OK] {name}", flush=True)


def click_nav(page, text: str):
    page.locator("header.portal-header nav.portal-nav button", has_text=text).first.click()
    page.wait_for_timeout(600)


def click_subtab(page, text: str):
    page.locator("nav.portal-section-nav button.portal-subtab", has_text=text).first.click()
    page.wait_for_timeout(550)


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME_EXE if Path(CHROME_EXE).exists() else None,
            headless=True,
            args=["--no-sandbox", "--disable-gpu"],
        )
        context = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1.5)
        page = context.new_page()
        page.set_default_timeout(15000)

        # ==================== 模块 1：用户登录与大模型中心 (6 张) ====================
        page.goto(BASE_URL, wait_until="networkidle")
        page.wait_for_timeout(600)

        # If already logged in, sign out first to capture login screen cleanly
        if page.locator("button.portal-signout").count() > 0:
            page.locator("button.portal-signout").click()
            page.wait_for_timeout(500)

        # Switch to register tab and fill demo credentials for screenshot
        reg_btn = page.locator("button", has_text="注册").first
        if reg_btn.count() > 0:
            reg_btn.click()
            page.wait_for_timeout(300)
        inputs = page.locator("input")
        if inputs.count() >= 2:
            inputs.nth(0).fill("manual_user01")
            inputs.nth(1).fill("ManualPass123")
        shot(page, "m1_01_login.png")

        # Submit register or fallback to login
        submit_btn = page.locator("button[type='submit'], button", has_text="创建账号").first
        if submit_btn.count() > 0:
            submit_btn.click()
            page.wait_for_timeout(900)
        if page.locator("header.portal-header").count() == 0:
            # Already registered -> switch to login
            page.locator("button", has_text="登录").first.click()
            page.wait_for_timeout(300)
            inputs = page.locator("input")
            inputs.nth(0).fill("manual_user01")
            inputs.nth(1).fill("ManualPass123")
            page.locator("button[type='submit'], button", has_text="登录工作台").first.click()
            page.wait_for_selector("header.portal-header", timeout=10000)
            page.wait_for_timeout(600)

        # m1_02: Model Center Home
        click_nav(page, "大模型中心")
        page.wait_for_selector(".mc-group", timeout=10000)
        shot(page, "m1_02_model_center_home.png")

        # m1_03: Add Model Modal
        page.locator("button.mc-primary", has_text="添加模型").click()
        page.wait_for_selector(".mc-modal", timeout=5000)
        page.locator(".mc-modal input").first.fill("qwen-max-nutrition")
        page.locator(".mc-modal select").first.select_option("api")
        page.locator(".mc-modal textarea").fill("用于营养食谱问答与个性化食谱生成的通义千问 API 模型")
        shot(page, "m1_03_add_model_type.png")
        page.locator(".mc-modal-actions button.mc-secondary").click()
        page.wait_for_timeout(300)

        # m1_04: Edit API Model (deepseek-v3.2)
        ds_card = page.locator(".mc-card", has_text="deepseek-v3.2").first
        ds_card.locator("button.mc-icon-btn.edit").click()
        page.wait_for_selector(".mc-modal", timeout=5000)
        shot(page, "m1_04_edit_api_model.png")
        page.locator(".mc-modal-actions button.mc-secondary").click()
        page.wait_for_timeout(300)

        # m1_05: Edit Local Model (Qwen3-8B)
        qwen_card = page.locator(".mc-card", has_text="Qwen3-8B").first
        qwen_card.locator("button.mc-icon-btn.edit").click()
        page.wait_for_selector(".mc-modal", timeout=5000)
        shot(page, "m1_05_edit_local_model.png")
        page.locator(".mc-modal-actions button.mc-secondary").click()
        page.wait_for_timeout(300)

        # m1_06: 按关键词实时筛选大模型列表
        page.locator("input.mc-search").fill("GLM")
        page.wait_for_timeout(350)
        shot(page, "m1_06_model_search.png")

        # m1_07: 删除模型确认对话框
        page.locator(".mc-card").first.locator("button.mc-icon-btn.del").click()
        page.wait_for_selector(".mc-confirm", timeout=5000)
        shot(page, "m1_07_model_delete_confirm.png")
        page.locator(".mc-confirm button.mc-secondary").click()
        page.locator("input.mc-search").fill("")
        page.wait_for_timeout(300)

        # ==================== 模块 2：数据管理与知识图谱模块 (8 张) ====================
        click_nav(page, "数据管理与知识图谱")
        page.wait_for_selector(".kg-view-tabs", timeout=10000)
        page.wait_for_timeout(500)

        # m2_01: 用户营养知识管理 - 功能模块主页
        shot(page, "m2_01_kg_home.png")

        # m2_02: 数据管理（上传格式检查 + 四元组数据集管理）
        page.locator(".kg-view-tabs button", has_text="数据管理").click()
        page.wait_for_timeout(500)
        if SAMPLE_CSV.exists():
            page.locator("#kg-file").set_input_files(str(SAMPLE_CSV))
            page.wait_for_selector(".kg-check-panel", timeout=10000)
            page.evaluate("window.scrollTo(0, 260)")
            page.wait_for_timeout(450)
        shot(page, "m2_02_kg_upload_check.png")
        page.evaluate("window.scrollTo(0, 0)")

        # m2_03: 四元组列表展示 + 新增四元组 CRUD 弹窗
        page.locator("button.kg-primary-sm", has_text="新增四元组").click()
        page.wait_for_selector(".kg-triple-modal", timeout=5000)
        modal_inputs = page.locator(".kg-triple-modal input")
        modal_inputs.nth(0).fill("羽衣甘蓝")
        modal_inputs.nth(1).fill("长尾食材")
        modal_inputs.nth(2).fill("搭配示例")
        modal_inputs.nth(3).fill("0.91")
        modal_inputs.nth(4).fill("藜麦")
        modal_inputs.nth(5).fill("食材")
        modal_inputs.nth(6).fill("营养知识整理")
        page.locator(".kg-triple-modal textarea").fill("高纤维低钠轻食组合，适合长尾食材营养补偿示例")
        shot(page, "m2_03_kg_quadruple_crud.png")
        page.locator(".kg-triple-foot button.kg-light-button").click()
        page.wait_for_timeout(300)

        # m2_04: 查询与统计分析
        page.locator(".kg-view-tabs button", has_text="查询与统计分析").click()
        page.wait_for_timeout(600)
        shot(page, "m2_04_kg_query_stats.png")

        # m2_05: 营养数据管理（营养表与食谱组成导入）
        click_subtab(page, "营养数据管理")
        page.wait_for_timeout(500)
        shot(page, "m2_05_nutrition_data.png")

        # m2_06: 营养数据管理——USDA 官方营养源目录检索
        page.evaluate("window.scrollTo(0, 780)")
        page.wait_for_timeout(450)
        cat_input = page.locator("input.catalog-search")
        if cat_input.count() > 0:
            cat_input.fill("Broccoli")
            page.wait_for_timeout(350)
        shot(page, "m2_06_usda_catalog.png")
        if cat_input.count() > 0:
            cat_input.fill("")
        page.evaluate("window.scrollTo(0, 0)")

        # m2_07: 知识图谱可视化（关联分析）- 力导向图
        click_subtab(page, "知识图谱可视化")
        page.wait_for_selector(".kgx-svg", timeout=10000)
        page.wait_for_timeout(600)
        shot(page, "m2_07_kg_viz_graph.png")

        # m2_08: 知识图谱可视化（关联分析）- 环形布局 + 2 跳间接关联
        page.locator(".kgx-layout-actions button", has_text="环形").click()
        page.locator(".kgx-toolbar select").last.select_option("2")
        page.locator(".kgx-toolbar button[type='submit']").click()
        page.wait_for_timeout(700)
        shot(page, "m2_08_kg_viz_ring_depth2.png")

        # ==================== 模块 3：营养食材关联分析模块 (8 张) ====================
        click_nav(page, "营养食材关联分析")
        page.wait_for_timeout(700)

        # m3_01: 食谱链接预测主页
        shot(page, "m3_01_link_pred_home.png")

        # m3_02: 新建搭配预测任务弹窗
        create_lp_btn = page.locator("button.lp-primary, .lp-task-list button", has_text="新建").first
        if create_lp_btn.count() == 0:
            create_lp_btn = page.locator(".lp-task-list button", has_text="新建任务").first
        if create_lp_btn.count() > 0:
            create_lp_btn.click()
            page.wait_for_selector(".lp-modal", timeout=8000)
            page.wait_for_timeout(500)
            page.locator(".lp-modal input").first.fill("羽衣甘蓝搭配关系预测")
            entity_btn = page.locator(".lp-entity-list button", has_text="羽衣甘蓝").first
            if entity_btn.count() == 0:
                entity_btn = page.locator(".lp-entity-list button", has_text="菠菜").first
            if entity_btn.count() == 0:
                entity_btn = page.locator(".lp-entity-list button").first
            if entity_btn.count() > 0:
                entity_btn.click()
                page.wait_for_timeout(300)
            shot(page, "m3_02_link_pred_create.png")
            # Submit to generate task results
            page.locator(".lp-modal-actions button.lp-primary").click()
            page.wait_for_timeout(900)
        else:
            shot(page, "m3_02_link_pred_create.png")

        # m3_03: 搭配预测候选排序与相似食材依据（若有含建议的历史任务优先展示）
        good_task = page.locator(".lp-task-item").filter(has_not_text="0 条建议").first
        if good_task.count() > 0:
            good_task.click()
            page.wait_for_timeout(500)
        page.evaluate("window.scrollTo(0, 440)")
        page.wait_for_timeout(400)
        shot(page, "m3_03_link_pred_result.png")
        page.evaluate("window.scrollTo(0, 0)")

        # m3_04: 食谱预测 - 01 输入饮食需求 + 手动微调条件
        click_subtab(page, "食谱预测")
        page.wait_for_selector(".rp-search-card", timeout=8000)
        page.locator(".rp-search-row button.rp-btn-ghost", has_text="手动微调条件").click()
        page.wait_for_timeout(500)
        shot(page, "m3_04_recipe_pred_query.png")

        # m3_05: 食谱预测 - 02 匹配食谱与依据 + 食谱营养关系图
        page.locator(".rp-search-row button.rp-btn-ghost", has_text="收起").click()
        page.locator(".rp-hot-row button").nth(0).click()
        page.wait_for_selector(".rp-qa-dual", timeout=10000)
        page.evaluate("window.scrollTo(0, 420)")
        page.wait_for_timeout(550)
        shot(page, "m3_05_recipe_pred_kg_hit.png")

        # m3_06: 切换候选食谱 + 点击右侧属性子图节点查看详情
        cand_btns = page.locator(".rp-cand-tabs button")
        if cand_btns.count() > 1:
            cand_btns.nth(1).click()
            page.wait_for_timeout(400)
        svg_nodes = page.locator(".rp-svg-node")
        if svg_nodes.count() > 2:
            svg_nodes.nth(2).click()
            page.wait_for_timeout(350)
        page.evaluate("window.scrollTo(0, 460)")
        page.wait_for_timeout(350)
        shot(page, "m3_06_recipe_pred_subgraph_switch.png")

        # m3_07: 食谱预测 - 03 KG 未命中提示界面
        page.evaluate("window.scrollTo(0, 0)")
        page.locator(".rp-hot-row button").nth(2).click()
        page.wait_for_selector(".rp-miss-screen", timeout=10000)
        page.evaluate("window.scrollTo(0, 180)")
        page.wait_for_timeout(500)
        shot(page, "m3_07_recipe_pred_kg_miss.png")

        # m3_08: 食谱预测 - 04 Refining 食材用量 + RAG 喂给 LLM 生成食谱
        page.locator(".rp-miss-actions button.rp-btn-primary").click()
        page.wait_for_selector(".rp-generated-output", timeout=15000)
        page.evaluate("window.scrollTo(0, 260)")
        page.wait_for_timeout(600)
        shot(page, "m3_08_recipe_pred_refine_rag.png")

        # ==================== 模块 4：营养食谱 DIY 与评估模块 (6 张) ====================
        page.evaluate("window.scrollTo(0, 0)")
        click_nav(page, "营养食谱 DIY")
        page.wait_for_timeout(700)

        # 填充示例自拟食谱名称与 3 种食材
        load_demo = page.locator("button", has_text="载入示例食谱").first
        if load_demo.count() > 0:
            load_demo.click()
            page.wait_for_timeout(500)
        else:
            name_input = page.locator("input[placeholder*='菠菜豆腐米饭']").first
            if name_input.count() > 0:
                name_input.fill("豆腐菠菜营养米饭")
            add_btn = page.locator("button", has_text="添加食材").first
            if add_btn.count() > 0:
                add_btn.click()
                page.wait_for_timeout(250)
                add_btn.click()
                page.wait_for_timeout(250)

        # m4_01: DIY 食谱录入顶部视图
        shot(page, "m4_01_diy_input.png")

        # m4_02: 聚焦营养目标与操作按钮区域
        page.evaluate("window.scrollTo(0, 160)")
        page.wait_for_timeout(300)
        shot(page, "m4_02_diy_targets.png")

        # 精确点击“查找相关食谱并评分”提交按钮
        assess_btn = page.locator("button", has_text="查找相关食谱并评分").first
        if assess_btn.count() > 0:
            assess_btn.click()
            page.wait_for_timeout(1000)

        # m4_03: 综合评分结果卡片
        page.evaluate("window.scrollTo(0, 620)")
        page.wait_for_timeout(450)
        shot(page, "m4_03_diy_score_result.png")

        # m4_04: 六项营养逐项核算卡片
        page.evaluate("window.scrollTo(0, 1080)")
        page.wait_for_timeout(450)
        shot(page, "m4_04_diy_nutrient_check.png")

        # m4_05: 食材搭配依据与结果说明
        page.evaluate("window.scrollTo(0, 1520)")
        page.wait_for_timeout(450)
        shot(page, "m4_05_diy_evidence_detail.png")

        # m4_06: 食谱效果对比（填入示例数据并生成可视化对比结果）
        page.evaluate("window.scrollTo(0, 0)")
        click_subtab(page, "食谱效果对比")
        page.wait_for_timeout(500)
        ex_btn = page.locator("button", has_text="试用示例数据").first
        if ex_btn.count() > 0:
            ex_btn.click()
            page.wait_for_timeout(300)
        gen_btn = page.locator("button", has_text="查看对比结果").first
        if gen_btn.count() > 0:
            gen_btn.click()
            page.wait_for_timeout(450)
        page.evaluate("window.scrollTo(0, 460)")
        page.wait_for_timeout(350)
        shot(page, "m4_06_evaluation_compare.png")

        # ==================== 模块 5：营养食谱问答模块 (6 张) ====================
        click_nav(page, "营养食谱问答")
        page.wait_for_selector(".chat-shell", timeout=10000)
        page.wait_for_timeout(600)

        # m5_01: 营养食谱问答主界面（默认 deepseek-v3.2）
        shot(page, "m5_01_qa_welcome.png")

        # m5_02: 展开模型选择下拉框（展示大模型中心同步列表）
        page.locator(".chat-model-picker .v-field").click()
        page.wait_for_timeout(450)
        shot(page, "m5_02_qa_model_dropdown.png")
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)

        # m5_03: 首轮提问与回复
        page.locator(".chat-starters button").first.click()
        page.wait_for_selector(".chat-message-row.assistant", timeout=15000)
        page.wait_for_timeout(600)
        shot(page, "m5_03_qa_first_turn.png")

        # m5_04: 同一对话内连续追问长尾知识补偿，并展示右侧回答依据
        page.locator(".chat-compose textarea").fill("什么是长尾食材？知识补偿如何帮我推荐搭配？")
        page.locator(".chat-compose button").last.click()
        page.wait_for_timeout(1400)
        shot(page, "m5_04_qa_references.png")

        # m5_05: 新建第二轮对话（高蛋白低钠晚餐）
        page.locator("button.chat-history-new").click()
        page.wait_for_timeout(400)
        page.locator(".chat-compose textarea").fill("推荐一道能量约 550 kcal、高蛋白、低钠且含豆腐的营养食谱")
        page.locator(".chat-compose button").last.click()
        page.wait_for_timeout(1500)
        shot(page, "m5_05_qa_second_conversation.png")

        # m5_06: 左侧历史对话搜索筛选
        page.locator("input.chat-history-search").fill("豆腐")
        page.wait_for_timeout(400)
        shot(page, "m5_06_qa_history_search.png")

        browser.close()
    print(f"ALL 34 SCREENSHOTS SAVED TO: {OUT_DIR}", flush=True)


if __name__ == "__main__":
    main()
