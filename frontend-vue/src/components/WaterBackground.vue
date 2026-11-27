<template>
  <canvas ref="canvas" class="water-canvas"></canvas>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import orcaImage from '../assets/orca.png'

const canvas = ref(null)
let ctx, W, H
let mouseX = -999, mouseY = -999

// ===== 水面：二维波动方程模拟 =====
const COLS = 200, ROWS = 150
const DAMP = 0.996          // 阻尼：越小波纹消失越快
let cur, prev              // 当前 / 上一帧高度场
let lowCanvas, lowCtx, imgData
let rowPrev = new Float32Array(COLS)   // 上一行 / 当前行 / 下一行的交叉波采样
let rowCur = new Float32Array(COLS)
let rowNext = new Float32Array(COLS)

// 环境色调色带：0=深水，1=稍亮的水面（不设纯白，避免刺眼反光）
const ENV_STOPS = [
  [0.0, 12, 66, 96],
  [0.32, 28, 98, 130],
  [0.58, 68, 146, 176],
  [0.82, 118, 182, 210],
  [1.0, 152, 206, 230],
]
const envLUT = new Uint8Array(256 * 3)
for (let i = 0; i < 256; i++) {
  const t = i / 255
  let a = ENV_STOPS[0], b = ENV_STOPS[ENV_STOPS.length - 1]
  for (let k = 0; k < ENV_STOPS.length - 1; k++) {
    if (t >= ENV_STOPS[k][0] && t <= ENV_STOPS[k + 1][0]) {
      a = ENV_STOPS[k]; b = ENV_STOPS[k + 1]; break
    }
  }
  const f = (t - a[0]) / Math.max(1e-6, b[0] - a[0])
  envLUT[i * 3] = a[1] + (b[1] - a[1]) * f
  envLUT[i * 3 + 1] = a[2] + (b[2] - a[2]) * f
  envLUT[i * 3 + 2] = a[3] + (b[3] - a[3]) * f
}

let centerGlow = null   // 中心柔光（初始化时创建）

function resize() {
  W = canvas.value.width = window.innerWidth
  H = canvas.value.height = window.innerHeight
  canvas.value.style.width = W + 'px'
  canvas.value.style.height = H + 'px'
}

// 在 (cx, cy)（屏幕坐标）激起一圈波
function disturb(cx, cy, strength, radius) {
  if (!cur) return
  const px = cx / (W / COLS)
  const py = cy / (H / ROWS)
  const rcx = Math.round(px), rcy = Math.round(py)
  const r = Math.max(1, Math.round(radius))
  for (let y = Math.max(1, rcy - r); y <= Math.min(ROWS - 2, rcy + r); y++) {
    const rowOff = y * COLS
    for (let x = Math.max(1, rcx - r); x <= Math.min(COLS - 2, rcx + r); x++) {
      const dx = x - px, dy = y - py
      const d2 = dx * dx + dy * dy
      if (d2 < r * r) {
        const falloff = 1 - Math.sqrt(d2) / r
        cur[rowOff + x] -= strength * falloff * falloff
      }
    }
  }
}

// 波传播
function propagate() {
  const tmp = cur
  cur = prev
  prev = tmp
  for (let y = 1; y < ROWS - 1; y++) {
    const rowOff = y * COLS
    for (let x = 1; x < COLS - 1; x++) {
      const i = rowOff + x
      cur[i] = (
        prev[i - 1] + prev[i + 1] + prev[i - COLS] + prev[i + COLS]
      ) / 2 - cur[i]
      cur[i] *= DAMP
    }
  }
}

// 计算某一行的交叉波采样值（横向波长受纵向相位调制 → 波纹不规则）
function waveRow(arr, ty, t) {
  for (let x = 0; x < COLS; x++) {
    arr[x] = Math.sin(x * 0.05 + t * 0.9 + Math.sin(ty * 0.035 + t * 0.3) * 2.6) * 2.8
      + Math.sin(x * 0.017 - t * 0.5 + ty * 0.023) * 3.2
  }
}

