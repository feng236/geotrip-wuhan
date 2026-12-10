<template>
  <div ref="wrapRef" class="nav-pill-wrap" :class="{ inline: inlineMode }">
    <button
      type="button"
      class="nav-pill-btn"
      :class="{ compact: compact }"
      :aria-expanded="String(isOpen)"
      @click.stop="toggle"
    >
      {{ label }}
    </button>

    <div v-if="isOpen" ref="menuRef" class="nav-pill-menu" :class="{ compact: compact }">
      <button
        v-for="(item, idx) in items"
        :key="item.key || item.label"
        type="button"
        class="nav-pill-opt"
        :style="{ animationDelay: `${idx * 70}ms` }"
        @click="choose(item)"
      >
        {{ item.label }}
      </button>
    </div>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'

defineProps({
  label: { type: String, default: 'navigate' },
  items: { type: Array, default: () => [] },
  inlineMode: { type: Boolean, default: false },
  compact: { type: Boolean, default: false },
})

const emit = defineEmits(['select'])

const wrapRef = ref(null)
const menuRef = ref(null)
const isOpen = ref(false)

function toggle() {
  isOpen.value = !isOpen.value
}

function close() {
  isOpen.value = false
}

function choose(item) {
  close()
  emit('select', item)
}

function onDocClick(e) {
  if (isOpen.value && wrapRef.value && !wrapRef.value.contains(e.target)) {
    close()
  }
}

onMounted(() => document.addEventListener('click', onDocClick))
onBeforeUnmount(() => document.removeEventListener('click', onDocClick))
</script>

<style scoped>
.nav-pill-wrap {
  position: relative;
  display: inline-flex;
  flex-direction: column;
  align-items: flex-start;
  z-index: 120;
}

.nav-pill-btn {
  font-family: var(--sans-font);
  font-weight: 700;
  font-size: 20px;
  color: #0b1830;
  padding: 10px 26px;
  background: var(--accent);
  border: 3px solid var(--ink);
  border-radius: 9999px;
  cursor: pointer;
  transition: transform 0.2s ease, box-shadow 0.2s ease;
}
.nav-pill-btn.compact {
  font-size: 15px;
  padding: 6px 18px;
}
.nav-pill-btn:hover {
  transform: translate(-3px, -3px);
  box-shadow: 5px 5px 0 var(--ink);
}
.nav-pill-btn:active {
  transform: translate(0, 0);
  box-shadow: none;
}

.nav-pill-menu {
  position: absolute;
  top: calc(100% + 10px);
  left: 0;
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 8px;
  padding: 10px;
  min-width: 172px;
  background: rgba(255, 255, 255, 0.98);
  border: 2.5px solid var(--ink);
  border-radius: 18px;
  box-shadow: 4px 5px 0 rgba(16, 34, 63, 0.22);
  animation: navMenuDrop 0.28s cubic-bezier(0.2, 1.2, 0.4, 1) both;
}

.nav-pill-opt {
  font-family: var(--sans-font);
  font-weight: 700;
  font-size: 16px;
  color: var(--ink);
  width: 100%;
  text-align: left;
  padding: 8px 18px;
  background: var(--sun);
  border: 2.5px solid var(--ink);
  border-radius: 9999px;
  white-space: nowrap;
  cursor: pointer;
  box-shadow: 2px 2px 0 rgba(16, 34, 63, 0.16);
  transition: transform 0.18s ease, box-shadow 0.18s ease;
  animation: navOptIn 0.24s ease-out both;
}
.compact .nav-pill-opt,
.nav-pill-menu.compact .nav-pill-opt {
  font-size: 14px;
  padding: 6px 16px;
}
.nav-pill-opt:hover {
  transform: translateY(-3px);
  box-shadow: 5px 5px 0 var(--ink);
}

@keyframes navMenuDrop {
  from {
    opacity: 0;
    transform: translateY(-16px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

@keyframes navOptIn {
  from {
    opacity: 0;
    transform: translateY(-12px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

@media (max-width: 819px) {
  .nav-pill-btn {
    font-size: 16px;
    padding: 7px 20px;
  }
  .nav-pill-opt {
    font-size: 14px;
    padding: 6px 16px;
  }
}
</style>
