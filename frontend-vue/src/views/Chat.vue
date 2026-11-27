<template>
  <div class="app">
    <!-- 左侧栏 -->
    <aside class="sidebar">
      <!-- 左上角：AI 输出语言切换 -->
      <button class="lang-toggle" :class="{ en: outputLang === 'en' }" @click="toggleLang"
        :title="outputLang === 'zh' ? '点击切换成英文输出' : '点击切换回中文输出'">
        <span class="lang-ico">🌐</span>
        <span class="lang-text">{{ outputLang === 'zh' ? '中文输出' : 'English Output' }}</span>
        <span class="lang-arrow">⇄</span>
      </button>

      <div class="brand">
        <h1>🦈 斯卡蒂陪你做题</h1>
        <span class="ollama-dot" :class="{ ok: ollamaOk }"></span>
        <span class="ollama-text">{{ ollamaOk ? '模型在线' : '模型离线' }}</span>
      </div>

      <!-- 会话信息 -->
      <div v-if="sessionId" class="session-info">
        <span>会话 #{{ sessionId.slice(0, 6) }}</span>
        <span class="round-badge">第 {{ messages.filter(m => m.role === 'assistant').length }} 轮</span>
        <button class="btn-back" title="返回 / 开始新会话" @click="resetAll">↩️ 返回</button>
      </div>

      <!-- 题目录入 -->
      <div v-if="!sessionId" class="setup">
        <div class="form-group">
          <label>📝 题目内容</label>
          <textarea v-model="question" placeholder="粘贴题目文字，或 Ctrl+V 直接贴截图..."
            :disabled="ocrLoading" @paste="handlePaste"></textarea>
          <div class="ocr-bar">
            <label class="btn-mini" :class="{ disabled: ocrLoading }">
              📷 上传图片
              <input type="file" accept="image/*" style="display:none" @change="uploadImage" />
            </label>
            <span class="ocr-status" :class="ocrStatus.type">{{ ocrStatus.text }}</span>
          </div>
        </div>
        <div class="form-group">
          <label>💡 你的解法 / 答案</label>
          <textarea v-model="answer" placeholder="写下你的解题思路（可选）"></textarea>
        </div>
        <button class="btn-primary" :disabled="!question.trim() || loading" @click="startSession">
          🚀 开始追问
        </button>
      </div>

      <!-- 知识节点 -->
      <div v-if="nodes.length" class="nodes">
        <div class="nodes-title">🔍 识别到的知识节点</div>
        <div class="tags">
          <span v-for="(n, i) in nodes" :key="i" class="tag">{{ n }}</span>
        </div>
      </div>

      <!-- 总结卡片 -->
      <div v-if="summary" class="summary">
        <div class="summary-title">✨ 追问结束总结</div>
        <div class="summary-content">{{ summary }}</div>
        <button class="btn-secondary" @click="resetAll">🔄 再来一题</button>
      </div>

      <div class="sidebar-footer">
        <span>👤 {{ username }}</span>
        <button class="btn-logout" @click="logout">退出</button>
      </div>
    </aside>

    <!-- 主聊天区 -->
    <main class="chat">
      <div v-if="!sessionId" class="empty">
        <div class="empty-title">准备好了吗？</div>
        <div class="empty-desc">
          输入一道你卡住的题目，AI 不会直接给答案，
          <br>会像老师一样追问你思路里的盲区，帮你真正搞懂。
        </div>
      </div>

      <div v-else class="messages" ref="msgBox">
        <div v-for="(m, i) in messages" :key="i" :class="['msg', m.role]">
          <div class="avatar">{{ m.role === 'assistant' ? '🐋' : '👤' }}</div>
          <div class="bubble">
            <div class="content" v-html="renderMath(m.content)"></div>
            <div v-if="m.quality" :class="['quality', m.quality]">
              {{ qualityLabel[m.quality] }}
            </div>
          </div>
        </div>
        <div v-if="loading" class="msg assistant">
          <div class="avatar">🐋</div>
          <div class="bubble"><div class="typing">思考中...</div></div>
        </div>
      </div>

      <div v-if="sessionId && !ended" class="composer">
        <textarea v-model="input" placeholder="回答 AI 的追问..."
          :disabled="loading" @keydown.enter.exact.prevent="sendProbe"></textarea>
        <button class="btn-send" :disabled="!input.trim() || loading" @click="sendProbe">
          发送
        </button>
      </div>

      <div v-if="ended" class="composer ended">
        <span class="ended-text">🎉 追问会话已结束，看左侧总结吧</span>
        <button class="btn-secondary" @click="resetAll">🔄 再来一题</button>
      </div>
    </main>

    <!-- 右侧历史面板 -->
    <aside class="history-panel">
      <div class="history-header">
        <h2>📚 历史记录</h2>
        <button class="btn-mini" @click="loadHistory" :disabled="historyLoading">🔄</button>
      </div>
      <div v-if="historyLoading" class="history-loading">加载中...</div>
      <div v-else-if="!history.length" class="history-empty">还没有历史记录，开始第一题吧！</div>
      <div v-else class="history-list">
        <div
          v-for="h in history"
          :key="h.session_id"
          class="history-item"
          :class="{ active: h.session_id === sessionId }"
        >
          <div class="h-body" @click="resumeSession(h.session_id)">
            <div class="h-question">{{ h.question }}</div>
            <div class="h-meta">
              <span class="h-status" :class="h.status">{{ h.status === 'active' ? '进行中' : '已结束' }}</span>
              <span>📝 {{ h.rounds_count }} 步</span>
              <span>🕐 {{ h.created_at }}</span>
            </div>
          </div>
          <button
            class="h-delete"
            title="删除此记录"
            @click.stop="deleteSession(h.session_id, h.question)"
          >🗑️</button>
        </div>
      </div>
    </aside>

    <!-- 删除确认模态框 -->
    <div v-if="confirmDlg.show" class="modal-overlay" @click.self="confirmDlg.show = false">
      <div class="modal-box">
        <div class="modal-icon">🗑️</div>
        <div class="modal-title">确认删除</div>
        <div class="modal-text">
          确定要删除这条会话记录吗？
          <div class="modal-quote">「{{ confirmDlg.question }}」</div>
          <div class="modal-warn">此操作不可撤销。</div>
        </div>
        <div class="modal-actions">
          <button class="btn-cancel" @click="confirmDlg.show = false">取消</button>
          <button class="btn-danger" @click="doDelete">确认删除</button>
        </div>
      </div>
    </div>

    <!-- ===== 浮动斯卡蒂 ===== -->
    <div class="floating-shark" :class="{ dragging: sharkDragging }" :style="sharkPos ? { left: sharkPos.x + 'px', top: sharkPos.y + 'px', right: 'auto', bottom: 'auto' } : {}" @mousedown="startDrag" @click="handleSharkClick">
      <img src="/src/assets/skadi.gif" class="shark-svg" alt="斯卡蒂" />
      <!-- 气泡说话 -->
      <div v-if="sharkBubble" class="shark-bubble" @mousedown.stop>
        {{ sharkBubble }}
        <div class="shark-bubble-tail"></div>
      </div>
    </div>

    <!-- ===== 已删除记录面板 ===== -->
    <div v-if="trashPanel.show" class="modal-overlay" @click.self="trashPanel.show = false">
      <div class="trash-panel">
        <div class="trash-header">
          <span class="trash-title">🗑️ 已删除的会话</span>
          <button class="btn-mini" @click="trashPanel.show = false">✕</button>
        </div>
        <div v-if="trashPanel.loading" class="trash-empty">加载中...</div>
        <div v-else-if="!trashPanel.list.length" class="trash-empty">
          🦈 斯卡蒂："这里空荡荡的，连一条小鱼干都没有~"
        </div>
        <div v-else class="trash-list">
          <div v-for="h in trashPanel.list" :key="h.session_id" class="trash-item">
            <div class="trash-q">{{ h.question }}</div>
            <div class="trash-meta">
              <span>📝 {{ h.rounds_count }} 步</span>
              <span>🗑️ {{ h.deleted_at }}</span>
            </div>
            <div class="trash-actions">
              <button class="btn-restore" @click="restoreSession(h.session_id)">↩️ 恢复</button>
              <button class="btn-force-del" @click="permaDelete(h.session_id, h.question)">彻底删除</button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 彻底删除确认 -->
    <div v-if="permDlg.show" class="modal-overlay" @click.self="permDlg.show = false">
      <div class="modal-box">
        <div class="modal-icon">⚠️</div>
        <div class="modal-title">彻底删除</div>
        <div class="modal-text">
          彻底删除后就找不回来了哦！确定要删除吗？
          <div class="modal-quote">「{{ permDlg.question }}」</div>
        </div>
        <div class="modal-actions">
          <button class="btn-cancel" @click="permDlg.show = false">再想想</button>
          <button class="btn-danger" @click="doPermaDelete">彻底删除</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, onUnmounted, nextTick, computed } from 'vue'
