<script setup>
import { ref, reactive, computed, watch, onMounted, onUnmounted, nextTick } from 'vue'
import { useUIStore } from './stores/ui'
import { usePlayerStore } from './stores/player'
import { getPlayer } from './lib/player'
import { getWaveform } from './lib/waveform'
import { PianoRoll } from './lib/piano-roll'
import { Keyboard } from './lib/keyboard'
import { CoverFX } from './lib/cover-fx'
import { SheetMusic } from './lib/sheet-music'

import TopBar from './components/TopBar.vue'
import BrowsePanel from './components/BrowsePanel.vue'
import DashboardView from './components/DashboardView.vue'
import NowPlayingBar from './components/NowPlayingBar.vue'
import LibraryBrowser from './components/LibraryBrowser.vue'
import PlaylistPanel from './components/PlaylistPanel.vue'
import SettingsModal from './components/SettingsModal.vue'
import SearchResultsModal from './components/SearchResultsModal.vue'
import CoverFullscreen from './components/CoverFullscreen.vue'
import MapExplorer from './components/MapExplorer.vue'

const uiStore = useUIStore()
const playerStore = usePlayerStore()

// --- Template refs ---
const topBarRef = ref(null)
const browsePanelRef = ref(null)
const dashboardRef = ref(null)
const playlistPanelRef = ref(null)
const coverFullscreenRef = ref(null)
const libraryBrowserRef = ref(null)

// --- Core state ---
const currentData = ref(null)
const currentComposer = ref('')
const lastUserMood = ref('')
let coverGenId = 0
let bgGenId = 0

// --- UI state ---
const searchQuery = ref('')
const libraryInitQuery = ref('')
const libraryPreloadPieces = ref([])
const searchDisabled = ref(false)
const instrumentDisabled = ref(false)

// Transport state
const isPlaying = ref(false)
const currentTime = ref(0)

// HQ state
const hqMode = ref(false)
let hqAudio = null
let hqAnimFrame = null
let hqResumeTime = 0
let hqWasActive = false
const hqRendering = ref(false)
const hqLabel = ref('HQ')

// Notation state
let notationAbort = null
const notationError = ref('')

// Cover state
const coverSrc = ref('')
const coverLoaded = ref(false)
const coverLoading = ref(false)
const showCoverFullscreen = ref(false)

// Favorites
let favPlaylistId = null
const isFavorite = ref(false)

// Playlist
const showPlaylist = ref(false)

// Similar pieces
const similarResults = ref([])
const similarLoading = ref(false)
const showSimilar = ref(false)

// Search results modal
const showSearchResults = ref(false)
const searchCandidates = ref([])

// Ghost text
const ghostTitle = ref('')
const ghostDetail = ref('')

// Crossfade
let crossfadeDuration = 0

// Up Next text
const upNextText = ref('')

// --- Computed ---
const metaTitle = computed(() => currentData.value?.meta?.title || 'Search or pick a piece above')
const metaTempo = computed(() => currentData.value ? `${currentData.value.meta.tempo} BPM` : '')
const metaKey = computed(() => currentData.value?.meta?.keySignature || '')
const metaTimeSig = computed(() => {
  const ts = currentData.value?.meta?.timeSignature
  return ts ? ts.join('/') : ''
})
const duration = computed(() => currentData.value?.meta?.duration || 0)

// -------------------------------------------------------------------
// Player lazy init helper
// -------------------------------------------------------------------
let _player = null
function Player() {
  if (!_player) _player = getPlayer()
  return _player
}

let _waveform = null
function Waveform() {
  if (!_waveform) _waveform = getWaveform()
  return _waveform
}

// -------------------------------------------------------------------
// Show Dashboard / Browse
// -------------------------------------------------------------------
function showDashboard() {
  uiStore.showDashboard = true
  stopHQ()
  nextTick(() => {
    if (dashboardRef.value) dashboardRef.value.initVisualizers()
    if (playlistPanelRef.value) playlistPanelRef.value.loadPlaylists()
    // Canvas needs layout to be finalized before correct sizing
    requestAnimationFrame(() => {
      if (dashboardRef.value) dashboardRef.value.handleResize()
    })
  })
}

function showBrowse() {
  Player().pause()
  isPlaying.value = false
  stopHQ()
  uiStore.showDashboard = false
  nextTick(() => {
    if (browsePanelRef.value) browsePanelRef.value.loadRecentPlayed()
  })
}

function resumeDashboard() {
  if (currentData.value) {
    showDashboard()
    // Resume playback if it was paused by showBrowse
    if (!isPlaying.value) {
      onPlayPause()
    }
  }
}

// -------------------------------------------------------------------
// Map Explorer
// -------------------------------------------------------------------
function showMap() {
  uiStore.showMap = true
}

async function onMapPlayPiece(composerName) {
  uiStore.showMap = false
  try {
    // Pick a random piece by this composer directly
    const res = await fetch(`/api/midi/library/search?q=${encodeURIComponent(composerName)}&limit=20&sort=random`)
    if (!res.ok) throw new Error('Not found')
    const data = await res.json()
    if (data.pieces && data.pieces.length > 0) {
      const pick = data.pieces[Math.floor(Math.random() * data.pieces.length)]
      playPieceById(pick.id)
    } else {
      doSearch(composerName)
    }
  } catch (e) {
    doSearch(composerName)
  }
}

