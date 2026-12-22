/* 오늘 — 리포트 한 편을 '무엇을 할지'로 줄인 화면 */
const STALE_DAYS = 4;
const UPCOMING_N = 3;

function indexHtml(i){
  return `<div class="idx"><dt>${esc(i.n)}</dt><dd>${esc(i.v)} ${i.p == null ? `<span class="idx-c">${esc(i.c)}</span>` : `<span class="${upDown(i.p)}">${fmtPct(i.p)}</span>`}</dd></div>`;
}
function coverHtml(r){
  const lines = (r.lines && r.lines.length ? r.lines : [r.headline]).map(l => `<span>${esc(l)}</span>`).join(' ');
  const old = -daysUntil(r.sort_date);
  return `<header class="cover">
    <p class="cover-day">${fmtDate(r.sort_date)} ${r.weekday ? esc(r.weekday) + '요일' : ''} 리포트${old > STALE_DAYS ? ` <b class="stale">${old}일 전 것입니다. 새 리포트가 아직 없습니다</b>` : ''}</p>
    <h1>${lines}</h1>
    ${r.subhead ? `<p class="cover-sub">${esc(r.subhead)}</p>` : ''}
    ${aiDailyHtml()}
    <dl class="idx-row">${r.indices.map(indexHtml).join('')}</dl>
    <a class="btn btn-cover" href="${esc(r.file)}" data-report="${esc(r.id)}">리포트 전문 읽기</a>
  </header>`;
}
function aiDailyHtml(){
  const lines = (D.ai && D.ai.daily) || [];
  return lines.length ? `<ul class="ai-lines" aria-label="AI가 줄인 세 줄">${lines.map(l => `<li>${esc(l)}</li>`).join('')}</ul><p class="ai-note">AI가 리포트를 줄인 문장입니다</p>` : '';
}

/* ── 할 일 · 하지 말 것 · 지켜볼 것 ── */
const whyHtml = a => a.why ? `<span class="why">${esc(a.why)}</span>` : '';
function todoHtml(r){
  const done = doneOf(r.id), items = r.actions.do;
  if(!items.length) return '';
  return `<section class="block"><h2>할 일 <span class="tally" id="doneTally">${doneText(done, items)}</span></h2><ul class="todo">${items.map((a, i) => `
    <li><label><input type="checkbox" data-done="${i}" ${done.includes(i) ? 'checked' : ''}><span class="t"><b>${esc(a.t)}</b>${whyHtml(a)}</span></label></li>`).join('')}</ul></section>`;
}
const doneText = (done, items) => { const n = done.filter(i => i < items.length).length; return n === items.length ? '모두 했어요' : `${items.length}개 중 ${n}개 했어요`; };
function listHtml(title, cls, items){
  return items.length ? `<section class="block"><h2>${title}</h2><ul class="${cls}">${items.map(a => `<li><span class="t"><b>${esc(a.t)}</b>${whyHtml(a)}</span></li>`).join('')}</ul></section>` : '';
}

/* ── 다음 일정 ── */
function nextHtml(){
  const next = upcomingEvents().slice(0, UPCOMING_N);
  if(!next.length) return '';
  return `<section class="block"><h2>다음 일정</h2><ol class="next">${next.map(e => `<li>${eventDday(e)}
      <span class="t"><b>${e.items.slice(0, 3).map(esc).join(', ')}</b><span class="why">${fmtDate(e.date)} ${weekdayOf(e.date)}요일${e.items.length > 3 ? `, 그 밖에 ${e.items.length - 3}건` : ''}</span></span></li>`).join('')}</ol>
    <a class="more" href="#agenda">일정 모두 보기</a></section>`;
}

/* ── 내 종목 소식 ── 몇 개 담을 때까지는 담기 버튼을 함께 둔다 */
const ENOUGH_MINE = 3, MY_NEWS_N = 6, SUGGEST_CHIPS = 8;
function myNewsHtml(){
  const mine = watched();
  const rows = mine.map(n => STOCKS.get(n) || {n, d: ''}).sort((a, b) => b.d.localeCompare(a.d)).slice(0, MY_NEWS_N);
  const picks = mine.length < ENOUGH_MINE ? (D.stocks || []).filter(s => !mine.includes(s.n)).slice(0, SUGGEST_CHIPS) : [];
  return `<section class="block" id="myNews"><h2>내 종목 소식</h2>
    ${rows.length ? `<p class="hint">${quoteNote()}</p><ul class="rows">${rows.map(s => stockRowHtml(s)).join('')}</ul>` : '<p class="hint">관심 있는 종목을 담아 두면 리포트와 채팅방에서 나온 말을 여기서 바로 볼 수 있어요.</p>'}
    ${picks.length ? `<div class="chips">${picks.map(s => `<button type="button" class="chip" data-watch="${esc(s.n)}">${esc(s.n)} 담기</button>`).join('')}</div>` : ''}
    <a class="more" href="#mine">${mine.length ? `담은 종목 ${mine.length}개 모두 보기` : '다른 종목 찾아 담기'}</a></section>`;
}

function weeklyAiHtml(){
  const w = D.ai && D.ai.weekly;
  if(!w) return '';
  return `<section class="block"><h2>${esc(w.title || '이번 주 흐름')}</h2><p>${esc(w.summary || '')}</p>
    ${(w.risks || []).length ? `<ul class="plain">${w.risks.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}<p class="ai-note">AI가 최근 7일 리포트를 줄인 글입니다</p></section>`;
}

function renderToday(){
  const host = $('#view-today'), r = D.report;
  if(!r){ host.innerHTML = '<div class="empty"><p>아직 올라온 리포트가 없습니다.</p></div>'; return; }
  const q = r.quote || {};
  host.innerHTML = `${coverHtml(r)}
    <div class="today-grid"><div>
      ${todoHtml(r)}${listHtml('하지 말 것', 'dont', r.actions.dont)}${listHtml('지켜볼 것', 'watch', r.actions.watch)}
      ${q.text ? `<blockquote class="quote"><p>${esc(q.text)}</p><cite>${esc((q.cite || '').replace(/^[—\-\s]+/, ''))}</cite></blockquote>` : ''}
    </div><div>${nextHtml()}${flowHtml()}${myNewsHtml()}${weeklyAiHtml()}</div></div>`;
  bindFlow(host);
  if(watched().length && !QUOTES) return loadQuotes().then(q2 => { if(q2) redrawMyNews(); });
}
function redrawMyNews(){ const el = $('#myNews'); if(el) el.outerHTML = myNewsHtml(); }

document.addEventListener('change', e => {
  const box = e.target.closest('[data-done]'); if(!box || !D.report) return;
  toggleDone(D.report.id, +box.dataset.done);
  $('#doneTally').textContent = doneText(doneOf(D.report.id), D.report.actions.do);
});
