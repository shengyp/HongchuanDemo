<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from './api'
import ChatPanel from './components/ChatPanel.vue'
import LoginPage from './components/LoginPage.vue'
import DataPanel from './components/DataPanel.vue'
import DiyPanel from './components/DiyPanel.vue'
import KgDataPanel from './components/KgDataPanel.vue'
import LinkPredictionPanel from './components/LinkPredictionPanel.vue'
import KgExplorePanel from './components/KgExplorePanel.vue'
import ModelCenterPanel from './components/ModelCenterPanel.vue'
import RecipePredictionPanel from './components/RecipePredictionPanel.vue'
import EvaluationDemoPanel from './components/EvaluationDemoPanel.vue'
import type { IngredientRow, NutritionDatasetOption, Summary, User } from './types'

type ModuleId = 'models' | 'data' | 'task' | 'diy' | 'qa'
type SectionId = 'modelcenter' | 'linktasks' | 'recipepred' | 'kg' | 'kgviz' | 'data' | 'chat' | 'diy' | 'evaluation'
interface ModuleItem {
  id: ModuleId
  number: string
  title: string
  english: string
  description: string
  focus: string[]
  sections: { id: SectionId; label: string; description: string }[]
}
const modules: ModuleItem[] = [
  {
    id: 'models', number: '01', title: '大模型中心', english: 'LLM MODEL CENTER',
    description: '统一接入和管理 API 模型与本地部署模型，为营养食谱问答与食谱 RAG 生成提供支撑。',
    focus: ['API 模型', '本地部署模型', '配置管理'],
    sections: [
      { id: 'modelcenter', label: '模型管理', description: '添加、编辑与删除大语言模型配置' },
    ],
  },
  {
    id: 'data', number: '02', title: '数据管理与知识图谱', english: 'DATA & KNOWLEDGE GRAPH',
    description: '接入营养知识图谱、食材营养表与中文菜谱数据，完成数据管理、格式校验、统计分析与知识图谱可视化关联分析。',
    focus: ['用户营养知识管理', '统计分析', '知识图谱关联分析'],
    sections: [
      { id: 'kg', label: '用户营养知识管理', description: '上传格式检查、四元组数据集管理与统计查询' },
      { id: 'data', label: '营养数据管理', description: '导入营养表、食谱组成与查验 USDA 营养源目录' },
      { id: 'kgviz', label: '知识图谱可视化', description: '探索营养知识图谱的 1–2 跳实体关联分析' },
    ],
  },
  {
    id: 'task', number: '03', title: '营养食材关联分析', english: 'NUTRITION RELATION ANALYSIS',
    description: '围绕营养食材关联开展食谱链接预测与基于 KG/RAG 的个性化食谱预测生成。',
    focus: ['食谱链接预测', '食谱预测', 'RAG 食谱生成'],
    sections: [
      { id: 'linktasks', label: '食谱链接预测', description: '发现食材与食谱间潜在搭配关联' },
      { id: 'recipepred', label: '食谱预测', description: '个性化营养 QA 解析、KG 子图检索与 Refining/RAG 生成' },
    ],
  },
  {
    id: 'diy', number: '04', title: '营养食谱 DIY', english: 'DIY NUTRITION RECIPE',
    description: '输入自拟食谱与克数，评估营养目标适配度与中文菜谱真实搭配支持度。',
    focus: ['输入食谱', '查看搭配依据', '效果对比'],
    sections: [
      { id: 'diy', label: 'DIY 食谱评分', description: '查看搭配证据和营养适配两类得分' },
      { id: 'evaluation', label: '食谱效果对比', description: '比较调整前后的营养结果' },
    ],
  },
  {
    id: 'qa', number: '05', title: '营养食谱问答', english: 'NUTRITION QUESTION ANSWERING',
    description: '选用大模型中心配置的模型（默认 DeepSeek），围绕食材搭配与食谱营养开展可追溯问答。',
    focus: ['发起对话', '默认 DeepSeek', '查看依据'],
    sections: [
      { id: 'chat', label: '营养食谱问答', description: '选择模型并管理对话' },
    ],
  },
]
const user = ref<User | null>(null)
const loading = ref(true)
const error = ref('')
const summary = ref<Summary | null>(null)
const nutritionOptions = ref<NutritionDatasetOption[]>([])
const nutritionDataset = ref<'current' | 'demo'>('demo')
const nutritionSections = new Set<SectionId>(['recipepred', 'diy', 'evaluation'])
const ingredients = ref<IngredientRow[]>([])
const activeModule = ref<ModuleId>('models')
const activeSection = ref<SectionId>('modelcenter')
const current = computed(() => modules.find(item => item.id === activeModule.value)!)

