import { defineStore } from 'pinia'

const DEFAULT_SETTINGS = {
  maxSpeed: 3,
  maxVolume: 200,
  defaultVolume: 80,
  waterfallWindow: 6,
  coverOpacity: 30,
  crossfade: 0,
}

export const useUIStore = defineStore('ui', {
  state: () => ({
    viewMode: 'pianoroll',  // 'pianoroll' | 'notation'
    notationLoading: false,
    theme: document.body.getAttribute('data-theme') || 'dark',
    showLibrary: false,
    showSettings: false,
    showSearchResults: false,
    showPlaylist: false,
    showDashboard: false,
    showMap: false,
    settings: { ...DEFAULT_SETTINGS, ...JSON.parse(localStorage.getItem('meinmsc_settings') || '{}') },
  }),

  actions: {
    toggleTheme() {
      this.theme = this.theme === 'dark' ? 'light' : 'dark'
      document.body.setAttribute('data-theme', this.theme)
    },

    setViewMode(mode) {
      this.viewMode = mode
    },

    saveSettings(newSettings) {
      this.settings = { ...this.settings, ...newSettings }
      localStorage.setItem('meinmsc_settings', JSON.stringify(this.settings))
    },

    resetSettings() {
      this.settings = { ...DEFAULT_SETTINGS }
      localStorage.removeItem('meinmsc_settings')
    },
  },
})
