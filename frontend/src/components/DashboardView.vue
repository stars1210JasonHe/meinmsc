<script setup>
import { ref, onMounted, onUnmounted, watch, nextTick } from 'vue'
import { useUIStore } from '../stores/ui'
import { usePlayerStore } from '../stores/player'
import { getPlayer } from '../lib/player'
import { PianoRoll } from '../lib/piano-roll'
import { Keyboard } from '../lib/keyboard'
import { getWaveform } from '../lib/waveform'
import { CoverFX } from '../lib/cover-fx'
import { SheetMusic } from '../lib/sheet-music'

const uiStore = useUIStore()
const playerStore = usePlayerStore()

const emit = defineEmits(['track-mute', 'toggle-notation'])

const props = defineProps({
  currentData: Object,
  viewMode: { type: String, default: 'pianoroll' },
  notationLoading: Boolean,
  notationError: String,
})

// Template refs
const coverGlCanvas = ref(null)
const pianoRollCanvas = ref(null)
const sheetMusicContainer = ref(null)
const keyboardContainer = ref(null)
const waveformCanvas = ref(null)

const keyboardMinimized = ref(false)

let coverFxReady = false
let resizeHandler = null

function initVisualizers() {
  if (keyboardContainer.value) Keyboard.create(keyboardContainer.value)
  if (pianoRollCanvas.value) PianoRoll.init(pianoRollCanvas.value)
  const Waveform = getWaveform()
  if (waveformCanvas.value) Waveform.init(waveformCanvas.value)
  if (!coverFxReady && coverGlCanvas.value) {
    CoverFX.init(coverGlCanvas.value)
    coverFxReady = true
  }
}

function handleResize() {
  if (keyboardContainer.value) Keyboard.create(keyboardContainer.value)
  PianoRoll.resize()
  if (uiStore.viewMode === 'notation' && SheetMusic.isLoaded()) {
    SheetMusic.resize()
  }
}

function toggleKeyboard() {
  keyboardMinimized.value = !keyboardMinimized.value
}

onMounted(() => {
  initVisualizers()
  resizeHandler = handleResize
  window.addEventListener('resize', resizeHandler)
})

onUnmounted(() => {
  if (resizeHandler) window.removeEventListener('resize', resizeHandler)
})

// Expose so parent can call initVisualizers when switching to dashboard
defineExpose({
  initVisualizers,
  handleResize,
  get sheetMusicContainer() { return sheetMusicContainer.value },
  get pianoRollCanvas() { return pianoRollCanvas.value },
  get coverGlCanvas() { return coverGlCanvas.value },
  get keyboardContainer() { return keyboardContainer.value },
})
</script>

<template>
  <main id="dashboard">
    <!-- Cover image background layer (CSS fallback) -->
    <div id="cover-bg"></div>
    <!-- Ghost text overlay -->
    <div id="ghost-info">
      <div id="ghost-title"></div>
      <div id="ghost-detail"></div>
    </div>
    <canvas id="cover-gl" ref="coverGlCanvas"></canvas>
    <div id="piano-roll-container">
      <canvas
        id="piano-roll"
        ref="pianoRollCanvas"
        :style="{ display: uiStore.viewMode === 'notation' ? 'none' : '' }"
      ></canvas>
      <div
        id="sheet-music-container"
        ref="sheetMusicContainer"
        :class="{ hidden: uiStore.viewMode !== 'notation' }"
      ></div>
      <button
        id="notation-toggle"
        class="notation-toggle"
        :class="{ hidden: !currentData }"
        title="Toggle notation (N)"
        @click="$emit('toggle-notation')"
        v-html="uiStore.viewMode === 'notation' ? '&#127929;' : '&#9834;'"
      ></button>
      <div
        id="notation-loading"
        class="notation-loading"
        :class="{ hidden: !notationLoading }"
      >Loading notation...</div>
      <div
        id="notation-error"
        class="notation-error"
        :class="{ hidden: !notationError }"
      >{{ notationError }}</div>
    </div>
    <div id="keyboard-wrapper" :class="{ minimized: keyboardMinimized }">
      <button id="keyboard-toggle" title="Hide/Show Keyboard" @click="toggleKeyboard">&#9650;</button>
      <div id="keyboard-container" ref="keyboardContainer"></div>
    </div>
    <div id="track-mixer" :class="{ hidden: !currentData || !currentData.tracks || currentData.tracks.length <= 1 }">
      <template v-if="currentData && currentData.tracks && currentData.tracks.length > 1">
        <div v-for="t in currentData.tracks" :key="t.track" class="track-item">
          <span class="track-color" :style="{ background: t.color }"></span>
          <span class="track-name" :title="t.instrument">{{ t.instrument }}</span>
          <button
            class="track-mute"
            :class="{ muted: t._muted }"
            @click="$emit('track-mute', t.track)"
            title="Mute"
          >M</button>
        </div>
      </template>
    </div>
    <slot name="playlist"></slot>
    <div id="waveform-container">
      <canvas id="waveform" ref="waveformCanvas"></canvas>
    </div>
  </main>
</template>
