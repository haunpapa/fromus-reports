/* 흐름 — 어떤 섹터 이야기가 늘었나, 지수는 어떻게 움직였나, 대표님이 무엇을 되풀이해 말하나 */
const LEADER = '대표님', SECTORS_N = 10, CARDS_N = 8, VIEWS_N = 6, COLS_N = 9;                // COLS_N: 휴대폰에서 글자가 겹치지 않는 막대 수
let trendState = {index: '코스피', sectors: SECTORS_N, sector: '', cards: CARDS_N, month: '', views: VIEWS_N};
let TREND = null, trendSeq = 0;

const trendHref = arg => '#trend' + (arg ? '/' + encodeURIComponent(arg) : '');
const indexFmt = name => v => v.toLocaleString('ko-KR', {minimumFractionDigits: name === '원/달러' ? 1 : 2, maximumFractionDigits: name === '원/달러' ? 1 : 2}) + (name === '원/달러' ? '원' : '');
const shares = s => s.by.map((n, i) => n / Math.max(1, TREND.months[i][1]));

/* ── 시장·섹터 ── */
function lineSpec(){
  const i = TREND.indices.find(x => x.n === trendState.index) || TREND.indices[0];
  return {id: 'idxChart', label: i.n, d: i.d, v: i.v, fmt: indexFmt(i.n), marks: null, showLast: true};
}
function indexBlock(){
  if(!TREND.indices.length) return '';
  const now = lineSpec().label;
  return `<section class="block" id="indices"><h2>지수와 환율</h2>
    <div class="seg" role="group" aria-label="지수">${TREND.indices.map(i => `<button type="button" data-index="${esc(i.n)}" aria-pressed="${i.n === now}">${esc(i.n)}</button>`).join('')}</div>
    <div id="indexBody">${chartHtml(lineSpec())}</div></section>`;
}
function sectorRow(s, top){
  const names = s.stocks.slice(0, 3).map(x => x[0]).join(', ');
  return `<li class="row"><a class="row-main" href="${trendHref(s.t)}">
    <span class="row-top"><b class="name">${esc(s.t)}</b><span class="row-q"><b>${s.now}편</b> <span class="hint">그 앞 ${s.was}편</span></span></span>
    <span class="sector-line"><span class="row-meta">${esc(names) || `마지막 ${fmtDate(s.last)}`}</span>${sparkHtml(shares(s), top)}</span></a></li>`;
}
function sectorsHtml(){
  const all = TREND.sectors, top = Math.max(.01, ...all.flatMap(shares)), shown = trendState.sectors;
  if(!all.length) return '';
  return `<section class="block" id="sectors"><h2>리포트에 자주 나온 섹터</h2>
    <p class="hint">최근 데일리 ${TREND.window}편 가운데 그 섹터를 다룬 편수입니다. 작은 막대는 ${monthName(TREND.months[0][0])}부터 ${monthName(TREND.months[TREND.months.length - 1][0])}까지 달마다 다룬 비율입니다.</p>
    <ul class="rows">${all.slice(0, shown).map(s => sectorRow(s, top)).join('')}</ul>
    ${all.length > shown ? `<button type="button" class="btn wide" data-more="sectors">섹터 ${all.length - shown}개 더 보기</button>` : ''}</section>`;
}
const marketHtml = () => indexBlock() + sectorsHtml();

/* ── 섹터 하나 ── */
function monthBars(s){
  const from = Math.max(0, s.by.length - COLS_N);
  return `<ol class="cols">${s.by.slice(from).map((n, i) => { const [m, all] = TREND.months[from + i], pct = Math.round(n / Math.max(1, all) * 100);
    return `<li><span class="col-bar"><span class="col-v">${pct}%</span><i style="height:${pct}%"></i></span><span class="col-m">${+m.slice(5)}월<span class="col-n">${n}/${all}</span></span></li>`; }).join('')}</ol>`;
}
const chipStock = ([n, p]) => { const text = `${esc(n)}${p == null ? '' : ` <span class="${upDown(p)}">${fmtPct(p)}</span>`}`;
  return STOCKS.has(n) ? `<a href="${stockHref(n)}">${text}</a>` : `<span>${text}</span>`; };
