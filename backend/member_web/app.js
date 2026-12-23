/* Member web app: phone-first, installable, white-labelled from /api/config. No build step. */
'use strict';

const S = { token: localStorage.getItem('m_token'), user: null, cfg: {} };
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const app = () => $('#app');

// ------------------------------------------------------------------ helpers ---------------------------------------------------
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const money = n => (S.cfg.currency_symbol || '₹') + Number(n || 0).toLocaleString('en-IN');
const label = s => { s = String(s ?? '').replace(/_/g, ' '); return s ? s[0].toUpperCase() + s.slice(1) : s; };
const first = n => String(n || '').split(' ')[0];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const parseDay = s => { const [y, m, d] = String(s).slice(0, 10).split('-').map(Number); return new Date(y, m - 1, d); };
const niceDate = s => { if (!s) return ''; const d = parseDay(s); return `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}`; };
const todayISO = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };
const waLink = (phone, text = '') => `https://wa.me/${String(phone).replace(/\D/g, '')}${text ? '?text=' + encodeURIComponent(text) : ''}`;
const TONE = { green: 'green', present: 'green', closed: 'green', paid: 'green', approved: 'green', amber: 'amber', late: 'amber', contacted: 'amber', in_progress: 'amber', pending: 'amber', red: 'red', absent: 'red', lost: 'red', failed: 'red', hot: 'red', warm: 'amber' };
const pill = (t, tone) => `<span class="pill ${tone || TONE[t] || ''}">${esc(label(t))}</span>`;
const AV = ['#1F3864', '#0B6E4F', '#6e358e', '#B5452D', '#1C6E8C', '#895900', '#355C7D', '#6C5B7B'];
const avatar = (name, cls = '') => { const n = String(name || '?'); let h = 0; for (const c of n) h = (h * 31 + c.charCodeAt(0)) % 997; return `<div class="av ${cls}" style="background:${AV[h % AV.length]}">${esc(n[0] || '?')}</div>`; };
const I = {
  home: '<path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z"/>',
  users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.5 3.4-5.5 6.5-5.5s5.7 2 6.5 5.5"/><circle cx="17" cy="9" r="2.6"/><path d="M16.5 14.6c2.4.2 4.2 1.9 4.9 4.9"/>',
  hand: '<path d="m11 17 2 2a1 1 0 0 0 1.4 0l5.3-5.3a2 2 0 0 0 0-2.8L15 6.2a2 2 0 0 0-2.8 0L11 7.4"/><path d="m13 5-1.6-1.6a2 2 0 0 0-2.8 0L4.3 7.7a2 2 0 0 0 0 2.8L11 17"/><path d="m8 12 2-2"/>',
  cal: '<rect x="3" y="4.5" width="18" height="16.5" rx="3"/><path d="M3 9.5h18M8 2.5v4M16 2.5v4"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c1-4 4.3-6 8-6s7 2 8 6"/>',
  bell: '<path d="M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15z"/><path d="M10 20.5a2.2 2.2 0 0 0 4 0"/>',
  send: '<path d="M21 3 10 14"/><path d="m21 3-7 18-4-7-7-4z"/>',
  rupee: '<path d="M6 4h12M6 8.5h12M9 4c4.5 0 6 2 6 4.5S13.5 13 9 13h-1l7 7"/>',
  coffee: '<path d="M4 9h13v5a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5z"/><path d="M17 10h1.5a2.5 2.5 0 0 1 0 5H17M8 3v3M12 3v3"/>',
  qr: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><path d="M14 14h3v3h-3zM20 14v.01M14 20h.01M17 20h4v-3"/>',
  phone: '<path d="M5 3h3.5l2 5-2.5 1.5a11 11 0 0 0 6.5 6.5L16 13.5l5 2V19a2 2 0 0 1-2 2A16 16 0 0 1 3 5a2 2 0 0 1 2-2z"/>',
  chat: '<path d="M20 12a8 8 0 0 1-11.6 7.1L4 20.5l1.4-4.2A8 8 0 1 1 20 12z"/>',
  chev: '<path d="m9 5 7 7-7 7"/>',
  back: '<path d="m15 5-7 7 7 7"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  card: '<rect x="2.5" y="5" width="19" height="14" rx="2.5"/><path d="M2.5 10h19M6 15h4"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="m13.5 6.5 4 4"/>',
  out: '<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 16l-4-4 4-4M6 12h10"/>',
  check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  inbox: '<path d="M3 13h5l1.5 3h5L16 13h5"/><path d="M5.5 5h13L21 13v6a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-6z"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .8-1 1.5V14M12 17.5v.01"/>',
  shield: '<path d="M12 3 4.5 6v6c0 4.5 3.2 7.8 7.5 9 4.3-1.2 7.5-4.5 7.5-9V6z"/>',
  trend: '<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
  lead: '<path d="M4 4h16v12H8l-4 4z"/><path d="M8 9h8M8 12h5"/>',
  share: '<circle cx="18" cy="5" r="2.5"/><circle cx="6" cy="12" r="2.5"/><circle cx="18" cy="19" r="2.5"/><path d="m8.2 10.8 7.6-4.4M8.2 13.2l7.6 4.4"/>',
  star: '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/>',
  download: '<path d="M12 3v12M7 10l5 5 5-5"/><path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/>',
  web: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.5 3.5 5.5 3.5 9s-1 6.5-3.5 9c-2.5-2.5-3.5-5.5-3.5-9s1-6.5 3.5-9z"/>',
};
const icon = (n, cls = 'i') => `<svg class="${cls}" viewBox="0 0 24 24">${I[n]}</svg>`;

// GET responses are kept for a minute so moving between tabs is instant. Any change (POST/PATCH/...) clears them,
// and so does coming back to the app after a while, so members never act on old data.
const CACHE = new Map(), CACHE_MS = 60000;
const STALE = new Error('stale');   // a page's data arrived after the member had already moved to another page
let GEN = 0;                        // bumped on every navigation
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') CACHE.clear(); });

function api(path, { method = 'GET', body, fresh = false } = {}) {
  if (method !== 'GET') {
    CACHE.clear();
    return request(path, method, body).finally(() => CACHE.clear());
  }
  const gen = GEN;
  let hit = CACHE.get(path);
  if (!hit || fresh || Date.now() - hit.t > CACHE_MS) {
    hit = { t: Date.now(), p: request(path, method) };
    CACHE.set(path, hit);
    hit.p.catch(() => CACHE.delete(path));
  }
  return hit.p.then(v => { if (gen !== GEN) throw STALE; return v; });
}
const prefetch = (...paths) => (window.requestIdleCallback || setTimeout)(() => paths.forEach(p => api(p).catch(() => {})));

async function request(path, method, body) {
  const headers = { Accept: 'application/json' };
  if (S.token) headers.Authorization = 'Bearer ' + S.token;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  let r;
  try { r = await fetch(path, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined }); }
  catch (e) { throw new Error('No internet connection. Please try again.'); }
  const data = await r.json().catch(() => ({}));
  if (r.status === 401 && S.token) { logout(); throw new Error('Please log in again.'); }
  if (!r.ok) throw new Error(data.error || 'Something went wrong');
  return data;
}
function toast(msg, err = false) {
  const d = document.createElement('div'); d.textContent = msg; if (err) d.className = 'err';
  $('#toast').appendChild(d); setTimeout(() => d.remove(), 3200);
}
async function run(fn, ok) { try { const r = await fn(); if (ok) toast(ok); return r; } catch (e) { if (e !== STALE) toast(e.message, true); throw e; } }

// Bottom sheets. The phone's back button (and Esc) closes the sheet instead of leaving the page.
let sheetOpen = false;
function dropSheet() { sheetOpen = false; $('#sheet-root').innerHTML = ''; stopCamera(); }
function closeSheet() {
  if (!sheetOpen) return;
  dropSheet();
  // Remove the history entry the sheet added, unless another sheet opened straight away and reuses it.
  setTimeout(() => { if (!sheetOpen && history.state?.sheet) history.back(); }, 0);
}
window.addEventListener('popstate', () => { if (sheetOpen) dropSheet(); });
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeSheet(); });

function sheet(html, onMount) {
  const root = $('#sheet-root');
  if (!history.state?.sheet) history.pushState({ sheet: true }, '');
  sheetOpen = true;
  root.innerHTML = `<div class="sheet-bg"><div class="sheet" role="dialog" aria-modal="true"><div class="grab"></div>${html}</div></div>`;
  $('.sheet-bg', root).addEventListener('mousedown', e => { if (e.target.classList.contains('sheet-bg')) closeSheet(); });
  onMount && onMount($('.sheet', root), closeSheet);
  return closeSheet;
}
const field = (lbl, inner) => `<div class="field"><label>${esc(lbl)}</label>${inner}</div>`;
const loading = () => '<div class="pad">' + '<div class="skeleton"></div>'.repeat(4) + '</div>';
const empty = (text, ic = 'inbox') => `<div class="empty">${icon(ic)}<div>${esc(text)}</div></div>`;
const bar = (title, back) => `<div class="bar">${back ? `<button class="back" onclick="history.back()">${icon('back')}</button>` : ''}<h2>${esc(title)}</h2></div>`;

