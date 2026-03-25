<script setup>
import { ref, computed, watch } from 'vue'
import { useUIStore } from '../stores/ui'
import { usePlayerStore } from '../stores/player'

const uiStore = useUIStore()
const playerStore = usePlayerStore()

const emit = defineEmits([
  'search',
  'upload',
  'back',
  'library',
  'map',
  'speed-change',
  'volume-change',
  'instrument-change',
  'style-change',
  'settings',
])

const props = defineProps({
  showBack: Boolean,
  searchDisabled: Boolean,
  instrumentDisabled: Boolean,
})

const searchQuery = defineModel('searchQuery', { type: String, default: '' })

const speed = ref(100)
const volume = ref(uiStore.settings.defaultVolume || 80)
const instrument = ref('-1')
const style = ref('oil_painting')
const aiProvider = ref('openai')

const speedLabel = computed(() => `${(speed.value / 100).toFixed(1)}x`)
const volumeLabel = computed(() => `${volume.value}%`)

const speedMax = computed(() => (uiStore.settings.maxSpeed || 3) * 100)
const volumeMax = computed(() => uiStore.settings.maxVolume || 200)

function onSearch() {
  emit('search', searchQuery.value.trim())
}

function onSearchKeydown(e) {
  if (e.key === 'Enter') onSearch()
}

function onFileChange(e) {
  const file = e.target.files[0]
  if (file) emit('upload', file)
  e.target.value = ''
}

function onSpeedInput() {
  emit('speed-change', speed.value)
}

function onVolumeInput() {
  emit('volume-change', volume.value)
}

function onInstrumentChange() {
  emit('instrument-change', Number(instrument.value))
}

function onStyleChange() {
  emit('style-change', style.value)
}

function toggleTheme() {
  uiStore.toggleTheme()
}

// Expose refs so App.vue can read/set them
defineExpose({ speed, volume, instrument, style, aiProvider })
</script>

<template>
  <header id="top-bar">
    <div class="bar-row">
      <div class="search-group">
        <input
          type="text"
          id="search-input"
          v-model="searchQuery"
          placeholder="Search: Bach BWV 846, Moonlight Sonata..."
          @keydown="onSearchKeydown"
        />
        <button id="search-btn" :disabled="searchDisabled" @click="onSearch">
          {{ searchDisabled ? 'Searching...' : 'Search' }}
        </button>
        <label class="upload-btn" for="file-input">
          Upload
          <input
            type="file"
            id="file-input"
            accept=".mid,.midi,.wav,.mp3"
            hidden
            @change="onFileChange"
          />
        </label>
        <button
          id="back-btn"
          :class="{ hidden: !showBack }"
          title="Back to browse"
          @click="$emit('back')"
        ><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="19" y1="12" x2="5" y2="12"/><polyline points="12 19 5 12 12 5"/></svg> Back</button>
        <button id="library-btn" title="Browse Library" @click="$emit('library')"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg> Library</button>
        <button id="map-btn" title="Music Map" @click="$emit('map')"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6"/><line x1="8" y1="2" x2="8" y2="18"/><line x1="16" y1="6" x2="16" y2="22"/></svg> Map</button>
      </div>
    </div>
    <div class="bar-row bar-row-2">
      <label class="slider-control" title="Speed">
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
        <input
          type="range"
          id="speed-slider"
          min="10"
          :max="speedMax"
          v-model.number="speed"
          @input="onSpeedInput"
        />
        <span id="speed-label">{{ speedLabel }}</span>
      </label>
      <label class="slider-control" title="Volume">
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/></svg>
        <input
          type="range"
          id="volume-slider"
          min="0"
          :max="volumeMax"
          v-model.number="volume"
          @input="onVolumeInput"
        />
        <span id="volume-label">{{ volumeLabel }}</span>
      </label>
      <select
        id="instrument-select"
        title="Instrument"
        v-model="instrument"
        :disabled="instrumentDisabled"
        @change="onInstrumentChange"
      >
        <option value="-1" selected>Original</option>
        <optgroup label="Piano">
          <option value="0">Acoustic Grand Piano</option>
          <option value="1">Bright Acoustic Piano</option>
          <option value="6">Harpsichord</option>
        </optgroup>
        <optgroup label="Strings">
          <option value="40">Violin</option>
          <option value="42">Cello</option>
          <option value="24">Acoustic Guitar</option>
        </optgroup>
        <optgroup label="Winds">
          <option value="73">Flute</option>
          <option value="71">Clarinet</option>
          <option value="68">Oboe</option>
        </optgroup>
        <optgroup label="Synth">
          <option value="80">Lead (square)</option>
          <option value="88">Pad (new age)</option>
        </optgroup>
      </select>
      <select
        id="style-select"
        title="Cover Art Style"
        v-model="style"
        @change="onStyleChange"
      >
        <option value="oil_painting">Oil Painting</option>
        <option value="watercolor">Watercolor</option>
        <option value="cyberpunk">Cyberpunk</option>
        <option value="minimal">Minimal</option>
        <option value="impressionist">Impressionist</option>
        <option value="fantasy">Fantasy</option>
      </select>
      <input type="hidden" v-model="aiProvider" />
      <span class="spacer"></span>
      <button id="theme-toggle" title="Toggle theme" @click="toggleTheme"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg></button>
      <button id="settings-btn" title="Settings" @click="$emit('settings')"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg></button>
    </div>
  </header>
</template>
