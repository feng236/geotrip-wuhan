<template>
  <div class="login-page dot-grid">
    <!-- 左上角 Ren 标志性橙色 navigate 胶囊 -->
    <div class="login-nav-anchor">
      <NavigatePill label="菜单" :items="navItems" @select="onNavSelect" />
    </div>

    <div class="login-split">
      <!-- ==================== 左侧：波浪点阵字 + 账密登录盒 ==================== -->
      <section class="login-left">
        <div class="brand-wrap">
          <DottedBrandCanvas top-text="GEOTRIP" bottom-text="WUHAN" />
          <p class="brand-tagline">智迹·武汉 · 把想去的地方，排成每天的行程。</p>
        </div>

        <div class="auth-box px-card">
          <div class="auth-mode-tabs">
            <button
              type="button"
              class="px-pill-btn tab-pill"
              :class="authMode === 'login' ? 'px-pill-ink' : 'px-pill-white'"
              @click="authMode = 'login'"
            >
              账号登录
            </button>
            <button
              type="button"
              class="px-pill-btn tab-pill"
              :class="authMode === 'register' ? 'px-pill-yellow' : 'px-pill-white'"
              @click="authMode = 'register'"
            >
              新用户注册
            </button>
          </div>

          <el-form :model="form" label-position="top" size="default" @submit.prevent="handleSubmit">
            <el-form-item label="用户名">
              <el-input v-model="form.username" placeholder="请输入用户名" autocomplete="username" />
            </el-form-item>

            <el-form-item label="密码">
              <el-input v-model="form.password" type="password" placeholder="请输入密码" :autocomplete="authMode === 'login' ? 'current-password' : 'new-password'" show-password />
            </el-form-item>

            <el-form-item v-if="authMode === 'register'" label="显示昵称">
              <el-input v-model="form.nickname" placeholder="如：珞珈小行者" />
            </el-form-item>

            <button
              type="submit"
              class="px-pill-btn px-pill-orange submit-btn"
              :disabled="submitting"
            >
              {{ authMode === 'login' ? '进入武汉规划工作台 →' : '注册账号并进入工作台 →' }}
            </button>
          </el-form>

          <div class="auth-footer">
            <span class="guest-hint">不登录也能规划，登录后可保存到账号。</span>
            <button type="button" class="guest-link" @click="enterAsGuest">
              以游客身份继续
            </button>
          </div>
        </div>
      </section>

      <!-- ==================== 右侧：8 张武汉美景 3D 堆叠卡片墙 ==================== -->
      <section
        ref="rightStageRef"
        class="login-right"
        @wheel.prevent="onWheel"
        @touchstart.passive="onTouchStart"
        @touchmove.passive="onTouchMove"
        @touchend="touchStartY = null"
      >
        <div class="scenic-title-block">
          <div ref="eyebrowRef" class="scenic-eyebrow">{{ activeCard.eyebrow }}</div>
          <h2 ref="titleRef" class="scenic-title">{{ activeCard.title }}</h2>
          <p class="scenic-sub">{{ activeCard.subtitle }}</p>
        </div>

        <div class="stack-scale-wrap" :style="{ transform: `scale(${stackScale})` }">
          <div class="stack-wrapper">
            <div class="stack-plane">
              <div
                v-for="(card, idx) in scenicCards"
                :key="card.id"
                :ref="(el) => setCardRef(el, idx)"
                class="scenic-card"
                :class="{ 'is-front': getDepth(idx) === 0 }"
                :style="{ background: card.fallbackGradient }"
                @mouseenter="hoveredIdx = idx"
                @mouseleave="hoveredIdx === idx && (hoveredIdx = -1)"
              >
                <img
                  v-if="!brokenImgs[card.id]"
                  :src="card.imageUrl"
                  :alt="card.title"
                  class="scenic-img"
                  @error="brokenImgs[card.id] = true"
                />
                <div class="scenic-caption-badge">
                  <span class="px-mono badge-tag">{{ card.eyebrow.split('·')[0].trim() }}</span>
                  <span>{{ card.title }}</span>
                </div>
                <div class="card-shade"></div>
                <button
                  type="button"
                  class="card-hit-btn"
                  :aria-label="card.title"
                  @click="onCardClick(idx)"
                ></button>
              </div>
            </div>
          </div>
        </div>

        <div ref="floorShadowRef" class="floor-shadow"></div>

        <!-- 右侧竖排 SCROLL 与 8 个指示圆点 -->
        <div ref="pagerRef" class="pager">
          <div class="pager-scroll-col">
            <span>↑</span>
            <span class="pager-scroll-txt">SCROLL</span>
            <span>↓</span>
          </div>
          <div class="pager-dots">
            <button
              v-for="(card, idx) in scenicCards"
              :key="card.id"
              type="button"
              class="pager-dot"
              :class="{ active: idx === currentIdx }"
              :title="card.title"
              @click="jumpToCard(idx)"
            ></button>
          </div>
        </div>
      </section>
    </div>

    <!-- 全屏武汉风景鉴赏 Popup -->
    <div v-if="popupCard" class="popup-root" role="dialog" aria-modal="true">
      <div class="popup-backdrop" @click="popupCard = null"></div>
      <div class="popup-panel">
        <div class="popup-media" :style="{ background: popupCard.fallbackGradient }">
          <img
            v-if="!brokenImgs[popupCard.id]"
            :src="popupCard.imageUrl"
            :alt="popupCard.title"
            class="popup-img"
            @error="brokenImgs[popupCard.id] = true"
          />
          <div class="popup-info">
            <span class="px-mono popup-eyebrow">{{ popupCard.eyebrow }}</span>
            <h3>{{ popupCard.title }}</h3>
            <p>{{ popupCard.subtitle }}</p>
          </div>
        </div>
        <button type="button" class="popup-close" aria-label="关闭大图" @click="popupCard = null">×</button>
      </div>
    </div>

    <!-- 登录过场 Pixel Loader -->
    <PixelLoader :visible="showLoader" text="ENTERING WUHAN" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '../stores/authStore'