function onMapBrowseComposer(composerName) {
  uiStore.showMap = false
  libraryInitQuery.value = composerName
  uiStore.showLibrary = true
}

// -------------------------------------------------------------------
// Search
// -------------------------------------------------------------------
async function doSearch(q) {
  if (!q) q = searchQuery.value.trim()
  if (!q) return
  searchQuery.value = q
  searchDisabled.value = true
  try {
    const res = await fetch(`/api/midi/search-smart?q=${encodeURIComponent(q)}&limit=30`)
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Not found' }))
      throw new Error(err.detail || 'Not found')
    }
    const data = await res.json()
    const pieces = data.pieces || []
    const source = data.source
    const total = data.total || pieces.length

    if (pieces.length === 0) {
      throw new Error('No results found')
    }

    if (source === 'bitmidi') {
      showSearchResultsModal(q, pieces)
    } else if (total <= 5) {
      showSearchResultsModal(q, pieces.map(p => ({
        title: `${p.composer} — ${p.title}`,
        piece_id: p.id,
        source: 'library',
        ...p,
      })))
    } else {
      libraryInitQuery.value = q
      libraryPreloadPieces.value = pieces
      uiStore.showLibrary = true
    }
  } catch (err) {
    if (browsePanelRef.value) {
      browsePanelRef.value.appendChat(
        `Could not find "${q}". Try describing what you want in Ask Mode.`, 'ai'
      )
    }
  } finally {
    searchDisabled.value = false
    searchQuery.value = ''
  }
}

function showSearchResultsModal(query, candidates) {
  searchCandidates.value = candidates
  showSearchResults.value = true
}

async function onSearchResultSelect(candidate) {
  showSearchResults.value = false
  searchDisabled.value = true
  try {
    if (candidate.piece_id) {
      // Local library piece — direct play
      playPieceById(candidate.piece_id)
    } else {
      // bitmidi candidate — download and play
      const res = await fetch('/api/midi/play-candidate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          midi_path: candidate.midi_path || '',
          url: candidate.url || '',
          filename: candidate.filename || '',
          source: candidate.source || 'search',
        }),
      })
      if (!res.ok) throw new Error('Failed to load')
      loadPiece(await res.json(), searchQuery.value)
    }
  } catch (e) {
    if (browsePanelRef.value) {
      browsePanelRef.value.appendChat(`Failed to load piece: ${e.message}`, 'ai')
    }
  } finally {
    searchDisabled.value = false
  }
}

// -------------------------------------------------------------------
// Upload
// -------------------------------------------------------------------
async function onUpload(file) {
  const form = new FormData()
  form.append('file', file)
  try {
    const res = await fetch('/api/midi/upload', { method: 'POST', body: form })
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || 'Upload failed')
    loadPiece(await res.json(), file.name)
  } catch (err) {
    alert(`Upload failed: ${err.message}`)
  }
}

// -------------------------------------------------------------------
// Load Piece
// -------------------------------------------------------------------
function loadPiece(data, query = '') {
  currentData.value = data
  playerStore.setCurrentData(data)

  // Reset notation view
  if (uiStore.viewMode === 'notation') {
    uiStore.setViewMode('pianoroll')
  }
  SheetMusic.destroy()
  notationError.value = ''

  showDashboard()
  Player().stop()
  isPlaying.value = false
  Keyboard.clear()

  PianoRoll.setNotes(data.notes)
  PianoRoll.setTracks(data.tracks || [])
  Player().load(data.notes, data.meta, data.tracks || [])

  // Reset seek
  currentTime.value = 0

  PianoRoll.draw(0)

  // Extract composer from DB metadata, fallback to title parsing
  currentComposer.value = data.meta.composer || ''
  if (!currentComposer.value) {
    const titleParts = data.meta.title.split(' ')
    currentComposer.value = titleParts[0] === 'Ref' ? titleParts[1] || '' : titleParts[0] || ''
  }
  playerStore.currentComposer = currentComposer.value

  // Fetch background + cover art
  const mood = browsePanelRef.value?.lastUserMood || ''
  lastUserMood.value = mood
  fetchBackground(data.meta.title, currentComposer.value)
  fetchCover(data.meta.title, currentComposer.value, mood || query)

  // Update fav icon
  updateFavIcon()

  // Auto-enter HQ if previous track was HQ
  if (hqWasActive) {
    hqWasActive = false
    setTimeout(() => onHQ(), 500)
  }

  updateUpNext()

  // Save state for page refresh recovery
  sessionStorage.setItem('meinmsc_piece', JSON.stringify({ data, query: query || searchQuery.value }))
}

// -------------------------------------------------------------------
// Play piece by ID (from playlist / recent played / library)
// -------------------------------------------------------------------
async function playPieceById(pieceId) {
  try {
    const res = await fetch(`/api/midi/${pieceId}/events`)
    if (!res.ok) return
    const data = await res.json()
    data.id = pieceId
    loadPiece(data)
    await Player().play()
    isPlaying.value = true
  } catch (e) {
    /* silent */
  }
}

