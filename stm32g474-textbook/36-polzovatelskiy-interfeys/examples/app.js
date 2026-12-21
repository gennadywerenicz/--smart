'use strict';
/* Дашборд: polling, возраст данных, честные состояния.
   Идея: Геннадий Веренич · Реализация: Muse */

const POLL_MS = 3000;
const STALE_AFTER_S = 45 * 60;    // 3 периода телеметрии по 15 мин
const DEAD_AFTER_S = 60 * 60;     // порог молчания узла (модуль 35)
let lastState = null;

function fmtAge(seconds) {
  if (seconds < 90) return Math.round(seconds) + ' с назад';
  if (seconds < 5400) return Math.round(seconds / 60) + ' мин назад';
  return (seconds / 3600).toFixed(1) + ' ч назад';
}

function nodeCard(node, nowTs) {
  const ageS = nowTs - node.ts;
  const dead = ageS > DEAD_AFTER_S || node.quality === 'fault';
  const stale = !dead && (ageS > STALE_AFTER_S || node.quality === 'stale');
  const card = document.createElement('article');
  card.className = 'card' + (dead ? ' fault' : stale ? ' stale' : '');
  const temp = node.temp_c_x10 === null ? '—' : (node.temp_c_x10 / 10).toFixed(1);
  const soil = node.soil_pct === null ? '—' : node.soil_pct;
  const batt = node.battery_mv === null ? '—' : (node.battery_mv / 1000).toFixed(2) + ' В';
  const status = dead ? 'НЕТ ДАННЫХ, ' : stale ? 'устарело, ' : '';
  card.innerHTML =
    '<h2></h2><p class="value">' + temp + ' °C</p>' +
    '<p>почва: ' + soil + ' % · батарея: ' + batt + '</p>' +
    '<p class="age">' + status + fmtAge(ageS) + '</p>';
  card.querySelector('h2').textContent = node.name;
  return card;
}

function render(state) {
  const nowTs = Math.floor(Date.now() / 1000);
  const box = document.getElementById('nodes');
  box.replaceChildren(...state.nodes.map((n) => nodeCard(n, nowTs)));
  const bad = state.nodes.filter(
    (n) => nowTs - n.ts > DEAD_AFTER_S || n.quality === 'fault').length;
  document.getElementById('summary').textContent = bad === 0
    ? 'Все узлы на связи, данные свежие'
    : 'ВНИМАНИЕ: нет данных от узлов: ' + bad + ' из ' + state.nodes.length;
}

async function refresh() {
  const link = document.getElementById('link-state');
  try {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 4000);
    const r = await fetch('/api/state', { cache: 'no-store', signal: ctrl.signal });
    clearTimeout(timer);
    if (!r.ok) throw new Error('HTTP ' + r.status);
    lastState = await r.json();
    try { localStorage.setItem('lastState', JSON.stringify(lastState)); } catch (e) {}
    render(lastState);
    link.textContent = 'связь с базой есть';
    link.className = 'link-state';
  } catch (e) {
    /* Офлайн: старые данные остаются, но помечены и возраст растёт. */
    link.textContent = 'НЕТ СВЯЗИ С БАЗОЙ — показаны последние известные данные';
    link.className = 'link-state offline';
    if (lastState) render(lastState);
  }
}

async function sendThreshold(value, btn) {
  const out = document.getElementById('command-result');
  btn.disabled = true; /* двойное нажатие не делает двойную команду */
  try {
    const r = await fetch('/api/command', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type: 'set_threshold', value: value }),
    });
    const obj = await r.json();
    out.textContent = obj.ok ? obj.message : 'Ошибка: ' + obj.error;
  } catch (e) {
    out.textContent = 'Нет связи: команда НЕ отправлена';
  } finally {
    btn.disabled = false;
  }
}

document.querySelectorAll('[data-threshold]').forEach((btn) => {
  btn.addEventListener('click', () =>
    sendThreshold(Number(btn.dataset.threshold), btn));
});

/* Старт офлайн: последние данные из localStorage с их возрастом. */
try {
  const saved = localStorage.getItem('lastState');
  if (saved) { lastState = JSON.parse(saved); render(lastState); }
} catch (e) {}

refresh();
setInterval(refresh, POLL_MS);

if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/sw.js').catch(() => {});
}