import { formatApiError } from '../api/http'
import { WUHAN_SCENIC_CARDS } from '../data/wuhanScenicCards'
import PixelLoader from '../components/common/PixelLoader.vue'
import NavigatePill from '../components/common/NavigatePill.vue'
import DottedBrandCanvas from '../components/common/DottedBrandCanvas.vue'

const router = useRouter()
const authStore = useAuthStore()

// ======================== 左侧登录状态 ========================
const authMode = ref('login')
const submitting = ref(false)
const showLoader = ref(false)
const form = reactive({
  username: localStorage.getItem('geotrip_last_username') || '',
  password: '',
  nickname: '',
})
let navTimer = null

const navItems = computed(() => [
  { key: 'login', label: '账号登录' },
  { key: 'register', label: '新用户注册' },
  { key: 'guest', label: '游客直接体验' },
])

function onNavSelect(item) {
  if (item.key === 'login') authMode.value = 'login'
  else if (item.key === 'register') authMode.value = 'register'
  else if (item.key === 'guest') enterAsGuest()
}

function proceedToWorkspace(message) {
  showLoader.value = true
  clearTimeout(navTimer)
  navTimer = setTimeout(() => {
    showLoader.value = false
    if (message) ElMessage.success(message)
    router.push('/')
  }, 850)
}