function theme() {
  const r = document.documentElement.style;
  if (S.cfg.primary_color) r.setProperty('--brand', S.cfg.primary_color);
  if (S.cfg.accent_color) r.setProperty('--accent', S.cfg.accent_color);
  if (S.cfg.primary_color) r.setProperty('--brand-2', `color-mix(in srgb, ${S.cfg.primary_color} 55%, #050a18)`);
  document.title = S.cfg.brand_name || 'Members';
  $('meta[name=theme-color]')?.setAttribute('content', S.cfg.primary_color || '#1F3864');
}
const logo = (cls = '') => S.cfg.logo_url ? `<img class="${cls}" src="${esc(S.cfg.logo_url)}" alt="">` : esc((S.cfg.brand_name || 'N')[0]);

// ------------------------------------------------------------------ install the app
// Chrome, Edge and Android offer an install prompt we can trigger from our own button. iPhone Safari has no prompt,
// so there the button explains "Share > Add to Home Screen". The button is hidden once the app is installed.
let installEvt = null;
const standalone = () => matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
const isIOS = () => /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
const canInstall = () => !standalone() && (!!installEvt || isIOS());
const installBtn = (cls = 'btn light') => `<button type="button" class="${cls}" data-install${canInstall() ? '' : ' hidden'}>${icon('download')} Install the app</button>`;
const refreshInstall = () => $$('[data-install]').forEach(b => { b.hidden = !canInstall(); });
window.addEventListener('beforeinstallprompt', e => { e.preventDefault(); installEvt = e; refreshInstall(); });
window.addEventListener('appinstalled', () => { installEvt = null; refreshInstall(); toast('App installed'); });
document.addEventListener('click', e => { if (e.target.closest('[data-install]')) installApp(); });

async function installApp() {
  if (installEvt) {
    const e = installEvt; installEvt = null;   // a prompt can only be shown once
    e.prompt();
    try { await e.userChoice; } catch (_) {}
    return refreshInstall();
  }
  if (isIOS()) sheet(`<h3>Install the app</h3>
    <ol class="steps"><li>Tap the <b>Share</b> button ${icon('share')} in Safari's toolbar.</li>
      <li>Scroll down and tap <b>Add to Home Screen</b>.</li><li>Tap <b>Add</b>. ${esc(S.cfg.brand_name || 'The app')} now opens from your home screen.</li></ol>
    <p style="color:var(--muted);font-size:13px">On iPhone this works in Safari. If you opened this link in another app, open it in Safari first.</p>
    <button class="btn" id="ok">Got it</button>`, (el, close) => { $('#ok', el).onclick = close; });
}

// ------------------------------------------------------------------ login
function logout() {
  S.token = null; S.user = null; localStorage.removeItem('m_token'); CACHE.clear();
  location.hash = ''; render();
}

function loginView() {
  app().innerHTML = `<div class="login">
    <div class="top"><div class="logo">${logo()}</div><h1>${esc(S.cfg.brand_name)}</h1><p>${esc(S.cfg.tagline || '')}</p></div>
    <div class="box" id="lbox"></div>
    <div class="install">${installBtn('btn out')}</div>
    <div class="foot">Not a member yet?<br><a href="/join"><b>Apply to join</b></a> &nbsp;·&nbsp; <a href="/visit"><b>Visit a meeting</b></a></div></div>`;
  if (S.cfg.otp_login && localStorage.getItem('m_login') === 'otp') phoneStep(); else passwordStep();
}

async function finishLogin(token) {
  S.token = token; localStorage.setItem('m_token', token);
  S.user = await api('/api/me');
  location.hash = '#home'; render();
}


function passwordStep(prefill = '') {
  $('#lbox').innerHTML = `<h2>Member login</h2><p>Use the mobile number registered with your chapter and the password your chapter admin gave you.</p>
    <form id="pf"><div class="phone"><span>+91</span><input id="ph" inputmode="numeric" autocomplete="username" maxlength="10" placeholder="98765 43210" value="${esc(prefill)}"></div>
    <div class="phone pw"><input id="pw" type="password" autocomplete="current-password" placeholder="Password"><button type="button" class="show" id="sh" aria-label="Show password">Show</button></div>
    <button class="btn" id="go">Log in</button></form>
    ${S.cfg.otp_login ? '<button class="link-btn" id="otp">Get a login code by SMS instead</button>' : ''}
    <p class="hint">No password yet? Ask your chapter admin or president to give you an app login.</p>`;
  $('#ph').focus();
  $('#sh').onclick = () => { const p = $('#pw'); p.type = p.type === 'password' ? 'text' : 'password'; $('#sh').textContent = p.type === 'password' ? 'Show' : 'Hide'; };
  if ($('#otp')) $('#otp').onclick = () => { localStorage.setItem('m_login', 'otp'); phoneStep($('#ph').value.replace(/\D/g, '')); };
  $('#pf').onsubmit = async e => {
    e.preventDefault();
    const phone = $('#ph').value.replace(/\D/g, '').slice(-10), password = $('#pw').value;
    if (phone.length !== 10) return toast('Enter your 10-digit mobile number', true);
    if (!password) return toast('Enter your password', true);
    $('#go').disabled = true;
    try { const r = await run(() => api('/api/auth/password-login', { method: 'POST', body: { phone, password } })); await finishLogin(r.token); }
    catch (err) { $('#go').disabled = false; }
  };
}

function phoneStep(prefill = '') {
  $('#lbox').innerHTML = `<h2>Member login</h2><p>Enter the mobile number registered with your chapter.</p>
    <form id="pf"><div class="phone"><span>+91</span><input id="ph" inputmode="numeric" autocomplete="tel" maxlength="10" placeholder="98765 43210" value="${esc(prefill)}"></div>
    <button class="btn" id="go">Send login code</button></form>
    <button class="link-btn" id="usepw">Log in with a password instead</button>`;
  $('#ph').focus();
  $('#usepw').onclick = () => { localStorage.setItem('m_login', 'password'); passwordStep($('#ph').value.replace(/\D/g, '')); };
  $('#pf').onsubmit = async e => {
    e.preventDefault();
    const phone = $('#ph').value.replace(/\D/g, '');
    if (phone.length !== 10) return toast('Enter your 10-digit mobile number', true);
    $('#go').disabled = true;
    try { const r = await run(() => api('/api/auth/otp/request', { method: 'POST', body: { phone } })); codeStep(phone, r.dev_otp); }
    catch (e) { $('#go').disabled = false; }
  };
}

function codeStep(phone, devCode) {
  $('#lbox').innerHTML = `<h2>Enter the code</h2><p>We sent a 6-digit code by SMS to +91 ${esc(phone)}.</p>
    ${devCode ? `<div class="devnote">Demo mode: your code is <b>${esc(devCode)}</b> (filled in for you)</div>` : ''}
    <form id="cf"><div class="otp">${'<input inputmode="numeric" maxlength="1" autocomplete="one-time-code">'.repeat(6)}</div>
    <button class="btn" id="go">Log in</button></form>
    <button class="link-btn" id="chg">Change number</button>`;
  const boxes = $$('.otp input');
  boxes.forEach((b, i) => {
    b.oninput = () => {
      const v = b.value.replace(/\D/g, '');
      if (v.length > 1) { v.split('').slice(0, 6).forEach((d, j) => { if (boxes[j]) boxes[j].value = d; }); boxes[Math.min(5, v.length - 1)].focus(); return; }
      b.value = v; if (v && boxes[i + 1]) boxes[i + 1].focus();
      if (boxes.every(x => x.value)) $('#cf').requestSubmit();
    };
    b.onkeydown = e => { if (e.key === 'Backspace' && !b.value && boxes[i - 1]) boxes[i - 1].focus(); };
  });
  if (devCode) devCode.split('').forEach((d, j) => (boxes[j].value = d)); else boxes[0].focus();
  $('#chg').onclick = () => phoneStep(phone);
  $('#cf').onsubmit = async e => {
    e.preventDefault();
    const code = boxes.map(b => b.value).join('');
    if (code.length !== 6) return toast('Enter all 6 digits', true);
    $('#go').disabled = true;
    try {
      const r = await run(() => api('/api/auth/otp/verify', { method: 'POST', body: { phone, code } }));
      await finishLogin(r.token);
    } catch (e) { $('#go').disabled = false; }
  };
}

