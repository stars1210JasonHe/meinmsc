// cover-fx.js — WebGL cover art reveal effect with glow (ES module)

function createCoverFX() {
  let gl, program, canvas
  let imageTexture, noiseTexture
  let uniforms = {}
  let imageLoaded = false
  let fallbackMode = false
  let imageW = 1, imageH = 1

  let smoothIntensity = 0
  let smoothGlowR = 0, smoothGlowG = 0, smoothGlowB = 0
  let revealProgress = 0

  const VERT = `
    attribute vec2 a_pos;
    attribute vec2 a_uv;
    varying vec2 v_uv;
    void main() {
      v_uv = a_uv;
      gl_Position = vec4(a_pos, 0.0, 1.0);
    }
  `

  const FRAG = `
    precision mediump float;
    varying vec2 v_uv;
    uniform sampler2D u_image;
    uniform sampler2D u_noise;
    #define UV vec2(v_uv.x, 1.0 - v_uv.y)
    uniform float u_reveal;
    uniform float u_glowIntensity;
    uniform vec3 u_glowColor;
    uniform vec2 u_glowCenter;
    uniform float u_time;
    uniform vec2 u_resolution;
    uniform vec2 u_imageSize;

    vec2 smartFitUV(vec2 uv) {
      float canvasAspect = u_resolution.x / u_resolution.y;
      float imageAspect = u_imageSize.x / u_imageSize.y;
      if (canvasAspect > imageAspect) {
        float scaleX = imageAspect / canvasAspect;
        return vec2((uv.x - 0.5) / scaleX + 0.5, uv.y);
      } else {
        float scaleY = canvasAspect / imageAspect;
        return vec2(uv.x, (uv.y - 0.5) / scaleY + 0.5);
      }
    }

    vec4 blurSample(sampler2D tex, vec2 uv, float radius) {
      vec4 s = texture2D(tex, uv);
      s += texture2D(tex, uv + vec2(radius, 0.0));
      s += texture2D(tex, uv - vec2(radius, 0.0));
      s += texture2D(tex, uv + vec2(0.0, radius));
      s += texture2D(tex, uv - vec2(0.0, radius));
      s += texture2D(tex, uv + vec2(radius, radius));
      s += texture2D(tex, uv - vec2(radius, radius));
      s += texture2D(tex, uv + vec2(radius, -radius));
      s += texture2D(tex, uv + vec2(-radius, radius));
      return s / 9.0;
    }

    void main() {
      vec2 fitUV = smartFitUV(UV);
      bool inBounds = fitUV.x >= 0.0 && fitUV.x <= 1.0 && fitUV.y >= 0.0 && fitUV.y <= 1.0;

      vec4 img;
      if (inBounds) {
        img = texture2D(u_image, fitUV);
      } else {
        vec2 mirrorUV = vec2(
          fitUV.x < 0.0 ? -fitUV.x : (fitUV.x > 1.0 ? 2.0 - fitUV.x : fitUV.x),
          fitUV.y < 0.0 ? -fitUV.y : (fitUV.y > 1.0 ? 2.0 - fitUV.y : fitUV.y)
        );
        mirrorUV = clamp(mirrorUV, 0.0, 1.0);
        img = blurSample(u_image, mirrorUV, 0.025);
        float grey = dot(img.rgb, vec3(0.3, 0.59, 0.11));
        img.rgb = mix(img.rgb, vec3(grey), 0.4);
        img.rgb *= 0.35;
      }
      float noise = texture2D(u_noise, UV).r;
      float radial = length(UV - vec2(0.5));
      float threshold = radial * 0.5 + noise * 0.3 + 0.1;
      float revealCurve = pow(u_reveal, 0.4);
      float edge = 0.08;
      float alpha = smoothstep(threshold - edge, threshold + edge, revealCurve);
      float glowDist = length(v_uv - u_glowCenter);
      float glowBase = exp(-glowDist * 4.0) * u_glowIntensity;
      float breath = 0.7 + 0.3 * sin(u_time * 3.0);
      vec3 glow = u_glowColor * glowBase * breath * 0.5;
      float edgeDist = abs(threshold - revealCurve);
      float edgeGlow = exp(-edgeDist * 30.0) * 0.4 * u_glowIntensity;
      vec3 edgeColor = u_glowColor * edgeGlow;
      vec3 finalColor = img.rgb + glow + edgeColor;
      gl_FragColor = vec4(finalColor, alpha);
    }
  `

  function init(canvasEl) {
    canvas = canvasEl
    gl = canvas.getContext('webgl', { alpha: true, premultipliedAlpha: false })
    if (!gl) { fallbackMode = true; return }

    const vs = _compileShader(gl.VERTEX_SHADER, VERT)
    const fs = _compileShader(gl.FRAGMENT_SHADER, FRAG)
    if (!vs || !fs) { fallbackMode = true; return }

    program = gl.createProgram()
    gl.attachShader(program, vs)
    gl.attachShader(program, fs)
    gl.linkProgram(program)
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) { fallbackMode = true; return }
    gl.useProgram(program)

    const verts = new Float32Array([
      -1,-1, 0,0,  1,-1, 1,0,  -1,1, 0,1,
       1,-1, 1,0,  1, 1, 1,1,  -1,1, 0,1,
    ])
    const buf = gl.createBuffer()
    gl.bindBuffer(gl.ARRAY_BUFFER, buf)
    gl.bufferData(gl.ARRAY_BUFFER, verts, gl.STATIC_DRAW)

    const aPos = gl.getAttribLocation(program, 'a_pos')
    const aUv = gl.getAttribLocation(program, 'a_uv')
    gl.enableVertexAttribArray(aPos)
    gl.enableVertexAttribArray(aUv)
    gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 16, 0)
    gl.vertexAttribPointer(aUv, 2, gl.FLOAT, false, 16, 8)

    uniforms.image = gl.getUniformLocation(program, 'u_image')
    uniforms.noise = gl.getUniformLocation(program, 'u_noise')
    uniforms.reveal = gl.getUniformLocation(program, 'u_reveal')
    uniforms.glowIntensity = gl.getUniformLocation(program, 'u_glowIntensity')
    uniforms.glowColor = gl.getUniformLocation(program, 'u_glowColor')
    uniforms.glowCenter = gl.getUniformLocation(program, 'u_glowCenter')
    uniforms.time = gl.getUniformLocation(program, 'u_time')
    uniforms.resolution = gl.getUniformLocation(program, 'u_resolution')
    uniforms.imageSize = gl.getUniformLocation(program, 'u_imageSize')

    _createNoiseTexture()
    gl.enable(gl.BLEND)
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA)
  }

  function loadImage(url) {
    imageLoaded = false
    revealProgress = 0
    smoothIntensity = 0
    if (fallbackMode) { canvas.style.backgroundImage = `url(${url})`; canvas.style.opacity = '0'; return }

    const img = new Image()
    img.crossOrigin = 'anonymous'
    img.onload = () => {
      _resize()
      if (imageTexture) gl.deleteTexture(imageTexture)
      imageTexture = gl.createTexture()
      gl.activeTexture(gl.TEXTURE0)
      gl.bindTexture(gl.TEXTURE_2D, imageTexture)
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE)
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE)
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR)
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR)
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img)
      imageW = img.width
      imageH = img.height
      imageLoaded = true
    }
    img.src = url
  }

  function update(noteCount, avgVelocity, glowColor, glowCenterX, duration, currentTime) {
    if (fallbackMode) {
      const progress = duration > 0 ? Math.min(currentTime / duration, 1) : 0
      canvas.style.opacity = String(Math.pow(progress, 0.4))
      return
    }
    if (!imageLoaded || !gl) return

    const targetIntensity = Math.min(noteCount / 6, 1)
    smoothIntensity += (targetIntensity - smoothIntensity) * 0.06

    const baseRate = duration > 0 ? 0.00012 : 0
    const intensityRate = smoothIntensity * 0.0008
    revealProgress = Math.min(revealProgress + baseRate + intensityRate, 1.0)

    const r = ((glowColor >> 16) & 0xFF) / 255
    const g = ((glowColor >> 8) & 0xFF) / 255
    const b = (glowColor & 0xFF) / 255
    smoothGlowR += (r - smoothGlowR) * 0.08
    smoothGlowG += (g - smoothGlowG) * 0.08
    smoothGlowB += (b - smoothGlowB) * 0.08

    _resize()
    gl.viewport(0, 0, canvas.width, canvas.height)
    gl.clear(gl.COLOR_BUFFER_BIT)
    gl.useProgram(program)
    gl.activeTexture(gl.TEXTURE0)
    gl.bindTexture(gl.TEXTURE_2D, imageTexture)
    gl.uniform1i(uniforms.image, 0)
    gl.activeTexture(gl.TEXTURE1)
    gl.bindTexture(gl.TEXTURE_2D, noiseTexture)
    gl.uniform1i(uniforms.noise, 1)
    gl.uniform2f(uniforms.resolution, canvas.width, canvas.height)
    gl.uniform2f(uniforms.imageSize, imageW, imageH)
    gl.uniform1f(uniforms.reveal, revealProgress)
    gl.uniform1f(uniforms.glowIntensity, smoothIntensity)
    gl.uniform3f(uniforms.glowColor, smoothGlowR, smoothGlowG, smoothGlowB)
    gl.uniform2f(uniforms.glowCenter, glowCenterX, 0.5)
    gl.uniform1f(uniforms.time, performance.now() / 1000)
    gl.drawArrays(gl.TRIANGLES, 0, 6)
  }

  function reset() {
    revealProgress = 0
    smoothIntensity = 0
    if (fallbackMode) { canvas.style.opacity = '0' }
    else if (gl) { gl.clear(gl.COLOR_BUFFER_BIT) }
  }

  function _resize() {
    const rect = canvas.getBoundingClientRect()
    const w = Math.round(rect.width) || 800
    const h = Math.round(rect.height) || 400
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h }
  }

  function _compileShader(type, source) {
    const s = gl.createShader(type)
    gl.shaderSource(s, source)
    gl.compileShader(s)
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) { console.error('CoverFX shader error', gl.getShaderInfoLog(s)); return null }
    return s
  }

  function _createNoiseTexture() {
    const size = 256
    const data = new Uint8Array(size * size * 4)
    for (let i = 0; i < size * size; i++) {
      const v = Math.random() * 255
      data[i * 4] = v; data[i * 4 + 1] = v; data[i * 4 + 2] = v; data[i * 4 + 3] = 255
    }
    noiseTexture = gl.createTexture()
    gl.activeTexture(gl.TEXTURE1)
    gl.bindTexture(gl.TEXTURE_2D, noiseTexture)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR)
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, size, size, 0, gl.RGBA, gl.UNSIGNED_BYTE, data)
  }

  return { init, loadImage, update, reset }
}

export const CoverFX = createCoverFX()