import { useRouter } from 'vue-router'
import api from '../api'

const router = useRouter()

const ollamaOk = ref(false)
const username = localStorage.getItem('username') || '用户'
const sessionId = ref(null)
const messages = ref([])
const nodes = ref([])
const summary = ref('')
const question = ref('')
const answer = ref('')
const input = ref('')

// ===== AI 输出语言（zh 中文 / en 英文）=====
const outputLang = ref(localStorage.getItem('ai_lang') === 'en' ? 'en' : 'zh')
function toggleLang() {
  outputLang.value = outputLang.value === 'zh' ? 'en' : 'zh'
  localStorage.setItem('ai_lang', outputLang.value)
  if (outputLang.value === 'en') sharkSay(['Got it! I will reply in English from now on~'], 'positive')
  else sharkSay(['好嘞！接下来斯卡蒂用中文陪你~'], 'positive')
}

// 删除确认模态框
const confirmDlg = reactive({ show: false, session_id: null, question: '' })

// ===== 浮动小鲨鱼 =====
const sharkBubble = ref('')
const sharkMood = ref('idle')
let sharkTimer = null

// ===== 拖动斯卡蒂（长按触发）=====
const sharkPos = ref(null)
const sharkDragging = ref(false)
let _hadLongPress = false
let _pressStartX = 0, _pressStartY = 0, _pressOrigX = 0, _pressOrigY = 0
let _longPressTimer = null