// 渲染：把高度场转成带环境反射的水面
function renderWater(now) {
  const t = now * 0.001
  const data = imgData.data

  // 准备三行波形：y-1 / y / y+1（y=-1 行不会用到，保持对称）
  waveRow(rowPrev, -1, t)
  waveRow(rowCur, 0, t)
  waveRow(rowNext, 1, t)

  for (let y = 0; y < ROWS; y++) {
    const row = y * COLS
    const hasUp = y > 0
    const hasDown = y < ROWS - 1
    for (let x = 0; x < COLS; x++) {
      const i = row + x
      const inner = x > 0 && x < COLS - 1
      const gx = (inner ? cur[i + 1] - cur[i - 1] : 0) + (inner ? rowCur[x + 1] - rowCur[x - 1] : 0)
      let gy
      if (hasUp && hasDown) gy = (cur[i + COLS] - cur[i - COLS]) + (rowNext[x] - rowPrev[x])
      else if (hasDown) gy = (cur[i + COLS] - cur[i]) + (rowNext[x] - rowCur[x])
      else gy = (cur[i] - cur[i - COLS]) + (rowCur[x] - rowPrev[x])

      // === 波面明暗：迎光侧亮、背光侧深（不做对称提亮，避免出现白色亮斑）===
      const nx = -gx * 0.26, ny = -gy * 0.26
      let refl = 0.46 + nx * 0.75 + ny * 0.5
      refl = refl < 0 ? 0 : refl > 1 ? 1 : refl
      const idx = (refl * 255) | 0

      const r = envLUT[idx * 3]
      const g = envLUT[idx * 3 + 1]
      const b = envLUT[idx * 3 + 2]

      // 远处略亮、近处略深，加强纵深
      const fade = 1.08 - (y / ROWS) * 0.22
      const p = i * 4
      const rr = r * fade, gg = g * fade, bb = b * fade
      data[p] = rr > 255 ? 255 : rr
      data[p + 1] = gg > 255 ? 255 : gg
      data[p + 2] = bb > 255 ? 255 : bb
      data[p + 3] = 255
    }
    // 推进到下一行
    const tmp = rowPrev
    rowPrev = rowCur
    rowCur = rowNext
    rowNext = tmp
    waveRow(rowNext, y + 2, t)
  }
  lowCtx.putImageData(imgData, 0, 0)

  // 中心柔光：让登录文字区域更透亮，也更像阳光透入水中
  if (centerGlow) {
    lowCtx.fillStyle = centerGlow
    lowCtx.fillRect(0, 0, COLS, ROWS)
  }
}

// ===== 虎鲸 =====
const orcaImg = new Image()
orcaImg.src = orcaImage
orcaImg.onload = () => console.log('✅ 登录页虎鲸加载成功！')

const shark = {
  x: 0, y: 0, tx: 0, ty: 0, speed: 0, size: 84,
  lastMouseTime: 0, wanderTargetX: 0, wanderTargetY: 0,
  hairPhase: 0, face: -1,   // -1 = 朝左（素材原始朝向），1 = 朝右
}
function newSharkWanderTarget() {
  const margin = shark.size * 0.8
  shark.wanderTargetX = margin + Math.random() * (W - margin * 2)
  shark.wanderTargetY = margin + Math.random() * (H - margin * 2)
}

function drawOrca(tick) {
  const now = performance.now()
  shark.hairPhase += 0.016
  const mouseVisible = (now - shark.lastMouseTime) < 1500
  if (mouseVisible) {
    shark.tx = mouseX; shark.ty = mouseY
  } else {
    const d = Math.hypot(shark.wanderTargetX - shark.x, shark.wanderTargetY - shark.y)
    if (d < 3) newSharkWanderTarget()
    shark.tx = shark.wanderTargetX; shark.ty = shark.wanderTargetY
  }

  const dx = shark.tx - shark.x, dy = shark.ty - shark.y
  const dist = Math.hypot(dx, dy)
  // 游速：最高 1.46
  const desiredSpeed = dist > 30 ? Math.min(dist * 0.03375, 1.46) : 0
  shark.speed += (desiredSpeed - shark.speed) * 0.02
  if (dist > 0.1) {
    shark.x += (dx / dist) * shark.speed
    shark.y += (dy / dist) * shark.speed
  }
  // 朝向跟随游动方向
  if (Math.abs(dx) > 0.5) shark.face = dx > 0 ? 1 : -1

  const pad = shark.size * 0.8
  shark.x = Math.max(pad, Math.min(W - pad, shark.x))
  shark.y = Math.max(pad, Math.min(H - pad, shark.y))

  // 游动时在身后激起尾迹涟漪（幅度小、范围宽，柔和不刺眼）
  if (shark.speed > 0.15) {
    const power = 1.1 + shark.speed * 0.9
    const bx = shark.x - shark.face * shark.size * 0.5
    const by = shark.y + shark.size * 0.1
    disturb(bx, by, power, 5)
  }

  if (!orcaImg.complete || !orcaImg.naturalWidth) return

  const s = shark.size
  const bob = Math.sin(shark.hairPhase * 1.3) * 3
  const pitch = dist > 1 ? -(dy / dist) * 0.3 : 0
  const sway = Math.sin(shark.hairPhase * 2.2) * 0.04
  const breathe = 1 + Math.sin(shark.hairPhase * 1.3) * 0.02

  const ratio = orcaImg.naturalWidth / orcaImg.naturalHeight
  const h = s * breathe
  const w = h * ratio

  ctx.save()
  ctx.globalAlpha = 0.96
  ctx.translate(shark.x, shark.y + bob)
  ctx.scale(shark.face === 1 ? -1 : 1, 1)
  ctx.rotate(pitch + sway)
  ctx.drawImage(orcaImg, -w / 2, -h / 2, w, h)
  ctx.restore()
}

