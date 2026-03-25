// sheet-music.js — OSMD wrapper for sheet music notation display
const SheetMusic = (() => {
  let osmd = null;
  let container = null;
  let stepTimes = [];   // stepTimes[i] = seconds (for binary search)
  let totalSteps = 0;
  let currentStep = -1;
  let loaded = false;

  /** Lazy-load a script from CDN */
  function _loadScript(src) {
    return new Promise((resolve, reject) => {
      // Already loaded?
      const existing = document.querySelector(`script[src="${src}"]`);
      if (existing) { resolve(); return; }
      const s = document.createElement("script");
      s.src = src;
      s.onload = resolve;
      s.onerror = () => reject(new Error("Failed to load: " + src));
      document.head.appendChild(s);
    });
  }

  /** Load OSMD + VexFlow fonts */
  async function _loadOSMD() {
    if (window.opensheetmusicdisplay) return;
    await _loadScript("https://unpkg.com/opensheetmusicdisplay@1.9.7/build/opensheetmusicdisplay.min.js");
    // OSMD 1.9.x uses VexFlow 4.x which requires explicit font loading
    // The fonts (Bravura, Gonville, Petaluma) render noteheads, clefs, etc.
    if (typeof VexFlow !== "undefined" && VexFlow.loadFonts) {
      await VexFlow.loadFonts("Bravura", "Gonville", "Petaluma");
      VexFlow.setFonts("Bravura", "Gonville", "Petaluma");
    }
  }

  /** Initialize OSMD instance in container */
  async function init(containerEl) {
    container = containerEl;
    // Clean up previous instance if any (e.g. after loadPiece destroy + re-init)
    if (osmd) {
      try { osmd.clear(); } catch (_) {}
      osmd = null;
    }
    await _loadOSMD();
    const OSMD = window.opensheetmusicdisplay;
    osmd = new OSMD.OpenSheetMusicDisplay(container, {
      autoResize: false,
      backend: "svg",
      drawTitle: false,
      drawComposer: false,
      drawCredits: false,
      drawPartNames: true,
      drawingParameters: "default",
      cursorsOptions: [{ type: 0, color: "#4fc3f7", alpha: 0.6, follow: false }],
    });
  }

  /** Load MusicXML string + build cursor step index */
  async function load(xmlString, timeMap) {
    if (!osmd) return;
    await osmd.load(xmlString);

    // Yield to browser so loading overlay paints before heavy render()
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    osmd.render();

    // Show and reset cursor
    osmd.cursor.show();
    osmd.cursor.reset();

    // Pre-build step count by iterating OSMD's cursor through the full score.
    let osmdStepCount = 0;
    while (!osmd.cursor.iterator.EndReached) {
      osmdStepCount++;
      osmd.cursor.next();
    }
    osmd.cursor.reset();

    // Build stepTimes array from time map.
    // If OSMD has more steps than time_map entries, unmapped steps get
    // interpolated from their neighbors. This handles minor mismatches.
    stepTimes = new Array(osmdStepCount).fill(0);
    for (const entry of timeMap) {
      if (entry.cursor_step < osmdStepCount) {
        stepTimes[entry.cursor_step] = entry.seconds;
      }
    }
    // Fill gaps (unmapped steps) with linear interpolation
    let lastKnown = 0;
    for (let i = 0; i < stepTimes.length; i++) {
      if (stepTimes[i] > 0 || i === 0) lastKnown = stepTimes[i];
      else stepTimes[i] = lastKnown;
    }

    totalSteps = osmdStepCount;
    currentStep = 0;
    loaded = true;
  }

  /** Sync cursor to playback time (called each frame) */
  function update(time) {
    if (!osmd || !loaded || totalSteps === 0) return;

    // Binary search for target step
    const target = _findStep(time);
    if (target === currentStep) return;

    if (target > currentStep) {
      // Forward: advance incrementally (usually 1-2 steps)
      const steps = target - currentStep;
      for (let i = 0; i < steps; i++) {
        osmd.cursor.next();
      }
    } else {
      // Backward (user seeked): reset and advance
      osmd.cursor.reset();
      for (let i = 0; i < target; i++) {
        osmd.cursor.next();
      }
    }
    currentStep = target;

    // Auto-scroll: keep cursor visible
    _scrollToCursor();
  }

  /** Binary search stepTimes for the step closest to `time` */
  function _findStep(time) {
    let lo = 0, hi = totalSteps - 1;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if ((stepTimes[mid] ?? 0) <= time) lo = mid;
      else hi = mid - 1;
    }
    return lo;
  }

  /** Scroll container so cursor element is visible */
  function _scrollToCursor() {
    if (!osmd || !container) return;
    // OSMD cursor element — try the cursor's own element reference first
    const cursorEl = (osmd.cursor && osmd.cursor.cursorElement)
      || container.querySelector("[id^='cursorImg']")
      || container.querySelector("img.cursor");
    if (!cursorEl) return;

    const containerRect = container.getBoundingClientRect();
    const cursorRect = cursorEl.getBoundingClientRect();

    // Only scroll if cursor is outside visible area
    const cursorRelativeTop = cursorRect.top - containerRect.top + container.scrollTop;
    const visibleTop = container.scrollTop;
    const visibleBottom = visibleTop + containerRect.height;

    if (cursorRelativeTop < visibleTop + 20 || cursorRelativeTop > visibleBottom - 80) {
      container.scrollTo({
        top: cursorRelativeTop - containerRect.height * 0.3,
        behavior: "smooth",
      });
    }
  }

  /** Re-render on window resize */
  function resize() {
    if (!osmd || !loaded) return;
    osmd.render();
    // Restore cursor position after re-render
    osmd.cursor.show();
    osmd.cursor.reset();
    for (let i = 0; i < currentStep; i++) {
      osmd.cursor.next();
    }
  }

  /** Clean up OSMD instance */
  function destroy() {
    if (osmd) {
      try { osmd.clear(); } catch (_) {}
      osmd = null;
    }
    stepTimes = [];
    totalSteps = 0;
    currentStep = -1;
    loaded = false;
    if (container) container.innerHTML = "";
  }

  function isLoaded() { return loaded; }

  return { init, load, update, resize, destroy, isLoaded };
})();
