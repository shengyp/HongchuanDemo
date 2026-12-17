<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../api'
import type { FoodcomGraphStatistics, FoodcomSummary, KgSummary, SourceCatalog } from '../types'

const foodcom = ref<FoodcomSummary | null>(null)
const foodcomStats = ref<FoodcomGraphStatistics | null>(null)
const catalog = ref<SourceCatalog | null>(null)
const kgSummary = ref<KgSummary | null>(null)
const loading = ref(true)
const error = ref('')

const tailShare = computed(() => foodcom.value?.ingredient_count && foodcom.value.tail_count != null
  ? (foodcom.value.tail_count / foodcom.value.ingredient_count * 100).toFixed(1) + '%' : '—')
const headCount = computed(() => (foodcom.value?.ingredient_count ?? 0) - (foodcom.value?.tail_count ?? 0))
const totalUploadedTriples = computed(() => (kgSummary.value?.datasets ?? []).reduce((acc, item) => acc + item.triple_count, 0))
const maxFreqBin = computed(() => Math.max(1, ...(foodcomStats.value?.frequency_bins ?? []).map(b => b.count)))
const fmt = (value?: number) => value == null ? '—' : value.toLocaleString('zh-CN')

async function refresh(): Promise<void> {
  loading.value = true
  error.value = ''
  const [a, b, c, d] = await Promise.allSettled([
    api.foodcomSummary(),
    api.sourceCatalog(),
    api.foodcomGraphStatistics(),
    api.kgSummary(),
  ])
  foodcom.value = a.status === 'fulfilled' ? a.value : null
  catalog.value = b.status === 'fulfilled' ? b.value : null
  foodcomStats.value = c.status === 'fulfilled' ? c.value : null
  kgSummary.value = d.status === 'fulfilled' ? d.value : null
  if (a.status === 'rejected' || b.status === 'rejected') error.value = '部分数据源暂时无法读取，请检查本地服务。'
  loading.value = false
}

onMounted(refresh)
</script>

<template>
  <div class="content-page data-quality-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">DATA SOURCES &amp; STATISTICS</p>
        <h1>数据来源与统计分析</h1>
        <p>汇总中文菜谱、USDA 营养数据与用户营养知识图谱的接入规模、长尾分布与统计指标。</p>
      </div>
      <v-btn variant="outlined" color="primary" :loading="loading" @click="refresh">刷新统计</v-btn>
    </header>
    <p v-if="error" class="form-error" role="status">{{ error }}</p>

    <section class="quality-grid" aria-label="数据源统计概览">
      <v-card variant="outlined" class="quality-card">
        <span>中文菜谱</span>
        <strong>{{ fmt(foodcom?.recipe_count) }}</strong>
        <small>道食谱 · {{ fmt(foodcom?.ingredient_count) }} 种食材 · {{ fmt(foodcom?.link_count) }} 条关联</small>
        <v-chip size="small" :color="foodcom?.available ? 'success' : 'warning'" variant="tonal">{{ foodcom?.available ? '已接入统计' : '未就绪' }}</v-chip>
      </v-card>
      <v-card variant="outlined" class="quality-card">
        <span>长尾少见食材占比</span>
        <strong>{{ tailShare }}</strong>
        <small>{{ fmt(foodcom?.tail_count) }} 种长尾（≤ {{ foodcom?.tail_threshold ?? '—' }} 次）· {{ fmt(headCount) }} 种常规</small>
        <v-chip size="small" color="info" variant="tonal">长尾补偿目标区</v-chip>
      </v-card>
      <v-card variant="outlined" class="quality-card">
        <span>USDA 营养数据</span>
        <strong>{{ fmt(catalog?.complete_count) }}</strong>
        <small>条六项完整营养记录可供查询</small>
        <v-chip size="small" :color="catalog?.source ? 'success' : 'warning'" variant="tonal">{{ catalog?.source ? '可以查询' : '未就绪' }}</v-chip>
      </v-card>
      <v-card variant="outlined" class="quality-card">
        <span>用户营养知识图谱</span>
        <strong>{{ fmt(totalUploadedTriples) }}</strong>
        <small>{{ kgSummary?.datasets.length ?? 0 }} 个已上传四元组数据集</small>
        <v-chip size="small" color="primary" variant="tonal">已接入可查询</v-chip>
      </v-card>
    </section>

    <section class="stats-visual-grid" aria-label="可视化统计图表">
      <article class="surface stats-panel">
        <div class="research-section-head">
          <div><h2>中文菜谱食材频次长尾分布</h2><p>横轴为食材出现在不同食谱中的次数区间，纵轴为对应食材种数。</p></div>
          <span class="soft-badge">长尾统计</span>
        </div>
        <div v-if="foodcomStats?.frequency_bins?.length" class="dq-bars">
          <div v-for="bin in foodcomStats.frequency_bins" :key="bin.label" class="dq-bar-col">
            <span class="dq-bar-val">{{ fmt(bin.count) }}</span>
            <div class="dq-bar-track"><div :style="{ height: Math.max(6, bin.count / maxFreqBin * 100) + '%' }"></div></div>
            <small>{{ bin.label }}</small>
          </div>
        </div>
        <p v-else class="muted">暂无频次分布统计数据。</p>
      </article>

      <article class="surface stats-panel">
        <div class="research-section-head">
          <div><h2>已接入知识图谱数据集汇总</h2><p>用于营养食谱关联分析、属性子图展示与 RAG 检索支撑。</p></div>
          <span class="soft-badge">图谱统计</span>
        </div>
        <div class="dq-table-wrap">
          <table class="dq-table">
            <thead><tr><th>数据集名称</th><th>类型</th><th>关系/记录数</th><th>来源</th></tr></thead>
            <tbody>
              <tr>
                <td><strong>中文菜谱默认索引</strong></td>
                <td>食谱-食材二部图</td>
                <td>{{ fmt(foodcom?.link_count) }}</td>
                <td>中文菜谱</td>
              </tr>
              <tr v-for="ds in kgSummary?.datasets ?? []" :key="ds.id">
                <td><strong>{{ ds.name }}</strong></td>
                <td>营养知识四元组</td>
                <td>{{ fmt(ds.triple_count) }}</td>
                <td>{{ ds.source }}</td>
              </tr>
              <tr>
                <td><strong>USDA Foundation Foods</strong></td>
                <td>每 100g 营养表</td>
                <td>{{ fmt(catalog?.complete_count) }}</td>
                <td>USDA FDC</td>
              </tr>
            </tbody>
          </table>
        </div>
      </article>
    </section>

    <section class="surface">
      <div class="research-section-head"><div><h2>这些数据怎样协同使用</h2><p>查看真实食谱搭配可直接用中文菜谱；计算营养前需匹配营养表并确认克数。</p></div><span class="soft-badge">使用说明</span></div>
      <div class="quality-checks">
        <div><span class="quality-step">01</span><div><strong>先确认是同一种食材</strong><p>例如“鸡胸肉”需要对应到准确的营养记录，避免名称相近却不是同一种食物。</p></div><v-chip size="small" color="warning" variant="tonal">尚未批量匹配</v-chip></div>
        <div><span class="quality-step">02</span><div><strong>再填写每种食材的用量</strong><p>原始食谱清单没有可靠的逐项克数；填入克数或经 Refining 精调后才能计算整道菜营养。</p></div><v-chip size="small" color="warning" variant="tonal">需要补充</v-chip></div>
        <div><span class="quality-step">03</span><div><strong>最后查看营养与图谱来源</strong><p>计算与问答结果均保留营养记录、食材克重和 KG 证据来源，方便核对。</p></div><v-chip size="small" color="info" variant="tonal">可追溯</v-chip></div>
      </div>
      <v-alert class="quality-alert" type="info" variant="tonal" density="comfortable">中文菜谱和 USDA 目前是两套独立数据，用户上传的营养知识图谱单独存放；上述统计数值反映各自真实规模，不会跨源混算。</v-alert>
    </section>
  </div>
