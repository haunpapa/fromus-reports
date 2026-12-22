/* 일정 — 다가오는 것만. 지난 일정은 볼 때마다 오늘 날짜로 걸러 낸다 */
const lastDay = e => e.end || e.date;
const upcomingEvents = () => ((D.agenda && D.agenda.events) || []).filter(e => daysUntil(lastDay(e)) >= 0);
const upcomingMonths = () => ((D.agenda && D.agenda.months) || []).filter(m => m.month >= todayKst().slice(0, 7));

/* 여러 날 이어지는 일정은 시작일이 지나도 끝날 때까지 '진행 중' */
const eventDday = e => { const n = daysUntil(e.date); return `<span class="dday${n <= 1 ? ' soon' : ''}">${n < 0 ? '진행 중' : ddayLabel(e.date)}</span>`; };

function eventHtml(e){
  const span = e.end && e.end !== e.date ? `${fmtDate(e.date)}부터 ${fmtDate(e.end)}까지` : `${fmtDay(e.date)} ${weekdayOf(e.date)}요일${e.until ? '까지' : ''}`;
  return `<li class="event">${eventDday(e)}<div>
    <h2>${span}</h2><ul class="plain">${e.items.map(i => `<li>${esc(i)}</li>`).join('')}</ul>
    ${e.desc ? `<p>${esc(e.desc)}</p>` : ''}<p class="entry-by">${sourceBtn(e.id, e.items[0], `${fmtDate((REPORTS.get(e.id) || {}).sort_date)} 리포트에서`)}</p></div></li>`;
}
function renderAgenda(){
  const events = upcomingEvents(), months = upcomingMonths(), asof = D.agenda && D.agenda.asof;
  $('#view-agenda').innerHTML = `<h1 class="page-title">일정</h1>
    <p class="hint">최근 한 달 리포트에 적힌 일정을 모았습니다. ${asof ? `${fmtDate(asof)} 리포트까지 반영했습니다. ` : ''}미국 일정은 현지 날짜입니다.</p>
    ${events.length ? `<ol class="events">${events.map(eventHtml).join('')}</ol>` : '<div class="empty"><p>다가오는 일정이 없습니다. 다음 리포트가 올라오면 채워집니다.</p></div>'}
    ${months.length ? `<section class="block"><h2>날짜가 아직 정해지지 않은 일정</h2>${months.map(m => `<h3>${m.month.slice(0, 4)}년 ${+m.month.slice(5)}월</h3><ul class="plain">${m.items.map(i => `<li>${esc(i)}</li>`).join('')}</ul>`).join('')}</section>` : ''}`;
}
