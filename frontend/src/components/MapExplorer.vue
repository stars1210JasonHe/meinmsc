<script setup>
import { ref, onMounted, watch, computed } from 'vue'

const emit = defineEmits(['play-piece', 'browse-composer', 'close'])

const mapContainer = ref(null)
let map = null
let markers = []
let markerMap = {}
let infoWindow = null
const composers = ref([])
const loading = ref(true)
const apiKey = ref('')

// Filters
const eraFilters = ref({
  baroque: true, classical: true, romantic: true, modern: true
})
const countryFilter = ref('all')
const timelineYear = ref(2000)
const animating = ref(false)
let animFrame = null

const ERA_COLORS = {
  baroque: '#D4A574',
  classical: '#5BC0DE',
  romantic: '#D9534F',
  modern: '#5CB85C',
  unknown: '#9B97A0',
  popular: '#9B97A0',
}

// Computed filter options
const countries = computed(() => {
  const set = new Set(composers.value.map(c => c.nationality).filter(Boolean))
  return ['all', ...Array.from(set).sort()]
})

const filteredComposers = computed(() => {
  return composers.value.filter(c => {
    if (c.era in eraFilters.value && !eraFilters.value[c.era]) return false
    if (countryFilter.value !== 'all' && c.nationality !== countryFilter.value) return false
    if (c.birth_year && c.birth_year > timelineYear.value) return false
    return true
  })
})

async function loadData() {
  try {
    const [geoRes, keyRes] = await Promise.all([
      fetch('/api/composers/geo'),
      fetch('/api/composers/maps-key'),
    ])
    composers.value = await geoRes.json()
    const keyData = await keyRes.json()
    apiKey.value = keyData.key || ''
  } catch (e) {
    console.error('Failed to load map data:', e)
  }
}

async function initMap() {
  if (!apiKey.value || !mapContainer.value) return

  // Load Google Maps JS API
  if (!window.google?.maps) {
    await new Promise((resolve, reject) => {
      const script = document.createElement('script')
      script.src = `https://maps.googleapis.com/maps/api/js?key=${apiKey.value}`
      script.onload = resolve
      script.onerror = reject
      document.head.appendChild(script)
    })
  }

  map = new google.maps.Map(mapContainer.value, {
    center: { lat: 48.8, lng: 10 }, // Central Europe
    zoom: 5,
    styles: mapDarkStyle,
    disableDefaultUI: false,
    zoomControl: true,
    mapTypeControl: false,
    streetViewControl: false,
    fullscreenControl: false,
  })

  infoWindow = new google.maps.InfoWindow()
  loading.value = false
  buildMarkers()
  updateMarkerVisibility()
}

function buildMarkers() {
  if (!map) return
  // Clear existing
  markers.forEach(m => m.setMap(null))
  markers = []
  markerMap = {}

  // Sort: smallest piece_count first so larger markers render on top
  const sorted = [...composers.value].sort((a, b) => a.piece_count - b.piece_count)

  for (const c of sorted) {
    const maxCount = 500
    const t = Math.min(c.piece_count / maxCount, 1)
    const size = 4 + Math.sqrt(t) * 16
    const opacity = 0.4 + Math.sqrt(t) * 0.5
    const color = ERA_COLORS[c.era] || ERA_COLORS.unknown

    const marker = new google.maps.Marker({
      position: { lat: c.lat, lng: c.lng },
      map: map,
      title: c.name,
      zIndex: c.piece_count,
      icon: {
        path: google.maps.SymbolPath.CIRCLE,
        fillColor: color,
        fillOpacity: opacity,
        strokeColor: '#fff',
        strokeWeight: c.piece_count > 10 ? 1 : 0.5,
        scale: size / 2,
      },
    })

    marker.addListener('click', () => {
      const safeName = c.name.replace(/'/g, "\\'").replace(/"/g, '&quot;')
      infoWindow.setContent(
        '<div style="font-family:DM Sans,sans-serif;color:#E8E6E3;background:#1A1A2E;min-width:220px;padding:12px;border-radius:8px">' +
          '<div style="font-size:18px;font-weight:600;margin-bottom:4px">' + c.name + '</div>' +
          '<div style="font-family:JetBrains Mono,monospace;font-size:11px;color:#9B97A0;margin-bottom:8px">' +
            (c.birth_year || '?') + '–' + (c.death_year || '?') + ' · ' + (c.nationality || '?') + ' · ' + c.era +
          '</div>' +
          '<div style="font-size:13px;margin-bottom:8px">' + c.piece_count + ' pieces in library</div>' +
          '<div style="display:flex;gap:8px">' +
            '<button onclick="window._mapPlayComposer(\'' + safeName + '\')" ' +
              'style="padding:5px 12px;background:#D4A574;color:#0D0D1A;border:none;border-radius:6px;cursor:pointer;font-size:12px">Play Random</button>' +
            '<button onclick="window._mapBrowseComposer(\'' + safeName + '\')" ' +
              'style="padding:5px 12px;background:transparent;color:#D4A574;border:1px solid #A07D54;border-radius:6px;cursor:pointer;font-size:12px">Browse All</button>' +
          '</div>' +
        '</div>'
      )
      infoWindow.open(map, marker)
    })

    markers.push(marker)
    markerMap[c.name] = marker
  }
}

