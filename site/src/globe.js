// Interactive globe. Positions come from a display-only orbit fit (see build_data.py), sampled
// from SGP4 on the public GP over the screening window. Not for any operational use.
import { AdditiveBlending, BackSide, BufferAttribute, BufferGeometry, CanvasTexture, Clock, Color, DynamicDrawUsage, Line, LineBasicMaterial, LinearFilter, MathUtils, Matrix4, Mesh, NoColorSpace, PerspectiveCamera, Points, Quaternion, Scene, ShaderMaterial, Sphere, SphereGeometry, Vector3, WebGLRenderer } from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';

// Greenwich mean sidereal time (IAU-82), radians
export function gstime(date) {
  const jdut1 = date.getTime() / 86400000 + 2440587.5, t = (jdut1 - 2451545.0) / 36525.0;
  let g = -6.2e-6 * t * t * t + 0.093104 * t * t + (876600.0 * 3600 + 8640184.812866) * t + 67310.54841;
  g = ((g * Math.PI / 180) / 240.0) % (2 * Math.PI);
  return g < 0 ? g + 2 * Math.PI : g;
}
import { feature } from 'topojson-client';
import { geoEquirectangular, geoPath, geoGraticule10 } from 'd3-geo';
import land110 from 'world-atlas/land-110m.json';

const RE = 6371.0;
export const CLASS_COLORS = ['#5fe0c1', '#f2c94c', '#a4acd0', '#ff8a4c', '#ff5470', '#5a647d']; // T W S D U none

function eciToThree(x, y, z, out, o) { out[o] = x / RE; out[o + 1] = z / RE; out[o + 2] = -y / RE; }

export function sunDirEci(date) {
  const jd = date.getTime() / 86400000 + 2440587.5, n = jd - 2451545.0, r = Math.PI / 180;
  const L = 280.46 + 0.9856474 * n, g = (357.528 + 0.9856003 * n) * r;
  const lam = (L + 1.915 * Math.sin(g) + 0.02 * Math.sin(2 * g)) * r, eps = (23.439 - 4e-7 * n) * r;
  return [Math.cos(lam), Math.cos(eps) * Math.sin(lam), Math.sin(eps) * Math.sin(lam)];
}

function landTexture() {
  const W = 4096, H = 2048, c = document.createElement('canvas');
  c.width = W; c.height = H;
  const ctx = c.getContext('2d');
  ctx.fillStyle = '#000'; ctx.fillRect(0, 0, W, H);
  const proj = geoEquirectangular().scale(W / (2 * Math.PI)).translate([W / 2, H / 2]);
  const path = geoPath(proj, ctx);
  ctx.beginPath(); path(feature(land110, land110.objects.land)); ctx.fillStyle = '#fff'; ctx.fill();
  const t = new CanvasTexture(c);
  t.colorSpace = NoColorSpace; t.minFilter = LinearFilter; t.generateMipmaps = false;
  return t;
}

