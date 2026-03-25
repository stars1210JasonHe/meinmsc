<script setup>
import { ref, reactive, watch, onMounted } from 'vue'

const props = defineProps({
  visible: Boolean,
  initialQuery: { type: String, default: '' },
  preloadedPieces: { type: Array, default: () => [] },
})

const emit = defineEmits(['close', 'play'])

// State
const view = ref('browse') // 'browse' | 'pieces'
const browseMode = ref('source') // 'source' | 'composer' | 'instrument'
const browseData = ref(null)
const expandedEras = reactive({})

const pieces = ref([])
const total = ref(0)
const offset = ref(0)
const loading = ref(false)

const filterContext = ref({})
const breadcrumb = ref([])

const query = ref('')
const sortBy = ref('title')
const sortOrder = ref('asc')
const expandedGroups = reactive({})
const totalInDb = ref(0)

// Watch visible prop to load data when shown (skip if initialQuery pending)
watch(
  () => props.visible,
  (val) => {
    if (val && !browseData.value && !props.initialQuery) loadBrowse()
  }
)

async function loadBrowse() {
  loading.value = true
  try {
    const res = await fetch(`/api/midi/library/browse?mode=${browseMode.value}`)
    browseData.value = await res.json()
    if (!totalInDb.value) {
      const sr = await fetch('/api/midi/library/search?limit=0')
      const sd = await sr.json()
      totalInDb.value = sd.total
    }
  } catch (e) {
    console.error('Browse failed:', e)
  } finally {
    loading.value = false
  }
}

function switchMode(mode) {
  browseMode.value = mode
  browseData.value = null
  loadBrowse()
}

async function drillInto(filterCtx, crumbs) {
  filterContext.value = filterCtx
  breadcrumb.value = crumbs
  view.value = 'pieces'
  pieces.value = []
  offset.value = 0
  query.value = ''
  Object.keys(expandedGroups).forEach((k) => delete expandedGroups[k])
  await loadPieces()
}

async function loadPieces(append = false) {
  if (loading.value) return
  loading.value = true
  if (!append) {
    offset.value = 0
    pieces.value = []
  }
  try {
    const params = new URLSearchParams({
      limit: '50',
      offset: String(offset.value),
      sort: sortBy.value,
      order: sortOrder.value,
      dedupe: 'true',
    })
    if (query.value) params.set('q', query.value)
    for (const [k, v] of Object.entries(filterContext.value)) {
      if (v) params.set(k, v)
    }
    const res = await fetch('/api/midi/library/search?' + params)
    const data = await res.json()
    total.value = data.total
    if (append) {
      pieces.value.push(...data.pieces)
    } else {
      pieces.value = data.pieces
    }
  } catch (e) {
    console.error('Search failed:', e)
  } finally {
    loading.value = false
  }
}

async function loadMore() {
  if (loading.value) return
  offset.value += 50
  await loadPieces(true)
}

async function search() {
  if (view.value === 'pieces') {
    offset.value = 0
    pieces.value = []
    await loadPieces()
  } else if (query.value.trim()) {
    filterContext.value = {}
    breadcrumb.value = [{ label: `Search: "${query.value}"` }]
    view.value = 'pieces'
    pieces.value = []
    offset.value = 0
    await loadPieces()
  }
}

function goBack() {
  view.value = 'browse'
  pieces.value = []
  total.value = 0
  offset.value = 0
  filterContext.value = {}
  breadcrumb.value = []
  query.value = ''
  Object.keys(expandedGroups).forEach((k) => delete expandedGroups[k])
}

function toggleEra(era) {
  expandedEras[era] = !expandedEras[era]
}

function playPiece(piece) {
  emit('play', piece)
}

async function toggleVersions(piece) {
  if (expandedGroups[piece.group_id]) {
    delete expandedGroups[piece.group_id]
    return
  }
  try {
    const res = await fetch(`/api/midi/library/group/${piece.group_id}`)
    const data = await res.json()
    expandedGroups[piece.group_id] = data.pieces.filter((p) => p.id !== piece.id)
  } catch (e) {
    console.error('Failed to load versions:', e)
  }
}

function formatDuration(sec) {
  if (!sec) return '0:00'
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  return m + ':' + s.toString().padStart(2, '0')
}

function diffClass(d) {
  if (!d) return 'diff-na'
  if (d <= 3) return 'diff-easy'
  if (d <= 6) return 'diff-medium'
  if (d <= 8) return 'diff-hard'
  return 'diff-expert'
}

// Watch initialQuery prop — triggers search when parent sets it
watch(() => props.initialQuery, (q) => {
  if (q && props.visible) {
    _doOpen(q)
  }
})

// Also trigger when becoming visible with a pending query
watch(() => props.visible, (vis) => {
  if (vis && props.initialQuery) {
    _doOpen(props.initialQuery)
  }
})

function _doOpen(q) {
  query.value = q
  view.value = 'pieces'
  filterContext.value = {}
  breadcrumb.value = [{ label: `Search: "${q}"` }]
  pieces.value = []
  offset.value = 0
  loading.value = false // ensure not blocked by concurrent loadBrowse
  // Use preloaded pieces if available (from search-smart), skip FTS
  if (props.preloadedPieces && props.preloadedPieces.length > 0) {
    pieces.value = props.preloadedPieces
    total.value = props.preloadedPieces.length
  } else {
    loadPieces()
  }
}

defineExpose({
  openWithQuery(q) {
    _doOpen(q)
  }
})
</script>

