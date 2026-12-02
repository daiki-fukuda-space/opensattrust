import { Globe, CLASS_COLORS } from './globe.js';
import { Vector3 } from 'three';

const D = window.OST_DATA, S = D.summary, A = D.approaches;
// ---------- decode compact data (see build_data.py) ----------
const b64buf = s => { const b = atob(s), u = new Uint8Array(b.length); for (let i = 0; i < b.length; i++) u[i] = b.charCodeAt(i); return u.buffer; };
const B64 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
const N = D.obj.name.length;
const X = { norad: [], name: [], oid: [], g: new Int8Array(N), dtc: new Uint8Array(N), six: new Uint8Array(N), srcI: new Uint8Array(N), ok: new Uint8Array(N),
  err: new Float64Array(N), rad: new Float64Array(N), alo: new Float64Array(N), age: new Float64Array(N), tim: new Float64Array(N), gpH: D.obj.gpH };
{
  let nr = 0, prevOid = '';
  const tf = new Float32Array(b64buf(D.tf));
  for (let i = 0; i < N; i++) {
    nr += D.obj.norad[i]; X.norad.push(nr);
    const nm = D.obj.name[i]; X.name.push(nm[0] === '~' ? 'STARLINK-' + nm.slice(1) : nm);
    const o = D.obj.oid[i]; const oid = o[0] === '~' ? prevOid.slice(0, 8) + o.slice(1) : o; X.oid.push(oid); prevOid = oid;
    const f1 = B64.indexOf(D.flags[2 * i]), f2 = B64.indexOf(D.flags[2 * i + 1]);
    X.g[i] = (f1 % 6) - 1; X.dtc[i] = Math.floor(f1 / 6) % 2; X.six[i] = Math.floor(f1 / 12) % 2; X.srcI[i] = f2 % 4; X.ok[i] = Math.floor(f2 / 4);
    X.err[i] = tf[5 * i]; X.rad[i] = tf[5 * i + 1]; X.alo[i] = tf[5 * i + 2]; X.age[i] = tf[5 * i + 3];
    X.tim[i] = tf[5 * i + 4]; // signed seconds: + = public orbit ahead of the operator orbit (early), - = behind (late)
  }
}
const tRefMs = new Date(D.t_ref).getTime();
const AP = { a: [], b: [], an: [], bn: [], miss: [], env: [], lab: [], speed: [], tca: [], bc: [] };
{
  const n = D.ap25_n, buf = b64buf(D.ap25); let o = 0;
  const col = (T, bytes) => { const a = new T(buf.slice(o, o + n * bytes)); o += n * bytes; return a; };
  const a = col(Uint16Array, 2), b = col(Uint16Array, 2), miss = col(Float32Array, 4), env = col(Float32Array, 4), lc = col(Uint8Array, 1), spd = col(Uint16Array, 2), tca = col(Int32Array, 4);
  for (let i = 0; i < n; i++) {
    AP.a.push(X.norad[a[i]]); AP.b.push(X.norad[b[i]]); AP.an.push(X.name[a[i]]); AP.bn.push(X.name[b[i]]);
    AP.miss.push(Math.round(miss[i] * 1000) / 1000); AP.env.push(env[i]); AP.lab.push(lc[i] & 1); AP.bc.push(D.cat[(lc[i] >> 1) - 1] || '');
    AP.speed.push(spd[i] / 1000); AP.tca.push(new Date(tRefMs + tca[i] * 100).toISOString());
  }
}
const root = document.documentElement;
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
const coarse = !matchMedia('(hover: hover) and (pointer: fine)').matches;
const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
const lang = () => root.lang === 'en' ? 'en' : 'ja';
const T = (ja, en) => lang() === 'en' ? en : ja;

// ---------- formatting ----------
const fmt = (x, d = 0) => Number(x).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
const pct = (a, b, d = 1) => fmt(100 * a / b, d);
const pad = n => String(n).padStart(2, '0');
function jst(iso, sec = false) {
  const t = new Date(typeof iso === 'string' ? iso : iso.getTime());
  const j = new Date(t.getTime() + 9 * 3600e3);
  return `${j.getUTCFullYear()}-${pad(j.getUTCMonth() + 1)}-${pad(j.getUTCDate())} ${pad(j.getUTCHours())}:${pad(j.getUTCMinutes())}${sec ? ':' + pad(j.getUTCSeconds()) : ''}`;
}
function utc(t, sec = true) {
  return `${t.getUTCFullYear()}-${pad(t.getUTCMonth() + 1)}-${pad(t.getUTCDate())} ${pad(t.getUTCHours())}:${pad(t.getUTCMinutes())}${sec ? ':' + pad(t.getUTCSeconds()) : ''}`;
}

// Distance analogies: same table and rule as ost/common.py
const ANALOGIES = [
  [0.4, '東京駅→日本橋', 'Tokyo Station → Nihonbashi'], [1.0, '東京駅→東京タワーの足元くらい', 'about Tokyo Station → the foot of Tokyo Tower'],
  [3.0, '東京駅→上野', 'Tokyo Station → Ueno'], [7.0, '山手線で1〜2駅ぶん', '1–2 stops on the Yamanote line'],
  [10.0, '東京駅→渋谷', 'Tokyo Station → Shibuya'], [15.0, '東京駅→品川〜川崎', 'Tokyo Station → Shinagawa / Kawasaki'],
  [25.0, '東京駅→横浜の手前', 'almost Tokyo Station → Yokohama'], [50.0, '東京駅→千葉くらい', 'about Tokyo Station → Chiba'],
  [100.0, '東京駅→熱海くらい', 'about Tokyo Station → Atami'], [200.0, '東京駅→静岡の手前', 'almost Tokyo Station → Shizuoka'],
  [300.0, '東京駅→名古屋の手前', 'almost Tokyo Station → Nagoya'], [500.0, '東京駅→大阪の手前', 'almost Tokyo Station → Osaka'],
  [1000.0, '東京〜広島くらい', 'about Tokyo → Hiroshima'], [3000.0, '東京〜シンガポールくらい', 'about Tokyo → Singapore'],
  [9000.0, '東京〜ロンドンくらい', 'about Tokyo → London'], [10800.0, '東京〜ニューヨークくらい', 'about Tokyo → New York'],
];
function analogy(e) {
  let best = ANALOGIES[0];
  for (const it of ANALOGIES) {
    if (Math.abs(it[0] - e) < Math.abs(best[0] - e)) best = it;
    else if (Math.abs(it[0] - e) === Math.abs(best[0] - e) && it[0] >= e) best = it;
  }
  for (const it of ANALOGIES) if (it[0] >= e && it[0] / Math.max(e, 1e-6) <= 1.6) { best = it; break; }
  return best;
}
const anJa = e => { const s = analogy(e)[1]; return /くらい|手前|ぶん$/.test(s) ? s : s + 'くらい'; };
const anEn = e => { const s = analogy(e)[2]; return /^(about|almost)/.test(s) ? s : 'roughly ' + s; };

// ---------- classes ----------
const G = [
  { k: 'TRUST', ja: '使える', c: 'var(--trust)', ruleJa: 'ずれ5km以下、かつ公開データが1.5日より新しい', ruleEn: 'error ≤ 5 km and public GP younger than 1.5 d',
    sayJa: '地図どおりの場所にいる。安心して見上げてOK。', sayEn: 'Right where the map says. Look up with confidence.' },
  { k: 'WATCH', ja: '注意', c: 'var(--watch)', ruleJa: 'ほかのどれにも当てはまらない', ruleEn: 'none of the others apply',
    sayJa: 'だいたい合っている。でも念のため注意。', sayEn: 'Roughly right, but keep an eye on it.' },
  { k: 'STALE', ja: '古い', c: 'var(--stale)', ruleJa: '公開データが2日以上前', ruleEn: 'public GP 2+ days old',
    sayJa: '情報が古め。賞味期限が近い地図。', sayEn: 'Old news. A map near its use-by date.' },
  { k: 'DIVERGED', ja: '大きくずれ', c: 'var(--diverged)', ruleJa: 'ずれ25km以上、または同じ古さのふつうの5倍以上（かつ10km以上）', ruleEn: 'error ≥ 25 km, or ≥ 5× typical for its age (and ≥ 10 km)',
    sayJa: '地図と本物が別の場所に。軌道を変えた後かも（断定はしません）。', sayEn: 'Map and reality have parted ways. Maybe after a maneuver; we don’t assert it.' },
  { k: 'UNUSABLE', ja: '使えない', c: 'var(--unusable)', ruleJa: 'ずれ100km以上', ruleEn: 'error ≥ 100 km',
    sayJa: '接近や通過時刻の計算には使わないで。', sayEn: 'Don’t use it for timing or close approaches.' },
];
const NONE = { k: 'NO REF', ja: '比較なし', c: 'var(--none)' };
const gOf = g => g >= 0 ? G[g] : NONE;
const gIdx = k => G.findIndex(x => x.k === k);

