/* 碳費簡易試算（瀏覽器端計算，不上傳任何資料）。公式與參數取自《碳費收費辦法》第3、5、6、9、10條與環境部公告費率。 */
(function(){
  'use strict';
  var cfg=JSON.parse(document.getElementById('fee-cfg').textContent);
  var $=function(id){return document.getElementById(id);};
  function fmt(n,d){return Number(n).toLocaleString('zh-TW',{minimumFractionDigits:d||0,maximumFractionDigits:d||0});}
  function round3(x){return Math.round((x+Number.EPSILON)*1000)/1000;}
  function calc(){
    var E=parseFloat($('c-e').value), leak=$('c-leak').value, rateKey=$('c-rate').value;
    var offT=parseFloat($('c-off').value)||0, offType=$('c-offtype').value;
    var out=$('c-out'); var msg=$('c-msg');
    if(!(E>=0)){ out.hidden=true; msg.textContent='請輸入年排放量（公噸CO2e，須為 0 以上的數字）。'; return; }
    msg.textContent='';
    var K=cfg.threshold_t, coef=1, leakOn=leak!=='0';
    if(leakOn){ K=0; coef=cfg.leak_coefficients[leak]; }
    var rate=cfg.rates[rateKey].twd_per_t;
    var below=(E<cfg.threshold_t);
    var base=Math.max(0,E-K);
    var ce=round3(base*coef);
    var cap=(offType==='foreign')?cfg.offset_cap_foreign:cfg.offset_cap_domestic;
    if(offType==='foreign' && leakOn){ cap=0; }
    var ded=Math.min(offT,round3(ce*cap));
    var ce2=round3(ce-ded);
    var fee=Math.floor(ce2*rate+1e-9);
    if(below){ fee=0; ce=0; ce2=0; ded=0; }
    $('r-fee').textContent='NT$ '+fmt(fee);
    $('r-e').textContent=fmt(E,0)+' 公噸';
    $('r-k').textContent=fmt(K,0)+' 公噸';
    $('r-coef').textContent=coef;
    $('r-ce').textContent=fmt(ce,3)+' 公噸';
    $('r-ded').textContent=fmt(ded,3)+' 公噸（上限 '+fmt(round3(ce*cap),3)+'）';
    $('r-ce2').textContent=fmt(ce2,3)+' 公噸';
    $('r-rate').textContent='NT$ '+rate+' ／公噸CO2e（'+cfg.rates[rateKey].label+'）';
    var notes=[];
    if(below) notes.push('年排放量未達 '+fmt(cfg.threshold_t)+' 公噸CO2e，依《碳費收費辦法》第3條不屬徵收對象（另須為電力、燃氣供應業或製造業，且為公告應盤查登錄及查驗之排放源）。');
    if(leakOn) notes.push('高碳洩漏風險須提出自主減量計畫並經審查認定；K值為零、排放量調整係數依期別（第6條）。');
    if(rateKey!=='general') notes.push('優惠費率須自主減量計畫經核定，且經查核達年度指定目標；未達標之年度改回一般費率（《自主減量計畫管理辦法》第14條）。');
    if(offType==='foreign' && leakOn) notes.push('國外減量額度限非高碳洩漏風險事業使用（本站試算已視為不可扣除）。');
    $('r-notes').textContent=notes.join(' ');
    out.hidden=false;
  }
  ['c-e','c-leak','c-rate','c-off','c-offtype'].forEach(function(id){ $(id).addEventListener('input',calc); $(id).addEventListener('change',calc); });
  $('c-demo').addEventListener('click',function(){ $('c-e').value=60000; $('c-leak').value='0'; $('c-rate').value='general'; $('c-off').value=0; calc(); });
  $('c-form').addEventListener('submit',function(e){e.preventDefault();calc();});
})();
