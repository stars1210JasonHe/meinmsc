// keyboard.js — SVG 88-key piano keyboard with highlight support (ES module)

function createKeyboard() {
  const TOTAL_KEYS = 88
  const FIRST_MIDI = 21
  const keyElements = {}

  function isBlack(midi) { return [1, 3, 6, 8, 10].includes(midi % 12) }

  function create(container) {
    const W = container.clientWidth || 800
    const H = container.clientHeight || 110

    let whiteCount = 0
    for (let i = 0; i < TOTAL_KEYS; i++) {
      if (!isBlack(FIRST_MIDI + i)) whiteCount++
    }

    const whiteW = W / whiteCount
    const blackW = whiteW * 0.58
    const blackH = H * 0.62

    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`)
    svg.setAttribute('preserveAspectRatio', 'none')
    svg.style.width = '100%'
    svg.style.height = '100%'

    const whites = []
    const blacks = []

    let whiteX = 0
    const whitePositions = {}
    for (let i = 0; i < TOTAL_KEYS; i++) {
      const midi = FIRST_MIDI + i
      if (!isBlack(midi)) {
        whitePositions[midi] = whiteX
        const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect')
        rect.setAttribute('x', whiteX)
        rect.setAttribute('y', 0)
        rect.setAttribute('width', whiteW - 1)
        rect.setAttribute('height', H)
        rect.setAttribute('class', 'key white')
        rect.setAttribute('data-midi', midi)
        rect.setAttribute('rx', 2)
        whites.push(rect)
        keyElements[midi] = rect
        whiteX += whiteW
      }
    }

    for (let i = 0; i < TOTAL_KEYS; i++) {
      const midi = FIRST_MIDI + i
      if (isBlack(midi)) {
        const prevWhiteMidi = midi - 1
        const prevX = whitePositions[prevWhiteMidi]
        if (prevX !== undefined) {
          const x = prevX + whiteW - blackW / 2
          const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect')
          rect.setAttribute('x', x)
          rect.setAttribute('y', 0)
          rect.setAttribute('width', blackW)
          rect.setAttribute('height', blackH)
          rect.setAttribute('class', 'key black')
          rect.setAttribute('data-midi', midi)
          rect.setAttribute('rx', 2)
          blacks.push(rect)
          keyElements[midi] = rect
        }
      }
    }

    whites.forEach(r => svg.appendChild(r))
    blacks.forEach(r => svg.appendChild(r))
    container.innerHTML = ''
    container.appendChild(svg)
  }

  function highlight(activeNotes, trackColors) {
    const activeMap = {}
    for (const n of activeNotes) {
      const color = (trackColors && trackColors[n.track]) || null
      activeMap[n.midi] = color
    }
    for (const [midi, el] of Object.entries(keyElements)) {
      const midiNum = Number(midi)
      if (midiNum in activeMap) {
        el.classList.add('active')
        if (activeMap[midiNum]) el.style.fill = activeMap[midiNum]
      } else {
        el.classList.remove('active')
        el.style.fill = ''
      }
    }
  }

  function clear() {
    for (const el of Object.values(keyElements)) {
      el.style.fill = ''
      el.classList.remove('active')
    }
  }

  return { create, highlight, clear }
}

export const Keyboard = createKeyboard()
