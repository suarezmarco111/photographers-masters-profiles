/* Photographers & Masters Profiles — Local WebGL 33-point LUT Viewer
 * Zero external dependencies. All image processing runs locally in WebGL.
 */
(function () {
  "use strict";

  const REPO_URL = "https://github.com/suarezmarco111/photographers-masters-profiles/blob/main/";
  const LUT_SIZE = 33;

  const VERT_SRC = `
    attribute vec2 a_pos;
    varying vec2 v_uv;
    void main() {
      v_uv = vec2((a_pos.x + 1.0) * 0.5, 1.0 - (a_pos.y + 1.0) * 0.5);
      gl_Position = vec4(a_pos, 0.0, 1.0);
    }
  `;

  // Exact 3D trilinear LUT lookup from a packed 1089x33 PNG strip:
  // x = b * 33 + r, y = g, with texel-center UVs so LINEAR filtering never bleeds across slices.
  const FRAG_SRC = `
    precision highp float;
    uniform sampler2D u_image;
    uniform sampler2D u_lut;
    uniform float u_split;
    uniform float u_lutSize;
    uniform float u_showOrig;
    uniform float u_exaggerate;
    varying vec2 v_uv;

    vec3 applyLut3D(vec3 rgb) {
      vec3 c = clamp(rgb, 0.0, 1.0);
      float n = u_lutSize;
      float maxIdx = n - 1.0;
      float stripW = n * n;

      float bCoord = c.b * maxIdx;
      float b0 = floor(bCoord);
      float b1 = min(maxIdx, b0 + 1.0);
      float fb = bCoord - b0;

      float rOffset = 0.5 + c.r * maxIdx;
      float v = (0.5 + c.g * maxIdx) / n;
      float u0 = (b0 * n + rOffset) / stripW;
      float u1 = (b1 * n + rOffset) / stripW;

      vec3 col0 = texture2D(u_lut, vec2(u0, v)).rgb;
      vec3 col1 = texture2D(u_lut, vec2(u1, v)).rgb;
      return mix(col0, col1, fb);
    }

    void main() {
      vec4 src = texture2D(u_image, v_uv);
      if (u_showOrig > 0.5 || v_uv.x < u_split) {
        gl_FragColor = vec4(src.rgb, 1.0);
      } else {
        vec3 graded = applyLut3D(src.rgb);
        vec3 outCol = (u_exaggerate == 1.0)
          ? graded
          : clamp(src.rgb + u_exaggerate * (graded - src.rgb), 0.0, 1.0);
        gl_FragColor = vec4(outCol, 1.0);
      }
    }
  `;

  const state = {
    catalog: null,
    flatProfiles: [],
    activeProfile: null,
    activeFilter: "all",
    searchQuery: "",
    split: 0.5,
    holdOriginal: false,
    exaggerateOn: false,
    exaggerateFactor: 1.0,
    desqueezeFactor: 1.0,
    imageLabel: "Default Sample (CC0)",
    origWidth: 0,
    origHeight: 0,
    imageWidth: 0,
    imageHeight: 0,
    sizeCapped: false,
    lutCache: new Map(),
    gl: null,
    program: null,
    loc: {},
    imageTex: null,
    lutTex: null,
    useFallback2D: false,
    currentImage: null,
    currentLutImage: null,
  };

  // DOM references
  const el = {
    catalogMeta: document.getElementById("catalog-meta"),
    photoInput: document.getElementById("photo-input"),
    btnResetSample: document.getElementById("btn-reset-sample"),
    btnDownload: document.getElementById("btn-download"),
    search: document.getElementById("profile-search"),
    modeButtons: Array.from(document.querySelectorAll(".mode-filters .chip")),
    profileList: document.getElementById("profile-list"),
    dropZone: document.getElementById("drop-zone"),
    dropOverlay: document.getElementById("drop-overlay"),
    canvasFrame: document.getElementById("canvas-frame"),
    canvas: document.getElementById("gl-canvas"),
    splitLine: document.getElementById("split-line"),
    pillBefore: document.getElementById("pill-before"),
    pillAfter: document.getElementById("pill-after"),
    splitRange: document.getElementById("split-range"),
    splitPct: document.getElementById("split-pct"),
    btnSplit50: document.getElementById("btn-split-50"),
    btnSplitAfter: document.getElementById("btn-split-after"),
    btnHoldBefore: document.getElementById("btn-hold-before"),
    exaggerateToggle: document.getElementById("exaggerate-toggle"),
    exaggerateControls: document.getElementById("exaggerate-controls"),
    exaggerateRange: document.getElementById("exaggerate-range"),
    exaggerateVal: document.getElementById("exaggerate-val"),
    exaggerateBadge: document.getElementById("exaggerate-badge"),
    desqueezeSelect: document.getElementById("desqueeze-select"),
    desqueezeBadge: document.getElementById("desqueeze-badge"),
    renderStatus: document.getElementById("render-status"),
    stageError: document.getElementById("stage-error"),
    monographContent: document.getElementById("monograph-content"),
    sidebarPanel: document.getElementById("sidebar-panel"),
    monographPanel: document.getElementById("monograph-panel"),
    btnMobileProfiles: document.getElementById("btn-mobile-profiles"),
    btnMobileMonograph: document.getElementById("btn-mobile-monograph"),
    mobileActiveLabel: document.getElementById("mobile-active-label"),
  };

  function showError(msg) {
    if (!msg) {
      el.stageError.hidden = true;
      el.stageError.textContent = "";
      return;
    }
    el.stageError.textContent = msg;
    el.stageError.hidden = false;
  }

  // -------------------------------------------------------------------------
  // WebGL setup & rendering
  // -------------------------------------------------------------------------

  function compileShader(gl, type, src) {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      const info = gl.getShaderInfoLog(sh);
      gl.deleteShader(sh);
      throw new Error("Shader compile error: " + info);
    }
    return sh;
  }

  function createTexture(gl, filter) {
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, filter);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, filter);
    return tex;
  }

  function initWebGL() {
    const opts = { preserveDrawingBuffer: true, premultipliedAlpha: false, antialias: false };
    const gl = el.canvas.getContext("webgl", opts) || el.canvas.getContext("experimental-webgl", opts);
    if (!gl) {
      state.useFallback2D = true;
      el.renderStatus.textContent = "Canvas 2D fallback (WebGL unavailable)";
      return false;
    }

    const vs = compileShader(gl, gl.VERTEX_SHADER, VERT_SRC);
    const fs = compileShader(gl, gl.FRAGMENT_SHADER, FRAG_SRC);
    const prog = gl.createProgram();
    gl.attachShader(prog, vs);
    gl.attachShader(prog, fs);
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
      throw new Error("WebGL link error: " + gl.getProgramInfoLog(prog));
    }

    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(
      gl.ARRAY_BUFFER,
      new Float32Array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1]),
      gl.STATIC_DRAW
    );

    const aPos = gl.getAttribLocation(prog, "a_pos");
    gl.enableVertexAttribArray(aPos);
    gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 0, 0);

    state.gl = gl;
    state.program = prog;
    state.loc = {
      u_image: gl.getUniformLocation(prog, "u_image"),
      u_lut: gl.getUniformLocation(prog, "u_lut"),
      u_split: gl.getUniformLocation(prog, "u_split"),
      u_lutSize: gl.getUniformLocation(prog, "u_lutSize"),
      u_showOrig: gl.getUniformLocation(prog, "u_showOrig"),
      u_exaggerate: gl.getUniformLocation(prog, "u_exaggerate"),
    };
    state.imageTex = createTexture(gl, gl.LINEAR);
    state.lutTex = createTexture(gl, gl.LINEAR);
    return true;
  }

  function formatDesqueezeLabel(factor) {
    if (factor === 1.33) return "1.33x";
    return `${factor.toFixed(1)}x`;
  }

  function getMaxCanvasDim() {
    if (state.gl) {
      const maxTex = state.gl.getParameter(state.gl.MAX_TEXTURE_SIZE) || 4096;
      const maxRb = state.gl.getParameter(state.gl.MAX_RENDERBUFFER_SIZE) || maxTex;
      const maxVp = state.gl.getParameter(state.gl.MAX_VIEWPORT_DIMS);
      const vpLimit = maxVp ? Math.min(maxVp[0] || maxTex, maxVp[1] || maxTex) : maxTex;
      return Math.min(maxTex, maxRb, vpLimit, 8192);
    }
    return 8192;
  }

  function syncStateFromControls() {
    const parsedDesqueeze = parseFloat(el.desqueezeSelect.value);
    state.desqueezeFactor = Number.isFinite(parsedDesqueeze) && parsedDesqueeze > 0 ? parsedDesqueeze : 1.0;
    state.exaggerateOn = Boolean(el.exaggerateToggle.checked);
    const parsedExag = parseFloat(el.exaggerateRange.value);
    state.exaggerateFactor = Number.isFinite(parsedExag) && parsedExag >= 1.0 ? parsedExag : 1.0;
    updateExaggerateUI();
    updateDesqueezeUI();
  }

  function computeTargetSize(origW, origH, factor) {
    const rawW = Math.max(1, Math.round(origW * factor));
    const rawH = Math.max(1, origH);
    const maxDim = getMaxCanvasDim();
    if (rawW <= maxDim && rawH <= maxDim) {
      return { width: rawW, height: rawH, rawW, rawH, capped: false };
    }
    const scale = Math.min(maxDim / rawW, maxDim / rawH);
    return {
      width: Math.max(1, Math.round(rawW * scale)),
      height: Math.max(1, Math.round(rawH * scale)),
      rawW,
      rawH,
      capped: true,
    };
  }

  function applyCanvasGeometry() {
    if (!state.origWidth || !state.origHeight) return;
    const sz = computeTargetSize(state.origWidth, state.origHeight, state.desqueezeFactor);
    state.imageWidth = sz.width;
    state.imageHeight = sz.height;
    state.sizeCapped = sz.capped;

    el.canvas.width = sz.width;
    el.canvas.height = sz.height;
    if (state.gl) {
      state.gl.viewport(0, 0, sz.width, sz.height);
    }
    if (sz.capped) {
      showError(
        `Desqueezed size (${sz.rawW}×${sz.rawH}) exceeded browser canvas limit; capped to ${sz.width}×${sz.height} while preserving aspect ratio.`
      );
    } else {
      showError("");
    }
    fitCanvasToStage();
  }

  function uploadImageToGL(img) {
    state.currentImage = img;
    let w = img.naturalWidth || img.width;
    let h = img.naturalHeight || img.height;

    if (state.gl) {
      const maxTex = state.gl.getParameter(state.gl.MAX_TEXTURE_SIZE) || 4096;
      const maxDim = Math.min(maxTex, 4096);
      if (w > maxDim || h > maxDim) {
        const scale = maxDim / Math.max(w, h);
        const off = document.createElement("canvas");
        off.width = Math.round(w * scale);
        off.height = Math.round(h * scale);
        off.getContext("2d").drawImage(img, 0, 0, off.width, off.height);
        w = off.width;
        h = off.height;
        img = off;
        state.currentImage = off;
      }
      const gl = state.gl;
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, state.imageTex);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
    }

    state.origWidth = w;
    state.origHeight = h;
    applyCanvasGeometry();
    render();
  }

  function fitCanvasToStage() {
    const w = state.imageWidth;
    const h = state.imageHeight;
    if (!w || !h) return;
    const stage = el.dropZone;
    const cs = window.getComputedStyle(stage);
    const padX = (parseFloat(cs.paddingLeft) || 0) + (parseFloat(cs.paddingRight) || 0) + 4;
    const padY = (parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0) + 4;
    const availW = Math.max(120, stage.clientWidth - padX);
    const availH = Math.max(120, stage.clientHeight - padY);
    // Keep exact aspect ratio, fit within available canvas stage, never upscale past 2x, never crop.
    const scale = Math.min(availW / w, availH / h, 2.0);
    el.canvas.style.width = `${Math.max(1, Math.round(w * scale))}px`;
    el.canvas.style.height = `${Math.max(1, Math.round(h * scale))}px`;
  }

  function uploadLutToGL(lutImg) {
    state.currentLutImage = lutImg;
    if (state.gl) {
      const gl = state.gl;
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, state.lutTex);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, lutImg);
    }
    render();
  }

  function renderFallback2D() {
    if (!state.currentImage) return;
    const ctx = el.canvas.getContext("2d", { willReadFrequently: true });
    const w = el.canvas.width;
    const h = el.canvas.height;
    ctx.drawImage(state.currentImage, 0, 0, w, h);
    if (state.holdOriginal || !state.currentLutImage || state.split >= 1) return;

    const lutCanvas = document.createElement("canvas");
    lutCanvas.width = state.currentLutImage.width;
    lutCanvas.height = state.currentLutImage.height;
    const lctx = lutCanvas.getContext("2d", { willReadFrequently: true });
    lctx.drawImage(state.currentLutImage, 0, 0);
    const lutData = lctx.getImageData(0, 0, lutCanvas.width, lutCanvas.height).data;

    const splitX = Math.floor(w * state.split);
    const imgData = ctx.getImageData(splitX, 0, w - splitX, h);
    const d = imgData.data;
    const n = LUT_SIZE;
    const maxI = n - 1;
    const stride = n * n;

    function sampleLut(r, g, b, c) {
      const idx = (g * stride + b * n + r) * 4 + c;
      return lutData[idx];
    }

    const k = state.exaggerateOn ? state.exaggerateFactor : 1.0;
    for (let i = 0; i < d.length; i += 4) {
      const r = (d[i] / 255) * maxI;
      const g = (d[i + 1] / 255) * maxI;
      const b = (d[i + 2] / 255) * maxI;
      const r0 = Math.floor(r), g0 = Math.floor(g), b0 = Math.floor(b);
      const r1 = Math.min(maxI, r0 + 1), g1 = Math.min(maxI, g0 + 1), b1 = Math.min(maxI, b0 + 1);
      const fr = r - r0, fg = g - g0, fb = b - b0;
      for (let c = 0; c < 3; c++) {
        const c00 = sampleLut(r0, g0, b0, c) * (1 - fr) + sampleLut(r1, g0, b0, c) * fr;
        const c01 = sampleLut(r0, g1, b0, c) * (1 - fr) + sampleLut(r1, g1, b0, c) * fr;
        const c10 = sampleLut(r0, g0, b1, c) * (1 - fr) + sampleLut(r1, g0, b1, c) * fr;
        const c11 = sampleLut(r0, g1, b1, c) * (1 - fr) + sampleLut(r1, g1, b1, c) * fr;
        const c0 = c00 * (1 - fg) + c01 * fg;
        const c1 = c10 * (1 - fg) + c11 * fg;
        const graded = c0 * (1 - fb) + c1 * fb;
        if (k === 1.0) {
          d[i + c] = Math.round(graded);
        } else {
          const orig = d[i + c];
          d[i + c] = Math.max(0, Math.min(255, Math.round(orig + k * (graded - orig))));
        }
      }
    }
    ctx.putImageData(imgData, splitX, 0);
  }

  function render() {
    if (!state.currentImage || !state.currentLutImage) return;

    if (state.useFallback2D) {
      renderFallback2D();
    } else if (state.gl) {
      const gl = state.gl;
      const k = state.exaggerateOn ? state.exaggerateFactor : 1.0;
      gl.useProgram(state.program);
      gl.uniform1i(state.loc.u_image, 0);
      gl.uniform1i(state.loc.u_lut, 1);
      gl.uniform1f(state.loc.u_split, state.split);
      gl.uniform1f(state.loc.u_lutSize, LUT_SIZE);
      gl.uniform1f(state.loc.u_showOrig, state.holdOriginal ? 1.0 : 0.0);
      gl.uniform1f(state.loc.u_exaggerate, k);
      gl.drawArrays(gl.TRIANGLES, 0, 6);
    }

    updateSplitUI();
    updateExaggerateUI();
    updateDesqueezeUI();
    const engine = state.useFallback2D ? "Canvas 2D" : "WebGL 33³ Trilinear";
    const idTag = state.activeProfile ? `#${state.activeProfile.id}` : "";
    const dsqTag = state.desqueezeFactor !== 1.0 ? ` (${formatDesqueezeLabel(state.desqueezeFactor)})` : "";
    el.renderStatus.textContent = `${engine} · ${state.imageWidth}×${state.imageHeight}${dsqTag} · ${idTag}`;
  }

  function updateSplitUI() {
    const pct = Math.round(state.split * 100);
    el.splitRange.value = String(pct);
    el.splitPct.textContent = `${pct}%`;
    el.splitLine.style.left = `${state.split * 100}%`;
    el.splitLine.style.opacity = state.holdOriginal ? "0" : "1";
    el.pillBefore.style.opacity = state.holdOriginal || state.split > 0.08 ? "1" : "0";
    el.pillAfter.style.opacity = !state.holdOriginal && state.split < 0.92 ? "1" : "0";
  }

  function updateExaggerateUI() {
    const label = `${state.exaggerateFactor.toFixed(1)}x`;
    el.exaggerateControls.hidden = !state.exaggerateOn;
    el.exaggerateVal.textContent = label;
    el.exaggerateBadge.textContent = `Exaggerated ${label}: preview only, not the profile's true output`;
    if (state.activeProfile) {
      el.pillAfter.textContent = state.exaggerateOn
        ? `After · ${state.activeProfile.name} (${label} preview)`
        : `After · ${state.activeProfile.name}`;
    }
  }

  function updateDesqueezeUI() {
    const active = state.desqueezeFactor !== 1.0;
    el.desqueezeBadge.hidden = !active;
    if (active) {
      el.desqueezeBadge.textContent = `Desqueezed ${formatDesqueezeLabel(state.desqueezeFactor)} (preview geometry)`;
    }
  }

  function setSplit(val) {
    state.split = Math.max(0, Math.min(1, val));
    render();
  }

  // -------------------------------------------------------------------------
  // Image & LUT loading (100% local / same-origin static assets)
  // -------------------------------------------------------------------------

  function loadImageUrl(url) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error("Failed to load image: " + url));
      img.src = url;
    });
  }

  async function loadSamplePhoto() {
    showError("");
    try {
      const url = (state.catalog && state.catalog.default_sample) || "sample.jpg";
      const img = await loadImageUrl(url);
      state.imageLabel = "Default Sample (CC0)";
      el.pillBefore.textContent = "Before · Original";
      uploadImageToGL(img);
    } catch (err) {
      showError(err.message);
    }
  }

  function loadLocalFile(file) {
    if (!file || !file.type.startsWith("image/")) {
      showError("Please choose an image file (JPEG, PNG, WebP, etc.).");
      return;
    }
    showError("");
    const objUrl = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(objUrl);
      state.imageLabel = file.name;
      el.pillBefore.textContent = `Before · ${file.name}`;
      uploadImageToGL(img);
    };
    img.onerror = () => {
      URL.revokeObjectURL(objUrl);
      showError("Could not decode that image in this browser.");
    };
    img.src = objUrl;
  }

  async function selectProfile(profile) {
    state.activeProfile = profile;
    updateExaggerateUI();
    if (el.mobileActiveLabel) {
      el.mobileActiveLabel.textContent = `#${profile.id} · ${profile.name}`;
    }
    highlightActiveButton(profile.slug);
    renderMonograph(profile);

    try {
      showError("");
      let lutImg = state.lutCache.get(profile.slug);
      if (!lutImg) {
        lutImg = await loadImageUrl(profile.lut_png);
        state.lutCache.set(profile.slug, lutImg);
      }
      // Guard against rapid switching
      if (state.activeProfile && state.activeProfile.slug === profile.slug) {
        uploadLutToGL(lutImg);
      }
    } catch (err) {
      showError("Failed to load LUT strip: " + err.message);
    }
  }

  // -------------------------------------------------------------------------
  // Safe inline Markdown -> DOM helper (no unsafe HTML injection)
  // -------------------------------------------------------------------------

  function appendFormattedText(parent, text) {
    // Tokenize URLs, **bold**, *italic*, and `code` cleanly
    const pattern = /(https?:\/\/[^\s)]+)|(\*\*[^*]+\*\*)|(\*[^*]+\*)|(`[^`]+`)/g;
    let lastIndex = 0;
    let match;
    while ((match = pattern.exec(text)) !== null) {
      if (match.index > lastIndex) {
        parent.appendChild(document.createTextNode(text.slice(lastIndex, match.index)));
      }
      const token = match[0];
      if (match[1]) {
        const a = document.createElement("a");
        a.href = token;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        a.textContent = token;
        parent.appendChild(a);
      } else if (match[2]) {
        const strong = document.createElement("strong");
        strong.textContent = token.slice(2, -2);
        parent.appendChild(strong);
      } else if (match[3]) {
        const em = document.createElement("em");
        em.textContent = token.slice(1, -1);
        parent.appendChild(em);
      } else if (match[4]) {
        const code = document.createElement("code");
        code.textContent = token.slice(1, -1);
        parent.appendChild(code);
      }
      lastIndex = pattern.lastIndex;
    }
    if (lastIndex < text.length) {
      parent.appendChild(document.createTextNode(text.slice(lastIndex)));
    }
  }

  function createStrengthTag(profile) {
    if (!profile.strength_label) return null;
    const tag = document.createElement("span");
    tag.className = `strength-tag strength-${profile.strength_label}`;
    tag.textContent = profile.strength_label;
    if (typeof profile.strength === "number") {
      tag.title = `Mean RGB delta on sample: ${profile.strength.toFixed(1)} / 255`;
    }
    return tag;
  }

  function renderMonograph(profile) {
    const container = el.monographContent;
    container.textContent = "";

    const kicker = document.createElement("div");
    kicker.className = "monograph-kicker";
    const kickerText = document.createElement("span");
    kickerText.textContent = `#${profile.id} · ${profile.partShort} · ${profile.mode}`;
    kicker.appendChild(kickerText);
    const sTag = createStrengthTag(profile);
    if (sTag) kicker.appendChild(sTag);
    container.appendChild(kicker);

    const title = document.createElement("h2");
    title.className = "monograph-title";
    title.textContent = profile.name;
    container.appendChild(title);

    const sub = document.createElement("p");
    sub.className = "monograph-sub";
    appendFormattedText(sub, profile.attribution);
    container.appendChild(sub);

    if (profile.companion_note) {
      const callout = document.createElement("div");
      callout.className = "companion-callout";
      callout.textContent = profile.companion_note;
      container.appendChild(callout);
    }

    const highlightLabels = new Set(["Rule Broken", "Lighting & Exposure", "Optical Translation Caveat", "Failure Mode"]);
    const fields = (profile.monograph && profile.monograph.fields) || [];
    for (const f of fields) {
      if (f.label === "Profile Name") continue;
      const block = document.createElement("div");
      block.className = "mono-field" + (highlightLabels.has(f.label) ? " highlight-field" : "");

      const lbl = document.createElement("span");
      lbl.className = "mono-field-label";
      lbl.textContent = f.label;
      block.appendChild(lbl);

      const body = document.createElement("p");
      body.className = "mono-field-body";
      appendFormattedText(body, f.text);
      block.appendChild(body);
      container.appendChild(block);
    }

    // Sources & Note
    const sources = (profile.monograph && profile.monograph.sources) || [];
    const note = profile.monograph && profile.monograph.note;
    if (sources.length || note) {
      const details = document.createElement("details");
      details.className = "mono-sources";

      const summary = document.createElement("summary");
      summary.textContent = `Sources & Notes (${sources.length})`;
      details.appendChild(summary);

      if (sources.length) {
        const ul = document.createElement("ul");
        for (const s of sources) {
          const li = document.createElement("li");
          appendFormattedText(li, s);
          ul.appendChild(li);
        }
        details.appendChild(ul);
      }

      if (note) {
        const noteBox = document.createElement("div");
        noteBox.className = "mono-note";
        const strong = document.createElement("strong");
        strong.textContent = "Note: ";
        noteBox.appendChild(strong);
        appendFormattedText(noteBox, note);
        details.appendChild(noteBox);
      }

      const link = document.createElement("a");
      link.className = "mono-footer-link";
      link.href = REPO_URL + profile.monograph_path;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = `View ${profile.monograph_path} on GitHub ↗`;
      details.appendChild(link);

      container.appendChild(details);
    }
  }

  // -------------------------------------------------------------------------
  // Sidebar profile list rendering & filtering
  // -------------------------------------------------------------------------

  function matchesFilter(profile) {
    const modeLower = profile.mode.toLowerCase();
    if (state.activeFilter === "mono" && !modeLower.includes("mono")) return false;
    if (state.activeFilter === "color" && modeLower.includes("mono")) return false;
    if (state.searchQuery) {
      const q = state.searchQuery.toLowerCase();
      const hay = `${profile.id} ${profile.name} ${profile.attribution} ${profile.mode}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  }

  function renderProfileList() {
    const list = el.profileList;
    list.textContent = "";
    if (!state.catalog) return;

    let visibleCount = 0;
    for (const part of state.catalog.parts) {
      const matching = part.profiles.filter(matchesFilter);
      if (!matching.length) continue;

      const group = document.createElement("div");
      group.className = "part-group";

      const hdr = document.createElement("div");
      hdr.className = "part-header";
      hdr.textContent = `${part.title} (${matching.length})`;
      group.appendChild(hdr);

      for (const p of matching) {
        visibleCount++;
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "profile-item" + (state.activeProfile && state.activeProfile.slug === p.slug ? " active" : "");
        btn.dataset.slug = p.slug;

        const idSpan = document.createElement("span");
        idSpan.className = "profile-id";
        idSpan.textContent = p.id;

        const mainSpan = document.createElement("span");
        mainSpan.className = "profile-item-main";

        const nameSpan = document.createElement("span");
        nameSpan.className = "profile-item-name";
        nameSpan.textContent = p.name;

        const metaSpan = document.createElement("span");
        metaSpan.className = "profile-item-meta";

        const modeSpan = document.createElement("span");
        modeSpan.className = "profile-item-mode";
        modeSpan.textContent = p.mode;
        metaSpan.appendChild(modeSpan);

        const sTag = createStrengthTag(p);
        if (sTag) metaSpan.appendChild(sTag);

        mainSpan.appendChild(nameSpan);
        mainSpan.appendChild(metaSpan);
        btn.appendChild(idSpan);
        btn.appendChild(mainSpan);

        btn.addEventListener("click", () => selectProfile(p));
        group.appendChild(btn);
      }
      list.appendChild(group);
    }

    if (visibleCount === 0) {
      const empty = document.createElement("p");
      empty.className = "muted";
      empty.style.padding = "14px";
      empty.textContent = "No profiles match your filter.";
      list.appendChild(empty);
    }
  }

  function highlightActiveButton(slug) {
    const buttons = el.profileList.querySelectorAll(".profile-item");
    for (const b of buttons) {
      const isActive = b.dataset.slug === slug;
      b.classList.toggle("active", isActive);
      if (isActive) {
        b.setAttribute("aria-current", "true");
      } else {
        b.removeAttribute("aria-current");
      }
    }
  }

  // -------------------------------------------------------------------------
  // Interactions (split drag, keyboard, drag-and-drop, local PNG export)
  // -------------------------------------------------------------------------

  function setMobilePanel(panel) {
    const showProfiles = panel === "profiles";
    const showMonograph = panel === "monograph";
    el.sidebarPanel.classList.toggle("mobile-open", showProfiles);
    el.monographPanel.classList.toggle("mobile-open", showMonograph);
    el.btnMobileProfiles.setAttribute("aria-expanded", String(showProfiles));
    el.btnMobileMonograph.setAttribute("aria-expanded", String(showMonograph));
  }

  function bindInteractions() {
    el.btnMobileProfiles.addEventListener("click", () => {
      const next = el.sidebarPanel.classList.contains("mobile-open") ? null : "profiles";
      setMobilePanel(next);
    });
    el.btnMobileMonograph.addEventListener("click", () => {
      const next = el.monographPanel.classList.contains("mobile-open") ? null : "monograph";
      setMobilePanel(next);
    });

    if (typeof ResizeObserver === "function") {
      const ro = new ResizeObserver(() => fitCanvasToStage());
      ro.observe(el.dropZone);
    }
    window.addEventListener("resize", fitCanvasToStage);

    el.photoInput.addEventListener("change", (e) => {
      if (e.target.files && e.target.files[0]) {
        loadLocalFile(e.target.files[0]);
      }
      e.target.value = "";
    });

    el.btnResetSample.addEventListener("click", loadSamplePhoto);

    el.btnDownload.addEventListener("click", () => {
      if (!state.currentImage || !state.currentLutImage) return;
      // Render 100% graded frame momentarily at current desqueezed size to export clean PNG locally
      const prevSplit = state.split;
      const prevHold = state.holdOriginal;
      state.split = 0;
      state.holdOriginal = false;
      render();
      try {
        const a = document.createElement("a");
        const slug = state.activeProfile ? state.activeProfile.slug : "graded";
        const dsqSuffix =
          state.desqueezeFactor !== 1.0 ? `-desqueezed-${formatDesqueezeLabel(state.desqueezeFactor)}` : "";
        const exagSuffix = state.exaggerateOn ? `-exaggerated-${state.exaggerateFactor.toFixed(1)}x` : "";
        a.download = `${slug}${dsqSuffix}${exagSuffix}.png`;
        a.href = el.canvas.toDataURL("image/png");
        a.click();
      } finally {
        state.split = prevSplit;
        state.holdOriginal = prevHold;
        render();
      }
    });

    el.desqueezeSelect.addEventListener("change", () => {
      syncStateFromControls();
      applyCanvasGeometry();
      render();
    });

    window.addEventListener("pageshow", (e) => {
      const prevDsq = state.desqueezeFactor;
      const prevExagOn = state.exaggerateOn;
      const prevExagVal = state.exaggerateFactor;
      syncStateFromControls();
      if (
        e.persisted ||
        state.desqueezeFactor !== prevDsq ||
        state.exaggerateOn !== prevExagOn ||
        state.exaggerateFactor !== prevExagVal
      ) {
        applyCanvasGeometry();
        render();
      }
    });

    el.exaggerateToggle.addEventListener("change", () => {
      state.exaggerateOn = el.exaggerateToggle.checked;
      updateExaggerateUI();
      fitCanvasToStage();
      render();
    });

    el.exaggerateRange.addEventListener("input", () => {
      state.exaggerateFactor = parseFloat(el.exaggerateRange.value);
      updateExaggerateUI();
      render();
    });

    el.splitRange.addEventListener("input", () => {
      setSplit(parseFloat(el.splitRange.value) / 100);
    });

    el.btnSplit50.addEventListener("click", () => setSplit(0.5));
    el.btnSplitAfter.addEventListener("click", () => setSplit(0.0));

    const startHold = () => {
      state.holdOriginal = true;
      render();
    };
    const endHold = () => {
      if (!state.holdOriginal) return;
      state.holdOriginal = false;
      render();
    };
    el.btnHoldBefore.addEventListener("pointerdown", startHold);
    window.addEventListener("pointerup", endHold);
    window.addEventListener("pointercancel", endHold);
    el.btnHoldBefore.addEventListener("keydown", (e) => {
      if (e.key === " " || e.key === "Enter") startHold();
    });
    el.btnHoldBefore.addEventListener("keyup", endHold);

    // Direct canvas dragging for Before/After split
    let dragging = false;
    function updateFromClientX(clientX) {
      const rect = el.canvas.getBoundingClientRect();
      if (rect.width <= 0) return;
      setSplit((clientX - rect.left) / rect.width);
    }
    el.canvasFrame.addEventListener("pointerdown", (e) => {
      dragging = true;
      el.canvasFrame.setPointerCapture(e.pointerId);
      updateFromClientX(e.clientX);
    });
    el.canvasFrame.addEventListener("pointermove", (e) => {
      if (dragging) updateFromClientX(e.clientX);
    });
    el.canvasFrame.addEventListener("pointerup", () => {
      dragging = false;
    });
    el.canvasFrame.addEventListener("pointercancel", () => {
      dragging = false;
    });

    // Search & mode filter chips
    el.search.addEventListener("input", () => {
      state.searchQuery = el.search.value.trim();
      renderProfileList();
    });
    for (const chip of el.modeButtons) {
      chip.addEventListener("click", () => {
        state.activeFilter = chip.dataset.filter;
        for (const c of el.modeButtons) c.classList.toggle("active", c === chip);
        renderProfileList();
      });
    }

    // Drag & drop local photo onto stage
    let dragCounter = 0;
    el.dropZone.addEventListener("dragenter", (e) => {
      e.preventDefault();
      dragCounter++;
      el.dropOverlay.hidden = false;
    });
    el.dropZone.addEventListener("dragover", (e) => {
      e.preventDefault();
    });
    el.dropZone.addEventListener("dragleave", () => {
      dragCounter = Math.max(0, dragCounter - 1);
      if (dragCounter === 0) el.dropOverlay.hidden = true;
    });
    el.dropZone.addEventListener("drop", (e) => {
      e.preventDefault();
      dragCounter = 0;
      el.dropOverlay.hidden = true;
      if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]) {
        loadLocalFile(e.dataTransfer.files[0]);
      }
    });

    // Keyboard stepping through profiles ([ / ])
    window.addEventListener("keydown", (e) => {
      if (document.activeElement === el.search) return;
      if (e.key === "[" || e.key === "]") {
        const visible = state.flatProfiles.filter(matchesFilter);
        if (!visible.length) return;
        const idx = visible.findIndex((p) => state.activeProfile && p.slug === state.activeProfile.slug);
        const nextIdx =
          e.key === "]"
            ? (idx + 1) % visible.length
            : (idx - 1 + visible.length) % visible.length;
        selectProfile(visible[nextIdx]);
      }
    });
  }

  // -------------------------------------------------------------------------
  // Bootstrap
  // -------------------------------------------------------------------------

  async function init() {
    try {
      initWebGL();
      bindInteractions();
      syncStateFromControls();

      const resp = await fetch("profiles.json");
      if (!resp.ok) throw new Error(`Failed to load profiles.json (HTTP ${resp.status})`);
      const catalog = await resp.json();
      state.catalog = catalog;

      el.catalogMeta.textContent = `${catalog.profile_count} Profiles · v${catalog.version}`;

      const flat = [];
      for (const part of catalog.parts) {
        const shortPart = part.title.split("—")[0].trim();
        for (const p of part.profiles) {
          p.partShort = shortPart;
          flat.push(p);
        }
      }
      state.flatProfiles = flat;
      renderProfileList();

      // Default to Ansel Adams (31) or first profile for immediate dramatic before/after demonstration
      const initial = flat.find((p) => p.id === "31") || flat[0];
      await Promise.all([loadSamplePhoto(), selectProfile(initial)]);
      const activeBtn = el.profileList.querySelector(".profile-item.active");
      if (activeBtn) activeBtn.scrollIntoView({ block: "center" });
    } catch (err) {
      showError(err.message);
      el.renderStatus.textContent = "Initialization error";
    }
  }

  init();
})();