// ------------------------------------------------------------------ shell & router
const TABS = [['home', 'Home', 'home'], ['members', 'Members', 'users'], ['referrals', 'Referrals', 'hand'], ['meetings', 'Meetings', 'cal'], ['profile', 'Profile', 'user']];
const TAB_OF = { member: 'members', chapter: 'members', payments: 'profile', notifications: 'home', edit: 'profile', password: 'profile', roi: 'home', leads: 'profile', programme: 'home' };

function render() {
  theme();
  GEN++;
  if (sheetOpen) dropSheet();
  if (!S.token || !S.user) return loginView();
  const [page, arg] = (location.hash.slice(1) || 'home').split('/');
  const tab = TAB_OF[page] || page;
  // The tab bar is built once and kept; only the page area is replaced.
  if (!$('.tabs', app())) {
    app().innerHTML = `<div id="view"></div>
      <div class="tabs"><nav aria-label="Main">${TABS.map(([k, l, ic]) => `<a href="#${k}" data-tab="${k}">${icon(ic)}${l}</a>`).join('')}</nav></div>`;
  }
  $$('[data-tab]').forEach(a => { a.classList.toggle('on', a.dataset.tab === tab); a.toggleAttribute('aria-current', a.dataset.tab === tab); });
  // A new element per visit: a slow page that finishes late writes into a detached element, never over the current page.
  const view = document.createElement('div');
  view.id = 'view';
  $('#view').replaceWith(view);
  const slow = setTimeout(() => { if (!view.childElementCount) view.innerHTML = loading(); }, 120);
  window.scrollTo(0, 0);
  (PAGES[page] || PAGES.home)(view, arg)
    .catch(e => { if (e !== STALE && view.isConnected) view.innerHTML = bar('Something went wrong') + `<div class="pad">${empty(e.message)}<button class="btn" onclick="render()">Try again</button></div>`; })
    .finally(() => clearTimeout(slow));
}
window.addEventListener('hashchange', render);
window.addEventListener('unhandledrejection', e => { if (e.reason === STALE) e.preventDefault(); });
window.render = render;

const PAGES = {};

// ------------------------------------------------------------------ home
PAGES.home = async view => {
  const [d, me, pg] = await Promise.all([api('/api/me/dashboard'), api('/api/me'),
    api('/api/me/programme').catch(e => { if (e === STALE) throw e; return null; })]);
  S.user = me;
  const s = d.stats, colour = s.score_colour;
  const tone = { green: ['var(--ok)', 'Great going'], amber: ['var(--warn)', 'Room to grow'], red: ['var(--bad)', 'Needs attention'] }[colour];
  const C = 2 * Math.PI * 33, dash = (s.score / 100) * C;
  const nm = d.next_meeting, isToday = nm && nm.meeting_date === todayISO();
  const memb = d.membership_expires == null ? 'Membership fee not received yet' : d.membership_days_left < 0 ? 'Your membership has expired' : d.membership_days_left <= 30 ? `Membership ends in ${d.membership_days_left} days` : null;
  view.innerHTML = `<div class="hero"><div class="row1"><div class="brand">${S.cfg.logo_url ? logo() : ''}<span>${esc(S.cfg.brand_name)}</span></div>
      <a class="icon-btn" href="#notifications">${icon('bell')}${d.unread_notifications ? '<span class="dot"></span>' : ''}</a></div>
      <h1>Hello, ${esc(first(me.name))}</h1><p>${esc(me.chapter || '')} · ${esc(me.category || '')}</p></div>
    <div class="pad lift">
      <div class="card score"><div class="ring"><svg viewBox="0 0 78 78"><circle cx="39" cy="39" r="33" style="stroke:var(--soft)" stroke-width="8" fill="none"/>
        <circle cx="39" cy="39" r="33" style="stroke:${tone[0]};stroke-dasharray:0 ${C}" stroke-width="8" fill="none" stroke-linecap="round" data-dash="${dash} ${C}"/></svg><b style="color:${tone[0]}">${s.score}</b></div>
        <div><h3>Your member score</h3><div class="tag" style="color:${tone[0]}">${tone[1]}</div><small>Attendance, referrals, one-to-ones and closed business · last 90 days</small></div></div>
      ${programmeCard(pg)}
      ${roiCard(d.roi)}
      ${d.new_enquiries ? `<a class="card banner brand-bg" href="#leads"><div class="ic">${icon('lead')}</div><div class="txt"><b>${d.new_enquiries} new customer ${d.new_enquiries === 1 ? 'enquiry' : 'enquiries'}</b><span>From the website directory. Call them back today.</span></div>${icon('chev', 'i chev')}</a>` : ''}
      ${memb ? `<a class="card banner warn-bg" href="#payments"><div class="ic">${icon('card')}</div><div class="txt"><b>${esc(memb)}</b><span>Tap to pay ${money(me.membership_fee ?? S.cfg.annual_fee)}</span></div>${icon('chev', 'i chev')}</a>` : ''}
      ${nm ? `<div class="card banner brand-bg ${isToday ? 'today' : ''}"><div class="ic">${icon('cal')}</div><div class="txt"><b>${isToday ? 'Meeting today' : 'Next meeting'} · ${esc(niceDate(nm.meeting_date))}</b><span>Starts ${esc(nm.start_time)}</span></div>
        <button class="btn sm" id="ci">${icon('qr')} Check in</button></div>` : ''}
      <div class="section-t"><h3>Quick actions</h3></div>
      <div class="actions">
        <button class="action" data-a="ref"><span class="ic">${icon('send')}</span>Give referral</button>
        <button class="action" data-a="tyfcb"><span class="ic">${icon('rupee')}</span>Business closed</button>
        <button class="action" data-a="o2o"><span class="ic">${icon('coffee')}</span>One-to-one</button>
        <button class="action" data-a="ci"><span class="ic">${icon('qr')}</span>Check in</button></div>
      ${me.chapter ? `<a class="card banner chapter-card" href="#chapter"><div class="ic">${icon('users')}</div><div class="txt"><b>${esc(me.chapter)} chapter</b><span>About the chapter, leaders, members and meetings</span></div>${icon('chev', 'i chev')}</a>` : ''}
      <div class="section-t"><h3>Your last 90 days</h3></div>
      <div class="tiles">
        <div class="tile"><b>${s.referrals_given}</b><span>Referrals given</span></div>
        <div class="tile"><b>${s.referrals_received}</b><span>Referrals received</span></div>
        <div class="tile"><b>${money(s.tyfcb_generated)}</b><span>Business you generated</span></div>
        <div class="tile"><b>${money(s.tyfcb_received)}</b><span>Business you received</span></div>
        <div class="tile"><b>${s.one_to_ones}</b><span>One-to-ones</span></div>
        <div class="tile"><b>${s.attendance_rate == null ? '–' : Math.round(s.attendance_rate * 100) + '%'}</b><span>Attendance</span></div></div>
      <div class="section-t"><h3>Members you inducted</h3><span>${d.inductions || 0} till date</span></div>
      ${d.inductions_before ? `<div class="card"><small>${d.inductions_before} before the platform${d.inducted.length ? ', plus the members below' : ''}.</small></div>` : ''}
      ${d.inducted.length ? `<div class="list">${d.inducted.map(x => `<div class="item">${avatar(x.name)}<div class="main"><b>${esc(x.name)}</b><span>${x.inducted_on ? 'Joined ' + esc(niceDate(x.inducted_on)) : 'Member'}</span></div></div>`).join('')}</div>`
        : d.inductions ? '' : '<div class="card"><small>No inductions yet. Invite a business owner to the next meeting: when they join, the chapter records you as the member who inducted them.</small></div>'}
    </div>`;
  if ($('#ci')) $('#ci').onclick = checkInSheet;
  $$('[data-a]', view).forEach(b => (b.onclick = () => ({ ref: () => referralSheet(), tyfcb: () => tyfcbSheet(), o2o: () => oneToOneSheet(), ci: checkInSheet })[b.dataset.a]()));
  requestAnimationFrame(() => requestAnimationFrame(() => $$('[data-dash]', view).forEach(c => (c.style.strokeDasharray = c.dataset.dash))));
  // Warm up the other tabs while the member reads Home, so they open instantly.
  prefetch('/api/referrals?box=received', '/api/meetings',
    `/api/members?scope=${sessionStorage.getItem('scope') || 'chapter'}&q=${encodeURIComponent(sessionStorage.getItem('mq') || '')}`);
};

// ------------------------------------------------------------------ return on membership
function roiCard(r) {
  if (!r) return '';
  const big = r.multiple != null && r.business_received > 0;
  return `<a class="card roi" href="#roi"><div class="roi-top"><span>Your return on membership</span>${icon('chev', 'i chev')}</div>
    ${big ? `<div class="roi-x">${r.multiple}x</div><div class="roi-sub">${money(r.business_received)} of business received for ${money(r.fees_paid)} in fees</div>`
      : `<div class="roi-sub" style="margin-top:6px">No closed business logged yet. When a member's referral wins you work, log it under <b>Business closed</b> and it shows here.</div>`}</a>`;
}