function startDrag(e) {
  if (e.button !== 0) return
  _hadLongPress = false
  _pressStartX = e.clientX; _pressStartY = e.clientY
  const r = e.currentTarget.getBoundingClientRect()
  _pressOrigX = r.left; _pressOrigY = r.top
  clearTimeout(_longPressTimer)
  _longPressTimer = setTimeout(() => {
    _hadLongPress = true
    sharkDragging.value = true
    document.addEventListener('mousemove', onDragMove)
    document.addEventListener('mouseup', onDragEnd)
  }, 200)
  // 还没到长按阈值就松开了 → 当 click 处理
  const earlyUp = () => {
    clearTimeout(_longPressTimer)
    document.removeEventListener('mousemove', earlyUp)
    document.removeEventListener('mouseup', earlyUp)
  }
  document.addEventListener('mouseup', earlyUp)
}
function onDragMove(e) {
  if (!sharkDragging.value) return
  const dx = e.clientX - _pressStartX
  const dy = e.clientY - _pressStartY
  const w = 80, h = 110
  sharkPos.value = {
    x: Math.max(0, Math.min(window.innerWidth - w, _pressOrigX + dx)),
    y: Math.max(0, Math.min(window.innerHeight - h, _pressOrigY + dy)),
  }
}
function onDragEnd() {
  sharkDragging.value = false
  document.removeEventListener('mousemove', onDragMove)
  document.removeEventListener('mouseup', onDragEnd)
}
function handleSharkClick() {
  if (_hadLongPress) { _hadLongPress = false; return }
  openTrashPanel()
}

const SHARK_LINES = {
  A: ['哇～全对！斯卡蒂给你比个心！🦈❤️', '太棒了！这步完美！', '你真是斯卡蒂的学霸后辈！', '漂亮！继续保持~'],
  B: ['对的对的！方向完全正确~', '斯卡蒂为你点赞！👍', '很不错哦，就差一点点！'],
  C: ['嗯...方向好像有点偏？', '这步再想想看~ 斯卡蒂相信你！', '小蒂觉得你能做得更好！'],
  D: ['没关系的，慢慢来~', '斯卡蒂也经常卡壳！一起加油！', '提示在上面哦，别灰心~', '谁都会遇到不会的，这很正常！'],
  idle: ['要不要休息一下？喝点水~', '斯卡蒂陪你做题！🦈', '今天状态怎么样？', '嘿嘿，小蒂在陪你~', '做题累了就看看小蒂飘来飘去~'],
  done: ['🎉 完成啦！辛苦啦~', '这道题搞定！你超棒的！', '总结在上面，记得看看法则哦~'],
}

function sharkSay(lines, mood = 'positive') {
  const list = Array.isArray(lines) ? lines : SHARK_LINES[lines] || SHARK_LINES.idle
  sharkBubble.value = list[Math.floor(Math.random() * list.length)]
  sharkMood.value = mood
  clearTimeout(sharkSay._t)
  sharkSay._t = setTimeout(() => { if (sharkMood.value === mood) sharkBubble.value = '' }, 4500)
}

// 周期性说话
onMounted(() => {
  sharkTimer = setInterval(() => {
    if (!sharkBubble.value) sharkSay('idle', 'idle')
  }, 25000)
})
onUnmounted(() => clearInterval(sharkTimer))

// ===== 删除记录面板 =====
const trashPanel = reactive({ show: false, loading: false, list: [] })
const permDlg = reactive({ show: false, session_id: null, question: '' })

async function openTrashPanel() {
  trashPanel.show = true
  trashPanel.loading = true
  try {
    const { data } = await api.get('/sessions/deleted')
    trashPanel.list = data
  } catch {}
  trashPanel.loading = false
}

async function restoreSession(sid) {
  try {
    await api.post(`/session/${sid}/restore`)
    await openTrashPanel()
    await loadHistory()
    sharkSay(['恢复成功啦～继续加油！'], 'positive')
  } catch (e) {
    alert('恢复失败：' + (e.response?.data?.detail || e.message))
  }
}

function permaDelete(sid, question) {
  permDlg.session_id = sid
  permDlg.question = question.length > 30 ? question.slice(0, 30) + '...' : question
  permDlg.show = true
}

async function doPermaDelete() {
  const sid = permDlg.session_id
  permDlg.show = false
  try {
    await api.delete(`/session/${sid}?permanently=true`)
    await openTrashPanel()
  } catch (e) {
    alert('彻底删除失败：' + (e.response?.data?.detail || e.message))
  }
}

const loading = ref(false)
const ended = ref(false)
const msgBox = ref(null)

// 历史记录
const history = ref([])
const historyLoading = ref(false)

const qualityLabel = { A: '✅ 答得好', B: '⚠️ 部分对', C: '❓ 答非所问', D: '🫠 不会' }

const ocrLoading = ref(false)
const ocrStatus = reactive({ text: '', type: '' })

onMounted(async () => {
  try {
    const { data } = await api.get('/health')
    ollamaOk.value = data.ollama
  } catch {}
  await loadHistory()
})

