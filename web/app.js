'use strict';
const $ = s => document.querySelector(s);
let session = null, evaluation = null, busy = false;
const voice = window.createVoiceControls({ send, isBusy: () => busy, hasSession: () => Boolean(session) });
async function api(path, method = 'GET', body) {
  const headers = { 'Content-Type': 'application/json' };
  if (session) headers.Authorization = `Bearer ${session.token}`;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 15000);
  try {
    const r = await fetch(path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body), signal: controller.signal });
    const data = await r.json();
    if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Sprawdź dane i spróbuj ponownie.');
    return data;
  } finally { clearTimeout(timeout); }
}
function node(tag, text, cls) { const el = document.createElement(tag); if (text !== undefined) el.textContent = text; if (cls) el.className = cls; return el; }
function addMessage(text, who) { const el = node('div', undefined, `message ${who}`); el.append(node('span', who === 'user' ? 'TY' : 'ASYSTENT', 'speaker'), node('p', text)); $('#messages').append(el); $('#messages').scrollTop = $('#messages').scrollHeight; if (who === 'assistant') voice.speak(text); }
function error(e) { $('#error').textContent = e.name === 'AbortError' ? 'Przekroczono czas oczekiwania. Sprawdź rezerwacje przed ponowieniem potwierdzenia.' : e.message; }
async function refreshBookings() { if (!session) return; const bs = await api(`/api/sessions/${session.id}/bookings`); $('#bookings').replaceChildren(...(bs.length ? bs.map(b => node('li', `R-${b.id} · ${b.room} · ${b.day} ${b.start} · ${b.duration} min`)) : [node('li', 'Brak rezerwacji.')])); }
async function startSession() {
  if (busy) return;
  voice.reset();
  busy = true; voice.update();
  try {
    if (session) { await api(`/api/sessions/${session.id}`, 'DELETE'); session = null; }
    session = await api('/api/sessions', 'POST', { mode: $('#mode').value, style: $('#style').value });
    $('#messages').replaceChildren(); $('#error').textContent = '';
    $('#session-status').textContent = session.mode === 'clarify' ? 'Doprecyzowanie włączone' : 'Strategia bazowa';
    addMessage('Cześć! Jestem automatycznym asystentem rezerwacji sal. Podaj salę, datę, godzinę i czas trwania. Możemy ustalić szczegóły w rozmowie.', 'assistant');
    await refreshBookings(); $('#message').focus();
  } catch (e) { error(e); } finally { busy = false; voice.update(); }
}
async function send(text) {
  if (busy || !text.trim()) return;
  if (text.length > $('#message').maxLength) { voice.cancel(); error(new Error('Wiadomość może mieć najwyżej 1000 znaków. Skróć tekst i spróbuj ponownie.')); return; }
  if (!session) { error(new Error('Rozpocznij nową sesję.')); return; }
  voice.cancel();
  busy = true; voice.update(); $('#send').disabled = true; $('#error').textContent = '';
  addMessage(text, 'user'); $('#message').value = ''; $('#counter').textContent = '0 / 1000';
  try { const r = await api(`/api/sessions/${session.id}/messages`, 'POST', { message: text }); addMessage(r.reply, 'assistant'); await refreshBookings(); }
  catch (e) { error(e); }
  finally { busy = false; voice.update(); $('#send').disabled = false; $('#message').focus(); }
}
$('#chat-form').addEventListener('submit', e => { e.preventDefault(); send($('#message').value); });
$('#message').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(e.target.value); } });
$('#message').addEventListener('input', e => $('#counter').textContent = `${e.target.value.length} / 1000`);
$('#new-session').addEventListener('click', startSession);
document.querySelectorAll('[data-prompt]').forEach(b => b.addEventListener('click', () => send(b.dataset.prompt)));
document.querySelectorAll('[data-page]').forEach(b => b.addEventListener('click', () => {
  voice.cancel();
  document.querySelectorAll('.page').forEach(p => p.hidden = p.id !== `page-${b.dataset.page}`);
  document.querySelectorAll('[data-page]').forEach(x => x.removeAttribute('aria-current')); b.setAttribute('aria-current', 'page');
  if (b.dataset.page === 'experiment') loadResults();
}));
$('#delete-session').addEventListener('click', async () => {
  if (busy) return;
  voice.reset();
  busy = true; voice.update();
  try { if (session) await api(`/api/sessions/${session.id}`, 'DELETE'); session = null; $('#messages').replaceChildren(); $('#bookings').replaceChildren(node('li', 'Brak rezerwacji.')); $('#session-status').textContent = 'Sesja zakończona'; $('#privacy-status').textContent = 'Usunięto sesję i jej rezerwacje. Możesz rozpocząć nową rozmowę.'; }
  catch(e) { $('#privacy-status').textContent = e.message; }
  finally { busy = false; voice.update(); }
});
const pct = n => `${(n * 100).toFixed(1)}%`;
async function loadResults() {
  try {
    evaluation = await api('/api/results');
    $('#experiment-status').textContent = `Zbiór: ${evaluation.total} przypadków · data odniesienia: ${evaluation.reference_date}`;
    $('#metrics').replaceChildren();
    for (const [label, value] of [['Przypadki analizy', evaluation.total], ['Poprawne decyzje — bazowa', pct(evaluation.summary.baseline.accuracy)], ['Poprawne decyzje — doprecyzowanie', pct(evaluation.summary.clarify.accuracy)]]) {
      const m = node('div', undefined, 'metric'); m.append(node('small', label), node('strong', String(value))); $('#metrics').append(m);
    }
    $('#categories tbody').replaceChildren();
    for (const [category, d] of Object.entries(evaluation.categories)) { const row = node('tr'); [category, d.count, pct(d.baseline), pct(d.clarify)].forEach(v => row.append(node('td', String(v)))); $('#categories tbody').append(row); }
    showCases();
  } catch(e) { $('#experiment-status').textContent = e.message; }
}
function showCases() {
  if (!evaluation) return;
  const filter = $('#filter').value;
  const cases = evaluation.cases.filter(c => filter === 'all' || (filter === 'wrong' && !c.clarify.correct) || (filter === 'difference' && c.clarify.action !== c.baseline.action));
  $('#cases').replaceChildren();
  for (const c of cases.slice(0, 30)) { const el = node('article', undefined, 'case'); el.append(node('h3', `${c.id} · ${c.input}`), node('p', `Oczekiwane: ${c.expected_action} · kategoria: ${c.category}`, 'expected'), node('p', `Bazowa: ${c.baseline.reply}`), node('p', `Doprecyzowanie: ${c.clarify.reply}`)); $('#cases').append(el); }
  if (!cases.length) $('#cases').append(node('p', 'Brak przypadków dla wybranego filtra.'));
}
$('#filter').addEventListener('change', showCases);
$('#download').addEventListener('click', () => { if (!evaluation) return; const url = URL.createObjectURL(new Blob([JSON.stringify(evaluation, null, 2)], {type:'application/json'})); const a = node('a'); a.href = url; a.download = 'wyniki-eksperymentu-188.json'; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000); });
(async () => { try { const rooms = await api('/api/rooms'); for (const r of rooms) { const el = node('div', undefined, 'room'); el.append(node('strong', `${r.id} · ${r.capacity} osób`), node('small', `${r.name} · ${r.equipment.join(', ')}`)); $('#rooms').append(el); } await startSession(); } catch(e) { error(e); } })();