PAGES.roi = async view => {
  const r = await api('/api/me/roi');
  const months = (r.by_month || []).slice().reverse(), max = Math.max(1, ...months.map(m => m.amount));
  const share = `I've received ${money(r.business_received)} of business through ${S.cfg.brand_name}` + (r.multiple ? ` — ${r.multiple}x my membership fee!` : '!');
  view.innerHTML = bar('My return', true) + `<div class="pad">
    <div class="card roi" style="cursor:default"><div class="roi-top"><span>Member since ${esc(niceDate(r.member_since))}</span></div>
      <div class="roi-x">${r.multiple != null ? r.multiple + 'x' : '–'}</div>
      <div class="roi-sub">${money(r.business_received)} received for ${money(r.fees_paid)} in fees</div></div>
    <div class="tiles">
      <div class="tile"><b>${money(r.business_received)}</b><span>Business you received</span></div>
      <div class="tile"><b>${money(r.business_generated)}</b><span>Business you gave others</span></div>
      <div class="tile"><b>${r.deals_closed}</b><span>Deals closed</span></div>
      <div class="tile"><b>${r.referrals_received}</b><span>Referrals received</span></div>
      <div class="tile"><b>${r.enquiries}</b><span>Website enquiries</span></div>
      <div class="tile"><b>${r.enquiries_won}</b><span>Enquiries won</span></div></div>
    ${months.length ? `<div class="section-t"><h3>Business received by month</h3></div><div class="card"><div class="mbars">${months.map(m => `<div><em>${money(m.amount)}</em><i style="height:${Math.max(4, Math.round(m.amount / max * 110))}px"></i><span>${MONTHS[+m.month.slice(5) - 1]}</span></div>`).join('')}</div></div>` : ''}
    ${r.top_givers.length ? `<div class="section-t"><h3>Who sent you business</h3></div><div class="list">${r.top_givers.map(g => `<div class="item" style="cursor:default">${avatar(g.name)}<div class="main"><b>${esc(g.name)}</b></div><b>${money(g.amount)}</b></div>`).join('')}</div>` : ''}
    ${r.business_received ? `<a class="btn light" target="_blank" href="https://wa.me/?text=${encodeURIComponent(share)}">${icon('share')} Share on WhatsApp</a>` : ''}</div>`;
};


// ------------------------------------------------------------------ Udyamini (women) & Yuva (youth) programme
const PNAME = { udyamini: 'Udyamini', yuva: 'Yuva' };
const RESULT = { loan: 'Loan received', order: 'Big order won', hire: 'Hired someone', business_started: 'Started my business', job: 'Got a job', internship: 'Internship', training: 'Finished a training', other: 'Other' };
function programmeCard(pg) {
  if (!pg) return '';
  if (pg.programme === 'business') {
    if (!pg.mentees.length) return '';
    return `<a class="card banner brand-bg" href="#programme"><div class="ic">${icon('star')}</div><div class="txt"><b>You mentor ${pg.mentees.length === 1 ? esc(first(pg.mentees[0].name)) : pg.mentees.length + ' members'}</b>
      <span>Udyamini / Yuva · plan a one-to-one this week</span></div>${icon('chev', 'i chev')}</a>`;
  }
  return `<a class="card banner prog-${pg.programme}" href="#programme"><div class="ic">${icon('star')}</div><div class="txt"><b>${PNAME[pg.programme]} programme</b>
    <span>${pg.mentor ? 'Mentor: ' + esc(pg.mentor.name) : 'Your mentor will be assigned soon'}</span></div>${icon('chev', 'i chev')}</a>`;
}

PAGES.programme = async view => {
  const pg = await api('/api/me/programme');
  const mentees = pg.mentees.length ? `<div class="section-t"><h3>Members you mentor</h3></div><div class="list">${pg.mentees.map(m => `<div class="item" style="cursor:default">${avatar(m.name)}
      <div class="main"><b>${esc(m.name)}</b><span>${esc(m.business_name || '')} · ${esc(PNAME[m.programme] || '')}</span></div>
      <a class="btn sm out" target="_blank" href="${waLink(m.phone, `Hi ${first(m.name)}, shall we meet for a one-to-one this week?`)}">${icon('chat')}</a></div>`).join('')}</div>` : '';
  if (pg.programme === 'business') {
    view.innerHTML = bar('Mentoring', true) + `<div class="pad"><div class="card"><b>Thank you for mentoring</b><p style="color:var(--muted);margin:6px 0 0">
      Meet your mentee every two weeks, pass them referrals and help them with pricing and customers.</p></div>${mentees || empty('No mentees yet', 'users')}</div>`;
    return;
  }
  const m = pg.metrics, sc = m.sales_change;
  view.innerHTML = bar(PNAME[pg.programme] + ' programme', true) + `<div class="pad">
    <div class="card banner prog-${pg.programme}" style="cursor:default"><div class="ic">${icon('star')}</div><div class="txt"><b>${esc(pg.label)}</b>
      <span>Since ${esc(niceDate(pg.joined))}${pg.sponsor ? ' · seat: ' + esc(pg.sponsor) : ''}</span></div></div>
    <div class="section-t"><h3>Your mentor</h3></div>
    ${pg.mentor ? `<div class="list"><div class="item" style="cursor:default">${avatar(pg.mentor.name)}<div class="main"><b>${esc(pg.mentor.name)}</b><span>${esc(pg.mentor.business_name || '')}</span></div>
      <a class="btn sm" href="tel:${esc(pg.mentor.phone)}">${icon('phone')}</a><a class="btn sm out" target="_blank" href="${waLink(pg.mentor.phone, `Hi ${first(pg.mentor.name)}, can we plan our next one-to-one?`)}">${icon('chat')}</a></div></div>`
      : `<div class="card"><span style="color:var(--muted)">Your chapter will assign a mentor soon.</span></div>`}
    <div class="section-t"><h3>Your progress since joining</h3></div>
    <div class="tiles">
      <div class="tile"><b>${m.attendance_rate == null ? '–' : Math.round(m.attendance_rate * 100) + '%'}</b><span>Attendance</span></div>
      <div class="tile"><b>${m.referrals_received}</b><span>Referrals received</span></div>
      <div class="tile"><b>${money(m.business_received)}</b><span>Business received</span></div>
      <div class="tile"><b>${sc == null ? '–' : (sc >= 0 ? '+' : '') + Math.round(sc * 100) + '%'}</b><span>Sales vs when you joined</span></div></div>
    <div class="section-t"><h3>My results</h3><button class="btn sm" id="rr">${icon('check')} Report a result</button></div>
    ${pg.outcomes.length ? `<div class="list">${pg.outcomes.map(o => `<div class="item" style="cursor:default"><span class="ic">${icon(o.kind === 'loan' ? 'rupee' : o.kind === 'hire' || o.kind === 'job' ? 'users' : 'check')}</span>
      <div class="main"><b>${esc(RESULT[o.kind] || o.kind)}${o.amount ? ' · ' + money(o.amount) : ''}</b><span>${esc(niceDate(o.outcome_date))}${o.details ? ' · ' + esc(o.details) : ''}</span></div>
      ${o.verified ? pill('verified', 'green') : pill('checking', 'amber')}</div>`).join('')}</div>`
      : empty('Got a loan, a big order, hired someone or started your business? Report it here: it helps us bring more support to members like you.', 'star')}
    ${mentees}</div>`;
  $('#rr').onclick = () => sheet(`<h3>Report a result</h3>
    ${field('What happened?', `<select id="rk">${Object.entries(RESULT).filter(([k]) => pg.programme === 'yuva' || !['job', 'internship'].includes(k)).map(([k, l]) => `<option value="${k}">${l}</option>`).join('')}</select>`)}
    ${field('Amount in ₹ (optional)', '<input id="ra" inputmode="numeric" placeholder="Loan amount, order value, salary">')}
    ${field('Details', '<input id="rd" placeholder="e.g. Mudra loan from SBI">')}
    <button class="btn" id="rs">Send</button><p style="color:var(--muted);font-size:13px">Your chapter team will check it with you.</p>`, el => {
    $('#rs', el).onclick = async () => {
      $('#rs', el).disabled = true;
      const amt = parseInt(($('#ra', el).value || '').replace(/\D/g, ''), 10);
      try {
        await run(() => api('/api/me/programme/outcomes', { method: 'POST', body: { kind: $('#rk', el).value, amount: isNaN(amt) ? null : amt, details: $('#rd', el).value.trim() } }), 'Thank you! Result sent');
        closeSheet(); render();
      } catch (e) { $('#rs', el).disabled = false; }
    };
  });
};

