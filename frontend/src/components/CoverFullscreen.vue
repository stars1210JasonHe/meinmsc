<script setup>
import { ref } from 'vue'

const emit = defineEmits(['close'])

const props = defineProps({
  visible: Boolean,
  src: { type: String, default: '' },
  title: { type: String, default: 'art' },
})

const zoom = ref(1)

function zoomIn(e) {
  e.stopPropagation()
  zoom.value = Math.min(zoom.value + 0.5, 5)
}

function zoomOut(e) {
  e.stopPropagation()
  zoom.value = Math.max(zoom.value - 0.5, 0.5)
}

function zoomReset(e) {
  e.stopPropagation()
  zoom.value = 1
}

function saveImage(e) {
  e.stopPropagation()
  const a = document.createElement('a')
  a.href = props.src
  a.download = `cover_${(props.title || 'art').replace(/\s+/g, '_')}.png`
  a.click()
}

function onOverlayClick(e) {
  if (e.target === e.currentTarget) emit('close')
}

function resetZoom() {
  zoom.value = 1
}

defineExpose({ resetZoom })
</script>

<template>
  <div
    id="cover-fullscreen"
    class="modal"
    :class="{ hidden: !visible }"
    @click="onOverlayClick"
  >
    <img
      id="cover-full-img"
      :src="src"
      alt="Cover Art"
      :style="{ transform: `scale(${zoom})` }"
      :class="{ zoomed: zoom > 1 }"
    />
    <div id="cover-controls">
      <button id="cover-zoom-in" title="Zoom in" @click="zoomIn">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/><line x1="11" y1="8" x2="11" y2="14"/><line x1="8" y1="11" x2="14" y2="11"/></svg>
      </button>
      <button id="cover-zoom-out" title="Zoom out" @click="zoomOut">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/><line x1="8" y1="11" x2="14" y2="11"/></svg>
      </button>
      <button id="cover-zoom-reset" title="Reset zoom" @click="zoomReset">1:1</button>
      <button id="cover-save" title="Save image" @click="saveImage">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
        Save
      </button>
    </div>
    <button id="cover-full-close" @click="$emit('close')">&times;</button>
  </div>
</template>