async function loadHistory() {
  historyLoading.value = true
  try {
    const { data } = await api.get('/sessions')
    history.value = data
  } catch (e) {
    console.error('[loadHistory] 刷新失败：', e)
  }
  historyLoading.value = false
}

function deleteSession(sid, question) {
  confirmDlg.session_id = sid
  confirmDlg.question = question.length > 30 ? question.slice(0, 30) + '...' : question
  confirmDlg.show = true
}

async function doDelete() {
  const sid = confirmDlg.session_id
  confirmDlg.show = false
  let lastErr = ''
  for (let attempt = 1; attempt <= 2; attempt++) {
    try {
      await api.delete(`/session/${sid}`)
      // 乐观更新：删除成功后立即从列表移除，不依赖 loadHistory 刷新结果
      history.value = history.value.filter(h => h.session_id !== sid)
      if (sessionId.value === sid) {
        sessionId.value = null
        messages.value = []
        question.value = ''
        answer.value = ''
        nodes.value = []
        ended.value = false
        summary.value = ''
      }
      await loadHistory()
      return  // 成功就退出
    } catch (e) {
      lastErr = e.response?.data?.detail || e.message
      if (attempt < 2) await new Promise(r => setTimeout(r, 300))
    }
  }
  // 两次都失败
  alert('删除失败：' + lastErr)
}

async function resumeSession(sid) {
  try {
    const { data } = await api.get(`/session/${sid}/resume`)
    sessionId.value = data.session_id
    question.value = data.question
    answer.value = data.answer || ''
    nodes.value = data.nodes || []
    // 重建 messages
    messages.value = []
    if (data.rounds?.length) {
      for (const r of data.rounds) {
        // round_index=0 是特殊首条：user_response 可能是 "(用户开始会话)" 或空 → 跳过 user 消息
        const isFirstProbe = r.user === '（用户开始会话）' || !r.user?.trim()
        if (!isFirstProbe) {
          messages.value.push({ role: 'user', content: r.user })
        }
        if (r.ai && r.ai !== '（会话结束）') {
          messages.value.push({ role: 'assistant', content: r.ai, quality: r.quality })
        }
      }
    }
    ended.value = data.status === 'ended'
    summary.value = ''
    if (ended.value) {
      await fetchSummary()
    }
    scrollBottom()
  } catch (e) {
    alert('恢复失败：' + (e.response?.data?.detail || e.message))
  }
}

function scrollBottom() {
  nextTick(() => {
    if (msgBox.value) msgBox.value.scrollTop = msgBox.value.scrollHeight
  })
}

async function startSession() {
  loading.value = true
  try {
    const { data } = await api.post('/start', {
      question: question.value.trim(),
      answer: answer.value.trim() || "",
      lang: outputLang.value,
    })
    sessionId.value = data.session_id
    nodes.value = data.extracted_nodes || []
    if (data.first_probe) {
      messages.value.push({ role: 'assistant', content: data.first_probe })
    }
  } catch (e) {
    alert('启动失败：' + (e.response?.data?.detail || e.message))
  } finally {
    loading.value = false
    scrollBottom()
    await loadHistory()
  }
}

async function sendProbe() {
  if (!input.value.trim() || loading.value) return
  const userText = input.value.trim()
  messages.value.push({ role: 'user', content: userText })
  input.value = ''
  loading.value = true

  try {
    const { data } = await api.post('/probe', {
      session_id: sessionId.value,
      user_response: userText,
      lang: outputLang.value,
    })
    messages.value.push({
      role: 'assistant',
      content: data.ai_probe,
      quality: data.quality,
    })
    // 小鲨鱼根据答题质量说话！
    if (data.quality) {
      const moodMap = { A: 'positive', B: 'positive', C: 'neutral', D: 'sad' }
      sharkSay(data.quality, moodMap[data.quality] || 'idle')
    }
    if (data.should_end) {
      ended.value = true
      sharkSay('done', 'positive')
      await fetchSummary()
    }
  } catch (e) {
    alert('追问失败：' + (e.response?.data?.detail || e.message))
  } finally {
    loading.value = false
    scrollBottom()
    await loadHistory()
  }
}

async function fetchSummary() {
  try {
    const { data } = await api.get(`/session/${sessionId.value}?lang=${outputLang.value}`)
    summary.value = data.summary
  } catch {}
}

async function uploadImage(e) {
  const file = e.target.files[0]
  if (!file) return
  if (file.size > 10 * 1024 * 1024) {
    ocrStatus.text = '❌ 图片超过 10MB'; ocrStatus.type = 'err'; return
  }
  await doOcr(file)
  e.target.value = ''
}

async function handlePaste(e) {
  const items = e.clipboardData?.items
  if (!items) return
  let imgItem = null
  for (const it of items) { if (it.type.startsWith('image/')) { imgItem = it; break } }
  if (!imgItem) return  // 没图片 → 让默认粘贴继续（文字正常粘贴）
  e.preventDefault()    // 有图片 → 阻止默认，走 OCR
  await doOcr(imgItem.getAsFile())
}