// ------------------------------------------------------------------ customer enquiries from the website
PAGES.leads = async view => {
  const [list, me] = await Promise.all([api('/api/enquiries'), api('/api/me')]);
  const flow = [['contacted', 'I have called them'], ['won', 'Won the work'], ['lost', 'Did not work out']];
  view.innerHTML = bar('Customer enquiries', true) + `<div class="pad">
    <div class="card banner brand-bg"><div class="ic">${icon('web')}</div><div class="txt"><b>${me.public_listing ? 'You are listed in the public directory' : 'You are hidden from the public directory'}</b>
      <span>Customers find you at ${esc(location.host)}/directory and send enquiries here.</span></div>
      <button class="btn sm ${me.public_listing ? 'out' : ''}" id="tg">${me.public_listing ? 'Hide me' : 'List me'}</button></div>
    ${me.public_listing ? `<a class="btn out" style="margin-bottom:12px" target="_blank" href="/directory/${me.id}">${icon('web')} View my public page</a>` : ''}
    ${list.length ? list.map((e, i) => `<div class="ref"><div class="top"><b>${esc(e.name)}</b>${pill(e.status, { new: 'brand', contacted: 'amber', won: 'green', lost: 'red' }[e.status])}</div>
      <div class="who">${esc(niceDate(e.created_at))}</div>${e.message ? `<div>${esc(e.message)}</div>` : ''}
      <div class="foot"><a class="btn sm" href="tel:${esc(e.phone)}">${icon('phone')} Call</a>
        <a class="btn sm out" target="_blank" href="${waLink(e.phone, `Hi ${first(e.name)}, thank you for your enquiry on ${S.cfg.brand_name}.`)}">${icon('chat')} WhatsApp</a>
        <span class="sp"></span>${['won', 'lost'].includes(e.status) ? '' : `<button class="btn sm light" data-u="${i}">Update</button>`}</div></div>`).join('')
      : empty('No enquiries yet. Keep your profile complete so customers trust you.', 'lead')}</div>`;
  $('#tg').onclick = async () => { await run(() => api('/api/me', { method: 'PATCH', body: { public_listing: !me.public_listing } }), me.public_listing ? 'Hidden from the directory' : 'Listed in the directory'); render(); };
  $$('[data-u]', view).forEach(b => (b.onclick = () => {
    const e = list[+b.dataset.u];
    sheet(`<h3>Update enquiry</h3><p style="margin:-8px 0 14px;color:var(--muted)">${esc(e.name)}</p><div class="list">${flow.filter(([k]) => k !== e.status)
      .map(([k, t]) => `<div class="item" data-s="${k}"><div class="main"><b>${t}</b></div></div>`).join('')}</div>`, (el, close) => {
      $$('[data-s]', el).forEach(it => (it.onclick = async () => { await run(() => api('/api/enquiries/' + e.id, { method: 'PATCH', body: { status: it.dataset.s } }), 'Enquiry updated'); close(); render(); }));
    });
  }));
};

// ------------------------------------------------------------------ members
PAGES.members = async view => {
  const scope = sessionStorage.getItem('scope') || 'chapter';
  const q = sessionStorage.getItem('mq') || '';
  view.innerHTML = bar('Members') + `<div class="pad">
    ${S.user?.chapter ? `<a class="item card-link" href="#chapter"><span class="ic">${icon('users')}</span><div class="main"><b>About ${esc(S.user.chapter)} chapter</b><span>Leaders, meetings and members by category</span></div>${icon('chev', 'i chev')}</a>` : ''}
    <div class="search">${icon('search')}<input id="q" placeholder="Name, business, category or city" value="${esc(q)}"></div>
    <div class="seg"><button data-s="chapter" class="${scope === 'chapter' ? 'on' : ''}">My chapter</button><button data-s="all" class="${scope === 'all' ? 'on' : ''}">Whole network</button></div>
    <div id="ml">${loading()}</div></div>`;
  const load = async () => {
    const list = (await api(`/api/members?scope=${sessionStorage.getItem('scope') || 'chapter'}&q=${encodeURIComponent(sessionStorage.getItem('mq') || '')}`)).filter(m => m.id !== S.user.id);
    $('#ml').innerHTML = list.length ? `<div class="list">${list.map(m => `<a class="item" href="#member/${m.id}">${avatar(m.name)}
        <div class="main"><b>${esc(m.name)}${m.leader_title ? ` <span class="pill brand">${esc(m.leader_title)}</span>` : ''}</b><span>${esc(m.category || '')}</span><span>${esc(m.business_name || '')} · ${esc(m.chapter || '')}</span></div>${icon('chev', 'i chev')}</a>`).join('')}</div>`
      : empty('No members found', 'search');
  };
  let t;
  $('#q').oninput = e => { clearTimeout(t); t = setTimeout(() => { sessionStorage.setItem('mq', e.target.value.trim()); load(); }, 300); };
  $$('.seg button', view).forEach(b => (b.onclick = () => { sessionStorage.setItem('scope', b.dataset.s); $$('.seg button', view).forEach(x => x.classList.toggle('on', x === b)); load(); }));
  await load();
};

PAGES.member = async (view, id) => {
  const m = await api('/api/members/' + id);
  const st = m.stats || {};
  view.innerHTML = bar('', true) + `<div class="pad"><div class="profile-head">${avatar(m.name, 'lg')}<h2>${esc(m.name)}</h2>
      ${m.leader_title ? `<span class="pill brand">${esc(m.leader_title)}</span>` : ''}
      <p><b>${esc(m.business_name || '')}</b></p><p>${esc(m.category || '')} · ${esc(m.chapter || '')}, ${esc(m.city || '')}</p></div>
    <div class="quick">${m.phone ? `<a class="btn out" href="tel:${esc(m.phone)}">${icon('phone')} Call</a>
      <a class="btn out" target="_blank" href="${waLink(m.phone, `Hi ${first(m.name)}, I found you on ${S.cfg.brand_name}.`)}">${icon('chat')} WhatsApp</a>` : ''}</div>
    <div class="row" style="margin-bottom:14px"><button class="btn" id="gr">${icon('send')} Give referral</button><button class="btn light" id="oo">${icon('coffee')} Log 1-2-1</button></div>
    <div class="card about">
      ${m.about ? `<h4>About</h4><p>${esc(m.about)}</p>` : ''}
      ${m.ideal_referral ? `<h4>A good referral for me</h4><p>${esc(m.ideal_referral)}</p>` : ''}
      ${m.website ? `<h4>Website</h4><p><a target="_blank" href="${esc(/^https?:/.test(m.website) ? m.website : 'https://' + m.website)}">${esc(m.website)}</a></p>` : ''}
      <h4>Last 90 days</h4><p>${st.referrals_given || 0} referrals given · ${st.one_to_ones || 0} one-to-ones · ${money(st.tyfcb_generated)} business generated for others</p></div></div>`;
  $('#gr').onclick = () => referralSheet(m);
  $('#oo').onclick = () => oneToOneSheet(m);
};

// member picker inside a sheet
function pickerHtml(m, ph) {
  return m ? `${avatar(m.name)}<div class="main"><b>${esc(m.name)}</b><span>${esc(m.category || '')} · ${esc(m.business_name || '')}</span></div>${icon('chev', 'i chev')}`
    : `${icon('user')}<div class="main"><b>${esc(ph)}</b><span>Search members</span></div>${icon('chev', 'i chev')}`;
}
function pickMember(onPick) {
  const prev = $('#sheet-root').innerHTML;
  const restore = () => { $('#sheet-root').innerHTML = prev; };
  sheet(`<h3>Choose a member</h3><div class="search">${icon('search')}<input id="pq" placeholder="Search name, business or category" autofocus></div><div id="pl">${loading()}</div>`, (el) => {
    const load = async q => {
      const list = (await api('/api/members?scope=all&q=' + encodeURIComponent(q))).filter(m => m.id !== S.user.id);
      $('#pl', el).innerHTML = list.length ? `<div class="list">${list.map((m, i) => `<div class="item" data-i="${i}">${avatar(m.name)}<div class="main"><b>${esc(m.name)}</b><span>${esc(m.category || '')} · ${esc(m.chapter || '')}</span></div></div>`).join('')}</div>` : empty('No members found', 'search');
      $$('[data-i]', el).forEach(r => (r.onclick = () => { restore(); onPick(list[+r.dataset.i]); }));
    };
    let t; $('#pq', el).oninput = e => { clearTimeout(t); t = setTimeout(() => load(e.target.value.trim()), 250); };
    load('');
  });
}