// ---------- values (all derived from the shipped data files) ----------
const isStar = i => X.g[i] >= 0 && X.name[i].includes('STARLINK');
let ge25 = 0; for (let i = 0; i < N; i++) if (isStar(i) && X.err[i] >= 25) ge25++;
const st = S.starlink, sg = st.grades, ca = A.closest;
const idxOf = {}; X.norad.forEach((n, i) => idxOf[n] = i);
const caB = idxOf[ca.other_norad];
const bad = sg.DIVERGED + sg.UNUSABLE;
function partnerDesc(l) {
  const y = +(X.oid[caB] || '').slice(0, 4), nm = ca.other_name || '', cat = ca.other_category;
  if (/^COSMOS 2251 DEB/.test(nm)) return l === 'ja' ? '2009年の衛星衝突で生まれたCosmos 2251の破片' : 'a fragment of Cosmos 2251 from the 2009 satellite collision';
  if (/^(COSMOS|SL-|INTERCOSMOS)/.test(nm) && y && y < 1992) return l === 'ja' ? `${y}年に打ち上げられた旧ソ連の物体` : `a Soviet-era object launched in ${y}`;
  if (cat === 'station') return l === 'ja' ? '宇宙ステーションの一部' : 'part of a space station';
  if (cat === 'debris') return l === 'ja' ? '宇宙ごみ' : 'a piece of debris';
  return y ? (l === 'ja' ? `${y}年に打ち上げられた物体` : `an object launched in ${y}`) : (l === 'ja' ? 'ほかの物体' : 'another object');
}
const V = {
  snap_jst: jst(S.snapshots.gp_snapshots[0].fetched_utc) + ' JST',
  n_objects: fmt(N), n_starlink: fmt(st.n),
  trust_n: fmt(sg.TRUST), trust_pct: pct(sg.TRUST, st.n),
  bad_n: fmt(bad), bad_pct: pct(bad, st.n), ge25_n: fmt(ge25), ge25_pct: pct(ge25, st.n),
  p50: fmt(st.p50_km, 1), p90: fmt(st.p90_km, 1), iss: fmt(S.station.p50_km, 2),
  p50_an_ja: anJa(st.p50_km).replace(/くらい$/, ''), p50_an_en: anEn(st.p50_km),
  max_name: st.max_name, max_km: fmt(st.max_km, 0), max_min: fmt(Math.abs(S.worst20[0].timing_s) / 60, 0), max_dir_ja: (S.worst20[0].timing_signed_s ?? S.worst20[0].along_km) >= 0 ? '早く' : '遅く', max_dir_en: (S.worst20[0].timing_signed_s ?? S.worst20[0].along_km) >= 0 ? 'early' : 'late', max_age: fmt(S.worst20[0].age_days, 2),
  ca_jst: jst(ca.tca_utc, true), ca_a: ca.star_name, ca_b: ca.other_name, ca_b_year: (X.oid[caB] || '').slice(0, 4),
  ca_b_desc_ja: partnerDesc('ja'), ca_b_desc_en: partnerDesc('en'),
  max_an_ja: anJa(st.max_km), max_an_en: anEn(st.max_km),
  hist_n: String((D.history || []).filter(h => !h.missing).length),
  ca_miss: fmt(ca.miss_km, 3), ca_speed: fmt(ca.rel_speed_kms, 2), ca_env: fmt(ca.env_sum_km, 1), ca_aenv: fmt(ca.star_env_km, 1), ca_benv: fmt(ca.other_env_km, 1),
  ca_ratio: fmt(ca.env_sum_km / ca.miss_km, 0), ca_an_ja: anJa(ca.miss_km), ca_an_en: anEn(ca.miss_km),
  ap25: fmt(A.n_pairs_miss_lt_25km), ap_within: fmt(A.labels_lt_25km.WITHIN_ENVELOPE), ap_outside: fmt(A.labels_lt_25km.OUTSIDE_ENVELOPE),
  ap10: fmt(A.n_pairs_miss_lt_10km), ap10_out: fmt(A.labels_lt_10km.OUTSIDE_ENVELOPE), ap_iss: fmt(A.n_iss_lt_25km),
  ap_env_p50: fmt(A.envelope_sum_lt_25km.p50_km, 1), n_other_alt: fmt(A.n_other_overlapping_altitude),
};
function bind() {
  $$('[data-v]').forEach(el => { const v = V[el.dataset.v]; if (v != null) el.textContent = v; });
  $$('[data-w]').forEach(el => el.parentElement.style.setProperty('--w', V[el.dataset.w] + '%'));
  $('#lostKm').textContent = `${V.max_km} KM`;
  const en = analogy(st.max_km)[2].replace(/^(about|almost|roughly)\s+/, '').split('→').map(x => x.trim().toUpperCase());
  $('#lostFrom').textContent = (en[0] || 'TOKYO').replace(' STATION', ''); $('#lostTo').textContent = en[1] || '';
  const within = ca.label === 'WITHIN_ENVELOPE';
  $$('[data-if]').forEach(el => { el.hidden = (el.dataset.if === 'within') !== within; });
  renderHistory();
}
function renderHistory() {
  // Missing days (no run) are shown as gaps, never interpolated.
  const H = (D.history || []).slice(-14), box = $('#histStrip'); if (!box) return;
  if (H.filter(h => !h.missing).length < 2) { box.hidden = true; return; }
  box.hidden = false;
  const max = Math.max(...H.filter(h => !h.missing).map(h => h.bad_pct), 1);
  $('#histRows').innerHTML = H.map(h => h.missing
    ? `<div class="hs-day hs-missing" title="${T('欠測（記録なし・補間しません）', 'missing (no run; not interpolated)')}"><span class="hs-d mono">${h.date.slice(5)}</span>
    <span class="hs-gap mono">${T('欠測', 'no data')}</span></div>`
    : `<div class="hs-day"><span class="hs-d mono">${h.date.slice(5)}</span>
    <span class="hs-bar" style="--h:${(100 * h.trust_pct / 100).toFixed(1)}%;--c:var(--trust)" title="TRUST ${fmt(h.trust_pct, 1)}%"><i></i></span>
    <span class="hs-bar" style="--h:${(100 * h.bad_pct / max).toFixed(1)}%;--c:var(--diverged)" title="DIV+UNUS ${fmt(h.bad_pct, 1)}%"><i></i></span>
    <span class="hs-v mono">${fmt(h.trust_pct, 1)} / ${fmt(h.bad_pct, 1)}</span></div>`).join('');
}

// ---------- lang & mode ----------
const url = new URL(location.href);
function setLang(l, push = true) {
  root.lang = l; $$('[data-set-lang]').forEach(b => b.setAttribute('aria-pressed', b.dataset.setLang === l));
  document.title = l === 'en' ? 'OpenSatTrust — How true is the public map of the sky?' : 'OpenSatTrust — 空の地図は、どこまで本当？';
  if (push) { url.searchParams.set('lang', l); history.replaceState(null, '', url); }
  renderDynamic();
}
function setMode(m, scroll = true) {
  root.dataset.mode = m; $$('[data-set-mode]').forEach(b => b.matches('.seg button') && b.setAttribute('aria-pressed', b.dataset.setMode === m));
  url.searchParams.set('mode', m); history.replaceState(null, '', url);
  if (m === 'research') { requestAnimationFrame(() => { drawCharts(); if (scroll) $('#research').scrollIntoView({ behavior: reduced ? 'auto' : 'smooth' }); }); }
  else { requestAnimationFrame(() => { drawScope(); drawDots(true); }); if (scroll) $('#briefing').scrollIntoView({ behavior: reduced ? 'auto' : 'smooth' }); }
}
$$('[data-set-lang]').forEach(b => b.addEventListener('click', () => setLang(b.dataset.setLang)));
$$('[data-set-mode]').forEach(b => b.addEventListener('click', () => setMode(b.dataset.setMode)));

