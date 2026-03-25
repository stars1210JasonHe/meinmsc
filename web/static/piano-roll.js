// piano-roll.js — Canvas waterfall piano roll renderer
const PianoRoll = (() => {
  let canvas, ctx;
  let notes = [];
  let trackColors = {}; // track index → color
  let WINDOW = 6; // seconds visible above playback line
  let particles = []; // glow particles
  const FIRST_MIDI = 21;
  const LAST_MIDI = 108;
  const KEY_COUNT = LAST_MIDI - FIRST_MIDI + 1;

  function init(canvasEl) {
    canvas = canvasEl;
    ctx = canvas.getContext("2d");
    resize();
    window.addEventListener("resize", resize);
  }

  function resize() {
    if (!canvas) return;
    const parent = canvas.parentElement;
    canvas.width = parent.clientWidth * (window.devicePixelRatio || 1);
    canvas.height = parent.clientHeight * (window.devicePixelRatio || 1);
    ctx.scale(window.devicePixelRatio || 1, window.devicePixelRatio || 1);
  }

  function setNotes(noteArray) {
    notes = noteArray;
  }

  function setTracks(trackArray) {
    trackColors = {};
    for (const t of (trackArray || [])) {
      trackColors[t.track] = t.color;
    }
  }

  function isBlack(midi) {
    return [1, 3, 6, 8, 10].includes(midi % 12);
  }

  function draw(currentTime) {
    const W = canvas.width / (window.devicePixelRatio || 1);
    const H = canvas.height / (window.devicePixelRatio || 1);
    ctx.clearRect(0, 0, W, H);

    const noteW = W / KEY_COUNT;
    const playLineY = H * 0.88;

    // Draw subtle lane lines
    for (let i = 0; i <= KEY_COUNT; i++) {
      const midi = FIRST_MIDI + i;
      const x = i * noteW;
      ctx.strokeStyle = isBlack(midi) ? "rgba(255,255,255,0.02)" : "rgba(255,255,255,0.04)";
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, H);
      ctx.stroke();
    }

    // Draw notes — color-coded by track
    const defaultColor = getComputedStyle(document.body).getPropertyValue("--note-color").trim() || "#4fc3f7";
    const activeColor = getComputedStyle(document.body).getPropertyValue("--note-active").trim() || "#ffffff";

    for (const note of notes) {
      const noteEnd = note.time + note.duration;
      if (noteEnd < currentTime - 0.5 || note.time > currentTime + WINDOW) continue;

      const x = (note.midi - FIRST_MIDI) * noteW;
      const yBot = playLineY - ((note.time - currentTime) / WINDOW) * playLineY;
      const yTop = playLineY - ((noteEnd - currentTime) / WINDOW) * playLineY;
      const h = Math.max(yBot - yTop, 2);

      const isActive = note.time <= currentTime && noteEnd > currentTime;
      const noteColor = trackColors[note.track] || defaultColor;

      if (isActive) {
        ctx.shadowColor = noteColor;
        ctx.shadowBlur = 15;

        // Spawn particles at playback line
        if (Math.abs(note.time - currentTime) < 0.05 && Math.random() < 0.4) {
          const cx = x + noteW / 2;
          for (let p = 0; p < 3; p++) {
            particles.push({
              x: cx + (Math.random() - 0.5) * noteW * 2,
              y: playLineY,
              vx: (Math.random() - 0.5) * 2,
              vy: -(Math.random() * 2 + 1),
              life: 1.0,
              decay: 0.015 + Math.random() * 0.02,
              size: 2 + Math.random() * 3,
              color: noteColor,
            });
          }
        }
      }

      ctx.fillStyle = isActive ? activeColor : noteColor;
      ctx.globalAlpha = isActive ? 1.0 : (0.5 + (note.velocity / 127) * 0.4);

      // Rounded rectangle
      const r = Math.min(3, noteW / 3);
      ctx.beginPath();
      ctx.roundRect(x + 1, yTop, noteW - 2, h, r);
      ctx.fill();

      // Active note glow bar at playback line
      if (isActive) {
        ctx.fillStyle = noteColor;
        ctx.globalAlpha = 0.6;
        ctx.fillRect(x, playLineY - 2, noteW, 4);
      }

      ctx.shadowBlur = 0;
    }
    ctx.globalAlpha = 1.0;

    // Draw & update particles
    for (let i = particles.length - 1; i >= 0; i--) {
      const p = particles[i];
      p.x += p.vx;
      p.y += p.vy;
      p.life -= p.decay;
      if (p.life <= 0) { particles.splice(i, 1); continue; }

      ctx.beginPath();
      ctx.arc(p.x, p.y, p.size * p.life, 0, Math.PI * 2);
      ctx.fillStyle = p.color;
      ctx.globalAlpha = p.life * 0.7;
      ctx.shadowColor = p.color;
      ctx.shadowBlur = 8;
      ctx.fill();
      ctx.shadowBlur = 0;
    }
    ctx.globalAlpha = 1.0;

    // Limit particle count
    if (particles.length > 300) particles.splice(0, particles.length - 300);

    // Draw playback line with glow
    const lineColor = getComputedStyle(document.body).getPropertyValue("--playline").trim() || "#ffffff";
    ctx.strokeStyle = lineColor;
    ctx.shadowColor = lineColor;
    ctx.shadowBlur = 6;
    ctx.lineWidth = 2;
    ctx.setLineDash([8, 4]);
    ctx.beginPath();
    ctx.moveTo(0, playLineY);
    ctx.lineTo(W, playLineY);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.shadowBlur = 0;

    // Draw "past" overlay below play line
    ctx.fillStyle = "rgba(0,0,0,0.25)";
    ctx.fillRect(0, playLineY + 2, W, H - playLineY);
  }

  function setWindow(sec) {
    WINDOW = sec;
  }

  return { init, setNotes, setTracks, draw, resize, setWindow };
})();