// ------------------------------------------------------------------ action sheets
function referralSheet(to = null, state = {}) {
  let temp = state.temp || 'warm';
  sheet(`<h3>Give a referral</h3>
    ${field('Referral for', `<button class="picker" id="pk">${pickerHtml(to, 'Choose a member')}</button>`)}
    ${field('Contact name (person or company)', `<input id="cn" value="${esc(state.cn || '')}">`)}
    ${field('Contact phone', `<input id="cp" inputmode="tel" value="${esc(state.cp || '')}">`)}
    ${field('What do they need?', `<textarea id="cd">${esc(state.cd || '')}</textarea>`)}
    ${field('How ready are they?', `<div class="temp">${['hot', 'warm', 'cold'].map(t => `<button type="button" class="${t} ${t === temp ? 'on' : ''}" data-t="${t}">${label(t)}</button>`).join('')}</div>`)}
    <button class="btn" id="sv">${icon('send')} Send referral</button>`, (el, close) => {
    const snap = () => ({ cn: $('#cn', el).value, cp: $('#cp', el).value, cd: $('#cd', el).value, temp });
    $('#pk', el).onclick = () => { const s = snap(); pickMember(m => referralSheet(m, s)); };
    $$('[data-t]', el).forEach(b => (b.onclick = () => { temp = b.dataset.t; $$('[data-t]', el).forEach(x => x.classList.toggle('on', x === b)); }));
    $('#sv', el).onclick = async () => {
      if (!to) return toast('Choose who the referral is for', true);
      if (!$('#cn', el).value.trim()) return toast('Enter the contact name', true);
      $('#sv', el).disabled = true;
      try {
        await run(() => api('/api/referrals', { method: 'POST', body: { to_user: to.id, contact_name: $('#cn', el).value.trim(), contact_phone: $('#cp', el).value.trim(), details: $('#cd', el).value.trim(), temperature: temp } }), `Referral sent to ${first(to.name)}`);
        close(); render();
      } catch (e) { $('#sv', el).disabled = false; }
    };
  });
}

function tyfcbSheet(referral = null, thanked = null, state = {}) {
  sheet(`<h3>Log business closed</h3><p style="margin:-8px 0 14px;color:var(--muted)">Say thank you to the member whose referral won you business.</p>
    ${referral ? `<div class="card flat banner brand-bg"><div class="ic">${icon('hand')}</div><div class="txt"><b>${esc(referral.contact_name)}</b><span>Referral from ${esc(referral.from_name)}</span></div></div>`
      : field('Who referred it? (optional)', `<button class="picker" id="pk">${pickerHtml(thanked, 'Choose a member')}</button>`)}
    ${field('Business value (' + (S.cfg.currency_symbol || '₹') + ')', `<input id="am" inputmode="numeric" placeholder="25000" value="${esc(state.am || '')}">`)}
    ${field('Notes (optional)', `<textarea id="nt">${esc(state.nt || '')}</textarea>`)}
    <button class="btn" id="sv">${icon('rupee')} Say thank you</button>`, (el, close) => {
    if ($('#pk', el)) $('#pk', el).onclick = () => { const s = { am: $('#am', el).value, nt: $('#nt', el).value }; pickMember(m => tyfcbSheet(null, m, s)); };
    $('#sv', el).onclick = async () => {
      const amount = parseInt($('#am', el).value.replace(/\D/g, ''), 10);
      if (!amount) return toast('Enter the business value', true);
      const body = { amount, notes: $('#nt', el).value.trim() };
      if (referral) body.referral_id = referral.id; else if (thanked) body.thanked_user_id = thanked.id;
      $('#sv', el).disabled = true;
      try { await run(() => api('/api/tyfcb', { method: 'POST', body }), `Thank you logged: ${money(amount)}`); close(); render(); }
      catch (e) { $('#sv', el).disabled = false; }
    };
  });
}

function oneToOneSheet(other = null, state = {}) {
  sheet(`<h3>Log a one-to-one</h3>
    ${field('Who did you meet?', `<button class="picker" id="pk">${pickerHtml(other, 'Choose a member')}</button>`)}
    ${field('Date', `<input id="dt" type="date" max="${todayISO()}" value="${esc(state.dt || todayISO())}">`)}
    ${field('What did you learn? (optional)', `<textarea id="nt">${esc(state.nt || '')}</textarea>`)}
    <button class="btn" id="sv">${icon('coffee')} Save one-to-one</button>`, (el, close) => {
    $('#pk', el).onclick = () => { const s = { dt: $('#dt', el).value, nt: $('#nt', el).value }; pickMember(m => oneToOneSheet(m, s)); };
    $('#sv', el).onclick = async () => {
      if (!other) return toast('Choose the member you met', true);
      $('#sv', el).disabled = true;
      try { await run(() => api('/api/one-to-ones', { method: 'POST', body: { other_user_id: other.id, met_on: $('#dt', el).value, notes: $('#nt', el).value.trim() } }), 'One-to-one saved'); close(); render(); }
      catch (e) { $('#sv', el).disabled = false; }
    };
  });
}

// ------------------------------------------------------------------ check-in (camera QR where supported, typed code always)
let camStream = null, camTimer = null;
function stopCamera() { if (camTimer) clearInterval(camTimer); camTimer = null; if (camStream) camStream.getTracks().forEach(t => t.stop()); camStream = null; }

function checkInSheet() {
  const canScan = 'BarcodeDetector' in window && navigator.mediaDevices?.getUserMedia;
  sheet(`<h3>Meeting check-in</h3>
    ${canScan ? `<div class="scan"><video id="vid" playsinline muted></video><div class="frame"></div><div class="msg">Point at the QR code on screen</div></div>` : ''}
    ${field(canScan ? 'Or type the code shown at the venue' : 'Type the 6-character code shown at the venue', '<input id="code" class="code-in" maxlength="6" autocomplete="off" autocapitalize="characters">')}
    <button class="btn" id="sv">${icon('check')} Check in</button>`, async (el, close) => {
    const submit = async code => {
      code = String(code || '').trim().toUpperCase();
      if (code.length < 4) return toast('Enter the code', true);
      stopCamera(); $('#sv', el).disabled = true;
      try {
        const r = await run(() => api('/api/meetings/checkin', { method: 'POST', body: { code } }));
        const late = r.status === 'late';
        el.innerHTML = `<div class="grab"></div><div style="text-align:center;padding:10px 0 6px">
          <div class="done-ic" style="background:${late ? 'var(--warn-bg)' : 'var(--ok-bg)'};color:${late ? 'var(--warn)' : 'var(--ok)'}">${icon(late ? 'clock' : 'check')}</div>
          <h3 style="margin:8px 0 4px">${late ? 'Checked in (late)' : 'You are checked in'}</h3><p style="color:var(--muted);margin:0 0 18px">Have a great meeting!</p>
          <button class="btn" id="ok">Done</button></div>`;
        $('#ok', el).onclick = () => { close(); render(); };
      } catch (e) { $('#sv', el).disabled = false; }
    };
    $('#sv', el).onclick = () => submit($('#code', el).value);
    $('#code', el).onkeydown = e => { if (e.key === 'Enter') submit(e.target.value); };
    if (canScan) {
      try {
        camStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } });
        const v = $('#vid', el); v.srcObject = camStream; await v.play();
        const det = new BarcodeDetector({ formats: ['qr_code'] });
        camTimer = setInterval(async () => {
          try { const codes = await det.detect(v); if (codes[0]?.rawValue) submit(codes[0].rawValue); } catch (e) { /* keep trying */ }
        }, 400);
      } catch (e) { $('.scan', el)?.remove(); }
    }
  });
}

// ------------------------------------------------------------------ referrals
const FLOW = ['given', 'contacted', 'in_progress', 'closed'];
PAGES.referrals = async (view, box = 'received') => {
  const list = await api('/api/referrals?box=' + box);
  view.innerHTML = bar('Referrals') + `<div class="pad">
    <div class="seg"><button class="${box === 'received' ? 'on' : ''}" onclick="location.hash='#referrals/received'">Received</button><button class="${box === 'given' ? 'on' : ''}" onclick="location.hash='#referrals/given'">Given</button></div>
    ${list.length ? list.map((r, i) => {
      const step = r.status === 'lost' ? -1 : FLOW.indexOf(r.status);
      const open = box === 'received' && !['closed', 'lost'].includes(r.status);
      return `<div class="ref"><div class="top"><b>${esc(r.contact_name)}</b>${pill(r.temperature)}</div>
        <div class="who">${box === 'received' ? 'From ' + esc(r.from_name) : 'To ' + esc(r.to_name) + ' · ' + esc(r.to_business || '')} · ${esc(niceDate(r.created_at))}</div>
        ${r.details ? `<div>${esc(r.details)}</div>` : ''}
        <div class="steps">${FLOW.map((_, j) => `<i class="${j <= step ? 'on' : ''}"></i>`).join('')}</div>
        <div class="foot">${pill(r.status)}<span class="sp"></span>
          ${box === 'received' && r.contact_phone ? `<a class="btn sm out" href="tel:${esc(r.contact_phone)}">${icon('phone')}</a>` : ''}
          ${open ? `<button class="btn sm" data-u="${i}">Update</button>` : ''}</div></div>`;
    }).join('') : empty(box === 'received' ? 'No referrals received yet' : 'You have not given any referrals yet', 'hand')}</div>
    <button class="btn fab" id="fab">${icon('send')} Give referral</button>`;
  $('#fab').onclick = () => referralSheet();
  $$('[data-u]', view).forEach(b => (b.onclick = () => {
    const r = list[+b.dataset.u];
    sheet(`<h3>Update referral</h3><p style="margin:-8px 0 14px;color:var(--muted)">${esc(r.contact_name)} · from ${esc(r.from_name)}</p>
      <div class="list">${[['contacted', 'I have contacted them'], ['in_progress', 'Talks in progress'], ['closed', 'Closed: log the business value'], ['lost', 'Did not work out']]
        .filter(([s]) => s !== r.status).map(([s, t]) => `<div class="item" data-s="${s}"><div class="main"><b>${t}</b></div>${pill(s)}</div>`).join('')}</div>`, (el, close) => {
      $$('[data-s]', el).forEach(it => (it.onclick = async () => {
        if (it.dataset.s === 'closed') { close(); return tyfcbSheet(r); }
        await run(() => api('/api/referrals/' + r.id, { method: 'PATCH', body: { status: it.dataset.s } }), 'Referral updated');
        close(); render();
      }));
    });
  }));
};