// ---------- legend ----------
const counts = [0, 0, 0, 0, 0, 0];
for (let i = 0; i < N; i++) counts[X.g[i] + 1]++;
function renderLegend() {
  const ul = $('#legend'); const items = [...G.map((g, i) => ({ g, m: i + 1 })), { g: NONE, m: 0 }];
  ul.innerHTML = items.map(({ g, m }) => `<li><button type="button" data-mask="${m}" aria-pressed="${globe ? !!globe.mask[m] : true}" style="--c:${g.c}">
    <span class="lg-dot"></span><span class="lg-name">${m === 0 ? T('運用者の軌道なし', 'No operator orbit') : T(g.ja, g.k[0] + g.k.slice(1).toLowerCase())}<small class="ja">${m === 0 ? '' : g.k}</small></span>
    <span class="lg-n">${fmt(counts[m])}</span></button></li>`).join('');
  $$('#legend button').forEach(b => b.addEventListener('click', () => {
    const m = +b.dataset.mask, on = b.getAttribute('aria-pressed') !== 'true';
    b.setAttribute('aria-pressed', on); globe && globe.setMask(m, on);
  }));
}

// ---------- ranks ----------
function renderRanks() {
  $('#rankList').innerHTML = G.map((g, i) => {
    const n = sg[g.k];
    return `<li class="rank rv" style="--c:${g.c}"><div class="rank-lv"><span>LV.${5 - i}</span><span>${pct(n, st.n)}%</span></div>
    <p class="rank-name">${g.k}</p><p class="rank-jp">${T(g.ja, '')}</p>
    <p class="rank-rule">${T(g.ruleJa, g.ruleEn)}</p><p class="rank-say">${T(g.sayJa, g.sayEn)}</p>
    <div class="rank-n">${fmt(n)}<small>${T('機', 'sats')}</small></div><div class="rank-bar"><i style="width:${(100 * n / st.n).toFixed(1)}%"></i></div></li>`;
  }).join('');
  observeReveal();
}

// ---------- trust card ----------
let globe = null, locked = -1;
const LOGMIN = -1, LOGMAX = 4.1;
const scalePos = km => Math.max(0, Math.min(100, (Math.log10(Math.max(km, 0.1)) - LOGMIN) / (LOGMAX - LOGMIN) * 100));
function cardHTML(i) {
  const g = X.g[i], c = gOf(g), name = X.name[i];
  let live = '';
  if (globe) {
    const p = globe.pos(i, new Vector3()), alt = p.length() * 6371 - 6371;
    const o = i * 3, v = Math.hypot(globe.V[o], globe.V[o + 1], globe.V[o + 2]) * 6371;
    live = `<div><dt>${T('高度（表示用）', 'Altitude (display)')}</dt><dd>${fmt(alt, 0)} km</dd></div><div><dt>${T('速さ', 'Speed')}</dt><dd>${fmt(v, 2)} km/s</dd></div>`;
  }
  if (g < 0) {
    return `<p class="card-say">${T('この物体は、運用者が軌道を公開していないため<b>比較できません</b>。地球儀には公開データの位置だけを表示しています。', 'The operator does not publish an orbit for this object, so it is <b>not graded</b>. Shown at its public-data position only.')}</p>
      <dl class="kv-grid" style="margin-top:12px">${live}<div><dt>${T('公開データの古さ', 'Public GP age')}</dt><dd>≈ ${fmt(X.gpH[i] / 24, 1)} ${T('日', 'd')}</dd></div><div><dt>${T('種類', 'Source list')}</dt><dd>${D.src[X.srcI[i]]}</dd></div></dl>`;
  }
  const e = X.err[i];
  const ticks = [[5, '5'], [25, '25'], [100, '100'], [1000, '1k']].map(([k, l]) => `<i class="tick" style="left:${scalePos(k)}%"></i><span class="tl" style="left:${scalePos(k)}%">${l}</span>`).join('');
  return `<div class="card-big"><b>${fmt(e, e < 10 ? 2 : e < 1000 ? 1 : 0)}</b><span>km ${T('のずれ', 'off')}</span></div>
    <p class="card-an">≈ ${T(anJa(e), anEn(e))}</p>
    <div class="scale" aria-hidden="true"><div class="track"></div>${ticks}<i class="pin" style="left:${scalePos(e)}%"></i></div>
    <dl class="kv-grid">
      <div><dt>${T('通過時刻のずれ', 'Timing')}</dt><dd>${fmt(Math.abs(X.tim[i]), 1)} s ${X.tim[i] >= 0 ? T('早い', 'early') : T('遅い', 'late')}</dd></div>
      <div><dt>${T('公開データの古さ', 'Public GP age')}</dt><dd>${fmt(X.age[i], 2)} ${T('日', 'd')}</dd></div>
      <div><dt>${T('進行方向', 'Along-track')}</dt><dd>${fmt(X.alo[i], 1)} km</dd></div>
      <div><dt>${T('高さ方向', 'Radial')}</dt><dd>${fmt(X.rad[i], 1)} km</dd></div>
      ${live}
    </dl>
    <p class="card-say"><b>${c.k}</b> · ${T(c.sayJa, c.sayEn)}${X.dtc[i] ? T('（スマホ直結衛星）', ' (Direct-to-Cell)') : ''}</p>`;
}
function showCard(i) {
  const card = $('#card');
  if (i < 0) { card.hidden = true; return; }
  const g = X.g[i], c = gOf(g);
  card.style.setProperty('--cc', c.c);
  $('#cId').textContent = `NORAD ${X.norad[i]} · ${X.oid[i] || '—'}`;
  $('#cName').textContent = X.name[i];
  $('#cBadge').innerHTML = `${c.k}<span class="ja">${c.ja}</span>`;
  $('#cBody').innerHTML = cardHTML(i);
  card.hidden = false; card.dataset.i = i;
}
function backToOverview() { locked = -1; if (globe) { globe.select(-1); globe.followSel = false; globe.aimAt(globe.camera.position.clone(), globe.homeDist, 0); globe.controls.autoRotate = !reduced; } showCard(-1); clearMission(); setFocus(false); }
$('#cardClose').addEventListener('click', backToOverview);
$('#backBtn').addEventListener('click', backToOverview);

