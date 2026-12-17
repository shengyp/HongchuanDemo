<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api } from '../api'
import type { FoodcomGraphStatistics, FoodcomGraphTriplePage, FoodcomSummary, KgSummary, KgTriple, KgTriplePage, KgValidationResult } from '../types'

const emit = defineEmits<{ (event: 'open-foodcom' | 'open-graph'): void }>()

type SubView = 'home' | 'upload' | 'stats'
const subView = ref<SubView>('home')

const summary = ref<KgSummary | null>(null)
const foodcom = ref<FoodcomSummary | null>(null)
const foodcomStats = ref<FoodcomGraphStatistics | null>(null)
const foodcomTriples = ref<FoodcomGraphTriplePage | null>(null)
const selectedDataset = ref<number | 'foodcom'>('foodcom')

const deleteDialog = ref(false)
const deleting = ref(false)
const datasetNotice = ref('')
const renameName = ref('')
const renaming = ref(false)

const triples = ref<KgTriplePage | null>(null)
const file = ref<File | null>(null)
const fileText = ref('')
const validation = ref<KgValidationResult | null>(null)
const validating = ref(false)
const name = ref('')
const source = ref('')

const search = ref('')
const filterRelation = ref('')
const filterMinConf = ref<string>('')
const page = ref(1)
const busy = ref(false)
const loading = ref(true)
const error = ref('')
const success = ref('')

// Single quadruple CRUD dialog
const tripleDialog = ref(false)
const tripleMode = ref<'create' | 'edit'>('create')
const editingTripleId = ref<number | null>(null)
const tripleSaving = ref(false)
const tripleError = ref('')
const tripleForm = reactive({
  head: '',
  head_type: '食材',
  relation: '搭配示例',
  tail: '',
  tail_type: '食材',
  confidence: 0.85,
  source: '用户录入',
  evidence: '',
})

const selectedKgDataset = computed(() => selectedDataset.value === 'foodcom' ? null : summary.value?.datasets.find(item => item.id === selectedDataset.value) ?? null)
const selectedId = computed(() => selectedDataset.value === 'foodcom' ? 0 : selectedDataset.value)
const bins = computed(() => summary.value?.confidence_bins ?? [])
const maxBin = computed(() => Math.max(1, ...bins.value.map(item => item.count)))
const maxFoodBin = computed(() => Math.max(1, ...(foodcomStats.value?.frequency_bins ?? []).map(item => item.count)))
const maxTopDegree = computed(() => Math.max(1, ...(summary.value?.top_entities ?? []).map(item => item.degree)))
const totalPages = computed(() => Math.max(1, Math.ceil(((selectedDataset.value === 'foodcom' ? foodcomTriples.value : triples.value)?.total ?? 0) / 20)))

async function load(datasetId?: number): Promise<void> {
  summary.value = await api.kgSummary(datasetId)
  if (selectedDataset.value !== 'foodcom' && summary.value.dataset) {
    const minC = filterMinConf.value === '' ? undefined : Number(filterMinConf.value)
    triples.value = await api.kgTriples(summary.value.dataset.id, search.value, page.value, filterRelation.value, minC)
  } else {
    triples.value = null
  }
}

onMounted(async () => {
  try {
    const kg = await api.kgSummary()
    summary.value = kg
    foodcom.value = await api.foodcomSummary()
    if (kg.available && kg.dataset) {
      selectedDataset.value = kg.dataset.id
      renameName.value = kg.dataset.name
      triples.value = await api.kgTriples(kg.dataset.id, '', 1)
    }
    if (foodcom.value.available) {
      [foodcomStats.value, foodcomTriples.value] = await Promise.all([api.foodcomGraphStatistics(), api.foodcomGraphTriples('', 1)])
    }
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '数据集加载失败' }
  finally { loading.value = false }
})

async function pick(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  file.value = input.files?.[0] ?? null
  validation.value = null
  fileText.value = ''
  error.value = ''
  success.value = ''
  if (!file.value) return
  if (!name.value.trim()) name.value = file.value.name.replace(/\.(csv|json)$/i, '')
  if (file.value.size > 20_000_000) { error.value = '文件不能超过 20 MB'; return }
  validating.value = true
  try {
    fileText.value = await file.value.text()
    validation.value = await api.kgValidate(file.value.name, fileText.value)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '格式检查失败'
  } finally {
    validating.value = false
  }
}

async function upload(): Promise<void> {
  error.value = ''
  success.value = ''
  datasetNotice.value = ''
  if (!file.value) { error.value = '请先选择 CSV 或 JSON 文件'; return }
  if (!name.value.trim()) { error.value = '请填写数据集名称'; return }
  if (validation.value && !validation.value.valid) { error.value = '格式检查未通过，请根据下方错误提示修正文件后再导入'; return }
  busy.value = true
  try {
    const content = fileText.value || await file.value.text()
    const result = await api.kgImport(file.value.name, content, name.value.trim(), source.value.trim())
    summary.value = result
    selectedDataset.value = result.dataset!.id
    renameName.value = result.dataset!.name
    page.value = 1
    search.value = ''
    filterRelation.value = ''
    filterMinConf.value = ''
    triples.value = await api.kgTriples(result.dataset!.id, '', 1)
    success.value = '格式检查通过，已导入 ' + result.dataset!.triple_count.toLocaleString() + ' 条知识四元组，图谱统计已更新。'
    file.value = null
    fileText.value = ''
    validation.value = null
    const input = document.getElementById('kg-file') as HTMLInputElement | null
    if (input) input.value = ''
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '上传失败' }
  finally { busy.value = false }
}

async function changeDataset(id: number | 'foodcom'): Promise<void> {
  selectedDataset.value = id
  error.value = ''
  datasetNotice.value = ''
  page.value = 1
  search.value = ''
  filterRelation.value = ''
  filterMinConf.value = ''
  if (id === 'foodcom') {
    triples.value = null
    renameName.value = ''
    if (foodcom.value?.available) foodcomTriples.value = await api.foodcomGraphTriples('', 1)
    return
  }
  try {
    await load(id)
    renameName.value = summary.value?.dataset?.name ?? ''
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '切换失败' }
}

