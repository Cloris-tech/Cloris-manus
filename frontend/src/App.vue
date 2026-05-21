<script setup>
import { computed, nextTick, ref } from 'vue'

// ── Left sidebar: dynamic subtasks from Planner ──
const currentSubtasks = ref([])
const planThought = ref('')

const messages = ref([
  {
    id: 'm0',
    role: 'assistant',
    content:
      '你好，我是由 DeepSeek 驱动的 AI 助手。发送消息后，Planner 会拆分任务，Executor 会逐步执行，左侧会实时显示进度。',
    reasoning: null,
    reasoningOpen: false,
    time: '刚刚',
  },
])

const outputFiles = ref([
  {
    id: 'f1',
    name: '分析报告.md',
    content:
      '# 竞品分析摘要\n\n## 结论\n- 市场整体向 AI 编排与异步任务演进\n\n## 建议\n1. 强化任务列表与会话并排的信息架构\n2. 产出物支持侧滑预览以降低上下文切换成本\n',
  },
  {
    id: 'f2',
    name: '数据表.csv',
    content: '维度,竞品A,竞品B\n任务异步,✓,✓\n侧栏产出,✓,部分\n',
  },
])

const input = ref('')
const drawerOpen = ref(false)
const activeFile = ref(null)
const chatRef = ref(null)

const drawerVisible = computed(() => drawerOpen.value && activeFile.value)
const sending = ref(false)
const phase = ref('')

const API_MESSAGE = '/api/message'

function scrollChatToBottom() {
  nextTick(() => {
    const el = chatRef.value
    if (el) el.scrollTop = el.scrollHeight
  })
}

function nowTime() {
  const d = new Date()
  return `${d.getHours().toString().padStart(2, '0')}:${d.getMinutes().toString().padStart(2, '0')}`
}

async function send() {
  const text = input.value.trim()
  if (!text || sending.value) return
  const time = nowTime()

  messages.value.push({ id: `m-${Date.now()}`, role: 'user', content: text, time })
  input.value = ''
  scrollChatToBottom()

  sending.value = true
  phase.value = 'planning'
  currentSubtasks.value = []
  planThought.value = ''

  try {
    const res = await fetch(API_MESSAGE, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text }),
    })

    if (!res.ok) {
      const errText = await res.text()
      throw new Error(errText || `HTTP ${res.status}`)
    }

    const reader = res.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''

    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const parts = buffer.split('\n\n')
      buffer = parts.pop() ?? ''

      for (const part of parts) {
        const line = part.trim()
        if (!line.startsWith('data: ')) continue
        let data
        try {
          data = JSON.parse(line.slice(6))
        } catch {
          continue
        }
        handleSSE(data, time)
      }
    }

    if (buffer.trim().startsWith('data: ')) {
      try {
        handleSSE(JSON.parse(buffer.trim().slice(6)), time)
      } catch { /* ignore */ }
    }
  } catch (e) {
    const err = e instanceof Error ? e.message : String(e)
    messages.value.push({
      id: `m-${Date.now()}-err`,
      role: 'assistant',
      content: `请求失败：${err}`,
      reasoning: null,
      reasoningOpen: false,
      time,
    })
  } finally {
    sending.value = false
    phase.value = ''
    scrollChatToBottom()
  }
}

function handleSSE(data, time) {
  const p = data.phase
  if (p === 'planning') {
    phase.value = 'planning'
  } else if (p === 'plan_ready') {
    phase.value = 'executing'
    planThought.value = data.thought || ''
    currentSubtasks.value = (data.subtasks || []).map((s) => ({
      id: s.id,
      description: s.description,
      status: 'pending',
    }))
    scrollChatToBottom()
  } else if (p === 'subtask_start') {
    const st = currentSubtasks.value.find((s) => s.id === data.subtask_id)
    if (st) st.status = 'running'
  } else if (p === 'subtask_done') {
    const st = currentSubtasks.value.find((s) => s.id === data.subtask_id)
    if (st) st.status = 'done'
  } else if (p === 'synthesizing') {
    phase.value = 'synthesizing'
  } else if (p === 'verifying') {
    phase.value = 'verifying'
  } else if (p === 'done') {
    messages.value.push({
      id: `m-${Date.now()}-a`,
      role: 'assistant',
      content: data.content ?? '',
      reasoning: data.reasoning_content ?? null,
      reasoningOpen: false,
      time,
    })
    scrollChatToBottom()
  } else if (p === 'error') {
    messages.value.push({
      id: `m-${Date.now()}-err`,
      role: 'assistant',
      content: `后端错误：${data.message || '未知'}`,
      reasoning: null,
      reasoningOpen: false,
      time,
    })
    scrollChatToBottom()
  }
}

function openFile(file) {
  activeFile.value = file
  drawerOpen.value = true
}

