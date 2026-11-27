<template>
  <WaterBackground />
  <div class="card">
    <div class="logo">
      <h1>苏格拉底追问助手</h1>
      <p>不是直接给答案 · 追问你的盲区</p>
    </div>

    <div v-if="msg" :class="['msg', msgType]">{{ msg }}</div>

    <div class="tabs">
      <div :class="['tab', tab === 'login' && 'active']" @click="tab = 'login'">登录</div>
      <div :class="['tab', tab === 'register' && 'active']" @click="tab = 'register'">注册</div>
    </div>

    <!-- 登录 -->
    <form v-if="tab === 'login'" @submit.prevent="handleLogin" class="form">
      <div class="form-group">
        <label>用户名</label>
        <input v-model="loginForm.username" type="text" placeholder="请输入用户名" required />
      </div>
      <div class="form-group">
        <label>密码</label>
        <input v-model="loginForm.password" type="password" placeholder="请输入密码" required />
      </div>
      <button class="btn" :disabled="loading">{{ loading ? '登录中...' : '登录' }}</button>
    </form>

    <!-- 注册 -->
    <form v-else @submit.prevent="handleRegister" class="form">
      <div class="form-group">
        <label>用户名（3-50 字符）</label>
        <input v-model="regForm.username" type="text" placeholder="请输入用户名" minlength="3" maxlength="50" required />
      </div>
      <div class="form-group">
        <label>密码（至少 6 位）</label>
        <input v-model="regForm.password" type="password" placeholder="请输入密码" minlength="6" required />
      </div>
      <div class="form-group">
        <label>昵称（可选，默认和用户名一样）</label>
        <input v-model="regForm.nickname" type="text" placeholder="请输入昵称（可留空）" maxlength="50" />
      </div>
      <button class="btn" :disabled="loading">{{ loading ? '注册中...' : '注册' }}</button>
    </form>

    <div class="hint">首次使用请先注册一个账号</div>
  </div>
</template>

<script setup>
import { ref, reactive } from 'vue'
import { useRouter } from 'vue-router'
import WaterBackground from '../components/WaterBackground.vue'
import api from '../api'

const router = useRouter()
const tab = ref('login')
const loading = ref(false)
const msg = ref('')
const msgType = ref('')

const loginForm = reactive({ username: '', password: '' })
const regForm = reactive({ username: '', password: '', nickname: '' })

function showMsg(type, text) {
  msg.value = text; msgType.value = type
}

async function handleLogin() {
  loading.value = true; showMsg('', '')
  try {
    const { data } = await api.post('/auth/login', loginForm)
    localStorage.setItem('token', data.access_token)
    localStorage.setItem('username', data.username)
    localStorage.setItem('user_id', data.user_id)
    router.push('/')
  } catch (e) {
    showMsg('error', e.response?.data?.detail || '登录失败')
  } finally {
    loading.value = false
  }
}

async function handleRegister() {
  loading.value = true; showMsg('', '')
  try {
    const { data } = await api.post('/auth/register', { username: regForm.username, password: regForm.password, nickname: regForm.nickname || null })
    localStorage.setItem('token', data.access_token)
    localStorage.setItem('username', data.username)
    localStorage.setItem('user_id', data.user_id)
    router.push('/')
  } catch (e) {
    showMsg('error', e.response?.data?.detail || '注册失败')
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
/* 全局居中 */
:global(body), :global(html), :global(#app) { height: 100%; }
:global(#app) {
  display: flex;
  justify-content: center;
  align-items: center;
}

.card {
  background: transparent;
  border: none;
  border-radius: 0;
  padding: 40px 36px;
  width: 400px;
  box-shadow: none;
  color: #1a3a5a;
  position: relative; z-index: 1;
}
.logo { text-align: center; margin-bottom: 28px; }
.logo h1 {
  font-size: 34px;
  font-weight: 900;
  letter-spacing: 2px;
  color: #14304d;
  text-shadow: 0 1px 0 rgba(255, 255, 255, 0.55), 0 8px 24px rgba(20, 60, 100, 0.28);
}
.logo p {
  font-size: 13px;
  letter-spacing: 3px;
  color: #3c5f80;
  margin-top: 10px;
  text-shadow: 0 1px 0 rgba(255, 255, 255, 0.4);
}

/* 登录/注册切换：胶囊式，选中项白色高亮 */
.tabs {
  display: flex; margin-bottom: 24px; padding: 5px;
  background: rgba(255, 255, 255, 0.28);
  border: 1px solid rgba(255, 255, 255, 0.55);
  border-radius: 12px;
  box-shadow: 0 4px 16px rgba(20, 60, 100, 0.12);
}
.tab {
  flex: 1; text-align: center; padding: 11px 0; font-size: 15px; font-weight: 600;
  color: #3f6584; cursor: pointer; border-radius: 9px; transition: all .2s;
}
.tab:hover { color: #1f4160; }
.tab.active {
  color: #12314e;
  background: #ffffff;
  box-shadow: 0 3px 10px rgba(20, 60, 100, 0.18);
}

.form-group { margin-bottom: 18px; }
.form-group label {
  display: block; font-size: 13px; font-weight: 600;
  color: #22445f; margin-bottom: 7px;
  text-shadow: 0 1px 0 rgba(255, 255, 255, 0.45);
}
.form-group input {
  width: 100%;
  background: transparent;
  border: none;
  border-bottom: 2px solid rgba(40, 90, 130, 0.5);
  border-radius: 0;
  padding: 9px 2px;
  color: #0f2c46; font-size: 15px;
  transition: border-color .2s;
  box-sizing: border-box;
}
.form-group input::placeholder { color: rgba(25, 58, 88, 0.42); }
.form-group input:hover { border-bottom-color: rgba(40, 90, 130, 0.78); }
.form-group input:focus {
  outline: none;
  border-bottom-color: #1f6f9c;
  box-shadow: 0 1px 0 0 #1f6f9c;
}

.btn {
  width: 100%; padding: 15px; border: none; border-radius: 10px;
  background: linear-gradient(135deg, #4f96bf, #2f6f93);
  color: white; font-size: 16px; font-weight: 700; letter-spacing: 2px; cursor: pointer;
  margin-top: 10px; transition: all .2s;
  box-shadow: 0 6px 18px rgba(40, 100, 140, 0.32);
}
.btn:hover:not(:disabled) { transform: translateY(-1px); box-shadow: 0 10px 24px rgba(40, 100, 140, 0.42); }
.btn:disabled { opacity: 0.55; cursor: not-allowed; box-shadow: none; }

.msg { padding: 10px 14px; border-radius: 8px; font-size: 13px; margin-bottom: 16px; }
.msg.error { background: rgba(225, 112, 85, 0.15); color: #c04030; border: 1px solid rgba(225, 112, 85, 0.3); }
.msg.success { background: rgba(0, 184, 148, 0.15); color: #2a8a70; border: 1px solid rgba(0, 184, 148, 0.3); }

.hint { font-size: 11px; color: #6a8aaa; text-align: center; margin-top: 20px; }
</style>
