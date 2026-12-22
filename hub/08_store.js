/* 이 브라우저에만 저장하는 것 — 담은 종목, 체크한 할 일, 퀴즈 기록, 최근 검색어 */
function readStore(key, fallback){
  try{ const v = JSON.parse(localStorage.getItem(key)); return v == null ? fallback : v; }catch(e){ return fallback; }
}
function writeStore(key, value){
  try{ localStorage.setItem(key, JSON.stringify(value)); return true; }catch(e){ return false; }
}

/* 담은 종목 — 예전 허브와 같은 형식('stock:이름')이라 이미 담아 둔 것이 그대로 이어진다 */
const WATCH_KEY = 'fu-watch';
const watchRaw = () => { const v = readStore(WATCH_KEY, []); return Array.isArray(v) ? v.filter(x => typeof x === 'string') : []; };
/* 예전 이름('삼성SDS')으로 담은 것도 지금 이름의 기록으로 잇는다 */
const watchName = key => key.startsWith('stock:') ? resolveStock(key.slice(6)) || key.slice(6) : '';
const watched = () => [...new Set(watchRaw().map(watchName).filter(Boolean))];
const isWatched = name => watched().includes(name);
function toggleWatch(name){
  const cur = watchRaw(), rest = cur.filter(k => watchName(k) !== name);
  const ok = writeStore(WATCH_KEY, rest.length < cur.length ? rest : [...cur, 'stock:' + name]);
  if(!ok) toast('이 브라우저가 저장을 막고 있어 종목을 담지 못했습니다.');
  return ok;
}

/* 체크한 할 일 — 리포트별로, 최근 14개 리포트만 남긴다 */
const DONE_KEY = 'fu-done', DONE_KEEP = 14;
const doneOf = id => { const v = readStore(DONE_KEY, {})[id]; return Array.isArray(v) ? v : []; };
function toggleDone(id, idx){
  const all = readStore(DONE_KEY, {}), cur = doneOf(id);
  const next = {...all, [id]: cur.includes(idx) ? cur.filter(i => i !== idx) : [...cur, idx]};
  const keep = Object.keys(next).sort().slice(-DONE_KEEP);
  writeStore(DONE_KEY, Object.fromEntries(keep.map(k => [k, next[k]])));
}

/* 퀴즈 — {문제 id: 1 맞힘 | 0 틀림} */
const QUIZ_KEY = 'fu-quiz';
const quizLog = () => { const v = readStore(QUIZ_KEY, {}); return v && typeof v === 'object' && !Array.isArray(v) ? v : {}; };
const saveAnswer = (id, right) => writeStore(QUIZ_KEY, {...quizLog(), [id]: right ? 1 : 0});

const RECENT_KEY = 'fu-recent-q', RECENT_MAX = 6;
const recentQueries = () => { const v = readStore(RECENT_KEY, []); return Array.isArray(v) ? v.filter(x => typeof x === 'string') : []; };
const pushRecent = q => writeStore(RECENT_KEY, [q, ...recentQueries().filter(x => x !== q)].slice(0, RECENT_MAX));

/* ── 테마 ── */
const curTheme = () => document.documentElement.getAttribute('data-theme') || 'light';
function setTheme(theme){
  document.documentElement.setAttribute('data-theme', theme);
  try{ localStorage.setItem('fu-theme', theme); }catch(e){ /* 저장이 막혀도 이번 화면에는 적용된다 */ }
  syncThemeBtn();
}
function syncThemeBtn(){
  const dark = curTheme() === 'dark', b = $('#themeBtn');
  if(b) b.textContent = dark ? '밝게' : '어둡게';
  const meta = $('meta[name="theme-color"]'); if(meta) meta.content = dark ? '#191a16' : '#faf9f5';
}

/* 잠깐 뜨는 알림 */
let toastTimer = 0;
function toast(msg){
  const t = $('#toast'); t.textContent = msg; t.classList.add('show');
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove('show'), 2600);
}
