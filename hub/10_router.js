/* 화면 이동 — 주소의 #이 곧 화면이다. 이동할 때마다 기록이 남아 휴대폰 뒤로 가기가 동작한다 */
const VIEWS = {
  today:  {nav: 'today',  title: '오늘',    render: () => renderToday()},
  mine:   {nav: 'mine',   title: '내 종목', render: () => renderMine()},
  stock:  {nav: 'mine',   title: '종목',    render: arg => renderStock(arg)},
  trend:  {nav: 'trend',  title: '흐름',    render: arg => renderTrend(arg)},
  find:   {nav: 'find',   title: '찾기',    render: arg => renderFind(arg)},
  agenda: {nav: 'agenda', title: '일정',    render: () => renderAgenda()},
  review: {nav: 'review', title: '복습',    render: () => renderReview()},
  verify: {nav: '',       title: '검증',    render: () => renderVerifyView()},
};
/* 예전 허브 주소(북마크·feed.json·카톡에 남은 링크) → 새 화면 */
const LEGACY = {
  home: () => 'today', stocks: a => a ? 'stock/' + a : 'mine', sectors: a => a ? 'trend/' + a : 'trend', glossary: a => a ? 'find/' + a : 'find',
  chat: () => 'find', strategy: () => 'trend/대표님', analytics: () => 'trend', graph: () => 'mine',
};
function parseHash(){
  let h = location.hash.slice(1);
  try{ h = decodeURIComponent(h); }catch(e){ /* 깨진 주소는 글자 그대로 읽는다 */ }
  const cut = h.indexOf('/'), head = cut < 0 ? h : h.slice(0, cut), arg = cut < 0 ? '' : h.slice(cut + 1);
  if(head === 'trade') return {external: 'trade.html'};
  if(own(LEGACY, head)) return {redirect: LEGACY[head](arg)};
  if(head === 'stock' && !arg) return {redirect: 'mine'};
  if(head === 'stock' && resolveStock(arg) && resolveStock(arg) !== arg) return {redirect: 'stock/' + resolveStock(arg)};   // '하닉' → 'SK하이닉스'
  if(!own(VIEWS, head) || (head === 'verify' && !verifyOn())) return {view: 'today', arg: ''};
  return {view: head, arg};
}

const SCROLL = new Map();                 // 주소별 스크롤 위치 — 뒤로 가면 보던 자리로
let currentHash = '', movedForward = false, routeSeq = 0;
const encodePath = p => p.split('/').map(encodeURIComponent).join('/');
function go(path){ const hash = '#' + encodePath(path); if(hash !== location.hash){ movedForward = true; location.hash = hash; } }

function route(){
  const to = parseHash();
  if(to.external){ location.replace(to.external); return; }
  if(to.redirect){ history.replaceState(null, '', '#' + encodePath(to.redirect)); route(); return; }
  SCROLL.set(currentHash, window.scrollY);
  currentHash = location.hash;
  const v = VIEWS[to.view], turn = ++routeSeq;
  $$('.view').forEach(el => el.classList.toggle('active', el.id === 'view-' + to.view));
  $$('#nav a').forEach(a => { if(a.dataset.nav === v.nav) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
  document.title = `${to.arg && (to.view === 'stock' || to.view === 'trend') ? to.arg : v.title} — 프롬어스 지식허브`;
  const y = movedForward ? 0 : (SCROLL.get(currentHash) || 0);
  movedForward = false;
  let drawn;
  try{ drawn = Promise.resolve(v.render(to.arg)); }catch(e){ drawn = Promise.reject(e); }
  drawn.catch(e => {
    console.error('화면을 그리지 못했습니다:', to.view, e);
    if(turn === routeSeq) $('#view-' + to.view).innerHTML = failHtml('이 화면');
  });
  restoreScroll(y, turn, drawn);
}
/* 보던 자리로. 데이터가 늦게 와 화면이 길어지면 한 번 더 맞추되, 그 사이 다른 화면으로 갔거나 직접 스크롤했으면 건드리지 않는다 */
function restoreScroll(y, turn, drawn){
  window.scrollTo(0, y);
  const landed = window.scrollY;
  if(landed < y) drawn.then(() => { if(turn === routeSeq && window.scrollY === landed) window.scrollTo(0, y); }).catch(() => {});
}
document.addEventListener('click', e => {
  const a = e.target.closest('a[href^="#"]');
  const here = a && a.hash === location.hash;
  if(a && !here && !e.metaKey && !e.ctrlKey && !e.shiftKey) movedForward = true;
  if(here) window.scrollTo({top: 0, behavior: 'smooth'});   // 지금 화면의 메뉴를 다시 누르면 맨 위로
  if(e.target.closest('[data-retry]')) route();
});
window.addEventListener('hashchange', route);