async function handleSubmit() {
  if (submitting.value || showLoader.value) return
  const cleanName = form.username.trim()
  if (!cleanName) {
    ElMessage.warning('请输入用户名')
    return
  }
  if (!form.password) {
    ElMessage.warning('请输入密码')
    return
  }
  if (authMode.value === 'register') {
    if (cleanName.length < 3 || cleanName.length > 64) {
      ElMessage.warning('注册用户名长度需在 3~64 位之间')
      return
    }
    if (form.password.length < 6 || form.password.length > 128) {
      ElMessage.warning('注册密码长度需在 6~128 位之间')
      return
    }
    if (form.nickname.trim().length > 64) {
      ElMessage.warning('昵称不能超过 64 个字符')
      return
    }
  }
  submitting.value = true
  try {
    if (authMode.value === 'login') {
      await authStore.login(cleanName, form.password)
      proceedToWorkspace('登录成功，欢迎来到智迹·武汉')
    } else {
      await authStore.register(cleanName, form.password, form.nickname.trim())
      proceedToWorkspace('注册成功，欢迎来到智迹·武汉')
    }
  } catch (error) {
    ElMessage.error(formatApiError(error, '无法连接账号服务，可选择免密体验'))
  } finally {
    submitting.value = false
  }
}

function enterAsGuest() {
  if (submitting.value || showLoader.value) return
  submitting.value = true
  authStore.loginAsGuest()
  proceedToWorkspace()
}

// ======================== 右侧 3D 武汉美景卡片栈 ========================
const scenicCards = WUHAN_SCENIC_CARDS
const N = scenicCards.length
const brokenImgs = reactive({})
const currentIdx = ref(0)
const hoveredIdx = ref(-1)
const popupCard = ref(null)
const stackScale = ref(1)

const rightStageRef = ref(null)
const eyebrowRef = ref(null)
const titleRef = ref(null)
const floorShadowRef = ref(null)
const pagerRef = ref(null)

const cardEls = []
function setCardRef(el, idx) {
  if (el) cardEls[idx] = el
}

const activeCard = computed(() => scenicCards[currentIdx.value])
const getDepth = (idx) => (idx - currentIdx.value + N) % N

let introDone = false
let atRest = true
let restTimer = null
let introTimer = null
let titleAnimations = []
let wheelAcc = 0
let touchStartY = null
let rafId = null
let lastTs = 0

const cardStates = scenicCards.map((_, i) => {
  const pose = computeTargetPose(i, false, true)
  return {
    animating: false,
    cur: { ...pose },
    vel: { y: 0, z: 0, scale: 0, rx: 0, opacity: 0 },
  }
})

function computeTargetPose(depth, hovered, resting) {
  const hoverLift = hovered && depth > 0 && resting ? -25 : 0
  return {
    y: -34 * depth + hoverLift,
    z: -40 * depth,
    scale: 1 - 0.035 * depth,
    rx: -5 * depth,
    opacity: depth > 10 ? 0 : 1,
  }
}

function applyCardDom(idx) {
  const el = cardEls[idx]
  if (!el) return
  const c = cardStates[idx]
  el.style.transform = `translateY(${c.cur.y}px) translateZ(${c.cur.z}px) scale(${c.cur.scale}) rotateX(${c.cur.rx}deg)`
  el.style.opacity = String(c.cur.opacity)
  if (!c.animating) {
    el.style.zIndex = String(N - getDepth(idx))
  }
}

function swapTitleAnimated(forward) {
  titleAnimations.forEach((animation) => animation.cancel())
  titleAnimations = []
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (reduced || !eyebrowRef.value || !titleRef.value) return
  const offset = forward ? 10 : -10
  titleAnimations = [eyebrowRef.value, titleRef.value].map((el) =>
    el.animate(
      [{ opacity: 0.65, transform: `translateY(${offset}px)` }, { opacity: 1, transform: 'translateY(0)' }],
      { duration: 220, easing: 'ease-out' }
    )
  )
}