// -------------------------------------------------------------------
// Library play handler
// -------------------------------------------------------------------
async function onLibraryPlay(piece) {
  uiStore.showLibrary = false
  try {
    const res = await fetch(`/api/midi/${piece.id}/events`)
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Failed to load' }))
      throw new Error(err.detail || 'Failed to load')
    }
    const data = await res.json()
    data.id = piece.id
    loadPiece(data)
    await Player().play()
    isPlaying.value = true
  } catch (e) {
    alert('Failed to load piece: ' + e.message)
  }
}

// -------------------------------------------------------------------
// Background info (ghost text)
// -------------------------------------------------------------------
async function fetchBackground(title, composer) {
  const myId = ++bgGenId
  ghostTitle.value = title
  ghostDetail.value = ''
  try {
    const provider = topBarRef.value?.aiProvider || 'openai'
    const res = await fetch('/api/midi/background', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title, composer, provider }),
    })
    if (myId !== bgGenId) return
    const bg = await res.json()
    if (bg.background) {
      ghostTitle.value = `${composer} \u00B7 ${title}`
      let detail = bg.background
      if (bg.era && bg.year) detail += `\n${bg.era}, ${bg.year}`
      if (bg.fun_fact) detail += `\n\n${bg.fun_fact}`
      ghostDetail.value = detail
    }
  } catch (e) {
    /* silent */
  }
}

// -------------------------------------------------------------------
// Cover art
// -------------------------------------------------------------------
async function fetchCover(title, composer, userQuery) {
  const myId = ++coverGenId
  const coverBg = document.getElementById('cover-bg')
  if (coverBg) coverBg.style.backgroundImage = ''
  coverLoaded.value = false
  coverLoading.value = true
  try {
    const style = topBarRef.value?.style || 'oil_painting'
    const res = await fetch('/api/midi/cover', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        title,
        composer,
        mood: currentData.value?.meta?.keySignature || '',
        user_query: userQuery,
        style,
        provider: 'google',
      }),
    })
    if (myId !== coverGenId) return
    const data = await res.json()
    if (data.image_url) {
      const imgUrl = data.image_url + '?t=' + Date.now()
      CoverFX.reset()
      CoverFX.loadImage(imgUrl)
      if (coverBg) {
        coverBg.style.backgroundImage = `url(${imgUrl})`
        coverBg.style.opacity = '0'
      }
      coverSrc.value = imgUrl
      coverLoaded.value = true
    }
  } catch (e) {
    /* silent */
  }
  if (myId === coverGenId) coverLoading.value = false
}

// -------------------------------------------------------------------
// Notation toggle
// -------------------------------------------------------------------
async function toggleNotation() {
  if (!currentData.value || !currentData.value.id) return
  if (hqRendering.value) return

  // If loading, cancel and return to piano roll
  if (uiStore.notationLoading) {
    if (notationAbort) notationAbort.abort()
    uiStore.notationLoading = false
    return
  }

  if (uiStore.viewMode === 'pianoroll') {
    if (SheetMusic.isLoaded()) {
      uiStore.setViewMode('notation')
    } else {
      uiStore.notationLoading = true
      notationAbort = new AbortController()
      try {
        const container = dashboardRef.value?.sheetMusicContainer
        if (container) await SheetMusic.init(container)
        const res = await fetch(`/api/midi/${currentData.value.id}/musicxml`, {
          signal: notationAbort.signal,
        })
        if (!res.ok) {
          const err = await res.json().catch(() => ({}))
          throw new Error(err.detail || `HTTP ${res.status}`)
        }
        const data = await res.json()

        uiStore.setViewMode('notation')

        await SheetMusic.load(data.musicxml, data.time_map)

        const now = hqMode.value && hqAudio ? hqAudio.currentTime : Player().currentTime()
        if (now > 0) SheetMusic.update(now)
      } catch (err) {
        if (err.name === 'AbortError') return
        notationError.value = err.message || 'Notation not available'
        setTimeout(() => { notationError.value = '' }, 3000)
      } finally {
        uiStore.notationLoading = false
        notationAbort = null
      }
    }
  } else {
    uiStore.setViewMode('pianoroll')
  }
}

// -------------------------------------------------------------------
// Playback controls
// -------------------------------------------------------------------
async function onPlayPause() {
  if (hqMode.value && hqAudio) {
    if (hqAudio.paused) {
      hqAudio.play()
      isPlaying.value = true
      startHQSyncLoop()
    } else {
      hqAudio.pause()
      isPlaying.value = false
    }
  } else {
    if (Player().isPlaying()) {
      Player().pause()
      isPlaying.value = false
    } else {
      await Player().play()
      isPlaying.value = true
    }
  }
}

function onSeek(time) {
  if (hqMode.value && hqAudio) {
    hqAudio.currentTime = time
  } else {
    Player().seek(time)
  }
  currentTime.value = time
}

// -------------------------------------------------------------------
// Speed / Volume from TopBar
// -------------------------------------------------------------------
function onSpeedChange(val) {
  const rate = val / 100
  Player().setSpeed(rate)
  if (hqAudio) hqAudio.playbackRate = rate
}

