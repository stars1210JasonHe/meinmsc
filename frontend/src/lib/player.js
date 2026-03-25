// player.js — Tone.js MIDI playback engine (ES module, lazy init)
import * as Tone from 'tone'

function createPlayer() {
  let scheduledEvents = []
  let notes = []
  let meta = {}
  let tracks = []
  let timeCallback = null
  let animFrame = null
  let playing = false
  let speedRate = 1.0

  const SF_BASE = 'https://gleitz.github.io/midi-js-soundfonts/MusyngKite'
  const GM_NAMES = {
    0: 'acoustic_grand_piano', 1: 'bright_acoustic_piano', 6: 'harpsichord',
    24: 'acoustic_guitar_nylon', 25: 'acoustic_guitar_steel',
    32: 'acoustic_bass', 40: 'violin', 41: 'viola', 42: 'cello',
    43: 'contrabass', 44: 'tremolo_strings', 46: 'orchestral_harp',
    47: 'timpani', 48: 'string_ensemble_1', 49: 'string_ensemble_2',
    52: 'choir_aahs', 56: 'trumpet', 57: 'trombone', 58: 'tuba',
    60: 'french_horn', 61: 'brass_section',
    68: 'oboe', 69: 'english_horn', 70: 'bassoon', 71: 'clarinet',
    72: 'piccolo', 73: 'flute', 74: 'recorder',
    80: 'lead_1_square', 88: 'pad_1_new_age',
    107: 'koto',
  }

  // Reverb — created lazily on first use
  let _reverb = null
  function getReverb() {
    if (!_reverb) _reverb = new Tone.Reverb({ decay: 1.5, wet: 0.15 }).toDestination()
    return _reverb
  }

  let samplers = {}
  let samplerReady = {}
  let samplerAnalysers = {}
  let trackMuted = {}
  let trackVolume = {}
  let overrideProgram = null

  async function _loadSampler(program) {
    if (samplers[program]) return
    const name = GM_NAMES[program] || 'acoustic_grand_piano'
    const baseUrl = `${SF_BASE}/${name}-mp3/`

    const samples = {}
    const noteNames = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'Gb', 'G', 'Ab', 'A', 'Bb', 'B']
    for (let octave = 1; octave <= 7; octave++) {
      for (const n of noteNames) {
        const key = `${n}${octave}`
        samples[key] = `${key.replace('#', 's')}.mp3`
      }
    }

    const isStrings = [40,41,42,43,44,48,49].includes(program)
    const isWinds = [68,69,70,71,72,73,74].includes(program)
    const isPiano = [0,1,2,3,4,5,6,7].includes(program)
    const release = isStrings ? 0.3 : isWinds ? 0.2 : isPiano ? 0.8 : 0.4
    const attack = isStrings ? 0.08 : isWinds ? 0.05 : 0.01

    const analyser = new Tone.Analyser('waveform', 256)
    samplerAnalysers[program] = analyser

    samplerReady[program] = false
    samplers[program] = new Tone.Sampler({
      urls: samples,
      baseUrl: baseUrl,
      release: release,
      attack: attack,
      curve: 'exponential',
      onload: () => {
        samplerReady[program] = true
      },
    }).connect(analyser).connect(getReverb())

    await Tone.loaded()
  }

  function _getSamplerForNote(note) {
    if (overrideProgram !== null) return samplers[overrideProgram]
    for (const t of tracks) {
      if (t.track === note.track) return samplers[t.program] || samplers[0]
    }
    return samplers[0] || Object.values(samplers)[0]
  }

  async function _loadAllInstruments() {
    const programs = new Set()
    if (overrideProgram !== null) { programs.add(overrideProgram) }
    else { for (const t of tracks) programs.add(t.program) }
    if (programs.size === 0) programs.add(0)
    await Promise.all([...programs].map(p => _loadSampler(p)))
  }

  function load(noteArray, metaObj, trackArray) {
    notes = noteArray
    meta = metaObj
    tracks = trackArray || []
    stop()
    trackMuted = {}
    trackVolume = {}
    for (const t of tracks) {
      trackMuted[t.track] = false
      trackVolume[t.track] = 1.0
    }
  }

  function _scheduleNotes(fromTime) {
    _clearScheduled()
    const transport = Tone.getTransport()
    for (const note of notes) {
      if (note.time < fromTime - 0.1) continue
      if (trackMuted[note.track]) continue
      const scaledTime = note.time / speedRate
      const scaledDur = note.duration / speedRate
      if (scaledTime < transport.seconds - 0.1) continue
      const id = transport.schedule((time) => {
        const sampler = _getSamplerForNote(note)
        if (sampler && samplerReady[overrideProgram !== null ? overrideProgram : _getProgramForTrack(note.track)]) {
          try {
            const vol = trackVolume[note.track] ?? 1.0
            sampler.triggerAttackRelease(
              Tone.Frequency(note.midi, 'midi').toFrequency(),
              Math.min(scaledDur, 8), time, (note.velocity / 127) * vol
            )
          } catch (_) {}
        }
      }, scaledTime)
      scheduledEvents.push(id)
    }
  }

  function _getProgramForTrack(trackIdx) {
    for (const t of tracks) { if (t.track === trackIdx) return t.program }
    return 0
  }

  function _clearScheduled() {
    const transport = Tone.getTransport()
    for (const id of scheduledEvents) transport.clear(id)
    scheduledEvents = []
  }

  async function play() {
    if (!notes.length) return
    await Tone.start()
    await _loadAllInstruments()

    const transport = Tone.getTransport()
    if (transport.state === 'paused') { transport.start() }
    else { _scheduleNotes(transport.seconds); transport.start() }
    playing = true
    _animate()
  }

  function pause() {
    Tone.getTransport().pause()
    playing = false
    if (animFrame) cancelAnimationFrame(animFrame)
  }

  function stop() {
    const transport = Tone.getTransport()
    transport.stop()
    transport.seconds = 0
    _clearScheduled()
    for (const s of Object.values(samplers)) { try { s.releaseAll() } catch (_) {} }
    playing = false
    if (animFrame) cancelAnimationFrame(animFrame)
    if (timeCallback) timeCallback(0)
  }

  function seek(time) {
    const wasPlaying = playing
    const transport = Tone.getTransport()
    transport.stop()
    _clearScheduled()
    for (const s of Object.values(samplers)) { try { s.releaseAll() } catch (_) {} }
    transport.seconds = time / speedRate
    _scheduleNotes(time)
    if (wasPlaying) { transport.start(); playing = true; _animate() }
    if (timeCallback) timeCallback(time)
  }

  function setSpeed(rate) {
    const wasPlaying = playing
    const realTime = Tone.getTransport().seconds * speedRate
    speedRate = rate
    if (wasPlaying) {
      const transport = Tone.getTransport()
      transport.stop()
      _clearScheduled()
      for (const s of Object.values(samplers)) { try { s.releaseAll() } catch (_) {} }
      transport.seconds = realTime / speedRate
      _scheduleNotes(realTime)
      transport.start()
      playing = true
      _animate()
    }
  }

  async function setInstrument(program) {
    const wasPlaying = playing
    const currentSec = Tone.getTransport().seconds
    if (wasPlaying) pause()
    overrideProgram = program
    await _loadSampler(program)
    if (wasPlaying) { seek(currentSec); play() }
  }

  async function clearInstrumentOverride() {
    overrideProgram = null
    await _loadAllInstruments()
  }

  function setTrackMuted(trackIdx, muted) {
    trackMuted[trackIdx] = muted
    if (playing) {
      // currentTime() returns note-time (transport.seconds * speedRate)
      const t = currentTime()
      seek(t)
    }
  }

  function setTrackVolume(trackIdx, vol) { trackVolume[trackIdx] = vol }

  function currentTime() { return Tone.getTransport().seconds * speedRate }
  function isPlaying() { return playing }
  function onTimeUpdate(cb) { timeCallback = cb }
  function getDuration() { return meta.duration || 0 }
  function getTracks() { return tracks }
  function getAnalysers() { return samplerAnalysers }

  let loopEnabled = false
  let onEndCallback = null
  function setLoop(enabled) { loopEnabled = enabled }
  function onEnd(cb) { onEndCallback = cb }

  function setVolume(vol) {
    Tone.getDestination().volume.value = vol <= 0 ? -Infinity : 20 * Math.log10(vol)
  }

  function _animate() {
    if (!playing) return
    const t = Tone.getTransport().seconds * speedRate
    if (timeCallback) timeCallback(t)
    if (meta.duration && t >= meta.duration) {
      if (loopEnabled) { seek(0); play() }
      else { stop(); if (onEndCallback) onEndCallback() }
      return
    }
    animFrame = requestAnimationFrame(_animate)
  }

  return {
    load, play, pause, stop, seek,
    setSpeed, setInstrument, clearInstrumentOverride,
    setVolume, setLoop,
    setTrackMuted, setTrackVolume,
    currentTime, isPlaying, onTimeUpdate, onEnd, getDuration, getTracks, getAnalysers,
  }
}

// Lazy singleton — avoids AudioContext creation at import time
let _instance
export function getPlayer() {
  if (!_instance) _instance = createPlayer()
  return _instance
}
