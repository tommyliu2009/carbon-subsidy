/* 補助總表：篩選、搜尋、狀態即時換算（截止日已過 → 已截止）。無 JS 時表格仍完整顯示。 */
(function(){
  'use strict';
  var today=new Date(); today.setHours(0,0,0,0);
  function eff(tr){
    var dl=tr.getAttribute('data-deadline'), st=tr.getAttribute('data-status');
    if(dl && /^\d{4}-\d{2}-\d{2}$/.test(dl)){
      var d=new Date(dl+'T23:59:59'); if(d<today) return 'closed';
    }
    return st;
  }
  var LABEL={open:'開放中',rolling:'常態／依公告',full:'額滿為止',closed:'已截止'};
  var CLS={open:'st-open',rolling:'st-rolling',full:'st-rolling',closed:'st-closed'};
  function refreshStatus(){
    document.querySelectorAll('[data-deadline]').forEach(function(tr){
      var e=eff(tr); tr.setAttribute('data-eff',e);
      var b=tr.querySelector('.stbadge'); if(b){ b.textContent=LABEL[e]||e; b.className='badge stbadge '+(CLS[e]||'st-rolling'); }
    });
  }
  function norm(s){return (s||'').toLowerCase();}
  var q=document.getElementById('q'); if(!q){ refreshStatus(); return; }
  var selAud=document.getElementById('f-aud'), selOrg=document.getElementById('f-org'), selSt=document.getElementById('f-st');
  var rows=[].slice.call(document.querySelectorAll('tr[data-deadline]'));
  var tabs=[].slice.call(document.querySelectorAll('.tabs button'));
  var section='main';
  var cnt=document.getElementById('count'), empty=document.getElementById('empty');
  function apply(){
    var kw=norm(q.value).split(/\s+/).filter(Boolean), n=0, otherHit=0;
    rows.forEach(function(tr){
      var ok=true, e=tr.getAttribute('data-eff');
      var text=norm(tr.getAttribute('data-text'));
      kw.forEach(function(k){ if(text.indexOf(k)<0) ok=false; });
      if(selAud.value && (' '+tr.getAttribute('data-aud')+' ').indexOf(' '+selAud.value+' ')<0) ok=false;
      if(selOrg.value && tr.getAttribute('data-org')!==selOrg.value) ok=false;
      if(selSt.value && e!==selSt.value) ok=false;
      var sec=tr.getAttribute('data-sec');
      if(ok && section!=='all' && sec!==section){ if(sec==='other') otherHit++; ok=false; }
      tr.hidden=!ok; if(ok) n++;
    });
    cnt.textContent='符合條件：'+n+' 項'+(section==='main'&&otherHit?'（另有 '+otherHit+' 項在「其他減碳相關補助」分區）':'');
    empty.hidden=n>0;
    try{ var u=new URL(location.href); if(q.value) u.searchParams.set('q',q.value); else u.searchParams.delete('q'); history.replaceState(null,'',u); }catch(e){}
  }
  tabs.forEach(function(b){ b.addEventListener('click',function(){
    section=b.getAttribute('data-sec'); tabs.forEach(function(x){x.setAttribute('aria-pressed',x===b?'true':'false');}); apply(); }); });
  [q,selAud,selOrg,selSt].forEach(function(el){ el.addEventListener('input',apply); el.addEventListener('change',apply); });
  document.getElementById('reset').addEventListener('click',function(){ q.value='';selAud.value='';selOrg.value='';selSt.value=''; apply(); });
  try{ var p=new URL(location.href).searchParams.get('q'); if(p) q.value=p; }catch(e){}
  refreshStatus(); apply();
})();