function onVolumeChange(val) {
  const vol = val / 100
  Player().setVolume(vol)
  if (hqAudio) hqAudio.volume = Math.min(vol, 1.0)
}

// -------------------------------------------------------------------
// Instrument change
// -------------------------------------------------------------------
async function onInstrumentChange(instVal) {
  instrumentDisabled.value = true
  try {
    if (instVal < 0) {
      await Player().clearInstrumentOverride()
    } else {
      await Player().setInstrument(instVal)
    }
  } finally {
    instrumentDisabled.value = false
  }

  // If in HQ mode, re-render with new instrument
  if (hqMode.value) {
    const resumeAt = hqAudio ? hqAudio.currentTime : 0
    stopHQ()
    hqResumeTime = resumeAt
    onHQ()
  }
}

// -------------------------------------------------------------------
// Style change
// -------------------------------------------------------------------
function onStyleChange(style) {
  if (currentData.value) {
    fetchCover(currentData.value.meta.title, currentComposer.value, '')
  }
}

// -------------------------------------------------------------------
// Repeat mode
// -------------------------------------------------------------------
function onRepeat() {
  const modes = ['off', 'all', 'one']
  const idx = modes.indexOf(playerStore.repeatMode)
  const next = modes[(idx + 1) % modes.length]
  playerStore.setRepeatMode(next)
  Player().setLoop(next === 'one')
  updateUpNext()
}

// -------------------------------------------------------------------
// Shuffle mode
// -------------------------------------------------------------------
function onShuffle() {
  playerStore.toggleShuffle()
  if (playerStore.shuffleOn && playerStore.playlistData.length > 0) {
    const currentIdx = currentData.value
      ? playerStore.playlistData.findIndex((p) => p.id === currentData.value.id)
      : -1
    playerStore.buildShuffledOrder(currentIdx)
  }
  updateUpNext()
}

// -------------------------------------------------------------------
// Prev / Next
// -------------------------------------------------------------------
function seekAndPlay(time) {
  if (hqMode.value && hqAudio) {
    hqAudio.currentTime = time
    if (hqAudio.paused) {
      hqAudio.play()
      isPlaying.value = true
      startHQSyncLoop()
    }
  } else {
    Player().seek(time)
    if (!Player().isPlaying()) {
      Player().play().then(() => { isPlaying.value = true })
    }
  }
}

function playNext() {
  const pd = playlistPanelRef.value?.playlistData || []
  playerStore.playlistData = pd

  if (!pd.length || !currentData.value?.id) {
    if (playerStore.repeatMode === 'one') {
      seekAndPlay(0)
      return
    }
    isPlaying.value = false
    return
  }

  if (playerStore.repeatMode === 'one') {
    seekAndPlay(0)
    return
  }

  const currentIdx = pd.findIndex((p) => p.id === currentData.value.id)

  if (playerStore.shuffleOn) {
    playerStore.shuffleIndex++
    if (playerStore.shuffleIndex >= pd.length) {
      if (playerStore.repeatMode === 'all') {
        const prev = playerStore.shuffledOrder[playerStore.shuffledOrder.length - 1]
        playerStore.buildShuffledOrder()
        if (playerStore.shuffledOrder[0] === prev && playerStore.shuffledOrder.length > 1) {
          const swapIdx = 1 + Math.floor(Math.random() * (playerStore.shuffledOrder.length - 1))
          const arr = [...playerStore.shuffledOrder]
          ;[arr[0], arr[swapIdx]] = [arr[swapIdx], arr[0]]
          playerStore.shuffledOrder = arr
        }
        playerStore.shuffleIndex = 0
      } else {
        isPlaying.value = false
        return
      }
    }
    playPieceById(pd[playerStore.shuffledOrder[playerStore.shuffleIndex]].id)
  } else {
    if (currentIdx < 0) return
    if (currentIdx >= pd.length - 1) {
      if (playerStore.repeatMode === 'all') {
        playPieceById(pd[0].id)
      } else {
        isPlaying.value = false
      }
    } else {
      playPieceById(pd[currentIdx + 1].id)
    }
  }
}

function playPrev() {
  const ct = hqMode.value && hqAudio ? hqAudio.currentTime : Player().currentTime()
  if (ct > 3) {
    seekAndPlay(0)
    return
  }

  const pd = playlistPanelRef.value?.playlistData || []
  playerStore.playlistData = pd

  if (!pd.length || !currentData.value?.id) {
    seekAndPlay(0)
    return
  }
  if (playerStore.repeatMode === 'one') {
    seekAndPlay(0)
    return
  }

  if (playerStore.shuffleOn) {
    if (playerStore.shuffleIndex <= 0) {
      if (playerStore.repeatMode === 'all') {
        playerStore.shuffleIndex = pd.length - 1
      } else {
        seekAndPlay(0)
        return
      }
    } else {
      playerStore.shuffleIndex--
    }
    playPieceById(pd[playerStore.shuffledOrder[playerStore.shuffleIndex]].id)
  } else {
    const currentIdx = pd.findIndex((p) => p.id === currentData.value.id)
    if (currentIdx <= 0) {
      if (playerStore.repeatMode === 'all') {
        playPieceById(pd[pd.length - 1].id)
      } else {
        seekAndPlay(0)
      }
    } else {
      playPieceById(pd[currentIdx - 1].id)
    }
  }
}