async function saveName(): Promise<void> {
  if (selectedDataset.value === 'foodcom' || renaming.value) return
  if (!renameName.value.trim()) { error.value = '请填写数据集名称'; return }
  renaming.value = true
  error.value = ''
  success.value = ''
  try {
    summary.value = await api.kgRename(selectedDataset.value, renameName.value.trim())
    renameName.value = summary.value.dataset?.name ?? renameName.value
    success.value = '数据集已重命名为“' + renameName.value + '”。'
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '重命名失败' }
  finally { renaming.value = false }
}

async function deleteSelected(): Promise<void> {
  if (selectedDataset.value === 'foodcom' || deleting.value || !selectedKgDataset.value) return
  deleting.value = true
  error.value = ''
  const deletedName = selectedKgDataset.value.name
  try {
    summary.value = await api.kgDelete(selectedDataset.value)
    selectedDataset.value = summary.value.dataset ? summary.value.dataset.id : 'foodcom'
    renameName.value = summary.value.dataset?.name ?? ''
    page.value = 1
    search.value = ''
    if (selectedDataset.value !== 'foodcom') {
      triples.value = await api.kgTriples(selectedDataset.value, '', 1)
    } else {
      triples.value = null
    }
    deleteDialog.value = false
    datasetNotice.value = '已删除“' + deletedName + '”及其关联分析任务。中文菜谱默认数据未受影响。'
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '删除失败'; deleteDialog.value = false }
  finally { deleting.value = false }
}

function openCreateTriple(): void {
  if (selectedDataset.value === 'foodcom') {
    error.value = '中文菜谱为只读基础索引，请先选择一个已上传的用户营养知识数据集再新增四元组。'
    return
  }
  tripleMode.value = 'create'
  editingTripleId.value = null
  tripleError.value = ''
  tripleForm.head = ''
  tripleForm.head_type = '食材'
  tripleForm.relation = summary.value?.relation_types?.[0]?.name || '搭配示例'
  tripleForm.tail = ''
  tripleForm.tail_type = '食材'
  tripleForm.confidence = 0.85
  tripleForm.source = selectedKgDataset.value?.source || '用户录入'
  tripleForm.evidence = ''
  tripleDialog.value = true
}

function openEditTriple(item: KgTriple): void {
  tripleMode.value = 'edit'
  editingTripleId.value = item.id
  tripleError.value = ''
  tripleForm.head = item.head
  tripleForm.head_type = item.head_type
  tripleForm.relation = item.relation
  tripleForm.tail = item.tail
  tripleForm.tail_type = item.tail_type
  tripleForm.confidence = item.confidence ?? 0.8
  tripleForm.source = item.source
  tripleForm.evidence = item.evidence
  tripleDialog.value = true
}

async function saveTriple(): Promise<void> {
  tripleError.value = ''
  if (!tripleForm.head.trim() || !tripleForm.relation.trim() || !tripleForm.tail.trim()) {
    tripleError.value = '起始实体、关系和目标实体均不能为空'
    return
  }
  if (Number.isNaN(tripleForm.confidence) || tripleForm.confidence < 0 || tripleForm.confidence > 1) {
    tripleError.value = '置信度必须在 0 到 1 之间'
    return
  }
  tripleSaving.value = true
  try {
    if (tripleMode.value === 'create') {
      await api.kgCreateTriple({
        dataset_id: selectedId.value,
        head: tripleForm.head.trim(),
        relation: tripleForm.relation.trim(),
        tail: tripleForm.tail.trim(),
        confidence: Number(tripleForm.confidence),
        head_type: tripleForm.head_type.trim() || '食材',
        tail_type: tripleForm.tail_type.trim() || '食材',
        source: tripleForm.source.trim() || '用户录入',
        evidence: tripleForm.evidence.trim(),
      })
      success.value = '已新增一条知识四元组。'
    } else if (editingTripleId.value != null) {
      await api.kgUpdateTriple({
        id: editingTripleId.value,
        head: tripleForm.head.trim(),
        relation: tripleForm.relation.trim(),
        tail: tripleForm.tail.trim(),
        confidence: Number(tripleForm.confidence),
        head_type: tripleForm.head_type.trim() || '食材',
        tail_type: tripleForm.tail_type.trim() || '食材',
        source: tripleForm.source.trim() || '用户录入',
        evidence: tripleForm.evidence.trim(),
      })
      success.value = '已更新知识四元组（编号 ' + editingTripleId.value + '）。'
    }
    tripleDialog.value = false
    await load(selectedId.value)
  } catch (cause) {
    tripleError.value = cause instanceof Error ? cause.message : '保存失败'
  } finally {
    tripleSaving.value = false
  }
}

async function removeTriple(item: KgTriple): Promise<void> {
  error.value = ''
  try {
    summary.value = await api.kgDeleteTriple(item.id)
    await load(selectedId.value)
    success.value = `已删除四元组「${item.head} - ${item.relation} - ${item.tail}」。`
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '删除失败'
  }
}

function count(value?: number): string { return (value ?? 0).toLocaleString('zh-CN') }

async function searchTriples(nextPage = 1): Promise<void> {
  page.value = nextPage
  try {
    if (selectedDataset.value === 'foodcom') {
      foodcomTriples.value = await api.foodcomGraphTriples(search.value, page.value)
    } else {
      const minC = filterMinConf.value === '' ? undefined : Number(filterMinConf.value)
      triples.value = await api.kgTriples(selectedId.value, search.value, page.value, filterRelation.value, minC)
    }
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '检索失败' }
}