<template>
  <div class="lib-browser" v-show="visible">
    <!-- Header -->
    <div class="lib-header">
      <h2>Music Library</h2>
      <span class="lib-header-count" v-if="totalInDb">{{ totalInDb.toLocaleString() }} pieces</span>
      <button @click="$emit('close')" class="lib-close-btn">&times;</button>
    </div>

    <!-- Search -->
    <div class="lib-search">
      <input v-model="query" @keydown.enter="search" placeholder="Search..." />
      <button @click="search" class="lib-search-btn">Search</button>
    </div>

    <!-- Browse view -->
    <template v-if="view === 'browse'">
      <!-- Mode tabs -->
      <div class="lib-mode-tabs">
        <button
          :class="['lib-mode-tab', { active: browseMode === 'source' }]"
          @click="switchMode('source')"
        >Source</button>
        <button
          :class="['lib-mode-tab', { active: browseMode === 'composer' }]"
          @click="switchMode('composer')"
        >Composer</button>
        <button
          :class="['lib-mode-tab', { active: browseMode === 'instrument' }]"
          @click="switchMode('instrument')"
        >Instrument</button>
      </div>

      <!-- Source list -->
      <div v-if="browseMode === 'source' && browseData" class="lib-cat-list">
        <div
          v-for="g in browseData.groups"
          :key="g.key"
          class="lib-cat-row"
          @click="drillInto({ source_key: g.key }, [{ label: g.label }])"
        >
          <span>{{ g.label }}</span>
          <span class="lib-cat-count">{{ g.count.toLocaleString() }} &#9835;</span>
        </div>
      </div>

      <!-- Composer list (era accordion) -->
      <div v-if="browseMode === 'composer' && browseData" class="lib-cat-list">
        <template v-for="era in browseData.eras" :key="era.era">
          <div class="lib-era-header" @click="toggleEra(era.era)">
            <span>{{ expandedEras[era.era] ? '\u25BC' : '\u25B6' }} {{ era.label }}</span>
            <span class="lib-cat-count">{{ era.count.toLocaleString() }} &#9835;</span>
          </div>
          <div v-if="expandedEras[era.era]" class="lib-era-body">
            <div
              v-for="c in era.composers"
              :key="c.name"
              class="lib-cat-row"
              @click="drillInto({ composer: c.name }, [{ label: era.label }, { label: c.name }])"
            >
              <span>{{ c.name }}</span>
              <span class="lib-cat-count">{{ c.count.toLocaleString() }} &#9835;</span>
            </div>
          </div>
        </template>
      </div>

      <!-- Instrument list -->
      <div v-if="browseMode === 'instrument' && browseData" class="lib-cat-list">
        <div
          v-for="g in browseData.groups"
          :key="g.key"
          class="lib-cat-row"
          @click="drillInto({ instrument: g.key }, [{ label: g.label }])"
        >
          <span>{{ g.label }}</span>
          <span class="lib-cat-count">{{ g.count.toLocaleString() }} &#9835;</span>
        </div>
      </div>

      <div v-if="loading" class="lib-loading">Loading...</div>
    </template>

    <!-- Piece list view -->
    <template v-if="view === 'pieces'">
      <!-- Breadcrumb -->
      <div class="lib-breadcrumb">
        <a @click="goBack()">&larr; Back</a>
        <template v-for="(b, i) in breadcrumb" :key="i">
          <span v-if="i > 0"> &gt; </span>
          <span>{{ b.label }}</span>
        </template>
        <span v-if="total >= 0" class="lib-cat-count">({{ total.toLocaleString() }} pieces)</span>
      </div>

      <!-- Sort controls -->
      <div class="lib-sort-row">
        <select v-model="sortBy" @change="loadPieces()">
          <option value="title">Sort: Title</option>
          <option value="composer">Sort: Composer</option>
          <option value="difficulty">Sort: Difficulty</option>
          <option value="tempo">Sort: Tempo</option>
          <option value="duration">Sort: Duration</option>
        </select>
        <select v-model="sortOrder" @change="loadPieces()">
          <option value="asc">Ascending</option>
          <option value="desc">Descending</option>
        </select>
      </div>

      <!-- Column headers -->
      <div class="lib-list-header">
        <span>Title</span>
        <span>Tempo</span>
        <span>Dur</span>
        <span>Diff</span>
        <span>Versions</span>
      </div>

      <!-- Piece rows -->
      <div class="lib-list">
        <template v-for="piece in pieces" :key="piece.id">
          <div class="lib-list-row" @click="playPiece(piece)">
            <span class="lib-row-title" :title="piece.title">
              <span class="lib-row-composer" v-if="!filterContext.composer">{{ piece.composer }} &mdash; </span>
              {{ piece.title }}
            </span>
            <span>{{ piece.tempo }}</span>
            <span>{{ formatDuration(piece.duration) }}</span>
            <span :class="diffClass(piece.difficulty)">{{ piece.difficulty?.toFixed(1) }}</span>
            <span
              v-if="piece.version_count > 1"
              class="lib-versions"
              @click.stop="toggleVersions(piece)"
            >{{ piece.version_count }} ver.</span>
            <span v-else></span>
          </div>
          <!-- Expanded versions -->
          <div v-if="expandedGroups[piece.group_id]" class="lib-versions-list">
            <div
              v-for="v in expandedGroups[piece.group_id]"
              :key="v.id"
              class="lib-list-row lib-version-row"
              @click="playPiece(v)"
            >
              <span class="lib-row-title">&dArr; {{ v.title }} <small>({{ v.source_label }})</small></span>
              <span></span>
              <span>{{ formatDuration(v.duration) }}</span>
              <span></span>
              <span></span>
            </div>
          </div>
        </template>
      </div>

      <div v-if="loading" class="lib-loading">Loading...</div>

      <button
        v-if="pieces.length < total && !loading"
        @click="loadMore"
        class="lib-load-more"
      >Load More ({{ pieces.length }} / {{ total.toLocaleString() }})</button>
    </template>
  </div>
</template>