function closeDrawer() {
  drawerOpen.value = false
  setTimeout(() => {
    if (!drawerOpen.value) activeFile.value = null
  }, 280)
}

function subtaskIcon(status) {
  if (status === 'done') return '✓'
  if (status === 'running') return '▸'
  return '○'
}

function phaseLabel() {
  if (phase.value === 'planning') return '规划中'
  if (phase.value === 'executing') return '执行中'
  if (phase.value === 'synthesizing') return '生成回复中'
  if (phase.value === 'verifying') return '校验优化中'
  return ''
}

function onKeyDown(e) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    send()
  }
}
</script>

<template>
  <div class="shell">
    <aside class="sidebar">
      <div class="brand">
        <span class="logo" aria-hidden="true">M</span>
        <div class="brand-text">
          <div class="brand-name">Manus</div>
          <div class="brand-sub">任务与对话</div>
        </div>
      </div>

      <nav class="task-section">
        <div class="section-label">当前任务</div>

        <div v-if="sending && phase === 'planning'" class="sidebar-status">
          <span class="loading-text">规划中<span class="dots"></span></span>
        </div>

        <div v-if="planThought && currentSubtasks.length" class="plan-thought">
          {{ planThought }}
        </div>

        <ul v-if="currentSubtasks.length" class="task-list">
          <li v-for="st in currentSubtasks" :key="st.id" class="subtask-row" :data-status="st.status">
            <span class="subtask-icon" :data-status="st.status">{{ subtaskIcon(st.status) }}</span>
            <span class="subtask-text">{{ st.description }}</span>
          </li>
        </ul>

        <div v-if="!sending && !currentSubtasks.length" class="sidebar-empty">
          发送消息后，子任务会在这里显示
        </div>

        <div v-if="sending && (phase === 'synthesizing' || phase === 'verifying')" class="sidebar-status synthesizing">
          <span class="loading-text">{{ phase === 'verifying' ? '校验优化中' : '生成回复中' }}<span class="dots"></span></span>
        </div>
      </nav>
    </aside>

    <main class="chat-column">
      <header class="chat-header">
        <div>
          <h1 class="chat-title">会话</h1>
          <p class="chat-hint">Planner → Executor → Synthesizer 流水线</p>
        </div>
        <div class="outputs">
          <span class="outputs-label">产出文件</span>
          <div class="file-chips">
            <button
              v-for="f in outputFiles"
              :key="f.id"
              type="button"
              class="file-chip"
              :class="{ active: activeFile?.id === f.id && drawerOpen }"
              @click="openFile(f)"
            >
              {{ f.name }}
            </button>
          </div>
        </div>
      </header>

      <div ref="chatRef" class="chat-scroll" role="log" aria-live="polite">
        <div class="messages">
          <div
            v-for="m in messages"
            :key="m.id"
            class="msg-row"
            :class="m.role"
          >
            <div class="bubble">
              <details
                v-if="m.reasoning && m.role === 'assistant'"
                class="reasoning"
                :open="m.reasoningOpen"
                @toggle="m.reasoningOpen = $event.target.open"
              >
                <summary class="reasoning-toggle">DeepSeek 思考过程</summary>
                <pre class="reasoning-text">{{ m.reasoning }}</pre>
              </details>
              <p class="bubble-text">{{ m.content }}</p>
              <time v-if="m.time" class="bubble-time">{{ m.time }}</time>
            </div>
          </div>

          <div v-if="sending" class="msg-row assistant">
            <div class="bubble">
              <p class="bubble-text loading-text">{{ phaseLabel() }}<span class="dots"></span></p>
            </div>
          </div>
        </div>
      </div>

      <footer class="composer">
        <div class="composer-inner">
          <textarea
            v-model="input"
            class="input"
            rows="1"
            placeholder="输入消息，Enter 发送，Shift+Enter 换行"
            @keydown="onKeyDown"
          />
          <button type="button" class="send" :disabled="sending || !input.trim()" @click="send">
            {{ sending ? '处理中…' : '发送' }}
          </button>
        </div>
      </footer>
    </main>

    <Transition name="fade">
      <button
        v-if="drawerVisible"
        type="button"
        class="drawer-backdrop"
        aria-label="关闭预览"
        @click="closeDrawer"
      />
    </Transition>

    <Transition name="slide">
      <aside
        v-if="drawerVisible && activeFile"
        class="drawer"
        role="dialog"
        aria-modal="true"
        aria-labelledby="drawer-title"
      >
        <div class="drawer-head">
          <h2 id="drawer-title" class="drawer-title">{{ activeFile.name }}</h2>
          <button type="button" class="drawer-close" @click="closeDrawer">✕</button>
        </div>
        <div class="drawer-body">
          <pre class="file-preview">{{ activeFile.content }}</pre>
        </div>
      </aside>
    </Transition>
  </div>
</template>

