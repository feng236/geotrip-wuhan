import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { WUHAN_SCENIC_CARDS } from '../data/presets'

export function useScenicGallery() {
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
  const touchStartY = ref(null)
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
    if (e.touches?.[0]) touchStartY.value = e.touches[0].clientY
  }

  function onTouchMove(e) {
    if (touchStartY.value === null || !introDone || popupCard.value) return
    const y = e.touches[0].clientY
    const diff = touchStartY.value - y
    if (Math.abs(diff) >= 50) {
      stepStack(diff > 0 ? 1 : -1)
      touchStartY.value = y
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
    clearTimeout(introTimer)
    titleAnimations.forEach((animation) => animation.cancel())
  })

  return {
    scenicCards, brokenImgs, currentIdx, hoveredIdx, popupCard, stackScale,
    rightStageRef, eyebrowRef, titleRef, floorShadowRef, pagerRef, setCardRef,
    activeCard, getDepth, touchStartY, onWheel, onTouchStart, onTouchMove, onCardClick,
    jumpToCard,
  }
}