</template>

<style scoped>
.quality-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;margin-bottom:18px}
.quality-card{display:flex;flex-direction:column;align-items:flex-start;gap:8px;padding:18px;border-radius:16px!important;background:#fff}
.quality-card span{font-size:13px;font-weight:700;color:#547366}
.quality-card strong{font-size:28px;line-height:1.1;color:#174e3f}
.quality-card small{color:#708b7b;font-size:12px}
.quality-card .v-chip{margin-top:4px}
.stats-visual-grid{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:18px}
.stats-panel{margin:0}
.dq-bars{display:grid;grid-template-columns:repeat(auto-fit,minmax(56px,1fr));gap:10px;align-items:end;height:185px;padding-top:10px}
.dq-bar-col{display:flex;flex-direction:column;align-items:center;gap:6px;height:100%}
.dq-bar-val{font-size:11px;font-weight:700;color:#1f5c49}
.dq-bar-track{flex:1;width:100%;max-width:38px;background:#eaf4ef;border-radius:8px;display:flex;align-items:flex-end;overflow:hidden}
.dq-bar-track div{width:100%;background:linear-gradient(180deg,#169977,#2eb995);border-radius:8px 8px 0 0}
.dq-bar-col small{font-size:11px;color:#6f887e}
.dq-table-wrap{overflow:auto}
.dq-table{width:100%;border-collapse:collapse;font-size:12px}
.dq-table th,.dq-table td{padding:9px 10px;border-bottom:1px solid #e6f0ea;text-align:left}
.dq-table th{color:#496b5d;background:#f4faf7}
.dq-table td strong{color:#174738}
.quality-checks>div{display:flex;align-items:center;gap:15px;padding:15px 0;border-bottom:1px solid #e4eee7}
.quality-checks>div:last-child{border-bottom:0}
.quality-step{display:grid;place-items:center;flex:none;width:36px;height:36px;border-radius:10px;background:#e8f4ed;color:#16826a;font-weight:800}
.quality-checks>div>div{flex:1;min-width:0}
.quality-checks strong{color:#1e4b3a}
.quality-checks p{margin:4px 0 0;color:#718b7c;font-size:13px}
.quality-alert{margin-top:13px}
@media(max-width:960px){.quality-grid{grid-template-columns:repeat(2,1fr)}.stats-visual-grid{grid-template-columns:1fr}}
@media(max-width:600px){.quality-grid{grid-template-columns:1fr}}
</style>
