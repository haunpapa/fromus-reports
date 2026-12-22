/* 원문 리포트 — 화면을 떠나지 않고 열어 해당 부분으로 이동한다. 휴대폰 뒤로 가기로 닫힌다 */
const RM = {modal: $('#reportModal'), title: $('#rmTitle'), open: $('#rmOpen'), body: $('#rmBody'), load: $('#rmLoad')};
let rmFocusBack = null;

function highlightInFrame(doc, q){
  if(!doc||!doc.body||!q) return false;
  const norm=s=>(s||'').replace(/\s+/g,'').toLowerCase();
  const STOP=new Set(['ai','ess','etf','tp','per','pbr','roe','it','us','상승','하락','기대','전망','대표','대표님','관련','종목','오늘','이번','시장','코스피','코스닥','지수','발표','예정','분석','공유','뉴스','이슈']);
  const full=norm(q);
  let toks=q.split(/[\s,./·…"'"“”()\[\]\-—:;?!%+~|]+/).map(t=>t.trim())
            .filter(t=>t.length>=2 && !STOP.has(t.toLowerCase()) && !/^\d+$/.test(t));
  toks=[...new Set(toks)].map(norm).filter(Boolean);
  let nodes=[]; try{ const w=doc.createTreeWalker(doc.body,NodeFilter.SHOW_TEXT,null,false);
    let n; while(n=w.nextNode()){ const t=n.parentElement&&n.parentElement.tagName; if(t==='SCRIPT'||t==='STYLE')continue;
      const v=n.nodeValue; if(v&&v.trim().length>1) nodes.push(n);} }catch(e){return false;}
  const total=nodes.length||1;
  let best=null,bestScore=0;
  nodes.forEach((tn,i)=>{
    const t=norm(tn.nodeValue); if(t.length<2)return;
    let score=0;
    if(full.length>=4 && t.includes(full)) score+=80+Math.min(full.length,24);
    let hit=0; for(const tk of toks){ if(t.includes(tk)){ score+=(tk.length>=3?14:6); hit++; } }
    if(hit>=2) score+=20;                            // 여러 키워드 동시 등장 = 강한 신호
    const frac=i/total; if(frac<0.10) score*=0.5;    // 표지·머리말 구간 감점
    const len=tn.nodeValue.trim().length; if(len>=40 && len<=600) score+=4; // 본문 문단 가점
    if(score>bestScore){bestScore=score;best=tn;}
  });
  if(!best || bestScore<14) return false;            // 충분히 분명할 때만 점프(아니면 맨 위에서 열림)
  const el=best.parentElement; if(!el) return false;
  const prevBg=el.style.backgroundColor;
  el.style.transition='background-color .35s'; el.style.backgroundColor='rgba(245,200,80,.55)'; el.style.borderRadius='4px';
  try{el.scrollIntoView({behavior:'smooth',block:'center'});}catch(_){el.scrollIntoView();}
  setTimeout(()=>{ el.style.backgroundColor=prevBg||''; }, 2800);
  return true;
}
function showReport(id, q){
  const r = REPORTS.get(id); if(!r || RM.modal.classList.contains('open')) return;
  rmFocusBack = document.activeElement;
  RM.title.textContent = `${fmtDay(r.sort_date)} ${r.type === 'weekly' ? '위클리' : '데일리'} 리포트`;
  RM.open.href = r.file;
  RM.load.hidden = false;
  const frame = document.createElement('iframe');              // 열 때마다 새로 만든다 — src 를 바꾸면 뒤로 가기 기록이 하나 더 쌓인다
  frame.className = 'rmodal-frame'; frame.title = '원문 리포트'; frame.src = r.file;
  frame.addEventListener('load', () => {
    RM.load.hidden = true;
    try{ if(q) highlightInFrame(frame.contentDocument, q); }catch(e){ /* 다른 출처면 위치 찾기만 건너뛴다 */ }
  });
  RM.body.append(frame);
  RM.modal.classList.add('open'); document.body.classList.add('locked');
  $('#rmClose').focus();
}
function openReport(id, q){
  if(!REPORTS.has(id)) return;
  history.pushState({report: id, q: q || ''}, '');
  showReport(id, q);
}
function hideReport(){
  if(!RM.modal.classList.contains('open')) return;
  RM.modal.classList.remove('open'); document.body.classList.remove('locked');
  $$('iframe', RM.body).forEach(f => f.remove());
  if(rmFocusBack && rmFocusBack.isConnected) rmFocusBack.focus({preventScroll: true});
}
function closeReport(){
  const pushed = history.state && history.state.report;
  hideReport();
  if(pushed) history.back();
}
/* 뒤로 가면 닫히고, 앞으로 가거나 새로고침하면 보던 원문이 다시 열린다 */
function syncReport(){ const s = history.state; if(s && s.report) showReport(s.report, s.q); else hideReport(); }
window.addEventListener('popstate', syncReport);
$$('[data-rclose]').forEach(el => el.addEventListener('click', closeReport));
document.addEventListener('keydown', e => { if(e.key === 'Escape' && RM.modal.classList.contains('open')) closeReport(); });
document.addEventListener('click', e => {
  const a = e.target.closest('[data-report]');
  if(!a || e.metaKey || e.ctrlKey || e.shiftKey || !REPORTS.has(a.dataset.report)) return;    // 새 탭으로 여는 단축키는 그대로
  e.preventDefault();
  openReport(a.dataset.report, a.dataset.q);
});
