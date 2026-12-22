/* 투자자별 순매수 막대 — 산 날은 위(빨강), 판 날은 아래(파랑) */
const INVESTORS = ['외국인', '기관', '개인'];
let flowWho = '외국인';

/* 최근일부터 같은 방향으로 이어진 날 수. 표가 빈 날에서 멈춘다 (hublib/board.py flow_streak 와 같은 규칙) */
function streakOf(days, who){
  const run = [];
  for(const d of [...days].reverse()){
    const v = d.KOSPI[who];
    if(!v || (run.length && (v > 0) !== (run[0].v > 0))) break;
    run.push({d: d.d, v});
  }
  return run.length ? {days: run.length, sum: run.reduce((a, x) => a + x.v, 0), since: run[run.length - 1].d} : null;
}
function flowTitle(who, s){
  if(!s) return `${who} 순매수 기록이 없습니다`;
  const side = s.sum > 0 ? '순매수' : '순매도';
  return s.days === 1 ? `${who} ${side}` : `${who} ${s.days}일째 ${side}`;
}
/* 0선 위치와 눈금 — 산 쪽과 판 쪽의 크기에 맞춰 위아래 자리를 나눈다 */
function flowScale(vals){
  const pos = Math.max(0, ...vals), neg = Math.max(0, ...vals.map(v => -v));
  const zero = pos + neg ? Math.min(85, Math.max(15, pos / (pos + neg) * 100)) : 50;
  return {zero, per: Math.max(pos / zero, neg / (100 - zero), 1)};
}
function barHtml(d, v, {zero, per}){
  if(v == null) return `<span class="bar none" data-tip="${fmtDate(d)} 수급표 없음"></span>`;
  const side = v > 0 ? `bottom:${(100 - zero).toFixed(1)}%` : `top:${zero.toFixed(1)}%`;
  return `<span class="bar" data-tip="${fmtDate(d)} ${fmtEok(v)}"><i class="${v > 0 ? 'buy' : 'sell'}" style="${side};height:${Math.max(1, Math.abs(v) / per).toFixed(1)}%"></i></span>`;
}
const eokCell = v => v == null ? '<td>없음</td>' : `<td class="${upDown(v)}">${v > 0 ? '+' : v < 0 ? MINUS : ''}${Math.abs(v).toLocaleString('ko-KR')}</td>`;
function flowTable(f){
  return `<details class="flow-table"><summary>숫자로 보기</summary><table>
    <thead><tr><th scope="col">날짜</th>${INVESTORS.map(w => `<th scope="col">${w}</th>`).join('')}</tr></thead>
    <tbody>${[...f.days].reverse().map(d => `<tr><th scope="row">${shortDate(d.d)}</th>${INVESTORS.map(w => eokCell(d.KOSPI[w])).join('')}</tr>`).join('')}</tbody>
  </table><p class="hint">코스피, 억원. 출처 ${esc(f.source)}</p></details>`;
}
function flowBody(){
  const f = D.flow, days = f.days, asof = days.filter(d => d.d <= f.asof);
  const s = flowWho === '외국인' ? f.streak : streakOf(asof, flowWho);       // 외국인은 20일 창보다 길 수 있어 빌드가 센 값을 쓴다
  const scale = flowScale(days.map(d => d.KOSPI[flowWho]).filter(v => v != null));
  return `<p class="flow-title">${esc(flowTitle(flowWho, s))}</p>
    <p class="hint">${s ? `코스피 ${s.days > 1 ? `${fmtDate(s.since)}부터 ${fmtDate(f.asof)}까지 합계` : fmtDate(f.asof)} ${fmtEok(s.sum)}` : ''}</p>
    <div class="flow" role="img" aria-label="코스피 ${esc(flowWho)} 최근 ${days.length}거래일 순매수 막대. ${esc(flowTitle(flowWho, s))}">
      <div class="flow-plot">${days.map(d => barHtml(d.d, d.KOSPI[flowWho], scale)).join('')}<span class="zero" style="top:${scale.zero.toFixed(1)}%"></span></div>
      <div class="flow-x"><span>${shortDate(days[0].d)}</span><span class="flow-tip" id="flowTip"></span><span>${shortDate(days[days.length - 1].d)}</span></div>
    </div>${flowTable(f)}`;
}
function flowHtml(){
  if(!D.flow || !D.flow.days.length) return '';
  return `<section class="block" id="flow"><h2>누가 사고 팔았나</h2>
    <div class="seg" role="group" aria-label="투자자">${INVESTORS.map(w => `<button type="button" data-who="${w}" aria-pressed="${w === flowWho}">${w}</button>`).join('')}</div>
    <div id="flowBody">${flowBody()}</div></section>`;
}
function bindFlow(host){
  const box = $('#flow', host); if(!box) return;
  const tip = e => { const b = e.target.closest('.bar'); const t = $('#flowTip'); if(t) t.textContent = b ? b.dataset.tip : ''; };
  box.addEventListener('pointerover', tip); box.addEventListener('pointerdown', tip); box.addEventListener('pointerleave', tip);
  box.addEventListener('click', e => { const b = e.target.closest('[data-who]'); if(!b) return;
    flowWho = b.dataset.who;
    $$('[data-who]', box).forEach(x => x.setAttribute('aria-pressed', x === b));
    $('#flowBody').innerHTML = flowBody(); });
}