async function doOcr(file) {
  ocrLoading.value = true
  ocrStatus.text = '⏳ 识别中...'; ocrStatus.type = 'warn'
  try {
    const fd = new FormData(); fd.append('file', file)
    const { data } = await api.post('/ocr', fd, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    question.value = data.text
    ocrStatus.text = '✅ 识别成功，可编辑'
    ocrStatus.type = 'ok'
  } catch (e) {
    ocrStatus.text = '❌ ' + (e.response?.data?.detail || '识别失败')
    ocrStatus.type = 'err'
  } finally {
    ocrLoading.value = false
  }
}

function resetAll() {
  sessionId.value = null
  messages.value = []
  nodes.value = []
  summary.value = ''
  ended.value = false
  input.value = ''
}

function logout() {
  localStorage.removeItem('token')
  localStorage.removeItem('username')
  localStorage.removeItem('user_id')
  router.push('/login')
}

// 数学符号渲染：支持 $...$、$$...$$、\(...\)、\[...\]，以及兜底自动包裹数学片段
function renderMath(text) {
  if (!text) return ''
  try {
    if (!window.katex) return text.replace(/\n/g, '<br>')

    // === 兜底第 0 步：在 <br> 替换之前，自动包裹裸数学片段 ===
    // deepseek-r1:8b 经常不听 SYSTEM_PROMPT，输出 \lim_{x→0} 而不是 $\lim_{x→0}$
    // 这里把包含数学特征的片段自动包成 $...$，后面统一走 KaTeX 渲染
    text = text.replace(/(\\(?:lim|frac|sin|cos|tan|cot|sec|csc|int|sum|prod|alpha|beta|gamma|delta|epsilon|theta|lambda|mu|pi|sigma|omega|infty|sqrt|log|exp|prime|to|cdot|times)[^{}\n]*(?:\{[^}]*\}[^{}\n]*)*)/g, '$$$1$$')
    // Unicode 数学符号（独立出现的希腊字母、运算符、箭头）
    text = text.replace(/([∫∑∏√∂∇≤≥≠≈±∞⇒→←↑↓⇐⇒αβγδεζηθικλμνξοπρστυφχψωΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ])/g, '$$$1$$')

    // 先把换行换成 <br>
    let html = text.replace(/\n/g, '<br>')

    // $$...$$ 独立公式
    html = html.replace(/\$\$([\s\S]+?)\$\$/g, (_, formula) => {
      try {
        return '<span class="math-block">' + window.katex.renderToString(formula.trim(), { throwOnError: false, displayMode: true }) + '</span>'
      } catch { return formula }
    })

    // \[...\] 独立公式
    html = html.replace(/\\\[([\s\S]+?)\\\]/g, (_, formula) => {
      try {
        return '<span class="math-block">' + window.katex.renderToString(formula.trim(), { throwOnError: false, displayMode: true }) + '</span>'
      } catch { return formula }
    })

    // $...$ 行内公式
    html = html.replace(/\$([^$<]+?)\$/g, (_, formula) => {
      try { return window.katex.renderToString(formula.trim(), { throwOnError: false }) }
      catch { return formula }
    })

    // \(...\) 行内公式
    html = html.replace(/\\\(([^<]+?)\\\)/g, (_, formula) => {
      try { return window.katex.renderToString(formula.trim(), { throwOnError: false }) }
      catch { return formula }
    })

    return html
  } catch {
    return text.replace(/\n/g, '<br>')
  }
}
</script>