const earthVS = /* glsl */`
varying vec3 vObj; varying vec3 vN; varying vec3 vView;
void main(){
  vObj = normalize(position);
  vN = normalize(mat3(modelMatrix) * normal);
  vec4 wp = modelMatrix * vec4(position,1.0);
  vView = normalize(cameraPosition - wp.xyz);
  gl_Position = projectionMatrix * viewMatrix * wp;
}`;
const earthFS = /* glsl */`
uniform sampler2D uLand; uniform vec3 uSun; uniform float uStep;
varying vec3 vObj; varying vec3 vN; varying vec3 vView;
const float PI = 3.141592653589793;
void main(){
  float lat = asin(clamp(vObj.y,-1.,1.));
  float lon = atan(-vObj.z, vObj.x);
  float latD = degrees(lat), lonD = degrees(lon) + 180.0;
  float row = floor((latD + 90.0) / uStep);
  float latC = -90.0 + (row + 0.5) * uStep;
  float cl = cos(radians(latC));
  float nLon = max(1.0, floor(360.0 * cl / uStep));
  float col = floor(lonD / 360.0 * nLon);
  float lonC = (col + 0.5) / nLon * 360.0;
  vec2 d = vec2((lonD - lonC) * cl, latD - latC) / uStep;
  float r = length(d);
  float aa = fwidth(r) * 1.2;
  float mask = texture2D(uLand, vec2(lonC / 360.0, (latC + 90.0) / 180.0)).r;
  float dotA = (1.0 - smoothstep(0.30 - aa, 0.30 + aa, r)) * step(0.5, mask);
  // graticule every 30 degrees
  float gLat = abs(fract(latD / 30.0 + 0.5) - 0.5) * 30.0;
  float gLon = abs(fract((lonD) / 30.0 + 0.5) - 0.5) * 30.0 * cos(lat);
  float gw = fwidth(latD) * 0.9;
  float grat = (1.0 - smoothstep(0.0, gw, gLat)) + (1.0 - smoothstep(0.0, gw, gLon));
  grat = clamp(grat, 0.0, 1.0) * 0.10;
  float sunL = dot(vN, uSun);
  float day = smoothstep(-0.12, 0.25, sunL);
  float fres = pow(1.0 - max(dot(vN, vView), 0.0), 2.6);
  vec3 ocean = mix(vec3(0.016,0.034,0.066), vec3(0.030,0.075,0.13), day);
  ocean += vec3(0.10,0.25,0.45) * fres * (0.25 + 0.75 * day);
  // sun glint
  vec3 h = normalize(uSun + vView);
  ocean += vec3(1.0,0.86,0.62) * pow(max(dot(vN,h),0.0), 60.0) * 0.18 * day * (1.0 - mask);
  vec3 landDay = vec3(0.95,0.88,0.74), landNight = vec3(0.30,0.42,0.64);
  vec3 dotC = mix(landNight * 0.85, landDay, day);
  vec3 col3 = ocean + dotC * dotA * (0.55 + 0.45 * day) + vec3(0.55,0.7,0.9) * grat;
  // terminator line warmth
  col3 += vec3(1.0,0.55,0.2) * 0.06 * (1.0 - abs(sunL * 6.0)) * step(abs(sunL), 0.16);
  gl_FragColor = vec4(col3, 1.0);
}`;
const atmoVS = /* glsl */`
varying vec3 vN; varying vec3 vView; varying vec3 vW;
void main(){ vN = normalize(mat3(modelMatrix)*normal); vec4 wp = modelMatrix*vec4(position,1.0); vW = wp.xyz;
 vView = normalize(cameraPosition - wp.xyz); gl_Position = projectionMatrix*viewMatrix*wp; }`;
const atmoFS = /* glsl */`
uniform vec3 uSun; varying vec3 vN; varying vec3 vView; varying vec3 vW;
void main(){
  float f = 1.0 - abs(dot(vN, vView));
  float i = pow(f, 5.0) * 1.35;
  float day = smoothstep(-0.35, 0.5, dot(normalize(vW), uSun));
  vec3 c = mix(vec3(0.20,0.36,0.85), vec3(0.42,0.74,1.0), day);
  gl_FragColor = vec4(c * i * (0.35 + 0.85*day), i);
}`;