// ---------- globe ----------
function startDate() {
  const now = Date.now();
  // the display fit covers t_ref-2h .. t_ref+30h; outside it, replay the screening window instead
  if (now < tRefMs - 2 * 3600e3 || now > tRefMs + 30 * 3600e3) return { d: new Date(A.window_start_utc), replay: true };
  return { d: new Date(now), replay: false };
}
const sd = startDate();
function loadOrbits() {
  return new Promise((res, rej) => {
    if (window.OST_ORBITS) return res(window.OST_ORBITS);
    const s = document.createElement('script'); s.src = 'assets/orbits.js'; s.async = true;
    s.onload = () => res(window.OST_ORBITS); s.onerror = rej; document.head.appendChild(s);
  });
}
function initGlobe() {
  try {
    const O = window.OST_ORBITS;
    globe = new Globe($('#globe'), X, { reduced, coarse, startDate: sd.d, interactive: true, orbits: new Float32Array(b64buf(O.f32)), np: O.np, tRef: new Date(O.t_ref).getTime(), ok: X.ok,
      shiftFn: (w) => w > 860 ? 0.17 : 0 });
  } catch (e) {
    console.warn(e); $('#globeWrap').innerHTML = `<p class="mono fine" style="position:absolute;right:8%;top:45%">${T('この端末では3D表示を使えません', '3D view unavailable on this device')}</p>`; return;
  }
  if (coarse) { globe.controls.enabled = false; }
  globe.on('hover', i => { if (locked < 0) showCard(i); });
  globe.on('click', i => {
    if (i < 0) { if (!coarse) { locked = -1; globe.select(-1); showCard(-1); clearMission(); } return; }
    clearMission(); locked = i; globe.select(i); showCard(i);
  });
  const ret = $('#reticle'), retL = $('#retLabel'), cam = $('#caMarker'), v = new Vector3();
  let lastCard = 0;
  globe.on('frame', d => {
    $('#clockJst').textContent = jst(d, true);
    $('#clockUtc').textContent = utc(d);
    const i = locked >= 0 ? locked : globe.hover;
    if (i >= 0) {
      const p = globe.project(i, v);
      ret.style.transform = `translate(${p.x}px,${p.y}px)`; ret.classList.toggle('on', !p.hidden);
      ret.style.setProperty('--rc', gOf(X.g[i]).c); retL.textContent = X.name[i];
      const now = performance.now(); if (now - lastCard > 500 && !$('#card').hidden) { lastCard = now; const b = $('#cBody'); if (+$('#card').dataset.i === i) b.innerHTML = cardHTML(i); }
    } else ret.classList.remove('on');
    if (mission) {
      const p = globe.project(mission.b, v); cam.style.transform = `translate(${p.x}px,${p.y}px)`; cam.classList.toggle('on', !p.hidden);
      const dt = (mission.tca - d.getTime()) / 1000;
      $('#simNote').textContent = dt > 0 ? `MISSION · T−${fmt(dt, 0)} s` : (dt > -120 ? `T−0 · ${T('計算上の最接近', 'computed miss')} ${fmt(mission.miss, 3)} km` : '');
    } else cam.classList.remove('on');
  });
  $$('[data-warp]').forEach(b => b.addEventListener('click', () => {
    globe.setWarp(+b.dataset.warp); $$('[data-warp]').forEach(x => x.setAttribute('aria-pressed', x === b));
  }));
  $$('[data-warp]').forEach(x => x.setAttribute('aria-pressed', +x.dataset.warp === globe.warp));
  $('[data-now]').addEventListener('click', () => { clearMission(); globe.setTime(sd.replay ? new Date(A.window_start_utc) : new Date()); });
  if (sd.replay) $('#simNote').textContent = T('再生：スナップショットの時間帯', 'REPLAY · snapshot window');
  const tt = $('#touchToggle');
  tt.addEventListener('click', () => {
    const on = tt.getAttribute('aria-pressed') !== 'true'; tt.setAttribute('aria-pressed', on);
    globe.controls.enabled = on; $('#globe').style.touchAction = on ? 'none' : 'pan-y';
  });
  new IntersectionObserver(es => es.forEach(e => { globe.running = e.isIntersecting; if (e.isIntersecting) globe.clock.getDelta(); }), { threshold: 0 }).observe($('.hero'));
  renderLegend();
}

let mission = null;
function clearMission() { mission = null; if (globe) { globe.followSel = false; } $('#simNote').textContent = sd.replay ? T('再生：スナップショットの時間帯', 'REPLAY · snapshot window') : ''; }
function setFocus(on) { $('.hero').classList.toggle('focus', on); }
function focusSat(i, dist = 2.2) {
  if (!globe || i == null || i < 0) return;
  clearMission(); setFocus(true);
  $('#top').scrollIntoView({ behavior: reduced ? 'auto' : 'smooth' });
  locked = i; globe.select(i); showCard(i);
  globe.aimAt(globe.pos(i, new Vector3()), dist, 0.15);
}
function jumpPair(p) {
  if (!globe) return;
  const a = idxOf[p.star_norad], b = idxOf[p.other_norad];
  const tca = new Date(p.tca_utc).getTime();
  $('#top').scrollIntoView({ behavior: reduced ? 'auto' : 'smooth' });
  globe.setTime(new Date(tca - 40000));
  globe.setWarp(1); $$('[data-warp]').forEach(x => x.setAttribute('aria-pressed', x.dataset.warp === '1'));
  locked = a; globe.select(a, b); showCard(a); setFocus(true);
  mission = { a, b, tca, miss: p.miss_km };
  globe.aimAt(globe.pos(a, new Vector3()), coarse ? 2.6 : 2.15, 0.08);
  setTimeout(() => { if (mission) globe.followSel = true; }, 1700);
}
$('#jumpCA').addEventListener('click', () => jumpPair(ca));
$$('[data-focus]').forEach(b => b.addEventListener('click', () => focusSat(idxOf[st.max_norad], 3.4)));

// finder
const fi = $('#findInput'), fl = $('#findList');
fi.addEventListener('input', () => {
  const q = fi.value.trim().toUpperCase(); if (q.length < 2) { fl.innerHTML = ''; return; }
  const out = []; for (let i = 0; i < N && out.length < 30; i++) if (X.name[i].includes(q) || String(X.norad[i]).startsWith(q)) out.push(i);
  fl.innerHTML = out.map(i => `<option value="${X.name[i]}">${X.norad[i]}</option>`).join('');
});
$('#finder').addEventListener('submit', ev => {
  ev.preventDefault(); const q = fi.value.trim().toUpperCase(); if (!q) return;
  let i = X.name.findIndex(n => n === q); if (i < 0) i = X.norad.findIndex(n => String(n) === q); if (i < 0) i = X.name.findIndex(n => n.includes(q));
  if (i >= 0) { if (globe) globe.setMask(X.g[i] + 1, true); renderLegend(); focusSat(i); fi.blur(); }
});
fi.addEventListener('change', () => $('#finder').requestSubmit());