let rafId, envTimer
let tick = 0
function loop(now) {
  tick++
  propagate()
  renderWater(now)
  // 低分辨率水面放大（平滑）
  ctx.imageSmoothingEnabled = true
  ctx.imageSmoothingQuality = 'high'
  ctx.drawImage(lowCanvas, 0, 0, W, H)
  drawOrca(tick)
  rafId = requestAnimationFrame(loop)
}

onMounted(() => {
  ctx = canvas.value.getContext('2d')
  lowCanvas = document.createElement('canvas')
  lowCanvas.width = COLS
  lowCanvas.height = ROWS
  lowCtx = lowCanvas.getContext('2d')
  imgData = lowCtx.createImageData(COLS, ROWS)
  // 中心柔光（固定，复用）
  centerGlow = lowCtx.createRadialGradient(COLS * 0.5, ROWS * 0.5, 0, COLS * 0.5, ROWS * 0.5, COLS * 0.45)
  centerGlow.addColorStop(0, 'rgba(255, 255, 255, 0.07)')
  centerGlow.addColorStop(1, 'rgba(255, 255, 255, 0)')
  cur = new Float32Array(COLS * ROWS)
  prev = new Float32Array(COLS * ROWS)
  resize()

  shark.x = W * 0.3; shark.y = H * 0.6
  shark.lastMouseTime = performance.now()
  newSharkWanderTarget()

  rafId = requestAnimationFrame(loop)

  let lastMove = 0
  let lastX = -999, lastY = -999
  const onMove = (e) => {
    mouseX = e.clientX; mouseY = e.clientY
    shark.lastMouseTime = performance.now()
    const now = performance.now()
    const moved = Math.hypot(e.clientX - lastX, e.clientY - lastY)
    // 鼠标划过就激起涟漪（移动够远才触发，避免静止时狂刷）
    if (now - lastMove > 25 && moved > 3) {
      disturb(mouseX, mouseY, 4.6, 3.2)
      lastMove = now; lastX = e.clientX; lastY = e.clientY
    }
  }
  const onDown = (e) => {
    disturb(e.clientX, e.clientY, 11, 7)
    disturb(e.clientX + 14, e.clientY - 6, 6, 5)
  }
  const onResize = () => resize()
  window.addEventListener('mousemove', onMove)
  window.addEventListener('mousedown', onDown)
  window.addEventListener('resize', onResize)

  // 环境水波：时不时自己起点小涟漪，保证画面永远在动
  envTimer = setInterval(() => {
    disturb(Math.random() * W, Math.random() * H, 2.6, 2.2)
  }, 220)

  onUnmounted(() => {
    cancelAnimationFrame(rafId)
    clearInterval(envTimer)
    window.removeEventListener('mousemove', onMove)
    window.removeEventListener('mousedown', onDown)
    window.removeEventListener('resize', onResize)
  })
})
</script>

<style scoped>
.water-canvas {
  position: fixed;
  inset: 0;
  /* 不能为负值：否则会被 body 的深色背景盖住 */
  z-index: 0;
  pointer-events: none;
}
</style>