const satVS = /* glsl */`
attribute vec3 aP; attribute vec3 aV; attribute float aT0; attribute float aCls; attribute float aSel;
uniform float uT; uniform vec3 uSun; uniform float uPx; uniform float uMask[7]; uniform vec3 uCol[6]; uniform float uTime;
varying vec3 vC; varying float vA; varying float vSel;
void main(){
  vec3 p = aP + aV * (uT - aT0);
  vec4 mv = modelViewMatrix * vec4(p, 1.0);
  gl_Position = projectionMatrix * mv;
  int ci = int(aCls + 1.5); // -1..4 -> 0..5 ; hidden(-2) -> -? handled
  float vis = aCls < -1.5 ? 0.0 : uMask[ci];
  int k = aCls < -0.5 ? 5 : int(aCls + 0.5);
  vC = uCol[k];
  float s = dot(p, uSun);
  float shadow = (s < 0.0 && length(p - s * uSun) < 1.0) ? 1.0 : 0.0;
  float base = aCls < -0.5 ? 3.0 : (aCls > 3.5 ? 6.4 : (aCls > 2.5 ? 5.4 : 4.4));
  float pulse = aCls > 3.5 ? 0.25 * sin(uTime * 3.0 + aT0 * 7.0) : 0.0;
  vSel = aSel;
  float sz = (base + pulse) * (1.0 + aSel * 1.6);
  gl_PointSize = sz * uPx * clamp(3.6 / -mv.z, 0.8, 2.2);
  vA = vis * mix(1.0, 0.38, shadow) * (aCls < -0.5 ? 0.55 : 1.0);
  if (vis < 0.01) gl_PointSize = 0.0;
}`;
const satFS = /* glsl */`
varying vec3 vC; varying float vA; varying float vSel;
void main(){
  vec2 q = gl_PointCoord - 0.5; float d = length(q) * 2.0;
  if (d > 1.0) discard;
  float core = 1.0 - smoothstep(0.0, 0.34, d);
  float halo = pow(1.0 - d, 2.0) * 0.55;
  vec3 c = mix(vC, vec3(1.0), core * 0.55);
  gl_FragColor = vec4(c * (core + halo), (core + halo) * vA);
}`;

const starVS = /* glsl */`
attribute float aS; attribute vec3 aC; attribute float aPh; uniform float uTime; uniform float uPx; uniform float uTw;
varying vec3 vC; varying float vA;
void main(){ vec4 mv = modelViewMatrix*vec4(position,1.0); gl_Position = projectionMatrix*mv;
 float tw = 1.0 - uTw * 0.45 * (0.5 + 0.5*sin(uTime*(0.6+aPh) + aPh*40.0));
 gl_PointSize = aS*uPx; vC = aC; vA = tw; }`;
const starFS = /* glsl */`
varying vec3 vC; varying float vA;
void main(){ float d = length(gl_PointCoord-0.5)*2.0; if(d>1.0) discard; float a = pow(1.0-d, 2.2); gl_FragColor = vec4(vC*a*vA, a*vA); }`;

function mulberry(a) { return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }

export class Globe {
  constructor(canvas, X, opts) {
    this.canvas = canvas; this.X = X; this.N = X.norad.length; this.opts = opts;
    this.reduced = opts.reduced;
    this.warp = this.reduced ? 1 : 60;
    this.base = opts.startDate;               // Date at simT = 0
    this.simT = 0;                            // seconds since base
    this.mask = [1, 1, 1, 1, 1, 1, 1];
    this.listeners = {};
    this.sel = -1; this.sel2 = -1; this.hover = -1;
    this.interactive = opts.interactive !== false;
    this._init();
  }
  on(ev, fn) { (this.listeners[ev] ||= []).push(fn); }
  emit(ev, ...a) { (this.listeners[ev] || []).forEach(f => f(...a)); }
  date() { return new Date(this.base.getTime() + this.simT * 1000); }

