<script setup>
import { ref, computed } from 'vue'
import { usePlayerStore } from '../stores/player'
import { useUIStore } from '../stores/ui'

const playerStore = usePlayerStore()
const uiStore = useUIStore()

const emit = defineEmits([
  'play-pause',
  'prev',
  'next',
  'shuffle',
  'repeat',
  'seek',
  'favorite',
  'hq',
  'playlist-toggle',
  'cover-click',
  'title-click',
  'find-similar',
])

const props = defineProps({
  isPlaying: Boolean,
  currentTime: { type: Number, default: 0 },
  duration: { type: Number, default: 0 },
  title: { type: String, default: 'Search or pick a piece above' },
  composer: { type: String, default: '' },
  tempo: { type: String, default: '' },
  keySignature: { type: String, default: '' },
  timeSignature: { type: String, default: '' },
  coverSrc: { type: String, default: '' },
  coverLoaded: Boolean,
  coverLoading: Boolean,
  isFavorite: Boolean,
  hqMode: Boolean,
  hqRendering: Boolean,
  hqLabel: { type: String, default: 'HQ' },
  hqActive: Boolean,
  playDisabled: Boolean,
  seekDisabled: Boolean,
  shuffleOn: Boolean,
  repeatMode: { type: String, default: 'off' },
  upNextText: { type: String, default: '' },
})

function formatTime(s) {
  if (!s || isNaN(s)) return '0:00'
  const m = Math.floor(s / 60)
  const sec = Math.floor(s % 60)
  return `${m}:${sec.toString().padStart(2, '0')}`
}

const currentTimeStr = computed(() => formatTime(props.currentTime))
const totalTimeStr = computed(() => formatTime(props.duration))

function onSeekInput(e) {
  emit('seek', Number(e.target.value))
}

const repeatClass = computed(() => {
  if (props.repeatMode === 'all') return 'active'
  if (props.repeatMode === 'one') return 'active-one'
  return ''
})
</script>

<template>
  <footer id="now-playing-bar">
    <div class="np-left">
      <div id="cover-thumb-wrapper" @click="$emit('cover-click')">
        <img id="cover-thumb" :src="coverSrc" alt="" :class="{ loaded: coverLoaded }" />
        <div id="cover-loading" :class="{ active: coverLoading }">Generating...</div>
      </div>
      <div class="np-info">
        <span id="meta-title" style="cursor:pointer" @click="$emit('title-click')">{{ title }}</span>
        <span v-if="composer" class="np-composer">{{ composer }}</span>
        <span id="np-up-next" class="np-up-next">{{ upNextText }}</span>
      </div>
    </div>
    <div class="np-center">
      <div class="np-transport">
        <button
          id="shuffle-btn"
          title="Shuffle"
          :class="{ active: shuffleOn }"
          @click="$emit('shuffle')"
        ><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="16 3 21 3 21 8"/><line x1="4" y1="20" x2="21" y2="3"/><polyline points="21 16 21 21 16 21"/><line x1="15" y1="15" x2="21" y2="21"/><line x1="4" y1="4" x2="9" y2="9"/></svg></button>
        <button id="prev-btn" title="Previous" @click="$emit('prev')"><svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><path d="M6 6h2v12H6zm3.5 6l8.5 6V6z"/></svg></button>
        <button
          id="play-btn"
          :disabled="playDisabled"
          title="Play/Pause"
          @click="$emit('play-pause')"
        ><svg v-if="!isPlaying" width="18" height="18" viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg><svg v-else width="18" height="18" viewBox="0 0 24 24" fill="currentColor"><path d="M6 4h4v16H6zM14 4h4v16h-4z"/></svg></button>
        <button id="next-btn" title="Next" @click="$emit('next')"><svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><path d="M6 18l8.5-6L6 6v12zM16 6v12h2V6h-2z"/></svg></button>
        <button
          id="repeat-btn"
          title="Repeat"
          :class="repeatClass"
          @click="$emit('repeat')"
        ><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="17 1 21 5 17 9"/><path d="M3 11V9a4 4 0 0 1 4-4h14"/><polyline points="7 23 3 19 7 15"/><path d="M21 13v2a4 4 0 0 1-4 4H3"/></svg></button>
      </div>
      <div class="np-seek">
        <span id="time-current">{{ currentTimeStr }}</span>
        <input
          type="range"
          id="seek-bar"
          min="0"
          :max="Math.ceil(duration) || 100"
          :value="currentTime"
          step="0.1"
          :disabled="seekDisabled"
          @input="onSeekInput"
        />
        <span id="time-total">{{ totalTimeStr }}</span>
      </div>
    </div>
    <div class="np-right">
      <button
        id="fav-btn"
        title="Add to Favorites"
        @click="$emit('favorite')"
        v-html="isFavorite ? '&#9829;' : '&#9825;'"
      ></button>
      <button
        id="similar-btn"
        title="Find Similar"
        :disabled="!title || title === 'Search or pick a piece above'"
        @click="$emit('find-similar')"
      >Similar</button>
      <button
        id="hq-btn"
        title="High Quality Render"
        :disabled="hqRendering"
        :style="hqActive ? { background: 'var(--accent)', color: 'var(--bg)' } : (hqRendering ? { background: 'var(--border)', color: 'var(--text)' } : {})"
        @click="$emit('hq')"
      >{{ hqLabel }}</button>
      <button id="playlist-btn" title="Playlist" @click="$emit('playlist-toggle')">&#9776;</button>
      <span id="meta-tempo">{{ tempo }}</span>
      <span id="meta-key">{{ keySignature }}</span>
      <span id="meta-time-sig">{{ timeSignature }}</span>
    </div>
  </footer>
</template>
