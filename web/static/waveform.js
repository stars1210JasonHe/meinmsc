// waveform.js — Multi-color waveform visualizer (per-instrument)
const Waveform = (() => {
  let canvas, ctx;
  let masterAnalyser;

  function init(canvasEl) {
    canvas = canvasEl;
    ctx = canvas.getContext("2d");
    _resize();
    window.addEventListener("resize", _resize);
  }

  function connectAnalyser() {
    if (masterAnalyser) return;
    try {
      masterAnalyser = new Tone.Analyser("waveform", 256);
      Tone.getDestination().connect(masterAnalyser);
    } catch (e) {
      console.warn("Waveform: could not connect analyser", e);
    }
  }

  function _resize() {
    const parent = canvas.parentElement;
    canvas.width = parent.clientWidth;
    canvas.height = parent.clientHeight || 50;
  }

  function draw(tracks) {
    const W = canvas.width;
    const H = canvas.height;
    ctx.clearRect(0, 0, W, H);

    // HQ mode: try real analyser, fallback to simulated waveform
    if (window._hqAnalyser) {
      try {
        const bufLen = window._hqAnalyser.frequencyBinCount;
        const data = new Float32Array(bufLen);
        window._hqAnalyser.getFloatTimeDomainData(data);
        // Check if data has any signal
        let hasSignal = false;
        for (const v of data) { if (Math.abs(v) > 0.001) { hasSignal = true; break; } }
        if (hasSignal) {
          const style = getComputedStyle(document.body);
          _drawWave(data, style.getPropertyValue("--waveform").trim() || "#4fc3f7", 2, W, H);
          return;
        }
      } catch (e) { /* fallthrough to simulated */ }
    }

    // HQ simulated waveform: generate from active MIDI notes
    if (window._hqSimulate && tracks) {
      const time = window._hqSimulateTime || 0;
      const style = getComputedStyle(document.body);
      const color = style.getPropertyValue("--waveform").trim() || "#4fc3f7";
      // Generate a fake waveform from active notes
      const simData = new Float32Array(256);
      const activeCount = window._hqActiveCount || 0;
      const intensity = Math.min(activeCount / 6, 1);
      for (let i = 0; i < 256; i++) {
        const t = i / 256 * Math.PI * 8;
        simData[i] = Math.sin(t + time * 5) * intensity * 0.5
                   + Math.sin(t * 2.3 + time * 3) * intensity * 0.3
                   + Math.sin(t * 4.7 + time * 7) * intensity * 0.15;
      }
      _drawWave(simData, color, 2, W, H);
      return;
    }

    const analysers = Player.getAnalysers();
    const trackList = tracks || [];

    if (!analysers || Object.keys(analysers).length === 0) {
      if (!masterAnalyser) { connectAnalyser(); return; }
      const values = masterAnalyser.getValue();
      const style = getComputedStyle(document.body);
      _drawWave(values, style.getPropertyValue("--waveform").trim() || "#4fc3f7", 1.5, W, H);
      return;
    }

    // Draw each instrument's waveform with its track color
    const programToColor = {};
    for (const t of trackList) {
      if (!programToColor[t.program]) {
        programToColor[t.program] = t.color;
      }
    }

    let idx = 0;
    const total = Object.keys(analysers).length;
    for (const [program, analyser] of Object.entries(analysers)) {
      const values = analyser.getValue();
      const color = programToColor[program] || "#4fc3f7";

      // Check if this instrument has any signal
      let hasSignal = false;
      for (const v of values) {
        if (Math.abs(v) > 0.001) { hasSignal = true; break; }
      }
      if (!hasSignal) { idx++; continue; }

      // Offset each wave slightly vertically so they don't all overlap
      const offset = total > 1 ? (idx / (total - 1) - 0.5) * H * 0.3 : 0;
      _drawWave(values, color, 1.2, W, H, offset);
      idx++;
    }
  }

  function _drawWave(values, color, lineWidth, W, H, yOffset) {
    yOffset = yOffset || 0;
    ctx.strokeStyle = color;
    ctx.lineWidth = lineWidth;
    ctx.globalAlpha = 0.8;
    ctx.beginPath();

    const sliceW = W / values.length;
    for (let i = 0; i < values.length; i++) {
      const y = (1 - values[i]) * H / 2 + yOffset;
      if (i === 0) ctx.moveTo(0, y);
      else ctx.lineTo(i * sliceW, y);
    }
    ctx.stroke();
    ctx.globalAlpha = 1.0;
  }

  return { init, draw, connectAnalyser };
})();