  _init() {
    const r = new WebGLRenderer({ canvas: this.canvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
    this.renderer = r;
    this.px = Math.min(window.devicePixelRatio || 1, this.opts.coarse ? 1.75 : 2);
    r.setPixelRatio(this.px);
    r.setClearColor(0x000000, 0);
    const scene = this.scene = new Scene();
    const cam = this.camera = new PerspectiveCamera(32, 1, 0.01, 400);
    cam.position.set(0, 0.8, 4.6);
    const ctl = this.controls = new OrbitControls(cam, this.canvas);
    ctl.enableDamping = true; ctl.dampingFactor = 0.06; ctl.enablePan = false;
    ctl.minDistance = 1.35; ctl.maxDistance = 11; ctl.rotateSpeed = 0.45; ctl.zoomSpeed = 0.7;
    ctl.autoRotate = !this.reduced; ctl.autoRotateSpeed = 0.18;
    ctl.enableZoom = !this.opts.coarse;
    ctl.addEventListener('start', () => { ctl.autoRotate = false; this.canvas.classList.add('is-dragging'); this.flight = null; });
    ctl.addEventListener('end', () => this.canvas.classList.remove('is-dragging'));

    // stars
    const NS = 5200, rnd = mulberry(7), sp = new Float32Array(NS * 3), ss = new Float32Array(NS), sc = new Float32Array(NS * 3), ph = new Float32Array(NS);
    for (let i = 0; i < NS; i++) {
      // bias a faint band (galactic-ish plane) for texture
      let u = rnd() * 2 - 1, th = rnd() * Math.PI * 2;
      if (i % 3 === 0) u = (rnd() - 0.5) * 0.28;
      const s = Math.sqrt(1 - u * u), R = 120;
      const x = s * Math.cos(th), y = u, z = s * Math.sin(th);
      // tilt band
      const a = 1.05, yy = y * Math.cos(a) - z * Math.sin(a), zz = y * Math.sin(a) + z * Math.cos(a);
      sp.set([x * R, yy * R, zz * R], i * 3);
      const m = Math.pow(rnd(), 6);
      ss[i] = 0.6 + m * 3.2;
      const t = rnd();
      const col = t < 0.15 ? [1, 0.82, 0.62] : t < 0.3 ? [0.72, 0.82, 1] : [1, 0.97, 0.92];
      const b = 0.35 + 0.65 * Math.pow(rnd(), 1.5);
      sc.set(col.map(v => v * b), i * 3); ph[i] = rnd();
    }
    const sg = new BufferGeometry();
    sg.setAttribute('position', new BufferAttribute(sp, 3));
    sg.setAttribute('aS', new BufferAttribute(ss, 1));
    sg.setAttribute('aC', new BufferAttribute(sc, 3));
    sg.setAttribute('aPh', new BufferAttribute(ph, 1));
    this.starU = { uTime: { value: 0 }, uPx: { value: this.px }, uTw: { value: this.reduced ? 0 : 1 } };
    scene.add(new Points(sg, new ShaderMaterial({ vertexShader: starVS, fragmentShader: starFS, uniforms: this.starU, transparent: true, depthWrite: false, blending: AdditiveBlending })));

    // earth
    this.sun = new Vector3(1, 0, 0);
    this.earthU = { uLand: { value: landTexture() }, uSun: { value: this.sun }, uStep: { value: 0.72 } };
    const earth = this.earth = new Mesh(new SphereGeometry(1, 160, 120),
      new ShaderMaterial({ vertexShader: earthVS, fragmentShader: earthFS, uniforms: this.earthU }));
    scene.add(earth);
    this.atmoU = { uSun: { value: this.sun } };
    const atmo = new Mesh(new SphereGeometry(1.045, 96, 64),
      new ShaderMaterial({ vertexShader: atmoVS, fragmentShader: atmoFS, uniforms: this.atmoU, side: BackSide, transparent: true, depthWrite: false, blending: AdditiveBlending }));
    scene.add(atmo);

    // Tokyo pin (child of earth, ECEF)
    const tl = 35.68 * Math.PI / 180, tg = 139.77 * Math.PI / 180;
    this.tokyo = new Vector3(Math.cos(tl) * Math.cos(tg), Math.sin(tl), -Math.cos(tl) * Math.sin(tg)).multiplyScalar(1.001);

    // satellites
    const X = this.X, N = this.N;
    this.orb = this.opts.orbits; this.tRef = this.opts.tRef; this.ok = this.opts.ok; this.NP = this.opts.np;
    this.P = new Float32Array(N * 3); this.V = new Float32Array(N * 3); this.T0 = new Float32Array(N);
    this.cls = new Float32Array(N); this.selA = new Float32Array(N);
    for (let i = 0; i < N; i++) this.cls[i] = X.g[i];
    const g = this.satGeo = new BufferGeometry();
    g.setAttribute('position', new BufferAttribute(new Float32Array(N * 3), 3));
    this.aP = new BufferAttribute(this.P, 3); this.aV = new BufferAttribute(this.V, 3);
    this.aT0 = new BufferAttribute(this.T0, 1); this.aCls = new BufferAttribute(this.cls, 1); this.aSel = new BufferAttribute(this.selA, 1);
    [this.aP, this.aV, this.aT0, this.aSel].forEach(a => a.setUsage(DynamicDrawUsage));
    g.setAttribute('aP', this.aP); g.setAttribute('aV', this.aV); g.setAttribute('aT0', this.aT0); g.setAttribute('aCls', this.aCls); g.setAttribute('aSel', this.aSel);
    g.boundingSphere = new Sphere(new Vector3(), 20);
    this.satU = { uT: { value: 0 }, uSun: { value: this.sun }, uPx: { value: this.px }, uMask: { value: this.mask.slice() },
      uCol: { value: CLASS_COLORS.map(c => new Color(c)) }, uTime: { value: 0 } };
    const pts = new Points(g, new ShaderMaterial({ vertexShader: satVS, fragmentShader: satFS, uniforms: this.satU, transparent: true, depthWrite: false, blending: AdditiveBlending }));
    pts.frustumCulled = false; scene.add(pts);

    // orbit lines
    this.orbitA = this._mkLine(); this.orbitB = this._mkLine();

    this.chunk = 0; this.nChunks = this.opts.coarse ? 8 : 5;
    this.propagateAll();
    this._resize(); window.addEventListener('resize', () => this._resize());
    this._pointer();
    this.clock = new Clock();
    this.running = true;
    this.aimAt(this.tokyoEci(), this.homeDist || 4.6, 0.32, true);
    const loop = () => { requestAnimationFrame(loop); if (this.running) this._frame(); };
    loop();
  }

  _mkLine() {
    const geo = new BufferGeometry(); geo.setAttribute('position', new BufferAttribute(new Float32Array(3 * 361), 3));
    const mat = new LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.5, depthWrite: false, blending: AdditiveBlending });
    const l = new Line(geo, mat); l.visible = false; l.frustumCulled = false; this.scene.add(l); return l;
  }
  evalOrbit(i, ms, out, o = 0) {
    const p = this.orb, b = i * this.NP, t = (ms - this.tRef) / 3600e3;
    const inc = p[b], Om = p[b + 1] + p[b + 2] * t, n = p[b + 4];
    const u = p[b + 3] + n * t + p[b + 5] * t * t + p[b + 6] * Math.sin(n * t) + p[b + 7] * Math.cos(n * t);
    const r = p[b + 8] + p[b + 9] * Math.sin(n * t) + p[b + 10] * Math.cos(n * t);
    const cu = Math.cos(u), su = Math.sin(u), cO = Math.cos(Om), sO = Math.sin(Om), ci = Math.cos(inc);
    out[o] = r * (cu * cO - su * ci * sO); out[o + 1] = r * (cu * sO + su * ci * cO); out[o + 2] = r * su * Math.sin(inc);
    return out;
  }
  _orbit(line, i) {
    if (i < 0 || !this.ok[i]) { line.visible = false; return; }
    const arr = line.geometry.attributes.position.array, per = 2 * Math.PI / this.orb[i * this.NP + 4] * 3600, d0 = this.date().getTime(), q = [0, 0, 0];
    for (let k = 0; k <= 360; k++) {
      this.evalOrbit(i, d0 + (k / 360) * per * 1000, q);
      eciToThree(q[0], q[1], q[2], arr, k * 3);
    }
    line.geometry.attributes.position.needsUpdate = true;
    const g = this.X.g[i]; line.material.color.set(CLASS_COLORS[g < 0 ? 5 : g]); line.visible = true;
  }

