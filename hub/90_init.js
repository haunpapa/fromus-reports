/* 시작 */
history.scrollRestoration = 'manual';
syncThemeBtn();
$('#themeBtn').addEventListener('click', () => setTheme(curTheme() === 'dark' ? 'light' : 'dark'));

/* 무엇이 언제 것인지 — 데이터가 멈추면 여기서 바로 보인다 */
(function(){
  const b = D.build || {}, q = D.quotes_asof || {};
  const parts = [D.report ? `리포트 ${fmtDate(D.report.sort_date)}` : '', q.date ? `시세 ${fmtDate(q.date)}${q.intraday ? ' 장중' : ''}` : '', D.chat_to ? `채팅방 ${fmtDate(D.chat_to)}` : ''].filter(Boolean);
  $('#asof').textContent = `담긴 자료: ${parts.join(', ')}까지. ${b.generated || ''}에 새로 만들었습니다.`;
})();

if('serviceWorker' in navigator && /^https?:$/.test(location.protocol)) navigator.serviceWorker.register('./sw.js').catch(() => {});
route();
syncReport();

/* 켜 둔 채 날이 바뀌면 'D-1' 같은 표시를 오늘 기준으로 다시 그린다 */
let shownDay = todayKst();
document.addEventListener('visibilitychange', () => {
  if(document.hidden || shownDay === todayKst()) return;
  shownDay = todayKst();
  if(!$('#q') || document.activeElement !== $('#q')) route();
});
try{ performance.mark('fu:app-ready'); }catch(e){ /* 측정용 — 없어도 된다 */ }