function cardHtml(c){
  return `<li class="entry"><b>${esc(c.n)}</b>${c.x ? `<p>${esc(c.x)}</p>` : ''}${c.s.length ? `<p class="card-stocks">${c.s.map(chipStock).join('')}</p>` : ''}
    <p class="entry-by">데일리 리포트 ${sourceBtn(c.id, findKey({t: c.n, x: c.x}))}</p></li>`;
}
const dayList = (rows, one) => byDate(rows).map(g => `<section class="day"><h3>${fmtDay(g.d)}</h3><ul>${g.rows.map(one).join('')}</ul></section>`).join('');
function sectorHtml(s){
  const left = s.cards.length - trendState.cards;
  return `<p><a class="back" href="#trend">흐름</a></p><h1 class="page-title">${esc(s.t)}</h1>
    <p>최근 데일리 ${TREND.window}편 가운데 ${s.now}편에서 다뤘습니다. 그 앞 ${TREND.window}편에서는 ${s.was}편이었습니다.</p>
    <section class="block"><h2>달마다 다룬 비율</h2>${monthBars(s)}<p class="hint">그 달 데일리 가운데 이 섹터 카드가 실린 편수의 비율입니다.</p></section>
    ${s.stocks.length ? `<section class="block"><h2>자주 실린 종목</h2><p class="hint">이 섹터만 다룬 카드에 실린 횟수입니다.</p><div class="chips">${s.stocks.map(([n, k]) => `<a class="chip" href="${stockHref(n)}">${esc(n)} <span class="hint">${k}번</span></a>`).join('')}</div></section>` : ''}
    <section class="block"><h2>최근 내용</h2>${dayList(s.cards.slice(0, trendState.cards), cardHtml)}
      ${left > 0 ? `<button type="button" class="btn wide" data-more="cards">이전 내용 더 보기 (${left}개)</button>` : ''}</section>`;
}
const noSectorHtml = name => `<p><a class="back" href="#trend">흐름</a></p><h1 class="page-title">${esc(name)}</h1>
  <div class="empty"><p>이 이름으로 모아 둔 섹터가 없습니다.</p><a class="btn" href="#find/${encodeURIComponent(name.split('·')[0])}">찾기에서 검색하기</a></div>`;

/* ── 대표님 생각 ── */
const sayHtml = o => `<li class="entry"><p>${esc(o.x)}</p><p class="entry-by">${fmtDay(o.d)} ${sourceBtn(o.id, findKey({t: '', x: o.x}))}</p></li>`;
function principleHtml(p, top){
  return `<li><details class="principle"><summary><span class="row-top"><b class="name">${esc(p.t)}</b><span class="row-q hint">${p.n}번</span></span>
    <span class="sector-line"><span class="row-meta">${esc(p.x)}</span>${sparkHtml(p.by, top)}</span></summary>
    <ul>${p.say.map(sayHtml).join('') || '<li class="hint">대표님이 이 원칙을 직접 말한 대목은 찾지 못했습니다.</li>'}</ul></details></li>`;
}
function principlesHtml(){
  const all = TREND.principles, top = Math.max(1, ...all.flatMap(p => p.by));
  return all.length ? `<section class="block" id="principles"><h2>되풀이해 말하는 원칙</h2>
    <p class="hint">숫자는 리포트에 그 원칙이 나온 횟수입니다(할 일 목록과 다른 쌤의 말 포함). 작은 막대는 달마다 나온 횟수이고, 누르면 대표님의 최근 발언이 나옵니다.</p>
    <ul class="rows">${all.map(p => principleHtml(p, top)).join('')}</ul></section>` : '';
}
function viewHtml(v){
  return `<li class="entry"><b>${esc(v.h)}</b>${v.q ? `<blockquote>“${esc(v.q)}”</blockquote>` : ''}
    ${v.p.length ? `<details class="points"><summary>핵심 ${v.p.length}가지</summary><ul class="plain">${v.p.map(x => `<li>${esc(x)}</li>`).join('')}</ul></details>` : ''}
    <p class="entry-by">${REPORTS.has(v.id) && REPORTS.get(v.id).type === 'weekly' ? '위클리' : '데일리'} 리포트 ${sourceBtn(v.id, findKey({t: v.h, x: v.q}))}</p></li>`;
}
function viewsBody(){
  const rows = TREND.views.filter(v => v.d.startsWith(trendState.month)), left = rows.length - trendState.views;
  return dayList(rows.slice(0, trendState.views), viewHtml) + (left > 0 ? `<button type="button" class="btn wide" data-more="views">${monthName(trendState.month)} 관점 더 보기 (${left}개)</button>` : '');
}
function viewsHtml(){
  if(!TREND.views.length) return '';
  const months = [...new Set(TREND.views.map(v => v.d.slice(0, 7)))];
  if(!months.includes(trendState.month)) trendState = {...trendState, month: months[0]};
  return `<section class="block" id="views"><h2>날짜별 관점</h2>
    <div class="seg" role="group" aria-label="달">${months.map(m => `<button type="button" data-month="${m}" aria-pressed="${m === trendState.month}">${monthName(m)}</button>`).join('')}</div>
    <div id="viewsBody">${viewsBody()}</div></section>`;
}
const leaderHtml = () => principlesHtml() + viewsHtml();