  propOne(i, date, t) {
    if (!this.ok[i]) { this.cls[i] = -2; return; }
    const ms = date.getTime(), a = this._a || (this._a = [0, 0, 0]), b = this._b || (this._b = [0, 0, 0]);
    this.evalOrbit(i, ms, a); this.evalOrbit(i, ms + 1000, b);
    eciToThree(a[0], a[1], a[2], this.P, i * 3);
    eciToThree(b[0] - a[0], b[1] - a[1], b[2] - a[2], this.V, i * 3);
    this.T0[i] = t;
  }
  propagateAll() {
    const d = this.date(), t = this.simT;
    for (let i = 0; i < this.N; i++) this.propOne(i, d, t);
    [this.aP, this.aV, this.aT0, this.aCls].forEach(a => a.needsUpdate = true);
  }
  _propChunk() {
    const n = Math.ceil(this.N / this.nChunks), s = this.chunk * n, e = Math.min(this.N, s + n);
    const d = this.date(), t = this.simT;
    for (let i = s; i < e; i++) this.propOne(i, d, t);
    for (const a of [this.aP, this.aV, this.aT0]) { a.clearUpdateRanges?.(); a.needsUpdate = true; }
    this.chunk = (this.chunk + 1) % this.nChunks;
  }

  setWarp(w) { this.warp = w; }
  setTime(date) { this.simT = (date.getTime() - this.base.getTime()) / 1000; this.propagateAll(); this._refreshOrbits(); }
  setMask(i, on) { this.mask[i] = on ? 1 : 0; this.satU.uMask.value = this.mask.slice(); }
  pos(i, out = new Vector3()) {
    const dt = this.simT - this.T0[i], o = i * 3;
    return out.set(this.P[o] + this.V[o] * dt, this.P[o + 1] + this.V[o + 1] * dt, this.P[o + 2] + this.V[o + 2] * dt);
  }
  tokyoEci() { return this.tokyo.clone().applyAxisAngle(new Vector3(0, 1, 0), this.earth.rotation.y); }

