/* 공통 도구 — DOM·글자 다듬기·날짜·숫자 */
const D = window.DATA || {};
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const safeHref = u => /^https?:\/\//i.test(u || '') ? u : '#';          // javascript: 등 차단

/* ── 날짜 — 모두 'YYYY-MM-DD' 문자열, 오늘은 한국 시간 ── */
const DAY_MS = 864e5;
const WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토'];
const todayKst = () => new Date(Date.now() + 9 * 36e5).toISOString().slice(0, 10);
const dayNum = d => Math.round(Date.parse(d + 'T00:00:00Z') / DAY_MS);
const daysUntil = d => dayNum(d) - dayNum(todayKst());
const weekdayOf = d => WEEKDAYS[new Date(d + 'T00:00:00Z').getUTCDay()];
const fmtDate = d => /^\d{4}-\d{2}-\d{2}/.test(d || '') ? `${+d.slice(5, 7)}월 ${+d.slice(8, 10)}일` : '';      // 날짜 꼴이 아니면 빈칸 — 그대로 화면에 넣지 않는다
/* 올해가 아니면 연도를 붙인다 */
const fmtDay = d => !fmtDate(d) || d.slice(0, 4) === todayKst().slice(0, 4) ? fmtDate(d) : `${d.slice(0, 4)}년 ${fmtDate(d)}`;
const monthName = m => m.slice(0, 4) === todayKst().slice(0, 4) ? `${+m.slice(5, 7)}월` : `${m.slice(0, 4)}년 ${+m.slice(5, 7)}월`;
const shortDate = d => `${+d.slice(5, 7)}/${+d.slice(8, 10)}`;
function ddayLabel(d){
  const n = daysUntil(d);
  return n === 0 ? '오늘' : n === 1 ? '내일' : n > 0 ? `D-${n}` : `${-n}일 전`;
}

/* ── 숫자 ── */
const MINUS = '−';
const signed = (x, digits) => (x > 0 ? '+' : x < 0 ? MINUS : '') + Math.abs(x).toFixed(digits);
const fmtPct = p => p == null ? '' : signed(p, 2) + '%';
const upDown = x => x > 0 ? 'up' : x < 0 ? 'down' : 'flat';
/* 억원 → '−12조 5,247억원' */
function fmtEok(v){
  const n = Math.abs(Math.round(v)), jo = Math.floor(n / 1e4), eok = n % 1e4;
  const body = [jo ? jo + '조' : '', eok || !jo ? eok.toLocaleString('ko-KR') + '억' : ''].filter(Boolean).join('\u00a0');      // 숫자 가운데서 줄이 바뀌지 않게
  return (v > 0 ? '+' : v < 0 ? MINUS : '') + body + '원';
}

/* '더 보기'로 늘어난 첫 항목에 초점을 준다 — 누른 단추가 사라지면 키보드 위치가 맨 위로 돌아간다 */
function focusNth(selector, n){ const el = $$(selector)[n]; if(!el) return; if(el.tabIndex < 0) el.tabIndex = -1; el.focus({preventScroll: true}); }

/* 이름이 'constructor' 같은 말이어도 안전하게 꺼낸다 */
const own = (obj, key) => obj && Object.prototype.hasOwnProperty.call(obj, key) ? obj[key] : undefined;

/* 검색·이름 비교용: 소문자, 공백 제거 */
const norm = s => String(s || '').toLowerCase().replace(/\s+/g, '');
