// app.js — Main application controller
(async function main() {
  // DOM refs
  const searchInput = document.getElementById("search-input");
  const searchBtn = document.getElementById("search-btn");
  const fileInput = document.getElementById("file-input");
  const playBtn = document.getElementById("play-btn");
  const seekBar = document.getElementById("seek-bar");
  const timeCurrent = document.getElementById("time-current");
  const timeTotal = document.getElementById("time-total");
  const speedSlider = document.getElementById("speed-slider");
  const speedLabel = document.getElementById("speed-label");
  const instrumentSelect = document.getElementById("instrument-select");
  const styleSelect = document.getElementById("style-select");
  const aiProvider = document.getElementById("ai-provider");
  const themeToggle = document.getElementById("theme-toggle");
  const coverBg = document.getElementById("cover-bg");
  const ghostInfo = document.getElementById("ghost-info");
  const ghostTitle = document.getElementById("ghost-title");
  const ghostDetail = document.getElementById("ghost-detail");

  const browsePanel = document.getElementById("browse-panel");
  const dashboard = document.getElementById("dashboard");
  const chatInput = document.getElementById("chat-input");
  const chatSend = document.getElementById("chat-send");
  const chatMessages = document.getElementById("chat-messages");

  // Notation view DOM refs
  const notationToggle = document.getElementById("notation-toggle");
  const sheetMusicContainer = document.getElementById("sheet-music-container");
  const notationLoadingEl = document.getElementById("notation-loading");
  const notationErrorEl = document.getElementById("notation-error");

  // State
  let currentData = null;
  let currentComposer = "";
  let lastUserMood = "";  // saves user's chat mood for cover art generation
  let coverGenId = 0;     // increments on each piece load — stale responses ignored
  let bgGenId = 0;

  // Notation view state
  let viewMode = "pianoroll"; // "pianoroll" | "notation"
  let notationLoading = false;
  let notationAbort = null; // AbortController for inflight fetch

  // Transport state
  let repeatMode = localStorage.getItem("meinmsc_repeat") || "off"; // "off" | "all" | "one"
  let shuffleOn = localStorage.getItem("meinmsc_shuffle") === "true";
  let crossfadeDuration = 0;
  let shuffledOrder = [];
  let shuffleIndex = 0;

  // Playlist state (declared early — referenced by updateUpNext at init time)
  let currentPlaylistId = null;
  let playlistData = [];

  // --- Notation toggle ---
  async function toggleNotation() {
    if (!currentData || !currentData.id) return;
    // Don't toggle notation while HQ is rendering
    if (hqBtn.disabled) return;

    // If loading, cancel and return to piano roll
    if (notationLoading) {
      if (notationAbort) notationAbort.abort();
      notationLoading = false;
      notationLoadingEl.classList.add("hidden");
      return;
    }

    if (viewMode === "pianoroll") {
      // Switch to notation
      if (SheetMusic.isLoaded()) {
        // Already loaded — just toggle visibility
        viewMode = "notation";
        document.getElementById("piano-roll").style.display = "none";
        sheetMusicContainer.classList.remove("hidden");
        notationToggle.innerHTML = "&#127929;";
      } else {
        // First time — load OSMD + fetch MusicXML
        notationLoading = true;
        notationLoadingEl.classList.remove("hidden");
        notationAbort = new AbortController();
        try {
          await SheetMusic.init(sheetMusicContainer);
          const res = await fetch(`/api/midi/${currentData.id}/musicxml`, {
            signal: notationAbort.signal,
          });
          if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            throw new Error(err.detail || `HTTP ${res.status}`);
          }
          const data = await res.json();

          // Show container BEFORE render — OSMD needs visible dimensions to layout
          viewMode = "notation";
          document.getElementById("piano-roll").style.display = "none";
          sheetMusicContainer.classList.remove("hidden");

          await SheetMusic.load(data.musicxml, data.time_map);

          // Snap cursor to current playback position (audio kept playing during load)
          const now = hqMode && hqAudio ? hqAudio.currentTime : Player.currentTime();
          if (now > 0) SheetMusic.update(now);

          notationToggle.innerHTML = "&#127929;";
        } catch (err) {
          if (err.name === "AbortError") return; // user cancelled
          // Show error, auto-dismiss after 3s
          notationErrorEl.textContent = err.message || "Notation not available";
          notationErrorEl.classList.remove("hidden");
          setTimeout(() => notationErrorEl.classList.add("hidden"), 3000);
        } finally {
          notationLoading = false;
          notationLoadingEl.classList.add("hidden");
          notationAbort = null;
        }
      }
    } else {
      // Switch back to piano roll
      viewMode = "pianoroll";
      document.getElementById("piano-roll").style.display = "";
      sheetMusicContainer.classList.add("hidden");
      notationToggle.innerHTML = "&#9834;";
    }
  }

  notationToggle.addEventListener("click", toggleNotation);

  // --- Browse panel: quick picks ---
  document.querySelectorAll(".browse-item").forEach(btn => {
    btn.addEventListener("click", () => {
      searchInput.value = btn.dataset.query;
      doSearch();
    });
  });

  // --- AI Chat ---
  chatSend.addEventListener("click", sendChat);
  chatInput.addEventListener("keydown", (e) => { if (e.key === "Enter") sendChat(); });

  async function sendChat() {
    const msg = chatInput.value.trim();
    if (!msg) return;
    lastUserMood = msg;  // save for cover art
    appendChat(msg, "user");
    chatInput.value = "";
    chatSend.disabled = true;
    chatSend.textContent = "...";
    // Show typing indicator
    const typingDiv = document.createElement("div");
    typingDiv.className = "chat-msg ai typing";
    typingDiv.innerHTML = '<span class="dot"></span><span class="dot"></span><span class="dot"></span>';
    chatMessages.appendChild(typingDiv);
    chatMessages.scrollTop = chatMessages.scrollHeight;
    try {
      const res = await fetch("/api/midi/recommend", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: msg, provider: aiProvider.value }),
      });
      const data = await res.json();
      typingDiv.remove();
      let html = data.message || "Here are some suggestions:";
      if (data.suggestions && data.suggestions.length > 0) {
        html += "<br><br>";
        for (const s of data.suggestions) {
          html += `<button class="suggestion-btn" data-query="${s.query}">${s.composer} — ${s.title}</button> `;
          if (s.reason) html += `<span style="font-size:12px;color:var(--text-muted)">${s.reason}</span><br>`;
        }
      }
      appendChat(html, "ai", true);
      chatMessages.querySelectorAll(".suggestion-btn").forEach(btn => {
        btn.addEventListener("click", () => {
          searchInput.value = btn.dataset.query;
          doSearch();  // lastUserMood is already saved, will be used in fetchCover
        });
      });
    } catch (err) {
      typingDiv.remove();
      appendChat("Sorry, something went wrong. Try again or pick a piece below.", "ai");
    } finally {
      chatSend.disabled = false;
      chatSend.textContent = "Ask";
    }
  }

  function appendChat(text, role, isHtml = false) {
    const div = document.createElement("div");
    div.className = `chat-msg ${role}`;
    if (isHtml) div.innerHTML = text; else div.textContent = text;
    chatMessages.appendChild(div);
    chatMessages.scrollTop = chatMessages.scrollHeight;
  }

  const backBtn = document.getElementById("back-btn");

  let coverFxReady = false;

  function showDashboard() {
    browsePanel.classList.add("hidden");
    dashboard.classList.remove("hidden");
    backBtn.classList.remove("hidden");
    stopHQ();
    Keyboard.create(document.getElementById("keyboard-container"));
    PianoRoll.init(document.getElementById("piano-roll"));
    Waveform.init(document.getElementById("waveform"));
    loadPlaylists();
    if (!coverFxReady) {
      CoverFX.init(document.getElementById("cover-gl"));
      coverFxReady = true;
    }
  }

  function showBrowse() {
    Player.stop();
    Keyboard.clear();
    CoverFX.reset();
    dashboard.classList.add("hidden");
    browsePanel.classList.remove("hidden");
    backBtn.classList.add("hidden");
    stopHQ();
    playlistPanel.classList.add("hidden");
    document.getElementById("track-mixer").classList.add("hidden");
    notationToggle.classList.add("hidden");
    loadRecentPlayed();
    coverBg.style.backgroundImage = "";
    sessionStorage.removeItem("meinmsc_piece");
  }

  backBtn.addEventListener("click", showBrowse);

  window.addEventListener("resize", () => {
    if (!dashboard.classList.contains("hidden")) {
      Keyboard.create(document.getElementById("keyboard-container"));
      PianoRoll.resize();
      if (viewMode === "notation" && SheetMusic.isLoaded()) {
        SheetMusic.resize();
      }
    }
  });

  // --- Search ---
  searchBtn.addEventListener("click", doSearch);
  searchInput.addEventListener("keydown", (e) => { if (e.key === "Enter") doSearch(); });

  async function doSearch() {
    const q = searchInput.value.trim();
    if (!q) return;
    searchBtn.textContent = "Searching...";
    searchBtn.disabled = true;
    try {
      const res = await fetch(`/api/midi/search-multi?q=${encodeURIComponent(q)}`);
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Not found" }));
        throw new Error(err.detail || "Not found");
      }
      const data = await res.json();

      // If direct result (auto-play), load it
      if (data.id && data.notes) {
        loadPiece(data, q);
      } else if (data.candidates && data.candidates.length > 0) {
        // Show selection modal
        showSearchResults(q, data.candidates);
      } else {
        throw new Error("No results found");
      }
    } catch (err) {
      appendChat(`Could not find: ${err.message}`, "ai");
    } finally {
      searchBtn.textContent = "Search";
      searchBtn.disabled = false;
    }
  }

  // --- Search results selection ---
  const searchResultsModal = document.getElementById("search-results-modal");
  document.getElementById("search-results-close").addEventListener("click", () => searchResultsModal.classList.add("hidden"));
  searchResultsModal.addEventListener("click", (e) => { if (e.target === searchResultsModal) searchResultsModal.classList.add("hidden"); });

  function showSearchResults(query, candidates) {
    const body = document.getElementById("search-results-body");
    body.innerHTML = candidates.map((c, i) => {
      const meta = c.track_count ? `${c.track_count} tracks · ${(c.instruments || []).join(', ')}` : c.source;
      return `
      <div class="search-result" data-idx="${i}">
        <span class="sr-rank">${c.ai_rank || i + 1}</span>
        <div class="sr-info">
          <div class="sr-title">${c.title}</div>
          <div class="sr-meta">${meta}</div>
          ${c.ai_reason ? `<div class="sr-reason">${c.ai_reason}</div>` : ''}
        </div>
      </div>`;
    }).join("");
    searchResultsModal.classList.remove("hidden");

    body.querySelectorAll(".search-result").forEach(el => {
      el.addEventListener("click", async () => {
        const c = candidates[Number(el.dataset.idx)];
        el.querySelector(".sr-meta").textContent = "Loading...";
        searchResultsModal.classList.add("hidden");
        searchBtn.textContent = "Loading...";
        searchBtn.disabled = true;
        try {
          const res = await fetch("/api/midi/play-candidate", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              midi_path: c.midi_path || "",
              url: c.url || "",
              filename: c.filename || "",
              source: c.source || "search",
            }),
          });
          if (!res.ok) throw new Error("Failed to load");
          loadPiece(await res.json(), query);
        } catch (e) {
          appendChat(`Failed to load piece: ${e.message}`, "ai");
        } finally {
          searchBtn.textContent = "Search";
          searchBtn.disabled = false;
        }
      });
    });
  }

  // --- Upload ---
  fileInput.addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    try {
      const res = await fetch("/api/midi/upload", { method: "POST", body: form });
      if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Upload failed");
      loadPiece(await res.json(), file.name);
    } catch (err) { alert(`Upload failed: ${err.message}`); }
  });

  // --- Load piece ---
  function loadPiece(data, query = "") {
    currentData = data;

    // Reset notation view
    if (viewMode === "notation") {
      viewMode = "pianoroll";
      document.getElementById("piano-roll").style.display = "";
      sheetMusicContainer.classList.add("hidden");
    }
    SheetMusic.destroy();
    notationToggle.innerHTML = "&#9834;";

    showDashboard();
    Player.stop();
    Keyboard.clear();

    PianoRoll.setNotes(data.notes);
    PianoRoll.setTracks(data.tracks || []);
    Player.load(data.notes, data.meta, data.tracks || []);

    // Metadata bar
    document.getElementById("meta-title").textContent = data.meta.title;
    document.getElementById("meta-tempo").textContent = `${data.meta.tempo} BPM`;
    document.getElementById("meta-key").textContent = data.meta.keySignature;
    document.getElementById("meta-time-sig").textContent = data.meta.timeSignature.join("/");

    // Enable controls
    playBtn.disabled = false;
    notationToggle.classList.remove("hidden");
    seekBar.disabled = false;
    seekBar.max = Math.ceil(data.meta.duration);
    seekBar.value = 0;
    timeCurrent.textContent = "0:00";
    timeTotal.textContent = formatTime(data.meta.duration);
    playBtn.innerHTML = "&#9654;";
    PianoRoll.draw(0);

    // Extract composer from title (best effort)
    const titleParts = data.meta.title.split(" ");
    currentComposer = titleParts[0] === "Ref" ? titleParts[1] || "" : titleParts[0] || "";

    // Build track mixer
    buildTrackMixer(data.tracks || []);

    // Fetch background + cover art (async, non-blocking)
    fetchBackground(data.meta.title, currentComposer);
    fetchCover(data.meta.title, currentComposer, lastUserMood || query);

    // Update fav icon for this piece
    updateFavIcon();

    // Auto-enter HQ if previous track was HQ
    if (hqWasActive) {
      hqWasActive = false;
      setTimeout(() => hqBtn.click(), 500);
    }

    updateUpNext();

    // Save state for page refresh recovery
    sessionStorage.setItem("meinmsc_piece", JSON.stringify({ data, query: query || searchInput.value }));
  }

  // --- Background info (ghost text) ---
  async function fetchBackground(title, composer) {
    const myId = ++bgGenId;
    ghostTitle.textContent = title;
    ghostDetail.textContent = "";
    try {
      const res = await fetch("/api/midi/background", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title, composer, provider: aiProvider.value }),
      });
      if (myId !== bgGenId) return; // stale — user switched piece
      const bg = await res.json();
      if (bg.background) {
        ghostTitle.textContent = `${composer} · ${title}`;
        let detail = bg.background;
        if (bg.era && bg.year) detail += `\n${bg.era}, ${bg.year}`;
        if (bg.fun_fact) detail += `\n\n${bg.fun_fact}`;
        ghostDetail.textContent = detail;
      }
    } catch (e) { /* silent */ }
  }

  // --- Cover art (background image + thumbnail) ---
  const coverThumb = document.getElementById("cover-thumb");
  const coverLoading = document.getElementById("cover-loading");

  async function fetchCover(title, composer, userQuery) {
    const myId = ++coverGenId;
    coverBg.style.backgroundImage = "";
    coverThumb.classList.remove("loaded");
    coverLoading.classList.add("active");
    try {
      const res = await fetch("/api/midi/cover", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title, composer,
          mood: currentData?.meta?.keySignature || "",
          user_query: userQuery,
          style: styleSelect.value,
          provider: "google",  // Nano Banana default for image generation
        }),
      });
      if (myId !== coverGenId) return; // stale — user switched piece or style
      const data = await res.json();
      if (data.image_url) {
        const imgUrl = data.image_url + "?t=" + Date.now();
        // Load into WebGL
        CoverFX.reset();
        CoverFX.loadImage(imgUrl);
        // Also set fallback bg + thumbnail
        coverBg.style.backgroundImage = `url(${imgUrl})`;
        coverBg.style.opacity = "0"; // hide CSS bg, WebGL handles it
        coverThumb.src = imgUrl;
        coverThumb.classList.add("loaded");
      }
    } catch (e) { /* silent */ }
    if (myId === coverGenId) coverLoading.classList.remove("active");
  }

  // --- Track mixer ---
  const trackMixer = document.getElementById("track-mixer");

  function buildTrackMixer(trackList) {
    if (!trackList || trackList.length <= 1) {
      trackMixer.classList.add("hidden");
      return;
    }
    trackMixer.classList.remove("hidden");
    trackMixer.innerHTML = trackList.map(t => `
      <div class="track-item">
        <span class="track-color" style="background:${t.color}"></span>
        <span class="track-name" title="${t.instrument}">${t.instrument}</span>
        <button class="track-mute" data-track="${t.track}" title="Mute">M</button>
      </div>
    `).join("");

    trackMixer.querySelectorAll(".track-mute").forEach(btn => {
      btn.addEventListener("click", () => {
        const trackIdx = Number(btn.dataset.track);
        const isMuted = btn.classList.toggle("muted");
        Player.setTrackMuted(trackIdx, isMuted);
      });
    });
  }

  // --- Cover fullscreen ---
  const coverFullscreen = document.getElementById("cover-fullscreen");
  const coverFullImg = document.getElementById("cover-full-img");
  const coverFullClose = document.getElementById("cover-full-close");

  let coverZoom = 1;

  document.getElementById("cover-thumb-wrapper").addEventListener("click", () => {
    if (coverThumb.src && coverThumb.classList.contains("loaded")) {
      coverFullImg.src = coverThumb.src;
      coverZoom = 1;
      coverFullImg.style.transform = "scale(1)";
      coverFullImg.classList.remove("zoomed");
      coverFullscreen.classList.remove("hidden");
    }
  });
  coverFullClose.addEventListener("click", () => coverFullscreen.classList.add("hidden"));
  coverFullscreen.addEventListener("click", (e) => {
    if (e.target === coverFullscreen) coverFullscreen.classList.add("hidden");
  });

  document.getElementById("cover-zoom-in").addEventListener("click", (e) => {
    e.stopPropagation();
    coverZoom = Math.min(coverZoom + 0.5, 5);
    coverFullImg.style.transform = `scale(${coverZoom})`;
    if (coverZoom > 1) coverFullImg.classList.add("zoomed");
  });
  document.getElementById("cover-zoom-out").addEventListener("click", (e) => {
    e.stopPropagation();
    coverZoom = Math.max(coverZoom - 0.5, 0.5);
    coverFullImg.style.transform = `scale(${coverZoom})`;
    if (coverZoom <= 1) coverFullImg.classList.remove("zoomed");
  });
  document.getElementById("cover-zoom-reset").addEventListener("click", (e) => {
    e.stopPropagation();
    coverZoom = 1;
    coverFullImg.style.transform = "scale(1)";
    coverFullImg.classList.remove("zoomed");
  });
  document.getElementById("cover-save").addEventListener("click", (e) => {
    e.stopPropagation();
    const a = document.createElement("a");
    a.href = coverFullImg.src;
    a.download = `cover_${(currentData?.meta?.title || "art").replace(/\s+/g, "_")}.png`;
    a.click();
  });

  // Style picker — regenerate cover on change
  styleSelect.addEventListener("change", () => {
    if (currentData) {
      fetchCover(currentData.meta.title, currentComposer, "");
    }
  });

  // --- Playback controls ---
  playBtn.addEventListener("click", () => {
    if (hqMode && hqAudio) {
      // HQ mode play/pause
      if (hqAudio.paused) {
        hqAudio.play();
        playBtn.innerHTML = "&#9646;&#9646;";
        // Start sync loop
        window._hqSimulate = true;
        (function syncHQ() {
          if (!hqAudio || hqAudio.paused || !hqMode) return;
          const time = hqAudio.currentTime;
          window._hqSimulateTime = time;
          seekBar.value = time;
          timeCurrent.textContent = formatTime(time);
          const active = currentData.notes.filter(n => n.time <= time && n.time + n.duration > time);
          window._hqActiveCount = active.length;
          const kbTrackColors = {};
          if (currentData.tracks) for (const t of currentData.tracks) kbTrackColors[t.track] = t.color;
          if (viewMode === "pianoroll") PianoRoll.draw(time);
          else SheetMusic.update(time);
          Keyboard.highlight(active, kbTrackColors);
          Waveform.draw(currentData.tracks || []);
          const noteCount = active.length;
          const avgVelocity = noteCount > 0 ? active.reduce((s,n) => s + n.velocity, 0) / noteCount / 127 : 0;
          let glowColorInt = 0x4fc3f7;
          if (active.length > 0 && currentData.tracks && currentData.tracks.length > 0) {
            const tc = {};
            for (const n of active) tc[n.track] = (tc[n.track] || 0) + 1;
            const dt = Object.entries(tc).sort((a, b) => b[1] - a[1])[0][0];
            const ti = currentData.tracks.find(t => t.track === Number(dt));
            if (ti && ti.color) glowColorInt = parseInt(ti.color.replace("#", ""), 16);
          }
          const avgMidi = active.length > 0 ? active.reduce((s,n) => s + n.midi, 0) / active.length : 60;
          CoverFX.update(noteCount, avgVelocity, glowColorInt, (avgMidi - 21) / 87, currentData.meta.duration, time);
          // Update playlist progress in HQ mode
          if (playlistData.length && currentData?.id) {
            const items = document.querySelectorAll("#playlist-items .playlist-item");
            items.forEach(el => {
              const isActive = el.dataset.id === currentData.id;
              el.classList.toggle("now-playing", isActive);
              const bar = el.querySelector(".pi-progress");
              if (bar) {
                bar.style.width = isActive ? `${(hqAudio.currentTime / currentData.meta.duration) * 100}%` : "0%";
              }
            });
          }
          requestAnimationFrame(syncHQ);
        })();
      } else {
        hqAudio.pause();
        playBtn.innerHTML = "&#9654;";
      }
    } else {
      if (Player.isPlaying()) { Player.pause(); playBtn.innerHTML = "&#9654;"; }
      else { Player.play(); playBtn.innerHTML = "&#9646;&#9646;"; }
    }
  });

  // --- Repeat mode ---
  const repeatBtn = document.getElementById("repeat-btn");

  function updateRepeatUI() {
    repeatBtn.classList.remove("active", "active-one");
    if (repeatMode === "all") {
      repeatBtn.classList.add("active");
    } else if (repeatMode === "one") {
      repeatBtn.classList.add("active-one");
    }
    Player.setLoop(repeatMode === "one");
    localStorage.setItem("meinmsc_repeat", repeatMode);
    updateUpNext();
  }

  repeatBtn.addEventListener("click", () => {
    if (repeatMode === "off") repeatMode = "all";
    else if (repeatMode === "all") repeatMode = "one";
    else repeatMode = "off";
    updateRepeatUI();
  });

  // Initialize on load
  updateRepeatUI();

  // --- Shuffle mode ---
  function buildShuffledOrder(excludeCurrentIdx) {
    const indices = Array.from({ length: playlistData.length }, (_, i) => i);
    // Fisher-Yates shuffle
    for (let i = indices.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [indices[i], indices[j]] = [indices[j], indices[i]];
    }
    // If excluding current, move it to front so shuffleIndex starts at 0
    if (excludeCurrentIdx !== undefined && excludeCurrentIdx >= 0) {
      const pos = indices.indexOf(excludeCurrentIdx);
      if (pos > 0) {
        indices.splice(pos, 1);
        indices.unshift(excludeCurrentIdx);
      }
    }
    shuffledOrder = indices;
    shuffleIndex = 0;
  }

  const shuffleBtn = document.getElementById("shuffle-btn");

  function updateShuffleUI() {
    shuffleBtn.classList.toggle("active", shuffleOn);
    localStorage.setItem("meinmsc_shuffle", shuffleOn);
    updateUpNext();
  }

  shuffleBtn.addEventListener("click", () => {
    shuffleOn = !shuffleOn;
    updateShuffleUI();
    if (shuffleOn && playlistData.length > 0) {
      const currentIdx = currentData ? playlistData.findIndex(p => p.id === currentData.id) : -1;
      buildShuffledOrder(currentIdx);
    }
  });

  updateShuffleUI();

  // --- Prev/Next helpers ---
  function getCurrentPlaylistIdx() {
    if (!playlistData.length || !currentData?.id) return -1;
    return playlistData.findIndex(p => p.id === currentData.id);
  }

  function seekAndPlay(time) {
    if (hqMode && hqAudio) {
      hqAudio.currentTime = time;
      if (hqAudio.paused) { hqAudio.play(); playBtn.innerHTML = "&#9646;&#9646;"; }
    } else {
      Player.seek(time);
      if (!Player.isPlaying()) { Player.play(); playBtn.innerHTML = "&#9646;&#9646;"; }
    }
  }

  function playNext() {
    if (!playlistData.length || !currentData?.id) {
      if (repeatMode === "one") { seekAndPlay(0); return; }
      playBtn.innerHTML = "&#9654;";
      return;
    }

    if (repeatMode === "one") { seekAndPlay(0); return; }

    const currentIdx = getCurrentPlaylistIdx();

    if (shuffleOn) {
      shuffleIndex++;
      if (shuffleIndex >= playlistData.length) {
        if (repeatMode === "all") {
          const prev = shuffledOrder[shuffledOrder.length - 1];
          buildShuffledOrder();
          if (shuffledOrder[0] === prev && shuffledOrder.length > 1) {
            const swapIdx = 1 + Math.floor(Math.random() * (shuffledOrder.length - 1));
            [shuffledOrder[0], shuffledOrder[swapIdx]] = [shuffledOrder[swapIdx], shuffledOrder[0]];
          }
          shuffleIndex = 0;
        } else {
          playBtn.innerHTML = "&#9654;";
          return;
        }
      }
      playPieceById(playlistData[shuffledOrder[shuffleIndex]].id);
    } else {
      if (currentIdx < 0) return;
      if (currentIdx >= playlistData.length - 1) {
        if (repeatMode === "all") {
          playPieceById(playlistData[0].id);
        } else {
          playBtn.innerHTML = "&#9654;";
        }
      } else {
        playPieceById(playlistData[currentIdx + 1].id);
      }
    }
  }

  function playPrev() {
    const currentTime = hqMode && hqAudio ? hqAudio.currentTime : Player.currentTime();
    if (currentTime > 3) { seekAndPlay(0); return; }

    if (!playlistData.length || !currentData?.id) { seekAndPlay(0); return; }
    if (repeatMode === "one") { seekAndPlay(0); return; }

    if (shuffleOn) {
      if (shuffleIndex <= 0) {
        if (repeatMode === "all") { shuffleIndex = playlistData.length - 1; }
        else { seekAndPlay(0); return; }
      } else {
        shuffleIndex--;
      }
      playPieceById(playlistData[shuffledOrder[shuffleIndex]].id);
    } else {
      const currentIdx = getCurrentPlaylistIdx();
      if (currentIdx <= 0) {
        if (repeatMode === "all") { playPieceById(playlistData[playlistData.length - 1].id); }
        else { seekAndPlay(0); }
      } else {
        playPieceById(playlistData[currentIdx - 1].id);
      }
    }
  }

  document.getElementById("prev-btn").addEventListener("click", playPrev);
  document.getElementById("next-btn").addEventListener("click", playNext);

  seekBar.addEventListener("input", () => {
    if (hqMode && hqAudio) {
      hqAudio.currentTime = Number(seekBar.value);
    } else {
      Player.seek(Number(seekBar.value));
    }
  });

  function applySpeed() {
    const rate = Number(speedSlider.value) / 100;
    Player.setSpeed(rate);
    speedLabel.textContent = `${rate.toFixed(1)}x`;
  }
  speedSlider.addEventListener("input", applySpeed);
  // Apply speed on init (slider may have non-default value from browser autofill)
  applySpeed();

  const volumeSlider = document.getElementById("volume-slider");
  const volumeLabel = document.getElementById("volume-label");
  volumeSlider.addEventListener("input", () => {
    const vol = Number(volumeSlider.value) / 100;
    Player.setVolume(vol);
    volumeLabel.textContent = `${volumeSlider.value}%`;
  });

  instrumentSelect.addEventListener("change", async () => {
    instrumentSelect.disabled = true;
    const instVal = Number(instrumentSelect.value);
    if (instVal < 0) {
      await Player.clearInstrumentOverride();
    } else {
      await Player.setInstrument(instVal);
    }
    instrumentSelect.disabled = false;

    // If in HQ mode, re-render with new instrument
    if (hqMode) {
      const resumeAt = hqAudio ? hqAudio.currentTime : 0;
      stopHQ();
      hqResumeTime = resumeAt;
      hqBtn.click(); // triggers HQ render with new instrument
    }
  });

  themeToggle.addEventListener("click", Theme.toggle);

  // --- Playlist ---
  const playlistPanel = document.getElementById("playlist-panel");
  const playlistBtn = document.getElementById("playlist-btn");
  const playlistSelect = document.getElementById("playlist-select");
  const playlistItems = document.getElementById("playlist-items");
  // currentPlaylistId and playlistData declared in state section at top

  playlistBtn.addEventListener("click", () => {
    playlistPanel.classList.toggle("hidden");
  });

  document.getElementById("playlist-toggle-panel").addEventListener("click", () => {
    playlistPanel.classList.add("hidden");
  });

  // Load playlists dropdown
  async function loadPlaylists() {
    try {
      const res = await fetch("/api/playlists");
      const lists = await res.json();
      playlistSelect.innerHTML = '<option value="">-- Select Playlist --</option>';
      for (const pl of lists) {
        playlistSelect.innerHTML += `<option value="${pl.id}">${pl.name} (${pl.item_count})</option>`;
      }
    } catch (e) { /* silent */ }
  }

  // Create new playlist — inline input, no prompt()
  document.getElementById("playlist-new").addEventListener("click", () => {
    const existing = document.getElementById("playlist-new-input");
    if (existing) { existing.focus(); return; }
    const input = document.createElement("input");
    input.id = "playlist-new-input";
    input.placeholder = "Playlist name...";
    input.style.cssText = "padding:3px 6px;font-size:12px;border:1px solid var(--accent);border-radius:4px;background:var(--surface2);color:var(--text);width:120px;";
    document.getElementById("playlist-header").insertBefore(input, document.getElementById("playlist-new"));
    input.focus();

    async function create() {
      const name = input.value.trim();
      if (name) {
        await fetch("/api/playlists", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name }),
        });
        await loadPlaylists();
      }
      input.remove();
    }
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") create(); if (e.key === "Escape") input.remove(); });
    input.addEventListener("blur", create);
  });

  // Add current piece to playlist
  document.getElementById("playlist-add-current").addEventListener("click", async () => {
    if (!currentData || !currentData.id) return;
    if (!currentPlaylistId) {
      // Auto-select first playlist, or create one
      if (!favPlaylistId) await favBtn.click();
      return;
    }
    await fetch(`/api/playlists/${currentPlaylistId}/add`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ piece_id: currentData.id }),
    });
    await renderPlaylistItems();
  });

  // Select playlist
  playlistSelect.addEventListener("change", async () => {
    currentPlaylistId = playlistSelect.value ? Number(playlistSelect.value) : null;
    if (currentPlaylistId) await renderPlaylistItems();
    else playlistItems.innerHTML = "";
  });

  async function renderPlaylistItems() {
    if (!currentPlaylistId) return;
    try {
      const res = await fetch(`/api/playlists/${currentPlaylistId}`);
      playlistData = await res.json();
      playlistItems.innerHTML = playlistData.map((p, i) => `
        <div class="playlist-item ${p.id === currentData?.id ? 'active' : ''}" data-id="${p.id}">
          <span class="pi-num">${i + 1}</span>
          <span class="pi-title">${p.title}</span>
          <span class="pi-dur">${formatTime(p.duration)}</span>
          <button class="pi-remove" data-id="${p.id}" title="Remove">&times;</button>
          <div class="pi-progress" style="width:0%"></div>
        </div>
      `).join("");

      // Click to play
      playlistItems.querySelectorAll(".playlist-item").forEach(el => {
        el.addEventListener("click", (e) => {
          if (e.target.classList.contains("pi-remove")) return;
          const pieceId = el.dataset.id;
          playPieceById(pieceId);
          if (shuffleOn) {
            const clickedPlaylistIdx = playlistData.findIndex(p => p.id === pieceId);
            const idxInShuffle = shuffledOrder.indexOf(clickedPlaylistIdx);
            if (idxInShuffle >= 0) shuffleIndex = idxInShuffle;
          }
        });
      });

      // Remove button
      playlistItems.querySelectorAll(".pi-remove").forEach(btn => {
        btn.addEventListener("click", async (e) => {
          e.stopPropagation();
          await fetch(`/api/playlists/${currentPlaylistId}/remove`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ piece_id: btn.dataset.id }),
          });
          await renderPlaylistItems();
        });
      });

      if (shuffleOn && playlistData.length > 0) {
        const currentIdx = currentData ? playlistData.findIndex(p => p.id === currentData.id) : -1;
        buildShuffledOrder(currentIdx);
      }
      updateUpNext();
    } catch (e) { /* silent */ }
  }

  function updateUpNext() {
    const upNextEl = document.getElementById("np-up-next");
    if (!upNextEl) return;

    if (!playlistData.length || !currentData?.id || repeatMode === "one") {
      upNextEl.textContent = "";
      return;
    }

    let nextPiece = null;

    if (shuffleOn) {
      const nextShuffleIdx = shuffleIndex + 1;
      if (nextShuffleIdx < playlistData.length) {
        nextPiece = playlistData[shuffledOrder[nextShuffleIdx]];
      } else if (repeatMode === "all") {
        nextPiece = playlistData[shuffledOrder[0]];
      }
    } else {
      const currentIdx = getCurrentPlaylistIdx();
      if (currentIdx >= 0 && currentIdx < playlistData.length - 1) {
        nextPiece = playlistData[currentIdx + 1];
      } else if (repeatMode === "all" && currentIdx === playlistData.length - 1) {
        nextPiece = playlistData[0];
      }
    }

    upNextEl.textContent = nextPiece ? `Next: ${nextPiece.title}` : "";
  }

  async function playPieceById(pieceId) {
    try {
      const res = await fetch(`/api/midi/${pieceId}/events`);
      if (!res.ok) return;
      const data = await res.json();
      data.id = pieceId;
      loadPiece(data);
      Player.play();
      playBtn.innerHTML = "&#9646;&#9646;";
    } catch (e) { /* silent */ }
  }

  // Load recently played on browse page
  async function loadRecentPlayed() {
    try {
      const res = await fetch("/api/midi/recent");
      const recent = await res.json();
      const recentDiv = document.getElementById("recent-played");
      const listDiv = document.getElementById("recent-list");
      if (recent.length === 0) { recentDiv.classList.add("hidden"); return; }
      recentDiv.classList.remove("hidden");
      listDiv.innerHTML = recent.map(p =>
        `<button class="browse-item" data-piece-id="${p.id}">${p.composer || ''}<br><small>${p.title}</small></button>`
      ).join("");
      listDiv.querySelectorAll(".browse-item").forEach(btn => {
        btn.addEventListener("click", () => playPieceById(btn.dataset.pieceId));
      });
    } catch (e) { /* silent */ }
  }
  loadRecentPlayed();

  // --- Favorites button (one-click add) ---
  const favBtn = document.getElementById("fav-btn");
  let favPlaylistId = null;

  async function ensureFavPlaylist() {
    if (favPlaylistId) return;
    const res = await fetch("/api/playlists");
    const lists = await res.json();
    const fav = lists.find(l => l.name === "Favorites");
    if (fav) {
      favPlaylistId = fav.id;
    } else {
      const r = await fetch("/api/playlists", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: "Favorites" }),
      });
      favPlaylistId = (await r.json()).id;
    }
  }

  async function checkIsFav(pieceId) {
    if (!favPlaylistId) await ensureFavPlaylist();
    if (!favPlaylistId) return false;
    const res = await fetch(`/api/playlists/${favPlaylistId}`);
    const items = await res.json();
    return items.some(p => p.id === pieceId);
  }

  async function updateFavIcon() {
    if (!currentData?.id) { favBtn.innerHTML = "&#9825;"; return; }
    const isFav = await checkIsFav(currentData.id);
    favBtn.innerHTML = isFav ? "&#9829;" : "&#9825;";
  }

  favBtn.addEventListener("click", async () => {
    if (!currentData?.id) return;
    await ensureFavPlaylist();
    const isFav = await checkIsFav(currentData.id);
    if (isFav) {
      // Remove from favorites
      await fetch(`/api/playlists/${favPlaylistId}/remove`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ piece_id: currentData.id }),
      });
      favBtn.innerHTML = "&#9825;";
    } else {
      // Add to favorites
      await fetch(`/api/playlists/${favPlaylistId}/add`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ piece_id: currentData.id }),
      });
      favBtn.innerHTML = "&#9829;";
    }
    await loadPlaylists();
  });

  // --- HQ Render button ---
  const hqBtn = document.getElementById("hq-btn");
  let hqAudio = null;
  let hqAnimFrame = null;
  let hqMode = false;
  let hqResumeTime = 0; // where in the song to resume HQ
  let hqWasActive = false;

  function stopHQ() {
    if (hqAudio) {
      hqAudio.pause();
      hqAudio.src = "";
      hqAudio = null;
    }
    if (hqAnimFrame) { cancelAnimationFrame(hqAnimFrame); hqAnimFrame = null; }
    hqMode = false;
    hqWasActive = false;
    window._hqSimulate = false;
    window._hqActiveCount = 0;
    hqBtn.textContent = "HQ";
    hqBtn.style.background = "";
    hqBtn.style.color = "";
  }

  hqBtn.addEventListener("click", async () => {
    if (!currentData?.id) return;

    // Toggle off: switch back to Tone.js
    if (hqMode) {
      const resumeAt = hqAudio ? hqAudio.currentTime : 0;
      stopHQ();
      // Resume Tone.js from where HQ left off
      Player.seek(resumeAt);
      Player.play();
      playBtn.innerHTML = "&#9646;&#9646;";
      return;
    }

    // Save current position before pausing
    hqResumeTime = Player.currentTime();

    // Pause Tone.js completely
    Player.stop();
    playBtn.innerHTML = "&#9654;";

    // Show loading
    hqBtn.textContent = "Rendering...";
    hqBtn.style.background = "var(--border)";
    hqBtn.style.color = "var(--text)";
    hqBtn.disabled = true;

    try {
      const instVal = Number(instrumentSelect.value);
      const res = await fetch("/api/midi/render-hq", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          piece_id: currentData.id,
          instrument: instVal >= 0 ? instVal : null,  // -1 = original, 0+ = GM program
        }),
      });
      if (!res.ok) throw new Error("Render failed");
      const result = await res.json();

      // Create audio element
      hqAudio = new Audio();
      hqAudio.src = result.wav_url;

      // Wait for audio to be ready
      await new Promise((resolve, reject) => {
        hqAudio.addEventListener("canplay", resolve, { once: true });
        hqAudio.addEventListener("error", reject, { once: true });
        hqAudio.load();
      });

      // Fix #2: Start from where user was in the song
      hqAudio.currentTime = hqResumeTime;
      hqAudio.playbackRate = Number(speedSlider.value) / 100;
      hqAudio.volume = Math.min(Number(volumeSlider.value) / 100, 1.0);
      hqMode = true;
      hqBtn.textContent = "HQ ✓";
      hqBtn.style.background = "var(--accent)";
      hqBtn.style.color = "#fff";
      playBtn.innerHTML = "&#9654;";

      // Don't auto-play — wait for user to click play

      // HQ ended → auto switch back
      hqAudio.addEventListener("ended", () => {
        const wasHQ = hqMode;
        stopHQ();
        if (playlistData.length > 0) {
          hqWasActive = wasHQ;
          playNext();
        } else {
          playBtn.innerHTML = "&#9654;";
        }
      });

    } catch (e) {
      stopHQ();
      hqBtn.textContent = "HQ ✗";
      setTimeout(() => { hqBtn.textContent = "HQ"; }, 2000);
    } finally {
      hqBtn.disabled = false;
    }
  });

  // Sync speed/volume changes to HQ audio
  speedSlider.addEventListener("input", () => {
    if (hqAudio) hqAudio.playbackRate = Number(speedSlider.value) / 100;
  });
  volumeSlider.addEventListener("input", () => {
    if (hqAudio) hqAudio.volume = Math.min(Number(volumeSlider.value) / 100, 1.0);
  });

  // (seek bar HQ support handled above)

  // Auto-play next track in playlist when current ends
  Player.onEnd(() => {
    playNext();
  });

  // --- Keyboard hide/show ---
  const keyboardWrapper = document.getElementById("keyboard-wrapper");
  document.getElementById("keyboard-toggle").addEventListener("click", () => {
    keyboardWrapper.classList.toggle("minimized");
  });

  // --- Settings ---
  const settingsBtn = document.getElementById("settings-btn");
  const settingsModal = document.getElementById("settings-modal");
  const settingsClose = document.getElementById("settings-close");
  const settingsApply = document.getElementById("settings-apply");

  settingsBtn.addEventListener("click", () => settingsModal.classList.remove("hidden"));
  settingsClose.addEventListener("click", () => settingsModal.classList.add("hidden"));
  settingsModal.addEventListener("click", (e) => { if (e.target === settingsModal) settingsModal.classList.add("hidden"); });

  document.getElementById("settings-reset").addEventListener("click", () => {
    document.getElementById("set-max-speed").value = 3;
    document.getElementById("set-max-volume").value = 200;
    document.getElementById("set-default-volume").value = 80;
    document.getElementById("set-waterfall-window").value = 6;
    document.getElementById("set-cover-opacity").value = 30;
    document.getElementById("set-crossfade").value = 0;
    crossfadeDuration = 0;
    localStorage.removeItem("meinmsc_settings");
    // Apply defaults
    speedSlider.max = 300;
    volumeSlider.max = 200;
    volumeSlider.value = 80;
    Player.setVolume(0.8);
    volumeLabel.textContent = "80%";
    document.body.style.setProperty("--cover-opacity", 0.3);
    if (typeof PianoRoll.setWindow === "function") PianoRoll.setWindow(6);
    settingsModal.classList.add("hidden");
  });

  settingsApply.addEventListener("click", () => {
    const maxSpeed = Number(document.getElementById("set-max-speed").value);
    const maxVol = Number(document.getElementById("set-max-volume").value);
    const defVol = Number(document.getElementById("set-default-volume").value);
    const waterfallWin = Number(document.getElementById("set-waterfall-window").value);
    const coverOpacity = Number(document.getElementById("set-cover-opacity").value);
    const crossfade = Number(document.getElementById("set-crossfade").value);
    crossfadeDuration = crossfade;
    speedSlider.max = maxSpeed * 100;
    volumeSlider.max = maxVol;
    volumeSlider.value = defVol;
    Player.setVolume(defVol / 100);
    volumeLabel.textContent = `${defVol}%`;
    if (typeof PianoRoll.setWindow === "function") PianoRoll.setWindow(waterfallWin);
    document.body.style.setProperty("--cover-opacity", coverOpacity / 100);
    localStorage.setItem("meinmsc_settings", JSON.stringify({ maxSpeed, maxVol, defVol, waterfallWin, coverOpacity, crossfade }));
    settingsModal.classList.add("hidden");
  });

  try {
    const saved = JSON.parse(localStorage.getItem("meinmsc_settings"));
    if (saved) {
      document.getElementById("set-max-speed").value = saved.maxSpeed || 3;
      document.getElementById("set-max-volume").value = saved.maxVol || 200;
      document.getElementById("set-default-volume").value = saved.defVol || 80;
      document.getElementById("set-waterfall-window").value = saved.waterfallWin || 6;
      document.getElementById("set-cover-opacity").value = saved.coverOpacity || 30;
      speedSlider.max = (saved.maxSpeed || 3) * 100;
      volumeSlider.max = saved.maxVol || 200;
      volumeSlider.value = saved.defVol || 80;
      Player.setVolume((saved.defVol || 80) / 100);
      volumeLabel.textContent = `${saved.defVol || 80}%`;
      document.body.style.setProperty("--cover-opacity", (saved.coverOpacity || 30) / 100);
      if (saved.crossfade !== undefined) {
        document.getElementById("set-crossfade").value = saved.crossfade;
        crossfadeDuration = saved.crossfade;
      }
    }
  } catch (e) { /* ignore */ }

  // --- Library button → opens Vue library browser ---
  const libraryBtn = document.getElementById("library-btn");

  libraryBtn.addEventListener("click", () => {
    if (window._vueApp) {
      window._vueApp.showLibrary = !window._vueApp.showLibrary;
    } else {
      console.warn("Vue library browser not available");
    }
  });

  // Bridge for Vue components to load pieces
  window.loadPieceFromVue = (data) => {
    loadPiece(data);
    Player.play();
    playBtn.innerHTML = "&#9646;&#9646;";
  };

  // --- Animation loop + dynamic background pulse ---
  Player.onTimeUpdate((time) => {
    if (!currentData) return;

    seekBar.value = time;
    timeCurrent.textContent = formatTime(time);

    const active = currentData.notes.filter(n => n.time <= time && n.time + n.duration > time);

    // Build track color map for keyboard
    const kbTrackColors = {};
    if (currentData.tracks) {
      for (const t of currentData.tracks) {
        kbTrackColors[t.track] = t.color;
      }
    }

    if (viewMode === "pianoroll") PianoRoll.draw(time);
    else SheetMusic.update(time);
    Keyboard.highlight(active, kbTrackColors);
    Waveform.draw(currentData.tracks || []);

    // WebGL cover effect — feed music data
    const noteCount = active.length;
    const avgVelocity = noteCount > 0
      ? active.reduce((sum, n) => sum + n.velocity, 0) / noteCount / 127 : 0;

    // Get dominant track color as hex int
    let glowColorInt = 0x4fc3f7; // default blue
    if (active.length > 0 && currentData.tracks && currentData.tracks.length > 0) {
      const trackCounts = {};
      for (const n of active) {
        trackCounts[n.track] = (trackCounts[n.track] || 0) + 1;
      }
      const dominantTrack = Object.entries(trackCounts).sort((a, b) => b[1] - a[1])[0][0];
      const trackInfo = currentData.tracks.find(t => t.track === Number(dominantTrack));
      if (trackInfo && trackInfo.color) {
        glowColorInt = parseInt(trackInfo.color.replace("#", ""), 16);
      }
    }

    // Average MIDI pitch → horizontal glow position (0-1)
    const avgMidi = active.length > 0
      ? active.reduce((s, n) => s + n.midi, 0) / active.length : 60;
    const glowX = (avgMidi - 21) / 87; // MIDI 21-108 → 0-1

    CoverFX.update(
      noteCount, avgVelocity, glowColorInt, glowX,
      currentData.meta.duration, time
    );

    // Update playlist item progress
    const isPlaying = hqMode ? (hqAudio && !hqAudio.paused) : Player.isPlaying();
    if (playlistData.length && currentData?.id) {
      const items = document.querySelectorAll("#playlist-items .playlist-item");
      items.forEach(el => {
        const isActive = el.dataset.id === currentData.id;
        el.classList.toggle("now-playing", isActive && isPlaying);
        const bar = el.querySelector(".pi-progress");
        if (bar) {
          bar.style.width = isActive ? `${(time / currentData.meta.duration) * 100}%` : "0%";
        }
      });
    }

    if (time >= currentData.meta.duration) playBtn.innerHTML = "&#9654;";
  });

  // Keyboard shortcuts
  document.addEventListener("keydown", (e) => {
    const tag = document.activeElement.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;

    switch (e.code) {
      case "Space":
        e.preventDefault();
        playBtn.click();
        break;
      case "ArrowRight":
        e.preventDefault();
        playNext();
        break;
      case "ArrowLeft":
        e.preventDefault();
        playPrev();
        break;
      case "ArrowUp":
        if (document.activeElement.closest("#playlist-items")) break;
        e.preventDefault();
        volumeSlider.value = Math.min(Number(volumeSlider.value) + 5, Number(volumeSlider.max));
        volumeSlider.dispatchEvent(new Event("input"));
        break;
      case "ArrowDown":
        if (document.activeElement.closest("#playlist-items")) break;
        e.preventDefault();
        volumeSlider.value = Math.max(Number(volumeSlider.value) - 5, 0);
        volumeSlider.dispatchEvent(new Event("input"));
        break;
      case "KeyS":
        shuffleBtn.click();
        break;
      case "KeyR":
        repeatBtn.click();
        break;
      case "KeyN":
        toggleNotation();
        break;
    }
  });

  function formatTime(s) {
    const m = Math.floor(s / 60);
    const sec = Math.floor(s % 60);
    return `${m}:${sec.toString().padStart(2, "0")}`;
  }

  // --- Restore state on page refresh ---
  try {
    const saved = sessionStorage.getItem("meinmsc_piece");
    if (saved) {
      const { data, query } = JSON.parse(saved);
      if (data && data.notes && data.meta) {
        searchInput.value = query || "";
        loadPiece(data, query);
        // Ensure play button shows paused state (not auto-playing on restore)
        playBtn.innerHTML = "&#9654;";
        // Re-apply speed from slider (browser may restore slider value)
        applySpeed();
      }
    }
  } catch (e) { /* ignore */ }
})();

// --- Vue 3 App (Library Browser + future components) ---
if (typeof Vue !== "undefined" && document.getElementById("vue-app")) {
  const VueApp = Vue.createApp({
    data() {
      return {
        showLibrary: false,
      };
    },
    methods: {
      async playLibraryPiece(piece) {
        this.showLibrary = false;
        try {
          const res = await fetch(`/api/midi/${piece.id}/events`);
          if (!res.ok) {
            const err = await res.json().catch(() => ({ detail: "Failed to load" }));
            throw new Error(err.detail || "Failed to load");
          }
          const data = await res.json();
          data.id = piece.id;
          if (window.loadPieceFromVue) window.loadPieceFromVue(data);
        } catch (e) {
          alert("Failed to load piece: " + e.message);
        }
      },
    },
    template: `
      <library-browser
        :visible="showLibrary"
        @close="showLibrary = false"
        @play="playLibraryPiece"
      />
    `,
  });

  VueApp.component('library-browser', LibraryBrowser);
  window._vueApp = VueApp.mount("#vue-app");
}