// ------------------------------------------------------------------ meetings
PAGES.meetings = async view => {
  const list = await api('/api/meetings'), t = todayISO();
  const up = list.filter(m => m.meeting_date >= t).reverse(), past = list.filter(m => m.meeting_date < t);
  const row = m => { const d = parseDay(m.meeting_date); const isT = m.meeting_date === t;
    return `<div class="item ${isT ? 'today' : ''}" style="cursor:default"><div class="meet-day"><b>${d.getDate()}</b><span>${MONTHS[d.getMonth()]}</span></div>
      <div class="main"><b>${isT ? 'Today' : ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'][d.getDay()]}</b><span>Starts ${esc(m.start_time)}</span></div>
      ${m.my_status ? pill(m.my_status) : (m.status === 'cancelled' ? pill('cancelled') : (isT ? `<button class="btn sm" data-ci>Check in</button>` : ''))}</div>`; };
  const att = past.filter(m => m.my_status), here = att.filter(m => ['present', 'late', 'substitute', 'medical'].includes(m.my_status)).length;
  view.innerHTML = bar('Meetings') + `<div class="pad">
    ${att.length ? `<div class="tiles"><div class="tile"><b>${Math.round(here / att.length * 100)}%</b><span>Attendance</span></div><div class="tile"><b>${here} / ${att.length}</b><span>Meetings attended</span></div></div>` : ''}
    ${up.length ? `<div class="section-t"><h3>Upcoming</h3></div><div class="list">${up.map(row).join('')}</div>` : ''}
    ${past.length ? `<div class="section-t"><h3>Past</h3></div><div class="list">${past.map(row).join('')}</div>` : ''}
    ${list.length ? '' : empty('No meetings scheduled yet', 'cal')}</div>
    <button class="btn fab" id="fab">${icon('qr')} Check in</button>`;
  $('#fab').onclick = checkInSheet;
  $$('[data-ci]', view).forEach(b => (b.onclick = checkInSheet));
};

// ------------------------------------------------------------------ profile, edit, payments, notifications

PAGES.profile = async view => {
  const u = S.user = await api('/api/me');
  const support = S.cfg.whatsapp_number || S.cfg.support_phone;
  const item = (href, ic, t, sub, extra = '') => `<a class="item" href="${href}" ${extra}><span class="ic">${icon(ic)}</span><div class="main"><b>${t}</b>${sub ? `<span>${sub}</span>` : ''}</div>${icon('chev', 'i chev')}</a>`;
  view.innerHTML = bar('Profile') + `<div class="pad"><div class="profile-head">${avatar(u.name, 'lg')}<h2>${esc(u.name)}</h2>
      ${u.leader_title ? `<span class="pill brand">${esc(u.leader_title)}</span>` : ''}<p><b>${esc(u.business_name || '')}</b></p><p>${esc(u.category || '')} · ${esc(u.chapter || '')}</p></div>
    <div class="list">
      ${item('#edit', 'edit', 'Edit my profile', 'What members see about you')}
      ${u.chapter ? item('#chapter', 'users', 'My chapter', esc(u.chapter) + (u.city ? ' · ' + esc(u.city) : '')) : ''}
      ${item('#password', 'shield', 'Change password', 'For logging in with your mobile number')}
      ${item('#payments', 'card', 'Membership & payments', u.membership_expires ? 'Valid until ' + esc(niceDate(u.membership_expires)) : 'Fee not received yet')}
      ${u.programme && u.programme !== 'business' ? item('#programme', 'star', u.programme === 'udyamini' ? 'Udyamini programme' : 'Yuva programme', 'Mentor, progress and results') : ''}
      ${item('#roi', 'trend', 'My return on membership', 'Business received against fees paid')}
      ${item('#leads', 'lead', 'Customer enquiries', u.public_listing ? 'Listed in the public directory' : 'Hidden from the public directory')}
      ${item('#notifications', 'bell', 'Notifications', '')}</div>
    <div class="list">
      ${support ? item(waLink(support, `Hi, I need help with the ${S.cfg.brand_name} app.`), 'help', 'Contact support', esc(support), 'target="_blank"') : ''}
      ${S.cfg.privacy_url ? item(esc(S.cfg.privacy_url), 'shield', 'Privacy policy', '', 'target="_blank"') : ''}
      ${item('/', 'web', 'Website', '', 'target="_blank"')}</div>
    <div class="install">${installBtn()}</div>
    <button class="btn out" id="lo" style="color:var(--bad)">${icon('out')} Log out</button></div>`;
  $('#lo').onclick = () => { if (confirm('Log out of ' + S.cfg.brand_name + '?')) logout(); };
};

PAGES.edit = async view => {
  const u = S.user;
  const F = [['name', 'Full name'], ['business_name', 'Business name'], ['email', 'Email'], ['website', 'Website'], ['about', 'About your business', 1], ['ideal_referral', 'A good referral for me is…', 1]];
  view.innerHTML = bar('Edit profile', true) + `<div class="pad"><form id="ef">${F.map(([k, l, big]) => field(l, big ? `<textarea name="${k}">${esc(u[k] || '')}</textarea>` : `<input name="${k}" value="${esc(u[k] || '')}">`)).join('')}
    <button class="btn" id="sv">Save</button></form></div>`;
  $('#ef').onsubmit = async e => {
    e.preventDefault();
    const body = Object.fromEntries([...new FormData(e.target).entries()].map(([k, v]) => [k, String(v).trim()]));
    $('#sv').disabled = true;
    try { S.user = await run(() => api('/api/me', { method: 'PATCH', body }), 'Profile saved'); history.back(); }
    catch (err) { $('#sv').disabled = false; }
  };
};

PAGES.payments = async view => {
  const [u, list, roi] = await Promise.all([api('/api/me'), api('/api/payments/mine'),
    api('/api/me/roi').catch(e => { if (e === STALE) throw e; return null; })]);
  const fee = (S.user && S.user.membership_fee) || S.cfg.annual_fee || 0, online = !!S.cfg.razorpay_key_id, upi = S.cfg.upi_id;
  view.innerHTML = bar('Membership', true) + `<div class="pad">
    <div class="card"><div class="banner brand-bg" style="margin-bottom:14px"><div class="ic">${icon('card')}</div><div class="txt">
      <b>${u.membership_expires ? 'Valid until ' + esc(niceDate(u.membership_expires)) : 'Fee not received yet'}</b><span>Annual fee ${money(fee)} · paying early adds a full year</span></div></div>
      ${roi && roi.business_received ? `<div class="devnote" style="background:var(--ok-bg);color:var(--ok)">So far you have received <b>${money(roi.business_received)}</b> of business through ${esc(S.cfg.brand_name)}${roi.multiple ? ` (${roi.multiple}x your fees)` : ''}.</div>` : ''}
      ${online ? `<button class="btn" id="rz" style="margin-bottom:10px">${icon('card')} Pay ${money(fee)} online</button>` : ''}
      <button class="btn ${online ? 'out' : ''}" id="upi">Pay by UPI</button></div>
    <div class="section-t"><h3>Payment history</h3></div>
    ${list.length ? `<div class="list">${list.map(p => `<div class="item" style="cursor:default"><div class="main"><b>${esc(label(p.purpose))} · ${money(p.amount)}</b>
      <span>${esc(niceDate(p.paid_at || p.created_at))} · ${esc(String(p.mode).toUpperCase())} ${esc(p.reference || '')}</span></div>${pill(p.status)}</div>`).join('')}</div>` : empty('No payments yet', 'card')}</div>`;
  $('#upi').onclick = () => sheet(`<h3>Pay by UPI</h3>
    ${upi ? `<div class="card flat" style="text-align:center"><div style="color:var(--muted);font-size:13px">Pay ${money(fee)} to</div><div style="font-size:19px;font-weight:700;margin:4px 0 12px">${esc(upi)}</div>
      <a class="btn accent" href="upi://pay?pa=${encodeURIComponent(upi)}&pn=${encodeURIComponent(S.cfg.brand_name || '')}&am=${fee}&cu=INR&tn=${encodeURIComponent('Membership fee')}">Open UPI app</a></div>` : '<p style="color:var(--muted)">Ask your chapter treasurer for the UPI ID.</p>'}
    ${field('After paying, enter the 12-digit UPI reference (UTR)', '<input id="ref" inputmode="numeric">')}
    <button class="btn" id="sv">Submit for confirmation</button>`, (el, close) => {
    $('#sv', el).onclick = async () => {
      const ref = $('#ref', el).value.trim();
      if (!ref) return toast('Enter the UPI reference', true);
      await run(() => api('/api/payments/upi', { method: 'POST', body: { reference: ref, amount: fee } }), 'Thanks! The team will confirm your payment.');
      close(); render();
    };
  });
  if ($('#rz')) $('#rz').onclick = payOnline;
};

