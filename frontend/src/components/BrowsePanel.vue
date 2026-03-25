<script setup>
import { ref, watch, onMounted } from 'vue'

const emit = defineEmits(['search', 'play-piece-by-id'])

const props = defineProps({
  aiProvider: { type: String, default: 'openai' },
})

const chatInput = ref('')
const chatMessages = ref([])
const chatSending = ref(false)
const recentPlayed = ref([])
const chatAreaRef = ref(null)

const starterQuestions = [
  'Recommend some relaxing piano pieces',
  'Most famous classical music',
  'Something energetic for working out',
  'Sad and emotional pieces',
  'Music for studying',
]

const quickPicks = [
  {
    mood: 'Calm & Peaceful',
    items: [
      { query: 'Bach BWV 846', composer: 'Bach', title: 'Prelude in C' },
      { query: 'Chopin Nocturne Op 9 No 2', composer: 'Chopin', title: 'Nocturne Op.9' },
      { query: 'Moonlight Sonata', composer: 'Beethoven', title: 'Moonlight' },
    ],
  },
  {
    mood: 'Energetic & Fun',
    items: [
      { query: 'Mozart Alla Turca', composer: 'Mozart', title: 'Alla Turca' },
      { query: 'Bach BWV 772', composer: 'Bach', title: 'Invention No.1' },
      { query: 'Fur Elise', composer: 'Beethoven', title: 'Fur Elise' },
    ],
  },
  {
    mood: 'Intense & Dramatic',
    items: [
      { query: 'Chopin Revolutionary', composer: 'Chopin', title: 'Revolutionary' },
      { query: 'Pathetique', composer: 'Beethoven', title: 'Pathetique' },
      { query: 'Bach BWV 847', composer: 'Bach', title: 'Prelude C Minor' },
    ],
  },
  {
    mood: 'Complex & Intellectual',
    items: [
      { query: 'Bach BWV 988', composer: 'Bach', title: 'Goldberg Var.' },
      { query: 'Chopin Ballade 1', composer: 'Chopin', title: 'Ballade No.1' },
      { query: 'Mozart K545', composer: 'Mozart', title: 'Sonata K.545' },
    ],
  },
  {
    mood: 'Sad & Emotional',
    items: [
      { query: 'Chopin Tristesse', composer: 'Chopin', title: 'Tristesse' },
      { query: 'Chopin Op 9 No 1', composer: 'Chopin', title: 'Nocturne Op.9 No.1' },
      { query: 'Chopin Raindrop', composer: 'Chopin', title: 'Raindrop' },
    ],
  },
]

function scrollChat() {
  const el = chatAreaRef.value
  if (el) {
    const msgs = el.querySelector('#chat-messages')
    if (msgs) msgs.scrollTop = msgs.scrollHeight
  }
}

async function sendChat() {
  const msg = chatInput.value.trim()
  if (!msg) return
  // Save mood for cover art (emitted upstream)
  chatMessages.value.push({ role: 'user', text: msg })
  chatInput.value = ''
  chatSending.value = true
  // Add typing indicator
  chatMessages.value.push({ role: 'ai', text: '', typing: true })
  scrollChat()

  try {
    const res = await fetch('/api/midi/recommend', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: msg, provider: props.aiProvider }),
    })
    const data = await res.json()
    // Remove typing indicator
    chatMessages.value = chatMessages.value.filter((m) => !m.typing)

    let html = data.message || 'Here are some suggestions:'
    const suggestions = data.suggestions || []
    const follow_ups = data.follow_ups || []
    chatMessages.value.push({ role: 'ai', html, suggestions, follow_ups })
    scrollChat()
  } catch (err) {
    chatMessages.value = chatMessages.value.filter((m) => !m.typing)
    chatMessages.value.push({
      role: 'ai',
      text: 'Sorry, something went wrong. Try again or pick a piece below.',
    })
  } finally {
    chatSending.value = false
  }
}

function onChatKeydown(e) {
  if (e.key === 'Enter') sendChat()
}

function pickQuick(query) {
  emit('search', query)
}

async function pickSuggestion(suggestion) {
  if (suggestion.id) {
    emit('play-piece-by-id', suggestion.id)
    return
  }
  // Try local library FTS before going to external search
  try {
    const q = suggestion.query || `${suggestion.composer} ${suggestion.title}`
    const res = await fetch(`/api/library/search?q=${encodeURIComponent(q)}&limit=1`)
    if (res.ok) {
      const data = await res.json()
      if (data.pieces && data.pieces.length > 0) {
        emit('play-piece-by-id', data.pieces[0].id)
        return
      }
    }
  } catch (e) { /* fall through */ }
  // Fallback to external search
  emit('search', suggestion.query)
}