async function changeNutritionDataset(event: Event): Promise<void> {
  const value = (event.target as HTMLSelectElement).value
  if (value !== 'current' && value !== 'demo') return
  nutritionDataset.value = value
  error.value = ''
  try { await loadWorkspace() }
  catch (cause) { error.value = cause instanceof Error ? cause.message : '营养数据集切换失败' }
}
async function refreshAfterImport(): Promise<void> {
  nutritionOptions.value = await api.nutritionDatasets()
  nutritionDataset.value = nutritionOptions.value.some(item => item.id === 'current') ? 'current' : 'demo'
  await loadWorkspace()
}
function retry(): void { window.location.reload() }
async function signedIn(account: User): Promise<void> {
  user.value = account
  error.value = ''
  try {
    nutritionOptions.value = await api.nutritionDatasets()
    nutritionDataset.value = nutritionOptions.value.some(item => item.id === 'current') ? 'current' : 'demo'
    await loadWorkspace()
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '页面加载失败' }
}
async function signOut(): Promise<void> {
  try {
    await api.logout()
    user.value = null
    summary.value = null
    nutritionOptions.value = []
    error.value = ''
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '退出失败' }
}
function activate(id: ModuleId): void {
  activeModule.value = id
  activeSection.value = modules.find(item => item.id === id)!.sections[0]!.id
  window.scrollTo({ top: 0, behavior: 'smooth' })
}
function selectSection(id: SectionId): void { activeSection.value = id }
function openGraph(): void {
  activeModule.value = 'data'
  activeSection.value = 'kgviz'
  window.scrollTo({ top: 0, behavior: 'smooth' })
}
async function loadWorkspace(): Promise<void> {
  const [newSummary, newIngredients] = await Promise.all([api.summary(nutritionDataset.value), api.ingredients(nutritionDataset.value)])
  summary.value = newSummary
  ingredients.value = newIngredients
}
onMounted(async () => {
  try {
    const account = await api.me()
    if (account.username === 'guest') await api.logout()
    else await signedIn(account)
  } catch { user.value = null }
  finally { loading.value = false }
})
</script>

<template>
  <v-app>
    <div v-if="loading" class="loading-page">正在打开营养食谱研究门户…</div>
    <LoginPage v-else-if="!user" @authenticated="signedIn" />
    <div v-else-if="!summary" class="loading-page">页面暂时无法打开。{{ error }} <button @click="retry">重试</button></div>
    <div v-else class="portal-layout" :data-module="activeModule">
      <header class="portal-header">
        <div class="portal-width portal-header-inner">
          <button class="portal-brand" @click="activate('models')" aria-label="返回大模型中心"><span class="portal-brand-mark">✦</span><span><strong>NutriGraph</strong><small>营养食谱研究平台</small></span></button>
          <nav class="portal-nav" aria-label="主要功能">
            <v-btn v-for="item in modules" :key="item.id" variant="text" :class="{active:activeModule===item.id}" @click="activate(item.id)">{{ item.title }}</v-btn>
          </nav>
          <div class="portal-account"><span class="portal-account-avatar">{{ user.username.slice(0, 1).toUpperCase() }}</span><span class="portal-account-name" :title="user.username">{{ user.username }}</span><button class="portal-signout" type="button" @click="signOut">退出</button></div>
        </div>
      </header>

      <main class="portal-main">
        <div class="portal-width portal-body" :class="{'portal-body-chat':activeModule==='qa'}">
          <div v-if="error" class="global-error">{{ error }}</div>
          <nav v-if="current.sections.length > 1" class="portal-section-nav" aria-label="本模块功能">
            <button v-for="item in current.sections" :key="item.id" class="portal-subtab" :class="{active:activeSection===item.id}" @click="selectSection(item.id)">{{ item.label }}</button>
          </nav>
          <div v-if="nutritionSections.has(activeSection)" class="dataset-context portal-dataset-context">
            <label>营养计算数据集<select :value="nutritionDataset" @change="changeNutritionDataset"><option v-for="item in nutritionOptions" :key="item.id" :value="item.id">{{ item.name }}{{ item.is_demo ? ' · 默认' : '' }}</option></select></label>
            <label v-if="activeSection==='diy'">食谱证据数据集<select value="foodcom"><option value="foodcom">中文菜谱数据 · 默认</option></select></label>
            <p>{{ activeSection==='diy' ? '营养值与真实食谱搭配证据分别读取。' : '本模块按所选营养数据集与用户营养知识图谱进行解析、子图匹配与克重验算。' }}</p>
          </div>
          <div id="module-content" class="portal-content" :key="activeSection + '-' + nutritionDataset">
            <ModelCenterPanel v-if="activeSection==='modelcenter'" @open-qa="activate('qa')" />
            <KgDataPanel v-else-if="activeSection==='kg'" @open-graph="openGraph" />
            <DataPanel v-else-if="activeSection==='data'" :summary="summary" @changed="refreshAfterImport" />
            <KgExplorePanel v-else-if="activeSection==='kgviz'" @open-upload="activate('data')" />
            <EvaluationDemoPanel v-else-if="activeSection==='evaluation'" />
            <LinkPredictionPanel v-else-if="activeSection==='linktasks'" @open-upload="activate('data')" @open-graph="openGraph" />
            <RecipePredictionPanel v-else-if="activeSection==='recipepred'" :nutrition-dataset="nutritionDataset" :summary="summary" :ingredients="ingredients" />
            <ChatPanel v-else-if="activeSection==='chat'" @open-models="activate('models')" />
            <DiyPanel :nutrition-dataset="nutritionDataset" v-else-if="activeSection==='diy'" :summary="summary" :ingredients="ingredients" />
          </div>
        </div>
      </main>
    </div>
  </v-app>
</template>
