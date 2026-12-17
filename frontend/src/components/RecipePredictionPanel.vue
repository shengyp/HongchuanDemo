<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api } from '../api'
import type { IngredientRow, ModelOption, NutrientKey, RecipeQaPredictResult, RecipeRagGenerateResult, RecipeSummary, Recommendation, SubgraphNode, Summary } from '../types'

const props = defineProps<{ summary: Summary; ingredients: IngredientRow[]; nutritionDataset: 'current' | 'demo' }>()

type Stage = 'query' | 'kg_answer' | 'kg_miss' | 'refine_rag'
const stage = ref<Stage>('query')

const keys: NutrientKey[] = ['energy_kcal', 'protein_g', 'fat_g', 'carbs_g', 'fiber_g', 'sodium_mg']
const question = ref('推荐一份约 550 kcal、蛋白质 35 g、低钠 500 mg、喜欢豆腐和羽衣甘蓝、不吃三文鱼的食谱')
const showOverrides = ref(false)
const overrideTargets = reactive<Partial<Record<NutrientKey, number | undefined>>>({})
const overrideLikes = ref<string[]>([])
const overrideDislikes = ref<string[]>([])

const predicting = ref(false)
const generating = ref(false)
const error = ref('')
const qaResult = ref<RecipeQaPredictResult | null>(null)
const selectedCandidateIndex = ref(0)
const selectedGraphNode = ref<SubgraphNode | null>(null)

// Refining + RAG state
const recipes = ref<RecipeSummary[]>([])
const models = ref<ModelOption[]>([])
const refineRecipeId = ref('')
const refineModelId = ref('')
const refineTargets = reactive<Record<NutrientKey, number>>({
  energy_kcal: 550, protein_g: 35, fat_g: 20, carbs_g: 60, fiber_g: 8, sodium_mg: 500,
})
const manualGrams = reactive<Record<string, number>>({})
const ragResult = ref<RecipeRagGenerateResult | null>(null)

const hotQueries = [
  {
    tag: '直接匹配',
    text: '推荐一份约 550 kcal、蛋白质 35 g、低钠 500 mg、喜欢豆腐和羽衣甘蓝、不吃三文鱼的食谱',
  },
  {
    tag: '直接匹配',
    text: '帮我找一道能量 500 kcal、高蛋白、喜欢鸡胸肉的午餐食谱',
  },
  {
    tag: '需要定制',
    text: '我想要能量 420 kcal、蛋白质 50 g、脂肪 8 g、低钠 200 mg、搭配黑松露和鸡胸肉的减脂增肌餐',
  },
  {
    tag: '需要调量',
    text: '需要能量 320 kcal、膳食纤维 18 g、钠低于 150 mg 且不吃鸡胸肉的定制食谱',
  },
]

const fmt = (value?: number | null) => value == null ? '—' : value.toLocaleString('zh-CN', { maximumFractionDigits: 2 })

const activeRecipe = computed<Recommendation | null>(() => {
  if (!qaResult.value) return null
  if (qaResult.value.kg_hit) {
    return qaResult.value.matched_recipes[selectedCandidateIndex.value] ?? qaResult.value.matched_recipes[0] ?? null
  }
  return qaResult.value.closest_recipe
})

const activeSubgraph = computed(() => {
  if (!qaResult.value) return null
  const recipe = activeRecipe.value
  if (recipe && qaResult.value.subgraphs?.[recipe.id]) {
    return qaResult.value.subgraphs[recipe.id]!
  }
  return qaResult.value.subgraph
})

function selectCandidate(idx: number): void {
  selectedCandidateIndex.value = idx
  const recipe = qaResult.value?.matched_recipes[idx]
  const sg = (recipe && qaResult.value?.subgraphs?.[recipe.id]) ?? qaResult.value?.subgraph
  selectedGraphNode.value = sg?.nodes[0] ?? null
}

// Layout subgraph nodes in clean concentric / radial positions for attribute graph SVG
const graphLayout = computed(() => {
  const sg = activeSubgraph.value
  if (!sg || !sg.nodes.length) return { nodes: [] as (SubgraphNode & { x: number; y: number })[], edges: [] as { id: string; x1: number; y1: number; x2: number; y2: number; relation: string; kind: string }[] }
  const cx = 290, cy = 205
  const center = sg.nodes.find(n => n.id === sg.focus) ?? sg.nodes[0]!
  const others = sg.nodes.filter(n => n.id !== center.id)
  const ingNodes = others.filter(n => n.type === '食材' || n.type === '长尾食材')
  const nutNodes = others.filter(n => n.type === '营养属性')
  const extraNodes = others.filter(n => n.type !== '食材' && n.type !== '长尾食材' && n.type !== '营养属性')

  const pos = new Map<string, { x: number; y: number }>()
  pos.set(center.id, { x: cx, y: cy })

  // Place ingredients on left/top semicircle, nutrition attributes on right/bottom semicircle
  ingNodes.forEach((n, idx) => {
    const start = -Math.PI * 0.88
    const span = Math.PI * 0.85
    const angle = start + (span * idx) / Math.max(1, ingNodes.length - 1 || 1)
    const r = ingNodes.length > 5 ? 145 : 132
    pos.set(n.id, { x: cx + r * Math.cos(angle), y: cy + r * Math.sin(angle) })
  })
  nutNodes.forEach((n, idx) => {
    const start = -Math.PI * 0.02
    const span = Math.PI * 0.92
    const angle = start + (span * idx) / Math.max(1, nutNodes.length - 1 || 1)
    const r = 152
    pos.set(n.id, { x: cx + r * Math.cos(angle), y: cy + r * Math.sin(angle) })
  })
  extraNodes.forEach((n, idx) => {
    const angle = Math.PI * 0.65 + idx * 0.35
    pos.set(n.id, { x: cx + 168 * Math.cos(angle), y: cy + 168 * Math.sin(angle) })
  })

  const laidNodes = sg.nodes.map(n => ({ ...n, ...(pos.get(n.id) ?? { x: cx, y: cy }) }))
  const map = new Map(laidNodes.map(n => [n.id, n]))
  const laidEdges = sg.edges.map(e => {
    const a = map.get(e.source)
    const b = map.get(e.target)
    if (!a || !b) return null
    return { id: e.id, x1: a.x, y1: a.y, x2: b.x, y2: b.y, relation: e.relation, kind: e.kind }
  }).filter((e): e is NonNullable<typeof e> => e !== null)
  return { nodes: laidNodes, edges: laidEdges }
})

