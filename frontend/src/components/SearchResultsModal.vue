<script setup>
import { ref } from 'vue'

const emit = defineEmits(['select', 'close'])

const props = defineProps({
  visible: Boolean,
  candidates: { type: Array, default: () => [] },
})

function onSelect(candidate, idx) {
  emit('select', candidate, idx)
}

function onOverlayClick(e) {
  if (e.target === e.currentTarget) emit('close')
}
</script>

<template>
  <div
    id="search-results-modal"
    class="modal"
    :class="{ hidden: !visible }"
    @click="onOverlayClick"
  >
    <div class="modal-content" style="max-width:600px">
      <div class="modal-header">
        <h2>Choose a version</h2>
        <button @click="$emit('close')">&times;</button>
      </div>
      <div id="search-results-body">
        <div
          v-for="(c, i) in candidates"
          :key="i"
          class="search-result"
          @click="onSelect(c, i)"
        >
          <span class="sr-rank">{{ c.ai_rank || i + 1 }}</span>
          <div class="sr-info">
            <div class="sr-title">{{ c.title }}</div>
            <div class="sr-meta">
              {{ c.track_count ? `${c.track_count} tracks \u00B7 ${(c.instruments || []).join(', ')}` : c.source }}
            </div>
            <div v-if="c.ai_reason" class="sr-reason">{{ c.ai_reason }}</div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