<style scoped>
.shell {
  display: grid;
  grid-template-columns: 280px 1fr;
  min-height: 100svh;
  background: var(--surface);
  color: var(--text);
}

/* ── Sidebar ── */
.sidebar {
  border-right: 1px solid var(--border);
  background: var(--surface-2);
  display: flex;
  flex-direction: column;
  padding: 1rem 0.75rem;
  gap: 1.25rem;
  overflow-y: auto;
}

.brand {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  padding: 0 0.5rem;
}

.logo {
  width: 38px;
  height: 38px;
  border-radius: 10px;
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  color: #fff;
  font-weight: 700;
  font-size: 1rem;
  display: flex;
  align-items: center;
  justify-content: center;
}

.brand-name {
  font-weight: 600;
  color: var(--text-strong);
  font-size: 1rem;
}

.brand-sub {
  font-size: 0.75rem;
  color: var(--text);
  opacity: 0.85;
}

.section-label {
  font-size: 0.6875rem;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--text);
  margin-bottom: 0.5rem;
  padding-left: 0.5rem;
}

.sidebar-status {
  padding: 0.5rem;
  font-size: 0.8125rem;
}

.sidebar-status.synthesizing {
  margin-top: 0.5rem;
  padding-top: 0.75rem;
  border-top: 1px solid var(--border);
}

.sidebar-empty {
  padding: 0.5rem;
  font-size: 0.8125rem;
  color: var(--text);
  opacity: 0.6;
}

.plan-thought {
  font-size: 0.8125rem;
  color: var(--text);
  padding: 0.4rem 0.5rem;
  background: var(--accent-muted);
  border-radius: 8px;
  margin-bottom: 0.35rem;
  line-height: 1.4;
}

.task-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.subtask-row {
  display: flex;
  align-items: flex-start;
  gap: 0.5rem;
  padding: 0.5rem;
  border-radius: 8px;
  transition: background 0.2s;
}

.subtask-row[data-status='running'] {
  background: var(--accent-muted);
}

.subtask-row[data-status='done'] {
  opacity: 0.7;
}

.subtask-icon {
  flex-shrink: 0;
  width: 20px;
  height: 20px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 0.75rem;
  border-radius: 50%;
  border: 1.5px solid var(--border);
  color: var(--text);
  margin-top: 1px;
}

.subtask-icon[data-status='running'] {
  border-color: var(--accent);
  color: var(--accent);
  animation: pulse 1s infinite;
}

.subtask-icon[data-status='done'] {
  border-color: #16a34a;
  background: #16a34a;
  color: #fff;
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.4; }
}

.subtask-text {
  font-size: 0.8125rem;
  color: var(--text-strong);
  line-height: 1.4;
}

/* ── Chat Column ── */
.chat-column {
  display: flex;
  flex-direction: column;
  min-height: 100svh;
  min-width: 0;
}

.chat-header {
  padding: 1rem 1.25rem 0.75rem;
  border-bottom: 1px solid var(--border);
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 1rem;
}

.chat-title {
  margin: 0;
  font-size: 1.125rem;
  font-weight: 600;
  color: var(--text-strong);
}

.chat-hint {
  margin: 0.25rem 0 0;
  font-size: 0.8125rem;
  color: var(--text);
}

.outputs {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 0.35rem;
}

.outputs-label {
  font-size: 0.6875rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--text);
}

.file-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 0.35rem;
  justify-content: flex-end;
}

.file-chip {
  font: inherit;
  font-size: 0.8125rem;
  padding: 0.35rem 0.65rem;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--surface-2);
  color: var(--text-strong);
  cursor: pointer;
  transition: border-color 0.15s, background 0.15s;
}

.file-chip:hover { border-color: var(--accent); }
.file-chip.active { border-color: var(--accent); background: var(--accent-muted); }

.chat-scroll {
  flex: 1;
  overflow-y: auto;
  padding: 1rem 1.25rem;
  background: var(--surface);
}

.messages {
  max-width: 720px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 0.85rem;
  padding-bottom: 0.5rem;
}

.msg-row { display: flex; width: 100%; }
.msg-row.assistant { justify-content: flex-start; }
.msg-row.user { justify-content: flex-end; }

.bubble {
  max-width: min(85%, 520px);
  padding: 0.75rem 1rem;
  border-radius: 14px;
  box-shadow: var(--shadow);
}

.msg-row.assistant .bubble {
  background: var(--assistant-bubble);
  color: var(--text-strong);
  border-bottom-left-radius: 4px;
}

.msg-row.user .bubble {
  background: var(--user-bubble);
  color: #fff;
  border-bottom-right-radius: 4px;
}

/* ── Reasoning ── */
.reasoning {
  margin-bottom: 0.65rem;
  border: 1px solid var(--border);
  border-radius: 8px;
  overflow: hidden;
}