// ---------- scope (closest pass) ----------
const scopeState = { t0: performance.now() };
function fitCanvas(cv, hFixed) {
  const r = cv.getBoundingClientRect(), dpr = Math.min(devicePixelRatio || 1, 2);
  const w = r.width, h = hFixed || r.height;
  if (!w || !h) return null;
  if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
  const ctx = cv.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); return { ctx, w, h };
}
function drawScope() {
  const cv = $('#scope'); const f = fitCanvas(cv); if (!f) return; const { ctx, w, h } = f;
  const cx = w / 2, cy = h / 2, R = Math.min(w, h) * 0.4;
  const now = performance.now(), t = reduced ? 0 : (now - scopeState.t0) / 1000;
  ctx.clearRect(0, 0, w, h);
  // frame
  ctx.strokeStyle = 'rgba(241,233,216,.12)'; ctx.lineWidth = 1; ctx.strokeRect(0.5, 0.5, w - 1, h - 1);
  // range rings every 10 km
  const kmPx = R / ca.env_sum_km;
  ctx.font = '10px "JetBrains Mono", monospace'; ctx.fillStyle = 'rgba(138,144,160,.9)';
  for (let k = 10; k <= 60; k += 10) {
    ctx.beginPath(); ctx.arc(cx, cy, k * kmPx, 0, Math.PI * 2); ctx.strokeStyle = k % 20 ? 'rgba(241,233,216,.05)' : 'rgba(241,233,216,.10)'; ctx.stroke();
    if (k % 20 === 0) ctx.fillText(`${k} km`, cx + k * kmPx * Math.cos(-0.6) + 4, cy + k * kmPx * Math.sin(-0.6));
  }
  // crosshair + ticks
  ctx.strokeStyle = 'rgba(241,233,216,.10)';
  ctx.beginPath(); ctx.moveTo(cx - R * 1.2, cy); ctx.lineTo(cx + R * 1.2, cy); ctx.moveTo(cx, cy - R * 1.2); ctx.lineTo(cx, cy + R * 1.2); ctx.stroke();
  for (let a = 0; a < 360; a += 5) {
    const r1 = R * 1.18, r2 = r1 + (a % 30 ? 4 : 9), q = a * Math.PI / 180;
    ctx.beginPath(); ctx.moveTo(cx + r1 * Math.cos(q), cy + r1 * Math.sin(q)); ctx.lineTo(cx + r2 * Math.cos(q), cy + r2 * Math.sin(q)); ctx.strokeStyle = 'rgba(241,233,216,.16)'; ctx.stroke();
  }
  // sweep
  if (!reduced) {
    const sa = t * 0.9;
    const grd = ctx.createConicGradient ? ctx.createConicGradient(sa - 0.9, cx, cy) : null;
    if (grd) {
      grd.addColorStop(0, 'rgba(255,181,71,0)'); grd.addColorStop(0.14, 'rgba(255,181,71,.10)'); grd.addColorStop(0.1401, 'rgba(255,181,71,0)'); grd.addColorStop(1, 'rgba(255,181,71,0)');
      ctx.fillStyle = grd; ctx.beginPath(); ctx.arc(cx, cy, R * 1.17, 0, Math.PI * 2); ctx.fill();
    }
  }
  // envelope sum circle
  const breathe = reduced ? 0 : Math.sin(t * 1.4) * 0.006;
  ctx.setLineDash([5, 6]); ctx.lineDashOffset = -t * 8;
  ctx.beginPath(); ctx.arc(cx, cy, R * (1 + breathe), 0, Math.PI * 2); ctx.strokeStyle = '#f2c94c'; ctx.lineWidth = 1.4; ctx.stroke();
  ctx.setLineDash([]);
  const rg = ctx.createRadialGradient(cx, cy, 0, cx, cy, R); rg.addColorStop(0, 'rgba(242,201,76,.10)'); rg.addColorStop(1, 'rgba(242,201,76,.02)');
  ctx.fillStyle = rg; ctx.beginPath(); ctx.arc(cx, cy, R, 0, Math.PI * 2); ctx.fill();
  // individual envelopes, faint
  ctx.beginPath(); ctx.arc(cx, cy, ca.star_env_km * kmPx, 0, Math.PI * 2); ctx.strokeStyle = 'rgba(255,138,76,.35)'; ctx.lineWidth = 1; ctx.stroke();
  ctx.fillStyle = '#f2c94c'; ctx.font = '600 11px "JetBrains Mono", monospace';
  ctx.textAlign = 'left'; ctx.fillText(`ENV Σ ${fmt(ca.env_sum_km, 1)} km`, cx + R * 0.74 + 8, cy - R * 0.74 - 4);
  ctx.fillStyle = 'rgba(255,138,76,.8)'; ctx.font = '10px "JetBrains Mono", monospace';
  if (w > 480) ctx.fillText(`${ca.star_name} ${fmt(ca.star_env_km, 1)} km`, cx - ca.star_env_km * kmPx * 0.71 - 120, cy + ca.star_env_km * kmPx * 0.71 + 16);
  // the two objects at true scale
  const missPx = ca.miss_km * kmPx;
  ctx.fillStyle = '#ff5470'; ctx.beginPath(); ctx.arc(cx - missPx / 2, cy, 2.2, 0, Math.PI * 2); ctx.fill();
  ctx.fillStyle = '#f1e9d8'; ctx.beginPath(); ctx.arc(cx + missPx / 2, cy, 2.2, 0, Math.PI * 2); ctx.fill();
  // magnifier inset
  const mr = Math.min(w, h) * 0.16, mx = w - mr - 22, my = h - mr - 40;
  ctx.strokeStyle = 'rgba(241,233,216,.25)'; ctx.setLineDash([2, 3]);
  ctx.beginPath(); ctx.moveTo(cx + 6, cy + 6); ctx.lineTo(mx - mr * 0.7, my - mr * 0.7); ctx.stroke(); ctx.setLineDash([]);
  ctx.beginPath(); ctx.arc(cx, cy, 7, 0, Math.PI * 2); ctx.stroke();
  ctx.save(); ctx.beginPath(); ctx.arc(mx, my, mr, 0, Math.PI * 2); ctx.fillStyle = 'rgba(5,7,12,.92)'; ctx.fill(); ctx.strokeStyle = 'rgba(241,233,216,.35)'; ctx.stroke(); ctx.clip();
  const zk = (mr * 0.62) / ca.miss_km; // px per km inside the inset
  ctx.strokeStyle = 'rgba(241,233,216,.08)';
  for (let k = -1; k <= 1; k += 0.25) { ctx.beginPath(); ctx.moveTo(mx + k * zk, my - mr); ctx.lineTo(mx + k * zk, my + mr); ctx.stroke(); }
  const ax = mx - ca.miss_km * zk / 2, bx = mx + ca.miss_km * zk / 2;
  // motion trails (directions are schematic)
  const ph = reduced ? 0 : (Math.sin(t * 0.8) * 0.5 + 0.5);
  ctx.strokeStyle = 'rgba(255,84,112,.6)'; ctx.beginPath(); ctx.moveTo(ax - mr * 0.5, my - mr * 0.9); ctx.lineTo(ax + mr * 0.5, my + mr * 0.9); ctx.stroke();
  ctx.strokeStyle = 'rgba(241,233,216,.5)'; ctx.beginPath(); ctx.moveTo(bx + mr * 0.6, my - mr * 0.8); ctx.lineTo(bx - mr * 0.6, my + mr * 0.8); ctx.stroke();
  ctx.fillStyle = '#ff5470'; ctx.beginPath(); ctx.arc(ax, my, 4, 0, Math.PI * 2); ctx.fill();
  ctx.fillStyle = '#f1e9d8'; ctx.beginPath(); ctx.arc(bx, my, 4, 0, Math.PI * 2); ctx.fill();
  ctx.strokeStyle = '#ffb547'; ctx.lineWidth = 1;
  ctx.beginPath(); ctx.moveTo(ax, my + 14); ctx.lineTo(bx, my + 14); ctx.moveTo(ax, my + 10); ctx.lineTo(ax, my + 18); ctx.moveTo(bx, my + 10); ctx.lineTo(bx, my + 18); ctx.stroke();
  ctx.fillStyle = '#ffb547'; ctx.font = '600 11px "JetBrains Mono", monospace'; ctx.textAlign = 'center';
  ctx.fillText(`${fmt(ca.miss_km, 3)} km`, mx, my + 32);
  ctx.globalAlpha = 0.25 + 0.75 * ph * 0; ctx.globalAlpha = 1;
  ctx.restore(); ctx.textAlign = 'left';
  ctx.fillStyle = 'rgba(138,144,160,.9)'; ctx.font = '10px "JetBrains Mono", monospace';
  ctx.fillText(`ZOOM ×${fmt(((mr * 0.62) / ca.miss_km) / (R / ca.env_sum_km), 0)}`, mx - mr, my - mr - 8);
  $('#scopeScale').textContent = `RING 10 km`;
  $('#scopeMode').textContent = `ENV/MISS ≈ ${V.ca_ratio}×`;
}
let scopeVisible = false;
function scopeLoop() { if (scopeVisible && root.dataset.mode === 'explore') drawScope(); if (!reduced) requestAnimationFrame(scopeLoop); }

