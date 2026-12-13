<template>
  <div class="login-page dot-grid">

    <div class="login-nav-anchor">
      <NavigatePill label="菜单" :items="navItems" @select="onNavSelect" />
    </div>

    <div class="login-split">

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

    <PixelLoader :visible="showLoader" text="ENTERING WUHAN" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '../stores/authStore'
import { formatApiError } from '../api/http'
import { useScenicGallery } from './useScenicGallery'
import PixelLoader from '../components/common/PixelLoader.vue'
import NavigatePill from '../components/common/NavigatePill.vue'
import DottedBrandCanvas from '../components/common/DottedBrandCanvas.vue'

const router = useRouter()
const authStore = useAuthStore()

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

const {
  scenicCards, brokenImgs, currentIdx, hoveredIdx, popupCard, stackScale,
  rightStageRef, eyebrowRef, titleRef, floorShadowRef, pagerRef, setCardRef,
  activeCard, getDepth, touchStartY, onWheel, onTouchStart, onTouchMove, onCardClick,
  jumpToCard,
} = useScenicGallery()

onBeforeUnmount(() => clearTimeout(navTimer))
</script>

<style scoped src="./LoginView.css"></style>