.reasoning-toggle {
  cursor: pointer;
  padding: 0.4rem 0.65rem;
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--accent);
  background: var(--accent-muted);
  user-select: none;
  list-style: none;
  display: flex;
  align-items: center;
  gap: 0.35rem;
}

.reasoning-toggle::before {
  content: '▶';
  font-size: 0.55rem;
  transition: transform 0.15s;
}

details[open] > .reasoning-toggle::before { transform: rotate(90deg); }
.reasoning-toggle::-webkit-details-marker { display: none; }

.reasoning-text {
  margin: 0;
  padding: 0.55rem 0.65rem;
  font-family: ui-monospace, Consolas, monospace;
  font-size: 0.75rem;
  line-height: 1.5;
  white-space: pre-wrap;
  word-break: break-word;
  color: var(--text);
  background: var(--surface-2);
  max-height: 280px;
  overflow-y: auto;
}

.bubble-text {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 0.9375rem;
  line-height: 1.5;
}

.bubble-time {
  display: block;
  margin-top: 0.5rem;
  font-size: 0.6875rem;
  opacity: 0.75;
}

.msg-row.user .bubble-time { color: rgba(255, 255, 255, 0.9); }

/* ── Loading dots ── */
.loading-text {
  color: var(--accent);
  font-weight: 600;
  font-size: 0.875rem;
}

.dots::after {
  content: '';
  animation: ellipsis 1.5s infinite;
}

@keyframes ellipsis {
  0% { content: ''; }
  25% { content: '.'; }
  50% { content: '..'; }
  75% { content: '...'; }
  100% { content: ''; }
}

/* ── Composer ── */
.composer {
  border-top: 1px solid var(--border);
  padding: 0.85rem 1.25rem 1.1rem;
  background: var(--surface-2);
}

.composer-inner {
  max-width: 720px;
  margin: 0 auto;
  display: flex;
  align-items: flex-end;
  gap: 0.65rem;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 0.5rem 0.6rem 0.5rem 0.85rem;
  box-shadow: var(--shadow);
}

.input {
  flex: 1;
  border: none;
  background: transparent;
  color: var(--text-strong);
  font: inherit;
  font-size: 0.9375rem;
  resize: none;
  min-height: 44px;
  max-height: 160px;
  line-height: 1.45;
  padding: 0.5rem 0;
}

.input:focus { outline: none; }

.send {
  flex-shrink: 0;
  border: none;
  border-radius: 10px;
  padding: 0.5rem 1.1rem;
  font: inherit;
  font-weight: 600;
  font-size: 0.875rem;
  background: var(--accent);
  color: #fff;
  cursor: pointer;
  transition: background 0.15s;
}

.send:hover:not(:disabled) { background: var(--accent-hover); }
.send:disabled { opacity: 0.45; cursor: not-allowed; }

/* ── Drawer ── */
.drawer-backdrop {
  position: fixed;
  inset: 0;
  z-index: 40;
  background: rgba(15, 23, 42, 0.35);
  border: none;
  cursor: pointer;
  padding: 0;
}

.drawer {
  position: fixed;
  top: 0;
  right: 0;
  z-index: 50;
  width: var(--panel-width);
  height: 100svh;
  background: var(--surface);
  border-left: 1px solid var(--border);
  box-shadow: -8px 0 32px rgba(15, 23, 42, 0.12);
  display: flex;
  flex-direction: column;
}

.drawer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 1rem 1rem 0.75rem 1.15rem;
  border-bottom: 1px solid var(--border);
  flex-shrink: 0;
}

.drawer-title {
  margin: 0;
  font-size: 0.9375rem;
  font-weight: 600;
  color: var(--text-strong);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.drawer-close {
  flex-shrink: 0;
  width: 36px;
  height: 36px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: var(--surface-2);
  color: var(--text-strong);
  cursor: pointer;
  font-size: 1rem;
  line-height: 1;
}

.drawer-close:hover { background: var(--surface-3); }

.drawer-body {
  flex: 1;
  overflow: auto;
  padding: 1rem 1.15rem;
}

.file-preview {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: ui-monospace, Consolas, monospace;
  font-size: 0.8125rem;
  line-height: 1.55;
  color: var(--text-strong);
}

/* ── Transitions ── */
.fade-enter-active, .fade-leave-active { transition: opacity 0.25s ease; }
.fade-enter-from, .fade-leave-to { opacity: 0; }

.slide-enter-active, .slide-leave-active { transition: transform 0.28s cubic-bezier(0.32, 0.72, 0, 1); }
.slide-enter-from, .slide-leave-to { transform: translateX(100%); }

@media (max-width: 900px) {
  .shell { grid-template-columns: 1fr; }
  .sidebar { display: none; }
  .outputs { align-items: flex-start; width: 100%; }
  .file-chips { justify-content: flex-start; }
}
</style>
