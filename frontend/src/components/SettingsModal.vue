<script setup>
import { ref, watch } from 'vue'
import { useUIStore } from '../stores/ui'

const uiStore = useUIStore()

const emit = defineEmits(['apply', 'close'])

const props = defineProps({
  visible: Boolean,
})

const maxSpeed = ref(uiStore.settings.maxSpeed || 3)
const maxVolume = ref(uiStore.settings.maxVolume || 200)
const defaultVolume = ref(uiStore.settings.defaultVolume || 80)
const waterfallWindow = ref(uiStore.settings.waterfallWindow || 6)
const coverOpacity = ref(uiStore.settings.coverOpacity || 30)
const crossfade = ref(uiStore.settings.crossfade || 0)

// Sync when modal opens
watch(
  () => props.visible,
  (val) => {
    if (val) {
      maxSpeed.value = uiStore.settings.maxSpeed || 3
      maxVolume.value = uiStore.settings.maxVolume || 200
      defaultVolume.value = uiStore.settings.defaultVolume || 80
      waterfallWindow.value = uiStore.settings.waterfallWindow || 6
      coverOpacity.value = uiStore.settings.coverOpacity || 30
      crossfade.value = uiStore.settings.crossfade || 0
    }
  }
)

function resetDefaults() {
  maxSpeed.value = 3
  maxVolume.value = 200
  defaultVolume.value = 80
  waterfallWindow.value = 6
  coverOpacity.value = 30
  crossfade.value = 0
  uiStore.resetSettings()
  emit('apply', {
    maxSpeed: 3,
    maxVolume: 200,
    defaultVolume: 80,
    waterfallWindow: 6,
    coverOpacity: 30,
    crossfade: 0,
  })
  emit('close')
}

function apply() {
  const settings = {
    maxSpeed: Number(maxSpeed.value),
    maxVolume: Number(maxVolume.value),
    defaultVolume: Number(defaultVolume.value),
    waterfallWindow: Number(waterfallWindow.value),
    coverOpacity: Number(coverOpacity.value),
    crossfade: Number(crossfade.value),
  }
  uiStore.saveSettings(settings)
  emit('apply', settings)
  emit('close')
}

function onOverlayClick(e) {
  if (e.target === e.currentTarget) emit('close')
}
</script>

<template>
  <div id="settings-modal" class="modal" :class="{ hidden: !visible }" @click="onOverlayClick">
    <div class="modal-content" style="max-width:400px">
      <div class="modal-header">
        <h2>&#9881; Settings</h2>
        <button @click="$emit('close')">&times;</button>
      </div>
      <div class="settings-body">
        <div class="setting-row">
          <label>Max Speed</label>
          <input type="number" v-model.number="maxSpeed" min="1" max="10" step="0.5" />
          <span>x</span>
        </div>
        <div class="setting-row">
          <label>Max Volume</label>
          <input type="number" v-model.number="maxVolume" min="100" max="500" step="10" />
          <span>%</span>
        </div>
        <div class="setting-row">
          <label>Default Volume</label>
          <input type="number" v-model.number="defaultVolume" min="0" max="200" step="5" />
          <span>%</span>
        </div>
        <div class="setting-row">
          <label>Waterfall Window</label>
          <input type="number" v-model.number="waterfallWindow" min="2" max="30" step="1" />
          <span>sec</span>
        </div>
        <div class="setting-row">
          <label>Cover Opacity</label>
          <input type="number" v-model.number="coverOpacity" min="0" max="100" step="5" />
          <span>%</span>
        </div>
        <div class="setting-row">
          <label>Crossfade</label>
          <select v-model.number="crossfade">
            <option :value="0">Off</option>
            <option :value="0.5">0.5s</option>
            <option :value="1">1s</option>
            <option :value="2">2s</option>
          </select>
        </div>
        <div style="display:flex;gap:8px;justify-content:flex-end">
          <button @click="resetDefaults">Reset Default</button>
          <button @click="apply">Apply</button>
        </div>
      </div>
    </div>
  </div>
</template>
