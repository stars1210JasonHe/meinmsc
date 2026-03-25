// waveform.js — Multi-color waveform visualizer (ES module, lazy init)
import * as Tone from 'tone'

function createWaveform() {
  let canvas, ctx
  let masterAnalyser

  function init(canvasEl) {
    canvas = canvasEl
    ctx = canvas.getContext('2d')
    _resize()
  }

  function connectAnalyser() {
    if (masterAnalyser) return
    try {
      masterAnalyser = new Tone.Analyser('waveform', 256)
      Tone.getDestination().connect(masterAnalyser)
    } catch (e) {
      console.warn('Waveform: could not connect analyser', e)
    }
  }

  function _resize() {
    const parent = canvas.parentElement
    canvas.width = parent.clientWidth
    canvas.height = parent.clientHeight || 50
  }

  function draw(tracks, playerGetAnalysers) {
    const W = canvas.width
    const H = canvas.height
    ctx.clearRect(0, 0, W, H)

    // HQ simulated waveform
    if (window._hqSimulate && tracks) {
      const time = window._hqSimulateTime || 0
      const style = getComputedStyle(document.body)
      const color = style.getPropertyValue('--waveform').trim() || '#4fc3f7'
      const simData = new Float32Array(256)
      const activeCount = window._hqActiveCount || 0
      const intensity = Math.min(activeCount / 6, 1)
      for (let i = 0; i < 256; i++) {
        const t = i / 256 * Math.PI * 8
        simData[i] = Math.sin(t + time * 5) * intensity * 0.5
                   + Math.sin(t * 2.3 + time * 3) * intensity * 0.3
                   + Math.sin(t * 4.7 + time * 7) * intensity * 0.15
      }
      _drawWave(simData, color, 2, W, H)
      return
    }

    const analysers = playerGetAnalysers ? playerGetAnalysers() : {}
    const trackList = tracks || []

    if (!analysers || Object.keys(analysers).length === 0) {
      if (!masterAnalyser) { connectAnalyser(); return }
      const values = masterAnalyser.getValue()
      const style = getComputedStyle(document.body)
      _drawWave(values, style.getPropertyValue('--waveform').trim() || '#4fc3f7', 1.5, W, H)
      return
    }

    // Draw per track (not per program) so tracks sharing a program get different colors
    const total = trackList.length
    for (let idx = 0; idx < total; idx++) {
      const t = trackList[idx]
      const analyser = analysers[t.program]
      if (!analyser) continue
      const values = analyser.getValue()
      let hasSignal = false
      for (const v of values) { if (Math.abs(v) > 0.001) { hasSignal = true; break } }
      if (!hasSignal) continue
      const offset = total > 1 ? (idx / (total - 1) - 0.5) * H * 0.3 : 0
      _drawWave(values, t.color || '#4fc3f7', 1.2, W, H, offset)
    }
  }

  function _drawWave(values, color, lineWidth, W, H, yOffset) {
    yOffset = yOffset || 0
    ctx.strokeStyle = color
    ctx.lineWidth = lineWidth
    ctx.globalAlpha = 0.8
    ctx.beginPath()
    const sliceW = W / values.length
    for (let i = 0; i < values.length; i++) {
      const y = (1 - values[i]) * H / 2 + yOffset
      if (i === 0) ctx.moveTo(0, y)
      else ctx.lineTo(i * sliceW, y)
    }
    ctx.stroke()
    ctx.globalAlpha = 1.0
  }

  return { init, draw, connectAnalyser }
}

let _instance
export function getWaveform() {
  if (!_instance) _instance = createWaveform()
  return _instance
}