// -------------------------------------------------------------------
// Up Next display
// -------------------------------------------------------------------
function updateUpNext() {
  const pd = playlistPanelRef.value?.playlistData || []
  playerStore.playlistData = pd

  if (!pd.length || !currentData.value?.id || playerStore.repeatMode === 'one') {
    upNextText.value = ''
    return
  }

  let nextPiece = null

  if (playerStore.shuffleOn) {
    const nextShuffleIdx = playerStore.shuffleIndex + 1
    if (nextShuffleIdx < pd.length) {
      nextPiece = pd[playerStore.shuffledOrder[nextShuffleIdx]]
    } else if (playerStore.repeatMode === 'all') {
      nextPiece = pd[playerStore.shuffledOrder[0]]
    }
  } else {
    const currentIdx = pd.findIndex((p) => p.id === currentData.value?.id)
    if (currentIdx >= 0 && currentIdx < pd.length - 1) {
      nextPiece = pd[currentIdx + 1]
    } else if (playerStore.repeatMode === 'all' && currentIdx === pd.length - 1) {
      nextPiece = pd[0]
    }
  }

  upNextText.value = nextPiece ? `Next: ${nextPiece.title}` : ''
}

// -------------------------------------------------------------------
// Favorites
// -------------------------------------------------------------------
async function ensureFavPlaylist() {
  if (favPlaylistId) return
  const res = await fetch('/api/playlists')
  const lists = await res.json()
  const fav = lists.find((l) => l.name === 'Favorites')
  if (fav) {
    favPlaylistId = fav.id
  } else {
    const r = await fetch('/api/playlists', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: 'Favorites' }),
    })
    favPlaylistId = (await r.json()).id
  }
}

async function checkIsFav(pieceId) {
  if (!favPlaylistId) await ensureFavPlaylist()
  if (!favPlaylistId) return false
  const res = await fetch(`/api/playlists/${favPlaylistId}`)
  const items = await res.json()
  return items.some((p) => p.id === pieceId)
}

async function updateFavIcon() {
  if (!currentData.value?.id) {
    isFavorite.value = false
    return
  }
  isFavorite.value = await checkIsFav(currentData.value.id)
}

async function onFavorite() {
  if (!currentData.value?.id) return
  await ensureFavPlaylist()
  const isFav = await checkIsFav(currentData.value.id)
  if (isFav) {
    await fetch(`/api/playlists/${favPlaylistId}/remove`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ piece_id: currentData.value.id }),
    })
    isFavorite.value = false
  } else {
    await fetch(`/api/playlists/${favPlaylistId}/add`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ piece_id: currentData.value.id }),
    })
    isFavorite.value = true
  }
  if (playlistPanelRef.value) playlistPanelRef.value.loadPlaylists()
}

// -------------------------------------------------------------------
// HQ Render
// -------------------------------------------------------------------
function stopHQ() {
  if (hqAudio) {
    hqAudio.pause()
    hqAudio.src = ''
    hqAudio = null
  }
  if (hqAnimFrame) {
    cancelAnimationFrame(hqAnimFrame)
    hqAnimFrame = null
  }
  hqMode.value = false
  hqWasActive = false
  hqLabel.value = 'HQ'
}

function startHQSyncLoop() {
  function syncHQ() {
    if (!hqAudio || hqAudio.paused || !hqMode.value) return
    const time = hqAudio.currentTime
    currentTime.value = time

    if (!currentData.value) return
    const active = currentData.value.notes.filter(
      (n) => n.time <= time && n.time + n.duration > time
    )

    const kbTrackColors = {}
    if (currentData.value.tracks) {
      for (const t of currentData.value.tracks) kbTrackColors[t.track] = t.color
    }

    if (uiStore.viewMode === 'pianoroll') PianoRoll.draw(time)
    else SheetMusic.update(time)
    Keyboard.highlight(active, kbTrackColors)
    Waveform().draw(currentData.value.tracks || [], () => Player().getAnalysers())

    // WebGL cover effect
    const noteCount = active.length
    const avgVelocity =
      noteCount > 0 ? active.reduce((s, n) => s + n.velocity, 0) / noteCount / 127 : 0
    let glowColorInt = 0x4fc3f7
    if (active.length > 0 && currentData.value.tracks && currentData.value.tracks.length > 0) {
      const tc = {}
      for (const n of active) tc[n.track] = (tc[n.track] || 0) + 1
      const dt = Object.entries(tc).sort((a, b) => b[1] - a[1])[0][0]
      const ti = currentData.value.tracks.find((t) => t.track === Number(dt))
      if (ti && ti.color) glowColorInt = parseInt(ti.color.replace('#', ''), 16)
    }
    const avgMidi =
      active.length > 0 ? active.reduce((s, n) => s + n.midi, 0) / active.length : 60
    CoverFX.update(
      noteCount,
      avgVelocity,
      glowColorInt,
      (avgMidi - 21) / 87,
      currentData.value.meta.duration,
      time
    )

    if (time >= currentData.value.meta.duration && playerStore.repeatMode !== 'one') {
      isPlaying.value = false
    }

    hqAnimFrame = requestAnimationFrame(syncHQ)
  }
  syncHQ()
}

