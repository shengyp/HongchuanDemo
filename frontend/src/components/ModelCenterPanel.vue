<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api } from '../api'
import type { ModelCenterItem, ModelCenterResponse } from '../types'

const emit = defineEmits<{ (event: 'open-qa'): void }>()

const data = ref<ModelCenterResponse | null>(null)
const loading = ref(true)
const error = ref('')
const notice = ref('')
const busy = ref(false)

const dialogOpen = ref(false)
const dialogMode = ref<'create' | 'edit'>('create')
const editingId = ref<number | null>(null)
const formError = ref('')
const deleteTarget = ref<ModelCenterItem | null>(null)
const search = ref('')

const form = reactive({
  name: '',
  model_type: '' as '' | 'api' | 'local',
  description: '',
  api_key: '',
  base_url: '',
  provider: '',
  status: 'available' as 'available' | 'disabled',
  has_existing_key: false,
  existing_key_masked: '',
})

const filteredApi = computed(() => {
  const kw = search.value.trim().toLowerCase()
  const list = data.value?.api_models ?? []
  return kw ? list.filter(m => m.name.toLowerCase().includes(kw) || m.provider.toLowerCase().includes(kw) || m.description.toLowerCase().includes(kw)) : list
})

const filteredLocal = computed(() => {
  const kw = search.value.trim().toLowerCase()
  const list = data.value?.local_models ?? []
  return kw ? list.filter(m => m.name.toLowerCase().includes(kw) || m.provider.toLowerCase().includes(kw) || m.description.toLowerCase().includes(kw)) : list
})

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    data.value = await api.modelCenter()
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '大模型中心加载失败'
  } finally {
    loading.value = false
  }
}

onMounted(load)

function openCreate(): void {
  dialogMode.value = 'create'
  editingId.value = null
  formError.value = ''
  form.name = ''
  form.model_type = ''
  form.description = ''
  form.api_key = ''
  form.base_url = ''
  form.provider = ''
  form.status = 'available'
  form.has_existing_key = false
  form.existing_key_masked = ''
  dialogOpen.value = true
}

function openEdit(item: ModelCenterItem): void {
  dialogMode.value = 'edit'
  editingId.value = item.id
  formError.value = ''
  form.name = item.name
  form.model_type = item.model_type
  form.description = item.description
  form.api_key = ''
  form.base_url = item.base_url
  form.provider = item.provider
  form.status = item.status
  form.has_existing_key = item.has_api_key
  form.existing_key_masked = item.api_key_masked
  dialogOpen.value = true
}

function onTypeChange(): void {
  if (dialogMode.value === 'create') {
    if (form.model_type === 'api') {
      if (!form.base_url || form.base_url.includes('11434')) form.base_url = 'https://api.openai.com/v1'
      if (!form.provider || form.provider.includes('本地')) form.provider = 'openai'
    } else if (form.model_type === 'local') {
      if (!form.base_url || form.base_url.startsWith('https://')) form.base_url = 'http://127.0.0.1:11434'
      if (!form.provider || form.provider === 'openai') form.provider = 'Ollama / 本地部署'
    }
  }
}

async function saveModel(): Promise<void> {
  formError.value = ''
  if (!form.name.trim()) { formError.value = '请输入模型名称'; return }
  if (form.model_type !== 'api' && form.model_type !== 'local') { formError.value = '请选择模型类型（API 模型或本地部署模型）'; return }
  busy.value = true
  try {
    if (dialogMode.value === 'create') {
      await api.createModel({
        name: form.name.trim(),
        model_type: form.model_type,
        description: form.description.trim(),
        api_key: form.api_key.trim(),
        base_url: form.base_url.trim(),
        provider: form.provider.trim(),
        status: form.status,
      })
      notice.value = `已添加模型「${form.name.trim()}」，可在营养食谱问答与食谱预测 RAG 生成中直接选用。`
    } else if (editingId.value != null) {
      await api.updateModel({
        id: editingId.value,
        name: form.name.trim(),
        model_type: form.model_type,
        description: form.description.trim(),
        api_key: form.api_key.trim(),
        keep_existing_key: form.api_key.trim() === '',
        base_url: form.base_url.trim(),
        provider: form.provider.trim(),
        status: form.status,
      })
      notice.value = `已保存模型「${form.name.trim()}」的配置。`
    }
    dialogOpen.value = false
    await load()
  } catch (cause) {
    formError.value = cause instanceof Error ? cause.message : '保存失败'
  } finally {
    busy.value = false
  }
}