function playRecent(pieceId) {
  emit('play-piece-by-id', pieceId)
}

async function loadRecentPlayed() {
  try {
    const res = await fetch('/api/midi/recent')
    recentPlayed.value = await res.json()
  } catch (e) {
    /* silent */
  }
}

// Expose for parent to call when switching to browse
defineExpose({
  loadRecentPlayed,
  appendChat(text, role) {
    chatMessages.value.push({ role, text })
    scrollChat()
  },
  get lastUserMood() {
    // Find the last user message
    for (let i = chatMessages.value.length - 1; i >= 0; i--) {
      if (chatMessages.value[i].role === 'user') return chatMessages.value[i].text
    }
    return ''
  },
})

// Persist chat to sessionStorage
watch(chatMessages, (msgs) => {
  const saveable = msgs.filter(m => !m.typing)
  if (saveable.length) {
    sessionStorage.setItem('meinmsc_chat', JSON.stringify(saveable))
  }
}, { deep: true })

onMounted(() => {
  loadRecentPlayed()
  // Restore chat from sessionStorage
  try {
    const saved = sessionStorage.getItem('meinmsc_chat')
    if (saved) chatMessages.value = JSON.parse(saved)
  } catch (e) { /* ignore */ }
})
</script>

<template>
  <div id="browse-panel">
    <div id="recommend-section">
      <h2>What would you like to hear?</h2>
      <p class="subtitle">Tell me your mood, and I'll find the perfect piece for you</p>
      <div id="chat-area" ref="chatAreaRef">
        <div id="chat-messages">
          <template v-for="(msg, i) in chatMessages" :key="i">
            <div v-if="msg.typing" class="chat-msg ai typing">
              <span class="dot"></span><span class="dot"></span><span class="dot"></span>
            </div>
            <div v-else :class="['chat-msg', msg.role]">
              <template v-if="msg.html">
                <span v-html="msg.html"></span>
                <template v-if="msg.suggestions && msg.suggestions.length">
                  <br /><br />
                  <template v-for="s in msg.suggestions" :key="s.query">
                    <button
                      class="suggestion-btn"
                      @click="pickSuggestion(s)"
                    >{{ s.composer }} &mdash; {{ s.title }}</button>
                    <span
                      v-if="s.reason"
                      style="font-size:12px;color:var(--text-muted)"
                    >{{ s.reason }}</span>
                    <br v-if="s.reason" />
                  </template>
                </template>
                <div v-if="msg.follow_ups && msg.follow_ups.length" class="suggestion-chips">
                  <button v-for="q in msg.follow_ups" :key="q" class="chip"
                    @click="chatInput = q; sendChat()">{{ q }}</button>
                </div>
              </template>
              <template v-else>{{ msg.text }}</template>
            </div>
          </template>
        </div>
        <div v-if="chatMessages.length === 0" class="suggestion-chips" style="justify-content: center;">
          <button v-for="q in starterQuestions" :key="q" class="chip"
            @click="chatInput = q; sendChat()">{{ q }}</button>
        </div>
        <div id="chat-input-row">
          <input
            type="text"
            id="chat-input"
            v-model="chatInput"
            placeholder="e.g. I'm feeling stressed, something calming..."
            @keydown="onChatKeydown"
          />
          <button id="chat-send" :disabled="chatSending" @click="sendChat">
            {{ chatSending ? '...' : 'Ask' }}
          </button>
        </div>
      </div>
    </div>

    <div id="recent-played" :class="{ hidden: recentPlayed.length === 0 }">
      <p class="label">Recently Played</p>
      <div id="recent-list" class="browse-grid">
        <button
          v-for="p in recentPlayed"
          :key="p.id"
          class="browse-item"
          @click="playRecent(p.id)"
        >
          {{ p.composer || '' }}<br /><small>{{ p.title }}</small>
        </button>
      </div>
    </div>

    <div id="quick-picks">
      <p class="label">Or pick a classic:</p>
      <div v-for="section in quickPicks" :key="section.mood" class="mood-section">
        <p class="mood-label">{{ section.mood }}</p>
        <div class="browse-grid">
          <button
            v-for="item in section.items"
            :key="item.query"
            class="browse-item"
            @click="pickQuick(item.query)"
          >
            {{ item.composer }}<br /><small>{{ item.title }}</small>
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
