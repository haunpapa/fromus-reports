/* 찾기 — 리포트·대표님 말·용어를 한 번에, 최신순으로 */
const FIND_N = 20;
const FIND_KINDS = [['all', '전체'], ['리포트', '리포트'], ['대표님', '대표님 말'], ['용어', '용어']];
let findState = {q: '', kind: 'all', shown: FIND_N};
let FIND = [], findAll = false, findOldFailed = false;                                  // 최근 90일을 먼저 받고 나머지를 이어 붙인다
let findTimer = 0;

const withHay = items => (items || []).map(i => ({...i, hay: norm(i.t + ' ' + i.x + ' ' + (i.by || ''))}));
function loadFind(){
  const recent = FIND.length ? Promise.resolve() : loadChunk('find').then(x => { FIND = withHay(x); });
  return recent.then(() => {
    if(findAll) return;
    findOldFailed = false;
    loadChunk('findold').then(x => { if(findAll) return; FIND = [...FIND, ...withHay(x)]; findAll = true; })
      .catch(() => { findOldFailed = true; }).then(drawFind);
  });
}
const scopeText = () => findAll ? '' : findOldFailed ? ' 최근 90일 기록만 찾았습니다. 이전 기록은 불러오지 못했습니다.' : ' 최근 90일을 먼저 보여 드립니다. 이전 기록을 불러오는 중…';

/* '하닉' 으로 찾아도 'SK하이닉스' 가 나오게 — 낱말마다 같은 뜻의 이름을 함께 본다 */
const wordForms = w => { const k = norm(w), full = ALIASES.get(k); return full ? [k, norm(full)] : [k]; };
const queryWords = q => q.trim().split(/\s+/).filter(Boolean).map(wordForms);
const searchFind = (q, kind) => { const words = queryWords(q);
  return FIND.filter(i => (kind === 'all' || i.k === kind) && words.every(forms => forms.some(f => i.hay.includes(f)))); };