async function confirmDelete(): Promise<void> {
  if (!deleteTarget.value || busy.value) return
  busy.value = true
  const removed = deleteTarget.value.name
  try {
    data.value = await api.deleteModel(deleteTarget.value.id)
    deleteTarget.value = null
    notice.value = `已删除模型「${removed}」。`
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '删除失败'
    deleteTarget.value = null
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="mc-page">
    <header class="mc-header">
      <div>
        <p class="mc-eyebrow">LLM MODEL CENTER</p>
        <h2>大模型中心</h2>
        <p>统一接入和管理本地部署模型与外部 API 模型，为营养食谱问答与 RAG 食谱生成提供模型服务支撑。</p>
      </div>
      <div class="mc-header-actions">
        <input v-model="search" class="mc-search" placeholder="筛选模型名称或提供商" aria-label="筛选模型">
        <button class="mc-secondary" type="button" @click="emit('open-qa')">前往营养食谱问答 ↗</button>
        <button class="mc-primary" type="button" @click="openCreate">＋ 添加模型</button>
      </div>
    </header>

    <div v-if="data" class="mc-stats">
      <article><span>模型总数</span><strong>{{ data.summary.total }}</strong><small>API 与本地模型统一管理</small></article>
      <article><span>API 模型</span><strong>{{ data.summary.api_count }}</strong><small>兼容 OpenAI 接口协议</small></article>
      <article><span>本地部署模型</span><strong>{{ data.summary.local_count }}</strong><small>Ollama / 本地推理节点</small></article>
      <article><span>当前可用</span><strong>{{ data.summary.available_count }}</strong><small>已同步至问答与食谱预测</small></article>
    </div>

    <p v-if="error" class="mc-alert mc-alert-error" role="alert">{{ error }}</p>
    <p v-if="notice" class="mc-alert mc-alert-ok" role="status">{{ notice }}</p>

    <div v-if="loading" class="mc-loading">正在加载大模型配置…</div>
    <template v-else-if="data">
      <section class="mc-group">
        <div class="mc-group-head mc-group-api">
          <div>
            <strong>API 模型</strong>
            <span class="mc-badge">{{ filteredApi.length }}</span>
          </div>
          <small>支持通过兼容 OpenAI 的 API 接口调用云端大模型</small>
        </div>
        <div class="mc-grid">
          <article v-for="item in filteredApi" :key="item.id" class="mc-card" :class="{ disabled: item.status !== 'available' }">
            <div class="mc-card-top">
              <div class="mc-card-title">
                <i class="mc-dot" :class="item.status"></i>
                <strong>{{ item.name }}</strong>
              </div>
              <div class="mc-card-ops">
                <button class="mc-icon-btn edit" type="button" title="编辑模型配置" @click="openEdit(item)">✎</button>
                <button class="mc-icon-btn del" type="button" title="删除模型" @click="deleteTarget = item">🗑</button>
              </div>
            </div>
            <p class="mc-card-desc">{{ item.description || '外部 API 接入模型' }}</p>
            <div class="mc-card-meta">
              <span>{{ item.provider || 'API' }}</span>
              <em :class="{ configured: item.has_api_key }">{{ item.has_api_key ? '已配 Key' : '未配 Key' }}</em>
              <em :class="{ off: item.status !== 'available' }">{{ item.status === 'available' ? '可用' : '停用' }}</em>
            </div>
          </article>
          <p v-if="!filteredApi.length" class="mc-empty">暂无匹配的 API 模型。</p>
        </div>
      </section>

      <section class="mc-group">
        <div class="mc-group-head mc-group-local">
          <div>
            <strong>本地部署模型</strong>
            <span class="mc-badge">{{ filteredLocal.length }}</span>
          </div>
          <small>面向本地私有化推理节点（Ollama / vLLM）与领域微调模型</small>
        </div>
        <div class="mc-grid">
          <article v-for="item in filteredLocal" :key="item.id" class="mc-card" :class="{ disabled: item.status !== 'available' }">
            <div class="mc-card-top">
              <div class="mc-card-title">
                <i class="mc-dot" :class="item.status"></i>
                <strong>{{ item.name }}</strong>
              </div>
              <div class="mc-card-ops">
                <button class="mc-icon-btn edit" type="button" title="编辑模型配置" @click="openEdit(item)">✎</button>
                <button class="mc-icon-btn del" type="button" title="删除模型" @click="deleteTarget = item">🗑</button>
              </div>
            </div>
            <p class="mc-card-desc">{{ item.description || '本地部署大语言模型' }}</p>
            <div class="mc-card-meta">
              <span>{{ item.provider || '本地部署' }}</span>
              <em :class="{ off: item.status !== 'available' }">{{ item.status === 'available' ? '可用' : '停用' }}</em>
            </div>
          </article>
          <p v-if="!filteredLocal.length" class="mc-empty">暂无匹配的本地部署模型。</p>
        </div>
      </section>
    </template>

    <!-- 添加/编辑模型弹窗 -->
    <div v-if="dialogOpen" class="mc-backdrop" @click.self="dialogOpen = false">
      <section class="mc-modal" role="dialog" aria-modal="true" aria-labelledby="mc-modal-title">
        <div class="mc-modal-head">
          <h3 id="mc-modal-title">{{ dialogMode === 'create' ? '添加模型' : '编辑模型' }}</h3>
          <button type="button" aria-label="关闭" @click="dialogOpen = false">×</button>
        </div>
        <div class="mc-modal-body">
          <div class="mc-row-2">
            <label>
              模型名称 <b>*</b>
              <input v-model="form.name" maxlength="100" placeholder="请输入模型名称，如 gpt-3.5-turbo">
            </label>
            <label>
              模型类型 <b>*</b>
              <select v-model="form.model_type" @change="onTypeChange">
                <option value="">请选择模型类型</option>
                <option value="api">API模型</option>
                <option value="local">本地部署模型</option>
              </select>
            </label>
          </div>
          <label>
            模型描述
            <textarea v-model="form.description" rows="2" maxlength="500" placeholder="请输入模型描述"></textarea>
          </label>
          <template v-if="form.model_type === 'api'">
            <div class="mc-row-2">
              <label>
                API Key
                <input v-model="form.api_key" type="password" autocomplete="off" :placeholder="form.has_existing_key ? '已保存（' + form.existing_key_masked + '），留空保持不变' : '请输入 API Key（如 sk-...）'">
              </label>
              <label>
                Base URL
                <input v-model="form.base_url" placeholder="例如 https://api.openai.com/v1">
              </label>
            </div>
            <label>
              API 提供商
              <input v-model="form.provider" placeholder="例如 openai / zhipu / deepseek / google">
            </label>
          </template>
          <template v-else-if="form.model_type === 'local'">
            <div class="mc-row-2">
              <label>
                本地服务地址（Base URL）
                <input v-model="form.base_url" placeholder="例如 http://127.0.0.1:11434">
              </label>
              <label>
                推理引擎 / 提供商
                <input v-model="form.provider" placeholder="例如 Ollama / vLLM / 本地部署">
              </label>
            </div>
          </template>
          <label>
            模型状态
            <select v-model="form.status">
              <option value="available">可用</option>
              <option value="disabled">停用</option>
            </select>
          </label>
          <p v-if="formError" class="mc-alert mc-alert-error" role="alert">{{ formError }}</p>
        </div>
        <div class="mc-modal-actions">
          <button class="mc-secondary" type="button" @click="dialogOpen = false">取消</button>
          <button class="mc-primary" type="button" :disabled="busy" @click="saveModel">{{ busy ? '保存中…' : '保存模型' }}</button>
        </div>
      </section>
    </div>

    <!-- 删除确认弹窗 -->
    <div v-if="deleteTarget" class="mc-backdrop" @click.self="deleteTarget = null">
      <section class="mc-modal mc-confirm" role="dialog" aria-modal="true">
        <div class="mc-modal-head">
          <h3>删除模型配置？</h3>
          <button type="button" aria-label="关闭" @click="deleteTarget = null">×</button>
        </div>
        <div class="mc-modal-body">
          <p>确认从大模型中心移除 <strong>{{ deleteTarget.name }}</strong>（{{ deleteTarget.model_type === 'api' ? 'API 模型' : '本地部署模型' }}）？删除后问答界面将不再展示该模型。</p>
        </div>
        <div class="mc-modal-actions">
          <button class="mc-secondary" type="button" @click="deleteTarget = null">取消</button>
          <button class="mc-danger" type="button" :disabled="busy" @click="confirmDelete">{{ busy ? '删除中…' : '确认删除' }}</button>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.mc-page{display:grid;gap:18px}
.mc-header{display:flex;justify-content:space-between;align-items:flex-end;gap:18px;flex-wrap:wrap}
.mc-eyebrow{margin:0;font-size:11px;font-weight:800;letter-spacing:.16em;color:#1688c0}
.mc-header h2{margin:6px 0 6px;font-size:26px;color:#163b53}
.mc-header p{margin:0;color:#688091;font-size:14px}
.mc-header-actions{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.mc-search{min-width:210px;padding:9px 12px;border:1px solid #cde0ec;border-radius:10px;background:#fff;color:#173b52;font-size:13px;outline:none}
.mc-search:focus{border-color:#1688c0;box-shadow:0 0 0 3px #1688c01a}
.mc-primary{border:0;border-radius:10px;background:#1688c0;color:#fff;padding:10px 18px;font-weight:700;font-size:13px;cursor:pointer}
.mc-primary:hover{background:#0d75a8}
.mc-primary:disabled{opacity:.55;cursor:not-allowed}
.mc-secondary{border:1px solid #c9dfed;border-radius:10px;background:#fff;color:#166c99;padding:9px 15px;font-weight:700;font-size:13px;cursor:pointer}
.mc-secondary:hover{background:#eef7fc}
.mc-danger{border:0;border-radius:10px;background:#c63e3e;color:#fff;padding:9px 16px;font-weight:700;font-size:13px;cursor:pointer}
.mc-stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}
.mc-stats article{background:#fff;border:1px solid #dde9f1;border-radius:14px;padding:16px 18px;display:grid;gap:4px}
.mc-stats span{font-size:12px;font-weight:700;color:#5a778a}
.mc-stats strong{font-size:28px;color:#163b53;line-height:1.15}
.mc-stats small{font-size:12px;color:#7a92a2}
.mc-alert{margin:0;padding:11px 14px;border-radius:10px;font-size:13px}
.mc-alert-error{background:#fdeeee;color:#a53030;border:1px solid #f4c7c7}
.mc-alert-ok{background:#e7f4fb;color:#126d9b;border:1px solid #bce0f3}
.mc-loading{padding:36px;text-align:center;color:#6c8494;background:#fff;border:1px solid #dde9f1;border-radius:14px}
.mc-group{background:#fff;border:1px solid #dde9f1;border-radius:16px;overflow:hidden;box-shadow:0 8px 24px #1844610a}
.mc-group-head{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:14px 20px;color:#fff;flex-wrap:wrap}
.mc-group-api{background:linear-gradient(90deg,#1688c0,#25a0d8)}
.mc-group-local{background:linear-gradient(90deg,#1e5f87,#2d7aa6)}
.mc-group-head strong{font-size:15px}
.mc-group-head small{font-size:12px;opacity:.92}
.mc-badge{display:inline-flex;align-items:center;justify-content:center;min-width:24px;height:22px;padding:0 8px;margin-left:8px;border-radius:999px;background:#ffffff30;font-size:12px;font-weight:800}
.mc-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px;padding:18px}
.mc-card{border:1px solid #e1ecf3;border-radius:12px;padding:13px 14px;background:#fafdff;display:grid;gap:8px;transition:border-color .15s,box-shadow .15s}
.mc-card:hover{border-color:#98cde8;box-shadow:0 6px 18px #1688c014}
.mc-card.disabled{opacity:.6;background:#f4f7f9}
.mc-card-top{display:flex;justify-content:space-between;align-items:flex-start;gap:8px}
.mc-card-title{display:flex;align-items:center;gap:7px;min-width:0}
.mc-card-title strong{font-size:14px;color:#163b53;word-break:break-word}
.mc-dot{width:8px;height:8px;border-radius:50%;flex:none;background:#1688c0}
.mc-dot.disabled{background:#9aa8b3}
.mc-card-ops{display:flex;gap:5px;flex:none}
.mc-icon-btn{width:26px;height:26px;border-radius:7px;border:1px solid transparent;display:grid;place-items:center;font-size:12px;cursor:pointer}
.mc-icon-btn.edit{background:#e7f3fb;color:#1688c0;border-color:#c9e3f5}
.mc-icon-btn.edit:hover{background:#d4eaf8}
.mc-icon-btn.del{background:#fcecec;color:#c24040;border-color:#f5d0d0}
.mc-icon-btn.del:hover{background:#f8d9d9}
.mc-card-desc{margin:0;font-size:12px;color:#688091;line-height:1.5;min-height:36px}
.mc-card-meta{display:flex;align-items:center;gap:6px;flex-wrap:wrap;font-size:11px}
.mc-card-meta span{padding:2px 8px;border-radius:999px;background:#e8f4fb;color:#166c99;font-weight:700}
.mc-card-meta em{font-style:normal;padding:2px 8px;border-radius:999px;background:#edf2f6;color:#5a707c;font-weight:600}
.mc-card-meta em.configured{background:#e1f3fb;color:#137aad}
.mc-card-meta em.off{background:#f1ecec;color:#8c5a5a}
.mc-empty{grid-column:1/-1;margin:8px 0;text-align:center;color:#7a909e;font-size:13px}
.mc-backdrop{position:fixed;inset:0;z-index:1000;background:#10253366;display:grid;place-items:center;padding:20px}
.mc-modal{width:min(620px,100%);background:#fff;border-radius:16px;box-shadow:0 24px 60px #0d253638;overflow:hidden}
.mc-confirm{width:min(440px,100%)}
.mc-modal-head{display:flex;justify-content:space-between;align-items:center;padding:16px 22px;border-bottom:1px solid #e4eef4}
.mc-modal-head h3{margin:0;font-size:18px;color:#163b53}
.mc-modal-head button{border:0;background:transparent;font-size:24px;color:#6c8291;cursor:pointer;line-height:1}
.mc-modal-body{padding:20px 22px;display:grid;gap:14px}
.mc-modal-body label{display:grid;gap:6px;font-size:13px;font-weight:700;color:#295066}
.mc-modal-body label b{color:#c73b3b}
.mc-modal-body input,.mc-modal-body select,.mc-modal-body textarea{width:100%;padding:9px 12px;border:1px solid #cde0ec;border-radius:9px;font-size:13px;color:#173b52;background:#fff;font-weight:400;outline:none}
.mc-modal-body input:focus,.mc-modal-body select:focus,.mc-modal-body textarea:focus{border-color:#1688c0;box-shadow:0 0 0 3px #1688c01a}
.mc-row-2{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.mc-modal-actions{display:flex;justify-content:flex-end;gap:10px;padding:14px 22px;border-top:1px solid #e4eef4;background:#f7fafc}
@media(max-width:780px){.mc-stats{grid-template-columns:repeat(2,1fr)}.mc-row-2{grid-template-columns:1fr}}
</style>