async function onHQ() {
  if (!currentData.value?.id) return

  // Toggle off
  if (hqMode.value) {
    const resumeAt = hqAudio ? hqAudio.currentTime : 0
    stopHQ()
    Player().seek(resumeAt)
    await Player().play()
    isPlaying.value = true
    return
  }

  // Save current position
  hqResumeTime = Player().currentTime()
  Player().stop()
  isPlaying.value = false

  // Show loading
  hqLabel.value = 'Rendering...'
  hqRendering.value = true

  try {
    const instVal = Number(topBarRef.value?.instrument || -1)
    const res = await fetch('/api/midi/render-hq', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        piece_id: currentData.value.id,
        instrument: instVal >= 0 ? instVal : null,
      }),
    })
    if (!res.ok) throw new Error('Render failed')
    const result = await res.json()

    hqAudio = new Audio()
    hqAudio.src = result.wav_url

    await new Promise((resolve, reject) => {
      hqAudio.addEventListener('canplay', resolve, { once: true })
      hqAudio.addEventListener('error', reject, { once: true })
      hqAudio.load()
    })

    hqAudio.currentTime = hqResumeTime
    const speedVal = topBarRef.value?.speed || 100
    hqAudio.playbackRate = speedVal / 100
    const volVal = topBarRef.value?.volume || 80
    hqAudio.volume = Math.min(volVal / 100, 1.0)
    hqMode.value = true
    hqLabel.value = 'HQ \u2713'
    isPlaying.value = false // Wait for user to click play

    // HQ ended
    hqAudio.addEventListener('ended', () => {
      // Repeat one: loop HQ audio
      if (playerStore.repeatMode === 'one') {
        hqAudio.currentTime = 0
        hqAudio.play()
        startHQSyncLoop()
        return
      }
      const wasHQ = hqMode.value
      stopHQ()
      const pd = playlistPanelRef.value?.playlistData || []
      if (pd.length > 0) {
        hqWasActive = wasHQ
        playNext()
      } else {
        isPlaying.value = false
      }
    })
  } catch (e) {
    stopHQ()
    hqLabel.value = 'HQ \u2717'
    setTimeout(() => {
      hqLabel.value = 'HQ'
    }, 2000)
  } finally {
    hqRendering.value = false
  }
}

// -------------------------------------------------------------------
// Track mute
// -------------------------------------------------------------------
function onTrackMute(trackIdx) {
  if (!currentData.value || !currentData.value.tracks) return
  const track = currentData.value.tracks.find((t) => t.track === trackIdx)
  if (track) {
    track._muted = !track._muted
    Player().setTrackMuted(trackIdx, !!track._muted)
  }
}

// -------------------------------------------------------------------
// Cover fullscreen
// -------------------------------------------------------------------
function onCoverClick() {
  if (coverSrc.value && coverLoaded.value) {
    if (coverFullscreenRef.value) coverFullscreenRef.value.resetZoom()
    showCoverFullscreen.value = true
  }
}

// -------------------------------------------------------------------
// Settings apply
// -------------------------------------------------------------------
function onSettingsApply(settings) {
  crossfadeDuration = settings.crossfade || 0
  if (typeof PianoRoll.setWindow === 'function') {
    PianoRoll.setWindow(settings.waterfallWindow)
  }
  document.body.style.setProperty('--cover-opacity', (settings.coverOpacity || 30) / 100)
  // Sync volume
  if (topBarRef.value) {
    topBarRef.value.volume = settings.defaultVolume || 80
  }
  Player().setVolume((settings.defaultVolume || 80) / 100)
}

// -------------------------------------------------------------------
// Playlist toggle
// -------------------------------------------------------------------
function onPlaylistToggle() {
  showPlaylist.value = !showPlaylist.value
}

async function onFindSimilar() {
  if (!currentData.value?.id) return
  similarLoading.value = true
  showSimilar.value = true
  try {
    const res = await fetch(`/api/library/${currentData.value.id}/similar?limit=10`)
    if (!res.ok) throw new Error('Failed')
    similarResults.value = await res.json()
  } catch (e) {
    similarResults.value = []
  } finally {
    similarLoading.value = false
  }
}

function playSimilar(pieceId) {
  showSimilar.value = false
  playPieceById(pieceId)
}

function onPlaylistPlayPiece(pieceId) {
  playPieceById(pieceId)
  const pd = playlistPanelRef.value?.playlistData || []
  if (playerStore.shuffleOn) {
    const clickedPlaylistIdx = pd.findIndex((p) => p.id === pieceId)
    const idxInShuffle = playerStore.shuffledOrder.indexOf(clickedPlaylistIdx)
    if (idxInShuffle >= 0) playerStore.shuffleIndex = idxInShuffle
  }
}

// -------------------------------------------------------------------
// Player time update callback
// -------------------------------------------------------------------
let timeUpdateCleanup = null

