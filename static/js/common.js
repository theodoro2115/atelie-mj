'use strict';
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];

// Cria elementos sem innerHTML: textos vindos do banco nunca viram código.
function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className = v;
    else if (k in el && k !== 'list') el[k] = v;
    else el.setAttribute(k, v);
  }
  el.append(...kids.flat().filter(k => k !== null && k !== undefined && k !== false));
  return el;
}

function icon(name) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('class', 'i');
  svg.setAttribute('aria-hidden', 'true');
  const use = document.createElementNS(ns, 'use');
  use.setAttribute('href', '/static/img/icons.svg#' + name);
  svg.append(use);
  return svg;
}

let csrf = '';
async function api(url, data, method) {
  const opts = { method: method || (data === undefined ? 'GET' : 'POST'), headers: {}, credentials: 'same-origin' };
  if (opts.method !== 'GET') opts.headers['X-CSRF-Token'] = csrf;
  if (data instanceof FormData) opts.body = data;
  else if (data !== undefined) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(data); }
  let res;
  try { res = await fetch(url, opts); } catch { throw new Error('Sem conexão. Verifique a internet e tente de novo.'); }
  const json = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(json.error || 'Algo deu errado. Tente novamente.');
    err.status = res.status;
    throw err;
  }
  return json;
}

function toast(message, kind = 'ok') {
  const host = $('dialog[open]') || document.body;   // janelas modais ficam acima do resto
  let box = $(':scope > #toasts', host);
  if (!box) { box = h('div', { id: 'toasts', role: 'status', 'aria-live': 'polite' }); host.append(box); }
  const el = h('div', { class: 'toast ' + kind }, message);
  box.append(el);
  setTimeout(() => el.remove(), 5000);
}

// Executa uma ação de botão/formulário evitando clique duplo e exibindo erros.
async function busy(button, fn) {
  if (button) button.disabled = true;
  try { return await fn(); }
  catch (e) { toast(e.message, 'err'); }
  finally { if (button) button.disabled = false; }
}

const money = c => c === null || c === undefined ? 'Sob consulta'
  : (c / 100).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
const duration = m => m < 60 ? `${m} min` : `${Math.floor(m / 60)}h${m % 60 ? String(m % 60).padStart(2, '0') : ''}`;
const brDate = iso => iso.split('-').reverse().join('/');
const isoDate = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const toDate = iso => new Date(iso + 'T12:00:00');
const hhmm = m => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
const imgUrl = id => id ? '/img/' + id : '/static/img/apple-touch-icon.png';

function field(label, input) {
  return h('label', { class: 'field' }, h('span', {}, label), input);
}

// Calendário de um único dia. opts: {month, selected, enabled(iso), onPick(iso), onMonth(date)}
function calendar(box, opts) {
  const m = opts.month;
  const first = new Date(m.getFullYear(), m.getMonth(), 1);
  const days = new Date(m.getFullYear(), m.getMonth() + 1, 0).getDate();
  const title = first.toLocaleDateString('pt-BR', { month: 'long', year: 'numeric' });
  const nav = step => h('button', {
    type: 'button', class: 'cal-nav', 'aria-label': step < 0 ? 'Mês anterior' : 'Próximo mês',
    onclick: () => opts.onMonth(new Date(m.getFullYear(), m.getMonth() + step, 1))
  }, icon(step < 0 ? 'chevron-left' : 'chevron-right'));
  const grid = h('div', { class: 'cal-grid' },
    ['Dom', 'Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb'].map(d => h('b', {}, d)),
    Array.from({ length: first.getDay() }, () => h('span')));
  for (let d = 1; d <= days; d++) {
    const iso = isoDate(new Date(m.getFullYear(), m.getMonth(), d));
    grid.append(h('button', {
      type: 'button', class: 'day' + (iso === opts.selected ? ' selected' : ''), disabled: !opts.enabled(iso),
      'aria-pressed': String(iso === opts.selected), 'aria-label': brDate(iso), 'data-date': iso,
      onclick: () => opts.onPick(iso)
    }, String(d)));
  }
  box.replaceChildren(h('div', { class: 'cal-head' }, nav(-1), h('strong', {}, title), nav(1)), grid);
}