function downloadTemplate(): void {
  const csv = '\uFEFFhead,relation,tail,confidence,evidence,source,head_type,tail_type\n菠菜,富含,铁,0.85,示例证据,示例来源,食材,营养素\n豆腐,搭配示例,青椒,0.92,高蛋白低脂家常搭配,用户营养知识库,食材,食材\n'
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = '营养知识四元组模板.csv'
  link.click()
  URL.revokeObjectURL(url)
}
</script>

<template>
  <div class="kg-page">
    <div class="kg-heading">
      <div>
        <p class="kg-eyebrow">USER NUTRITION KNOWLEDGE MANAGEMENT</p>
        <h2>用户营养知识管理</h2>
        <p>接入营养知识图谱数据，提供数据管理、上传格式校验、检索查询以及统计与可视化分析。</p>
      </div>
      <div class="kg-head-ops">
        <button class="kg-light-button" type="button" @click="downloadTemplate">下载四元组 CSV 模板</button>
        <button class="kg-light-button" type="button" @click="emit('open-graph')">图谱关联分析 ↗</button>
      </div>
    </div>

    <!-- 三个独立清晰的子视图切换：功能模块主页 / 上传格式检查与四元组列表 / 查询与统计 -->
    <nav class="kg-view-tabs" aria-label="用户营养知识管理子视图">
      <button type="button" :class="{ active: subView === 'home' }" @click="subView = 'home'">
        <span>01</span>
        <div><strong>功能模块主页</strong><small>数据集接入与营养图谱概览</small></div>
      </button>
      <button type="button" :class="{ active: subView === 'upload' }" @click="subView = 'upload'">
        <span>02</span>
        <div><strong>数据管理</strong><small>上传格式检查与四元组数据集管理</small></div>
      </button>
      <button type="button" :class="{ active: subView === 'stats' }" @click="subView = 'stats'">
        <span>03</span>
        <div><strong>查询与统计分析</strong><small>多条件检索 + 置信度/实体可视化统计</small></div>
      </button>
    </nav>

    <p v-if="error" class="kg-error" role="alert">{{ error }}</p>
    <p v-if="success" class="kg-success" role="status">{{ success }}</p>
    <p v-if="datasetNotice" class="kg-success" role="status">{{ datasetNotice }}</p>

    <div v-if="loading" class="kg-empty">正在读取营养知识图谱数据集…</div>

    <!-- ==================== 视图 1：功能模块主页 ==================== -->
    <template v-else-if="subView === 'home'">
      <section class="kg-datasets">
        <div class="kg-section-title">
          <span class="kg-step">01</span>
          <div><h3>已接入营养知识图谱列表</h3><p>切换数据集以查看对应的图谱规模、数据来源与四元组明细。</p></div>
        </div>
        <div class="kg-dataset-grid">
          <button v-if="foodcom?.available" class="kg-dataset-card" :class="{ active: selectedDataset === 'foodcom' }" :aria-pressed="selectedDataset === 'foodcom'" @click="changeDataset('foodcom')">
            <span class="kg-dataset-top"><strong>中文菜谱数据</strong><em>已接入</em></span>
            <span class="kg-dataset-kind">真实食谱索引 · 默认数据集</span>
            <span class="kg-dataset-meta">{{ count(foodcom.recipe_count) }} 道食谱 · {{ count(foodcom.ingredient_count) }} 种食材</span>
            <small>{{ foodcom.source ?? '中文菜谱' }}</small>
          </button>
          <button v-for="item in summary?.datasets ?? []" :key="item.id" class="kg-dataset-card" :class="{ active: selectedDataset === item.id }" :aria-pressed="selectedDataset === item.id" @click="changeDataset(item.id)">
            <span class="kg-dataset-top"><strong>{{ item.name }}</strong><em>已上传</em></span>
            <span class="kg-dataset-kind">营养知识四元组数据集</span>
            <span class="kg-dataset-meta">{{ count(item.triple_count) }} 条四元组 · {{ item.filename }}</span>
            <small>{{ item.source }} · {{ item.imported_at.slice(0, 10) }}</small>
          </button>
        </div>

        <form v-if="selectedDataset !== 'foodcom'" class="kg-rename" @submit.prevent="saveName">
          <label>当前数据集名称<input v-model="renameName" maxlength="100" aria-label="当前数据集名称" placeholder="输入新的数据集名称"></label>
          <button type="submit" :disabled="renaming || !renameName.trim()">{{ renaming ? '保存中…' : '保存名称' }}</button>
          <button class="kg-delete-trigger" type="button" @click="deleteDialog = true">删除数据集</button>
          <small>重命名只修改显示名称；删除将移除该数据集四元组及关联分析任务。</small>
        </form>
      </section>

      <section v-if="selectedDataset === 'foodcom' && foodcom?.available" class="kg-foodcom-overview">
        <div class="kg-foodcom-head">
          <div class="kg-section-title"><span class="kg-step">02</span><div><h3>图谱概览 · 中文菜谱</h3><p>基于真实食谱与食材组成关系构建的营养二部图。</p></div></div>
          <div class="kg-quick-btns">
            <button class="kg-light-button" type="button" @click="subView = 'stats'">进入查询与统计 →</button>
            <button class="kg-light-button" type="button" @click="emit('open-foodcom')">查看真实食谱明细 →</button>
          </div>
        </div>
        <div class="kg-status"><span class="kg-status-dot"></span><div><strong>当前选中：中文菜谱基础索引</strong><small>{{ foodcom.source }} · {{ foodcom.source_file }}</small></div></div>
        <div class="kg-stats">
          <article><span>食谱节点</span><strong>{{ count(foodcom.recipe_count) }}</strong><small>真实食谱记录</small></article>
          <article><span>食材节点</span><strong>{{ count(foodcom.ingredient_count) }}</strong><small>原始食材名称</small></article>
          <article><span>长尾食材</span><strong>{{ count(foodcom.tail_count) }}</strong><small>出现频次 ≤ {{ foodcom.tail_threshold }}</small></article>
          <article><span>食材与食谱关联</span><strong>{{ count(foodcom.link_count) }}</strong><small>食谱组成关系</small></article>
        </div>
        <div class="kg-foodcom-examples">
          <div><h4>高频食材示例</h4><p v-for="item in foodcom.top_ingredients?.slice(0, 5)" :key="item.id"><strong>{{ item.name }}</strong><span>{{ count(item.frequency) }} 道食谱</span></p></div>
          <div><h4>长尾食材示例</h4><p v-for="item in foodcom.tail_examples?.slice(0, 5)" :key="item.id"><strong>{{ item.name }}</strong><span>{{ count(item.frequency) }} 道食谱</span></p></div>
        </div>
      </section>

      <section v-else-if="selectedDataset !== 'foodcom' && summary?.available" class="kg-overview">
        <div class="kg-foodcom-head">
          <div class="kg-section-title"><span class="kg-step">02</span><div><h3>营养知识图谱概览 · {{ summary.dataset?.name }}</h3><p>支持四元组增删改查、格式检查导入以及多维统计可视化。</p></div></div>
          <div class="kg-quick-btns">
            <button class="kg-light-button" type="button" @click="subView = 'upload'">进入数据管理 →</button>
            <button class="kg-light-button" type="button" @click="subView = 'stats'">查看统计分析 →</button>
          </div>
        </div>
        <div class="kg-status">
          <span class="kg-status-dot"></span>
          <div><strong>本地营养知识图谱已就绪</strong><small>{{ summary.dataset?.name }} · {{ summary.dataset?.filename }} · {{ summary.dataset?.source }}</small></div>
          <span class="kg-status-date">{{ summary.dataset?.imported_at.slice(0, 10) }}</span>
        </div>
        <div class="kg-stats">
          <article><span>实体节点</span><strong>{{ count(summary.node_count) }}</strong><small>按名称与类别去重</small></article>
          <article><span>知识四元组</span><strong>{{ count(summary.edge_count) }}</strong><small>含置信度关系记录</small></article>
          <article><span>实体类型</span><strong>{{ summary.entity_type_count }}</strong><small>节点类别数</small></article>
          <article><span>平均置信度</span><strong>{{ ((summary.average_confidence ?? 0) * 100).toFixed(1) }}%</strong><small>区间 {{ ((summary.min_confidence ?? 0) * 100).toFixed(0) }}%–{{ ((summary.max_confidence ?? 0) * 100).toFixed(0) }}%</small></article>
        </div>
      </section>
    </template>

    <!-- ==================== 视图 2：上传格式检查 + 四元组 CRUD 列表 ==================== -->
    <template v-else-if="subView === 'upload'">
      <section class="kg-upload">
        <div class="kg-section-title">
          <span class="kg-step">01</span>
          <div><h3>上传营养知识数据与格式检查</h3><p>选择 CSV 或 JSON 文件后自动执行四元组字段、编码与置信度 [0, 1] 格式校验，通过后再入库构建图谱。</p></div>
        </div>
        <div class="kg-upload-grid">
          <label class="kg-file-box" for="kg-file">
            <input id="kg-file" type="file" accept=".csv,.json,text/csv,application/json" @change="pick">
            <span class="kg-upload-icon">↑</span>
            <strong>{{ file ? file.name : '选择营养知识四元组文件' }}</strong>
            <small>{{ file ? (file.size / 1024).toFixed(1) + ' KB · ' + (validating ? '正在格式检查…' : '已完成检查') : '点击选择 CSV / JSON 文件，最大 20 MB' }}</small>
          </label>
          <div class="kg-upload-fields">
            <label>数据集名称 <b class="kg-required">*</b><input v-model="name" maxlength="100" placeholder="选择文件后填写名称"></label>
            <label>数据来源<input v-model="source" maxlength="300" placeholder="例如：营养知识图谱整理（可选）"></label>
            <button class="kg-primary-button" type="button" :disabled="busy || validating || (validation != null && !validation.valid)" @click="upload">{{ busy ? '正在导入…' : '通过检查并构建图谱' }} <span>→</span></button>
          </div>
        </div>
        <p class="kg-format">四元组必需字段：<code>head</code>（起始实体）、<code>relation</code>（关系）、<code>tail</code>（目标实体）、<code>confidence</code>（置信度 0–1）；可选：<code>evidence</code>、<code>source</code>、<code>head_type</code>、<code>tail_type</code>。</p>

        <!-- 格式检查结果面板 -->
        <div v-if="validation" class="kg-check-panel" :class="validation.valid ? 'ok' : 'fail'">
          <div class="kg-check-head">
            <strong>{{ validation.valid ? '✓ 格式检查通过' : '✕ 格式检查发现异常' }}</strong>
            <span>格式：{{ validation.format }} · 总行数 {{ validation.total_rows }} · 合法 {{ validation.valid_rows }} · 异常 {{ validation.error_rows }}</span>
          </div>
          <div class="kg-check-list">
            <div v-for="chk in validation.checks" :key="chk.name" class="kg-check-item" :class="chk.passed ? 'pass' : 'err'">
              <b>{{ chk.passed ? '通过' : '未通过' }}</b>
              <span>{{ chk.name }}</span>
              <small>{{ chk.detail }}</small>
            </div>
          </div>
          <div v-if="validation.errors.length" class="kg-check-errors">
            <strong>错误行明细：</strong>
            <ul><li v-for="errLine in validation.errors" :key="errLine">{{ errLine }}</li></ul>
          </div>
          <div v-if="validation.preview.length" class="kg-preview-wrap">
            <small>合法四元组预览（前 {{ validation.preview.length }} 条）：</small>
            <table class="kg-mini-table">
              <thead><tr><th>起始实体</th><th>关系</th><th>目标实体</th><th>置信度</th><th>类别</th></tr></thead>
              <tbody>
                <tr v-for="(row, i) in validation.preview" :key="i">
                  <td>{{ row.head }}</td><td><span class="kg-relation">{{ row.relation }}</span></td><td>{{ row.tail }}</td>
                  <td><span class="kg-confidence">{{ (row.confidence * 100).toFixed(0) }}%</span></td>
                  <td>{{ row.head_type }} → {{ row.tail_type }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <section class="kg-datasets">
        <div class="kg-section-title">
          <span class="kg-step">02</span>
          <div><h3>四元组数据集管理</h3><p>集中管理已上传的营养知识四元组数据集，支持切换当前数据集、在线重命名或删除整个数据集。</p></div>
        </div>
        <div v-if="(summary?.datasets ?? []).length" class="kg-dataset-grid">
          <button v-for="item in summary?.datasets ?? []" :key="item.id" class="kg-dataset-card" :class="{ active: selectedDataset === item.id }" :aria-pressed="selectedDataset === item.id" @click="changeDataset(item.id)">
            <span class="kg-dataset-top"><strong>{{ item.name }}</strong><em>编号 {{ item.id }}</em></span>
            <span class="kg-dataset-kind">四元组数据集 · {{ count(item.triple_count) }} 条</span>
            <span class="kg-dataset-meta">{{ item.filename }}</span>
            <small>{{ item.source }} · {{ item.imported_at.slice(0, 10) }}</small>
          </button>
        </div>
        <p v-else class="kg-empty">尚未上传四元组数据集，请在上方上传 CSV 或 JSON 文件并通过格式检查后入库。</p>
        <form v-if="selectedDataset !== 'foodcom'" class="kg-rename" @submit.prevent="saveName">
          <label>数据集重命名<input v-model="renameName" maxlength="100" aria-label="数据集重命名" placeholder="输入新的数据集名称"></label>
          <button type="submit" :disabled="renaming || !renameName.trim()">{{ renaming ? '保存中…' : '保存名称' }}</button>
          <button class="kg-delete-trigger" type="button" @click="deleteDialog = true">删除该数据集</button>
          <small>支持数据集级别的切换、改名与删除，下方可继续维护该数据集内的单条四元组。</small>
        </form>
      </section>

      <section class="kg-table-section">
        <div class="kg-table-top">
          <div class="kg-section-title">
            <span class="kg-step">03</span>
            <div>
              <h3>四元组列表展示</h3>
              <p>当前数据集：<strong>{{ selectedDataset === 'foodcom' ? '中文菜谱（只读基础索引）' : summary?.dataset?.name }}</strong></p>
            </div>
          </div>
          <div class="kg-crud-toolbar">
            <select class="kg-select-inline" :value="selectedDataset" @change="changeDataset(($event.target as HTMLSelectElement).value === 'foodcom' ? 'foodcom' : Number(($event.target as HTMLSelectElement).value))">
              <option v-if="foodcom?.available" value="foodcom">中文菜谱（只读）</option>
              <option v-for="item in summary?.datasets ?? []" :key="item.id" :value="item.id">{{ item.name }}（{{ item.triple_count }} 条）</option>
            </select>
            <button v-if="selectedDataset !== 'foodcom'" class="kg-primary-sm" type="button" @click="openCreateTriple">＋ 新增四元组</button>
          </div>
        </div>

        <div v-if="selectedDataset === 'foodcom'" class="kg-table-scroll">
          <table>
            <thead><tr><th>食谱 ID</th><th>起始实体（食谱）</th><th>关系</th><th>目标实体（食材）</th><th>置信度 / 频次</th><th>来源</th></tr></thead>
            <tbody>
              <tr v-for="item in foodcomTriples?.items" :key="item.recipe_id + '-' + item.ingredient_id">
                <td class="kg-muted">{{ item.recipe_id }}</td>
                <td><strong>{{ item.recipe_name }}</strong><small>食谱</small></td>
                <td><span class="kg-relation">包含食材</span></td>
                <td><strong>{{ item.ingredient_name }}</strong><small>食材</small></td>
                <td>{{ count(item.ingredient_frequency) }} 道食谱共现</td>
                <td>中文菜谱索引</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-else class="kg-table-scroll">
          <table>
            <thead><tr><th>ID</th><th>起始实体</th><th>关系</th><th>目标实体</th><th>置信度</th><th>来源与证据</th><th>操作</th></tr></thead>
            <tbody>
              <tr v-for="item in triples?.items" :key="item.id">
                <td class="kg-muted">{{ item.id }}</td>
                <td><strong>{{ item.head }}</strong><small>{{ item.head_type }}</small></td>
                <td><span class="kg-relation">{{ item.relation }}</span></td>
                <td><strong>{{ item.tail }}</strong><small>{{ item.tail_type }}</small></td>
                <td><span class="kg-confidence">{{ ((item.confidence ?? 0) * 100).toFixed(0) }}%</span></td>
                <td class="kg-evidence"><b>{{ item.source }}</b><br>{{ item.evidence || '未提供原文证据' }}</td>
                <td class="kg-row-ops">
                  <button type="button" class="kg-op-edit" @click="openEditTriple(item)">编辑</button>
                  <button type="button" class="kg-op-del" @click="removeTriple(item)">删除</button>
                </td>
              </tr>
              <tr v-if="!triples?.items.length"><td colspan="7" class="kg-table-empty">当前数据集暂无四元组记录，可点击上方“新增四元组”或上传文件导入。</td></tr>
            </tbody>
          </table>
        </div>
        <div class="kg-pagination">
          <span>共 {{ count(selectedDataset === 'foodcom' ? foodcomTriples?.total : triples?.total) }} 条 · 第 {{ page }} / {{ totalPages }} 页</span>
          <div><button :disabled="page <= 1" @click="searchTriples(page - 1)">上一页</button><button :disabled="page >= totalPages" @click="searchTriples(page + 1)">下一页</button></div>
        </div>
      </section>
    </template>

    <!-- ==================== 视图 3：查询与统计分析 ==================== -->
    <template v-else>
      <section class="kg-insights">
        <div class="kg-table-top">
          <div class="kg-section-title">
            <span class="kg-step">01</span>
            <div><h3>营养知识图谱统计与可视化分析</h3><p>从置信度分布、实体类型、关系类别与核心高频实体多维统计图谱结构。</p></div>
          </div>
          <select class="kg-select-inline" :value="selectedDataset" @change="changeDataset(($event.target as HTMLSelectElement).value === 'foodcom' ? 'foodcom' : Number(($event.target as HTMLSelectElement).value))">
            <option v-if="foodcom?.available" value="foodcom">中文菜谱基础索引</option>
            <option v-for="item in summary?.datasets ?? []" :key="item.id" :value="item.id">{{ item.name }}（{{ item.triple_count }} 条）</option>
          </select>
        </div>

        <template v-if="selectedDataset === 'foodcom' && foodcomStats?.available">
          <div class="kg-stats kg-foodcom-graph-stats">
            <article><span>节点总数</span><strong>{{ count(foodcomStats.node_count) }}</strong><small>食谱 + 食材</small></article>
            <article><span>关系总数</span><strong>{{ count(foodcomStats.edge_count) }}</strong><small>真实食谱组成</small></article>
            <article><span>实体类型</span><strong>{{ foodcomStats.entity_type_count }}</strong><small>食谱、食材</small></article>
            <article><span>关系类型</span><strong>{{ foodcomStats.relation_type_count }}</strong><small>包含食材</small></article>
          </div>
          <div class="kg-insight-grid">
            <article class="kg-chart-card">
              <div class="kg-card-head"><div><span>INGREDIENT FREQUENCY</span><h4>食材出现频次分布</h4></div></div>
              <div class="kg-bars">
                <div v-for="item in foodcomStats.frequency_bins" :key="item.label" class="kg-bar-item">
                  <span class="kg-bar-count">{{ count(item.count) }}</span>
                  <div class="kg-bar-track"><div :style="{ height: Math.max(4, item.count / maxFoodBin * 100) + '%' }"></div></div>
                  <small>{{ item.label }}</small>
                </div>
              </div>
            </article>
            <div class="kg-type-stack">
              <article class="kg-type-card"><div class="kg-card-head"><div><span>NODE TYPES</span><h4>实体类型分布</h4></div></div><div class="kg-chips"><span v-for="item in foodcomStats.node_types" :key="item.name">{{ item.name }} <b>{{ count(item.count) }}</b></span></div></article>
              <article class="kg-type-card"><div class="kg-card-head"><div><span>RELATION TYPES</span><h4>关系类型分布</h4></div></div><div class="kg-chips relation"><span v-for="item in foodcomStats.relation_types" :key="item.name">{{ item.name }} <b>{{ count(item.count) }}</b></span></div></article>
            </div>
          </div>
        </template>

        <template v-else-if="summary?.available">
          <div class="kg-stats">
            <article><span>实体节点</span><strong>{{ count(summary.node_count) }}</strong><small>去重后节点数</small></article>
            <article><span>四元组总数</span><strong>{{ count(summary.edge_count) }}</strong><small>带置信度关系</small></article>
            <article><span>平均置信度</span><strong>{{ ((summary.average_confidence ?? 0) * 100).toFixed(1) }}%</strong><small>最高 {{ ((summary.max_confidence ?? 0) * 100).toFixed(0) }}%</small></article>
            <article><span>实体 / 关系类别</span><strong>{{ summary.entity_type_count }} / {{ summary.relation_type_count }}</strong><small>结构多样性</small></article>
          </div>
          <div class="kg-insight-grid">
            <article class="kg-chart-card">
              <div class="kg-card-head"><div><span>CONFIDENCE DISTRIBUTION</span><h4>四元组置信度分布</h4></div><strong>均值 {{ ((summary.average_confidence ?? 0) * 100).toFixed(1) }}%</strong></div>
              <div class="kg-bars">
                <div v-for="item in bins" :key="item.label" class="kg-bar-item">
                  <span class="kg-bar-count">{{ item.count }}</span>
                  <div class="kg-bar-track"><div :style="{ height: Math.max(4, item.count / maxBin * 100) + '%' }"></div></div>
                  <small>{{ item.label }}</small>
                </div>
              </div>
            </article>
            <article class="kg-chart-card">
              <div class="kg-card-head"><div><span>CORE ENTITIES TOP 10</span><h4>高频核心实体分布</h4></div><small>按关联度数排序</small></div>
              <div class="kg-hbar-list">
                <div v-for="ent in (summary.top_entities ?? []).slice(0, 7)" :key="ent.name + ent.type" class="kg-hbar-row">
                  <span class="kg-hbar-label">{{ ent.name }} <small>{{ ent.type }}</small></span>
                  <div class="kg-hbar-track"><i :style="{ width: Math.max(8, ent.degree / maxTopDegree * 100) + '%' }"></i></div>
                  <b>{{ ent.degree }}</b>
                </div>
              </div>
            </article>
          </div>
          <div class="kg-type-pair">
            <article class="kg-type-card"><div class="kg-card-head"><div><span>NODE TYPES</span><h4>实体类型分布</h4></div><small>{{ summary.entity_type_count }} 类</small></div><div class="kg-chips"><span v-for="item in summary.node_types" :key="item.name">{{ item.name }} <b>{{ item.count }}</b></span></div></article>
            <article class="kg-type-card"><div class="kg-card-head"><div><span>RELATION TYPES</span><h4>关系类型分布</h4></div><small>{{ summary.relation_type_count }} 类</small></div><div class="kg-chips relation"><span v-for="item in summary.relation_types" :key="item.name">{{ item.name }} <b>{{ item.count }}</b></span></div></article>
          </div>
        </template>
      </section>

      <section class="kg-table-section">
        <div class="kg-table-top">
          <div class="kg-section-title"><span class="kg-step">02</span><div><h3>四元组多条件检索</h3><p>按实体关键词、关系类型与置信度阈值精准查询知识依据。</p></div></div>
          <form class="kg-search kg-search-multi" @submit.prevent="searchTriples(1)">
            <input v-model="search" placeholder="输入实体、关系或证据关键词" aria-label="检索四元组">
            <select v-if="selectedDataset !== 'foodcom'" v-model="filterRelation" aria-label="筛选关系类型">
              <option value="">全部关系</option>
              <option v-for="rel in summary?.relation_types ?? []" :key="rel.name" :value="rel.name">{{ rel.name }}</option>
            </select>
            <select v-if="selectedDataset !== 'foodcom'" v-model="filterMinConf" aria-label="筛选置信度">
              <option value="">全部置信度</option>
              <option value="0.6">置信度 ≥ 60%</option>
              <option value="0.8">置信度 ≥ 80%</option>
              <option value="0.9">置信度 ≥ 90%</option>
            </select>
            <button type="submit">查询</button>
          </form>
        </div>

        <div v-if="selectedDataset === 'foodcom'" class="kg-table-scroll">
          <table>
            <thead><tr><th>食谱 ID</th><th>起始实体（食谱）</th><th>关系</th><th>目标实体（食材）</th><th>频次</th><th>来源</th></tr></thead>
            <tbody>
              <tr v-for="item in foodcomTriples?.items" :key="item.recipe_id + '-' + item.ingredient_id">
                <td class="kg-muted">{{ item.recipe_id }}</td><td><strong>{{ item.recipe_name }}</strong></td>
                <td><span class="kg-relation">包含食材</span></td><td><strong>{{ item.ingredient_name }}</strong></td>
                <td>{{ count(item.ingredient_frequency) }} 道食谱</td><td>中文菜谱索引</td>
              </tr>
              <tr v-if="!foodcomTriples?.items.length"><td colspan="6" class="kg-table-empty">没有符合条件的食谱组成关系</td></tr>
            </tbody>
          </table>
        </div>
        <div v-else class="kg-table-scroll">
          <table>
            <thead><tr><th>ID</th><th>起始实体</th><th>关系</th><th>目标实体</th><th>置信度</th><th>来源</th><th>原文证据</th></tr></thead>
            <tbody>
              <tr v-for="item in triples?.items" :key="item.id">
                <td class="kg-muted">{{ item.id }}</td>
                <td><strong>{{ item.head }}</strong><small>{{ item.head_type }}</small></td>
                <td><span class="kg-relation">{{ item.relation }}</span></td>
                <td><strong>{{ item.tail }}</strong><small>{{ item.tail_type }}</small></td>
                <td><span class="kg-confidence">{{ ((item.confidence ?? 0) * 100).toFixed(0) }}%</span></td>
                <td>{{ item.source }}</td>
                <td class="kg-evidence">{{ item.evidence || '未提供' }}</td>
              </tr>
              <tr v-if="!triples?.items.length"><td colspan="7" class="kg-table-empty">没有符合检索条件的四元组</td></tr>
            </tbody>
          </table>
        </div>
        <div class="kg-pagination">
          <span>共 {{ count(selectedDataset === 'foodcom' ? foodcomTriples?.total : triples?.total) }} 条 · 第 {{ page }} / {{ totalPages }} 页</span>
          <div><button :disabled="page <= 1" @click="searchTriples(page - 1)">上一页</button><button :disabled="page >= totalPages" @click="searchTriples(page + 1)">下一页</button></div>
        </div>
      </section>
    </template>

    <!-- 删除数据集确认弹窗 -->
    <div v-if="deleteDialog && selectedKgDataset" class="kg-delete-backdrop" @click.self="deleteDialog = false">
      <section class="kg-delete-dialog" role="dialog" aria-modal="true" aria-labelledby="kg-delete-title">
        <span class="kg-delete-icon">!</span>
        <h3 id="kg-delete-title">删除数据集？</h3>
        <p>将永久删除 <strong>{{ selectedKgDataset.name }}</strong>、{{ count(selectedKgDataset.triple_count) }} 条四元组及关联分析任务。此操作无法撤销。</p>
        <div><button type="button" @click="deleteDialog = false">取消</button><button class="kg-delete-confirm" type="button" :disabled="deleting" @click="deleteSelected">{{ deleting ? '删除中…' : '确认删除' }}</button></div>
      </section>
    </div>

    <!-- 新增/编辑单条四元组弹窗 -->
    <div v-if="tripleDialog" class="kg-delete-backdrop" @click.self="tripleDialog = false">
      <section class="kg-triple-modal" role="dialog" aria-modal="true">
        <div class="kg-triple-head">
          <h3>{{ tripleMode === 'create' ? '新增知识四元组' : '编辑知识四元组（编号 ' + editingTripleId + '）' }}</h3>
          <button type="button" @click="tripleDialog = false">×</button>
        </div>
        <div class="kg-triple-body">
          <div class="kg-triple-row2">
            <label>起始实体（Head）<b>*</b><input v-model="tripleForm.head" placeholder="如：菠菜"></label>
            <label>起始实体类型<input v-model="tripleForm.head_type" placeholder="如：食材"></label>
          </div>
          <div class="kg-triple-row2">
            <label>关系（Relation）<b>*</b><input v-model="tripleForm.relation" placeholder="如：搭配示例 / 富含"></label>
            <label>置信度（0–1）<b>*</b><input v-model.number="tripleForm.confidence" type="number" min="0" max="1" step="0.01"></label>
          </div>
          <div class="kg-triple-row2">
            <label>目标实体（Tail）<b>*</b><input v-model="tripleForm.tail" placeholder="如：豆腐 / 铁"></label>
            <label>目标实体类型<input v-model="tripleForm.tail_type" placeholder="如：食材 / 营养素"></label>
          </div>
          <label>数据来源<input v-model="tripleForm.source" placeholder="如：用户营养知识整理"></label>
          <label>原文证据<textarea v-model="tripleForm.evidence" rows="2" placeholder="可选：记录该知识四元组的文献或数据依据"></textarea></label>
          <p v-if="tripleError" class="kg-error">{{ tripleError }}</p>
        </div>
        <div class="kg-triple-foot">
          <button type="button" class="kg-light-button" @click="tripleDialog = false">取消</button>
          <button type="button" class="kg-primary-sm" :disabled="tripleSaving" @click="saveTriple">{{ tripleSaving ? '保存中…' : '保存四元组' }}</button>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.kg-head-ops{display:flex;gap:10px;flex-wrap:wrap}
.kg-view-tabs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin-bottom:18px}
.kg-view-tabs button{display:flex;align-items:center;gap:12px;text-align:left;padding:13px 15px;border:1px solid #d6e6f0;border-radius:14px;background:#fff;cursor:pointer;transition:all .15s}
.kg-view-tabs button span{width:30px;height:30px;border-radius:9px;display:grid;place-items:center;background:#e6f3fa;color:#1688c0;font-weight:800;font-size:12px;flex:none}
.kg-view-tabs button strong{display:block;font-size:14px;color:#163b53}
.kg-view-tabs button small{display:block;font-size:11px;color:#6f8796;margin-top:2px}
.kg-view-tabs button.active{border-color:#1688c0;background:#eaf5fb;box-shadow:0 6px 18px #1688c018}
.kg-view-tabs button.active span{background:#1688c0;color:#fff}
.kg-quick-btns{display:flex;gap:8px;flex-wrap:wrap}
.kg-check-panel{margin-top:14px;padding:16px;border-radius:12px;border:1px solid #cde4f2;background:#f4fafe;display:grid;gap:12px}
.kg-check-panel.fail{border-color:#f0c4c4;background:#fff8f8}
.kg-check-head{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
.kg-check-head strong{font-size:14px;color:#1374a6}
.kg-check-panel.fail .kg-check-head strong{color:#b93636}
.kg-check-head span{font-size:12px;color:#627b8a}
.kg-check-list{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.kg-check-item{display:flex;align-items:center;gap:8px;padding:8px 11px;border-radius:9px;background:#fff;border:1px solid #deecf4;font-size:12px}
.kg-check-item b{padding:2px 7px;border-radius:999px;font-size:11px;background:#e2f3fb;color:#137aad;flex:none}
.kg-check-item.err b{background:#fce7e7;color:#bd3535}
.kg-check-item span{font-weight:700;color:#173b52}
.kg-check-item small{color:#6d8492;margin-left:auto}
.kg-check-errors{padding:10px 12px;border-radius:9px;background:#fdecec;color:#9d2d2d;font-size:12px}
.kg-check-errors ul{margin:6px 0 0;padding-left:18px}
.kg-preview-wrap small{display:block;color:#5c7686;font-size:12px;margin-bottom:6px;font-weight:700}
.kg-mini-table{width:100%;border-collapse:collapse;background:#fff;border-radius:9px;overflow:hidden;font-size:12px}
.kg-mini-table th,.kg-mini-table td{padding:7px 10px;border-bottom:1px solid #e4eef4;text-align:left}
.kg-mini-table th{background:#eef6fb;color:#2b5770}
.kg-crud-toolbar{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.kg-select-inline{padding:8px 12px;border:1px solid #cde0ec;border-radius:9px;background:#fff;color:#173b52;font-size:13px;font-weight:600}
.kg-primary-sm{border:0;border-radius:9px;background:#1688c0;color:#fff;padding:8px 14px;font-weight:700;font-size:13px;cursor:pointer}
.kg-primary-sm:hover{background:#0d75a8}
.kg-row-ops{white-space:nowrap;display:flex;gap:6px}
.kg-op-edit{border:1px solid #c5e1f4;background:#eef7fd;color:#1688c0;border-radius:7px;padding:4px 9px;font-size:12px;font-weight:700;cursor:pointer}
.kg-op-del{border:1px solid #f4cccc;background:#fdf0f0;color:#be3a3a;border-radius:7px;padding:4px 9px;font-size:12px;font-weight:700;cursor:pointer}
.kg-hbar-list{display:grid;gap:10px;margin-top:8px}
.kg-hbar-row{display:grid;grid-template-columns:130px 1fr 34px;align-items:center;gap:10px;font-size:12px}
.kg-hbar-label{color:#173b52;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.kg-hbar-label small{font-weight:400;color:#758b99}
.kg-hbar-track{height:10px;background:#e8f2f8;border-radius:999px;overflow:hidden}
.kg-hbar-track i{display:block;height:100%;border-radius:999px;background:linear-gradient(90deg,#1688c0,#2aa9c6)}
.kg-hbar-row b{text-align:right;color:#166c99}
.kg-type-pair{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:14px}
.kg-search-multi{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.kg-search-multi select{padding:8px 10px;border:1px solid #cde0ec;border-radius:9px;background:#fff;color:#173b52;font-size:13px}
.kg-triple-modal{width:min(580px,100%);background:#fff;border-radius:16px;overflow:hidden;box-shadow:0 24px 60px #0d253638}
.kg-triple-head{display:flex;justify-content:space-between;align-items:center;padding:15px 20px;border-bottom:1px solid #e4eef4}
.kg-triple-head h3{margin:0;font-size:17px;color:#163b53}
.kg-triple-head button{border:0;background:transparent;font-size:24px;color:#6c8291;cursor:pointer}
.kg-triple-body{padding:18px 20px;display:grid;gap:12px}
.kg-triple-body label{display:grid;gap:5px;font-size:13px;font-weight:700;color:#295066}
.kg-triple-body label b{color:#c63b3b}
.kg-triple-body input,.kg-triple-body textarea{padding:8px 11px;border:1px solid #cde0ec;border-radius:8px;font-size:13px;font-weight:400;color:#173b52}
.kg-triple-row2{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.kg-triple-foot{display:flex;justify-content:flex-end;gap:10px;padding:13px 20px;border-top:1px solid #e4eef4;background:#f7fafc}
@media(max-width:860px){.kg-view-tabs,.kg-check-list,.kg-type-pair,.kg-triple-row2{grid-template-columns:1fr}}
</style>