function setupTimeUpdate() {
  const p = Player()
  p.onTimeUpdate((time) => {
    if (!currentData.value) return

    currentTime.value = time
    const active = currentData.value.notes.filter(
      (n) => n.time <= time && n.time + n.duration > time
    )

    const kbTrackColors = {}
    if (currentData.value.tracks) {
      for (const t of currentData.value.tracks) kbTrackColors[t.track] = t.color
    }

    if (uiStore.viewMode === 'pianoroll') PianoRoll.draw(time)
    else SheetMusic.update(time)
    Keyboard.highlight(active, kbTrackColors)
    Waveform().draw(currentData.value.tracks || [], () => Player().getAnalysers())

    // WebGL cover effect
    const noteCount = active.length
    const avgVelocity =
      noteCount > 0 ? active.reduce((sum, n) => sum + n.velocity, 0) / noteCount / 127 : 0
    let glowColorInt = 0x4fc3f7
    if (active.length > 0 && currentData.value.tracks && currentData.value.tracks.length > 0) {
      const trackCounts = {}
      for (const n of active) trackCounts[n.track] = (trackCounts[n.track] || 0) + 1
      const dominantTrack = Object.entries(trackCounts).sort((a, b) => b[1] - a[1])[0][0]
      const trackInfo = currentData.value.tracks.find((t) => t.track === Number(dominantTrack))
      if (trackInfo && trackInfo.color) {
        glowColorInt = parseInt(trackInfo.color.replace('#', ''), 16)
      }
    }
    const avgMidi =
      active.length > 0 ? active.reduce((s, n) => s + n.midi, 0) / active.length : 60
    const glowX = (avgMidi - 21) / 87

    CoverFX.update(
      noteCount,
      avgVelocity,
      glowColorInt,
      glowX,
      currentData.value.meta.duration,
      time
    )

    if (time >= currentData.value.meta.duration) {
      isPlaying.value = false
    }
  })

  // Auto-play next when piece ends
  p.onEnd(() => {
    playNext()
  })
}

// -------------------------------------------------------------------
// Keyboard shortcuts
// -------------------------------------------------------------------
function onKeydown(e) {
  const tag = document.activeElement.tagName
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return

  switch (e.code) {
    case 'Space':
      e.preventDefault()
      onPlayPause()
      break
    case 'ArrowRight':
      e.preventDefault()
      playNext()
      break
    case 'ArrowLeft':
      e.preventDefault()
      playPrev()
      break
    case 'ArrowUp':
      if (document.activeElement.closest('#playlist-items')) break
      e.preventDefault()
      if (topBarRef.value) {
        topBarRef.value.volume = Math.min(topBarRef.value.volume + 5, uiStore.settings.maxVolume || 200)
        onVolumeChange(topBarRef.value.volume)
      }
      break
    case 'ArrowDown':
      if (document.activeElement.closest('#playlist-items')) break
      e.preventDefault()
      if (topBarRef.value) {
        topBarRef.value.volume = Math.max(topBarRef.value.volume - 5, 0)
        onVolumeChange(topBarRef.value.volume)
      }
      break
    case 'KeyS':
      onShuffle()
      break
    case 'KeyR':
      onRepeat()
      break
    case 'KeyN':
      toggleNotation()
      break
  }
}

// -------------------------------------------------------------------
// Watch showDashboard for cleanup when navigating to browse
// -------------------------------------------------------------------
watch(
  () => uiStore.showDashboard,
  (val) => {
    if (!val) {
      // Navigating away from dashboard
      Player().stop()
      isPlaying.value = false
      Keyboard.clear()
      CoverFX.reset()
      stopHQ()
    }
  }
)

// -------------------------------------------------------------------
// Ghost text sync (inject into DOM since DashboardView owns the elements)
// -------------------------------------------------------------------
watch(ghostTitle, (val) => {
  const el = document.getElementById('ghost-title')
  if (el) el.textContent = val
})
watch(ghostDetail, (val) => {
  const el = document.getElementById('ghost-detail')
  if (el) el.textContent = val
})

// -------------------------------------------------------------------
// Lifecycle
// -------------------------------------------------------------------
onMounted(() => {
  document.addEventListener('keydown', onKeydown)
  setupTimeUpdate()

  // Apply saved settings on mount
  const s = uiStore.settings
  if (s.coverOpacity) document.body.style.setProperty('--cover-opacity', s.coverOpacity / 100)
  if (s.waterfallWindow && typeof PianoRoll.setWindow === 'function') {
    PianoRoll.setWindow(s.waterfallWindow)
  }
  crossfadeDuration = s.crossfade || 0

  // Initialize repeat mode
  Player().setLoop(playerStore.repeatMode === 'one')

  // Restore state on page refresh
  try {
    const saved = sessionStorage.getItem('meinmsc_piece')
    if (saved) {
      const { data, query } = JSON.parse(saved)
      if (data && data.notes && data.meta) {
        searchQuery.value = query || ''
        loadPiece(data, query)
        // Don't auto-play on restore
        isPlaying.value = false
        // Re-apply speed
        const rate = (topBarRef.value?.speed || 100) / 100
        Player().setSpeed(rate)
      }
    }
  } catch (e) {
    /* ignore */
  }
})