function nodeFill(type: string): string {
  if (type === '食谱') return '#158c6c'
  if (type === '长尾食材') return '#df7a3c'
  if (type === '食材') return '#1f8bc4'
  if (type === '营养属性') return '#6b75c9'
  return '#5c8f83'
}

onMounted(async () => {
  try {
    const [recipeList, catalog] = await Promise.all([api.recipes(props.nutritionDataset), api.models()])
    recipes.value = recipeList
    models.value = catalog.models
    refineRecipeId.value = recipeList[0]?.id ?? ''
    refineModelId.value = catalog.default || catalog.models[0]?.id || ''
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '初始化失败'
  }
})

function useHotQuery(text: string): void {
  question.value = text
  showOverrides.value = false
  void runPredict()
}

async function runPredict(withOverrides = false): Promise<void> {
  if (!question.value.trim()) { error.value = '请输入个性化的营养问题'; return }
  predicting.value = true
  error.value = ''
  ragResult.value = null
  try {
    const overrides = withOverrides ? {
      targets: Object.fromEntries(Object.entries(overrideTargets).filter(([, v]) => typeof v === 'number' && v > 0)) as Partial<Record<NutrientKey, number>>,
      likes: overrideLikes.value,
      dislikes: overrideDislikes.value,
    } : undefined
    const res = await api.recipeQaPredict(question.value.trim(), props.nutritionDataset, overrides)
    qaResult.value = res
    selectedCandidateIndex.value = 0
    selectedGraphNode.value = res.subgraph.nodes[0] ?? null

    // Sync parsed values into override editor & refining targets
    for (const k of keys) {
      overrideTargets[k] = res.parsed.targets[k]
      refineTargets[k] = res.parsed.targets[k] ?? refineTargets[k]
    }
    overrideLikes.value = [...res.parsed.likes]
    overrideDislikes.value = [...res.parsed.dislikes]
    if (res.closest_recipe) {
      refineRecipeId.value = res.closest_recipe.id
    } else if (recipes.value.length) {
      refineRecipeId.value = recipes.value[0]!.id
    }
    stage.value = res.kg_hit ? 'kg_answer' : 'kg_miss'
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '营养问题解析与检索失败'
  } finally {
    predicting.value = false
  }
}

async function enterRefineAndGenerate(useManual = false): Promise<void> {
  if (!refineRecipeId.value) { error.value = '请先选择基础食谱'; return }
  stage.value = 'refine_rag'
  generating.value = true
  error.value = ''
  try {
    const custom = useManual && Object.keys(manualGrams).length ? { ...manualGrams } : undefined
    const res = await api.recipeQaRagGenerate({
      question: question.value.trim(),
      nutrition_dataset: props.nutritionDataset,
      recipe_id: refineRecipeId.value,
      targets: { ...refineTargets },
      likes: qaResult.value?.parsed.likes ?? overrideLikes.value,
      dislikes: qaResult.value?.parsed.dislikes ?? overrideDislikes.value,
      model_id: refineModelId.value,
      custom_grams: custom,
    })
    ragResult.value = res
    for (const key of Object.keys(manualGrams)) delete manualGrams[key]
    for (const part of res.refined.ingredients) {
      manualGrams[part.id] = part.grams
    }
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Refining 克重精调与 RAG 生成失败'
  } finally {
    generating.value = false
  }
}
</script>