function stepStack(delta) {
  if (!introDone || delta === 0 || popupCard.value) return
  const oldCurrent = currentIdx.value
  const forward = delta > 0
  const steps = Math.abs(delta)
  const nextCurrent = ((oldCurrent + delta) % N + N) % N
  if (nextCurrent === oldCurrent) return

  currentIdx.value = nextCurrent
  atRest = false
  clearTimeout(restTimer)
  restTimer = setTimeout(() => {
    atRest = true
  }, 1200)

  swapTitleAnimated(forward)

  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (reduced) {
    cardStates.forEach((c, idx) => {
      c.cur = computeTargetPose(getDepth(idx), false, true)
      applyCardDom(idx)
    })
    return
  }

  const movedSet = new Set()
  for (let s = 0; s < steps; s++) {
    movedSet.add(forward ? (oldCurrent + s) % N : ((oldCurrent - 1 - s) % N + N) % N)
  }

  movedSet.forEach((idx) => {
    const el = cardEls[idx]
    if (!el) return
    const c = cardStates[idx]
    const oldDepth = (idx - oldCurrent + N) % N
    const newDepth = (idx - nextCurrent + N) % N
    const oldPose = { ...c.cur }
    const newPose = computeTargetPose(newDepth, false, false)

    c.animating = true
    const oldZ = N - oldDepth
    const newZ = N - newDepth
    let anim

    if (forward) {
      el.style.zIndex = String(oldZ)
      anim = el.animate(
        [
          {
            offset: 0,
            transform: `translateY(${oldPose.y}px) translateZ(${oldPose.z}px) scale(${oldPose.scale}) rotateX(${oldPose.rx}deg)`,
            opacity: 1,
            zIndex: oldZ,
          },
          {
            offset: 0.35,
            transform: `translateY(800px) translateZ(${oldPose.z}px) scale(0.8) rotateX(${oldPose.rx}deg)`,
            opacity: 0,
            zIndex: oldZ,
          },
          {
            offset: 1,
            transform: `translateY(${newPose.y}px) translateZ(${newPose.z}px) scale(${newPose.scale}) rotateX(${newPose.rx}deg)`,
            opacity: 1,
            zIndex: newZ,
          },
        ],
        { duration: 650, easing: 'cubic-bezier(0.42, 0, 0.58, 1)' }
      )
    } else {
      el.style.zIndex = String(newZ)
      anim = el.animate(
        [
          {
            offset: 0,
            transform: `translateY(800px) translateZ(${newPose.z}px) scale(0.8) rotateX(${newPose.rx}deg)`,
            opacity: 0,
          },
          {
            offset: 1,
            transform: `translateY(${newPose.y}px) translateZ(${newPose.z}px) scale(${newPose.scale}) rotateX(${newPose.rx}deg)`,
            opacity: 1,
          },
        ],
        { duration: 500, easing: 'cubic-bezier(0, 0, 0.58, 1)' }
      )
    }

    anim.onfinish = () => {
      c.animating = false
      c.cur = { ...newPose }
      c.vel = { y: 0, z: 0, scale: 0, rx: 0, opacity: 0 }
      el.style.zIndex = String(newZ)
      applyCardDom(idx)
    }
  })
}

function stepSpring(ts) {
  const dt = Math.min(0.05, (lastTs ? ts - lastTs : 16.667) / 1000)
  lastTs = ts

  if (introDone) {
    const K = 180
    const D = 22
    const M = 0.9
    const h = dt / 2
    cardStates.forEach((c, idx) => {
      if (c.animating) return
      const depth = getDepth(idx)
      const tgt = computeTargetPose(depth, hoveredIdx.value === idx, atRest)
      for (let s = 0; s < 2; s++) {
        ;['y', 'z', 'scale', 'rx', 'opacity'].forEach((prop) => {
          const force = -K * (c.cur[prop] - tgt[prop]) - D * c.vel[prop]
          c.vel[prop] += (force / M) * h
          c.cur[prop] += c.vel[prop] * h
        })
      }
      applyCardDom(idx)
    })
  }
  rafId = requestAnimationFrame(stepSpring)
}

function onWheel(e) {
  if (!introDone || popupCard.value) return
  wheelAcc += e.deltaY
  while (Math.abs(wheelAcc) >= 130) {
    const dir = wheelAcc > 0 ? 1 : -1
    wheelAcc -= dir * 130
    stepStack(dir)
  }
}

function onTouchStart(e) {
  if (e.touches?.[0]) touchStartY = e.touches[0].clientY
}