onUnmounted(() => {
  document.removeEventListener('keydown', onKeydown)
  stopHQ()
})

// -------------------------------------------------------------------
// Utility
// -------------------------------------------------------------------
function formatTime(s) {
  const m = Math.floor(s / 60)
  const sec = Math.floor(s % 60)
  return `${m}:${sec.toString().padStart(2, '0')}`
}
</script>

<template>
  <div id="midi-app">
    <TopBar
      ref="topBarRef"
      v-model:searchQuery="searchQuery"
      :showBack="uiStore.showDashboard"
      :searchDisabled="searchDisabled"
      :instrumentDisabled="instrumentDisabled"
      @search="doSearch"
      @upload="onUpload"
      @back="showBrowse"
      @library="uiStore.showLibrary = !uiStore.showLibrary"
      @map="showMap"
      @speed-change="onSpeedChange"
      @volume-change="onVolumeChange"
      @instrument-change="onInstrumentChange"
      @style-change="onStyleChange"
      @settings="uiStore.showSettings = true"
    />

    <BrowsePanel
      v-show="!uiStore.showDashboard && !uiStore.showMap"
      ref="browsePanelRef"
      :aiProvider="topBarRef?.aiProvider || 'openai'"
      @search="doSearch"
      @play-piece-by-id="playPieceById"
    />

    <DashboardView
      v-show="uiStore.showDashboard && !uiStore.showMap"
      ref="dashboardRef"
      :currentData="currentData"
      :viewMode="uiStore.viewMode"
      :notationLoading="uiStore.notationLoading"
      :notationError="notationError"
      @toggle-notation="toggleNotation"
      @track-mute="onTrackMute"
    >
      <template #playlist>
        <PlaylistPanel
          ref="playlistPanelRef"
          :visible="showPlaylist"
          :currentPieceId="currentData?.id"
          :currentTime="currentTime"
          :duration="duration"
          :isPlaying="isPlaying"
          @play-piece="onPlaylistPlayPiece"
          @close="showPlaylist = false"
        />
      </template>
    </DashboardView>

    <MapExplorer
      v-show="uiStore.showMap"
      @play-piece="onMapPlayPiece"
      @browse-composer="onMapBrowseComposer"
      @close="uiStore.showMap = false"
    />

    <NowPlayingBar
      :isPlaying="isPlaying"
      :currentTime="currentTime"
      :duration="duration"
      :title="metaTitle"
      :composer="currentComposer"
      :tempo="metaTempo"
      :keySignature="metaKey"
      :timeSignature="metaTimeSig"
      :coverSrc="coverSrc"
      :coverLoaded="coverLoaded"
      :coverLoading="coverLoading"
      :isFavorite="isFavorite"
      :hqMode="hqMode"
      :hqRendering="hqRendering"
      :hqLabel="hqLabel"
      :hqActive="hqMode"
      :playDisabled="!currentData"
      :seekDisabled="!currentData"
      :shuffleOn="playerStore.shuffleOn"
      :repeatMode="playerStore.repeatMode"
      :upNextText="upNextText"
      @play-pause="onPlayPause"
      @prev="playPrev"
      @next="playNext"
      @shuffle="onShuffle"
      @repeat="onRepeat"
      @seek="onSeek"
      @favorite="onFavorite"
      @hq="onHQ"
      @playlist-toggle="onPlaylistToggle"
      @cover-click="onCoverClick"
      @title-click="resumeDashboard"
      @find-similar="onFindSimilar"
    />

    <!-- Similar pieces panel -->
    <div id="similar-panel" :class="{ hidden: !showSimilar }">
      <div class="similar-header">
        <span>Similar Pieces</span>
        <button @click="showSimilar = false">&times;</button>
      </div>
      <div v-if="similarLoading" class="similar-loading">Searching...</div>
      <div v-else class="similar-list">
        <button
          v-for="p in similarResults"
          :key="p.id"
          class="similar-item"
          @click="playSimilar(p.id)"
        >
          <span class="similar-title">{{ p.composer }} — {{ p.title }}</span>
          <span class="similar-meta">{{ p.era || '' }} · {{ Math.round(p.similarity * 100) }}% match</span>
        </button>
      </div>
    </div>

    <LibraryBrowser
      ref="libraryBrowserRef"
      :visible="uiStore.showLibrary"
      :initialQuery="libraryInitQuery"
      :preloadedPieces="libraryPreloadPieces"
      @close="uiStore.showLibrary = false; libraryInitQuery = ''; libraryPreloadPieces = []"
      @play="onLibraryPlay"
    />

    <SettingsModal
      :visible="uiStore.showSettings"
      @apply="onSettingsApply"
      @close="uiStore.showSettings = false"
    />

    <SearchResultsModal
      :visible="showSearchResults"
      :candidates="searchCandidates"
      @select="onSearchResultSelect"
      @close="showSearchResults = false"
    />

    <CoverFullscreen
      ref="coverFullscreenRef"
      :visible="showCoverFullscreen"
      :src="coverSrc"
      :title="currentData?.meta?.title"
      @close="showCoverFullscreen = false"
    />
  </div>
</template>