<template>
  <div class="rp-page">
    <header class="rp-header">
      <div>
        <p class="rp-eyebrow">PERSONALIZED RECIPE PREDICTION</p>
        <h2>个性化食谱预测</h2>
        <p>直接输入你的饮食需求，系统自动识别营养目标与口味偏好：先从现有食谱中匹配推荐并展示依据；若没有完全合适的现成食谱，可自动调整食材克重并由大模型生成定制方案。</p>
      </div>
    </header>

    <!-- 流程状态切换条：四个清晰直白的业务界面 -->
    <nav class="rp-stage-bar" aria-label="食谱预测流程界面">
      <button type="button" :class="{ active: stage === 'query' }" @click="stage = 'query'">
        <span>01</span>
        <div><strong>输入饮食需求</strong><small>自动识别营养目标与偏好</small></div>
      </button>
      <button type="button" :class="{ active: stage === 'kg_answer', disabled: !qaResult?.kg_hit }" :disabled="!qaResult?.kg_hit" @click="stage = 'kg_answer'">
        <span>02</span>
        <div><strong>匹配食谱与依据</strong><small>推荐结果与营养关系图</small></div>
      </button>
      <button type="button" :class="{ active: stage === 'kg_miss', disabled: !qaResult || qaResult.kg_hit }" :disabled="!qaResult || qaResult.kg_hit" @click="stage = 'kg_miss'">
        <span>03</span>
        <div><strong>未找到现成食谱</strong><small>差距说明与定制引导</small></div>
      </button>
      <button type="button" :class="{ active: stage === 'refine_rag' }" @click="stage = 'refine_rag'">
        <span>04</span>
        <div><strong>调整克重并生成</strong><small>微调用量与大模型定制</small></div>
      </button>
    </nav>

    <p v-if="error" class="rp-error" role="alert">{{ error }}</p>

    <!-- 顶部检索条 -->
    <section v-if="stage === 'query' || stage === 'kg_answer'" class="rp-search-card">
      <form class="rp-search-row" @submit.prevent="runPredict(false)">
        <input v-model="question" placeholder="输入你的饮食要求，例如：约 550 kcal、蛋白质 35 g、低钠 500 mg、喜欢豆腐、不吃三文鱼…" aria-label="个性化饮食需求">
        <button class="rp-btn-primary" type="submit" :disabled="predicting">{{ predicting ? '正在匹配…' : '查找食谱' }}</button>
        <button class="rp-btn-ghost" type="button" @click="showOverrides = !showOverrides">{{ showOverrides ? '收起条件微调' : '手动微调条件' }}</button>
      </form>
      <div class="rp-hot-row">
        <span>试试这些例子：</span>
        <button v-for="(item, idx) in hotQueries" :key="idx" type="button" @click="useHotQuery(item.text)">
          <em :class="item.tag.includes('直接') ? 'hit' : 'miss'">{{ item.tag }}</em> {{ item.text }}
        </button>
      </div>

      <!-- 识别结果展示条 -->
      <div v-if="qaResult" class="rp-parsed-bar">
        <div><span>需求类型</span><strong>{{ qaResult.parsed.semantic_elements.what }}</strong></div>
        <div><span>识别出的营养目标</span><strong>{{ qaResult.parsed.semantic_elements.how }}</strong></div>
        <div><span>喜欢的食材</span><strong>{{ qaResult.parsed.likes_names.length ? qaResult.parsed.likes_names.join('、') : '未指定' }}</strong></div>
        <div><span>不吃的食材</span><strong>{{ qaResult.parsed.dislikes_names.length ? qaResult.parsed.dislikes_names.join('、') : '无' }}</strong></div>
      </div>

      <!-- 可展开的结构化推荐条件微调 -->
      <div v-if="showOverrides" class="rp-override-box">
        <div class="rp-override-head">
          <strong>精细设置饮食条件（与上方输入自动同步）</strong>
          <small>膳食纤维按最低值、钠按最高值，其余按目标值计算；少见食材会自动参考相近食材推荐搭配。</small>
        </div>
        <div class="rp-override-grid">
          <label v-for="k in keys" :key="k">{{ summary.nutrients[k] }}<input v-model.number="overrideTargets[k]" type="number" min="1" step="any" placeholder="留空表示不限"></label>
        </div>
        <div class="rp-override-pickers">
          <div class="rp-picker-col">
            <div class="rp-picker-label"><label for="rp-likes">喜欢的食材</label><span>已选 {{ overrideLikes.length }} 项</span></div>
            <v-autocomplete
              id="rp-likes"
              v-model="overrideLikes"
              multiple
              chips
              closable-chips
              clearable
              density="compact"
              variant="outlined"
              hide-details
              label="搜索并选择喜欢的食材"
              :items="ingredients.map(item => ({ title: item.name + (item.tail ? ' · 少见' : ''), value: item.id, props: { disabled: overrideDislikes.includes(item.id) } }))"
              item-title="title"
              item-value="value"
            />
          </div>
          <div class="rp-picker-col">
            <div class="rp-picker-label"><label for="rp-dislikes">不吃的食材（严格排除）</label><span>已选 {{ overrideDislikes.length }} 项</span></div>
            <v-autocomplete
              id="rp-dislikes"
              v-model="overrideDislikes"
              multiple
              chips
              closable-chips
              clearable
              density="compact"
              variant="outlined"
              hide-details
              label="搜索并选择需要排除的食材"
              :items="ingredients.map(item => ({ title: item.name, value: item.id, props: { disabled: overrideLikes.includes(item.id) } }))"
              item-title="title"
              item-value="value"
            />
          </div>
        </div>
        <div class="rp-override-actions">
          <button class="rp-btn-primary" type="button" :disabled="predicting" @click="runPredict(true)">按当前条件重新推荐 →</button>
        </div>
      </div>
    </section>

    <!-- ==================== 界面 1：初始检索引导页 ==================== -->
    <section v-if="stage === 'query'" class="rp-intro-card">
      <div class="rp-flow-diagram">
        <article>
          <b>第一步 · 识别需求</b>
          <h4>拆解营养目标与口味</h4>
          <p>自动从你的描述中提取热量、蛋白质、脂肪、碳水、膳食纤维、钠等目标，以及喜欢的和不吃的食材。</p>
        </article>
        <i>→</i>
        <article>
          <b>第二步 · 匹配现成食谱</b>
          <h4>展示推荐结果与关系图</h4>
          <p>若食谱库中有合适的现成食谱，直接展示详细配比、营养对照表与直观的食材营养关系图。</p>
        </article>
        <i>→</i>
        <article>
          <b>第三步 · 定制新食谱</b>
          <h4>调整克重并由大模型生成</h4>
          <p>若没有完全满足要求的现成食谱，系统提示差距，并自动调整食材克重、结合大模型生成专属方案。</p>
        </article>
      </div>
      <div class="rp-intro-cta">
        <button class="rp-btn-primary" type="button" :disabled="predicting" @click="runPredict(false)">立即查找匹配食谱 →</button>
      </div>
    </section>

    <!-- ==================== 界面 2：匹配成功 - 推荐依据 + 营养关系图 ==================== -->
    <section v-else-if="stage === 'kg_answer' && qaResult && activeRecipe" class="rp-qa-dual">
      <!-- 左侧：结构化答案与推荐依据 -->
      <div class="rp-answer-pane">
        <div class="rp-pane-head">
          <div>
            <span class="rp-hit-badge">✓ 已匹配现成食谱</span>
            <h3>推荐食谱与依据</h3>
          </div>
          <button class="rp-btn-ghost sm" type="button" @click="enterRefineAndGenerate(false)">进一步调整克重 →</button>
        </div>

        <p class="rp-answer-summary">{{ qaResult.answer_summary }}</p>

        <div v-if="qaResult.matched_recipes.length > 1" class="rp-cand-tabs">
          <button v-for="(cand, idx) in qaResult.matched_recipes.slice(0, 5)" :key="cand.id" type="button" :class="{ active: selectedCandidateIndex === idx }" @click="selectCandidate(idx)">
            候选 {{ idx + 1 }}：{{ cand.name }} ({{ cand.score.toFixed(2) }}){{ cand.inferred_links.length ? ' · 关联推荐' : '' }}
          </button>
        </div>

        <table class="rp-kv-table">
          <tbody>
            <tr><th>推荐食谱</th><td><strong>{{ activeRecipe.name }}</strong>（{{ activeRecipe.servings }} 份）</td></tr>
            <tr><th>食材配比</th><td>{{ activeRecipe.ingredients.map(i => `${i.name} ${fmt(i.grams)}g`).join(' · ') }}</td></tr>
            <tr><th>综合 / 营养 / 口味分</th><td><strong>{{ fmt(activeRecipe.score) }}</strong>　（营养 {{ fmt(activeRecipe.nutrition_score) }} · 口味 {{ fmt(activeRecipe.preference_score) }}）</td></tr>
            <tr v-for="k in keys" :key="k">
              <th>{{ summary.nutrients[k] }}</th>
              <td>
                <strong>{{ fmt(activeRecipe.nutrition[k]) }}</strong>
                <small v-if="qaResult.parsed.targets[k]">　（目标：{{ fmt(qaResult.parsed.targets[k]) }}）</small>
              </td>
            </tr>
            <tr v-if="activeRecipe.tail_ingredients.length"><th>包含少见食材</th><td>{{ activeRecipe.tail_ingredients.join('、') }}</td></tr>
            <tr v-if="activeRecipe.inferred_links.length"><th>少见食材关联依据</th><td>{{ activeRecipe.inferred_links.map(l => `${l.requested} → ${l.matched} (${l.score})`).join('；') }}</td></tr>
          </tbody>
        </table>

        <div v-if="qaResult.kg_evidence.length" class="rp-kg-ev">
          <h4>相关营养知识依据</h4>
          <div v-for="t in qaResult.kg_evidence.slice(0, 4)" :key="t.id" class="rp-kg-ev-row">
            <strong>{{ t.head }}</strong> <span>{{ t.relation }}</span> <strong>{{ t.tail }}</strong>
            <em>{{ Math.round((t.confidence ?? 0) * 100) }}%</em>
          </div>
        </div>
      </div>

      <!-- 右侧：食谱营养关系图 -->
      <div class="rp-graph-pane">
        <div class="rp-pane-head">
          <div>
            <span class="rp-sub-eyebrow">RECIPE NUTRITION GRAPH</span>
            <h3>食谱营养关系图</h3>
          </div>
          <small>点击节点查看详情</small>
        </div>

        <svg class="rp-svg" viewBox="0 0 580 410" role="img" aria-label="食谱营养关系图">
          <g v-for="edge in graphLayout.edges" :key="edge.id">
            <line :x1="edge.x1" :y1="edge.y1" :x2="edge.x2" :y2="edge.y2"
              :stroke="edge.kind === 'inferred' ? '#df7a3c' : (edge.kind === 'target' ? '#6b75c9' : '#9cc2b7')"
              :stroke-dasharray="edge.kind === 'inferred' ? '5 4' : undefined"
              stroke-width="1.8" />
            <text :x="(edge.x1 + edge.x2) / 2" :y="(edge.y1 + edge.y2) / 2 - 4" text-anchor="middle" font-size="9.5" fill="#517266">{{ edge.relation }}</text>
          </g>
          <g v-for="node in graphLayout.nodes" :key="node.id" class="rp-svg-node" @click="selectedGraphNode = node">
            <circle :cx="node.x" :cy="node.y" :r="node.type === '食谱' ? 30 : 21"
              :fill="nodeFill(node.type)"
              :stroke="selectedGraphNode?.id === node.id ? '#113a2d' : '#fff'"
              :stroke-width="selectedGraphNode?.id === node.id ? 3.5 : 2.5" />
            <text :x="node.x" :y="node.y + 3" text-anchor="middle" fill="#fff" :font-size="node.type === '食谱' ? 11 : 9.5" font-weight="700">
              {{ node.label.length > 6 ? node.label.slice(0, 6) + '…' : node.label }}
            </text>
          </g>
        </svg>

        <div class="rp-legend">
          <span><i style="background:#158c6c"></i>食谱</span>
          <span><i style="background:#1f8bc4"></i>食材</span>
          <span><i style="background:#df7a3c"></i>少见食材/关联</span>
          <span><i style="background:#6b75c9"></i>营养指标</span>
        </div>

        <div v-if="selectedGraphNode" class="rp-node-inspector">
          <strong>{{ selectedGraphNode.label }}</strong> <em>{{ selectedGraphNode.type }}</em>
          <div class="rp-node-attrs">
            <span v-for="(val, key) in selectedGraphNode.attrs" :key="key">{{ key }}：<b>{{ val }}</b></span>
          </div>
        </div>
      </div>
    </section>

    <!-- ==================== 界面 3：未找到现成食谱提示界面 ==================== -->
    <section v-else-if="stage === 'kg_miss' && qaResult" class="rp-miss-screen">
      <div class="rp-miss-banner">
        <span class="rp-miss-icon">!</span>
        <div>
          <p class="rp-miss-kicker">NO DIRECT MATCH</p>
          <h3>现有食谱库中没有完全符合条件的现成食谱</h3>
          <p>针对你的需求「{{ qaResult.question }}」，系统已拆解出营养目标与口味偏好，但目前没有一道现成食谱能直接同时满足全部条件。</p>
        </div>
      </div>

      <div class="rp-miss-grid">
        <article class="rp-miss-box">
          <h4>差距原因说明</h4>
          <ul>
            <li v-for="(reason, idx) in qaResult.miss_reasons" :key="idx">{{ reason }}</li>
          </ul>
          <div class="rp-miss-parsed">
            <strong>识别出的条件：</strong>
            <span>{{ qaResult.parsed.semantic_elements.how }}</span>
            <span v-if="qaResult.parsed.likes_names.length"> · 喜欢：{{ qaResult.parsed.likes_names.join('、') }}</span>
            <span v-if="qaResult.parsed.dislikes_names.length"> · 不吃：{{ qaResult.parsed.dislikes_names.join('、') }}</span>
          </div>
        </article>

        <article class="rp-miss-box">
          <h4>最接近的基础食谱（可在此基础上调量）</h4>
          <template v-if="qaResult.closest_recipe">
            <p class="rp-closest-title"><strong>{{ qaResult.closest_recipe.name }}</strong><span>当前营养匹配 {{ fmt(qaResult.closest_recipe.nutrition_score) }}</span></p>
            <p class="rp-closest-parts">{{ qaResult.closest_recipe.ingredients.map(i => `${i.name} ${fmt(i.grams)}g`).join(' · ') }}</p>
            <div class="rp-closest-pills">
              <span v-for="k in keys" :key="k">{{ summary.nutrients[k] }}：{{ fmt(qaResult.closest_recipe.nutrition[k]) }}</span>
            </div>
          </template>
          <p v-else class="muted">现有食谱均包含你排除的食材，可在下一步任选基础食谱重新搭配。</p>
        </article>
      </div>

      <div class="rp-miss-actions">
        <button class="rp-btn-ghost" type="button" @click="stage = 'query'">← 返回修改需求</button>
        <button class="rp-btn-primary lg" type="button" :disabled="generating" @click="enterRefineAndGenerate(false)">
          去调整食材克重并生成定制食谱 →
        </button>
      </div>
    </section>

    <!-- ==================== 界面 4：调整食材克重并生成定制食谱 ==================== -->
    <section v-else-if="stage === 'refine_rag'" class="rp-refine-screen">
      <div class="rp-refine-top">
        <div>
          <p class="rp-eyebrow">CUSTOMIZE PORTIONS &amp; GENERATE RECIPE</p>
          <h3>调整食材克重并生成定制食谱</h3>
          <p>按你的营养目标自动调整每种食材用量并逐项验算，再结合营养数据由所选大模型生成完整食谱方案。</p>
        </div>
        <button class="rp-btn-ghost" type="button" @click="stage = qaResult ? (qaResult.kg_hit ? 'kg_answer' : 'kg_miss') : 'query'">← 返回上一步</button>
      </div>

      <div class="rp-refine-grid">
        <!-- 左列：克重调整与六项验算 -->
        <div class="rp-refine-left">
          <div class="rp-refine-controls">
            <label>基础食谱
              <select v-model="refineRecipeId">
                <option v-for="r in recipes" :key="r.id" :value="r.id">{{ r.name }}</option>
              </select>
            </label>
            <label>生成模型（来自大模型中心）
              <select v-model="refineModelId">
                <option v-for="m in models" :key="m.id" :value="m.id" :disabled="!m.available">
                  {{ m.label }} · {{ m.provider }}
                </option>
              </select>
            </label>
          </div>

          <div class="rp-target-inputs">
            <label v-for="k in keys" :key="k">{{ summary.nutrients[k] }}<input v-model.number="refineTargets[k]" type="number" min="1" step="any"></label>
          </div>

          <div class="rp-refine-btns">
            <button class="rp-btn-primary" type="button" :disabled="generating" @click="enterRefineAndGenerate(false)">
              {{ generating ? '正在调整克重并生成食谱…' : '自动调整克重并生成食谱 →' }}
            </button>
          </div>

          <template v-if="ragResult">
            <div class="rp-grams-editor">
              <div class="rp-subhead">
                <strong>食材克重微调（可拖动滑块手动调整）</strong>
                <button class="rp-btn-ghost sm" type="button" :disabled="generating" @click="enterRefineAndGenerate(true)">按当前克数重算并生成</button>
              </div>
              <div class="rp-gram-rows">
                <div v-for="part in ragResult.refined.ingredients" :key="part.id" class="rp-gram-row">
                  <span>{{ part.name }}</span>
                  <input v-model.number="manualGrams[part.id]" type="range" min="1" max="300" step="1">
                  <input v-model.number="manualGrams[part.id]" class="rp-gram-num" type="number" min="1" step="0.5">
                  <small>g</small>
                </div>
              </div>
            </div>

            <div class="rp-verify-box">
              <div class="rp-subhead">
                <strong>六项营养逐项验算</strong>
                <em :class="ragResult.refined.passed ? 'ok' : 'warn'">{{ ragResult.refined.passed ? '✓ 六项目标全部达标' : '已尽量接近（最大偏差 ' + (ragResult.refined.max_deviation * 100).toFixed(1) + '%）' }}</em>
              </div>
              <div class="rp-verify-grid">
                <article v-for="k in keys" :key="k">
                  <small>{{ summary.nutrients[k] }}</small>
                  <strong>{{ fmt(ragResult.refined.nutrition[k]) }}</strong>
                  <span>目标 {{ fmt(ragResult.refined.targets[k]) }} · 偏差 {{ fmt((ragResult.refined.deviations[k] ?? 0) * 100) }}%</span>
                </article>
              </div>
            </div>
          </template>
        </div>

        <!-- 右列：定制食谱方案与参考依据 -->
        <div class="rp-refine-right">
          <div v-if="!ragResult" class="rp-rag-empty">
            <span>✦</span>
            <h4>等待生成定制食谱</h4>
            <p>点击左侧「自动调整克重并生成食谱」，系统将先优化每种食材用量，再由大模型输出完整方案。</p>
          </div>
          <template v-else>
            <div class="rp-llm-meta">
              <strong>定制食谱方案</strong>
              <span>使用模型：{{ ragResult.model_used }}</span>
            </div>
            <p class="rp-llm-status">{{ ragResult.llm_status }}</p>
            <pre class="rp-generated-output">{{ ragResult.generated_text }}</pre>

            <div class="rp-rag-context-box">
              <h4>生成参考依据</h4>
              <p><strong>基础食谱：</strong>{{ ragResult.rag_context.base_recipe }} · <strong>验算结果：</strong>{{ ragResult.rag_context.target_passed ? '全部达标' : '最接近可行方案' }}</p>
              <ul v-if="ragResult.rag_context.kg_triples.length">
                <li v-for="(line, i) in ragResult.rag_context.kg_triples" :key="i">{{ line }}</li>
              </ul>
              <small v-else>已结合食材营养成分表、精调克重与你的口味偏好生成。</small>
            </div>
          </template>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.rp-page{display:grid;gap:16px}
