/* 新聞區：關鍵字／主題／月份／媒體篩選。無 JS 時清單仍完整顯示。 */
(function(){
  'use strict';
  var q=document.getElementById('pq'); if(!q) return;
  var selT=document.getElementById('p-topic'), selM=document.getElementById('p-month'), selS=document.getElementById('p-media');
  var lis=[].slice.call(document.querySelectorAll('#p-list li[data-month]'));
  var cnt=document.getElementById('p-count'), empty=document.getElementById('p-empty');
  function apply(){
    var kw=q.value.toLowerCase().split(/\s+/).filter(Boolean), n=0;
    lis.forEach(function(li){
      var ok=true, text=li.getAttribute('data-text')||'';
      kw.forEach(function(k){ if(text.indexOf(k)<0) ok=false; });
      if(selT.value && (' '+li.getAttribute('data-topics')+' ').indexOf(' '+selT.value+' ')<0) ok=false;
      if(selM.value && li.getAttribute('data-month')!==selM.value) ok=false;
      if(selS.value && li.getAttribute('data-media')!==selS.value) ok=false;
      li.hidden=!ok; if(ok) n++;
    });
    cnt.textContent='符合條件：'+n+' 則';
    empty.hidden=n>0;
    try{ var u=new URL(location.href); if(q.value) u.searchParams.set('q',q.value); else u.searchParams.delete('q'); history.replaceState(null,'',u); }catch(e){}
  }
  [q,selT,selM,selS].forEach(function(el){ el.addEventListener('input',apply); el.addEventListener('change',apply); });
  document.getElementById('p-reset').addEventListener('click',function(){ q.value='';selT.value='';selM.value='';selS.value=''; apply(); });
  try{ var p=new URL(location.href).searchParams.get('q'); if(p) q.value=p; }catch(e){}
  apply();
})();