async function payOnline() {
  const o = await run(() => api('/api/payments/order', { method: 'POST', body: { purpose: 'renewal' } }));
  const go = () => new window.Razorpay({
    key: o.key_id, amount: o.amount, currency: o.currency, name: o.name, description: o.description, order_id: o.order_id,
    prefill: o.prefill, theme: { color: S.cfg.primary_color },
    handler: async r => {
      await run(() => api('/api/payments/verify', { method: 'POST', body: { order_id: r.razorpay_order_id, payment_id: r.razorpay_payment_id, signature: r.razorpay_signature } }), 'Payment received. Thank you!');
      render();
    },
  }).open();
  if (window.Razorpay) return go();
  const s = document.createElement('script'); s.src = 'https://checkout.razorpay.com/v1/checkout.js'; s.onload = go;
  s.onerror = () => toast('Could not load the payment page', true); document.head.appendChild(s);
}

// ------------------------------------------------------------------ my chapter
PAGES.chapter = async view => {
  const c = await api('/api/chapter'), t = todayISO();
  const pct = v => v == null ? '–' : Math.round(v) + '%';
  const byCat = {};
  c.members.forEach(m => (byCat[m.category || 'Other'] = byCat[m.category || 'Other'] || []).push(m));
  const mine = c.my_attendance_pct == null ? null : c.my_attendance_pct * 100;
  view.innerHTML = bar(c.name + ' chapter', true) + `<div class="pad">
    <div class="card chapter-head"><h2>${esc(c.name)}</h2><p>${esc(c.city)}${c.state ? ', ' + esc(c.state) : ''}</p>
      <div class="meta"><span>${icon('cal')} ${esc(c.meeting_day)}s · ${esc(c.meeting_time)}</span>${c.venue ? `<span>${icon('home')} ${esc(c.venue)}</span>` : ''}</div>
      ${c.about ? `<p class="about-txt">${esc(c.about)}</p>` : ''}</div>
    <div class="tiles four">
      <div class="tile"><b>${c.member_count}</b><span>Members</span></div>
      <div class="tile"><b>${c.category_count}</b><span>Business categories</span></div>
      <div class="tile"><b>${pct(c.attendance_pct_90d)}</b><span>Chapter attendance (90 days)</span></div>
      <div class="tile"><b>${pct(mine)}</b><span>Your attendance (90 days)</span></div></div>
    ${c.leaders.length ? `<div class="section-t"><h3>Leadership team</h3></div><div class="list">${c.leaders.map(m => `<a class="item" href="#member/${m.id}">${avatar(m.name)}
      <div class="main"><b>${esc(m.name)}</b><span>${esc(m.leader_title || 'Leader')} · ${esc(m.business_name || '')}</span></div>${icon('chev', 'i chev')}</a>`).join('')}</div>` : ''}
    ${c.upcoming_meetings.length ? `<div class="section-t"><h3>Coming up</h3></div><div class="list">${c.upcoming_meetings.map(m => { const d = parseDay(m.meeting_date);
      return `<a class="item ${m.meeting_date === t ? 'today' : ''}" href="#meetings"><div class="meet-day"><b>${d.getDate()}</b><span>${MONTHS[d.getMonth()]}</span></div>
      <div class="main"><b>${m.meeting_date === t ? 'Today' : ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'][d.getDay()]}</b><span>Starts ${esc(m.start_time)}</span></div></a>`; }).join('')}</div>` : ''}
    ${c.top_inducters.length ? `<div class="section-t"><h3>Top inducters</h3></div><div class="list">${c.top_inducters.map(m => `<a class="item" href="#member/${m.id}">${avatar(m.name)}
      <div class="main"><b>${esc(m.name)}${m.id === S.user?.id ? ' (you)' : ''}</b><span>${m.inductions} member${m.inductions === 1 ? '' : 's'} inducted</span></div>${icon('chev', 'i chev')}</a>`).join('')}</div>` : ''}
    <div class="section-t"><h3>Members by category</h3><span>${c.member_count}</span></div>
    <div class="search">${icon('search')}<input id="cq" placeholder="Find a member or category"></div>
    <div id="cats"></div></div>`;
  const draw = q => {
    const cats = Object.keys(byCat).sort((a, b) => a.localeCompare(b))
      .map(k => [k, byCat[k].filter(m => !q || [k, m.name, m.business_name].join(' ').toLowerCase().includes(q))]).filter(([, l]) => l.length);
    $('#cats', view).innerHTML = cats.length ? cats.map(([k, list]) => `<div class="cat-h">${esc(k)}</div><div class="list">${list.map(m => `<a class="item" href="#member/${m.id}">${avatar(m.name)}
      <div class="main"><b>${esc(m.name)}${m.id === S.user?.id ? ' (you)' : ''}</b><span>${esc(m.business_name || '')}</span></div>${icon('chev', 'i chev')}</a>`).join('')}</div>`).join('') : empty('No one matches', 'search');
  };
  draw('');
  let tm;
  $('#cq', view).oninput = e => { clearTimeout(tm); tm = setTimeout(() => draw(e.target.value.trim().toLowerCase()), 150); };
};

// ------------------------------------------------------------------ change password
PAGES.password = async view => {
  view.innerHTML = bar('Change password', true) + `<div class="pad"><form id="cpf" class="card">
    <p style="margin-top:0;color:var(--muted)">You log in with your mobile number ${esc(S.user?.phone || '')} and this password. Use at least 8 characters.</p>
    ${field('Current password', '<input name="current_password" type="password" autocomplete="current-password" placeholder="Leave blank if you never had one">')}
    ${field('New password', '<input name="new_password" type="password" autocomplete="new-password" minlength="8">')}
    ${field('New password again', '<input name="again" type="password" autocomplete="new-password">')}
    <button class="btn" id="sv">Save new password</button></form></div>`;
  $('#cpf').onsubmit = async e => {
    e.preventDefault();
    const v = Object.fromEntries(new FormData(e.target).entries());
    if (v.new_password.length < 8) return toast('Use at least 8 characters', true);
    if (v.new_password !== v.again) return toast('The two new passwords are different', true);
    $('#sv').disabled = true;
    try {
      const r = await run(() => api('/api/auth/change-password', { method: 'POST', body: { current_password: v.current_password, new_password: v.new_password } }), 'Password changed');
      S.token = r.token; localStorage.setItem('m_token', r.token);
      history.back();
    } catch (err) { $('#sv').disabled = false; }
  };
};

PAGES.notifications = async view => {
  const list = await api('/api/notifications');
  view.innerHTML = bar('Notifications', true) + `<div class="pad">${list.length ? `<div class="list">${list.map(n => `<div class="item" style="cursor:default">
    <span class="ic" style="${n.is_read ? 'color:var(--faint);background:var(--soft)' : ''}">${icon('bell')}</span><div class="main"><b>${esc(n.title)}</b><span style="white-space:normal">${esc(n.body || '')}</span><span>${esc(niceDate(n.created_at))}</span></div></div>`).join('')}</div>` : empty('No notifications yet', 'bell')}</div>`;
  if (list.some(n => !n.is_read)) api('/api/notifications/read-all', { method: 'POST' }).catch(() => {});
};

// ------------------------------------------------------------------ boot
(async () => {
  try { S.cfg = await api('/api/config'); } catch (e) { S.cfg = { brand_name: 'Members' }; }
  if (S.token) { try { S.user = await api('/api/me'); } catch (e) { S.token = null; } }
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('/app/sw.js').catch(() => {});
  render();
})();


//------------------------------------------------------------------ helpers