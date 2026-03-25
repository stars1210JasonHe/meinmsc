import { defineStore } from 'pinia'

export const usePlayerStore = defineStore('player', {
  state: () => ({
    // Current piece
    currentData: null,      // { id, notes, meta, tracks }
    currentComposer: '',

    // Transport
    repeatMode: localStorage.getItem('meinmsc_repeat') || 'off',
    shuffleOn: localStorage.getItem('meinmsc_shuffle') === 'true',
    shuffledOrder: [],
    shuffleIndex: 0,

    // Playlist
    currentPlaylistId: null,
    playlistData: [],

    // HQ mode
    hqMode: false,
    hqAudio: null,
    hqResumeTime: 0,
    hqWasActive: false,

    // Playback UI state
    isPlaying: false,
    currentTime: 0,

    // Cover art
    coverGenId: 0,
    bgGenId: 0,
    lastUserMood: '',
  }),

  getters: {
    duration: (state) => state.currentData?.meta?.duration || 0,
    title: (state) => state.currentData?.meta?.title || '',
    hasData: (state) => !!state.currentData,
  },

  actions: {
    setCurrentData(data) {
      this.currentData = data
      const parts = (data.meta?.title || '').split(' ')
      this.currentComposer = parts[0] === 'Ref' ? parts[1] || '' : parts[0] || ''
    },

    setRepeatMode(mode) {
      this.repeatMode = mode
      localStorage.setItem('meinmsc_repeat', mode)
    },

    toggleShuffle() {
      this.shuffleOn = !this.shuffleOn
      localStorage.setItem('meinmsc_shuffle', String(this.shuffleOn))
    },

    setHQMode(enabled) {
      this.hqMode = enabled
    },

    setHQAudio(audio) {
      this.hqAudio = audio
    },

    getCurrentPlaylistIdx() {
      if (!this.playlistData.length || !this.currentData?.id) return -1
      return this.playlistData.findIndex(p => p.id === this.currentData.id)
    },

    buildShuffledOrder(excludeCurrentIdx) {
      const indices = Array.from({ length: this.playlistData.length }, (_, i) => i)
      for (let i = indices.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1))
        ;[indices[i], indices[j]] = [indices[j], indices[i]]
      }
      if (excludeCurrentIdx !== undefined && excludeCurrentIdx >= 0) {
        const pos = indices.indexOf(excludeCurrentIdx)
        if (pos > 0) {
          indices.splice(pos, 1)
          indices.unshift(excludeCurrentIdx)
        }
      }
      this.shuffledOrder = indices
      this.shuffleIndex = 0
    },
  },
})
