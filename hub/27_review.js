/* 복습 — 데일리 리포트의 퀴즈. 틀린 문제만 다시 풀 수 있다 */
const RANDOM_N = 10;
let QUIZ = [];
let round = null;                                                // {title, items, at, picked, right}

const shuffled = items => items.map(x => [Math.random(), x]).sort((a, b) => a[0] - b[0]).map(x => x[1]);
function quizSets(){
  const log = quizLog(), latest = QUIZ.length ? QUIZ[0].d : '';
  return {latest: QUIZ.filter(q => q.d === latest), wrong: QUIZ.filter(q => log[q.id] === 0), fresh: QUIZ.filter(q => log[q.id] == null), log};
}
function menuHtml(){
  const {latest, wrong, fresh, log} = quizSets(), solved = QUIZ.filter(q => log[q.id] != null).length, right = QUIZ.filter(q => log[q.id] === 1).length;
  const card = (set, title, note, n) => `<li><button type="button" class="pick" data-round="${set}" ${n ? '' : 'disabled'}><b>${title}</b><span>${note}</span></button></li>`;
  return `<h1 class="page-title">복습</h1>
    <p class="hint">${solved ? `${QUIZ.length}문제 가운데 ${solved}문제를 풀어 ${right}문제를 맞혔습니다.` : `데일리 리포트에 실린 퀴즈 ${QUIZ.length}문제를 모았습니다.`} 기록은 이 휴대폰(브라우저)에만 저장됩니다.</p>
    <ul class="picks">${card('latest', `${latest.length ? fmtDate(latest[0].d) : ''} 리포트 문제`, `${latest.length}문제`, latest.length)}
      ${card('wrong', '틀린 문제 다시 풀기', wrong.length ? `${wrong.length}문제. 맞히면 여기서 빠집니다` : '아직 틀린 문제가 없습니다', wrong.length)}
      ${card('fresh', '안 푼 문제 섞어 풀기', fresh.length ? `남은 ${fresh.length}문제 가운데 ${Math.min(RANDOM_N, fresh.length)}문제` : '모두 풀었습니다', fresh.length)}</ul>`;
}
function startRound(set){
  const s = quizSets();
  const picks = {latest: ['리포트 문제', s.latest], wrong: ['틀린 문제', shuffled(s.wrong)], fresh: ['섞어 풀기', shuffled(s.fresh).slice(0, RANDOM_N)]}[set];
  round = {title: picks[0], items: picks[1], at: 0, picked: null, right: 0};
  drawRound(); window.scrollTo(0, 0);
}
function choiceHtml(c, i, q){
  const done = round.picked != null, cls = !done ? '' : i === q.answer ? ' right' : i === round.picked ? ' wrong' : ' dim';
  const mark = !done ? '' : i === q.answer ? '<em>정답</em>' : i === round.picked ? '<em>고른 답</em>' : '';
  return `<li><button type="button" class="choice${cls}" data-choice="${i}" ${done ? 'disabled' : ''}><span class="no">${i + 1}</span><span>${esc(c)}</span>${mark}</button></li>`;
}
function questionHtml(){
  const q = round.items[round.at], done = round.picked != null, last = round.at === round.items.length - 1;
  return `<p><button type="button" class="back" data-quit>복습 처음으로</button></p>
    <p class="hint">${esc(round.title)} ${round.items.length}문제 가운데 ${round.at + 1}번째</p>
    <h1 class="question">${esc(q.q)}</h1><ol class="choices">${q.choices.map((c, i) => choiceHtml(c, i, q)).join('')}</ol>
    ${done ? `<div class="answer" role="status"><p><b>${round.picked === q.answer ? '맞았습니다' : `틀렸습니다. 정답은 ${q.answer + 1}번입니다`}</b></p><p>${esc(q.exp)}</p>
      <p class="entry-by">${fmtDay(q.d)} 리포트${q.topic ? `, ${esc(q.topic)}` : ''} ${sourceBtn(q.id.replace(/-\d+$/, ''), q.q)}</p></div>
      <button type="button" class="btn btn-main" data-next>${last ? '결과 보기' : '다음 문제'}</button>` : ''}`;
}
function resultHtml(){
  const n = round.items.length, wrong = quizSets().wrong.length;
  return `<h1 class="page-title">${n}문제 가운데 ${round.right}문제를 맞혔습니다</h1>
    <p class="hint">${wrong ? `틀린 문제 ${wrong}개가 남아 있습니다.` : '남은 틀린 문제가 없습니다.'}</p>
    <div class="btns">${wrong ? '<button type="button" class="btn btn-main" data-round="wrong">틀린 문제 다시 풀기</button>' : ''}<button type="button" class="btn" data-quit>복습 처음으로</button></div>`;
}
function drawRound(){
  $('#view-review').innerHTML = !round ? menuHtml() : round.at >= round.items.length ? resultHtml() : questionHtml();
}
function renderReview(){
  if(!QUIZ.length) $('#view-review').innerHTML = '<h1 class="page-title">복습</h1>' + loadingHtml;
  return loadChunk('quiz').then(x => { QUIZ = x || []; drawRound(); })
    .catch(e => { console.error(e); $('#view-review').innerHTML = '<h1 class="page-title">복습</h1>' + failHtml('퀴즈'); });
}
document.addEventListener('click', e => {
  const start = e.target.closest('[data-round]'), pick = e.target.closest('[data-choice]');
  if(start) return startRound(start.dataset.round);
  if(e.target.closest('[data-quit]')){ round = null; drawRound(); window.scrollTo(0, 0); return; }
  if(pick && round && round.picked == null){
    const q = round.items[round.at], right = +pick.dataset.choice === q.answer;
    saveAnswer(q.id, right);
    round = {...round, picked: +pick.dataset.choice, right: round.right + (right ? 1 : 0)};
    drawRound(); const next = $('[data-next]'); if(next) next.focus({preventScroll: true});
    return;
  }
  if(e.target.closest('[data-next]')){ round = {...round, at: round.at + 1, picked: null}; drawRound(); window.scrollTo(0, 0); }
});