function updateMarkerVisibility() {
  if (!map) return
  const visible = new Set(filteredComposers.value.map(c => c.name))
  for (const c of composers.value) {
    const m = markerMap[c.name]
    if (m) m.setVisible(visible.has(c.name))
  }
}

// Bridge functions for InfoWindow buttons
function setupBridge() {
  window._mapPlayComposer = (name) => emit('play-piece', name)
  window._mapBrowseComposer = (name) => emit('browse-composer', name)
}

// Timeline animation — uses chained setTimeout for reliable stepping
let animTimer = null
function playTimeline() {
  if (animating.value) {
    animating.value = false
    if (animTimer) { clearTimeout(animTimer); animTimer = null }
    return
  }
  timelineYear.value = 1600
  animating.value = true
  function step() {
    if (!animating.value) return
    timelineYear.value += 5
    if (timelineYear.value >= 2000) {
      timelineYear.value = 2000
      animating.value = false
      animTimer = null
      return
    }
    animTimer = setTimeout(step, 50)
  }
  animTimer = setTimeout(step, 50)
}

function toggleEra(era) {
  eraFilters.value[era] = !eraFilters.value[era]
}

watch(filteredComposers, () => updateMarkerVisibility(), { flush: 'post' })

onMounted(async () => {
  setupBridge()
  await loadData()
  await initMap()
})

// Dark map style
const mapDarkStyle = [
  { elementType: 'geometry', stylers: [{ color: '#1A1A2E' }] },
  { elementType: 'labels.text.stroke', stylers: [{ color: '#0D0D1A' }] },
  { elementType: 'labels.text.fill', stylers: [{ color: '#6B6770' }] },
  { featureType: 'water', elementType: 'geometry', stylers: [{ color: '#0D0D1A' }] },
  { featureType: 'road', stylers: [{ visibility: 'off' }] },
  { featureType: 'transit', stylers: [{ visibility: 'off' }] },
  { featureType: 'poi', stylers: [{ visibility: 'off' }] },
  { featureType: 'administrative.country', elementType: 'geometry.stroke', stylers: [{ color: '#2A2A44' }] },
  { featureType: 'administrative.country', elementType: 'labels.text.fill', stylers: [{ color: '#6B6770' }] },
]
</script>

<template>
  <div id="map-explorer">
    <!-- Filter bar -->
    <div class="map-filters">
      <div class="map-era-chips">
        <button
          v-for="era in ['baroque', 'classical', 'romantic', 'modern']"
          :key="era"
          class="era-chip"
          :class="{ active: eraFilters[era] }"
          :style="{ '--era-color': ERA_COLORS[era] }"
          @click="toggleEra(era)"
        >{{ era }}</button>
      </div>
      <select v-model="countryFilter" class="map-select">
        <option v-for="c in countries" :key="c" :value="c">
          {{ c === 'all' ? 'All Countries' : c }}
        </option>
      </select>
      <span class="map-count">{{ filteredComposers.length }} composers</span>
      <button class="map-close" @click="$emit('close')">&times;</button>
    </div>

    <!-- Map -->
    <div class="map-container-wrap">
      <div ref="mapContainer" class="map-container"></div>
      <div v-if="loading" class="map-loading">Loading map...</div>
    </div>

    <!-- Timeline -->
    <div class="map-timeline">
      <span class="timeline-year">1600</span>
      <input
        type="range"
        min="1600"
        max="2000"
        step="1"
        v-model.number="timelineYear"
        class="timeline-slider"
      />
      <span class="timeline-year">2000</span>
      <span class="timeline-current">{{ timelineYear }}</span>
      <button class="timeline-play" @click="playTimeline">
        {{ animating ? '⏸' : '▶' }}
      </button>
    </div>
  </div>
</template>