// ---------- dot field ----------
let dotsDrawn = 0, dotsAnim = null;
const dotOrder = AP.miss.map((_, i) => i); // already sorted by miss
function dotsLayout(w) {
  const n = AP.miss.length, cols = w < 600 ? 72 : 118, rows = Math.ceil(n / cols), cell = w / cols;
  return { n, cols, rows, cell, h: rows * cell + 34 };
}
function drawDots(full) {
  const cv = $('#dots'); const w = cv.getBoundingClientRect().width; if (!w) return;
  const L = dotsLayout(w); cv.style.height = L.h + 'px';
  const f = fitCanvas(cv, L.h); if (!f) return; const { ctx } = f;
  ctx.clearRect(0, 0, w, L.h);
  const upto = full || reduced ? L.n : dotsDrawn;
  for (let k = 0; k < upto; k++) {
    const i = dotOrder[k], cx = (k % L.cols + 0.5) * L.cell, cy = (Math.floor(k / L.cols) + 0.5) * L.cell;
    const out = AP.lab[i] === 1;
    ctx.fillStyle = out ? '#ffb547' : (AP.miss[i] < 10 ? 'rgba(95,224,193,.85)' : 'rgba(95,224,193,.42)');
    const s = out ? L.cell * 0.78 : L.cell * 0.5;
    if (out) { ctx.shadowColor = '#ffb547'; ctx.shadowBlur = 10; }
    ctx.fillRect(cx - s / 2, cy - s / 2, s, s); ctx.shadowBlur = 0;
  }
  // axis
  const y = L.rows * L.cell + 18;
  ctx.strokeStyle = 'rgba(241,233,216,.25)'; ctx.beginPath(); ctx.moveTo(0, y - 8); ctx.lineTo(w, y - 8); ctx.stroke();
  ctx.fillStyle = 'rgba(138,144,160,1)'; ctx.font = '10px "JetBrains Mono", monospace';
  ctx.fillText(T(`← 近い ${fmt(AP.miss[0], 3)} km`, `← closer ${fmt(AP.miss[0], 3)} km`), 0, y + 8);
  ctx.textAlign = 'right'; ctx.fillText(T(`遠い 25 km →`, `farther 25 km →`), w, y + 8);
  if (w > 560) { ctx.textAlign = 'center'; ctx.fillText(T('明るい点 = 10km未満 · 1点 = 1組', 'bright = under 10 km · 1 dot = 1 pair'), w / 2, y + 8); } ctx.textAlign = 'left';
}
function animateDots() {
  if (dotsAnim || reduced) { drawDots(true); return; }
  const t0 = performance.now(), n = AP.miss.length;
  const step = now => { dotsDrawn = Math.min(n, Math.floor((now - t0) / 2200 * n)); drawDots(false); if (dotsDrawn < n) requestAnimationFrame(step); };
  dotsAnim = requestAnimationFrame(step);
}
const tip = document.createElement('div'); tip.className = 'dot-tip mono'; tip.hidden = true; document.body.appendChild(tip);
$('#dots').addEventListener('pointermove', ev => {
  const cv = ev.currentTarget, r = cv.getBoundingClientRect(), L = dotsLayout(r.width);
  const c = Math.floor((ev.clientX - r.left) / L.cell), rr = Math.floor((ev.clientY - r.top) / L.cell), k = rr * L.cols + c;
  if (c < 0 || c >= L.cols || k < 0 || k >= L.n) { tip.hidden = true; return; }
  const i = dotOrder[k];
  tip.innerHTML = `<b>${AP.an[i]}</b> × ${AP.bn[i]}<br>${T('距離', 'miss')} ${fmt(AP.miss[i], 3)} km · ${T('目安', 'env')} ${fmt(AP.env[i], 1)} km<br><span style="color:${AP.lab[i] ? '#ffb547' : '#5fe0c1'}">${AP.lab[i] ? 'OUTSIDE_ENVELOPE' : 'WITHIN_ENVELOPE'}</span> · ${jst(AP.tca[i])} JST`;
  tip.hidden = false; tip.style.left = Math.min(ev.clientX + 14, innerWidth - 280) + 'px'; tip.style.top = (ev.clientY + 14) + 'px';
});
$('#dots').addEventListener('pointerleave', () => tip.hidden = true);
$('#dots').addEventListener('click', ev => {
  const cv = ev.currentTarget, r = cv.getBoundingClientRect(), L = dotsLayout(r.width);
  const k = Math.floor((ev.clientY - r.top) / L.cell) * L.cols + Math.floor((ev.clientX - r.left) / L.cell);
  if (k >= 0 && k < L.n) { const i = dotOrder[k]; jumpPair({ star_norad: AP.a[i], other_norad: AP.b[i], tca_utc: AP.tca[i], miss_km: AP.miss[i] }); }
});

