<script setup>
import { ref, watch, nextTick } from 'vue'

const emit = defineEmits(['play-piece', 'close'])

const props = defineProps({
  visible: Boolean,
  currentPieceId: String,
  currentTime: { type: Number, default: 0 },
  duration: { type: Number, default: 0 },
  isPlaying: Boolean,
})

const playlists = ref([])
const currentPlaylistId = ref(null)
const playlistData = ref([])
const showNewInput = ref(false)
const newPlaylistName = ref('')
const newInputRef = ref(null)

async function loadPlaylists() {
  try {
    const res = await fetch('/api/playlists')
    playlists.value = await res.json()
  } catch (e) {
    /* silent */
  }
}

async function onSelectChange() {
  if (currentPlaylistId.value) {
    await renderPlaylistItems()
  } else {
    playlistData.value = []
  }
}

async function renderPlaylistItems() {
  if (!currentPlaylistId.value) return
  try {
    const res = await fetch(`/api/playlists/${currentPlaylistId.value}`)
    playlistData.value = await res.json()
  } catch (e) {
    /* silent */
  }
}

async function createPlaylist() {
  const name = newPlaylistName.value.trim()
  if (name) {
    await fetch('/api/playlists', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name }),
    })
    await loadPlaylists()
  }
  showNewInput.value = false
  newPlaylistName.value = ''
}

function startNewPlaylist() {
  if (showNewInput.value) {
    if (newInputRef.value) newInputRef.value.focus()
    return
  }
  showNewInput.value = true
  nextTick(() => {
    if (newInputRef.value) newInputRef.value.focus()
  })
}

function onNewKeydown(e) {
  if (e.key === 'Enter') createPlaylist()
  if (e.key === 'Escape') {
    showNewInput.value = false
    newPlaylistName.value = ''
  }
}

async function addCurrentPiece(pieceId) {
  if (!pieceId || !currentPlaylistId.value) return
  await fetch(`/api/playlists/${currentPlaylistId.value}/add`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ piece_id: pieceId }),
  })
  await renderPlaylistItems()
}

async function removeItem(pieceId) {
  if (!currentPlaylistId.value) return
  await fetch(`/api/playlists/${currentPlaylistId.value}/remove`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ piece_id: pieceId }),
  })
  await renderPlaylistItems()
}

function playItem(pieceId) {
  emit('play-piece', pieceId)
}

function formatTime(s) {
  if (!s || isNaN(s)) return '0:00'
  const m = Math.floor(s / 60)
  const sec = Math.floor(s % 60)
  return `${m}:${sec.toString().padStart(2, '0')}`
}

function progressWidth(piece) {
  if (piece.id !== props.currentPieceId) return '0%'
  if (!props.duration) return '0%'
  return `${(props.currentTime / props.duration) * 100}%`
}

// Expose for parent
defineExpose({
  loadPlaylists,
  renderPlaylistItems,
  addCurrentPiece,
  get currentPlaylistId() { return currentPlaylistId.value },
  set currentPlaylistId(v) { currentPlaylistId.value = v },
  get playlistData() { return playlistData.value },
})
</script>

<template>
  <div id="playlist-panel" :class="{ hidden: !visible }">
    <div id="playlist-header">
      <input
        v-if="showNewInput"
        ref="newInputRef"
        v-model="newPlaylistName"
        placeholder="Playlist name..."
        style="padding:3px 6px;font-size:12px;border:1px solid var(--accent);border-radius:4px;background:var(--surface2);color:var(--text);width:120px;"
        @keydown="onNewKeydown"
        @blur="createPlaylist"
      />
      <select id="playlist-select" v-model="currentPlaylistId" @change="onSelectChange">
        <option :value="null">-- Select Playlist --</option>
        <option v-for="pl in playlists" :key="pl.id" :value="pl.id">
          {{ pl.name }} ({{ pl.item_count }})
        </option>
      </select>
      <button id="playlist-add-current" title="Add current piece" @click="addCurrentPiece(currentPieceId)">+</button>
      <button id="playlist-new" title="New playlist" @click="startNewPlaylist">New</button>
      <button id="playlist-toggle-panel" title="Hide" @click="$emit('close')">&#9660;</button>
    </div>
    <div id="playlist-items">
      <div
        v-for="(p, i) in playlistData"
        :key="p.id"
        class="playlist-item"
        :class="{ active: p.id === currentPieceId, 'now-playing': p.id === currentPieceId && isPlaying }"
        :data-id="p.id"
        @click="playItem(p.id)"
      >
        <span class="pi-num">{{ i + 1 }}</span>
        <span class="pi-title">{{ p.title }}</span>
        <span class="pi-dur">{{ formatTime(p.duration) }}</span>
        <button class="pi-remove" title="Remove" @click.stop="removeItem(p.id)">&times;</button>
        <div class="pi-progress" :style="{ width: progressWidth(p) }"></div>
      </div>
    </div>
  </div>
</template>
