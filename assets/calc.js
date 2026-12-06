/* 碳費簡易試算（瀏覽器端計算，不上傳任何資料）。公式與參數取自《碳費收費辦法》第3、5、6、9、10條與環境部公告費率。
   compute() 為純函式（可在 Node 測試）；DOM 部分只在瀏覽器執行。 */
(function(root){
  'use strict';
  function round3(x){return Math.round((x+Number.EPSILON)*1000)/1000;}

  /* 嚴格解析數字：空字串、非數字、Infinity、NaN、負數都回傳 null（optional 空白視為 0 由呼叫端處理） */
  function parseNonNeg(v){
    if(typeof v==='number') return (isFinite(v)&&v>=0)?v:null;
    if(typeof v!=='string') return null;
    var t=v.trim();
    if(t==='') return null;
    var n=Number(t);
    return (isFinite(n)&&n>=0)?n:null;
  }

  /* in: {e, leak, rateKey, off, offType}；回傳 {error} 或結果物件 */
  function compute(cfg,inp){
    var E=parseNonNeg(inp.e);
    if(E===null) return {error:'請輸入年排放量（公噸CO2e）：須為有限的數字，且不得為負數。'};
    var offRaw=(inp.off===undefined||inp.off===null||String(inp.off).trim()==='')?0:inp.off;
    var offT=parseNonNeg(offRaw);
    if(offT===null) return {error:'減量額度扣除量須為有限的數字，且不得為負數（不扣除請留空或填 0）。'};
    var leak=String(inp.leak===undefined?'0':inp.leak), rateKey=inp.rateKey||'general', offType=inp.offType||'domestic';
    if(!cfg.rates[rateKey]) return {error:'適用費率選項不正確。'};
    var leakOn=leak!=='0';
    if(leakOn && !(leak in cfg.leak_coefficients)) return {error:'高碳洩漏風險選項不正確。'};
    var K=cfg.threshold_t, coef=1;
    if(leakOn){ K=0; coef=cfg.leak_coefficients[leak]; }
    var rate=cfg.rates[rateKey].twd_per_t;
    var below=(E<cfg.threshold_t);
    var base=Math.max(0,E-K);
    var ce=round3(base*coef);
    var cap=(offType==='foreign')?cfg.offset_cap_foreign:cfg.offset_cap_domestic;
    if(offType==='foreign' && leakOn){ cap=0; }
    var capT=round3(ce*cap);
    /* 扣除量夾在 [0, 上限]，因此減量額度只會讓碳費變小或不變，不會變大 */
    var ded=Math.max(0,Math.min(offT,capT));
    var ce2=round3(ce-ded);
    var fee=Math.floor(ce2*rate+1e-9);
    if(below){ fee=0; ce=0; ce2=0; ded=0; capT=0; }
    if(!(fee>=0)) fee=0;
    return {E:E,K:K,coef:coef,ce:ce,ded:ded,capT:capT,ce2:ce2,rate:rate,rateLabel:cfg.rates[rateKey].label,fee:fee,
            below:below,leakOn:leakOn,rateKey:rateKey,offType:offType,offOver:(!below&&offT>capT)};
  }

  root.CarbonCalc={compute:compute,parseNonNeg:parseNonNeg};
  if(typeof module!=='undefined' && module.exports){ module.exports=root.CarbonCalc; }
  if(typeof document==='undefined' || !document.getElementById('fee-cfg')) return;

  var cfg=JSON.parse(document.getElementById('fee-cfg').textContent);
  var $=function(id){return document.getElementById(id);};
  function fmt(n,d){return Number(n).toLocaleString('zh-TW',{minimumFractionDigits:d||0,maximumFractionDigits:d||0});}
  var RESULT_IDS=['r-fee','r-e','r-k','r-coef','r-ce','r-ded','r-ce2','r-rate','r-notes'];
  function clearResult(){
    $('c-out').hidden=true;
    RESULT_IDS.forEach(function(id){ var el=$(id); if(el) el.textContent=(id==='r-fee')?'—':''; });
  }
  function calc(){
    var msg=$('c-msg'), out=$('c-out');
    var r=compute(cfg,{e:$('c-e').value,leak:$('c-leak').value,rateKey:$('c-rate').value,off:$('c-off').value,offType:$('c-offtype').value});
    if(r.error){ clearResult(); msg.textContent=r.error; return; }
    msg.textContent='';
    $('r-fee').textContent='NT$ '+fmt(r.fee);
    $('r-e').textContent=fmt(r.E,0)+' 公噸';
    $('r-k').textContent=fmt(r.K,0)+' 公噸';
    $('r-coef').textContent=r.coef;
    $('r-ce').textContent=fmt(r.ce,3)+' 公噸';
    $('r-ded').textContent=fmt(r.ded,3)+' 公噸（上限 '+fmt(r.capT,3)+'）';
    $('r-ce2').textContent=fmt(r.ce2,3)+' 公噸';
    $('r-rate').textContent='NT$ '+r.rate+' ／公噸CO2e（'+r.rateLabel+'）';
    var notes=['試算前請先確認是否為徵收對象、行業別與繳費年度（首次納管者申報繳納年度會延後）。'];
    if(r.below) notes.push('年排放量未達 '+fmt(cfg.threshold_t)+' 公噸CO2e，依《碳費收費辦法》第3條不屬徵收對象（另須為電力、燃氣供應業或製造業，且為公告應盤查登錄及查驗之排放源）。');
    if(r.leakOn) notes.push('高碳洩漏風險須提出自主減量計畫並經審查認定；K值為零、排放量調整係數依期別（第6條）。');
    if(r.rateKey!=='general') notes.push('優惠費率須自主減量計畫經核定，且經查核達年度指定目標；未達標之年度改回一般費率（《自主減量計畫管理辦法》第14條）。');
    if(r.offType==='foreign' && r.leakOn) notes.push('國外減量額度限非高碳洩漏風險事業使用（本站試算已視為不可扣除）。');
    if(r.offOver) notes.push('填入的扣除量超過上限，已以上限計算。');
    $('r-notes').textContent=notes.join(' ');
    out.hidden=false;
  }
  ['c-e','c-leak','c-rate','c-off','c-offtype'].forEach(function(id){ $(id).addEventListener('input',calc); $(id).addEventListener('change',calc); });
  $('c-demo').addEventListener('click',function(){ $('c-e').value=60000; $('c-leak').value='0'; $('c-rate').value='general'; $('c-off').value=0; calc(); });
  $('c-form').addEventListener('submit',function(e){e.preventDefault();calc();});
})(typeof window!=='undefined'?window:globalThis);