function onTouchMove(e) {
  if (touchStartY === null || !introDone || popupCard.value) return
  const y = e.touches[0].clientY
  const diff = touchStartY - y
  if (Math.abs(diff) >= 50) {
    stepStack(diff > 0 ? 1 : -1)
    touchStartY = y
  }
}

function onCardClick(idx) {
  if (!introDone || popupCard.value) return
  const d = getDepth(idx)
  if (d === 0) popupCard.value = scenicCards[idx]
  else stepStack(d)
}

function jumpToCard(idx) {
  const d = getDepth(idx)
  if (d > 0) stepStack(d)
}

function updateScale() {
  const width = rightStageRef.value?.clientWidth || window.innerWidth
  stackScale.value = Math.max(0.40, Math.min(1.12, (width - 46) / 480))
}

function playStackIntro() {
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (reduced) {
    introDone = true
    cardStates.forEach((_, idx) => applyCardDom(idx))
    return
  }
  let maxFinish = 0
  cardStates.forEach((c, idx) => {
    const depth = getDepth(idx)
    const pose = computeTargetPose(depth, false, true)
    c.cur = { ...pose }
    const el = cardEls[idx]
    if (!el) return
    const delay = 180 + (N - 1 - depth) * 80
    maxFinish = Math.max(maxFinish, delay + 580)
    el.animate(
      [
        {
          opacity: 0,
          transform: `translateY(${pose.y + 420}px) translateZ(${pose.z}px) scale(${pose.scale * 0.86}) rotateX(${pose.rx - 14}deg)`,
        },
        {
          opacity: 1,
          transform: `translateY(${pose.y}px) translateZ(${pose.z}px) scale(${pose.scale}) rotateX(${pose.rx}deg)`,
        },
      ],
      { duration: 580, delay, easing: 'ease-out', fill: 'backwards' }
    )
    applyCardDom(idx)
  })
  pagerRef.value?.animate(
    [{ opacity: 0, transform: 'translateY(calc(-50% + 14px))' }, { opacity: 1, transform: 'translateY(-50%)' }],
    { duration: 650, delay: 750, easing: 'ease-out', fill: 'backwards' }
  )
  floorShadowRef.value?.animate(
    [{ opacity: 0 }, { opacity: 1 }],
    { duration: 650, delay: 850, easing: 'ease-out', fill: 'backwards' }
  )
  clearTimeout(introTimer)
  introTimer = setTimeout(() => {
    introDone = true
  }, maxFinish)
}

function onKeyDown(e) {
  if (e.key === 'Escape' && popupCard.value) popupCard.value = null
}

onMounted(() => {
  updateScale()
  window.addEventListener('resize', updateScale)
  window.addEventListener('keydown', onKeyDown)
  playStackIntro()
  rafId = requestAnimationFrame(stepSpring)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', updateScale)
  window.removeEventListener('keydown', onKeyDown)
  cancelAnimationFrame(rafId)
  clearTimeout(restTimer)
  clearTimeout(navTimer)
  clearTimeout(introTimer)
  titleAnimations.forEach((animation) => animation.cancel())
})
</script>

<style scoped>
.login-page {
  min-height: 100vh;
  width: 100%;
  position: relative;
  overflow: hidden;
}

.login-nav-anchor {
  position: fixed;
  top: clamp(14px, 2vw, 28px);
  left: clamp(14px, 2vw, 28px);
  z-index: 120;
}

.login-split {
  min-height: 100vh;
  width: min(100%, 1320px);
  margin: 0 auto;
  padding: 82px 28px 40px;
  display: grid;
  grid-template-columns: minmax(0, 0.95fr) minmax(0, 1.05fr);
  align-items: center;
  gap: clamp(58px, 8vw, 118px);
}

/* 左侧品牌点阵 + 登录表单 */
.login-left {
  min-width: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 20px;
}

.brand-wrap {
  width: 100%;
  max-width: 500px;
  display: flex;
  flex-direction: column;
  align-items: center;
}

