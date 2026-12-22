/* 선 그래프 — 종목 주가와 지수가 함께 쓴다. 선은 늘 먹색이다(빨강·파랑은 오르고 내린 숫자에만).
   손가락·마우스·화살표 키로 날짜를 고르면 위 줄에 그날의 값이 나온다. 마우스는 누르기 전까지 따라다니고, 누르면 그날에 머문다. 아래 막대(marks)는 그날 나온 기록 수.
   spec = {id, label, d: [날짜], v: [값], fmt: 값 → 글자, marks: [{n, day}|null] 또는 null, showLast: 마지막 값을 함께 적을지} */
const CHART_RANGES = [['m3', '3개월', 63], ['all', '전체', Infinity]];
const CHART_PAGE = 10;                                             // PageUp·PageDown 한 번에 옮기는 날 수
const RANGE_OF = {};                                               // 그래프별로 고른 기간 — 다시 그려도 그대로
const rangeOf = id => RANGE_OF[id] || 'm3';
const pctBetween = (from, to) => (to / from - 1) * 100;
const pctHtml = p => `<span class="${upDown(+p.toFixed(2))}">${fmtPct(p)}</span>`;

function chartWindow(spec){
  const size = CHART_RANGES.find(r => r[0] === rangeOf(spec.id))[2], from = Math.max(0, spec.d.length - size);
  const v = spec.v.slice(from);
  return {from, n: v.length, d: spec.d.slice(from), v, marks: spec.marks && spec.marks.slice(from), hi: Math.max(...v), lo: Math.min(...v)};
}
const chartX = (w, i) => w.n > 1 ? i / (w.n - 1) * 100 : 50;
const chartY = (w, i) => w.hi === w.lo ? 50 : (w.hi - w.v[i]) / (w.hi - w.lo) * 100;
/* 달이 바뀌는 자리에 'N월'. 앞 글자와 겹치거나 오른쪽 끝에 걸리면 뺀다 */
function monthTicks(w){
  return w.d.reduce((out, d, i) => {
    const x = chartX(w, i), last = out[out.length - 1];
    return i && d.slice(0, 7) !== w.d[i - 1].slice(0, 7) && x < 95 && (!last || x - last.x > 7) ? [...out, {x, text: `${+d.slice(5, 7)}월`}] : out;
  }, []);
}
function markBars(w){
  const top = Math.max(1, ...w.marks.map(m => m ? m.n : 0)), step = 100 / Math.max(1, w.n - 1), width = Math.min(step * .7, 1.6);
  return w.marks.map((m, i) => { if(!m) return '';
    const h = Math.max(12, m.n / top * 100), x = Math.min(100 - width, Math.max(0, chartX(w, i) - width / 2));
    return `<rect x="${x.toFixed(2)}" y="${(100 - h).toFixed(1)}" width="${width.toFixed(2)}" height="${h.toFixed(1)}"/>`; }).join('');
}
function areaHtml(spec, w){
  const path = w.v.map((_, i) => `${i ? 'L' : 'M'}${chartX(w, i).toFixed(2)} ${chartY(w, i).toFixed(2)}`).join('');
  return `<div class="chart-area" role="slider" tabindex="0" aria-label="${esc(spec.label)}, 날짜 고르기" aria-valuemin="0" aria-valuemax="${w.n - 1}" aria-valuenow="${w.n - 1}" aria-valuetext="${esc(pointText(spec, w, w.n - 1))}">
      <div class="chart-plot"><span class="chart-hi">${esc(spec.fmt(w.hi))}</span><span class="chart-lo">${esc(spec.fmt(w.lo))}</span>
        <div class="chart-in"><svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><path d="${path}"/></svg>
          <i class="chart-dot" style="left:${chartX(w, w.n - 1)}%;top:${chartY(w, w.n - 1).toFixed(2)}%"></i></div></div>
      ${w.marks ? `<svg class="chart-marks" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">${markBars(w)}</svg>` : ''}
      <i class="chart-cross" hidden></i>
    </div>
    <div class="chart-x" aria-hidden="true">${monthTicks(w).map(t => `<span style="left:${t.x.toFixed(1)}%">${t.text}</span>`).join('')}</div>`;
}
const pointText = (spec, w, i) => `${fmtDay(w.d[i])} ${spec.fmt(w.v[i])}${w.marks && w.marks[i] ? `, 기록 ${w.marks[i].n}개` : ''}`;
function restHtml(spec, w){
  return `${spec.showLast ? `<b>${esc(spec.fmt(w.v[w.n - 1]))}</b> ` : ''}${fmtDate(w.d[0])}부터 ${fmtDate(w.d[w.n - 1])}까지 ${pctHtml(pctBetween(w.v[0], w.v[w.n - 1]))}`;
}
function pointHtml(spec, w, i){
  const prev = spec.v[w.from + i - 1], m = w.marks && w.marks[i];
  return `<b>${esc(spec.fmt(w.v[i]))}</b> ${fmtDate(w.d[i])}${prev ? ` ${pctHtml(pctBetween(prev, w.v[i]))}` : ''}${m ? `<button type="button" class="linkbtn" data-goto-day="${esc(m.day)}">이날 기록 ${m.n}개 보기</button>` : ''}`;
}
/* 숫자로 보기 — 달마다 마지막 값 */
function monthTable(spec){
  const ends = spec.d.reduce((out, d, i) => { const m = d.slice(0, 7), last = out[out.length - 1], n = spec.marks && spec.marks[i] ? spec.marks[i].n : 0;
    return last && last.m === m ? [...out.slice(0, -1), {m, v: spec.v[i], n: last.n + n}] : [...out, {m, v: spec.v[i], n}]; }, []);
  const rows = ends.map((e, i) => `<tr><th scope="row">${monthName(e.m)}</th><td>${esc(spec.fmt(e.v))}</td><td>${i ? pctHtml(pctBetween(ends[i - 1].v, e.v)) : ''}</td>${spec.marks ? `<td>${e.n}개</td>` : ''}</tr>`);
  return `<details class="flow-table"><summary>달마다 숫자로 보기</summary><table><thead><tr><th scope="col">달</th><th scope="col">마지막 값</th><th scope="col">전달보다</th>${spec.marks ? '<th scope="col">기록</th>' : ''}</tr></thead><tbody>${rows.reverse().join('')}</tbody></table></details>`;
}
function chartHtml(spec){
  const w = chartWindow(spec), ranged = spec.d.length > CHART_RANGES[0][2];
  return `<div class="chart" id="${spec.id}"><div class="chart-top"><p class="chart-read" id="${spec.id}Read">${restHtml(spec, w)}</p>
      ${ranged ? `<div class="chart-range" role="group" aria-label="기간">${CHART_RANGES.map(([k, label]) => `<button type="button" data-range="${k}" aria-pressed="${k === rangeOf(spec.id)}">${label}</button>`).join('')}</div>` : ''}</div>
    <div class="chart-body">${areaHtml(spec, w)}</div>${monthTable(spec)}</div>`;
}
function pickPoint(box, spec, w, i){
  const area = $('.chart-area', box), cross = $('.chart-cross', box), dot = $('.chart-dot', box);
  area.setAttribute('aria-valuenow', i); area.setAttribute('aria-valuetext', pointText(spec, w, i));
  cross.hidden = false; cross.style.left = dot.style.left = chartX(w, i) + '%'; dot.style.top = chartY(w, i) + '%';
  $('.chart-read', box).innerHTML = pointHtml(spec, w, i);
}
const CHART_KEYS = {ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1, PageDown: -CHART_PAGE, PageUp: CHART_PAGE, Home: -Infinity, End: Infinity};
function bindChart(spec){
  const box = $('#' + spec.id); if(!box) return;
  let w = chartWindow(spec), at = w.n - 1, held = false;           // held: 고른 날에 머문다 — 단추로 가는 길에 다른 날로 바뀌지 않게
  const pick = i => { at = Math.max(0, Math.min(w.n - 1, i)); pickPoint(box, spec, w, at); };
  const point = e => { const area = e.target.closest('.chart-area'); if(!area || (e.type === 'pointermove' && !e.buttons && (held || e.pointerType !== 'mouse'))) return;
    held = held || e.type === 'pointerdown';
    const r = area.getBoundingClientRect(); pick(Math.round((e.clientX - r.left) / r.width * (w.n - 1))); };
  box.addEventListener('pointermove', point); box.addEventListener('pointerdown', point);
  box.addEventListener('keydown', e => { if(!e.target.closest('.chart-area') || !own(CHART_KEYS, e.key) || e.altKey || e.ctrlKey || e.metaKey) return;
    e.preventDefault(); held = true; pick(at + CHART_KEYS[e.key]); });
  box.addEventListener('click', e => { const b = e.target.closest('[data-range]'); if(!b) return;
    RANGE_OF[spec.id] = b.dataset.range; w = chartWindow(spec); at = w.n - 1; held = false;
    $$('[data-range]', box).forEach(x => x.setAttribute('aria-pressed', x === b));
    $('.chart-body', box).innerHTML = areaHtml(spec, w); $('.chart-read', box).innerHTML = restHtml(spec, w); });
}
/* 달마다 막대 하나 — 목록의 작은 그림. 값은 옆 글자나 상세 화면에 있다 */
const sparkHtml = (vals, top) => `<span class="spark" aria-hidden="true">${vals.map(v => `<i style="height:${v ? Math.max(6, v / top * 100).toFixed(0) : 0}%"></i>`).join('')}</span>`;