// ---------- research ----------
function th(cells) { return `<thead><tr>${cells.map(c => `<th class="${c[1] || ''}">${c[0]}</th>`).join('')}</tr></thead>`; }
const gtag = k => { const g = G[gIdx(k)] || NONE; return `<span class="gtag" style="--c:${g.c}">${k || '—'}</span>`; };
function renderResearch() {
  const groups = [['starlink', T('Starlink 全体', 'Starlink, all')], ['starlink_dtc', T('うちスマホ直結（DTC）', 'Direct-to-Cell [DTC]')], ['six_digit', T('6桁カタログ番号', '6-digit catalog IDs')], ['station', 'ISS']];
  $('#tGroups').innerHTML = th([[T('対象', 'Group')], ['n', 'n'], [T('中央値', 'Median') + ' km', 'n'], ['P90 km', 'n'], ['P99 km', 'n'], ['Max km', 'n'], ['TRUST', 'n'], ['DIV+UNUS', 'n'], [T('最大の機体', 'Max object')]]) +
    '<tbody>' + groups.map(([k, l]) => { const s = S[k], b = (s.grades.DIVERGED || 0) + (s.grades.UNUSABLE || 0);
      return `<tr><td>${l}</td><td class="n m">${fmt(s.n)}</td><td class="n m">${fmt(s.p50_km, 3)}</td><td class="n m">${fmt(s.p90_km, 3)}</td><td class="n m">${fmt(s.p99_km, 3)}</td><td class="n m">${fmt(s.max_km, 3)}</td><td class="n m">${pct(s.grades.TRUST || 0, s.n)}%</td><td class="n m">${fmt(b)} (${pct(b, s.n)}%)</td><td class="m">${s.max_name}</td></tr>`; }).join('') + '</tbody>';
  $('#tGrades').innerHTML = th([[T('判定', 'Class')], [T('意味', 'Meaning')], [T('条件', 'Rule')], ['n', 'n'], [T('割合', 'Share'), 'n']]) +
    '<tbody>' + G.map(g => `<tr><td>${gtag(g.k)}</td><td>${T(g.ja, g.sayEn)}</td><td>${T(g.ruleJa, g.ruleEn)}</td><td class="n m">${fmt(sg[g.k])}</td><td class="n m">${pct(sg[g.k], st.n)}%</td></tr>`).join('') +
    `<tr><td colspan="3">${T('参考：誤差25km以上（判定によらず）', 'For reference: error ≥ 25 km (any class)')}</td><td class="n m">${fmt(ge25)}</td><td class="n m">${pct(ge25, st.n)}%</td></tr></tbody>`;
  const env = S.envelope_inliers_err_lt_25km;
  $('#tEnv').innerHTML = th([[T('公開データの古さ', 'Age of public GP')], [T('件数', 'n inliers'), 'n'], ['P50 km', 'n'], [T('P90 km（包絡線に使用）', 'P90 km (used as envelope)'), 'n']]) +
    '<tbody>' + Object.entries(env).map(([k, e]) => `<tr><td class="m">${k}</td><td class="n m">${fmt(e.n_inliers)}</td><td class="n m">${e.p50_km == null ? '—' : fmt(e.p50_km, 3)}</td><td class="n m">${e.p90_km == null ? '—' : fmt(e.p90_km, 3)}</td></tr>`).join('') + '</tbody>';
  const L3 = [['10 km', A.n_pairs_miss_lt_10km, A.labels_lt_10km], ['25 km', A.n_pairs_miss_lt_25km, A.labels_lt_25km], ['50 km', A.n_pairs_miss_lt_50km, A.labels_lt_50km]];
  $('#tAppr').innerHTML = th([[T('最接近距離の閾値', 'Miss threshold')], ['n', 'n'], ['WITHIN', 'n'], ['OUTSIDE', 'n'], ['UNKNOWN', 'n'], [T('範囲内の割合', 'Within share'), 'n']]) +
    '<tbody>' + L3.map(([l, n, lb]) => `<tr><td class="m">&lt; ${l}</td><td class="n m">${fmt(n)}</td><td class="n m">${fmt(lb.WITHIN_ENVELOPE)}</td><td class="n m">${fmt(lb.OUTSIDE_ENVELOPE)}</td><td class="n m">${fmt(lb.ENVELOPE_UNKNOWN)}</td><td class="n m">${pct(lb.WITHIN_ENVELOPE, n)}%</td></tr>`).join('') + '</tbody>';
  const e25 = A.envelope_sum_lt_25km, oc = A.other_category_lt_25km;
  const kv = [
    [T('期間（JST）', 'Window (JST)'), `${jst(A.window_start_utc)} → ${jst(A.window_end_utc)}`], [T('刻み', 'Coarse step'), `${A.coarse_step_s} s`],
    [T('候補の閾値', 'Screen threshold'), `${fmt(A.screen_km, 0)} km`], [T('高度の余裕', 'Altitude pad'), `${fmt(A.altitude_pad_km, 0)} km`],
    ['Starlink', fmt(A.n_starlink)], [T('ほかの物体（カタログ内）', 'Other objects in catalog'), fmt(A.n_other_in_catalog)],
    [T('高度が重なる物体', 'Overlapping altitude'), fmt(A.n_other_overlapping_altitude)], [T('粗い候補', 'Coarse candidates'), fmt(A.n_coarse_candidates)],
    [T('精密化の失敗', 'Refine failures'), fmt(A.n_refine_fail)], [T('同位置の重複を除外', 'Co-located removed'), fmt(A.n_colocated_removed)],
    [T('包絡線合計 P50（<25km）', 'Envelope sum P50 (<25 km)'), `${fmt(e25.p50_km, 3)} km`], [T('包絡線合計 P90', 'Envelope sum P90'), `${fmt(e25.p90_km, 3)} km`],
    [T('包絡線合計 最小', 'Envelope sum min'), `${fmt(e25.min_km, 3)} km`], [T('包絡線 ≥25km の件数', 'Envelope ≥ 25 km'), `${fmt(e25.n_env_ge_25)} / ${fmt(e25.n)}`],
    [T('相手：明るい物体', 'Partner: bright'), fmt(oc.bright)], [T('相手：宇宙ごみ', 'Partner: debris'), fmt(oc.debris)], [T('相手：ステーション', 'Partner: station'), fmt(oc.station)],
    [T('ISSとの<25km', 'ISS pairs <25 km'), fmt(A.n_iss_lt_25km)], [T('DTCが絡む<25km', 'DTC pairs <25 km'), fmt(A.n_dtc_starlink_lt_25km)],
  ];
  $('#kvAppr').innerHTML = kv.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join('');
  $('#tClose').innerHTML = th([['TCA (JST)'], [T('距離', 'Miss') + ' km', 'n'], ['Env km', 'n'], [T('ラベル', 'Label')], ['Starlink'], [T('判定', 'Class')], [T('相手', 'Other')], [T('種類', 'Type')], ['km/s', 'n']]) +
    '<tbody>' + A.closest25.map((p, k) => `<tr data-k="${k}"><td class="m">${jst(p.tca_utc, true)}</td><td class="n m">${fmt(p.miss_km, 3)}</td><td class="n m">${fmt(p.env_sum_km, 1)}</td><td class="m">${p.label}</td><td class="m">${p.star_name}</td><td>${gtag(p.star_grade)}</td><td class="m">${p.other_name}</td><td>${p.other_category}</td><td class="n m">${fmt(p.rel_speed_kms, 2)}</td></tr>`).join('') + '</tbody>';
  $$('#tClose tbody tr').forEach(tr => tr.addEventListener('click', () => jumpPair(A.closest25[+tr.dataset.k])));
  $('#tWorst').innerHTML = th([[T('名前', 'Name')], ['NORAD', 'n'], [T('判定', 'Class')], [T('誤差', 'Error') + ' km', 'n'], [T('進行方向', 'Along') + ' km', 'n'], [T('古さ', 'Age') + ' d', 'n'], [T('時刻（＋早／−遅）', 'Timing (+early/−late)') + ' s', 'n'], [T('比喩', 'Analogy')]]) +
    '<tbody>' + S.worst20.map(w => `<tr data-n="${w.norad}"><td class="m">${w.name}</td><td class="n m">${w.norad}</td><td>${gtag(w.grade)}</td><td class="n m">${fmt(w.err_km, 1)}</td><td class="n m">${fmt(w.along_km, 1)}</td><td class="n m">${fmt(w.age_days, 2)}</td><td class="n m">${(w.timing_signed_s ?? w.along_km) >= 0 ? '+' : '−'}${fmt(Math.abs(w.timing_s), 0)}</td><td>${T(anJa(w.err_km), anEn(w.err_km))}</td></tr>`).join('') + '</tbody>';
  $$('#tWorst tbody tr').forEach(tr => tr.addEventListener('click', () => focusSat(idxOf[+tr.dataset.n], 3.4)));
  const kb = b => b > 1e6 ? fmt(b / 1e6, 1) + ' MB' : fmt(b / 1e3, 0) + ' KB';
  const files = [['data/trust_latest.csv', T('全11,182機の判定（1行1機）', 'Per-object grades, one row per object'), D.files['trust_latest.csv']],
    ['data/approaches_latest.csv', T('50km未満の接近すべて', 'All approaches under 50 km'), D.files['approaches_latest.csv']],
    ['data/summary.json', T('第1段階の要約', 'Stage 1 summary'), null], ['data/approaches_summary.json', T('第2段階の要約', 'Stage 2 summary'), null]];
  $('#dl').innerHTML = files.map(([p, d, b]) => `<a href="${p}" download><span class="s">${p.endsWith('csv') ? 'CSV' : 'JSON'}${b ? ' · ' + kb(b) : ''}</span><span class="f">${p.split('/')[1]}</span><span class="d">${d}</span></a>`).join('');
  const H = D.history || [];
  $('#tHist').innerHTML = th([[T('日付（取得日 UTC）', 'Date (fetch, UTC)')], [T('取得時刻 UTC', 'Fetch UTC')], ['Starlink n', 'n'], ['TRUST %', 'n'], ['DIV+UNUS %', 'n'], ['≥25 km %', 'n'], [T('中央値', 'Median') + ' km', 'n'], ['P90 km', 'n'], ['ISS km', 'n'], [T('<25 km の組', 'pairs <25 km'), 'n'], ['OUTSIDE', 'n'], [T('最接近', 'Closest') + ' km', 'n']]) +
    '<tbody>' + H.map(h => h.missing ? `<tr class="missing"><td class="m">${h.date}</td><td class="m" colspan="11">${T('欠測：この日は記録がありません（補間しません）', 'Missing: no run on this day (never interpolated)')}${h.reason ? ' · ' + h.reason : ''}</td></tr>` : `<tr><td class="m">${h.date}</td><td class="m">${h.fetch_utc || '—'}</td><td class="n m">${fmt(h.n)}</td><td class="n m">${fmt(h.trust_pct, 1)}</td><td class="n m">${fmt(h.bad_pct, 1)}</td><td class="n m">${h.ge25_pct == null ? '—' : fmt(h.ge25_pct, 1)}</td><td class="n m">${fmt(h.p50, 3)}</td><td class="n m">${fmt(h.p90, 3)}</td><td class="n m">${fmt(h.iss, 3)}</td><td class="n m">${h.ap25 == null ? '—' : fmt(h.ap25)}</td><td class="n m">${h.outside == null ? '—' : fmt(h.outside)}</td><td class="n m">${h.closest == null ? '—' : fmt(h.closest, 3)}</td></tr>`).join('') + '</tbody>';
  const fs = D.fit_stats;
  $('#fitNote').textContent = T(`地球儀の位置は表示用の近似です（SGP4から作った軌道の当てはめ。最大ずれの中央値 ${fmt(fs.max_err_km_p50, 1)} km、99% ${fmt(fs.max_err_km_p99, 1)} km）。生のGP/SupGP要素は配布していません。`,
    `Globe positions are a display-only fit sampled from SGP4 (median worst-case deviation ${fmt(fs.max_err_km_p50, 1)} km, 99th percentile ${fmt(fs.max_err_km_p99, 1)} km). Raw GP/SupGP element sets are not redistributed.`);
  $('#rMeta').textContent = `${T('生成', 'Generated')} ${S.generated_jst} · ${T('取得', 'Fetched')} ${V.snap_jst} · ${T('接近', 'Approaches')} ${A.generated_jst}`;
  $('#footMeta').innerHTML = `OpenSatTrust · ${T('スナップショット', 'snapshot')} ${V.snap_jst}<br>${T('第1段階', 'Stage 1')} ${S.generated_jst} · ${T('第2段階', 'Stage 2')} ${A.generated_jst}<br>${T('データ', 'Data')}: CelesTrak GP / SupGP · celestrak.org`;
}
// files sizes for downloads come from the build step
D.files = D.files || {};