  select(i, i2 = -1) {
    if (this.sel >= 0) this.selA[this.sel] = 0; if (this.sel2 >= 0) this.selA[this.sel2] = 0;
    this.sel = i; this.sel2 = i2;
    if (i >= 0) this.selA[i] = 1; if (i2 >= 0) this.selA[i2] = 0.8;
    this.aSel.needsUpdate = true; this._refreshOrbits();
  }
  _refreshOrbits() { this._orbit(this.orbitA, this.sel); this._orbit(this.orbitB, this.sel2); this._orbitAt = this.simT; }

  aimAt(dir, dist = 2.4, lift = 0.0, instant = false) {
    const d = dir.clone().normalize();
    if (lift) { d.y += lift; d.normalize(); }
    const to = d.multiplyScalar(dist);
    if (instant || this.reduced) { this.camera.position.copy(to); this.controls.update(); return; }
    this.flight = { from: this.camera.position.clone(), to, t: 0 };
    this.controls.autoRotate = false;
  }

  _resize() {
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight;
    if (!w || !h) return;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    const shift = this.opts.shiftFn ? this.opts.shiftFn(w, h) : 0;
    if (shift) this.camera.setViewOffset(w, h, -shift * w, 0, w, h); else this.camera.clearViewOffset();
    this.camera.updateProjectionMatrix();
    this.W = w; this.H = h;
    this.homeDist = w / h < 0.8 ? 6.3 : 4.6;
  }

  project(i, v = new Vector3()) {
    this.pos(i, v);
    const cp = this.camera.position;
    // occlusion by unit sphere
    const dx = v.x - cp.x, dy = v.y - cp.y, dz = v.z - cp.z;
    const a = dx * dx + dy * dy + dz * dz, b = 2 * (cp.x * dx + cp.y * dy + cp.z * dz), c = cp.lengthSq() - 1;
    const disc = b * b - 4 * a * c;
    let hidden = false;
    if (disc > 0) { const t1 = (-b - Math.sqrt(disc)) / (2 * a); if (t1 > 0 && t1 < 1) hidden = true; }
    v.project(this.camera);
    return { x: (v.x + 1) / 2 * this.W, y: (1 - v.y) / 2 * this.H, hidden, front: v.z < 1 };
  }

