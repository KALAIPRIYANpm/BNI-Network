/* White-label networking platform: admin panel (no build step, plain JavaScript). */
'use strict';

const S = { token: localStorage.getItem('adm_token'), user: null, cfg: {}, chapters: null };
const $ = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];

// ------------------------------------------------------------------ helpers
function esc(v) {
  return String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
const money = n => (S.cfg.currency_symbol || '₹') + Number(n || 0).toLocaleString('en-IN');
const day = s => (s ? String(s).slice(0, 10) : '');
const pill = (t, cls) => t ? `<span class="pill ${esc(cls || t)}">${esc(String(t).replace(/_/g, ' '))}</span>` : '';
const role = () => S.user?.role;
const PROG = { business: 'Business', udyamini: 'Udyamini (women)', yuva: 'Yuva (youth)' };
const progPill = p => p && p !== 'business' ? pill(PROG[p], 'prog-' + p) : '';
const progFee = p => p === 'udyamini' ? S.cfg.udyamini_fee : p === 'yuva' ? S.cfg.yuva_fee : S.cfg.annual_fee;
const progJoin = p => p === 'udyamini' || p === 'yuva' ? S.cfg.programme_joining_fee : S.cfg.joining_fee;
const pctTxt = v => v == null ? '–' : Math.round(v * 100) + '%';
const isHQ = () => role() === 'super_admin';
const isHQorPartner = () => ['super_admin', 'partner'].includes(role());

// GET responses are reused for 30 seconds so moving between pages is instant; any change clears them.
const CACHE = new Map(), CACHE_MS = 30000;
const STALE = new Error('stale');   // data for a page the user has already left
let GEN = 0;
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') CACHE.clear(); });

function api(path, opts = {}) {
  const method = opts.method || 'GET';
  if (method !== 'GET') { CACHE.clear(); S.chapters = null; return request(path, opts).finally(() => CACHE.clear()); }
  if (/format=csv|\/export\//.test(path)) return request(path, opts);   // downloads: always fresh
  const gen = GEN;
  let hit = CACHE.get(path);
  if (!hit || Date.now() - hit.t > CACHE_MS) {
    hit = { t: Date.now(), p: request(path, opts) };
    CACHE.set(path, hit);
    hit.p.catch(() => CACHE.delete(path));
  }
  return hit.p.then(v => { if (gen !== GEN) throw STALE; return v; });
}

async function request(path, { method = 'GET', body, form } = {}) {
  const headers = {};
  if (S.token) headers.Authorization = 'Bearer ' + S.token;
  let payload;
  if (form) payload = form;
  else if (body !== undefined) { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body); }
  const r = await fetch(path, { method, headers, body: payload });
  if (r.status === 401 && S.token) { logout(); throw new Error('Session expired. Please log in again.'); }
  const isJSON = (r.headers.get('content-type') || '').includes('json');
  const data = isJSON ? await r.json() : await r.blob();
  if (!r.ok) throw new Error((isJSON && data.error) || 'Request failed');
  return data;
}

function toast(msg, err = false) {
  const d = document.createElement('div');
  d.textContent = msg;
  if (err) d.className = 'err';
  $('#toast').appendChild(d);
  setTimeout(() => d.remove(), 3500);
}

async function run(fn, okMsg) {
  try { const r = await fn(); if (okMsg) toast(okMsg); return r; }
  catch (e) { if (e !== STALE) toast(e.message, true); throw e; }
}
window.addEventListener('unhandledrejection', e => { if (e.reason === STALE) e.preventDefault(); });

/** Open a modal. actions: [{label, cls, onClick(formEl, close)}]. onClick may return a promise. */
function modal(title, html, actions = []) {
  const root = $('#modal-root');
  root.innerHTML = `<div class="modal-bg"><form class="modal" novalidate><h3>${esc(title)}</h3>${html}
    <div class="actions"><button type="button" class="btn ghost" data-close>Cancel</button>
    ${actions.map((a, i) => `<button type="${i === actions.length - 1 ? 'submit' : 'button'}" class="btn ${a.cls || ''}" data-i="${i}">${esc(a.label)}</button>`).join('')}
    </div></form></div>`;
  const form = $('form', root);
  const close = () => { root.innerHTML = ''; };
  setTimeout(() => $('input:not([type=hidden]):not([readonly]), select, textarea', form)?.focus(), 30);
  $('[data-close]', root).onclick = close;
  $('.modal-bg', root).addEventListener('mousedown', e => { if (e.target.classList.contains('modal-bg')) close(); });
  const fire = async i => {
    const btns = $$('.actions .btn', root); btns.forEach(b => (b.disabled = true));
    try { await actions[i].onClick(form, close); } catch (e) { /* toast already shown */ }
    btns.forEach(b => (b.disabled = false));
  };
  $$('[data-i]', root).forEach(b => { if (b.type === 'button') b.onclick = () => fire(+b.dataset.i); });
  form.onsubmit = e => { e.preventDefault(); if (actions.length) fire(actions.length - 1); };
  return { form, close };
}

const formValues = form => Object.fromEntries([...new FormData(form).entries()].map(([k, v]) => [k, typeof v === 'string' ? v.trim() : v]));
const opt = (v, label, sel) => `<option value="${esc(v)}" ${String(v) === String(sel) ? 'selected' : ''}>${esc(label)}</option>`;
const field = (label, inner) => `<div class="field"><label>${esc(label)}</label>${inner}</div>`;

async function chapters(force = false) {
  if (!S.chapters || force) S.chapters = await api('/api/admin/chapters');
  return S.chapters;
}
async function categoriesFor(chapterId) {
  return api('/api/public/categories' + (chapterId ? '?chapter_id=' + chapterId : ''));
}
function categorySelect(cats, selected, name = 'category_id') {
  const groups = {};
  cats.forEach(c => (groups[c.industry_group] = groups[c.industry_group] || []).push(c));
  return `<select name="${name}"><option value="">— Category —</option>${Object.entries(groups).map(([g, list]) =>
    `<optgroup label="${esc(g)}">${list.map(c => `<option value="${c.id}" ${c.id == selected ? 'selected' : ''} ${c.taken && c.id != selected ? 'disabled' : ''}>${esc(c.name)}${c.taken && c.id != selected ? ' (taken)' : ''}</option>`).join('')}</optgroup>`).join('')}</select>`;
}
/** Active members of a chapter, for "inducted by" / "invited by" pickers. */
const chapterMembers = chapterId => chapterId ? api(`/api/admin/members?chapter_id=${chapterId}&status=active`) : Promise.resolve([]);
function memberSelect(list, selected, name = 'inducted_by', excludeId = null, selectedName = '') {
  const opts = list.filter(m => m.id !== excludeId);
  const extra = selected && !opts.some(m => String(m.id) === String(selected)) ? opt(selected, selectedName || 'Member #' + selected, selected) : '';
  return `<select name="${name}"><option value="">— Not recorded —</option>${extra}${opts.map(m => opt(m.id, m.name + (m.business_name ? ' · ' + m.business_name : ''), selected)).join('')}</select>`;
}
/** Best guess at the member an applicant typed in "Who invited you?": one clear name match, else nothing. */
function guessMember(text, list) {
  const t = String(text || '').toLowerCase().replace(/\s+/g, ' ').trim();
  if (t.length < 3) return null;
  const exact = list.filter(m => m.name.toLowerCase() === t);
  if (exact.length === 1) return exact[0].id;
  const near = list.filter(m => { const n = m.name.toLowerCase(); return n.includes(t) || t.includes(n) || n.split(' ')[0] === t.split(' ')[0]; });
  return near.length === 1 ? near[0].id : null;
}
const waLink = (phone, text) => `https://wa.me/${String(phone || '').replace(/\D/g, '')}?text=${encodeURIComponent(text)}`;
async function copyText(text, msg = 'Copied') {
  try { await navigator.clipboard.writeText(text); toast(msg); }
  catch (e) { const t = document.createElement('textarea'); t.value = text; document.body.appendChild(t); t.select(); document.execCommand('copy'); t.remove(); toast(msg); }
}
function download(name, text, type = 'text/csv') {
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([text], { type })); a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
const csvCell = v => /[",\n]/.test(String(v ?? '')) ? `"${String(v).replace(/"/g, '""')}"` : String(v ?? '');
function table(cols, rows, empty = 'Nothing here yet') {
  if (!rows.length) return `<div class="tbl-wrap"><div class="empty">${esc(empty)}</div></div>`;
  return `<div class="tbl-wrap"><table><thead><tr>${cols.map(c => `<th class="${c.num ? 'num' : ''}">${esc(c.h)}</th>`).join('')}</tr></thead>
    <tbody>${rows.map((r, i) => `<tr>${cols.map(c => `<td class="${c.num ? 'num' : ''}" data-label="${esc(c.h)}">${c.f(r, i)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}

// ------------------------------------------------------------------ theme & auth
function applyTheme() {
  const r = document.documentElement.style;
  if (S.cfg.primary_color) r.setProperty('--brand', S.cfg.primary_color);
  if (S.cfg.accent_color) r.setProperty('--accent', S.cfg.accent_color);
  document.title = (S.cfg.brand_name || 'Network') + ' · Admin';
}
const logoHtml = () => S.cfg.logo_url ? `<img src="${esc(S.cfg.logo_url)}" alt="">` : `<span class="logo-dot">${esc((S.cfg.brand_name || 'N')[0])}</span>`;

function logout() {
  S.token = null; S.user = null; S.chapters = null; CACHE.clear();
  localStorage.removeItem('adm_token'); localStorage.removeItem('adm_user');
  render();
}

function loginView() {
  $('#app').innerHTML = `<div class="login"><form class="card" id="lf">
    <div class="row" style="font-size:15px">${logoHtml()}<b>${esc(S.cfg.brand_name)}</b></div>
    <h1>Admin login</h1><p class="muted">For HQ, city partners and chapter leaders.</p>
    ${field('Email or mobile number', '<input name="login" type="text" required autocomplete="username" placeholder="you@example.com or 98765 43210">')}
    ${field('Password', '<input name="password" type="password" required autocomplete="current-password">')}
    <button class="btn" style="width:100%;margin-top:18px">Log in</button></form></div>`;
  $('#lf').onsubmit = async e => {
    e.preventDefault();
    const btn = $('button', e.target); btn.disabled = true;
    let r;
    try { r = await run(() => api('/api/auth/login', { method: 'POST', body: formValues(e.target) })); }
    catch (err) { btn.disabled = false; return; }
    S.token = r.token; S.user = r.user;
    localStorage.setItem('adm_token', r.token); localStorage.setItem('adm_user', JSON.stringify(r.user));
    location.hash = '#dashboard'; render();
  };
}

// ------------------------------------------------------------------ router
const ICONS = {
  dashboard: '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
  reports: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
  applications: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
  visitors: '<path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4M10 17l5-5-5-5M15 12H3"/>',
  inductions: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.5 3.4-5.5 6.5-5.5s5.7 2 6.5 5.5M19 8v6M16 11h6"/>',
  members: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.5 3.4-5.5 6.5-5.5s5.7 2 6.5 5.5"/><circle cx="17" cy="9" r="2.6"/><path d="M16.5 14.6c2.4.2 4.2 1.9 4.9 4.9"/>',
  programmes: '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/>',
  chapters: '<path d="M3 21h18M5 21V8l7-5 7 5v13M9 21v-6h6v6"/>',
  meetings: '<rect x="3" y="4.5" width="18" height="16.5" rx="3"/><path d="M3 9.5h18M8 2.5v4M16 2.5v4"/>',
  attendance: '<rect x="3" y="4.5" width="18" height="16.5" rx="3"/><path d="M3 9.5h18M8 2.5v4M16 2.5v4M8.5 15l2.2 2.2 4.8-4.8"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="m10.8 12.2 9.2-9.2M17 6l3 3M14.5 8.5l2 2"/>',
  upload: '<path d="M12 16V4M7 9l5-5 5 5M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
  referrals: '<path d="M21 3 10 14"/><path d="m21 3-7 18-4-7-7-4z"/>',
  enquiries: '<path d="M4 4h16v12H8l-4 4z"/><path d="M8 9h8M8 12h5"/>',
  payments: '<rect x="2.5" y="5" width="19" height="14" rx="2.5"/><path d="M2.5 10h19M6 15h4"/>',
  finance: '<path d="M6 4h12M6 8.5h12M9 4c4.5 0 6 2 6 4.5S13.5 13 9 13h-1l7 7"/>',
  cities: '<path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>',
  categories: '<path d="M3 12V4a1 1 0 0 1 1-1h8l9 9-9 9z"/><circle cx="8" cy="8" r="1.5"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  out: '<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 16l-4-4 4-4M6 12h10"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
};
const icon = n => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${ICONS[n] || ''}</svg>`;

const NAV = [
  ['Overview'], ['dashboard', 'Dashboard', 'all'], ['reports', 'Reports', 'all'],
  ['People'], ['applications', 'Applications', 'all'], ['visitors', 'Visitors', 'all'], ['members', 'Members', 'all'], ['inductions', 'Inductions', 'all'], ['programmes', 'Women & youth', 'all'],
  ['Chapters'], ['chapters', 'Chapters', 'all'], ['meetings', 'Meetings', 'all'], ['attendance', 'Attendance', 'all'], ['referrals', 'Referrals', 'all'], ['enquiries', 'Website enquiries', 'all'],
  ['Money'], ['payments', 'Payments', 'all'], ['finance', 'Finance & payouts', 'partner'],
  ['Setup'], ['cities', 'Cities & partners', 'hq'], ['categories', 'Categories', 'hq'], ['settings', 'Branding & settings', 'hq'],
];
const allowed = scope => scope === 'all' || (scope === 'partner' && isHQorPartner()) || (scope === 'hq' && isHQ());
const NAV_OF = { meeting: 'meetings', participant: 'programmes', chapter: 'chapters' };
const skeleton = () => `<div class="top"><div class="sk" style="height:30px;width:220px"></div></div>
  <div class="cards">${'<div class="sk" style="height:84px"></div>'.repeat(4)}</div><div class="sk" style="height:320px"></div>`;

function navHtml() {
  const out = [];
  NAV.forEach((n, i) => {
    if (n.length === 1) {   // group heading: only if something under it is visible
      const next = NAV.slice(i + 1); const end = next.findIndex(x => x.length === 1);
      if ((end < 0 ? next : next.slice(0, end)).some(x => allowed(x[2]))) out.push(`<div class="grp">${n[0]}</div>`);
    } else if (allowed(n[2])) out.push(`<a href="#${n[0]}" data-nav="${n[0]}">${icon(n[0])}<span>${n[1]}</span></a>`);
  });
  return out.join('');
}

function render() {
  applyTheme();
  GEN++;
  $('#modal-root').innerHTML = '';
  if (!S.token) return loginView();
  const [page, arg] = (location.hash.slice(1) || 'dashboard').split('/');
  // The sidebar is built once per login and kept; only the page area is replaced.
  if (!$('.shell') || $('.shell').dataset.user !== String(S.user?.id)) {
    const roleLabel = { super_admin: 'HQ admin', partner: 'City partner', chapter_leader: 'Chapter leader' }[role()] || role();
    $('#app').innerHTML = `<div class="shell" data-user="${esc(S.user?.id)}">
      <div class="mbar"><button id="nav-t" aria-label="Menu">${icon('menu')}</button>${logoHtml()}<span>${esc(S.cfg.brand_name)}</span></div>
      <aside class="side">
        <div class="brand">${logoHtml()}<span>${esc(S.cfg.brand_name)}</span></div>
        <nav aria-label="Admin">${navHtml()}</nav>
        <div class="who"><div class="av">${esc((S.user?.name || '?')[0])}</div><div class="t"><b>${esc(S.user?.name)}</b><span>${esc(roleLabel)}</span></div>
          <a href="#" id="lo" title="Log out" aria-label="Log out">${icon('out')}</a></div>
      </aside><main class="main" id="main"></main></div>`;
    $('#lo').onclick = e => { e.preventDefault(); logout(); };
    $('#nav-t').onclick = () => $('.shell').classList.toggle('nav-open');
    $('.shell').addEventListener('click', e => { if (e.target === $('.shell') || e.target.closest('.side nav a')) $('.shell').classList.remove('nav-open'); });
  }
  const current = NAV_OF[page] || page;
  $$('[data-nav]').forEach(a => { a.classList.toggle('on', a.dataset.nav === current); a.toggleAttribute('aria-current', a.dataset.nav === current); });
  // A fresh element per visit: a slow page that finishes late writes into a detached element, never over the current one.
  const main = document.createElement('main');
  main.className = 'main'; main.id = 'main';
  $('#main').replaceWith(main);
  const slow = setTimeout(() => { if (!main.childElementCount) main.innerHTML = skeleton(); }, 120);
  const fn = PAGES[page] || PAGES.dashboard;
  fn(main, arg)
    .catch(e => { if (e !== STALE && main.isConnected) main.innerHTML = `<div class="empty">${esc(e.message)}<br><br><button class="btn" onclick="render()">Try again</button></div>`; })
    .finally(() => clearTimeout(slow));
}
window.addEventListener('hashchange', render);
window.render = render;
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && $('#modal-root').innerHTML) { $('#modal-root').innerHTML = ''; return; }
  // "/" jumps to the page's search box
  if (e.key === '/' && !/INPUT|SELECT|TEXTAREA/.test(document.activeElement?.tagName || '')) {
    const q = $('#main #q'); if (q) { e.preventDefault(); q.focus(); q.select(); }
  }
});

// ------------------------------------------------------------------ pages
const PAGES = {};

PAGES.dashboard = async main => {
  const d = await api('/api/admin/dashboard');
  const kpis = [['Active members', d.members], ['Chapters', d.chapters], ['Pending applications', d.pending_applications],
    ['Visitors (30 days)', d.visitors_30d], ['Referrals (90 days)', d.referrals_90d], ['Business closed (TYFCB)', money(d.tyfcb_total)],
    ['Payments to confirm', d.pending_payments], ['Renewals due (30 days)', d.expiring_30d], ['Website enquiries (30 days)', d.enquiries_30d]];
  if (d.revenue_this_month !== undefined) kpis.splice(2, 0, [isHQ() ? 'HQ revenue this month' : 'Your share this month', money(d.revenue_this_month)]);
  const months = (d.revenue_by_month || []).slice().reverse();
  const max = Math.max(1, ...months.map(m => m.amount));
  main.innerHTML = `<div class="top"><h1>Dashboard</h1></div>
    ${d.storage_temporary ? `<div class="card warn-box"><b>Data is not being saved permanently.</b> This site has no database connection
      (DATABASE_URL), so it is using a temporary file that is wiped every time the server restarts or redeploys:
      members, logins and attendance you add will be lost. In Render › Environment, set DATABASE_URL to your MySQL (Aiven) Service URI.</div>` : ''}
    <div class="cards">${kpis.map(k => `<div class="card kpi"><b>${esc(k[1])}</b><span>${esc(k[0])}</span></div>`).join('')}</div>
    ${months.length ? `<div class="card" style="margin-bottom:18px"><b>Revenue by month (${isHQ() ? 'HQ share' : 'your share'})</b>
      <div class="bars" style="margin-bottom:24px">${months.map(m => `<div style="height:${Math.round(m.amount / max * 100)}%"><em>${money(m.amount)}</em><span>${esc(m.period)}</span></div>`).join('')}</div></div>` : ''}
    <h2>Chapters</h2>${table([
      { h: 'Chapter', f: r => `<a href="#chapter/${r.id}">${esc(r.name)}</a>` }, { h: 'City', f: r => esc(r.city) },
      { h: 'Status', f: r => pill(r.status) }, { h: 'Members', num: 1, f: r => r.members },
      { h: 'Referrals (90 days)', num: 1, f: r => r.referrals_90d }], d.chapters_table, 'No chapters yet')}`;
};

// ------------------------------------------------------------------ reports
const REPORTS = {
  traffic: { title: 'Traffic signal report', note: 'Member scores over the last 90 days: attendance, referrals, one-to-ones and closed business.' },
  attendance: { title: 'Attendance report', note: 'Present, late, substitute, medical and absent counts for each member in the dates chosen.' },
  chapters: { title: 'Chapter comparison', note: 'Every chapter side by side for the dates chosen. Signal counts and attendance cover the last 90 days.' },
};
PAGES.reports = async (main, tab = 'traffic') => {
  if (tab === 'inductions') { location.replace('#inductions'); return; }   // moved to its own page
  if (!REPORTS[tab]) tab = 'traffic';
  const f = JSON.parse(sessionStorage.getItem('repf') || '{}');
  const today = new Date().toISOString().slice(0, 10);
  const ago = new Date(Date.now() - 90 * 864e5).toISOString().slice(0, 10);
  f.from = f.from || ago; f.to = f.to || today;
  const chs = await chapters();
  const params = new URLSearchParams();
  if (f.chapter_id) params.set('chapter_id', f.chapter_id);
  if (tab === 'traffic' && f.signal) params.set('signal', f.signal);
  if (tab !== 'traffic') { params.set('from', f.from); params.set('to', f.to); }
  const data = await api(`/api/admin/reports/${tab}?${params}`);
  const rows = data.rows, sm = data.summary || {};
  const pct = v => v == null ? '–' : v + '%';
  const sig = c => `<span class="pill ${c}">${c === 'green' ? '● Green' : c === 'amber' ? '● Amber' : '● Red'}</span>`;
  let cards = '', tbl = '';
  if (tab === 'traffic') {
    cards = [['Green (70+)', sm.green, 'green'], ['Amber (40–69)', sm.amber, 'amber'], ['Red (below 40)', sm.red, 'red'], ['Average score', sm.average_score ?? '–', '']]
      .map(([l, v, c]) => `<div class="card kpi"><b style="${c ? `color:var(--${c === 'green' ? 'ok' : c === 'amber' ? 'warn' : 'bad'})` : ''}">${esc(v)}</b><span>${l}</span></div>`).join('');
    tbl = table([{ h: 'Member', f: r => `<b>${esc(r.member)}</b><br><span class="muted">${esc(r.business || '')}</span>` },
      { h: 'Chapter', f: r => esc(r.chapter) }, { h: 'Signal', f: r => sig(r.signal) }, { h: 'Score', num: 1, f: r => `<b>${r.score}</b>` },
      { h: 'Attendance', num: 1, f: r => pct(r.attendance_pct) }, { h: 'Referrals given', num: 1, f: r => r.referrals_given },
      { h: 'Received', num: 1, f: r => r.referrals_received }, { h: '1-2-1s', num: 1, f: r => r.one_to_ones },
      { h: 'Business generated', num: 1, f: r => money(r.business_generated) }, { h: 'Business received', num: 1, f: r => money(r.business_received) }],
      rows, 'No members match');
  } else if (tab === 'attendance') {
    cards = [['Meetings held', sm.meetings], ['Average attendance', pct(sm.average_pct)], ['Members below 75%', sm.below_75]]
      .map(([l, v]) => `<div class="card kpi"><b>${esc(v ?? '–')}</b><span>${l}</span></div>`).join('');
    tbl = table([{ h: 'Member', f: r => `<b>${esc(r.member)}</b><br><span class="muted">${esc(r.business || '')}</span>` },
      { h: 'Chapter', f: r => esc(r.chapter) }, { h: 'Meetings', num: 1, f: r => r.meetings },
      { h: 'Present', num: 1, f: r => r.present }, { h: 'Late', num: 1, f: r => r.late }, { h: 'Substitute', num: 1, f: r => r.substitute },
      { h: 'Medical', num: 1, f: r => r.medical }, { h: 'Absent', num: 1, f: r => r.absent ? `<span class="pill red">${r.absent}</span>` : 0 },
      { h: 'Attendance', num: 1, f: r => r.attendance_pct == null ? '–' : `<span class="pill ${r.attendance_pct >= 90 ? 'green' : r.attendance_pct >= 75 ? 'amber' : 'red'}">${r.attendance_pct}%</span>` }],
      rows, 'No meetings in these dates');
  } else {
    tbl = table([{ h: 'Chapter', f: r => `<b>${esc(r.chapter)}</b><br><span class="muted">${esc(r.city)}</span>` },
      { h: 'Members', num: 1, f: r => r.members },
      { h: 'Signals', f: r => `<span class="pill green">${r.green}</span> <span class="pill amber">${r.amber}</span> <span class="pill red">${r.red}</span>` },
      { h: 'Avg score', num: 1, f: r => r.average_score ?? '–' }, { h: 'Attendance', num: 1, f: r => pct(r.attendance_pct) },
      { h: 'Referrals', num: 1, f: r => r.referrals }, { h: 'Closed', num: 1, f: r => r.referrals_closed },
      { h: 'Business closed', num: 1, f: r => money(r.business_closed) }, { h: '1-2-1s', num: 1, f: r => r.one_to_ones },
      { h: 'Visitors', num: 1, f: r => r.visitors }, { h: 'New members', num: 1, f: r => r.new_members }], rows, 'No chapters');
  }
  const period = tab === 'traffic' ? 'Last 90 days' : `${f.from} to ${f.to}`;
  main.innerHTML = `<div class="print-head"><b>${esc(S.cfg.brand_name)}</b> · ${esc(REPORTS[tab].title)} · ${esc(period)} · printed ${esc(today)}</div>
    <div class="top"><h1>Reports</h1><div class="row no-print"><button class="btn alt" id="dl">Download Excel</button><button class="btn ghost" id="pr">Print / save PDF</button></div></div>
    <div class="tabs no-print">${Object.entries(REPORTS).map(([k, v]) => `<button class="${k === tab ? 'on' : ''}" data-t="${k}">${v.title}</button>`).join('')}</div>
    <p class="muted">${esc(REPORTS[tab].note)}</p>
    <div class="row no-print" style="margin-bottom:14px">
      <select id="fc"><option value="">All chapters</option>${chs.map(c => opt(c.id, c.name, f.chapter_id)).join('')}</select>
      ${tab === 'traffic' ? `<select id="fs"><option value="">All signals</option>${opt('green', 'Green only', f.signal)}${opt('amber', 'Amber only', f.signal)}${opt('red', 'Red only', f.signal)}</select>`
        : `<label class="muted" style="margin:0">From</label><input type="date" id="ff" value="${esc(f.from)}"><label class="muted" style="margin:0">To</label><input type="date" id="ft" value="${esc(f.to)}">`}</div>
    ${cards ? `<div class="cards">${cards}</div>` : ''}${tbl}`;
  const save = patch => { sessionStorage.setItem('repf', JSON.stringify({ ...f, ...patch })); render(); };
  $$('.tabs button', main).forEach(b => (b.onclick = () => (location.hash = '#reports/' + b.dataset.t)));
  $('#fc').onchange = e => save({ chapter_id: e.target.value });
  if ($('#fs')) $('#fs').onchange = e => save({ signal: e.target.value });
  if ($('#ff')) { $('#ff').onchange = e => save({ from: e.target.value }); $('#ft').onchange = e => save({ to: e.target.value }); }
  $('#pr').onclick = () => window.print();
  $('#dl').onclick = async () => {
    params.set('format', 'csv');
    const blob = await run(() => api(`/api/admin/reports/${tab}?${params}`));
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob);
    a.download = `${tab}-report-${today}.csv`; a.click();
  };
};

// ------------------------------------------------------------------ inductions
// Who brought in how many members: "before platform" (typed in once) + recorded here = total.
PAGES.inductions = async main => {
  const f = JSON.parse(sessionStorage.getItem('indf') || '{}');
  const today = new Date().toISOString().slice(0, 10);
  f.from = f.from || new Date(Date.now() - 90 * 864e5).toISOString().slice(0, 10); f.to = f.to || today;
  const params = new URLSearchParams({ from: f.from, to: f.to });
  if (f.chapter_id) params.set('chapter_id', f.chapter_id);
  const [chs, data] = await Promise.all([chapters(), api('/api/admin/reports/inductions?' + params)]);
  const sm = data.summary, rows = data.rows, n = sm.threshold;
  const star = r => r.star ? `<span class="star" title="More than ${n} inductions">★</span> ` : '';
  const kpi = (v, l, href) => `<div class="card kpi">${href ? `<a href="${href}">` : ''}<b>${esc(v ?? '–')}</b><span>${esc(l)}</span>${href ? '</a>' : ''}</div>`;
  main.innerHTML = `<div class="print-head"><b>${esc(S.cfg.brand_name)}</b> · Inductions · ${esc(f.from)} to ${esc(f.to)} · printed ${esc(today)}</div>
    <div class="top"><h1>Inductions</h1><div class="row no-print"><button class="btn" id="rec">${icon('inductions')} Record an induction</button>
      <button class="btn alt" id="dl">Download Excel</button><button class="btn ghost" id="pr">Print / save PDF</button></div></div>
    <div class="cards">${kpi(sm.inductions_total, 'Inductions till date')}${kpi(sm.members_over, `Members with more than ${n}`)}
      ${kpi(sm.missing_inducted_by, 'Members without “Inducted by”', '#members')}${kpi(sm.inductions, 'Inductions in the dates below')}</div>
    <h2>Ranking <span class="muted" style="font-weight:normal;font-size:14px">· ★ = more than ${esc(n)}${isHQ() ? ` <a href="#" id="thr" class="no-print">change</a>` : ''}</span></h2>
    <p class="muted no-print">Total = inductions before the platform (typed in once per member) + inductions recorded here. Click <b>Set ‘before platform’</b> to enter a member's past count.</p>
    <div class="row no-print" style="margin-bottom:14px">
      <select id="fc"><option value="">All chapters</option>${chs.map(c => opt(c.id, c.name, f.chapter_id)).join('')}</select>
      <label class="muted" style="margin:0">From</label><input type="date" id="ff" value="${esc(f.from)}">
      <label class="muted" style="margin:0">To</label><input type="date" id="ft" value="${esc(f.to)}"></div>
    ${table([{ h: '#', num: 1, f: r => r.rank },
      { h: 'Member', f: r => `${star(r)}<b>${esc(r.member)}</b><br><span class="muted">${esc(r.business || '')}</span>` },
      ...(chs.length > 1 ? [{ h: 'Chapter', f: r => esc(r.chapter) }] : []),
      { h: 'Before platform', num: 1, f: r => `${r.before} <button class="btn sm ghost no-print" data-b="${r.id}">Set ‘before platform’</button>` },
      { h: 'Recorded here', num: 1, f: r => r.recorded },
      { h: 'Total', num: 1, f: r => `<b>${r.inductions_total}</b>` },
      { h: 'Last induction', f: r => r.last_induction ? esc(r.last_induction) : '<span class="muted">–</span>' },
      { h: 'In these dates', num: 1, f: r => r.inductions ? `<b>${r.inductions}</b>` : '<span class="muted">0</span>' }], rows, 'No members')}
    <h2>Latest inductions <span class="muted" style="font-weight:normal;font-size:14px">· ${esc(f.from)} to ${esc(f.to)}</span></h2>
    ${table([{ h: 'Date', f: r => esc(day(r.inducted_on)) },
      { h: 'New member', f: r => `<b>${esc(r.name)}</b><br><span class="muted">${esc(r.business_name || '')}</span>` },
      { h: 'Inducted by', f: r => esc(r.inducted_by_name) },
      ...(chs.length > 1 ? [{ h: 'Chapter', f: r => esc(r.chapter) }] : [])], data.latest, 'No inductions recorded in these dates')}`;
  const save = patch => { sessionStorage.setItem('indf', JSON.stringify({ ...f, ...patch })); render(); };
  $('#fc').onchange = e => save({ chapter_id: e.target.value });
  $('#ff').onchange = e => save({ from: e.target.value });
  $('#ft').onchange = e => save({ to: e.target.value });
  $('#pr').onclick = () => window.print();
  $('#dl').onclick = async () => {
    params.set('format', 'csv');
    const blob = await run(() => api('/api/admin/reports/inductions?' + params));
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `inductions-${today}.csv`; a.click();
  };
  $('#rec').onclick = () => recordInduction(chs, f.chapter_id);
  $$('[data-b]', main).forEach(b => (b.onclick = () => {
    const r = rows.find(x => x.id == b.dataset.b);
    modal('Inductions before the platform: ' + r.member, `<p class="muted">How many members did ${esc(r.member)} induct before you started using the platform?
      Enter it once; inductions recorded here are added on top.</p>
      ${field('Members inducted before the platform', `<input name="inductions_before" type="number" min="0" step="1" value="${esc(r.before)}" required>`)}`,
      [{ label: 'Save', onClick: async (f2, close) => {
        await run(() => api('/api/admin/members/' + r.id, { method: 'PATCH', body: { inductions_before: Number(formValues(f2).inductions_before || 0) } }), 'Saved');
        close(); render();
      } }]);
  }));
  if ($('#thr')) $('#thr').onclick = e => {
    e.preventDefault();
    modal('Star members above', `${field('Star members with more than this many inductions', `<input name="induction_star_threshold" type="number" min="0" step="1" value="${esc(n)}" required>`)}`,
      [{ label: 'Save', onClick: async (f2, close) => {
        await run(() => api('/api/admin/settings', { method: 'PUT', body: { induction_star_threshold: Number(formValues(f2).induction_star_threshold || 0) } }), 'Saved');
        close(); render();
      } }]);
  };
};

/** Record that a member was inducted by another member of the same chapter. */
async function recordInduction(chs, chapterId) {
  let chId = chapterId || chs[0]?.id;
  if (!chId) return toast('Add a chapter first', true);
  let mates = await chapterMembers(chId);
  const newSelect = () => `<select name="member" required><option value="">— New member —</option>${mates
    .slice().sort((a, b) => (!!a.inducted_by - !!b.inducted_by) || a.name.localeCompare(b.name))
    .map(m => opt(m.id, m.name + (m.inducted_by_name ? ` (now: by ${m.inducted_by_name})` : ''), '')).join('')}</select>`;
  const { form } = modal('Record an induction', `
    ${chs.length > 1 ? field('Chapter', `<select name="chapter_id">${chs.map(c => opt(c.id, c.name, chId)).join('')}</select>`) : ''}
    <div class="field" id="rnew"><label>New member</label>${newSelect()}</div>
    <div class="field" id="rby"><label>Inducted by</label>${memberSelect(mates, '', 'inducted_by')}</div>
    ${field('Induction date', `<input name="inducted_on" type="date" value="${new Date().toISOString().slice(0, 10)}" required>`)}
    <p class="muted">Not in the list? Add the new member first under Members (you can set “Inducted by” there too).</p>`,
    [{ label: 'Save', onClick: async (f, close) => {
      const v = formValues(f);
      if (!v.member) return toast('Pick the new member', true);
      if (!v.inducted_by) return toast('Pick the member who inducted them', true);
      if (v.member === v.inducted_by) return toast("A member can't induct themselves", true);
      await run(() => api('/api/admin/members/' + v.member, { method: 'PATCH', body: { inducted_by: v.inducted_by, inducted_on: v.inducted_on || null } }), 'Induction recorded');
      close(); render();
    } }]);
  if ($('[name=chapter_id]', form)) $('[name=chapter_id]', form).onchange = async e => {
    chId = e.target.value; mates = await chapterMembers(chId);
    $('#rnew', form).innerHTML = '<label>New member</label>' + newSelect();
    $('#rby', form).innerHTML = '<label>Inducted by</label>' + memberSelect(mates, '', 'inducted_by');
  };
}

PAGES.applications = async (main, tab = 'pending') => {
  const list = await api('/api/admin/applications?status=' + tab);
  main.innerHTML = `<div class="top"><h1>Applications</h1></div>
    <div class="tabs">${['pending', 'approved', 'rejected'].map(t => `<button class="${t === tab ? 'on' : ''}" data-t="${t}">${t[0].toUpperCase() + t.slice(1)}</button>`).join('')}</div>
    ${table([
      { h: 'Applicant', f: r => `<b>${esc(r.name)}</b> ${progPill(r.programme)}<br><span class="muted">${esc(r.phone)}</span>` },
      { h: 'Business', f: r => `${esc(r.business_name)}<br><span class="muted">${esc(r.about || '')}</span>` },
      { h: 'Category', f: r => esc(r.category) + (r.category_taken_by && r.status === 'pending' ? `<br><span class="pill red">taken by ${esc(r.category_taken_by)}</span>` : '') },
      { h: 'Chapter', f: r => esc(r.chapter) }, { h: 'Invited by', f: r => r.inducted_by_name ? `<b>${esc(r.inducted_by_name)}</b>` : esc(r.reference_name || '') },
      { h: 'Applied', f: r => day(r.created_at) },
      { h: '', f: r => r.status === 'pending' ? `<div class="row"><button class="btn sm" data-ok="${r.id}">Approve</button><button class="btn sm ghost" data-no="${r.id}">Reject</button></div>` : pill(r.status) },
    ], list, 'No ' + tab + ' applications')}`;
  $$('.tabs button', main).forEach(b => (b.onclick = () => (location.hash = '#applications/' + b.dataset.t)));
  $$('[data-ok]', main).forEach(b => (b.onclick = async () => {
    const a = list.find(x => x.id == b.dataset.ok);
    const [cats, mates] = await Promise.all([categoriesFor(a.chapter_id), chapterMembers(a.chapter_id)]);
    const guess = a.visitor_invited_by || guessMember(a.reference_name, mates);
    modal('Approve ' + a.name, `
      ${field('Category', categorySelect(cats, a.category_taken_by ? '' : a.category_id))}
      ${field('Inducted by' + (a.reference_name ? ` (applicant wrote “${a.reference_name}”)` : ''), memberSelect(mates, guess))}
      ${field('Programme', `<select name="programme" id="ap-prog">${Object.entries(PROG).map(([k, v]) => opt(k, v, a.programme)).join('')}</select>`)}
      <label><input type="checkbox" name="paid" checked style="width:auto"> Fees received <span id="ap-fee"></span></label>
      <div class="grid2">${field('Payment mode', `<select name="mode">${opt('upi', 'UPI')}${opt('bank', 'Bank transfer')}${opt('cash', 'Cash')}</select>`)}
      ${field('Reference / UTR', '<input name="reference">')}</div>`,
      [{ label: 'Approve member', onClick: async (f, close) => {
        const v = formValues(f);
        if (!v.category_id) return toast('Pick a category', true);
        await run(() => api(`/api/admin/applications/${a.id}/approve`, { method: 'POST', body: {
          category_id: v.category_id, programme: v.programme, inducted_by: v.inducted_by || null, payment: v.paid ? { mode: v.mode, reference: v.reference } : null } }), 'Member approved');
        close(); render();
      } }]);
    const feeTxt = () => {
      const p = $('#ap-prog').value, j = Number(progJoin(p) || 0);
      $('#ap-fee').textContent = `(${j ? 'joining ' + money(j) + ' + ' : ''}annual ${money(progFee(p))}${p !== 'business' ? ', launch offer' : ''})`;
    };
    $('#ap-prog').onchange = feeTxt; feeTxt();
  }));
  $$('[data-no]', main).forEach(b => (b.onclick = () => modal('Reject application', field('Reason (internal)', '<textarea name="notes"></textarea>'),
    [{ label: 'Reject', cls: 'danger', onClick: async (f, close) => {
      await run(() => api(`/api/admin/applications/${b.dataset.no}/reject`, { method: 'POST', body: formValues(f) }), 'Rejected');
      close(); render();
    } }])));
};

PAGES.visitors = async main => {
  const [list, members] = await Promise.all([api('/api/admin/visitors'), api('/api/admin/members?status=active')]);
  const statuses = ['booked', 'attended', 'applied', 'no_show', 'not_interested'];
  main.innerHTML = `<div class="top"><h1>Visitors</h1><span class="muted">Booked through the website. Follow up within 48 hours.</span></div>
    ${table([
      { h: 'Visitor', f: r => `<b>${esc(r.name)}</b><br><a href="https://wa.me/${esc(r.phone.replace('+', ''))}" target="_blank">${esc(r.phone)}</a>` },
      { h: 'Business', f: r => `${esc(r.business_name || '')}<br><span class="muted">${esc(r.category_text || '')}</span>` },
      { h: 'Chapter', f: r => esc(r.chapter) }, { h: 'Visit date', f: r => esc(r.visit_date || '') },
      { h: 'Invited by', f: r => memberSelect(members.filter(m => m.chapter_id === r.chapter_id), r.invited_by, 'invited_by', null, r.invited_by_name).replace('<select ', `<select data-i="${r.id}" `) },
      { h: 'Status', f: r => `<select data-v="${r.id}">${statuses.map(s => opt(s, s.replace('_', ' '), r.status)).join('')}</select>` },
    ], list, 'No visitors yet')}`;
  $$('[data-v]', main).forEach(s => (s.onchange = () => run(() => api('/api/admin/visitors/' + s.dataset.v, { method: 'PATCH', body: { status: s.value } }), 'Updated')));
  $$('[data-i]', main).forEach(s => (s.onchange = () => run(() => api('/api/admin/visitors/' + s.dataset.i, { method: 'PATCH', body: { invited_by: s.value || null } }), 'Updated')));
};

PAGES.members = async (main, chapterId = '') => {
  const chs = await chapters();
  const load = q => {
    const params = new URLSearchParams();
    if (chapterId) params.set('chapter_id', chapterId);
    if (q) params.set('q', q);
    return api('/api/admin/members?' + params);
  };
  const q = sessionStorage.getItem('mq') || '';
  const list = await load(q);
  main.innerHTML = `<div class="top"><h1>Members</h1><div class="row">
      <div class="search-in">${icon('search')}<input id="q" type="search" placeholder="Search name, business, phone  ( / )" value="${esc(q)}"></div>
      <select id="ch"><option value="">All chapters</option>${chs.map(c => opt(c.id, c.name, chapterId)).join('')}</select>
      <button class="btn" id="add">Add member</button></div></div>
    <div id="mt"></div>`;
  let timer;
  $('#q').oninput = e => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const v = e.target.value.trim();
      sessionStorage.setItem('mq', v);
      try { drawMembers(main, await load(v), chs); } catch (err) { if (err !== STALE) toast(err.message, true); }
    }, 250);
  };
  $('#ch').onchange = e => (location.hash = '#members/' + e.target.value);
  $('#add').onclick = () => memberForm(null, chs, chapterId);
  drawMembers(main, list, chs);
};

function drawMembers(main, list, chs) {
  const today = new Date().toISOString().slice(0, 10);
  $('#mt', main).innerHTML = `${table([
      { h: 'Member', f: r => `<b>${esc(r.name)}</b>${r.leader_title ? ' ' + pill(r.leader_title, 'approved') : ''} ${progPill(r.programme)}<br><span class="muted">${esc(r.phone || '')}</span>` },
      { h: 'Business', f: r => `${esc(r.business_name || '')}<br><span class="muted">${esc(r.category || '')}</span>` },
      { h: 'Chapter', f: r => esc(r.chapter) },
      { h: 'Inducted by', f: r => r.inducted_by_name ? `${esc(r.inducted_by_name)}${r.inducted_on ? `<br><span class="muted">${esc(day(r.inducted_on))}</span>` : ''}` : '<span class="muted">–</span>' },
      { h: 'Inductions done', num: 1, f: r => r.inductions ? `<b>${r.inductions}</b>` : '<span class="muted">0</span>' },
      { h: 'Membership until', f: r => r.membership_expires ? (r.membership_expires < today ? pill('expired ' + r.membership_expires, 'red') : esc(r.membership_expires)) : pill('unpaid', 'amber') },
      { h: 'Status', f: r => pill(r.status) },
      { h: 'App login', f: r => !r.phone ? pill('no mobile', 'red') : r.has_login ? pill('given', 'green') : pill('not given', 'amber') },
      { h: '', f: r => `<div class="row"><button class="btn sm alt" data-e="${r.id}">Edit</button><button class="btn sm ghost" data-l="${r.id}" title="Give or reset the member app password">${icon('key')} Login</button>${['super_admin', 'partner'].includes(r.role) ? '' : `<button class="btn sm ghost" data-a="${r.id}">Admin access</button>`}</div>` },
    ], list, 'No members found')}`;
  $$('[data-l]', main).forEach(b => (b.onclick = () => loginForm(list.find(m => m.id == b.dataset.l))));
  $$('[data-e]', main).forEach(b => (b.onclick = () => memberForm(list.find(m => m.id == b.dataset.e), chs)));
  $$('[data-a]', main).forEach(b => (b.onclick = () => {
    const m = list.find(x => x.id == b.dataset.a);
    modal('Admin panel access for ' + m.name, `<p class="muted">Gives this member an email login to the admin panel as a chapter leader.</p>
      ${field('Leader title', `<select name="leader_title">${LEADER_TITLES.map(t => opt(t, t, m.leader_title)).join('')}</select>`)}
      ${field('Email', `<input name="email" type="email" value="${esc(m.email || '')}" required>`)}
      ${field('Temporary password (min 8 characters)', '<input name="password" type="text" required minlength="8">')}`,
      [{ label: 'Give access', onClick: async (f, close) => {
        await run(() => api(`/api/admin/members/${m.id}/admin-access`, { method: 'POST', body: formValues(f) }), 'Access given. Share the password privately.');
        close(); render();
      } }]);
  }));
}

const LEADER_TITLES = ['President', 'Vice President', 'Secretary/Treasurer', 'Membership Committee', 'Visitor Host', 'Mentor Coordinator', 'Events Coordinator'];

/** Give or reset a member's app password, then show it once with copy and WhatsApp buttons. */
function loginForm(m) {
  if (!m.phone) return toast('Add a mobile number for ' + m.name + ' first (Edit)', true);
  modal('App login for ' + m.name, `<p class="muted">Members log in to the app with their mobile number <b>${esc(m.phone)}</b> and a password.
      ${m.has_login ? '<br><b>This member already has a password.</b> A new one replaces it and logs them out of other phones.' : ''}</p>
    ${field('Password (leave blank to create one)', '<input name="password" type="text" minlength="6" autocomplete="off" placeholder="e.g. kuvx-4827">')}`,
    [{ label: m.has_login ? 'Reset password' : 'Create login', onClick: async (f, close) => {
      const card = await run(() => api(`/api/admin/members/${m.id}/credentials`, { method: 'POST', body: formValues(f) }));
      close(); showLoginCards([card]);
    } }]);
}

/** Show freshly made logins once: copy, WhatsApp or download. Re-renders the page behind so login status updates. */
function showLoginCards(cards) {
  render();
  const all = cards.map(c => c.message).join('\n\n');
  modal(cards.length === 1 ? 'Login ready' : `${cards.length} logins ready`, `<p class="muted">Passwords are shown only now. Share them privately, by WhatsApp or in person.</p>
    <div class="cred-list">${cards.map((c, i) => `<div class="cred"><div><b>${esc(c.name)}</b><br><span class="muted">${esc(c.phone)}</span></div>
      <code class="pw">${esc(c.password)}</code><div class="row"><button type="button" class="btn sm ghost" data-cp="${i}">Copy</button>
      <a class="btn sm alt" target="_blank" rel="noopener" href="${esc(waLink(c.phone, c.message))}">WhatsApp</a></div></div>`).join('') || '<div class="empty">Everyone already has a login.</div>'}</div>`,
    cards.length ? [{ label: 'Download list', cls: 'ghost', onClick: async () => download('member-logins.csv', 'Name,Mobile,Password,App link\n' + cards.map(c => [c.name, c.phone, c.password, c.app_url].map(csvCell).join(',')).join('\n')) },
      { label: 'Copy all', onClick: async () => copyText(all, 'All logins copied') }] : []);
  $$('[data-cp]').forEach(b => (b.onclick = () => copyText(cards[+b.dataset.cp].message, 'Login message copied')));
}

async function memberForm(m, chs, chapterId) {
  const chId = m?.chapter_id || chapterId || chs[0]?.id;
  const [cats, mates] = await Promise.all([categoriesFor(chId), chapterMembers(chId)]);
  const { form } = modal(m ? 'Edit ' + m.name : 'Add member', `
    <div class="grid2">${field('Full name', `<input name="name" value="${esc(m?.name || '')}" required>`)}
    ${field('Mobile (used to log in)', `<input name="phone" inputmode="tel" value="${esc(m?.phone || '')}" ${m ? '' : 'required'} placeholder="98765 43210">`)}
    ${field('Business name', `<input name="business_name" value="${esc(m?.business_name || '')}">`)}
    ${field('Email', `<input name="email" type="email" value="${esc(m?.email || '')}">`)}
    ${field('Chapter', `<select name="chapter_id">${chs.map(c => opt(c.id, c.name, chId)).join('')}</select>`)}
    <div class="field" id="catf"><label>Category</label>${categorySelect(cats, m?.category_id)}</div>
    ${field('Membership valid until', `<input name="membership_expires" type="date" value="${esc(m?.membership_expires || '')}">`)}
    <div class="field" id="indf"><label>Inducted by (the member who brought them in)</label>${memberSelect(mates, m?.inducted_by, 'inducted_by', m?.id, m?.inducted_by_name)}</div>
    ${field('Induction date', `<input name="inducted_on" type="date" value="${esc(day(m?.inducted_on))}">`)}
    ${m ? field('Members they inducted before the platform', `<input name="inductions_before" type="number" min="0" step="1" value="${esc(m.inductions_before || 0)}">`) : ''}
    ${m ? field('Leader title', `<select name="leader_title"><option value="">— None —</option>${LEADER_TITLES.map(t => opt(t, t, m.leader_title)).join('')}</select>`) : ''}
    ${m ? field('Status', `<select name="status">${opt('active', 'Active', m.status)}${opt('inactive', 'Inactive (blocks app login)', m.status)}</select>`) : ''}
    ${m && isHQ() ? field('Role', `<select name="role">${['member', 'chapter_leader', 'partner', 'super_admin'].map(r => opt(r, r.replace('_', ' '), m.role)).join('')}</select>`) : ''}
    </div><p class="muted">Fees for new members are recorded under Payments.${m?.inductions ? ` ${esc(m.name)} has inducted <b>${m.inductions}</b> member${m.inductions === 1 ? '' : 's'} till date.` : ''}</p>`,
    [{ label: m ? 'Save' : 'Add member', onClick: async (f, close) => {
      const v = formValues(f);
      Object.keys(v).forEach(k => { if (v[k] === '') v[k] = null; });
      if (m) { if (!v.phone || v.phone === m.phone) delete v.phone; await run(() => api('/api/admin/members/' + m.id, { method: 'PATCH', body: v }), 'Saved'); }
      else await run(() => api('/api/admin/members', { method: 'POST', body: v }), 'Member added');
      close(); render();
    } }]);
  $('[name=chapter_id]', form).onchange = async e => {
    $('#catf', form).innerHTML = '<label>Category</label>' + categorySelect(await categoriesFor(e.target.value), m?.category_id);
    const keep = $('[name=inducted_by]', form).value;
    $('#indf', form).innerHTML = '<label>Inducted by (the member who brought them in)</label>' + memberSelect(await chapterMembers(e.target.value), keep, 'inducted_by', m?.id, m?.inducted_by_name);
  };
}

const CH_TYPE = { mixed: 'Mixed', women: 'Women-only', campus: 'Campus (college)' };
const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];

async function chapterForm(c) {
  const cities = c ? [] : await api('/api/admin/cities');
  if (!c && !cities.length) return toast('Add a city first (Cities & partners)', true);
  modal(c ? 'Edit ' + c.name : 'Add chapter', `
    ${field('Chapter name', `<input name="name" value="${esc(c?.name || '')}" required>`)}
    ${c ? '' : field('City', `<select name="city_id">${cities.map(x => opt(x.id, x.name)).join('')}</select>`)}
    <div class="grid2">${field('Meeting day', `<select name="meeting_day">${DAYS.map(d => opt(d, d, c?.meeting_day || 'Wednesday')).join('')}</select>`)}
    ${field('Start time', `<input name="meeting_time" type="time" value="${esc(c?.meeting_time || '07:30')}">`)}</div>
    ${field('Venue', `<input name="venue" value="${esc(c?.venue || '')}" placeholder="Hotel, hall or address">`)}
    <div class="grid2">${field('Status', `<select name="status">${opt('forming', 'Forming', c?.status)}${opt('active', 'Active', c?.status)}${opt('closed', 'Closed', c?.status)}</select>`)}
    ${field('Chapter type', `<select name="chapter_type">${Object.entries(CH_TYPE).map(([k, v]) => opt(k, v, c?.chapter_type || 'mixed')).join('')}</select>`)}</div>
    ${field('About this chapter (shown to members)', `<textarea name="about" placeholder="Who we are, what we do, how meetings run…">${esc(c?.about || '')}</textarea>`)}
    <label class="check"><input type="checkbox" name="category_exclusive" ${!c || c.category_exclusive ? 'checked' : ''}> Only one member per business category
      <span class="muted">(untick if two members may share a category, e.g. two CAs)</span></label>`,
    [{ label: 'Save', onClick: async (f, close) => {
      const v = formValues(f);
      v.category_exclusive = f.category_exclusive.checked ? 1 : 0;
      await run(() => c ? api('/api/admin/chapters/' + c.id, { method: 'PATCH', body: v }) : api('/api/admin/chapters', { method: 'POST', body: v }), 'Saved');
      close(); render();
    } }]);
}
PAGES.chapters = async main => {
  const chs = await chapters(true);
  main.innerHTML = `<div class="top"><h1>Chapters</h1>${isHQorPartner() ? '<button class="btn" id="add">Add chapter</button>' : ''}</div>
    ${table([
      { h: 'Chapter', f: r => `<a href="#chapter/${r.id}"><b>${esc(r.name)}</b></a><br><span class="muted">${esc(r.city)}</span>` },
      { h: 'Meets', f: r => `${esc(r.meeting_day)} ${esc(r.meeting_time)}<br><span class="muted">${esc(r.venue || '')}</span>` },
      { h: 'Status', f: r => pill(r.status) }, { h: 'Type', f: r => CH_TYPE[r.chapter_type] || 'Mixed' }, { h: 'Members', num: 1, f: r => r.members },
      { h: '', f: r => `<div class="row"><a class="btn sm" href="#chapter/${r.id}">Open</a><button class="btn sm alt" data-e="${r.id}">Edit</button><button class="btn sm ghost" data-s="${r.id}">Seats</button><button class="btn sm ghost" data-r="${r.id}">Scores</button></div>` },
    ], chs, 'No chapters yet')}`;
  if ($('#add')) $('#add').onclick = () => chapterForm(null);
  $$('[data-e]', main).forEach(b => (b.onclick = () => chapterForm(chs.find(c => c.id == b.dataset.e))));
  $$('[data-s]', main).forEach(b => (b.onclick = async () => {
    const seats = await api(`/api/admin/chapters/${b.dataset.s}/seats`);
    const filled = seats.filter(s => s.member_id), core = seats.filter(s => s.priority === 'Core' && !s.member_id);
    modal('Category seats', `<p class="muted">${filled.length} filled · open Core seats to fill next: ${core.length}</p>
      ${table([{ h: 'Category', f: r => esc(r.name) }, { h: 'Priority', f: r => pill(r.priority) },
        { h: 'Member', f: r => r.member ? esc(r.member) : '<span class="muted">open</span>' }], filled.concat(core))}`);
  }));
  $$('[data-r]', main).forEach(b => (b.onclick = async () => {
    const rep = await api(`/api/admin/chapters/${b.dataset.r}/report`);
    modal('Member scores (last 90 days)', table([
      { h: 'Member', f: r => esc(r.name) }, { h: 'Score', num: 1, f: r => `${pill(r.score, r.score_colour)}` },
      { h: 'Attendance', num: 1, f: r => r.attendance_rate == null ? '–' : Math.round(r.attendance_rate * 100) + '%' },
      { h: 'Referrals given', num: 1, f: r => r.referrals_given }, { h: '1-2-1s', num: 1, f: r => r.one_to_ones },
      { h: 'Business generated', num: 1, f: r => money(r.tyfcb_generated) }], rep));
  }));
};

PAGES.meetings = async (main, chapterId) => {
  const chs = await chapters();
  chapterId = chapterId || chs[0]?.id || '';
  const list = chapterId ? await api('/api/admin/meetings?chapter_id=' + chapterId) : [];
  main.innerHTML = `<div class="top"><h1>Meetings</h1><div class="row">
      <select id="ch">${chs.map(c => opt(c.id, c.name, chapterId)).join('')}</select>
      <button class="btn alt" id="gen">Create next 8 weeks</button><button class="btn" id="one">Add one meeting</button></div></div>
    ${table([
      { h: 'Date', f: r => `<a href="#meeting/${r.id}"><b>${esc(r.meeting_date)}</b></a>` }, { h: 'Starts', f: r => esc(r.start_time) },
      { h: 'Status', f: r => pill(r.status) }, { h: 'Attended', num: 1, f: r => `${r.attended} / ${r.members}` },
      { h: 'Check-in code', f: r => `<code>${esc(r.checkin_code)}</code>` },
      { h: '', f: r => `<a class="btn sm alt" href="#meeting/${r.id}">Open</a>` }], list, 'No meetings yet. Create the next 8 weeks.')}`;
  $('#ch').onchange = e => (location.hash = '#meetings/' + e.target.value);
  $('#gen').onclick = () => run(() => api('/api/admin/meetings/generate', { method: 'POST', body: { chapter_id: chapterId, weeks: 8 } })).then(r => { toast(r.created + ' meetings created'); render(); });
  $('#one').onclick = () => modal('Add meeting', `<div class="grid2">${field('Date', '<input type="date" name="meeting_date" required>')}${field('Start time (optional)', '<input type="time" name="start_time">')}</div>`,
    [{ label: 'Add', onClick: async (f, close) => {
      const v = formValues(f); if (!v.start_time) delete v.start_time;
      await run(() => api('/api/admin/meetings', { method: 'POST', body: { chapter_id: chapterId, ...v } }), 'Meeting added'); close(); render();
    } }]);
};

PAGES.meeting = async (main, id) => {
  const m = await api('/api/admin/meetings/' + id);
  const statuses = ['present', 'late', 'substitute', 'medical', 'absent'];
  const ATT = ['present', 'late', 'substitute', 'medical'];
  const counts = () => {
    const c = { here: 0, absent: 0, unmarked: 0 };
    m.attendance.forEach(a => (ATT.includes(a.status) ? c.here++ : a.status === 'absent' ? c.absent++ : c.unmarked++));
    return c;
  };
  const summary = () => { const c = counts(); return `${c.here} attended · ${c.absent} absent · ${c.unmarked} not marked · ${m.attendance.length} members`; };
  const open = m.status === 'scheduled';
  main.innerHTML = `<div class="top"><div><h1>${esc(m.chapter)} · ${esc(m.meeting_date)}</h1><div class="muted">Starts ${esc(m.start_time)} ${pill(m.status)}</div></div><div class="row">
      <a class="btn ghost" href="#meetings/${m.chapter_id}">Back</a>
      <a class="btn ghost" href="#attendance/${m.chapter_id}">Register</a>
      <button class="btn ghost" id="edm">Edit / cancel</button>
      ${open ? '<button class="btn alt" id="nc">New code</button><button class="btn" id="close">Close meeting</button>' : ''}</div></div>
    <div class="meet-grid">
      <div class="card code-box">${open ? `<div class="muted">Members scan this QR in the app, or type the code</div>
        <div id="qr"></div><div class="code">${esc(m.checkin_code)}</div>
        <div class="muted">Late after ${esc(S.cfg.late_after_minutes ?? 10)} minutes.</div>` : `<div class="muted">This meeting is ${esc(m.status)}. You can still correct attendance.</div>`}
        ${m.notes ? `<p style="text-align:left;margin-bottom:0"><b>Notes:</b> ${esc(m.notes)}</p>` : ''}</div>
      <div><div class="top" style="margin-bottom:10px"><h2 style="margin:0" id="sum">${summary()}</h2></div>
      <div class="row" style="margin-bottom:10px">
        <div class="search-in">${icon('search')}<input id="q" type="search" placeholder="Find a member  ( / )"></div>
        <button class="btn sm alt" data-bulk="present">Mark the rest present</button>
        <button class="btn sm ghost" data-bulk="absent">Mark the rest absent</button></div>
      <div id="att"></div></div></div>`;
  const draw = (q = '') => {
    const rows = m.attendance.filter(a => !q || (a.name + ' ' + (a.business_name || '')).toLowerCase().includes(q));
    $('#att', main).innerHTML = table([{ h: 'Member', f: r => `${esc(r.name)}<br><span class="muted">${esc(r.business_name || '')}</span>` },
      { h: 'Checked in', f: r => r.checked_in_at ? esc(String(r.checked_in_at).slice(11, 16)) : '' },
      { h: 'Status', f: r => `<div class="seg" data-u="${r.user_id}">${statuses.map(s => `<button type="button" class="${r.status === s ? 'on ' + s : ''}" data-s="${s}" title="${s}">${s === 'substitute' ? 'Sub' : s === 'medical' ? 'Med' : s[0].toUpperCase() + s.slice(1)}</button>`).join('')}</div>` }],
      rows, q ? 'No member matches' : 'No active members in this chapter');
    $$('.seg', main).forEach(seg => seg.onclick = async e => {
      const b = e.target.closest('button'); if (!b) return;
      const a = m.attendance.find(x => x.user_id == seg.dataset.u);
      const status = a.status === b.dataset.s ? null : b.dataset.s;      // clicking the current status clears it
      await run(() => api(`/api/admin/meetings/${id}/attendance`, { method: 'POST', body: { user_id: a.user_id, status } }));
      a.status = status;
      $$('button', seg).forEach(x => (x.className = x.dataset.s === status ? 'on ' + status : ''));
      $('#sum', main).textContent = summary();
    });
  };
  draw();
  if (open) drawQR(m.checkin_code);
  $('#q', main).oninput = e => draw(e.target.value.trim().toLowerCase());
  $$('[data-bulk]', main).forEach(b => (b.onclick = async () => {
    const n = counts().unmarked;
    if (!n) return toast('Everyone is already marked');
    const r = await run(() => api(`/api/admin/meetings/${id}/attendance/bulk`, { method: 'POST', body: { status: b.dataset.bulk } }));
    toast(`${r.marked} marked ${b.dataset.bulk}`); render();
  }));
  $('#edm').onclick = () => modal('Edit meeting', `<div class="grid2">${field('Start time', `<input type="time" name="start_time" value="${esc(m.start_time)}">`)}
      ${field('Status', `<select name="status">${opt('scheduled', 'Scheduled', m.status)}${opt('closed', 'Closed', m.status)}${opt('cancelled', 'Cancelled (not counted)', m.status)}</select>`)}</div>
      ${field('Notes (speaker, agenda, why cancelled…)', `<textarea name="notes">${esc(m.notes || '')}</textarea>`)}`,
    [{ label: 'Save', onClick: async (f, close) => { await run(() => api('/api/admin/meetings/' + id, { method: 'PATCH', body: formValues(f) }), 'Saved'); close(); render(); } }]);
  if ($('#nc')) $('#nc').onclick = () => run(() => api(`/api/admin/meetings/${id}/new-code`, { method: 'POST' }), 'New code made').then(render);
  if ($('#close')) $('#close').onclick = () => modal('Close meeting?', `<p>${counts().unmarked} members without a mark will be marked absent.</p>`,
    [{ label: 'Close meeting', onClick: async (f, close) => { await run(() => api(`/api/admin/meetings/${id}/close`, { method: 'POST' }), 'Meeting closed'); close(); render(); } }]);
};

// ------------------------------------------------------------------ chapter page
PAGES.chapter = async (main, id) => {
  if (!id) { location.hash = '#chapters'; return; }
  const c = await api(`/api/admin/chapters/${id}/details`);
  const kpi = (v, l) => `<div class="card kpi"><b>${esc(v)}</b><span>${esc(l)}</span></div>`;
  main.innerHTML = `<div class="top"><div><h1>${esc(c.name)}</h1><div class="muted">${esc(c.city)}${c.state ? ', ' + esc(c.state) : ''} · ${pill(c.status)} ${c.chapter_type !== 'mixed' ? pill(CH_TYPE[c.chapter_type], 'scheduled') : ''}</div></div>
      <div class="row"><button class="btn ghost" id="ed">Edit</button><button class="btn ghost" id="imp">${icon('upload')} Import members</button>
      <button class="btn alt" id="logins">${icon('key')} Give app logins</button><a class="btn" href="#attendance/${c.id}">${icon('attendance')} Attendance</a></div></div>
    <div class="cards">${kpi(c.member_count, 'Active members')}${kpi(c.category_count, 'Business categories')}
      ${kpi(c.attendance_pct_90d == null ? '–' : c.attendance_pct_90d + '%', 'Attendance (90 days)')}${kpi(c.meetings_held_90d, 'Meetings held (90 days)')}
      ${kpi(c.referrals_90d, 'Referrals (90 days)')}${kpi(money(c.business_closed_total), 'Business closed')}
      ${kpi(`${c.with_login} / ${c.member_count}`, 'Members with app login')}${c.pending_applications ? kpi(c.pending_applications, 'Applications waiting') : ''}</div>
    <div class="chapter-grid">
      <div class="card"><h2 style="margin-top:0">About</h2>${c.about ? `<p class="pre">${esc(c.about)}</p>` : '<p class="muted">No description yet. Use Edit to add one: members see it in the app.</p>'}
        <table class="mini"><tr><td>Meets</td><td class="num">${esc(c.meeting_day)}s at ${esc(c.meeting_time)}</td></tr>
        <tr><td>Venue</td><td class="num">${esc(c.venue || '—')}</td></tr>
        <tr><td>Categories</td><td class="num">${c.category_exclusive ? 'One member per category' : 'Members may share a category'}</td></tr>
        <tr><td>Started</td><td class="num">${esc(day(c.created_at))}</td></tr></table></div>
      <div class="card"><h2 style="margin-top:0">Leadership team</h2>${c.leaders.length ? `<table class="mini">${c.leaders.map(l => `<tr><td><b>${esc(l.name)}</b><br><span class="muted">${esc(l.business_name || '')}</span></td><td class="num">${esc(l.leader_title || 'Leader')}</td></tr>`).join('')}</table>`
        : '<p class="muted">No leaders yet. Open a member (Edit) and choose a leader title.</p>'}</div>
      <div class="card"><h2 style="margin-top:0">Upcoming meetings</h2>${c.upcoming_meetings.length ? `<table class="mini">${c.upcoming_meetings.map(m => `<tr><td><a href="#meeting/${m.id}">${esc(m.meeting_date)}</a></td><td class="num">${esc(m.start_time)}</td></tr>`).join('')}</table>`
        : `<p class="muted">None scheduled.</p><a class="btn sm alt" href="#meetings/${c.id}">Schedule meetings</a>`}
        <h2>Top inducters</h2>${c.top_inducters.length ? `<table class="mini">${c.top_inducters.map(t => `<tr><td><b>${esc(t.name)}</b><br><span class="muted">${esc(t.business_name || '')}</span></td><td class="num">${t.inductions}</td></tr>`).join('')}</table><a class="btn sm ghost" href="#inductions">Inductions</a>`
          : '<p class="muted">No inductions recorded yet. Set "Inducted by" on a member (Edit) or when approving an application.</p>'}
        ${c.industry_groups.length ? `<h2>Industries</h2><table class="mini">${c.industry_groups.map(g => `<tr><td>${esc(g.group)}</td><td class="num">${g.categories}</td></tr>`).join('')}</table>` : ''}</div>
    </div>
    <div class="top" style="margin:22px 0 10px"><h2 style="margin:0">Members (${c.member_count})</h2>
      <div class="row"><div class="search-in">${icon('search')}<input id="q" type="search" placeholder="Search name, business, category  ( / )"></div>
      <a class="btn sm ghost" href="#members/${c.id}">Manage members</a></div></div>
    <div id="mlist"></div>`;
  const draw = q => {
    const rows = c.members.filter(m => !q || [m.name, m.business_name, m.category, m.phone].join(' ').toLowerCase().includes(q));
    $('#mlist', main).innerHTML = table([
      { h: '#', num: 1, f: (r, i) => i + 1 },
      { h: 'Member', f: r => `<b>${esc(r.name)}</b>${r.leader_title ? ' ' + pill(r.leader_title, 'approved') : ''}<br><span class="muted">${esc(r.business_name || '')}</span>` },
      { h: 'Category', f: r => `${esc(r.category || '—')}<br><span class="muted">${esc(r.industry_group || '')}</span>` },
      { h: 'Mobile', f: r => r.phone ? `<a href="tel:${esc(r.phone)}">${esc(r.phone)}</a>` : pill('missing', 'red') },
      { h: 'App login', f: r => !r.phone ? '' : r.has_login ? pill('given', 'green') : `<button class="btn sm ghost" data-l="${r.id}">${icon('key')} Give</button>` }],
      rows, q ? 'No member matches' : 'No members yet. Use Import members to load the chapter roster.');
    $$('[data-l]', main).forEach(b => (b.onclick = () => loginForm(c.members.find(m => m.id == b.dataset.l))));
  };
  draw('');
  $('#q', main).oninput = e => draw(e.target.value.trim().toLowerCase());
  $('#ed').onclick = () => chapterForm(c);
  $('#imp').onclick = () => importForm(c);
  $('#logins').onclick = () => {
    const missing = c.members.filter(m => m.phone && !m.has_login).length;
    modal('Give app logins', `<p>Creates a password for <b>${missing}</b> member${missing === 1 ? '' : 's'} who ${missing === 1 ? 'has' : 'have'} a mobile number but no login yet.
      Members then log in to the app with their mobile number and that password.</p>
      ${c.without_phone ? `<p class="muted">${c.without_phone} member${c.without_phone === 1 ? ' has' : 's have'} no mobile number: add one under Members first.</p>` : ''}
      <label class="check"><input type="checkbox" name="reset_all"> Also reset the passwords of members who already have one</label>`,
      [{ label: 'Create logins', onClick: async (f, close) => {
        const r = await run(() => api(`/api/admin/chapters/${c.id}/credentials`, { method: 'POST', body: { reset_all: f.reset_all.checked } }));
        close(); showLoginCards(r.logins);
      } }]);
  };
};

/** Import a roster from a CSV file or pasted spreadsheet rows: preview first, then save. */
function importForm(c) {
  const { form } = modal('Import members into ' + c.name, `<p class="muted">Upload a CSV file (Excel: File › Save as › CSV) or paste rows copied from a spreadsheet.
      The first row must name the columns: <b>Name</b>, <b>Phone</b>, <b>Category</b>, and optionally <b>Business</b>, <b>Email</b>, <b>Title</b>.
      "Anand Raju (Ideal Drapes)" is read as name + business. Members already in the list (same mobile) are updated, not added twice.</p>
    ${field('CSV file', '<input type="file" name="file" accept=".csv,.txt,text/csv">')}
    ${field('…or paste here', '<textarea name="csv" rows="7" placeholder="Name,Phone,Category,Business\nAbhishek Thunga,9900066693,Digital & Virtual Tours,Turiya"></textarea>')}
    <div id="imp-out"></div>`,
    [{ label: 'Preview', cls: 'ghost', onClick: f => go(f, true) }, { label: 'Import', onClick: f => go(f, false) }]);
  form.file.onchange = async () => { const file = form.file.files[0]; if (file) form.csv.value = await file.text(); };
  const go = async (f, dry) => {
    const text = f.csv.value;
    if (!text.trim()) return toast('Choose a file or paste the rows first', true);
    const r = await run(() => api(`/api/admin/chapters/${c.id}/import`, { method: 'POST', body: { csv: text, dry_run: dry } }));
    $('#imp-out', f).innerHTML = `<div class="card flat" style="margin-top:14px"><b>${dry ? 'Preview: nothing saved yet' : 'Import finished'}</b><br>
      ${r.created} ${dry ? 'to add' : 'added'} · ${r.updated} ${dry ? 'to update' : 'updated'} · ${r.skipped} skipped${r.categories_created.length ? ` · ${r.categories_created.length} new categories` : ''}
      ${r.rows.filter(x => x.notes.length || x.action === 'skipped').map(x => `<div class="muted" style="margin-top:6px">Line ${x.row} · ${esc(x.name)}: ${esc(x.notes.join('; ') || x.action)}</div>`).join('')}</div>`;
    if (!dry) { toast(`${r.created} added, ${r.updated} updated`); setTimeout(render, 50); }
  };
}

// ------------------------------------------------------------------ attendance register
const MARK = { present: 'P', late: 'L', substitute: 'S', medical: 'M', absent: 'A' };
const CYCLE = [null, 'present', 'late', 'absent', 'substitute', 'medical'];
PAGES.attendance = async (main, chapterId) => {
  const chs = await chapters();
  if (!chs.length) { main.innerHTML = '<div class="top"><h1>Attendance</h1></div><div class="empty">No chapters yet.</div>'; return; }
  chapterId = chapterId || chs[0].id;
  const f = JSON.parse(sessionStorage.getItem('attf') || '{}');
  const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  f.to = f.to || iso(new Date()); f.from = f.from || iso(new Date(Date.now() - 90 * 864e5));
  const qs = `from=${f.from}&to=${f.to}`;
  const r = await api(`/api/admin/chapters/${chapterId}/attendance?${qs}`);
  const ms = r.meetings;
  const avg = (() => { const v = r.members.filter(u => u.attendance_pct != null); return v.length ? Math.round(v.reduce((a, u) => a + u.attendance_pct, 0) / v.length) : null; })();
  const low = r.members.filter(u => u.attendance_pct != null && u.attendance_pct < 75).length;
  const pctPill = p => p == null ? '<span class="muted">–</span>' : `<span class="pill ${p >= 90 ? 'green' : p >= 75 ? 'amber' : 'red'}">${p}%</span>`;
  main.innerHTML = `<div class="print-head"><b>${esc(S.cfg.brand_name)}</b> · Attendance register · ${esc(r.chapter.name)} · ${esc(f.from)} to ${esc(f.to)}</div>
    <div class="top"><h1>Attendance register</h1><div class="row no-print">
      <button class="btn alt" id="dl">Download Excel</button><button class="btn ghost" id="pr">Print / PDF</button></div></div>
    <div class="row no-print" style="margin-bottom:14px">
      <select id="ch">${chs.map(c => opt(c.id, c.name, chapterId)).join('')}</select>
      <label class="muted" style="margin:0">From</label><input type="date" id="ff" value="${esc(f.from)}">
      <label class="muted" style="margin:0">To</label><input type="date" id="ft" value="${esc(f.to)}">
      <a class="btn ghost" href="#meetings/${chapterId}">Meetings</a></div>
    <div class="cards">
      <div class="card kpi"><b>${ms.filter(m => m.status !== 'cancelled').length}</b><span>Meetings in these dates</span></div>
      <div class="card kpi"><b>${avg == null ? '–' : avg + '%'}</b><span>Average attendance</span></div>
      <div class="card kpi"><b>${low}</b><span>Members below 75%</span></div>
      <div class="card kpi"><b>${r.members.length}</b><span>Active members</span></div></div>
    <p class="muted no-print">Click a box to change it: blank → <b>P</b>resent → <b>L</b>ate → <b>A</b>bsent → <b>S</b>ubstitute → <b>M</b>edical → blank. Cancelled meetings are not counted.</p>
    ${ms.length ? `<div class="tbl-wrap reg-wrap"><table class="reg"><thead><tr><th class="sticky-col">Member</th>
      ${ms.map(m => `<th class="c ${m.status === 'cancelled' ? 'cancelled' : ''}" title="${esc(m.status)}"><a href="#meeting/${m.id}">${esc(m.meeting_date.slice(8))}/${esc(m.meeting_date.slice(5, 7))}</a></th>`).join('')}
      <th class="num">Attended</th><th class="num">%</th></tr></thead>
      <tbody>${r.members.map(u => `<tr><td class="sticky-col"><b>${esc(u.name)}</b><br><span class="muted">${esc(u.business_name || '')}</span></td>
        ${ms.map(m => { const s = u.marks[m.id]; return `<td class="c"><button class="mk ${s || ''}" data-m="${m.id}" data-u="${u.id}" ${m.status === 'cancelled' ? 'disabled' : ''} title="${esc(s || 'not marked')}">${s ? MARK[s] : ''}</button></td>`; }).join('')}
        <td class="num">${u.attended} / ${u.marked}</td><td class="num">${pctPill(u.attendance_pct)}</td></tr>`).join('')}</tbody>
      <tfoot><tr><td class="sticky-col"><b>Present</b></td>${ms.map(m => `<td class="c"><b>${m.status === 'cancelled' ? '–' : m.attended}</b></td>`).join('')}<td></td><td></td></tr></tfoot></table></div>`
      : `<div class="empty">No meetings between these dates. <a href="#meetings/${chapterId}">Schedule meetings</a></div>`}`;
  const save = patch => { sessionStorage.setItem('attf', JSON.stringify({ ...f, ...patch })); render(); };
  $('#ch').onchange = e => (location.hash = '#attendance/' + e.target.value);
  $('#ff').onchange = e => save({ from: e.target.value });
  $('#ft').onchange = e => save({ to: e.target.value });
  $('#pr').onclick = () => window.print();
  $('#dl').onclick = async () => {
    const blob = await run(() => api(`/api/admin/chapters/${chapterId}/attendance?${qs}&format=csv`));
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `attendance-${f.from}-to-${f.to}.csv`; a.click();
  };
  $$('.mk', main).forEach(b => (b.onclick = async () => {
    const u = r.members.find(x => x.id == b.dataset.u);
    const next = CYCLE[(CYCLE.indexOf(u.marks[b.dataset.m] || null) + 1) % CYCLE.length];
    b.disabled = true;
    try {
      await run(() => api(`/api/admin/meetings/${b.dataset.m}/attendance`, { method: 'POST', body: { user_id: u.id, status: next } }));
      u.marks[b.dataset.m] = next; b.className = 'mk ' + (next || ''); b.textContent = next ? MARK[next] : ''; b.title = next || 'not marked';
    } finally { b.disabled = false; }
  }));
};

function drawQR(text) {
  const draw = () => { const el = $('#qr'); if (el && window.QRCode) { el.innerHTML = ''; new QRCode(el, { text, width: 220, height: 220 }); } };
  if (window.QRCode) return draw();
  const s = document.createElement('script');
  s.src = 'https://cdn.jsdelivr.net/npm/qrcodejs@1.0.0/qrcode.min.js';
  s.onload = draw; // if offline, the typed code still works
  document.head.appendChild(s);
}

PAGES.referrals = async main => {
  const list = await api('/api/admin/referrals');
  main.innerHTML = `<div class="top"><h1>Referrals</h1><span class="muted">${list.length} shown</span></div>
    ${table([{ h: 'Date', f: r => day(r.created_at) }, { h: 'From', f: r => esc(r.from_name) }, { h: 'To', f: r => esc(r.to_name) },
      { h: 'Contact', f: r => `${esc(r.contact_name)}<br><span class="muted">${esc(r.details || '')}</span>` },
      { h: 'Temperature', f: r => pill(r.temperature, r.temperature === 'hot' ? 'red' : r.temperature === 'warm' ? 'amber' : '') },
      { h: 'Status', f: r => pill(r.status) }, { h: 'Closed value', num: 1, f: r => r.closed_value ? money(r.closed_value) : '' },
      { h: 'Chapter', f: r => esc(r.chapter || '') }], list, 'No referrals yet')}`;
};

PAGES.enquiries = async main => {
  const list = await api('/api/admin/enquiries');
  const won = list.filter(e => e.status === 'won').length;
  main.innerHTML = `<div class="top"><h1>Website enquiries</h1><a class="btn alt" href="/directory" target="_blank">Open public directory</a></div>
    <p class="muted">Customers who found a member in the public business directory. Members follow them up in the app.</p>
    <div class="cards"><div class="card kpi"><b>${list.length}</b><span>Enquiries</span></div>
      <div class="card kpi"><b>${list.filter(e => e.status === 'new').length}</b><span>Not yet called</span></div>
      <div class="card kpi"><b>${won}</b><span>Won</span></div></div>
    ${table([{ h: 'Date', f: r => day(r.created_at) }, { h: 'Customer', f: r => `<b>${esc(r.name)}</b><br><span class="muted">${esc(r.phone)}</span>` },
      { h: 'Message', f: r => esc(r.message || '') }, { h: 'Sent to', f: r => `${esc(r.member)}<br><span class="muted">${esc(r.business_name || '')} · ${esc(r.chapter || '')}</span>` },
      { h: 'Status', f: r => pill(r.status, { new: 'amber', contacted: 'amber', won: 'green', lost: 'red' }[r.status]) }], list, 'No enquiries yet')}`;
};

PAGES.payments = async (main, tab = '') => {
  const list = await api('/api/admin/payments' + (tab ? '?status=' + tab : ''));
  main.innerHTML = `<div class="top"><h1>Payments</h1><div class="row">
      ${isHQorPartner() ? '<button class="btn" id="rec">Record payment</button>' : ''}</div></div>
    <div class="tabs">${[['', 'All'], ['pending', 'To confirm'], ['paid', 'Paid'], ['failed', 'Rejected']].map(([t, l]) => `<button class="${t === tab ? 'on' : ''}" data-t="${t}">${l}</button>`).join('')}</div>
    ${table([{ h: 'Date', f: r => day(r.paid_at || r.created_at) }, { h: 'Payer', f: r => `${esc(r.payer || '')}<br><span class="muted">${esc(r.chapter || r.city || '')}</span>` },
      { h: 'For', f: r => esc(r.purpose) }, { h: 'Amount', num: 1, f: r => money(r.amount) },
      { h: 'Mode / ref', f: r => `${esc(r.mode)}<br><span class="muted">${esc(r.reference || '')}</span>` }, { h: 'Status', f: r => pill(r.status) },
      { h: '', f: r => r.status === 'pending' && isHQorPartner() ? `<div class="row"><button class="btn sm" data-c="${r.id}">Confirm</button><button class="btn sm ghost" data-x="${r.id}">Reject</button></div>` : '' }],
      list, 'No payments')}`;
  $$('.tabs button', main).forEach(b => (b.onclick = () => (location.hash = '#payments/' + b.dataset.t)));
  $$('[data-c]', main).forEach(b => (b.onclick = () => run(() => api(`/api/admin/payments/${b.dataset.c}/confirm`, { method: 'POST' }), 'Payment confirmed and split').then(render)));
  $$('[data-x]', main).forEach(b => (b.onclick = () => run(() => api(`/api/admin/payments/${b.dataset.x}/reject`, { method: 'POST' }), 'Marked as rejected').then(render)));
  if ($('#rec')) $('#rec').onclick = async () => {
    const [members, cities] = await Promise.all([api('/api/admin/members?status=active'), api('/api/admin/cities')]);
    const purposes = [['annual', 'Annual membership'], ['renewal', 'Renewal'], ['joining', 'Joining fee'], ['event', 'Event'], ['sponsor', 'Sponsor']];
    if (isHQ()) purposes.push(['franchise', 'Franchise fee'], ['other', 'Other']);
    const { form } = modal('Record a payment received', `
      <div class="grid2">${field('Purpose', `<select name="purpose">${purposes.map(p => opt(p[0], p[1])).join('')}</select>`)}
      ${field('Amount', `<input name="amount" type="number" min="1" value="${esc(S.cfg.annual_fee)}" required>`)}</div>
      ${field('Member (for membership fees)', `<select name="user_id"><option value="">— Not a member —</option>${members.map(m => opt(m.id, `${m.name} · ${m.chapter}`)).join('')}</select>`)}
      <div class="grid2">${field('Payer name (non-members)', '<input name="payer_name">')}
      ${field('City (events, sponsors, franchise)', `<select name="city_id"><option value="">—</option>${cities.map(c => opt(c.id, c.name)).join('')}</select>`)}
      ${field('Mode', `<select name="mode">${opt('upi', 'UPI')}${opt('bank', 'Bank transfer')}${opt('cash', 'Cash')}${opt('razorpay', 'Razorpay')}</select>`)}
      ${field('Reference / UTR', '<input name="reference">')}</div>
      <p class="muted">The payment is split automatically between HQ, the city partner and the chapter fund.</p>`,
      [{ label: 'Record payment', onClick: async (f, close) => {
        const v = formValues(f);
        Object.keys(v).forEach(k => { if (v[k] === '') delete v[k]; });
        await run(() => api('/api/admin/payments', { method: 'POST', body: v }), 'Payment recorded'); close(); render();
      } }]);
    const fee = { annual: S.cfg.annual_fee, renewal: S.cfg.annual_fee, joining: S.cfg.joining_fee };
    $('[name=purpose]', form).onchange = e => { if (fee[e.target.value]) $('[name=amount]', form).value = fee[e.target.value]; };
  };
};

PAGES.finance = async (main, period) => {
  period = period || new Date().toISOString().slice(0, 7);
  const f = await api('/api/admin/finance?period=' + period);
  const party = Object.fromEntries(f.by_party.map(p => [p.party, p.amount]));
  main.innerHTML = `<div class="top"><h1>Finance & payouts</h1><input type="month" id="per" value="${esc(period)}"></div>
    <div class="cards"><div class="card kpi"><b>${money(party.hq)}</b><span>HQ share</span></div>
      <div class="card kpi"><b>${money(party.partner)}</b><span>City partner share</span></div>
      <div class="card kpi"><b>${money(party.chapter_fund)}</b><span>Chapter funds</span></div></div>
    <h2>Partner payouts for ${esc(period)}</h2>
    ${table([{ h: 'City', f: r => esc(r.city) }, { h: 'Partner', f: r => esc(r.partner) }, { h: 'Due', num: 1, f: r => money(r.due) },
      { h: 'Paid', f: r => r.paid_amount ? `${pill('paid')} ${money(r.paid_amount)}<br><span class="muted">${esc(r.paid_reference || '')} · ${day(r.paid_at)}</span>` : '' },
      { h: '', f: r => !r.paid_amount && r.due > 0 && isHQ() ? `<button class="btn sm" data-p="${r.city_id}">Mark paid</button>` : '' }],
      f.partner_payouts, 'No city partners yet')}
    <h2>Chapter funds (all time)</h2>
    ${table([{ h: 'Chapter', f: r => esc(r.chapter) }, { h: 'Collected', num: 1, f: r => money(r.amount) }], f.chapter_funds_all_time, 'No chapter funds yet')}`;
  $('#per').onchange = e => (location.hash = '#finance/' + e.target.value);
  $$('[data-p]', main).forEach(b => (b.onclick = () => modal('Mark payout as paid', field('Bank reference (NEFT/UPI)', '<input name="reference" required>'),
    [{ label: 'Mark paid', onClick: async (fm, close) => {
      await run(() => api('/api/admin/payouts', { method: 'POST', body: { city_id: +b.dataset.p, period, ...formValues(fm) } }), 'Payout recorded'); close(); render();
    } }])));
};

PAGES.cities = async main => {
  const list = await api('/api/admin/cities');
  main.innerHTML = `<div class="top"><h1>Cities & partners</h1><div class="row"><button class="btn alt" id="addp">Add city partner</button><button class="btn" id="addc">Add city</button></div></div>
    ${table([{ h: 'City', f: r => `<b>${esc(r.name)}</b><br><span class="muted">${esc(r.state || '')} · ${esc(r.tier || '')}</span>` },
      { h: 'Partner', f: r => r.partner_name ? `${esc(r.partner_name)}<br><span class="muted">${esc(r.partner_email)}</span>` : '<span class="muted">HQ-run</span>' },
      { h: 'Franchise fee', num: 1, f: r => money(r.franchise_fee) }, { h: 'Chapters', num: 1, f: r => r.chapters },
      { h: 'Status', f: r => pill(r.active ? 'active' : 'inactive') }], list, 'No cities yet')}`;
  $('#addc').onclick = () => modal('Add city', `${field('City', '<input name="name" required>')}<div class="grid2">${field('State', '<input name="state">')}
    ${field('Tier', `<select name="tier">${opt('Tier 2', 'Tier 2')}${opt('Tier 3', 'Tier 3')}${opt('Metro', 'Metro')}</select>`)}</div>
    ${field('Franchise fee', '<input name="franchise_fee" type="number" min="0" value="0">')}`,
    [{ label: 'Add city', onClick: async (f, close) => { await run(() => api('/api/admin/cities', { method: 'POST', body: formValues(f) }), 'City added'); close(); render(); } }]);
  $('#addp').onclick = () => modal('Add city partner', `<p class="muted">Creates the partner's admin login and links them to the city.</p>
    ${field('City', `<select name="city_id">${list.map(c => opt(c.id, c.name)).join('')}</select>`)}
    <div class="grid2">${field('Name', '<input name="name" required>')}${field('Phone', '<input name="phone">')}
    ${field('Email', '<input name="email" type="email" required>')}${field('Temporary password', '<input name="password" required minlength="8">')}</div>`,
    [{ label: 'Add partner', onClick: async (f, close) => { await run(() => api('/api/admin/partners', { method: 'POST', body: formValues(f) }), 'Partner added'); close(); render(); } }]);
};

PAGES.categories = async main => {
  const list = await api('/api/admin/categories');
  main.innerHTML = `<div class="top"><h1>Categories</h1><div class="row"><div class="search-in">${icon('search')}<input id="q" type="search" placeholder="Filter categories  ( / )"></div><button class="btn" id="add">Add category</button></div></div>
    <div id="t"></div>`;
  const draw = q => {
    const rows = list.filter(c => !q || (c.name + c.industry_group).toLowerCase().includes(q.toLowerCase()));
    $('#t').innerHTML = table([{ h: 'Code', f: r => esc(r.code || '') }, { h: 'Category', f: r => `<b>${esc(r.name)}</b>` },
      { h: 'Industry group', f: r => esc(r.industry_group) },
      { h: 'Priority', f: r => `<select data-p="${r.id}">${['Core', 'Recommended', 'Optional'].map(p => opt(p, p, r.priority)).join('')}</select>` },
      { h: 'Active', f: r => `<input type="checkbox" data-a="${r.id}" ${r.active ? 'checked' : ''}>` }], rows);
    $$('[data-p]').forEach(s => (s.onchange = () => run(() => api('/api/admin/categories/' + s.dataset.p, { method: 'PATCH', body: { priority: s.value } }), 'Saved')));
    $$('[data-a]').forEach(s => (s.onchange = () => run(() => api('/api/admin/categories/' + s.dataset.a, { method: 'PATCH', body: { active: s.checked ? 1 : 0 } }), 'Saved')));
  };
  draw('');
  $('#q').oninput = e => draw(e.target.value);
  const groups = [...new Set(list.map(c => c.industry_group))];
  $('#add').onclick = () => modal('Add category', `${field('Category name', '<input name="name" required>')}
    ${field('Industry group', `<input name="industry_group" list="grp" required><datalist id="grp">${groups.map(g => `<option value="${esc(g)}">`).join('')}</datalist>`)}
    ${field('Priority', `<select name="priority">${opt('Core', 'Core')}${opt('Recommended', 'Recommended')}${opt('Optional', 'Optional', 'Optional')}</select>`)}`,
    [{ label: 'Add', onClick: async (f, close) => { await run(() => api('/api/admin/categories', { method: 'POST', body: formValues(f) }), 'Category added'); close(); render(); } }]);
};

PAGES.settings = async main => {
  const s = await api('/api/admin/settings');
  const inp = (k, label, type = 'text', extra = '') => field(label, `<input name="${k}" type="${type}" value="${esc(s[k] ?? '')}" ${extra}>`);
  main.innerHTML = `<div class="top"><h1>Branding & settings</h1></div>
    <form id="sf" class="card" style="max-width:860px">
      <h2 style="margin-top:0">Brand</h2>
      <div class="grid2">${inp('brand_name', 'Brand name', 'text', 'required')}${inp('tagline', 'Tagline')}</div>
      <div class="grid2"><div class="field"><label>Logo</label><div class="row">
          <input name="logo_url" value="${esc(s.logo_url)}" placeholder="/uploads/logo.png" style="flex:1"><input type="file" id="logo" accept="image/*" style="width:200px"></div></div>
        <div class="row" style="gap:16px"><div class="field"><label>Primary colour</label><div class="row"><input type="color" class="swatch" data-for="primary_color" value="${esc(s.primary_color)}"><input name="primary_color" value="${esc(s.primary_color)}" style="width:100px"></div></div>
        <div class="field"><label>Accent colour</label><div class="row"><input type="color" class="swatch" data-for="accent_color" value="${esc(s.accent_color)}"><input name="accent_color" value="${esc(s.accent_color)}" style="width:100px"></div></div></div></div>
      <div class="grid2">${inp('support_phone', 'Support phone')}${inp('support_email', 'Support email', 'email')}
        ${inp('whatsapp_number', 'WhatsApp number')}${inp('website_url', 'Website URL')}${inp('terms_url', 'Terms page URL')}${inp('privacy_url', 'Privacy policy URL')}</div>
      <h2>Fees (whole rupees)</h2>
      <div class="grid2">${inp('annual_fee', 'Annual membership fee', 'number', 'min="0"')}${inp('joining_fee', 'Joining fee', 'number', 'min="0"')}</div>
      <h2>Women (Udyamini) and youth (Yuva) launch offer</h2>
      <p class="muted">Seat prices for programme members until a CSR sponsor takes over. Shown on the website and in the app.</p>
      <div class="grid2">${inp('udyamini_fee', 'Udyamini (women) yearly fee', 'number', 'min="0"')}${inp('yuva_fee', 'Yuva (youth) yearly fee', 'number', 'min="0"')}
        ${inp('programme_joining_fee', 'Joining fee for programme members (0 = waived)', 'number', 'min="0"')}${inp('programme_offer_text', 'Offer text on the website')}</div>
      <h2>Revenue splits (%)</h2>
      <p class="muted">Membership fees: HQ + partner + chapter fund must add up to 100. In a city without a partner, HQ keeps the partner share.</p>
      <div class="grid2">${inp('fee_hq_pct', 'HQ share of membership fee', 'number', 'min="0" max="100"')}${inp('fee_partner_pct', 'Partner share of membership fee', 'number', 'min="0" max="100"')}
        ${inp('fee_chapter_pct', 'Chapter fund share', 'number', 'min="0" max="100"')}${inp('joining_hq_pct', 'HQ share of joining fee', 'number', 'min="0" max="100"')}
        ${inp('event_partner_pct', 'Partner share of events & sponsors', 'number', 'min="0" max="100"')}${inp('late_after_minutes', 'Mark late after (minutes)', 'number', 'min="0"')}${inp('induction_star_threshold', 'Star members with more inductions than', 'number', 'min="0"')}</div>
      <h2>Payments</h2>
      <div class="grid2">${inp('upi_id', 'UPI ID shown to members')}${inp('razorpay_key_id', 'Razorpay key ID (secret goes in server settings)')}</div>
      <div class="row" style="margin-top:20px"><button class="btn">Save settings</button><span class="muted">Changes show in the app and website straight away.</span></div>
    </form>
    <h2>Data exports</h2><div class="row">${['members', 'referrals', 'tyfcb', 'payments', 'ledger', 'applications'].map(n => `<button class="btn ghost" data-x="${n}">${n}.csv</button>`).join('')}</div>`;
  const f = $('#sf');
  $$('.swatch', f).forEach(sw => (sw.oninput = () => { $(`[name=${sw.dataset.for}]`, f).value = sw.value; document.documentElement.style.setProperty(sw.dataset.for === 'primary_color' ? '--brand' : '--accent', sw.value); }));
  $('#logo').onchange = async e => {
    const fd = new FormData(); fd.append('file', e.target.files[0]);
    const r = await run(() => api('/api/admin/upload', { method: 'POST', form: fd }), 'Logo uploaded. Save to apply.');
    $('[name=logo_url]', f).value = r.url;
  };
  f.onsubmit = async e => {
    e.preventDefault();
    const v = formValues(f);
    ['annual_fee', 'joining_fee', 'udyamini_fee', 'yuva_fee', 'programme_joining_fee', 'fee_hq_pct', 'fee_partner_pct', 'fee_chapter_pct', 'joining_hq_pct', 'event_partner_pct', 'late_after_minutes', 'induction_star_threshold'].forEach(k => (v[k] = Number(v[k])));
    await run(() => api('/api/admin/settings', { method: 'PUT', body: v }), 'Settings saved');
    S.cfg = await api('/api/config');
    $('.shell')?.remove();   // rebuild the sidebar with the new name and logo
    $('#app').innerHTML = '<main id="main"></main>';
    render();
  };
  $$('[data-x]').forEach(b => (b.onclick = async () => {
    const blob = await run(() => api(`/api/admin/export/${b.dataset.x}.csv`));
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = b.dataset.x + '.csv'; a.click();
  }));
};


// ------------------------------------------------------------------ women (Udyamini) & youth (Yuva) programmes
const OUTCOME = { loan: 'Loan', job: 'Job', business_started: 'Business started', hire: 'Person hired', internship: 'Internship',
  training: 'Training completed', order: 'Big order', other: 'Other' };
const FLAGS = { has_bank_account: 'Bank account', has_udyam: 'Udyam registration', uses_upi: 'Uses UPI', has_gst: 'GST registered', online_presence: 'Online presence (catalogue / listing)' };
const YSTATUS = { student: 'Student', unemployed: 'Unemployed', employed: 'Employed', running_business: 'Running a business', other: 'Other' };
const SPKIND = { launch_offer: 'Launch offer (self-funded)', csr: 'CSR company', ngo: 'NGO', other: 'Other' };

function progFilters() {
  const f = JSON.parse(sessionStorage.getItem('pgf') || '{}');
  const params = new URLSearchParams();
  ['programme', 'sponsor_id', 'chapter_id'].forEach(k => f[k] && params.set(k, f[k]));
  return { f, params };
}

PAGES.programmes = async (main, tab = 'impact') => {
  const { f, params } = progFilters();
  const [chs, sponsors] = await Promise.all([chapters(), api('/api/admin/programmes/sponsors')]);
  const tabs = { impact: 'Impact report', participants: 'Participants', sponsors: 'Sponsors & offer' };
  const head = `<div class="print-head"><b>${esc(S.cfg.brand_name)}</b> · Women & youth impact report · printed ${new Date().toISOString().slice(0, 10)}</div>
    <div class="top"><h1>Women & youth programmes</h1>${tab === 'impact' ? '<div class="row no-print"><button class="btn alt" id="dl">Download Excel</button><button class="btn ghost" id="pr">Print / save PDF</button></div>' : ''}
      ${tab === 'participants' ? '<button class="btn" id="addp">Add participant</button>' : ''}${tab === 'sponsors' && isHQ() ? '<button class="btn" id="adds">Add sponsor</button>' : ''}</div>
    <div class="tabs no-print">${Object.entries(tabs).map(([k, v]) => `<button class="${k === tab ? 'on' : ''}" data-t="${k}">${v}</button>`).join('')}</div>
    ${tab !== 'sponsors' ? `<div class="row no-print" style="margin-bottom:14px">
      <select id="fp"><option value="">Udyamini + Yuva</option>${opt('udyamini', PROG.udyamini, f.programme)}${opt('yuva', PROG.yuva, f.programme)}</select>
      <select id="fs"><option value="">All sponsors</option>${sponsors.map(x => opt(x.id, x.name, f.sponsor_id)).join('')}</select>
      <select id="fc"><option value="">All chapters</option>${chs.map(c => opt(c.id, c.name, f.chapter_id)).join('')}</select></div>` : ''}`;
  let body = '';
  if (tab === 'impact') {
    const { summary: m } = await api('/api/admin/programmes/impact?' + params);
    if (!m.participants) body = `<div class="tbl-wrap"><div class="empty">No participants yet. Approve women and youth applications with the Udyamini or Yuva programme, or add existing members under Participants.</div></div>`;
    else {
      const kpi = (v, l, sub = '') => `<div class="card kpi"><b>${esc(v)}</b><span>${esc(l)}</span>${sub ? `<em class="muted" style="display:block;font-style:normal;font-size:12px;margin-top:4px">${esc(sub)}</em>` : ''}</div>`;
      body = `<h2>Reach and engagement</h2><div class="cards">
        ${kpi(m.participants, 'Participants', `Women ${m.by_programme.udyamini} · youth ${m.by_programme.yuva} · active ${m.active}`)}
        ${kpi(pctTxt(m.with_mentor), 'Have a mentor')}${kpi(pctTxt(m.avg_attendance), 'Average attendance')}
        ${kpi(pctTxt(m.baseline_done), 'Baseline recorded', `endline/midline: ${pctTxt(m.endline_done)}`)}</div>
        <h2>Economic results</h2><div class="cards">
        ${kpi(money(m.business_received), 'Business received through the network', `${money(m.business_per_participant)} per participant`)}
        ${kpi(m.sales_change == null ? '–' : (m.sales_change >= 0 ? '+' : '') + Math.round(m.sales_change * 100) + '%', 'Change in monthly sales', m.sales_pairs ? `baseline vs latest (${m.sales_pairs} surveyed)` : 'needs baseline and a later survey')}
        ${kpi(m.loans.count, 'Loans', `${money(m.loans.amount)} · in women's own name: ${m.women_loans_own_name}`)}
        ${kpi(m.jobs.count + m.internships.count, 'Jobs + internships', `${m.jobs.count} jobs · ${m.internships.count} internships`)}
        ${kpi(m.businesses_started.count, 'Businesses started')}${kpi(m.hires.count, 'People hired by participants')}</div>
        <h2>Cost</h2><div class="cards">
        ${kpi(money(m.seat_fees_paid), 'Seat fees paid')}${kpi(money(m.cost_per_participant), 'Cost per participant')}
        ${kpi(m.business_per_rupee == null ? '–' : '₹' + m.business_per_rupee, 'Business received per ₹1 of fees')}</div>
        <div class="grid2" style="align-items:start"><div><h2>Formal and digital: baseline vs now</h2>${table([
          { h: 'Has', f: r => esc(FLAGS[r[0]]) }, { h: 'At baseline', num: 1, f: r => pctTxt(r[1].baseline) }, { h: 'Now', num: 1, f: r => `<b>${pctTxt(r[1].now)}</b>` }],
          Object.entries(m.formalisation))}</div>
        <div><h2>Who pays for the seats</h2>${table([{ h: 'Sponsor', f: r => esc(r.sponsor) }, { h: 'Type', f: r => esc(SPKIND[r.kind] || '') },
          { h: 'Participants', num: 1, f: r => r.participants }], m.sponsors)}</div></div>
        <p class="muted">Every participant counts, including those who left. Sales change compares each person's baseline with their latest survey. Results marked unverified in a participant's record are self-reported.</p>`;
    }
  } else if (tab === 'participants') {
    const list = await api('/api/admin/programmes/participants?' + params);
    const oc = o => Object.entries(o).map(([k, v]) => `${esc(OUTCOME[k] || k)} ${v.count}`).join(' · ');
    body = table([
      { h: 'Participant', f: r => `<a href="#participant/${r.id}"><b>${esc(r.name)}</b></a> ${progPill(r.programme)}<br><span class="muted">${esc(r.business_name || '')} · ${esc(r.category || '')}</span>` },
      { h: 'Chapter', f: r => esc(r.chapter) }, { h: 'Joined', f: r => day(r.programme_joined) },
      { h: 'Mentor', f: r => r.mentor ? esc(r.mentor) : pill('none', 'amber') }, { h: 'Sponsor', f: r => esc(r.sponsor || '') },
      { h: 'Baseline', f: r => r.baseline_done ? pill('done', 'green') : pill('missing', 'red') },
      { h: 'Attendance', num: 1, f: r => pctTxt(r.attendance_rate) }, { h: 'Business received', num: 1, f: r => money(r.business_received) },
      { h: 'Sales change', num: 1, f: r => r.sales_change == null ? '–' : (r.sales_change >= 0 ? '+' : '') + Math.round(r.sales_change * 100) + '%' },
      { h: 'Results', f: r => `<span class="muted">${oc(r.outcomes) || '–'}</span>` }], list, 'No participants match');
  } else {
    body = `<p class="muted">Start with the launch offer (your own discount). When a CSR company signs, add it here and move seats to it: past baselines and results stay with each participant.</p>` + table([
      { h: 'Sponsor', f: r => `<b>${esc(r.name)}</b>${r.active ? '' : ' ' + pill('inactive')}<br><span class="muted">${esc(r.contact_name || '')} ${esc(r.phone || '')}</span>` },
      { h: 'Type', f: r => esc(SPKIND[r.kind]) }, { h: 'Participants', num: 1, f: r => r.participants }, { h: 'Notes', f: r => `<span class="muted">${esc(r.notes || '')}</span>` },
      { h: '', f: r => isHQ() ? `<div class="row"><button class="btn sm alt" data-se="${r.id}">Edit</button>${r.kind !== 'launch_offer' ? `<button class="btn sm ghost" data-mv="${r.id}">Move seats here</button>` : ''}</div>` : '' }],
      sponsors, 'No sponsors yet');
  }
  main.innerHTML = head + body;
  const save = patch => { sessionStorage.setItem('pgf', JSON.stringify({ ...f, ...patch })); render(); };
  $$('.tabs button', main).forEach(b => (b.onclick = () => (location.hash = '#programmes/' + b.dataset.t)));
  if ($('#fp')) { $('#fp').onchange = e => save({ programme: e.target.value }); $('#fs').onchange = e => save({ sponsor_id: e.target.value }); $('#fc').onchange = e => save({ chapter_id: e.target.value }); }
  if ($('#pr')) $('#pr').onclick = () => window.print();
  if ($('#dl')) $('#dl').onclick = async () => {
    params.set('format', 'csv');
    const blob = await run(() => api('/api/admin/programmes/impact?' + params));
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `programme-impact-${new Date().toISOString().slice(0, 10)}.csv`; a.click();
  };
  if ($('#addp')) $('#addp').onclick = async () => {
    const members = (await api('/api/admin/members?status=active')).filter(m => m.programme === 'business');
    modal('Add a member to a programme', `<p class="muted">For women and young people who are already members. New applicants can pick the programme on the website.</p>
      ${field('Member', `<select name="id">${members.map(m => opt(m.id, `${m.name} · ${m.business_name || ''} (${m.chapter})`)).join('')}</select>`)}
      ${field('Programme', `<select name="programme">${opt('udyamini', PROG.udyamini)}${opt('yuva', PROG.yuva)}</select>`)}`,
      [{ label: 'Add', onClick: async (fm, close) => {
        const v = formValues(fm);
        await run(() => api('/api/admin/programmes/participants/' + v.id, { method: 'PATCH', body: { programme: v.programme } }), 'Added. Record the baseline next.');
        close(); location.hash = '#participant/' + v.id;
      } }]);
  };
  const sponsorForm = sp => modal(sp ? 'Edit ' + sp.name : 'Add sponsor', `
    ${field('Name', `<input name="name" value="${esc(sp?.name || '')}" required>`)}
    <div class="grid2">${field('Type', `<select name="kind">${Object.entries(SPKIND).map(([k, v]) => opt(k, v, sp?.kind || 'csr')).join('')}</select>`)}
    ${field('Contact person', `<input name="contact_name" value="${esc(sp?.contact_name || '')}">`)}
    ${field('Phone', `<input name="phone" value="${esc(sp?.phone || '')}">`)}${field('Email', `<input name="email" type="email" value="${esc(sp?.email || '')}">`)}</div>
    ${field('Notes (agreement, amount, period)', `<textarea name="notes">${esc(sp?.notes || '')}</textarea>`)}
    ${sp ? `<label><input type="checkbox" name="active" ${sp.active ? 'checked' : ''} style="width:auto"> Active</label>` : ''}`,
    [{ label: 'Save', onClick: async (fm, close) => {
      const v = formValues(fm); if (sp) v.active = v.active ? 1 : 0;
      await run(() => sp ? api('/api/admin/programmes/sponsors/' + sp.id, { method: 'PATCH', body: v }) : api('/api/admin/programmes/sponsors', { method: 'POST', body: v }), 'Saved');
      close(); render();
    } }]);
  if ($('#adds')) $('#adds').onclick = () => sponsorForm(null);
  $$('[data-se]', main).forEach(b => (b.onclick = () => sponsorForm(sponsors.find(x => x.id == b.dataset.se))));
  $$('[data-mv]', main).forEach(b => (b.onclick = () => {
    const to = sponsors.find(x => x.id == b.dataset.mv);
    modal('Move seats to ' + to.name, `<p class="muted">Moves participants from another sponsor (usually the launch offer) to ${esc(to.name)}. Their surveys and results move with them.</p>
      ${field('From', `<select name="from_sponsor_id">${sponsors.filter(x => x.id !== to.id).map(x => opt(x.id, `${x.name} (${x.participants})`)).join('')}</select>`)}
      ${field('Programme', `<select name="programme"><option value="">Both</option>${opt('udyamini', PROG.udyamini)}${opt('yuva', PROG.yuva)}</select>`)}`,
      [{ label: 'Move seats', onClick: async (fm, close) => {
        const r = await run(() => api(`/api/admin/programmes/sponsors/${to.id}/assign`, { method: 'POST', body: formValues(fm) }));
        toast(`${to.name} now sponsors ${r.participants} participants`); close(); render();
      } }]);
  }));
};

PAGES.participant = async (main, id) => {
  const [p, sponsors] = await Promise.all([api('/api/admin/programmes/participants/' + id), api('/api/admin/programmes/sponsors')]);
  const mates = (await api('/api/admin/members?chapter_id=' + p.chapter_id + '&status=active')).filter(m => m.id != p.id);
  const sv = p.surveys || {};
  const yn = v => v == null ? '–' : v ? 'Yes' : 'No';
  const surveyCard = stage => {
    const s = sv[stage];
    const title = { baseline: 'Baseline (at joining)', midline: 'Midline (month 3)', endline: 'Endline (month 6)' }[stage];
    return `<div class="card"><div class="row" style="justify-content:space-between"><b>${title}</b><button class="btn sm ${s ? 'ghost' : ''}" data-sv="${stage}">${s ? 'Edit' : 'Record'}</button></div>
      ${s ? `<p class="muted" style="margin:6px 0">${esc(s.survey_date)}</p><table class="mini">
        <tr><td>Monthly sales</td><td class="num">${s.monthly_sales == null ? '–' : money(s.monthly_sales)}</td></tr>
        <tr><td>Own monthly income</td><td class="num">${s.monthly_income == null ? '–' : money(s.monthly_income)}</td></tr>
        <tr><td>Employees</td><td class="num">${s.employees ?? '–'}</td></tr>
        ${Object.entries(FLAGS).map(([k, l]) => `<tr><td>${l}</td><td class="num">${yn(s[k])}</td></tr>`).join('')}
        ${s.status_text ? `<tr><td>Status</td><td class="num">${esc(YSTATUS[s.status_text])}</td></tr>` : ''}
        <tr><td>Confidence (1-5)</td><td class="num">${s.confidence ?? '–'}</td></tr></table>${s.notes ? `<p class="muted">${esc(s.notes)}</p>` : ''}`
        : `<p class="muted">${stage === 'baseline' ? 'Record this in the first week: it is the "before" figure CSR companies compare against.' : 'Not recorded yet.'}</p>`}</div>`;
  };
  main.innerHTML = `<div class="top"><h1>${esc(p.name)} ${progPill(p.programme)}</h1><a class="btn ghost" href="#programmes/participants">Back</a></div>
    <p class="muted">${esc(p.business_name || '')} · ${esc(p.category || '')} · ${esc(p.chapter)}, ${esc(p.city)} · ${esc(p.phone || '')}</p>
    <form class="card row" id="pf" style="flex-wrap:wrap;gap:12px;margin-bottom:18px;align-items:flex-end">
      ${field('Programme', `<select name="programme">${Object.entries(PROG).map(([k, v]) => opt(k, v, p.programme)).join('')}</select>`)}
      ${field('Mentor', `<select name="mentor_id"><option value="">— none —</option>${mates.map(m => opt(m.id, m.name + ' · ' + (m.business_name || ''), p.mentor_id)).join('')}</select>`)}
      ${field('Sponsor', `<select name="sponsor_id">${sponsors.map(x => opt(x.id, x.name, p.sponsor_id)).join('')}</select>`)}
      ${field('Joined programme', `<input type="date" name="programme_joined" value="${esc(day(p.programme_joined))}">`)}
      <button class="btn">Save</button></form>
    <div class="cards">
      <div class="card kpi"><b>${pctTxt(p.attendance_rate)}</b><span>Attendance since joining</span></div>
      <div class="card kpi"><b>${p.referrals_received}</b><span>Referrals received</span></div>
      <div class="card kpi"><b>${money(p.business_received)}</b><span>Business received</span></div>
      <div class="card kpi"><b>${p.sales_change == null ? '–' : (p.sales_change >= 0 ? '+' : '') + Math.round(p.sales_change * 100) + '%'}</b><span>Sales change vs baseline</span></div>
      <div class="card kpi"><b>${money(p.fees_paid)}</b><span>Seat fees paid</span></div></div>
    <h2>Surveys</h2><div class="cards" style="grid-template-columns:repeat(auto-fit,minmax(240px,1fr))">${['baseline', 'midline', 'endline'].map(surveyCard).join('')}</div>
    <div class="top"><h2>Results</h2><button class="btn" id="ao">Add result</button></div>
    ${table([{ h: 'Date', f: r => day(r.outcome_date) }, { h: 'Result', f: r => `<b>${esc(OUTCOME[r.kind] || r.kind)}</b>${r.quantity > 1 ? ' × ' + r.quantity : ''}` },
      { h: 'Amount', num: 1, f: r => r.amount == null ? '' : money(r.amount) }, { h: 'Details', f: r => esc(r.details || '') },
      { h: 'Checked', f: r => r.verified ? pill('verified', 'green') : `<button class="btn sm alt" data-vf="${r.id}">Mark verified</button>` },
      { h: '', f: r => `<button class="btn sm ghost" data-del="${r.id}">Delete</button>` }], p.outcome_list,
      'No results yet. Add loans, jobs, hires, new businesses or big orders as they happen.')}`;
  $('#pf').onsubmit = async e => {
    e.preventDefault();
    const v = formValues(e.target); v.mentor_id = v.mentor_id || null;
    await run(() => api('/api/admin/programmes/participants/' + id, { method: 'PATCH', body: v }), 'Saved');
    render();
  };
  $$('[data-sv]', main).forEach(b => (b.onclick = () => {
    const stage = b.dataset.sv, s = sv[stage] || {};
    const num = (k, l) => field(l, `<input name="${k}" type="number" min="0" value="${esc(s[k] ?? '')}">`);
    modal(`${stage[0].toUpperCase() + stage.slice(1)} survey: ${p.name}`, `
      <div class="grid2">${field('Survey date', `<input name="survey_date" type="date" value="${esc(s.survey_date || new Date().toISOString().slice(0, 10))}">`)}
      ${num('monthly_sales', 'Monthly sales (₹)')}${num('monthly_income', 'Own monthly income (₹)')}${num('employees', 'People employed')}
      ${p.programme === 'yuva' ? field('Current status', `<select name="status_text"><option value="">—</option>${Object.entries(YSTATUS).map(([k, l]) => opt(k, l, s.status_text)).join('')}</select>`) : ''}
      ${field('Confidence (1 = low, 5 = high)', `<select name="confidence"><option value="">—</option>${[1, 2, 3, 4, 5].map(n => opt(n, n, s.confidence)).join('')}</select>`)}</div>
      <div class="field"><label>Has</label>${Object.entries(FLAGS).map(([k, l]) => `<label style="display:block;font-weight:400"><input type="checkbox" name="${k}" ${s[k] ? 'checked' : ''} style="width:auto"> ${l}</label>`).join('')}</div>
      ${field('Notes', `<textarea name="notes">${esc(s.notes || '')}</textarea>`)}`,
      [{ label: 'Save survey', onClick: async (fm, close) => {
        const v = formValues(fm);
        Object.keys(FLAGS).forEach(k => (v[k] = !!v[k]));
        await run(() => api(`/api/admin/programmes/participants/${id}/surveys/${stage}`, { method: 'PUT', body: v }), 'Survey saved');
        close(); render();
      } }]);
  }));
  $('#ao').onclick = () => modal('Add result for ' + p.name, `
    <div class="grid2">${field('Result', `<select name="kind">${Object.entries(OUTCOME).map(([k, l]) => opt(k, l)).join('')}</select>`)}
    ${field('Date', `<input name="outcome_date" type="date" value="${new Date().toISOString().slice(0, 10)}">`)}
    ${field('Amount (₹, optional)', '<input name="amount" type="number" min="0" placeholder="Loan amount, order value, salary">')}
    ${field('How many', '<input name="quantity" type="number" min="1" value="1">')}</div>
    ${field('Details', '<input name="details" placeholder="e.g. Mudra loan from SBI in her own name">')}
    <p class="muted">Results you add here are marked verified. Keep the proof (sanction letter, offer letter, invoice).</p>`,
    [{ label: 'Add result', onClick: async (fm, close) => {
      await run(() => api(`/api/admin/programmes/participants/${id}/outcomes`, { method: 'POST', body: formValues(fm) }), 'Result added');
      close(); render();
    } }]);
  $$('[data-vf]', main).forEach(b => (b.onclick = async () => {
    await run(() => api('/api/admin/programmes/outcomes/' + b.dataset.vf, { method: 'PATCH', body: { verified: 1 } }), 'Marked verified'); render();
  }));
  $$('[data-del]', main).forEach(b => (b.onclick = () => modal('Delete this result?', '<p class="muted">This cannot be undone.</p>',
    [{ label: 'Delete', cls: 'danger', onClick: async (fm, close) => {
      await run(() => api('/api/admin/programmes/outcomes/' + b.dataset.del, { method: 'DELETE' }), 'Deleted'); close(); render();
    } }])));
};

// ------------------------------------------------------------------ boot
(async () => {
  try { S.cfg = await api('/api/config'); } catch (e) { S.cfg = { brand_name: 'Network' }; }
  try { S.user = JSON.parse(localStorage.getItem('adm_user') || 'null'); } catch (e) { S.user = null; }
  if (S.token && !S.user) S.token = null;
  render();
})();