function chartBase(cv, h = 340) {
  const f = fitCanvas(cv, h); if (!f) return null; f.ctx.clearRect(0, 0, f.w, f.h);
  f.ctx.font = '10px "JetBrains Mono", monospace'; return f;
}
function drawCharts() {
  if (root.dataset.mode !== 'research') return;
  // histogram
  const hc = $('#cHist'), f = chartBase(hc); if (!f) return;
  { const { ctx, w, h } = f, m = { l: 44, r: 12, t: 16, b: 34 }, pw = w - m.l - m.r, ph = h - m.t - m.b;
    const lo = -1.5, hi = 4.1, bw = 0.1, nb = Math.round((hi - lo) / bw), bins = Array.from({ length: nb }, () => [0, 0, 0, 0, 0]);
    for (let i = 0; i < N; i++) if (isStar(i)) { const b = Math.min(nb - 1, Math.max(0, Math.floor((Math.log10(Math.max(X.err[i], 0.03)) - lo) / bw))); bins[b][X.g[i]]++; }
    const mx = Math.max(...bins.map(b => b.reduce((a, c) => a + c, 0)));
    const xs = v => m.l + (v - lo) / (hi - lo) * pw, ys = v => m.t + ph - v / mx * ph;
    ctx.strokeStyle = 'rgba(241,233,216,.07)'; ctx.fillStyle = 'rgba(138,144,160,1)';
    for (let k = 0; k <= mx; k += 200) { ctx.beginPath(); ctx.moveTo(m.l, ys(k)); ctx.lineTo(w - m.r, ys(k)); ctx.stroke(); ctx.textAlign = 'right'; ctx.fillText(fmt(k), m.l - 6, ys(k) + 3); }
    bins.forEach((b, j) => { let acc = 0; b.forEach((c, g) => { if (!c) return; ctx.fillStyle = CLASS_COLORS[g]; ctx.globalAlpha = .9; ctx.fillRect(xs(lo + j * bw) + 0.5, ys(acc + c), pw / nb - 1, ys(acc) - ys(acc + c)); acc += c; }); });
    ctx.globalAlpha = 1; ctx.textAlign = 'center'; ctx.fillStyle = 'rgba(138,144,160,1)';
    [0.1, 1, 10, 100, 1000, 10000].forEach(v => { const x = xs(Math.log10(v)); ctx.fillText(v >= 1000 ? fmt(v / 1000) + 'k' : String(v), x, h - m.b + 16); ctx.fillRect(x, h - m.b, 1, 4); });
    ctx.fillText(T('ずれ（km、対数）', 'error (km, log)'), m.l + pw / 2, h - 4);
    [[5, 'TRUST ≤ 5', 0], [25, '25', 14], [100, '100', 28]].forEach(([v, l, dy]) => { const x = xs(Math.log10(v)); ctx.strokeStyle = 'rgba(255,181,71,.55)'; ctx.setLineDash([3, 4]); ctx.beginPath(); ctx.moveTo(x, m.t); ctx.lineTo(x, h - m.b); ctx.stroke(); ctx.setLineDash([]); ctx.fillStyle = '#ffb547'; ctx.textAlign = 'left'; ctx.fillText(l + ' km', x + 4, m.t + 8 + dy); });
  }
  const sc = $('#cScatter'), f2 = chartBase(sc); if (!f2) return;
  { const { ctx, w, h } = f2, m = { l: 44, r: 12, t: 16, b: 34 }, pw = w - m.l - m.r, ph = h - m.t - m.b;
    const x0 = -1, x1 = 11, y0 = -1.5, y1 = 4.1;
    const xs = v => m.l + (v - x0) / (x1 - x0) * pw, ys = v => m.t + ph - (v - y0) / (y1 - y0) * ph;
    ctx.fillStyle = 'rgba(138,144,160,1)'; ctx.strokeStyle = 'rgba(241,233,216,.07)';
    [0.1, 1, 10, 100, 1000, 10000].forEach(v => { const y = ys(Math.log10(v)); ctx.beginPath(); ctx.moveTo(m.l, y); ctx.lineTo(w - m.r, y); ctx.stroke(); ctx.textAlign = 'right'; ctx.fillText(v >= 1000 ? fmt(v / 1000) + 'k' : String(v), m.l - 6, y + 3); });
    for (let d = 0; d <= 10; d += 2) { ctx.textAlign = 'center'; ctx.fillText(String(d), xs(d), h - m.b + 16); }
    ctx.fillText(T('公開データの古さ（日）', 'age of public GP (days)'), m.l + pw / 2, h - 4);
    for (const g of [0, 1, 2, 3, 4]) { ctx.fillStyle = CLASS_COLORS[g]; ctx.globalAlpha = g === 0 ? .35 : .6;
      for (let i = 0; i < N; i++) if (X.g[i] === g) ctx.fillRect(xs(X.age[i]) - 1, ys(Math.log10(Math.max(X.err[i], 0.03))) - 1, 2, 2); }
    ctx.globalAlpha = 1;
    // inlier P90 envelope steps
    const env = S.envelope_inliers_err_lt_25km, edges = { '0–3h': [0, .125], '3–12h': [.125, .5], '12–24h': [.5, 1], '1–2d': [1, 2], '2–4d': [2, 4] };
    ctx.strokeStyle = '#f1e9d8'; ctx.lineWidth = 1.5; ctx.beginPath(); let first = true;
    for (const [k, [a, b]] of Object.entries(edges)) { const p = env[k] && env[k].p90_km; if (p == null) continue; const y = ys(Math.log10(p)); if (first) { ctx.moveTo(xs(a), y); first = false; } else ctx.lineTo(xs(a), y); ctx.lineTo(xs(b), y); }
    ctx.stroke(); ctx.lineWidth = 1; ctx.fillStyle = '#f1e9d8'; ctx.textAlign = 'left'; ctx.fillText(T('包絡線（P90）', 'envelope (P90)'), xs(4.1), ys(Math.log10(22)) + 3);
  }
}

// ---------- reveal ----------
let ro;
function observeReveal() {
  if (!ro) ro = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); ro.unobserve(e.target); } }), { threshold: 0.18 });
  $$('.rv:not(.in)').forEach(el => ro.observe(el));
}
function setupReveal() {
  $$('.sec-head, .stats, .lost-grid, .why, .honest, .to-research, .fc-row, .dots-fig').forEach(el => el.classList.add('rv'));
  observeReveal();
  const lo = new IntersectionObserver(es => es.forEach(e => e.target.classList.toggle('on', e.isIntersecting || e.boundingClientRect.top < 0)), { rootMargin: '0px 0px -35% 0px' });
  $$('.log-step').forEach(el => lo.observe(el));
  new IntersectionObserver(es => es.forEach(e => { scopeVisible = e.isIntersecting; if (e.isIntersecting) drawScope(); }), { threshold: 0 }).observe($('#scope'));
  let dotsDone = false;
  new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting && !dotsDone) { dotsDone = true; animateDots(); } }), { threshold: 0.2 }).observe($('#dots'));
}

function renderDynamic() {
  renderLegend(); renderRanks(); renderResearch();
  if (!$('#card').hidden) showCard(+$('#card').dataset.i);
  drawDots(true); drawScope(); drawCharts();
  if (globe) clearMission();
}

// ---------- boot ----------
if (url.searchParams.get('og')) root.classList.add('og');
bind();
const L0 = url.searchParams.get('lang'); root.lang = L0 === 'en' ? 'en' : 'ja';
$$('[data-set-lang]').forEach(b => b.setAttribute('aria-pressed', b.dataset.setLang === root.lang));
renderDynamic();
loadOrbits().then(() => { initGlobe(); renderLegend(); $('.hero').classList.add('ready'); }).catch(e => console.warn('orbits failed', e));
setupReveal();
const M0 = url.searchParams.get('mode'); if (M0 === 'research') setMode('research', false);
if (!reduced) requestAnimationFrame(scopeLoop);
let rz; addEventListener('resize', () => { clearTimeout(rz); rz = setTimeout(() => { drawDots(true); drawScope(); drawCharts(); }, 150); });
document.fonts && document.fonts.ready.then(() => { drawScope(); drawDots(true); drawCharts(); });
window.__ost = { globe: () => globe, V, focusSat, jumpPair, idxOf };