  pick(mx, my, radius) {
    let best = -1, bd = radius * radius;
    const v = new Vector3(), cp = this.camera.position, M = new Matrix4().multiplyMatrices(this.camera.projectionMatrix, this.camera.matrixWorldInverse);
    const e = M.elements, W = this.W, H = this.H, c0 = cp.lengthSq() - 1;
    for (let i = 0; i < this.N; i++) {
      const cl = this.cls[i]; if (cl < -1.5) continue;
      if (!this.mask[cl + 1]) continue;
      this.pos(i, v);
      const w = e[3] * v.x + e[7] * v.y + e[11] * v.z + e[15]; if (w <= 0) continue;
      const sx = ((e[0] * v.x + e[4] * v.y + e[8] * v.z + e[12]) / w + 1) / 2 * W;
      const sy = (1 - (e[1] * v.x + e[5] * v.y + e[9] * v.z + e[13]) / w) / 2 * H;
      const ddx = sx - mx, ddy = sy - my, dd = ddx * ddx + ddy * ddy;
      if (dd >= bd) continue;
      const dx = v.x - cp.x, dy = v.y - cp.y, dz = v.z - cp.z;
      const a = dx * dx + dy * dy + dz * dz, b = 2 * (cp.x * dx + cp.y * dy + cp.z * dz), disc = b * b - 4 * a * c0;
      if (disc > 0) { const t1 = (-b - Math.sqrt(disc)) / (2 * a); if (t1 > 0 && t1 < 1) continue; }
      bd = dd; best = i;
    }
    return best;
  }

  _pointer() {
    const cv = this.canvas; let down = null, pending = null;
    const rad = () => (this.opts.coarse ? 22 : 12);
    cv.addEventListener('pointermove', ev => {
      if (ev.pointerType !== 'mouse') return;
      pending = ev;
      if (this._pm) return;
      this._pm = requestAnimationFrame(() => {
        this._pm = null; const r = cv.getBoundingClientRect();
        const i = this.pick(pending.clientX - r.left, pending.clientY - r.top, rad());
        cv.classList.toggle('is-hot', i >= 0);
        if (i !== this.hover) { this.hover = i; this.emit('hover', i); }
      });
    });
    cv.addEventListener('pointerleave', () => { if (this.hover !== -1) { this.hover = -1; this.emit('hover', -1); } });
    cv.addEventListener('pointerdown', ev => { down = { x: ev.clientX, y: ev.clientY, t: performance.now() }; });
    cv.addEventListener('pointerup', ev => {
      if (!down) return; const moved = Math.hypot(ev.clientX - down.x, ev.clientY - down.y); down = null;
      if (moved > 6) return;
      const r = cv.getBoundingClientRect();
      const i = this.pick(ev.clientX - r.left, ev.clientY - r.top, rad() + (ev.pointerType === 'mouse' ? 0 : 8));
      this.emit('click', i);
    });
  }

  _frame() {
    const dtReal = Math.min(this.clock.getDelta(), 0.1);
    this.simT += dtReal * this.warp;
    const d = this.date();
    this.earth.rotation.y = gstime(d);
    const s = sunDirEci(d); this.sun.set(s[0], s[2], -s[1]).normalize();
    if (this.warp !== 0) this._propChunk();
    if ((this.sel >= 0 || this.sel2 >= 0) && Math.abs(this.simT - this._orbitAt) > 120) this._refreshOrbits();
    this.satU.uT.value = this.simT;
    const tt = this.clock.elapsedTime; this.satU.uTime.value = tt; this.starU.uTime.value = tt;
    if (this.flight) {
      const f = this.flight; f.t = Math.min(1, f.t + dtReal / 1.6);
      const k = f.t < .5 ? 4 * f.t ** 3 : 1 - Math.pow(-2 * f.t + 2, 3) / 2;
      // slerp-ish along sphere to avoid passing through the earth
      const a = f.from.clone().normalize(), b = f.to.clone().normalize();
      const r = MathUtils.lerp(f.from.length(), f.to.length(), k);
      const q = new Quaternion().setFromUnitVectors(a, b), qi = new Quaternion().slerp(q, k);
      this.camera.position.copy(a.applyQuaternion(qi).multiplyScalar(r));
      if (f.t >= 1) this.flight = null;
    }
    if (this.followSel && this.sel >= 0 && !this.flight) {
      // gently keep the selected object in view during the mission replay
      const p = this.pos(this.sel, new Vector3()).normalize().multiplyScalar(this.camera.position.length());
      this.camera.position.lerp(p, 0.04);
    }
    const cd = this.camera.position.length(); this.earthU.uStep.value = cd < 2.4 ? 0.36 : (cd < 3.4 ? 0.5 : 0.72);
    this.controls.update();
    this.renderer.render(this.scene, this.camera);
    this.emit('frame', d);
  }
}
