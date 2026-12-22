/* 내 종목 — 담은 종목과, 담을 종목 고르기 */
const POPULAR_N = 20, SUGGEST_N = 8;
let popularShown = POPULAR_N;

const starBtn = name => { const on = isWatched(name);
  return `<button type="button" class="star" data-watch="${esc(name)}" aria-pressed="${on}" aria-label="${esc(name)} ${on ? '빼기' : '담기'}">${on ? '담음' : '담기'}</button>`; };

function stockRowHtml(s, {star = false} = {}){
  const q = quoteOf(s.n), known = STOCKS.has(s.n);
  const meta = [s.x ? fmtDate(s.xd || s.d) : '', s.r ? `최근 한 달 ${s.r}번` : '', q && !q.usual ? `등락은 ${q.asof} 기준` : ''].filter(Boolean).join(', ');
  const line = s.x || (known ? `${fmtDay(s.d)}에 마지막으로 나왔어요` : '아직 리포트나 채팅방에 나온 적이 없어요');
  return `<li class="row"><a class="row-main" href="${stockHref(s.n)}">
      <span class="row-top"><b class="name${isWatched(s.n) ? ' mine' : ''}">${esc(s.n)}</b><span class="row-q">${quoteHtml(q)}</span></span>
      <span class="row-line">${esc(line)}</span>
      ${meta ? `<span class="row-meta">${meta}</span>` : ''}
    </a>${star ? starBtn(s.n) : ''}</li>`;
}

function mineListHtml(){
  const mine = watched().map(n => STOCKS.get(n) || {n, d: ''}).sort((a, b) => b.d.localeCompare(a.d));
  return mine.length ? `<p class="hint">${quoteNote()}</p><ul class="rows">${mine.map(s => stockRowHtml(s, {star: true})).join('')}</ul>`
    : '<p class="hint">아직 담은 종목이 없습니다. 위에서 이름으로 찾거나 아래 목록에서 담아 보세요. 담은 종목은 이 휴대폰(브라우저)에만 저장됩니다.</p>';
}
function popularHtml(){
  const mine = new Set(watched()), rest = (D.stocks || []).filter(s => !mine.has(s.n));
  const note = mine.size ? '' : quoteNote();                       // 담은 종목이 있으면 그 목록 위에 이미 적혀 있다
  return `${note ? `<p class="hint">${note}</p>` : ''}<ul class="rows">${rest.slice(0, popularShown).map(s => stockRowHtml(s, {star: true})).join('')}</ul>
    ${rest.length > popularShown ? `<button type="button" class="btn" id="morePopular">종목 더 보기</button>` : ''}`;
}
function drawMine(){ $('#mineList').innerHTML = mineListHtml(); $('#popular').innerHTML = popularHtml(); }

/* 이름이 앞에서부터 맞는 것을 먼저, 그다음 많이 나온 순. 리포트에 없던 국내 상장 종목도 담을 수 있다 */
function suggestStocks(raw){
  const key = norm(raw); if(!key) return [];
  const alias = ALIASES.get(key);
  const listed = QUOTES ? [...Object.keys(QUOTES.kr), ...Object.keys(QUOTES.etf)].filter(n => !STOCKS.has(n)) : [];
  const hits = [...STOCKS.keys(), ...listed].filter(n => norm(n).includes(key));
  const ranked = [...hits.filter(n => norm(n).startsWith(key)), ...hits.filter(n => !norm(n).startsWith(key))];
  return [...new Set([...(alias ? [alias] : []), ...ranked])].slice(0, SUGGEST_N);
}
function drawSuggest(){
  const raw = $('#addStock').value, box = $('#suggest'), found = suggestStocks(raw);
  box.innerHTML = !raw.trim() ? '' : found.length ? `<ul class="rows tight">${found.map(n => `<li class="row"><a class="row-main" href="${stockHref(n)}"><b class="name${isWatched(n) ? ' mine' : ''}">${esc(n)}</b></a>${starBtn(n)}</li>`).join('')}</ul>`
    : `<p class="hint">‘${esc(raw.trim())}’와 맞는 종목이 없습니다. 이름 일부만 적어 보세요.</p>`;
}

function renderMine(){
  $('#view-mine').innerHTML = `<h1 class="page-title">내 종목</h1>
    <div class="field"><label for="addStock">종목 이름으로 찾아 담기</label><input id="addStock" type="search" placeholder="예: 삼성전자, 엔비디아" autocomplete="off" enterkeyhint="search"></div>
    <div id="suggest"></div>
    <section class="block"><h2>담은 종목</h2><div id="mineList"></div></section>
    <section class="block"><h2>요즘 많이 나온 종목</h2><p class="hint">최근 한 달 동안 리포트와 채팅방에 나온 횟수 순서입니다. 추천 순위가 아닙니다.</p><div id="popular"></div></section>`;
  drawMine();
  $('#addStock').addEventListener('input', drawSuggest);
  if(!QUOTES) return loadQuotes().then(q => { if(q && $('#mineList')) drawMine(); });
}

document.addEventListener('click', e => {
  if(e.target.closest('#morePopular')){ popularShown += 40; $('#popular').innerHTML = popularHtml(); return; }
  const b = e.target.closest('[data-watch]'); if(!b) return;
  e.preventDefault();
  const name = b.dataset.watch;
  if(!toggleWatch(name)) return;
  toast(isWatched(name) ? `${name}을(를) 담았습니다` : `${name}을(를) 뺐습니다`);
  const active = ($('.view.active') || {}).id;
  if(active === 'view-mine'){ drawMine(); drawSuggest(); }
  else if(active === 'view-today'){ redrawMyNews(); if(!QUOTES) loadQuotes().then(q => { if(q) redrawMyNews(); }); }
  else if(active === 'view-stock') b.outerHTML = starBtn(name);
});
