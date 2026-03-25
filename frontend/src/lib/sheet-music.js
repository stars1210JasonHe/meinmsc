// sheet-music.js — OSMD wrapper for sheet music notation display (ES module)

function createSheetMusic() {
  let osmd = null
  let container = null
  let stepTimes = []
  let totalSteps = 0
  let currentStep = -1
  let loaded = false

  function _loadScript(src) {
    return new Promise((resolve, reject) => {
      const existing = document.querySelector(`script[src="${src}"]`)
      if (existing) { resolve(); return }
      const s = document.createElement('script')
      s.src = src
      s.onload = resolve
      s.onerror = () => reject(new Error('Failed to load: ' + src))
      document.head.appendChild(s)
    })
  }

  async function _loadOSMD() {
    if (window.opensheetmusicdisplay) return
    await _loadScript('https://unpkg.com/opensheetmusicdisplay@1.9.7/build/opensheetmusicdisplay.min.js')
    if (typeof VexFlow !== 'undefined' && VexFlow.loadFonts) {
      await VexFlow.loadFonts('Bravura', 'Gonville', 'Petaluma')
      VexFlow.setFonts('Bravura', 'Gonville', 'Petaluma')
    }
  }

  async function init(containerEl) {
    container = containerEl
    if (osmd) { try { osmd.clear() } catch (_) {} osmd = null }
    await _loadOSMD()
    const OSMD = window.opensheetmusicdisplay
    osmd = new OSMD.OpenSheetMusicDisplay(container, {
      autoResize: false,
      backend: 'svg',
      drawTitle: false,
      drawComposer: false,
      drawCredits: false,
      drawPartNames: true,
      drawingParameters: 'default',
      cursorsOptions: [{ type: 0, color: '#4fc3f7', alpha: 0.6, follow: false }],
    })
  }

  async function load(xmlString, timeMap) {
    if (!osmd) return
    await osmd.load(xmlString)
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))
    osmd.render()
    osmd.cursor.show()
    osmd.cursor.reset()

    let osmdStepCount = 0
    while (!osmd.cursor.iterator.EndReached) { osmdStepCount++; osmd.cursor.next() }
    osmd.cursor.reset()

    stepTimes = new Array(osmdStepCount).fill(0)
    for (const entry of timeMap) {
      if (entry.cursor_step < osmdStepCount) stepTimes[entry.cursor_step] = entry.seconds
    }
    let lastKnown = 0
    for (let i = 0; i < stepTimes.length; i++) {
      if (stepTimes[i] > 0 || i === 0) lastKnown = stepTimes[i]
      else stepTimes[i] = lastKnown
    }

    totalSteps = osmdStepCount
    currentStep = 0
    loaded = true
  }

  function update(time) {
    if (!osmd || !loaded || totalSteps === 0) return
    const target = _findStep(time)
    if (target === currentStep) return
    if (target > currentStep) {
      const steps = target - currentStep
      for (let i = 0; i < steps; i++) osmd.cursor.next()
    } else {
      osmd.cursor.reset()
      for (let i = 0; i < target; i++) osmd.cursor.next()
    }
    currentStep = target
    _scrollToCursor()
  }

  function _findStep(time) {
    let lo = 0, hi = totalSteps - 1
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1
      if ((stepTimes[mid] ?? 0) <= time) lo = mid
      else hi = mid - 1
    }
    return lo
  }

  function _scrollToCursor() {
    if (!osmd || !container) return
    const cursorEl = (osmd.cursor && osmd.cursor.cursorElement)
      || container.querySelector("[id^='cursorImg']")
      || container.querySelector('img.cursor')
    if (!cursorEl) return

    const containerRect = container.getBoundingClientRect()
    const cursorRect = cursorEl.getBoundingClientRect()
    const cursorRelativeTop = cursorRect.top - containerRect.top + container.scrollTop
    const visibleTop = container.scrollTop
    const visibleBottom = visibleTop + containerRect.height

    if (cursorRelativeTop < visibleTop + 20 || cursorRelativeTop > visibleBottom - 80) {
      container.scrollTo({
        top: cursorRelativeTop - containerRect.height * 0.3,
        behavior: 'smooth',
      })
    }
  }

  function resize() {
    if (!osmd || !loaded) return
    osmd.render()
    osmd.cursor.show()
    osmd.cursor.reset()
    for (let i = 0; i < currentStep; i++) osmd.cursor.next()
  }

  function destroy() {
    if (osmd) { try { osmd.clear() } catch (_) {} osmd = null }
    stepTimes = []; totalSteps = 0; currentStep = -1; loaded = false
    if (container) container.innerHTML = ''
  }

  function isLoaded() { return loaded }

  return { init, load, update, resize, destroy, isLoaded }
}

export const SheetMusic = createSheetMusic()
