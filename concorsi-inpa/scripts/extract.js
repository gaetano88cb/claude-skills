// Scripts for browser_repl. First call, on its own: let tab = await browser.tabs.create("https://www.inpa.gov.it/");

// PART 1: downloads everything and prints only the ids. REGION = regioneId as a string; null for "all"; "-1" for national notices only.
const REGION = "REPLACE_ME";
let res = await tab.page.evaluate(async (region) => {
  const all = []; let p = 0, tp = 1, te = null;
  while (p < tp) {
    const r = await fetch(`https://portale.inpa.gov.it/concorsi-smart/api/concorso-public-area/search-better?page=${p}&size=50`, {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({text:'',categoriaId:null,regioneId:region,status:['OPEN'],settoreId:null,provinciaCodice:null,dateFrom:null,dateTo:null,livelliAnzianitaIds:null,tipoImpiegoId:null,salaryMin:null,salaryMax:null,enteRiferimentoName:'',searchOnDataPubblicazione:true})
    });
    if (!r.ok) return {error: r.status, page: p};
    const j = await r.json();
    tp = j.totalPages; te = j.totalElements;
    all.push(...j.content); p++;
  }
  if (all.length !== te) return {error: 'incomplete', total: te, downloaded: all.length};
  window.__inpa = all;
  return {pages: tp, total: te, downloaded: all.length, ids: all.map(x => x.id)};
}, REGION);
console.log(JSON.stringify(res));

// Output format: sedi becomes ['Piu sedi'] above 4 places; testo is plain text without lines repeating the title, cut at 1500 characters.
// PART 2 (separate call, same tab): details of the new ids only, in chunks of about 15.
const NEW_IDS = ["ID1", "ID2"];
let det = await tab.page.evaluate((ids) => {
  const P={TITOLI:'Per titoli',ESAMI:'Per esami',COLLOQUIO:'Per colloquio',TITOLI_ESAMI:'Per titoli ed esami',TITOLI_COLLOQUIO:'Per titoli e colloquio',CORSO_CONCORSO:'Corso-concorso'};
  const nm = x => typeof x==='string'?x:(x&&(x.nome||x.denominazione||x.descrizione||x.name))||'';
  const norm = s => (s||'').toLowerCase().replace(/[^a-z0-9à-ù]/g,'');
  const txt = (h,t) => {
    const d=new DOMParser().parseFromString((h||'').replace(/<br\s*\/?>/gi,'\n').replace(/<\/(p|div|li|h\d|tr|ul|ol)>/gi,'\n</$1>'),'text/html');
    const T=norm(t);
    let ps=d.body.textContent.replace(/\u00a0/g,' ').split('\n').map(s=>s.replace(/\s+/g,' ').trim()).filter(Boolean);
    ps=ps.filter(s=>{const n=norm(s); return n && !(T.includes(n) && n.length>=T.length*0.5) && n!==T;});
    const o=ps.join('\n'); return o.length>1500?o.slice(0,1500)+'…':o;
  };
  const want=new Set(ids);
  return window.__inpa.filter(x=>want.has(x.id)).map(x=>{
    const s=(x.sedi||[]).map(nm);
    return {id:x.id,titolo:(x.titolo||'').trim(),codice:x.codice,ente:nm((x.entiRiferimento||[])[0])||nm(x.ente),sedi:s.length>4?['Piu sedi']:s,categorie:(x.categorie||[]).map(nm),procedura:P[x.tipoProcedura]||x.tipoProcedura||'',numPosti:x.numPosti,figura:x.figuraRicercata||'',dataPubblicazione:x.dataPubblicazione,dataScadenza:x.dataScadenza,testo:txt(x.descrizione,x.titolo)};
  });
}, NEW_IDS);
console.log(det.map(d=>JSON.stringify(d)).join('\n'));