function highlight(text, q){
  const words = q.trim().split(/\s+/).filter(w => w.length > 1).flatMap(w => [w, ALIASES.get(norm(w))].filter(Boolean));
  if(!words.length) return esc(text);
  const re = new RegExp('(' + words.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|') + ')', 'gi');
  return text.split(re).map((part, i) => i % 2 ? `<mark>${esc(part)}</mark>` : esc(part)).join('');
}
/* 긴 글은 찾은 말이 보이는 자리부터 */
function excerpt(text, q, limit = 170){
  if(text.length <= limit) return text;
  const at = q.trim().split(/\s+/).map(w => text.toLowerCase().indexOf(w.toLowerCase())).filter(i => i >= 0);
  const from = at.length ? Math.max(0, Math.min(...at) - 50) : 0;
  return (from ? '…' : '') + text.slice(from, from + limit) + (from + limit < text.length ? '…' : '');
}
function hitHtml(i, q){
  const isTerm = i.k === '용어', body = isTerm ? i.x : excerpt(i.x, q);
  return `<li class="entry">${i.t ? `<b>${highlight(i.t, q)}</b>` : ''}${body ? `<p>${highlight(body, q)}</p>` : ''}
    <p class="entry-by">${fmtDay(i.d)}, ${esc(i.by || (isTerm ? '용어 풀이' : '리포트'))}${i.id ? ' ' + sourceBtn(i.id, i.t || i.x.slice(0, 60)) : ', 채팅방'}</p></li>`;
}
function stockHits(q){
  const exact = resolveStock(q), key = norm(q);
  const near = n => STOCKS.has(n) && (norm(n).startsWith(key) || /[가-힣]/.test(key));          // 'PER' 로 '구리(Copper)' 를 권하지 않는다
  const names = exact ? [exact] : key.length > 1 ? suggestStocks(q).filter(near).slice(0, 4) : [];
  return names.length ? `<div class="chips">${names.map(n => `<a class="chip" href="${stockHref(n)}">${esc(n)} 기록 ${STOCKS.has(n) ? STOCKS.get(n).c.toLocaleString('ko-KR') + '개' : ''} 보기</a>`).join('')}</div>` : '';
}
function browseHtml(){
  const recent = recentQueries(), latest = (D.reports || []).slice(0, 7);
  return `${recent.length ? `<section class="block"><h2>최근에 찾은 말</h2><div class="chips">${recent.map(q => `<a class="chip" href="#find/${encodeURIComponent(q)}">${esc(q)}</a>`).join('')}</div></section>` : ''}
    <section class="block"><h2>최근 리포트</h2><ul class="rows">${latest.map(r => `<li class="row"><a class="row-main" href="${esc(r.file)}" data-report="${esc(r.id)}"><span class="row-top"><b>${esc(r.headline)}</b></span>
      <span class="row-meta">${fmtDay(r.sort_date)}, ${r.type === 'weekly' ? '위클리' : '데일리'}</span></a></li>`).join('')}</ul>
      <a class="more" href="index.html">지난 리포트 모두 보기 (${(D.reports || []).length}편)</a></section>
    <section class="block"><h2>다른 자료</h2><a class="more" href="trade.html">대한민국 수출입동향 대시보드</a></section>`;
}
function drawFind(){
  const {q, kind, shown} = findState, host = $('#findResults'); if(!host) return;
  if(!q.trim() && kind === 'all'){ host.innerHTML = browseHtml(); return; }
  const hits = searchFind(q, kind);
  host.innerHTML = `${q.trim() ? stockHits(q) : ''}<p class="hint" id="findScope">${hits.length ? `${hits.length.toLocaleString('ko-KR')}개를 찾았습니다. 최신순입니다.` : ''}${scopeText()}</p>
    ${hits.length ? `<ul class="hits">${hits.slice(0, shown).map(i => hitHtml(i, q)).join('')}</ul>${hits.length > shown ? '<button type="button" class="btn" id="moreHits">결과 더 보기</button>' : ''}`
      : findAll || findOldFailed ? `<div class="empty"><p>‘${esc(q.trim())}’에 맞는 기록이 없습니다. 낱말을 줄이거나 다른 말로 찾아 보세요.</p></div>` : ''}`;
}
function setQuery(q){
  if(!$('#view-find').classList.contains('active')) return;       // 치자마자 다른 화면으로 갔으면 주소를 되돌리지 않는다
  findState = {...findState, q, shown: FIND_N};
  history.replaceState(null, '', q.trim() ? '#find/' + encodeURIComponent(q.trim()) : '#find');   // 주소를 복사해 보내면 같은 결과가 열린다
  currentHash = location.hash;
  drawFind();
}
function renderFind(arg){
  findState = {q: arg || '', kind: arg === findState.q ? findState.kind : 'all', shown: arg === findState.q ? findState.shown : FIND_N};
  $('#view-find').innerHTML = `<h1 class="page-title">찾기</h1>
    <form class="field" id="findForm" role="search"><label for="q">리포트, 대표님 말, 용어를 한 번에 찾습니다</label>
      <input id="q" type="search" value="${esc(findState.q)}" placeholder="예: 200일선, PCE, 하이닉스" autocomplete="off" enterkeyhint="search"></form>
    <div class="seg" role="group" aria-label="종류">${FIND_KINDS.map(([k, label]) => `<button type="button" data-fkind="${k}" aria-pressed="${k === findState.kind}">${label}</button>`).join('')}</div>
    <div id="findResults">${findState.q ? loadingHtml : ''}</div>`;
  $('#q').addEventListener('input', e => { clearTimeout(findTimer); findTimer = setTimeout(() => setQuery(e.target.value), 150); });
  $('#findForm').addEventListener('submit', e => { e.preventDefault(); clearTimeout(findTimer); const q = $('#q').value; setQuery(q); if(q.trim()) pushRecent(q.trim()); $('#q').blur(); });
  $('#findResults').addEventListener('click', e => { if(findState.q.trim() && e.target.closest('a')) pushRecent(findState.q.trim()); });
  if(!findState.q) drawFind();
  return loadFind().then(drawFind).catch(e => { console.error(e); $('#findResults').innerHTML = failHtml('찾기 자료'); });
}
document.addEventListener('click', e => {
  if(e.target.closest('#moreHits')){ findState = {...findState, shown: findState.shown + FIND_N * 2}; drawFind(); return; }
  const b = e.target.closest('[data-fkind]'); if(!b) return;
  findState = {...findState, kind: b.dataset.fkind, shown: FIND_N};
  $$('[data-fkind]').forEach(x => x.setAttribute('aria-pressed', x === b));
  drawFind();
});
document.addEventListener('keydown', e => {
  if(e.key !== '/' || e.metaKey || e.ctrlKey || /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName) || $('#reportModal').classList.contains('open')) return;
  e.preventDefault();
  if(!$('#view-find').classList.contains('active')) go('find');
  setTimeout(() => { const q = $('#q'); if(q) q.focus(); }, 60);
});