.brand-tagline {
  margin: 6px 0 0;
  font-size: var(--text-body);
  font-weight: 400;
  color: var(--muted);
  letter-spacing: 0.04em;
  text-align: center;
}

.auth-box {
  width: 100%;
  max-width: 500px;
  padding: clamp(18px, 3vw, 32px);
}

.auth-mode-tabs {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
  margin-bottom: 16px;
}

.tab-pill {
  padding: 8px 12px;
  min-height: 42px;
  font-size: 1rem;
  border-width: 1px;
}

.submit-btn {
  width: 100%;
  padding: 11px 18px;
  font-size: var(--text-input);
  margin-top: 6px;
  min-height: 48px;
  border-width: 1px;
}

.auth-footer {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 2px dashed rgba(16, 34, 63, 0.16);
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 12px;
}

.guest-hint {
  font-size: var(--text-detail);
  color: var(--muted);
}

.auth-box :deep(.el-form-item__label) { font-size: var(--text-body); color: var(--ink); }
.auth-box :deep(.el-input__inner) { font-size: var(--text-input); }
.auth-box :deep(.el-input__wrapper) { min-height: 46px; border: 1px solid #8196ad !important; }
.auth-box :deep(.el-form-item) { margin-bottom: 18px; }

.guest-link {
  background: none;
  border: 0;
  color: var(--ink);
  font-weight: 700;
  font-size: var(--text-body);
  padding: 3px 0;
  cursor: pointer;
  text-decoration: underline;
}

/* 右侧 3D 武汉美景堆叠栈 */
.login-right {
  width: 100%;
  height: clamp(540px, 69vh, 680px);
  position: relative;
  perspective: 1000px;
  transform-style: preserve-3d;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  touch-action: none;
  isolation: isolate;
}

.scenic-title-block {
  position: absolute;
  top: clamp(24px, 5vh, 52px);
  left: 24px;
  right: 48px;
  text-align: center;
  pointer-events: none;
  z-index: 30;
}

.scenic-eyebrow {
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.24em;
  color: #5E6E8F;
  margin-bottom: 6px;
}

.scenic-title {
  margin: 0;
  font-size: clamp(22px, 2.3vw, 32px);
  font-weight: 800;
  letter-spacing: -0.02em;
  line-height: 1.15;
  color: var(--ink);
}

.scenic-sub {
  margin: 8px auto 0;
  max-width: 440px;
  font-size: var(--text-detail);
  color: var(--muted);
  font-weight: 500;
}

.stack-scale-wrap {
  transform-origin: center center;
  display: flex;
  align-items: flex-end;
  justify-content: center;
}

.stack-wrapper {
  width: 540px;
  height: 485px;
  margin-top: 48px;
  padding-bottom: 36px;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  position: relative;
  transform-style: preserve-3d;
}

.stack-plane {
  position: relative;
  width: 480px;
  height: 270px;
  transform: rotateX(18deg);
  transform-style: preserve-3d;
}

.scenic-card {
  position: absolute;
  left: 0;
  bottom: 0;
  width: 480px;
  height: 270px;
  border-radius: 24px;
  border: 3px solid var(--ink);
  overflow: hidden;
  transform-origin: bottom center;
  box-shadow: 0 25px 50px -12px rgba(16, 34, 63, 0.32);
  will-change: transform, opacity;
}

.scenic-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.scenic-caption-badge {
  position: absolute;
  left: 14px;
  bottom: 14px;
  background: rgba(255, 255, 255, 0.92);
  border: 2px solid var(--ink);
  border-radius: 9999px;
  padding: 4px 12px;
  font-size: 12px;
  font-weight: 700;
  color: var(--ink);
  display: inline-flex;
  align-items: center;
  gap: 8px;
  z-index: 2;
}

.badge-tag {
  font-size: 9px;
  padding: 2px 6px;
  border-radius: 9999px;
  background: var(--sun);
  color: var(--ink);
}

.card-shade {
  position: absolute;
  inset: 0;
  background: #000000;
  opacity: 0.28;
  transition: opacity 0.45s ease;
  pointer-events: none;
  z-index: 1;
}

.scenic-card.is-front .card-shade {
  opacity: 0;
}

.card-hit-btn {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  background: transparent;
  border: 0;
  cursor: pointer;
  z-index: 3;
}

.floor-shadow {
  position: absolute;
  bottom: 42px;
  left: 50%;
  transform: translateX(-50%);
  width: 260px;
  height: 16px;
  background: rgba(16, 34, 63, 0.22);
  filter: blur(36px);
  border-radius: 9999px;
  pointer-events: none;
}

.pager {
  position: absolute;
  right: 24px;
  top: 50%;
  transform: translateY(-50%);
  display: flex;
  align-items: center;
  gap: 10px;
  z-index: 40;
  user-select: none;
}

.pager-scroll-col {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 5px;
  color: #7d93b8;
  font-family: var(--px-font);
  font-size: 8px;
  pointer-events: none;
}

.pager-scroll-txt {
  font-size: 7px;
  writing-mode: vertical-rl;
  letter-spacing: 0.12em;
}

.pager-dots {
  display: flex;
  flex-direction: column;
  gap: 10px;
  align-items: center;
}

.pager-dot {
  width: 8px;
  height: 8px;
  padding: 0;
  border: 0;
  border-radius: 9999px;
  background: #b9cbe6;
  cursor: pointer;
  transition: transform 0.28s ease, background-color 0.28s ease;
}

.pager-dot.active {
  background: var(--ink);
  transform: scale(1.45);
}

/* 全屏大图 Popup */
.popup-root {
  position: fixed;
  inset: 0;
  z-index: 200;
}

.popup-backdrop {
  position: absolute;
  inset: 0;
  background: rgba(5, 12, 26, 0.78);
  backdrop-filter: blur(4px);
}

.popup-panel {
  position: fixed;
  top: 6vh;
  bottom: 6vh;
  left: 6vw;
  right: 6vw;
  border-radius: 20px;
  border: 3px solid #FFFFFF;
  background: #0b1830;
  overflow: hidden;
  animation: popupEnter 0.48s cubic-bezier(0.22, 1.15, 0.36, 1) both;
}

@keyframes popupEnter {
  from {
    opacity: 0;
    transform: translateY(36px) scale(0.92);
  }
  to {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}

.popup-media {
  width: 100%;
  height: 100%;
  position: relative;
}

.popup-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.popup-info {
  position: absolute;
  left: 24px;
  right: 24px;
  bottom: 24px;
  max-width: 560px;
  background: rgba(255, 255, 255, 0.94);
  border: 3px solid var(--ink);
  border-radius: 16px;
  padding: 14px 18px;
  color: var(--ink);
}

.popup-eyebrow {
  font-size: 10px;
  color: var(--accent);
}

.popup-info h3 {
  margin: 6px 0 4px;
  font-size: 20px;
}

.popup-info p {
  margin: 0;
  font-size: 13px;
  color: var(--muted);
}

.popup-close {
  position: absolute;
  top: 16px;
  right: 16px;
  width: 38px;
  height: 38px;
  border-radius: 9999px;
  background: rgba(16, 34, 63, 0.8);
  color: #FFFFFF;
  border: 2px solid #FFFFFF;
  font-size: 22px;
  cursor: pointer;
}

@media (max-width: 900px) {
  .login-page {
    overflow-y: auto;
  }
  .login-split {
    grid-template-columns: minmax(0, 1fr);
    max-width: 560px;
    gap: 18px;
    padding: 78px clamp(14px, 4vw, 24px) 20px;
  }
  .login-left,
  .login-right {
    width: 100%;
    min-height: auto;
    height: auto;
  }
  .login-right {
    min-height: 390px;
    padding-bottom: 16px;
  }
  .stack-wrapper {
    height: 380px;
    margin-top: 90px;
  }
}
</style>