.rp-eyebrow{margin:0;font-size:11px;font-weight:800;letter-spacing:.15em;color:#1688c0}
.rp-header h2{margin:6px 0 6px;font-size:25px;color:#163b53}
.rp-header p{margin:0;color:#688091;font-size:13.5px;line-height:1.6}
.rp-stage-bar{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}
.rp-stage-bar button{display:flex;align-items:center;gap:10px;text-align:left;padding:12px 13px;border:1px solid #d6e6f0;border-radius:13px;background:#fff;cursor:pointer;transition:all .15s}
.rp-stage-bar button span{width:28px;height:28px;border-radius:8px;display:grid;place-items:center;background:#e6f3fa;color:#1688c0;font-weight:800;font-size:12px;flex:none}
.rp-stage-bar button strong{display:block;font-size:13px;color:#163b53}
.rp-stage-bar button small{display:block;font-size:11px;color:#718896;margin-top:2px}
.rp-stage-bar button.active{border-color:#1688c0;background:#eaf5fb;box-shadow:0 6px 16px #1688c018}
.rp-stage-bar button.active span{background:#1688c0;color:#fff}
.rp-stage-bar button.disabled{opacity:.48;cursor:not-allowed}
.rp-error{margin:0;padding:11px 14px;border-radius:10px;background:#fdeeee;color:#a53030;border:1px solid #f4c7c7;font-size:13px}
.rp-search-card{background:#fff;border:1px solid #dde9f1;border-radius:16px;padding:16px 18px;display:grid;gap:12px;box-shadow:0 8px 24px #1844610a}
.rp-search-row{display:flex;gap:10px;flex-wrap:wrap}
.rp-search-row input{flex:1;min-width:260px;padding:11px 14px;border:1.5px solid #c6dce9;border-radius:10px;font-size:14px;color:#173b52;outline:none}
.rp-search-row input:focus{border-color:#1688c0;box-shadow:0 0 0 3px #1688c01a}
.rp-btn-primary{border:0;border-radius:10px;background:#1688c0;color:#fff;padding:10px 18px;font-weight:700;font-size:13px;cursor:pointer}
.rp-btn-primary:hover{background:#0d75a8}
.rp-btn-primary:disabled{opacity:.55;cursor:not-allowed}
.rp-btn-primary.lg{padding:12px 22px;font-size:14px}
.rp-btn-ghost{border:1px solid #c9dfed;border-radius:10px;background:#fff;color:#166c99;padding:10px 14px;font-weight:700;font-size:13px;cursor:pointer}
.rp-btn-ghost.sm{padding:6px 11px;font-size:12px}
.rp-btn-ghost:hover{background:#eef7fc}
.rp-hot-row{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:12px}
.rp-hot-row>span{color:#688091;font-weight:700}
.rp-hot-row button{border:1px solid #d9e8f1;background:#f5fafd;color:#1a5d80;border-radius:999px;padding:5px 11px;font-size:12px;cursor:pointer;text-align:left}
.rp-hot-row button:hover{background:#e7f4fb;border-color:#a8d5e9}
.rp-hot-row em{font-style:normal;font-size:10px;font-weight:800;padding:1px 6px;border-radius:999px;margin-right:4px}
.rp-hot-row em.hit{background:#dff2fb;color:#1273a3}
.rp-hot-row em.miss{background:#fdebd8;color:#b85b14}
.rp-parsed-bar{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;padding-top:10px;border-top:1px dashed #d8e7f0}
.rp-parsed-bar div{background:#f5fafd;border:1px solid #e1edf5;border-radius:10px;padding:8px 11px}
.rp-parsed-bar span{display:block;font-size:11px;color:#688091;font-weight:700}
.rp-parsed-bar strong{display:block;margin-top:3px;font-size:12.5px;color:#163b53}
.rp-override-box{padding:14px;border-radius:12px;background:#f4f9fc;border:1px solid #dceaf3;display:grid;gap:12px}
.rp-override-head{display:flex;justify-content:space-between;align-items:baseline;gap:10px;flex-wrap:wrap}
.rp-override-head strong{font-size:13px;color:#163b53}
.rp-override-head small{font-size:11.5px;color:#688091}
.rp-override-grid{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:8px}
.rp-override-grid label{display:grid;gap:4px;font-size:11px;font-weight:700;color:#385d73}
.rp-override-grid input{padding:7px 8px;border:1px solid #cde0ec;border-radius:8px;background:#fff;font-size:12px;color:#173b52}
.rp-override-pickers{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.rp-picker-col{display:grid;gap:6px;background:#fff;padding:10px 12px;border-radius:10px;border:1px solid #dfebf3}
.rp-picker-label{display:flex;justify-content:space-between;align-items:center;font-size:12px;font-weight:700;color:#254e66}
.rp-picker-label span{font-size:11px;color:#1688c0}
.rp-override-actions{display:flex;justify-content:flex-end}
.rp-intro-card{background:#fff;border:1px solid #dde9f1;border-radius:16px;padding:24px;display:grid;gap:20px}
.rp-flow-diagram{display:grid;grid-template-columns:1fr auto 1fr auto 1fr;gap:12px;align-items:center}
.rp-flow-diagram article{border:1px solid #dfebf3;border-radius:14px;padding:16px;background:#f7fbfe}
.rp-flow-diagram b{font-size:11px;color:#1688c0;letter-spacing:.08em}
.rp-flow-diagram h4{margin:6px 0;font-size:15px;color:#163b53}
.rp-flow-diagram p{margin:0;font-size:12.5px;color:#688091;line-height:1.6}
.rp-flow-diagram i{font-style:normal;font-size:20px;color:#7aa8c2;font-weight:800}
.rp-intro-cta{display:flex;justify-content:center}
.rp-qa-dual{display:grid;grid-template-columns:1.05fr 1fr;gap:16px;align-items:start}
.rp-answer-pane,.rp-graph-pane{background:#fff;border:1px solid #dde9f1;border-radius:16px;padding:18px;display:grid;gap:12px;box-shadow:0 8px 24px #1844610a}
.rp-pane-head{display:flex;justify-content:space-between;align-items:center;gap:10px;border-bottom:1px solid #e5eff5;padding-bottom:10px}
.rp-pane-head h3{margin:4px 0 0;font-size:17px;color:#163b53}
.rp-hit-badge{display:inline-block;padding:2px 9px;border-radius:999px;background:#dff2fb;color:#1273a3;font-size:11px;font-weight:800}
.rp-sub-eyebrow{font-size:10px;font-weight:800;letter-spacing:.14em;color:#1688c0}
.rp-answer-summary{margin:0;font-size:13px;line-height:1.65;color:#244b61;background:#f2f9fd;padding:11px 13px;border-radius:10px;border-left:3px solid #1688c0}
.rp-cand-tabs{display:flex;gap:6px;flex-wrap:wrap}
.rp-cand-tabs button{border:1px solid #d3e5f0;background:#fff;color:#2b556e;border-radius:8px;padding:5px 10px;font-size:12px;cursor:pointer}
.rp-cand-tabs button.active{background:#1688c0;color:#fff;border-color:#1688c0;font-weight:700}
.rp-kv-table{width:100%;border-collapse:collapse;font-size:12.5px}
.rp-kv-table th,.rp-kv-table td{padding:8px 10px;border-bottom:1px solid #e7f0f5;text-align:left}
.rp-kv-table th{width:140px;color:#4f6f82;background:#f5fafd;font-weight:700}
.rp-kv-table td strong{color:#163b53}
.rp-kv-table td small{color:#758c9b}
.rp-kg-ev{border-top:1px solid #e5eff5;padding-top:10px;display:grid;gap:6px}
.rp-kg-ev h4{margin:0;font-size:12px;color:#4e6d80}
.rp-kg-ev-row{display:flex;align-items:center;gap:8px;font-size:12px;padding:6px 10px;border-radius:8px;background:#f5fafd}
.rp-kg-ev-row span{padding:1px 7px;border-radius:999px;background:#e4f3fa;color:#1677ab;font-weight:700}
.rp-kg-ev-row em{margin-left:auto;font-style:normal;color:#1688c0;font-weight:700}
.rp-svg{width:100%;height:390px;background:#f7fbfe;border:1px solid #e1edf5;border-radius:12px}
.rp-svg-node{cursor:pointer}
.rp-legend{display:flex;gap:14px;flex-wrap:wrap;font-size:11.5px;color:#5a7585}
.rp-legend i{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:5px;vertical-align:middle}
.rp-node-inspector{padding:11px 13px;border-radius:10px;background:#f2f9fd;border:1px solid #d9eaf4;font-size:12px}
.rp-node-inspector strong{color:#163b53;font-size:13.5px}
.rp-node-inspector em{font-style:normal;margin-left:8px;padding:2px 8px;border-radius:999px;background:#dff1fa;color:#1376a8;font-size:11px;font-weight:700}
.rp-node-attrs{display:flex;flex-wrap:wrap;gap:10px;margin-top:6px;color:#547080}
.rp-node-attrs b{color:#163b53}
.rp-miss-screen{background:#fff;border:1px solid #f0d7be;border-radius:18px;padding:24px;display:grid;gap:18px;box-shadow:0 12px 30px #a35a180d}
.rp-miss-banner{display:flex;gap:16px;align-items:flex-start;padding:18px;border-radius:14px;background:linear-gradient(135deg,#fff8f1,#fef3e7);border:1px solid #f5d8b8}
.rp-miss-icon{width:44px;height:44px;border-radius:12px;display:grid;place-items:center;background:#e37a24;color:#fff;font-size:24px;font-weight:900;flex:none}
.rp-miss-kicker{margin:0;font-size:11px;font-weight:800;letter-spacing:.14em;color:#c76314}
.rp-miss-banner h3{margin:4px 0 6px;font-size:20px;color:#6e3207}
.rp-miss-banner p{margin:0;color:#82532c;font-size:13.5px;line-height:1.6}
.rp-miss-grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.rp-miss-box{border:1px solid #e1ecf3;border-radius:14px;padding:16px;background:#fafdff}
.rp-miss-box h4{margin:0 0 10px;font-size:14px;color:#163b53}
.rp-miss-box ul{margin:0;padding-left:18px;display:grid;gap:6px;color:#7a4119;font-size:13px;line-height:1.6}
.rp-miss-parsed{margin-top:12px;padding-top:10px;border-top:1px dashed #d8e7f0;font-size:12px;color:#506c7c}
.rp-closest-title{display:flex;justify-content:space-between;align-items:center;margin:0 0 6px;font-size:14px}
.rp-closest-title span{font-size:12px;color:#1688c0;font-weight:700}
.rp-closest-parts{margin:0 0 10px;font-size:12.5px;color:#617887}
.rp-closest-pills{display:flex;flex-wrap:wrap;gap:6px}
.rp-closest-pills span{font-size:11.5px;padding:3px 9px;border-radius:999px;background:#eaf5fb;color:#1b5c7a}
.rp-miss-actions{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;padding-top:6px}
.rp-refine-screen{background:#fff;border:1px solid #dde9f1;border-radius:18px;padding:22px;display:grid;gap:16px}
.rp-refine-top{display:flex;justify-content:space-between;align-items:flex-start;gap:14px;flex-wrap:wrap;border-bottom:1px solid #e5eff5;padding-bottom:14px}
.rp-refine-top h3{margin:5px 0;font-size:20px;color:#163b53}
.rp-refine-top p{margin:0;font-size:13px;color:#688091}
.rp-refine-grid{display:grid;grid-template-columns:1fr 1.05fr;gap:18px;align-items:start}
.rp-refine-left,.rp-refine-right{display:grid;gap:14px}
.rp-refine-controls{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.rp-refine-controls label,.rp-target-inputs label{display:grid;gap:5px;font-size:12px;font-weight:700;color:#2b5166}
.rp-refine-controls select,.rp-target-inputs input{padding:8px 10px;border:1px solid #cde0ec;border-radius:9px;background:#fff;font-size:13px;font-weight:400;color:#173b52}
.rp-target-inputs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
.rp-grams-editor,.rp-verify-box{border:1px solid #dfebf3;border-radius:12px;padding:13px;background:#f7fbfe;display:grid;gap:10px}
.rp-subhead{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}
.rp-subhead strong{font-size:13px;color:#163b53}
.rp-subhead em{font-style:normal;font-size:12px;font-weight:800;padding:2px 9px;border-radius:999px}
.rp-subhead em.ok{background:#dff2fb;color:#1273a3}
.rp-subhead em.warn{background:#fdebd8;color:#b85b14}
.rp-gram-rows{display:grid;gap:8px}
.rp-gram-row{display:grid;grid-template-columns:90px 1fr 74px 16px;align-items:center;gap:8px;font-size:12.5px}
.rp-gram-row span{font-weight:700;color:#1d465e}
.rp-gram-num{padding:4px 7px;border:1px solid #cde0ec;border-radius:7px;text-align:right;font-size:12.5px;background:#fff;color:#173b52}
.rp-verify-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
.rp-verify-grid article{background:#fff;border:1px solid #e1edf5;border-radius:10px;padding:9px 10px;display:grid;gap:2px}
.rp-verify-grid small{font-size:11px;color:#688091}
.rp-verify-grid strong{font-size:17px;color:#163b53}
.rp-verify-grid span{font-size:10.5px;color:#738a99}
.rp-refine-right{border:1px solid #dde9f1;border-radius:14px;padding:16px;background:#fafdff}
.rp-rag-empty{text-align:center;padding:48px 18px;color:#738a99}
.rp-rag-empty span{display:inline-grid;place-items:center;width:48px;height:48px;border-radius:14px;background:#e4f3fa;color:#1688c0;font-size:22px;margin-bottom:10px}
.rp-rag-empty h4{margin:0 0 6px;color:#163b53}
.rp-llm-meta{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}
.rp-llm-meta strong{font-size:15px;color:#163b53}
.rp-llm-meta span{font-size:11.5px;padding:3px 10px;border-radius:999px;background:#e4f3fc;color:#1677ab;font-weight:700}
.rp-llm-status{margin:0;font-size:12px;color:#557282;background:#eef7fc;padding:7px 10px;border-radius:8px}
.rp-generated-output{margin:0;white-space:pre-wrap;font-family:inherit;font-size:13px;line-height:1.75;color:#173b52;background:#fff;border:1px solid #dfebf3;border-radius:12px;padding:14px;max-height:380px;overflow:auto}
.rp-rag-context-box{border-top:1px dashed #d6e6f0;padding-top:10px;font-size:12px;color:#557080}
.rp-rag-context-box h4{margin:0 0 6px;font-size:12.5px;color:#163b53}
.rp-rag-context-box p{margin:0 0 6px}
.rp-rag-context-box ul{margin:0;padding-left:18px;display:grid;gap:4px}
@media(max-width:960px){.rp-stage-bar,.rp-parsed-bar,.rp-qa-dual,.rp-miss-grid,.rp-refine-grid,.rp-override-pickers{grid-template-columns:1fr}.rp-flow-diagram{grid-template-columns:1fr}.rp-flow-diagram i{display:none}.rp-override-grid{grid-template-columns:repeat(2,1fr)}}
</style>
