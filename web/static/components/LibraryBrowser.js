// LibraryBrowser.js — Hierarchical browse UI: source / composer / instrument
const LibraryBrowser = {
  template: `
    <div class="lib-browser" v-if="visible">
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
          <button :class="['lib-mode-tab', { active: browseMode === 'source' }]" @click="switchMode('source')">Source</button>
          <button :class="['lib-mode-tab', { active: browseMode === 'composer' }]" @click="switchMode('composer')">Composer</button>
          <button :class="['lib-mode-tab', { active: browseMode === 'instrument' }]" @click="switchMode('instrument')">Instrument</button>
        </div>

        <!-- Source list -->
        <div v-if="browseMode === 'source' && browseData" class="lib-cat-list">
          <div v-for="g in browseData.groups" :key="g.key" class="lib-cat-row"
               @click="drillInto({ source_key: g.key }, [{ label: g.label }])">
            <span>{{ g.label }}</span>
            <span class="lib-cat-count">{{ g.count.toLocaleString() }} ♪</span>
          </div>
        </div>

        <!-- Composer list (era accordion) -->
        <div v-if="browseMode === 'composer' && browseData" class="lib-cat-list">
          <template v-for="era in browseData.eras" :key="era.era">
            <div class="lib-era-header" @click="toggleEra(era.era)">
              <span>{{ expandedEras[era.era] ? '▼' : '▶' }} {{ era.label }}</span>
              <span class="lib-cat-count">{{ era.count.toLocaleString() }} ♪</span>
            </div>
            <div v-if="expandedEras[era.era]" class="lib-era-body">
              <div v-for="c in era.composers" :key="c.name" class="lib-cat-row"
                   @click="drillInto({ composer: c.name }, [{ label: era.label, action: () => goBack() }, { label: c.name }])">
                <span>{{ c.name }}</span>
                <span class="lib-cat-count">{{ c.count.toLocaleString() }} ♪</span>
              </div>
            </div>
          </template>
        </div>

        <!-- Instrument list -->
        <div v-if="browseMode === 'instrument' && browseData" class="lib-cat-list">
          <div v-for="g in browseData.groups" :key="g.key" class="lib-cat-row"
               @click="drillInto({ instrument: g.key }, [{ label: g.label }])">
            <span>{{ g.label }}</span>
            <span class="lib-cat-count">{{ g.count.toLocaleString() }} ♪</span>
          </div>
        </div>

        <div v-if="loading" class="lib-loading">Loading...</div>
      </template>

      <!-- Piece list view -->
      <template v-if="view === 'pieces'">
        <!-- Breadcrumb -->
        <div class="lib-breadcrumb">
          <a @click="goBack()">← Back</a>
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
        <div class="lib-list" ref="listArea">
          <template v-for="piece in pieces" :key="piece.id">
            <div class="lib-list-row" @click="playPiece(piece)">
              <span class="lib-row-title" :title="piece.title">
                <span class="lib-row-composer" v-if="!filterContext.composer">{{ piece.composer }} — </span>
                {{ piece.title }}
              </span>
              <span>{{ piece.tempo }}</span>
              <span>{{ formatDuration(piece.duration) }}</span>
              <span :class="diffClass(piece.difficulty)">{{ piece.difficulty?.toFixed(1) }}</span>
              <span v-if="piece.version_count > 1" class="lib-versions" @click.stop="toggleVersions(piece)">
                {{ piece.version_count }} ver.
              </span>
              <span v-else></span>
            </div>
            <!-- Expanded versions -->
            <div v-if="expandedGroups[piece.group_id]" class="lib-versions-list">
              <div v-for="v in expandedGroups[piece.group_id]" :key="v.id"
                   class="lib-list-row lib-version-row" @click="playPiece(v)">
                <span class="lib-row-title">↳ {{ v.title }} <small>({{ v.source_label }})</small></span>
                <span></span>
                <span>{{ formatDuration(v.duration) }}</span>
                <span></span>
                <span></span>
              </div>
            </div>
          </template>
        </div>

        <div v-if="loading" class="lib-loading">Loading...</div>

        <button v-if="pieces.length < total && !loading" @click="loadMore" class="lib-load-more">
          Load More ({{ pieces.length }} / {{ total.toLocaleString() }})
        </button>
      </template>
    </div>
  `,

  props: ['visible'],
  emits: ['close', 'play'],

  data() {
    return {
      view: 'browse',        // 'browse' | 'pieces'
      browseMode: 'source',  // 'source' | 'composer' | 'instrument'
      browseData: null,      // response from /library/browse
      expandedEras: {},      // { baroque: true, ... } for accordion

      // Piece list state
      pieces: [],
      total: 0,
      offset: 0,
      loading: false,

      // Current filter context (set when drilling into a category)
      filterContext: {},     // { source_key, composer, era, instrument }
      breadcrumb: [],        // [{ label, action }]

      // Search
      query: '',

      // Sort
      sortBy: 'title',
      sortOrder: 'asc',

      // Version expansion
      expandedGroups: {},    // { group_id: [versions...] }

      totalInDb: 0,
    };
  },

  watch: {
    visible(val) {
      if (val && !this.browseData) this.loadBrowse();
    },
  },

  methods: {
    // Load browse data for current mode
    async loadBrowse() {
      this.loading = true;
      try {
        const res = await fetch(`/api/midi/library/browse?mode=${this.browseMode}`);
        this.browseData = await res.json();
        // Get total count for header
        if (!this.totalInDb) {
          const sr = await fetch('/api/midi/library/search?limit=0');
          const sd = await sr.json();
          this.totalInDb = sd.total;
        }
      } catch (e) {
        console.error('Browse failed:', e);
      } finally {
        this.loading = false;
      }
    },

    // Switch browse mode tab
    switchMode(mode) {
      this.browseMode = mode;
      this.browseData = null;
      this.loadBrowse();
    },

    // Drill into a category (source, composer, instrument)
    async drillInto(filterCtx, crumbs) {
      this.filterContext = filterCtx;
      this.breadcrumb = crumbs;
      this.view = 'pieces';
      this.pieces = [];
      this.offset = 0;
      this.query = '';
      this.expandedGroups = {};
      await this.loadPieces();
    },

    // Load pieces for current filter context
    async loadPieces(append = false) {
      if (this.loading) return;
      this.loading = true;
      if (!append) {
        this.offset = 0;
        this.pieces = [];
      }
      try {
        const params = new URLSearchParams({
          limit: '50',
          offset: String(this.offset),
          sort: this.sortBy,
          order: this.sortOrder,
          dedupe: 'true',
        });
        if (this.query) params.set('q', this.query);
        for (const [k, v] of Object.entries(this.filterContext)) {
          if (v) params.set(k, v);
        }
        const res = await fetch('/api/midi/library/search?' + params);
        const data = await res.json();
        this.total = data.total;
        if (append) {
          this.pieces.push(...data.pieces);
        } else {
          this.pieces = data.pieces;
        }
      } catch (e) {
        console.error('Search failed:', e);
      } finally {
        this.loading = false;
      }
    },

    // Load more (pagination)
    async loadMore() {
      if (this.loading) return;
      this.offset += 50;
      await this.loadPieces(true);
    },

    // Search
    async search() {
      if (this.view === 'pieces') {
        this.offset = 0;
        this.pieces = [];
        await this.loadPieces();
      }
      // On browse view, search triggers drill-in with query
      else if (this.query.trim()) {
        this.filterContext = {};
        this.breadcrumb = [{ label: `Search: "${this.query}"` }];
        this.view = 'pieces';
        this.pieces = [];
        this.offset = 0;
        await this.loadPieces();
      }
    },

    // Go back to browse view
    goBack() {
      this.view = 'browse';
      this.pieces = [];
      this.total = 0;
      this.offset = 0;
      this.filterContext = {};
      this.breadcrumb = [];
      this.query = '';
      this.expandedGroups = {};
    },

    // Toggle era accordion
    toggleEra(era) {
      this.expandedEras = { ...this.expandedEras, [era]: !this.expandedEras[era] };
    },

    // Play a piece
    playPiece(piece) {
      this.$emit('play', piece);
    },

    // Toggle version expansion
    async toggleVersions(piece) {
      if (this.expandedGroups[piece.group_id]) {
        const copy = { ...this.expandedGroups };
        delete copy[piece.group_id];
        this.expandedGroups = copy;
        return;
      }
      try {
        const res = await fetch(`/api/midi/library/group/${piece.group_id}`);
        const data = await res.json();
        this.expandedGroups = {
          ...this.expandedGroups,
          [piece.group_id]: data.pieces.filter(p => p.id !== piece.id),
        };
      } catch (e) {
        console.error('Failed to load versions:', e);
      }
    },

    formatDuration(sec) {
      if (!sec) return '0:00';
      const m = Math.floor(sec / 60);
      const s = Math.floor(sec % 60);
      return m + ':' + s.toString().padStart(2, '0');
    },

    diffClass(d) {
      if (!d) return 'diff-na';
      if (d <= 3) return 'diff-easy';
      if (d <= 6) return 'diff-medium';
      if (d <= 8) return 'diff-hard';
      return 'diff-expert';
    },
  },
};
