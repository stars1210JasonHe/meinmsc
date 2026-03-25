// cover-fx.js — WebGL cover art reveal effect with glow
// Dissolves cover image in sync with music, adds colored glow from active notes
const CoverFX = (() => {
  let gl, program, canvas;
  let imageTexture, noiseTexture;
  let uniforms = {};
  let imageLoaded = false;
  let fallbackMode = false;
  let imageW = 1, imageH = 1;

  // Smoothed values (envelope followers)
  let smoothIntensity = 0;
  let smoothGlowR = 0, smoothGlowG = 0, smoothGlowB = 0;
  let revealProgress = 0;

  // Shaders
  const VERT = `
    attribute vec2 a_pos;
    attribute vec2 a_uv;
    varying vec2 v_uv;
    void main() {
      v_uv = a_uv;
      gl_Position = vec4(a_pos, 0.0, 1.0);
    }
  `;

  const FRAG = `
    precision mediump float;
    varying vec2 v_uv;
    uniform sampler2D u_image;
    uniform sampler2D u_noise;
    // Flip Y for correct image orientation
    #define UV vec2(v_uv.x, 1.0 - v_uv.y)
    uniform float u_reveal;       // 0→1 overall reveal progress
    uniform float u_glowIntensity;// 0→1 current music intensity
    uniform vec3 u_glowColor;     // active track color
    uniform vec2 u_glowCenter;    // where glow originates (0-1)
    uniform float u_time;         // for animation
    uniform vec2 u_resolution;    // canvas size
    uniform vec2 u_imageSize;     // original image size

    // Smart fit: fills the shorter dimension, mirrors the overflow side
    vec2 smartFitUV(vec2 uv) {
      float canvasAspect = u_resolution.x / u_resolution.y;
      float imageAspect = u_imageSize.x / u_imageSize.y;
      if (canvasAspect > imageAspect) {
        // Wide screen: fill height, mirror sides
        float scaleX = imageAspect / canvasAspect;
        return vec2((uv.x - 0.5) / scaleX + 0.5, uv.y);
      } else {
        // Narrow screen: fill width, mirror top/bottom
        float scaleY = canvasAspect / imageAspect;
        return vec2(uv.x, (uv.y - 0.5) / scaleY + 0.5);
      }
    }

    // Blur by sampling 9 nearby points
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
        // Mirror UV back into image (both axes)
        vec2 mirrorUV = vec2(
          fitUV.x < 0.0 ? -fitUV.x : (fitUV.x > 1.0 ? 2.0 - fitUV.x : fitUV.x),
          fitUV.y < 0.0 ? -fitUV.y : (fitUV.y > 1.0 ? 2.0 - fitUV.y : fitUV.y)
        );
        mirrorUV = clamp(mirrorUV, 0.0, 1.0);

        // Blurred mirror
        img = blurSample(u_image, mirrorUV, 0.025);

        // Darken + desaturate
        float grey = dot(img.rgb, vec3(0.3, 0.59, 0.11));
        img.rgb = mix(img.rgb, vec3(grey), 0.4);
        img.rgb *= 0.35;
      }
      float noise = texture2D(u_noise, UV).r;

      // Distance from center (for radial reveal)
      float radial = length(UV - vec2(0.5));

      // Reveal threshold: mix radial + noise
      // Radial from center, with noise for organic feel
      float threshold = radial * 0.5 + noise * 0.3 + 0.1;

      // Aggressive reveal curve: fast initial reveal, slow refinement
      // At progress 0.3 → ~70% visible, at 0.6 → ~90%
      float revealCurve = pow(u_reveal, 0.4);

      // Smooth alpha with soft edge
      float edge = 0.08;
      float alpha = smoothstep(threshold - edge, threshold + edge, revealCurve);

      // Glow effect — radiates from glow center
      float glowDist = length(v_uv - u_glowCenter);
      float glowBase = exp(-glowDist * 4.0) * u_glowIntensity;
      // Breathing animation
      float breath = 0.7 + 0.3 * sin(u_time * 3.0);
      vec3 glow = u_glowColor * glowBase * breath * 0.5;

      // Edge glow — bright edge where reveal is happening
      float edgeDist = abs(threshold - revealCurve);
      float edgeGlow = exp(-edgeDist * 30.0) * 0.4 * u_glowIntensity;
      vec3 edgeColor = u_glowColor * edgeGlow;

      // Combine
      vec3 finalColor = img.rgb + glow + edgeColor;
      gl_FragColor = vec4(finalColor, alpha);
    }
  `;

  function init(canvasEl) {
    canvas = canvasEl;
    gl = canvas.getContext("webgl", { alpha: true, premultipliedAlpha: false });

    if (!gl) {
      console.warn("CoverFX: WebGL not available, using fallback");
      fallbackMode = true;
      return;
    }

    // Compile shaders
    const vs = _compileShader(gl.VERTEX_SHADER, VERT);
    const fs = _compileShader(gl.FRAGMENT_SHADER, FRAG);
    if (!vs || !fs) { fallbackMode = true; return; }

    program = gl.createProgram();
    gl.attachShader(program, vs);
    gl.attachShader(program, fs);
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      console.error("CoverFX: shader link failed", gl.getProgramInfoLog(program));
      fallbackMode = true;
      return;
    }
    gl.useProgram(program);

    // Full-screen quad
    const verts = new Float32Array([
      -1,-1, 0,0,   1,-1, 1,0,   -1,1, 0,1,
       1,-1, 1,0,   1, 1, 1,1,   -1,1, 0,1,
    ]);
    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, verts, gl.STATIC_DRAW);

    const aPos = gl.getAttribLocation(program, "a_pos");
    const aUv = gl.getAttribLocation(program, "a_uv");
    gl.enableVertexAttribArray(aPos);
    gl.enableVertexAttribArray(aUv);
    gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 16, 0);
    gl.vertexAttribPointer(aUv, 2, gl.FLOAT, false, 16, 8);

    // Get uniform locations
    uniforms.image = gl.getUniformLocation(program, "u_image");
    uniforms.noise = gl.getUniformLocation(program, "u_noise");
    uniforms.reveal = gl.getUniformLocation(program, "u_reveal");
    uniforms.glowIntensity = gl.getUniformLocation(program, "u_glowIntensity");
    uniforms.glowColor = gl.getUniformLocation(program, "u_glowColor");
    uniforms.glowCenter = gl.getUniformLocation(program, "u_glowCenter");
    uniforms.time = gl.getUniformLocation(program, "u_time");
    uniforms.resolution = gl.getUniformLocation(program, "u_resolution");
    uniforms.imageSize = gl.getUniformLocation(program, "u_imageSize");

    // Generate noise texture
    _createNoiseTexture();

    // Enable blending for transparency
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);

    console.log("CoverFX: WebGL initialized");
  }

  function loadImage(url) {
    imageLoaded = false;
    revealProgress = 0;
    smoothIntensity = 0;

    if (fallbackMode) {
      canvas.style.backgroundImage = `url(${url})`;
      canvas.style.opacity = "0";
      return;
    }

    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      _resize();
      // Create texture from image
      if (imageTexture) gl.deleteTexture(imageTexture);
      imageTexture = gl.createTexture();
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, imageTexture);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
      imageW = img.width;
      imageH = img.height;
      imageLoaded = true;
      console.log("CoverFX: image loaded", img.width, img.height);
    };
    img.src = url;
  }

  function update(noteCount, avgVelocity, glowColor, glowCenterX, duration, currentTime) {
    if (fallbackMode) {
      // Simple CSS fallback
      const progress = duration > 0 ? Math.min(currentTime / duration, 1) : 0;
      canvas.style.opacity = String(Math.pow(progress, 0.4));
      return;
    }

    if (!imageLoaded || !gl) return;

    // Envelope follower — smooth intensity
    const targetIntensity = Math.min(noteCount / 6, 1);
    smoothIntensity += (targetIntensity - smoothIntensity) * 0.06;

    // Reveal progress — accumulates based on intensity + time
    // Slower reveal: full image takes ~80% of song duration
    const baseRate = duration > 0 ? 0.00012 : 0;
    const intensityRate = smoothIntensity * 0.0008;
    revealProgress = Math.min(revealProgress + baseRate + intensityRate, 1.0);

    // Smooth glow color
    const r = ((glowColor >> 16) & 0xFF) / 255;
    const g = ((glowColor >> 8) & 0xFF) / 255;
    const b = (glowColor & 0xFF) / 255;
    smoothGlowR += (r - smoothGlowR) * 0.08;
    smoothGlowG += (g - smoothGlowG) * 0.08;
    smoothGlowB += (b - smoothGlowB) * 0.08;

    // Render
    _resize();
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.clear(gl.COLOR_BUFFER_BIT);

    gl.useProgram(program);

    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, imageTexture);
    gl.uniform1i(uniforms.image, 0);

    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, noiseTexture);
    gl.uniform1i(uniforms.noise, 1);

    gl.uniform2f(uniforms.resolution, canvas.width, canvas.height);
    gl.uniform2f(uniforms.imageSize, imageW, imageH);
    gl.uniform1f(uniforms.reveal, revealProgress);
    gl.uniform1f(uniforms.glowIntensity, smoothIntensity);
    gl.uniform3f(uniforms.glowColor, smoothGlowR, smoothGlowG, smoothGlowB);
    gl.uniform2f(uniforms.glowCenter, glowCenterX, 0.5);
    gl.uniform1f(uniforms.time, performance.now() / 1000);

    gl.drawArrays(gl.TRIANGLES, 0, 6);
  }

  function reset() {
    revealProgress = 0;
    smoothIntensity = 0;
    if (fallbackMode) {
      canvas.style.opacity = "0";
    } else if (gl) {
      gl.clear(gl.COLOR_BUFFER_BIT);
    }
  }

  function getRevealProgress() {
    return revealProgress;
  }

  // --- Internal ---

  function _resize() {
    const rect = canvas.getBoundingClientRect();
    const w = Math.round(rect.width) || 800;
    const h = Math.round(rect.height) || 400;
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
  }

  function _compileShader(type, source) {
    const s = gl.createShader(type);
    gl.shaderSource(s, source);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
      console.error("CoverFX: shader compile error", gl.getShaderInfoLog(s));
      return null;
    }
    return s;
  }

  function _createNoiseTexture() {
    const size = 256;
    const data = new Uint8Array(size * size * 4);
    for (let i = 0; i < size * size; i++) {
      const v = Math.random() * 255;
      data[i * 4] = v;
      data[i * 4 + 1] = v;
      data[i * 4 + 2] = v;
      data[i * 4 + 3] = 255;
    }
    noiseTexture = gl.createTexture();
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, noiseTexture);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, size, size, 0, gl.RGBA, gl.UNSIGNED_BYTE, data);
  }

  return { init, loadImage, update, reset, getRevealProgress };
})();