/* ── 화면 ── */
function trendTabs(arg){
  const tab = (to, label) => `<a href="${trendHref(to)}"${to === arg ? ' aria-current="page"' : ''}>${label}</a>`;
  return `<h1 class="page-title">흐름</h1><nav class="seg" aria-label="흐름 안에서 이동">${tab('', '시장·섹터')}${tab(LEADER, '대표님 생각')}</nav>`;
}
function drawTrend(arg){
  const host = $('#view-trend'), sector = TREND.sectors.find(s => s.t === arg);
  if(arg && arg !== LEADER){ host.innerHTML = sector ? sectorHtml(sector) : noSectorHtml(arg); return; }
  host.innerHTML = trendTabs(arg) + (arg ? leaderHtml() : marketHtml());
  if(!arg && TREND.indices.length) bindChart(lineSpec());
}
function renderTrend(arg){
  const host = $('#view-trend'), turn = ++trendSeq;
  if(arg !== trendState.sector) trendState = {...trendState, sector: arg, cards: CARDS_N};
  if(!TREND) host.innerHTML = trendTabs(arg) + loadingHtml;
  return loadChunk('trend').then(t => {
    if(turn !== trendSeq) return;
    if(!t){ host.innerHTML = trendTabs(arg) + failHtml('흐름 자료'); return; }
    TREND = t; drawTrend(arg);
  }).catch(e => { if(turn !== trendSeq) return; console.error(e); host.innerHTML = trendTabs(arg) + failHtml('흐름 자료'); });
}
/* 한 번에 늘릴 개수, 늘어난 항목 */
const TREND_MORE = {sectors: [SECTORS_N * 3, '#sectors .row-main'], cards: [CARDS_N, '#view-trend .entry'], views: [VIEWS_N * 2, '#viewsBody .entry']};
document.addEventListener('click', e => {
  const index = e.target.closest('[data-index]'), month = e.target.closest('[data-month]'), more = e.target.closest('[data-more]');
  const press = (b, group) => $$(group).forEach(x => x.setAttribute('aria-pressed', x === b));
  if(index){ trendState = {...trendState, index: index.dataset.index}; press(index, '[data-index]'); $('#indexBody').innerHTML = chartHtml(lineSpec()); bindChart(lineSpec()); }
  if(month){ trendState = {...trendState, month: month.dataset.month, views: VIEWS_N}; press(month, '[data-month]'); $('#viewsBody').innerHTML = viewsBody(); }
  if(!more) return;
  const k = more.dataset.more, from = trendState[k], [step, items] = TREND_MORE[k]; trendState = {...trendState, [k]: from + step};
  if(k === 'views') $('#viewsBody').innerHTML = viewsBody(); else drawTrend(trendState.sector);
  focusNth(items, from);
});
