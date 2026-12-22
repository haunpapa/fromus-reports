/* 데이터 조각(청크) 불러오기 — 첫 화면은 today 만 받고 나머지는 필요할 때 받는다 */
const KB = window.KB_URL || {};
const CHUNKS = {};
/* 배포가 바뀌면 옛 화면이 가리키는 조각은 사라진다. 새 화면으로 옮겨 가되, 같은 빌드에서는 한 번만 — 되풀이해 새로고침하지 않는다 */
const STALE_KEY = 'fu-stale-build';
function openNewShell(){
  try{
    if(sessionStorage.getItem(STALE_KEY) === KB.today) return false;
    sessionStorage.setItem(STALE_KEY, KB.today);
  }catch(e){ return false; }
  reloadFresh();
  return true;
}
function loadChunk(name){
  if(!KB[name]) return Promise.resolve(null);                  // 이 빌드에 없는 조각
  if(!CHUNKS[name]) CHUNKS[name] = fetch(KB[name])
    .then(r => {
      if(r.status === 404 && openNewShell()) return new Promise(() => {});      // 곧 새 화면으로 바뀐다 — 실패 안내를 띄우지 않는다
      if(!r.ok) throw new Error(`${name}: HTTP ${r.status}`);
      return r.json();
    })
    .catch(e => { delete CHUNKS[name]; throw e; });            // 실패는 기억하지 않는다 — 다시 시도할 수 있게
  return CHUNKS[name];
}
/* 조각을 못 받았을 때 그 자리에 보이는 안내. 다시 시도하면 지금 화면을 새로 그린다 */
const failHtml = what => `<div class="empty" role="alert"><p>${esc(what)}을(를) 불러오지 못했습니다. 인터넷 연결을 확인해 주세요.</p>
  <button type="button" class="btn" data-retry>다시 불러오기</button></div>`;
const loadingHtml = '<p class="loading" role="status">불러오는 중…</p>';

/* ── 리포트 ── */
const REPORTS = new Map((D.reports || []).map(r => [r.id, r]));
const sourceBtn = (id, q, label = '원문 보기') => REPORTS.has(id)
  ? `<a class="src" href="${esc(REPORTS.get(id).file)}" data-report="${esc(id)}" data-q="${esc(q || '')}">${esc(label)}</a>` : '';

/* ── 종목 ── */
const STOCKS = new Map((D.stocks || []).map(s => [s.n, s]));
const SHARDS = 'abcdefgh';                                      // hublib/stockbook.py SHARDS 와 같아야 한다
const shardOf = name => SHARDS[[...name].reduce((a, c) => a + c.codePointAt(0), 0) % SHARDS.length];
const ALIASES = new Map(Object.entries(D.aliases || {}));
const NAME_BY_KEY = new Map((D.stocks || []).map(s => [norm(s.n), s.n]));
const stockHref = name => '#stock/' + encodeURIComponent(name);
/* 별칭·띄어쓰기가 달라도 기록이 있는 종목 이름으로. 모르면 '' */
const resolveStock = raw => { const key = norm(raw); return ALIASES.get(key) || NAME_BY_KEY.get(key) || ''; };

/* ── 시세 ── 표에 없으면 리포트에 적힌 등락으로 대신한다. usual 이 거짓이면 목록에서 그 줄만 기준일을 따로 적는다 */
let QUOTES = null;
const loadQuotes = () => loadChunk('quotes').then(q => { QUOTES = q; return q; }).catch(() => null);
/* intraday 가 null 이면 마감 값인지 확인하지 못한 것 — 날짜만 적는다 */
const closeLabel = asof => asof.date ? fmtDate(asof.date) + (asof.intraday == null ? '' : asof.intraday ? ' 장중' : ' 종가') : '기준일을 확인하지 못한 시세';
const usAsof = v => closeLabel({date: v[2], intraday: v[4]});
/* 해외 시세의 대표 기준일 — 가장 많은 종목이 가진 것. 비트코인·일본 종목·선물은 다를 수 있다 */
function usLabel(){
  const tally = Object.values((QUOTES && QUOTES.us) || {}).map(usAsof).reduce((acc, k) => ({...acc, [k]: (acc[k] || 0) + 1}), {});
  return Object.keys(tally).sort((a, b) => tally[b] - tally[a])[0] || '';
}
const wonQuote = (v, asof) => ({price: v[0].toLocaleString('ko-KR') + '원', pct: v[1], asof: closeLabel(asof), usual: closeLabel(asof) === closeLabel(QUOTES.asof)});
function quoteOf(name){
  const kr = QUOTES && own(QUOTES.kr, name), etf = QUOTES && own(QUOTES.etf, name), us = QUOTES && own(QUOTES.us, name);
  if(kr) return wonQuote(kr, QUOTES.asof);
  if(etf) return wonQuote(etf, QUOTES.etf_asof);
  if(us) return {price: us[3] + us[0].toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}), pct: us[1], asof: usAsof(us), usual: usAsof(us) === usLabel()};
  const p = (STOCKS.get(name) || {}).p;
  return p ? {price: '', pct: p[0], asof: `${fmtDate(p[1])} 리포트`, usual: false} : null;
}
const quoteHtml = q => q ? `${q.price ? `<span class="q-price">${esc(q.price)}</span>` : ''}<span class="q-pct ${upDown(q.pct)}">${fmtPct(q.pct)}</span>` : '';
/* 목록 위에 한 번만 적는 기준일. 국내 날짜를 모르면 모른다고 적는다 */
function quoteNote(){
  if(!QUOTES) return '';
  const known = [QUOTES.asof.date ? `국내 ${closeLabel(QUOTES.asof)}` : '', usLabel() ? `해외 ${usLabel()}` : ''].filter(Boolean);
  return [known.length ? `시세는 ${known.join(', ')} 기준입니다.` : '', !QUOTES.asof.date && Object.keys(QUOTES.kr).length ? '국내 시세는 기준일을 확인하지 못했습니다.' : ''].filter(Boolean).join(' ');
}
