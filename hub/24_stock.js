/* 종목 하나 — 리포트와 채팅방에서 나온 말을 날짜순으로 */
const ROWS_N = 25;
const KINDS = [['all', '전체'], ['report', '리포트'], ['chat', '채팅방'], ['news', '뉴스']];
let stockState = {name: '', kind: 'all', shown: ROWS_N, detail: null}, stockSeq = 0;

/* 원문에서 찾을 말 — 카드 제목('반도체')은 여러 곳에 나오므로 내용 첫머리로 찾는다 */
const findKey = r => { const body = r.x.replace(/^…|…$/g, ''); return body.length > 12 ? body.slice(0, 60) : `${r.t} ${body}`.trim(); };
const isReportRow = r => r.k !== 'chat';
function rowsOf(detail, kind){
  if(kind === 'news') return detail.news;
  return detail.rows.filter(r => kind === 'all' || (kind === 'report') === isReportRow(r));
}
function entryHtml(r, name){
  if(r.u) return `<li class="entry"><b><a href="${esc(safeHref(r.u))}" target="_blank" rel="noopener noreferrer">${esc(r.t)}</a></b><p class="entry-by">${esc(r.o)}</p></li>`;
  if(r.k === 'chat') return `<li class="entry"><p>${markName(r.x, name)}</p><p class="entry-by">${esc(r.by)}, 채팅방</p></li>`;
  const pct = r.p == null ? '' : ` <span class="${upDown(r.p)}">${fmtPct(r.p)}</span>`;
  return `<li class="entry"><b>${esc(r.t)}</b>${pct}${r.a ? ` <span class="hint">${esc(r.a)}</span>` : ''}${r.x ? `<p>${markName(r.x, name)}</p>` : ''}
    <p class="entry-by">${r.by && r.by !== r.t ? esc(r.by) + ', ' : ''}${REPORTS.has(r.id) && REPORTS.get(r.id).type === 'weekly' ? '위클리' : '데일리'} 리포트 ${sourceBtn(r.id, findKey(r))}</p></li>`;
}
const markName = (text, name) => esc(text).split(esc(name)).join(`<mark>${esc(name)}</mark>`);

function byDate(rows){
  const groups = [];
  rows.forEach(r => { const last = groups[groups.length - 1]; if(last && last.d === r.d) last.rows.push(r); else groups.push({d: r.d, rows: [r]}); });
  return groups;
}
function drawRows(){
  const {detail, kind, shown, name} = stockState, rows = rowsOf(detail, kind);
  $('#stockRows').innerHTML = rows.length ? byDate(rows.slice(0, shown)).map(g => `<section class="day"><h3>${fmtDay(g.d)}</h3><ul>${g.rows.map(r => entryHtml(r, name)).join('')}</ul></section>`).join('')
    + (rows.length > shown ? `<button type="button" class="btn" id="moreRows">이전 기록 더 보기 (${(rows.length - shown).toLocaleString('ko-KR')}개)</button>` : '')
    : '<p class="hint">이 종류의 기록이 없습니다.</p>';
}
function headHtml(name, d){
  const q = quoteOf(name);
  return `<p><a class="back" href="#mine">내 종목</a></p>
    <div class="stock-head"><div><h1 class="page-title">${esc(name)}</h1>${q ? `<p class="stock-q">${quoteHtml(q)} <span class="hint">${esc(q.asof)}</span></p>` : ''}</div>${starBtn(name)}</div>
    ${d && d.why ? `<p class="why-ai">${esc(d.why.text)} <span class="hint">AI 요약, ${fmtDate(d.why.as_of)} 기준</span></p>` : ''}
    ${d && d.sectors.length ? `<p class="hint">리포트에서 함께 묶인 섹터: ${d.sectors.map(s => `<a href="#find/${encodeURIComponent(s.split('·')[0])}">${esc(s)}</a>`).join(', ')}</p>` : ''}`;
}
function renderStock(name){
  const host = $('#view-stock'), turn = ++stockSeq;               // 늦게 온 앞 종목이 지금 종목을 덮지 않게
  host.innerHTML = headHtml(name, null) + loadingHtml;
  const quotes = QUOTES ? Promise.resolve() : loadQuotes();
  return Promise.all([STOCKS.has(name) ? loadChunk('stock' + shardOf(name)) : null, quotes]).then(([shard]) => {
    if(turn !== stockSeq) return;
    const detail = own(shard, name);
    if(!detail){ host.innerHTML = headHtml(name, null) + `<div class="empty"><p>${esc(name)}은(는) 아직 리포트나 채팅방에 나온 적이 없습니다.</p><a class="btn" href="#find/${encodeURIComponent(name)}">찾기에서 검색하기</a></div>`; return; }
    stockState = {name, kind: stockState.name === name ? stockState.kind : 'all', shown: stockState.name === name ? stockState.shown : ROWS_N, detail};
    host.innerHTML = headHtml(name, detail) + `<div class="seg" role="group" aria-label="기록 종류">${KINDS.map(([k, label]) => {
      const n = rowsOf(detail, k).length; return n ? `<button type="button" data-kind="${k}" aria-pressed="${k === stockState.kind}">${label} ${n.toLocaleString('ko-KR')}</button>` : ''; }).join('')}</div><div id="stockRows"></div>`;
    drawRows();
  }).catch(e => { if(turn !== stockSeq) return; console.error(e); host.innerHTML = headHtml(name, null) + failHtml('종목 기록'); });
}
document.addEventListener('click', e => {
  if(e.target.closest('#moreRows')){ stockState = {...stockState, shown: stockState.shown + ROWS_N * 2}; drawRows(); return; }
  const b = e.target.closest('[data-kind]'); if(!b) return;
  stockState = {...stockState, kind: b.dataset.kind, shown: ROWS_N};
  $$('[data-kind]').forEach(x => x.setAttribute('aria-pressed', x === b));
  drawRows();
});