<style>
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body, #app { height: 100dvh; width: 100vw; overflow: hidden; }
html, body { background: #0f172a; }
body {
  font-family: -apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
  color: #e4e4f0;
}

.app {
  display: flex;
  height: 100dvh;
  background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
  overflow: hidden;
}

/* ===== 侧边栏 ===== */
.sidebar {
  width: 320px;
  flex-shrink: 1;
  min-width: 260px;
  background: rgba(30, 41, 59, 0.6);
  backdrop-filter: blur(12px);
  border-right: 1px solid rgba(148, 163, 184, 0.15);
  padding: 20px 18px;
  display: flex;
  flex-direction: column;
  gap: 14px;
  overflow-y: auto;
}
/* ===== 左上角语言切换 ===== */
.lang-toggle {
  display: flex; align-items: center; gap: 8px;
  width: 100%; padding: 9px 12px;
  background: rgba(59, 130, 246, 0.12);
  border: 1px solid rgba(59, 130, 246, 0.3);
  border-radius: 8px; cursor: pointer;
  color: #93c5fd; font-size: 12px; font-weight: 600;
  font-family: inherit; transition: all 0.18s;
}
.lang-toggle:hover { background: rgba(59, 130, 246, 0.22); }
.lang-toggle.en { background: rgba(16, 185, 129, 0.12); border-color: rgba(16, 185, 129, 0.35); color: #6ee7b7; }
.lang-toggle.en:hover { background: rgba(16, 185, 129, 0.22); }
.lang-ico { font-size: 13px; }
.lang-text { flex: 1; text-align: left; }
.lang-arrow { opacity: 0.7; }

.brand h1 { font-size: 16px; font-weight: 700; }
.ollama-dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%;
  background: #e17055; margin-left: 10px; }
.ollama-dot.ok { background: #00b894; box-shadow: 0 0 8px #00b894; }
.ollama-text { font-size: 11px; color: #94a3b8; margin-left: 4px; }

.session-info {
  background: rgba(59,130,246,0.1); padding: 8px 12px; border-radius: 8px;
  font-size: 12px; color: #93c5fd; display: flex; justify-content: space-between;
  align-items: center; gap: 8px;
}
.round-badge { background: rgba(59,130,246,0.2); padding: 2px 8px; border-radius: 10px; font-size: 11px; }
.btn-back {
  margin-left: auto; background: rgba(148,163,184,0.15); border: 1px solid rgba(148,163,184,0.2);
  color: #94a3b8; font-size: 11px; padding: 3px 10px; border-radius: 6px; cursor: pointer;
  transition: all 0.15s;
}
.btn-back:hover { background: rgba(239,68,68,0.15); border-color: rgba(239,68,68,0.3); color: #fca5a5; }

.form-group label { display: block; font-size: 12px; color: #94a3b8; margin-bottom: 6px; }
.form-group textarea, .form-group input {
  width: 100%; background: rgba(15, 23, 42, 0.8);
  border: 1px solid rgba(148,163,184,0.2); border-radius: 8px;
  padding: 10px 12px; color: #e4e4f0; font-size: 13px; resize: vertical;
  font-family: inherit;
}
.form-group textarea { min-height: 80px; }
.form-group textarea:focus { outline: none; border-color: #3b82f6; }
.form-group textarea:disabled { opacity: 0.6; }

.ocr-bar { margin-top: 8px; display: flex; align-items: center; gap: 8px; }
.btn-mini {
  background: rgba(59,130,246,0.15); border: 1px solid rgba(59,130,246,0.3);
  border-radius: 6px; padding: 6px 10px; font-size: 12px; color: #93c5fd; cursor: pointer;
}
.btn-mini.disabled { opacity: 0.5; pointer-events: none; }
.ocr-status { font-size: 11px; }
.ocr-status.ok { color: #00b894; }
.ocr-status.warn { color: #fdcb6e; }
.ocr-status.err { color: #e17055; }

.btn-primary {
  width: 100%; padding: 12px; border: none; border-radius: 8px; cursor: pointer;
  background: linear-gradient(135deg, #3b82f6, #8b5cf6); color: white; font-size: 13px; font-weight: 600;
  transition: all .2s;
}
.btn-primary:disabled { opacity: 0.5; cursor: not-allowed; }
.btn-primary:hover:not(:disabled) { transform: translateY(-1px); }

.btn-secondary {
  padding: 8px 16px; border: 1px solid rgba(148,163,184,0.3); background: transparent;
  border-radius: 8px; color: #94a3b8; cursor: pointer; font-size: 12px; width: 100%;
}
.btn-secondary:hover { border-color: #3b82f6; color: #93c5fd; }

.nodes-title, .summary-title { font-size: 12px; color: #94a3b8; margin-bottom: 8px; }
.tags { display: flex; flex-wrap: wrap; gap: 6px; }
.tag { background: rgba(139,92,246,0.15); color: #c4b5fd;
  padding: 4px 10px; border-radius: 12px; font-size: 12px; border: 1px solid rgba(139,92,246,0.25); }

.summary {
  background: rgba(0,184,148,0.08); border: 1px solid rgba(0,184,148,0.25);
  border-radius: 10px; padding: 14px;
}
.summary-content { font-size: 13px; color: #a7f3d0; line-height: 1.7; margin-bottom: 12px; }

.sidebar-footer {
  margin-top: auto; display: flex; justify-content: space-between; align-items: center;
  font-size: 12px; color: #94a3b8; padding-top: 14px;
  border-top: 1px solid rgba(148,163,184,0.1);
}
.btn-logout { background: transparent; border: 1px solid rgba(225,112,85,0.3);
  color: #ffaaa0; padding: 4px 10px; border-radius: 6px; cursor: pointer; font-size: 11px; }
.btn-logout:hover { background: rgba(225,112,85,0.15); }

/* ===== 主聊天 ===== */
.chat { flex: 1 1 0; min-width: 300px; display: flex; flex-direction: column; overflow: hidden; }

.empty { flex: 1; display: flex; flex-direction: column; justify-content: center;
  align-items: center; color: #94a3b8; }
.empty-title { font-size: 22px; font-weight: 700; color: #e4e4f0; margin-bottom: 10px; }
.empty-desc { font-size: 14px; text-align: center; line-height: 1.8; }

.messages { flex: 1; overflow-y: auto; padding: 24px; display: flex; flex-direction: column; gap: 18px; }
.msg { display: flex; gap: 10px; max-width: 85%; }
.msg.user { align-self: flex-end; flex-direction: row-reverse; }
.avatar { width: 32px; height: 32px; border-radius: 50%;
  background: rgba(148,163,184,0.15); display: flex; align-items: center;
  justify-content: center; font-size: 16px; flex-shrink: 0; }
.bubble { padding: 12px 16px; border-radius: 12px; font-size: 14px; line-height: 1.7; }
.msg.assistant .bubble { background: rgba(59,130,246,0.12); border: 1px solid rgba(59,130,246,0.2); }
.msg.user .bubble { background: rgba(139,92,246,0.18); border: 1px solid rgba(139,92,246,0.25); }

.typing { color: #94a3b8; }
.quality { font-size: 11px; margin-top: 6px; padding: 2px 8px; border-radius: 8px;
  display: inline-block; }
.quality.A { background: rgba(0,184,148,0.15); color: #00b894; }
.quality.B { background: rgba(253,203,110,0.15); color: #fdcb6e; }
.quality.C { background: rgba(225,112,85,0.15); color: #e17055; }
.quality.D { background: rgba(108,117,125,0.15); color: #adb5bd; }

.composer { padding: 16px 24px; border-top: 1px solid rgba(148,163,184,0.1);
  display: flex; gap: 10px; align-items: flex-end; }
.composer textarea { flex: 1; background: rgba(15,23,42,0.8); border: 1px solid rgba(148,163,184,0.2);
  border-radius: 10px; padding: 12px; color: #e4e4f0; font-size: 14px; resize: none;
  min-height: 52px; max-height: 140px; font-family: inherit; }
.composer textarea:focus { outline: none; border-color: #3b82f6; }
.composer textarea:disabled { opacity: 0.6; }
.btn-send { padding: 12px 22px; border: none; border-radius: 10px; cursor: pointer;
  background: #3b82f6; color: white; font-size: 14px; font-weight: 600; height: 52px; }
.btn-send:disabled { opacity: 0.5; cursor: not-allowed; }

.composer.ended { justify-content: space-between; background: rgba(0,184,148,0.05); }
.ended-text { color: #00b894; font-size: 13px; }

/* ===== 右侧历史面板 ===== */
.history-panel {
  width: 260px; flex-shrink: 1; min-width: 200px; border-left: 1px solid rgba(148,163,184,0.1);
  background: rgba(15,23,42,0.7); display: flex; flex-direction: column; overflow: hidden;
}
.history-header {
  padding: 16px; display: flex; justify-content: space-between; align-items: center;
  border-bottom: 1px solid rgba(148,163,184,0.1);
}
.history-header h2 { font-size: 14px; font-weight: 600; }
.history-header .btn-mini {
  background: transparent; border: 1px solid rgba(148,163,184,0.2);
  color: #94a3b8; border-radius: 6px; padding: 4px 8px; cursor: pointer; font-size: 12px;
}
.history-header .btn-mini:hover { background: rgba(148,163,184,0.1); }

.history-loading, .history-empty {
  flex: 1; display: flex; align-items: center; justify-content: center;
  color: #64748b; font-size: 13px; padding: 20px; text-align: center;
}
.history-list { flex: 1; overflow-y: auto; padding: 10px; display: flex; flex-direction: column; gap: 8px; }
.history-item {
  padding: 10px 12px; border-radius: 8px; cursor: pointer;
  background: rgba(148,163,184,0.05); border: 1px solid transparent;
  transition: all 0.15s;
  display: flex; align-items: flex-start; gap: 6px;
}
.history-item:hover { background: rgba(59,130,246,0.08); border-color: rgba(59,130,246,0.2); }
.history-item.active { background: rgba(59,130,246,0.15); border-color: rgba(59,130,246,0.4); }
.h-body { flex: 1; min-width: 0; }
.h-delete {
  background: transparent; border: none; cursor: pointer;
  color: #64748b; font-size: 13px; padding: 2px 4px; border-radius: 4px;
  opacity: 0; transition: all 0.15s; flex-shrink: 0; line-height: 1;
}
.history-item:hover .h-delete { opacity: 0.6; }
.h-delete:hover { opacity: 1 !important; color: #e17055; background: rgba(225,112,85,0.1); }
.h-delete:focus { outline: none; }

.h-question {
  font-size: 13px; color: #e4e4f0; line-height: 1.4;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
  margin-bottom: 6px;
}
.h-meta {
  display: flex; gap: 6px; font-size: 11px; color: #64748b; align-items: center; flex-wrap: wrap;
}
.h-status { padding: 1px 6px; border-radius: 4px; font-size: 10px; }
.h-status.active { background: rgba(253,203,110,0.15); color: #fdcb6e; }
.h-status.ended { background: rgba(0,184,148,0.15); color: #00b894; }

/* ===== 删除确认模态框 ===== */
.modal-overlay {
  position: fixed; inset: 0; z-index: 9999;
  background: rgba(0, 0, 0, 0.55); backdrop-filter: blur(4px);
  display: flex; align-items: center; justify-content: center;
  animation: fadeIn 0.18s ease;
}
@keyframes fadeIn { from { opacity: 0; } to { opacity: 1; } }
.modal-box {
  background: #1e293b; border: 1px solid rgba(225,112,85,0.25);
  border-radius: 14px; padding: 28px 32px 24px;
  width: 380px; max-width: 90vw;
  box-shadow: 0 20px 60px rgba(0,0,0,0.5), 0 0 0 1px rgba(255,255,255,0.04) inset;
  animation: popIn 0.2s ease;
}
@keyframes popIn {
  from { opacity: 0; transform: scale(0.92) translateY(8px); }
  to   { opacity: 1; transform: scale(1) translateY(0); }
}
.modal-icon { font-size: 32px; text-align: center; margin-bottom: 12px; }
.modal-title {
  text-align: center; font-size: 17px; font-weight: 600; color: #e4e4f0;
  margin-bottom: 14px;
}
.modal-text {
  font-size: 13px; color: #94a3b8; line-height: 1.6;
  background: rgba(148,163,184,0.05); border-radius: 8px;
  padding: 12px 14px; margin-bottom: 20px;
}
.modal-quote {
  margin-top: 8px; padding: 8px 10px;
  background: rgba(225,112,85,0.08); border-left: 2px solid #e17055;
  color: #fca5a5; font-size: 12px; border-radius: 0 6px 6px 0;
  word-break: break-all;
}
.modal-warn { margin-top: 10px; color: #e17055; font-size: 12px; font-weight: 500; }
.modal-actions { display: flex; gap: 10px; }
.modal-actions button {
  flex: 1; padding: 10px 0; border-radius: 8px; font-size: 13px; font-weight: 500;
  cursor: pointer; border: none; transition: all 0.15s;
}
.btn-cancel {
  background: rgba(148,163,184,0.12); color: #cbd5e1;
  border: 1px solid rgba(148,163,184,0.2) !important;
}
.btn-cancel:hover { background: rgba(148,163,184,0.2); }
.btn-danger {
  background: linear-gradient(135deg, #e17055, #d63031); color: white;
  box-shadow: 0 4px 14px rgba(225,112,85,0.35);
}
.btn-danger:hover { transform: translateY(-1px); box-shadow: 0 6px 18px rgba(225,112,85,0.5); }
.btn-danger:active { transform: translateY(0); }

/* ===== 浮动斯卡蒂 ===== */
.floating-shark {
  position: fixed; right: 28px; bottom: 32px; z-index: 9998;
  cursor: grab;
  transition: transform 0.2s;
  user-select: none;
}
.floating-shark.dragging { cursor: grabbing; transition: none; }
.floating-shark:hover { transform: translateY(-4px) scale(1.05); }
.floating-shark.dragging:hover { transform: none; }
.shark-svg {
  width: 80px; height: auto; display: block;
  filter: drop-shadow(0 8px 20px rgba(58,90,122,0.5));
  transform-origin: bottom center;
}

.shark-bubble {
  position: absolute;
  left: 50%; bottom: calc(100% + 6px);
  transform: translateX(-50%);
  background: linear-gradient(135deg, #6ec6e8, #3a9ec4);
  color: #fff;
  padding: 8px 12px; border-radius: 12px;
  font-size: 12px; line-height: 1.55; max-width: 220px;
  box-shadow: 0 8px 28px rgba(58,158,196,0.45), 0 0 0 1px rgba(255,255,255,0.2);
  animation: bubbleIn 0.2s ease;
  white-space: normal;
  z-index: 9999;
  pointer-events: auto;
}
.shark-bubble-tail {
  position: absolute;
  left: 50%; bottom: -4px;
  transform: translateX(-50%) rotate(45deg);
  width: 8px; height: 8px; background: #3a9ec4;
  border-radius: 1px;
  box-shadow: 2px 2px 4px rgba(58,158,196,0.2);
}
@keyframes bubbleIn {
  from { opacity: 0; transform: translateY(6px) scale(0.95); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}

/* ===== 已删除记录面板 ===== */
.trash-panel {
  background: #1e293b; border: 1px solid rgba(148,163,184,0.15);
  border-radius: 14px; width: 460px; max-width: 92vw; max-height: 70vh;
  display: flex; flex-direction: column; overflow: hidden;
  box-shadow: 0 20px 60px rgba(0,0,0,0.5);
  animation: popIn 0.2s ease;
}
.trash-header {
  padding: 14px 18px; display: flex; justify-content: space-between; align-items: center;
  border-bottom: 1px solid rgba(148,163,184,0.1);
}
.trash-title { font-size: 15px; font-weight: 600; color: #e4e4f0; }
.trash-empty { padding: 40px 20px; text-align: center; color: #94a3b8; font-size: 13px; }
.trash-list { overflow-y: auto; padding: 10px; display: flex; flex-direction: column; gap: 8px; flex: 1; }
.trash-item {
  background: rgba(148,163,184,0.05); border-radius: 8px; padding: 10px 12px;
  border: 1px solid rgba(148,163,184,0.08);
}
.trash-q { font-size: 13px; color: #e4e4f0; margin-bottom: 6px; line-height: 1.4;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.trash-meta { font-size: 11px; color: #64748b; display: flex; gap: 10px; margin-bottom: 8px; }
.trash-actions { display: flex; gap: 6px; }
.trash-actions button {
  flex: 1; padding: 6px 0; border-radius: 6px; font-size: 12px; cursor: pointer;
  border: none; transition: all 0.15s;
}
.btn-restore {
  background: rgba(0,184,148,0.15); color: #00b894;
  border: 1px solid rgba(0,184,148,0.25) !important;
}
.btn-restore:hover { background: rgba(0,184,148,0.25); }
.btn-force-del {
  background: rgba(225,112,85,0.12); color: #e17055;
  border: 1px solid rgba(225,112,85,0.22) !important;
}
.btn-force-del:hover { background: rgba(225,112,85,0.22); }
</style>
