'use strict';
(()=>{
const {$,esc,field,mount,bindSearch,load,loadError}=ItelmenUI;
const entryView=new URLSearchParams(location.search).get('entryView')==='1';
if(entryView)document.body.classList.add('entry-view');
else mount('dictionary');
let rows=[],searchResults=[],results=[],shown=0,searchPending=true;
const downloadResults=$('download-results');
const byId=new Map();
let exampleCounts={};
function examples(row){
 const id=row['id статьи'], n=exampleCounts[id];
 if(!n)return '';
 const url='corpus.html?entry='+encodeURIComponent(id);
 const target=entryView?' target="_blank" rel="noopener"':'';
 return '<details class="example-list" data-src="'+esc(url)+'"><summary>Примеры из корпуса ('+n+')</summary><a href="'+esc(url)+'"'+target+'>Открыть в корпусе</a></details>';
}
document.addEventListener('toggle',event=>{
 const box=event.target;
 if(!box.matches?.('.example-list'))return;
 const row=box.closest('tr');
 const expanded=row?.nextElementSibling?.classList.contains('example-row');
 if(!box.open){if(expanded)row.nextElementSibling.remove();return;}
 if(expanded||box.querySelector('iframe'))return;
 let host=box;
 if(row){const detail=document.createElement('tr');detail.className='example-row';host=detail.insertCell();host.colSpan=row.cells.length;row.after(detail);}
 const frame=document.createElement('iframe');
 frame.src=box.dataset.src+'&embed=1';
 frame.title='Примеры из корпуса';
 frame.style.cssText='width:100%;height:19rem;border:0';
 host.append(frame);
},true);
const groups=[
 ['слово','диалект','фонетический вариант','северный диалектный вариант'],
 ['часть речи','грамматические пометы'],['толкование'],
 ['инфинитив','множественное число','общее число']
];
const labels=['слово','грамматика','значение','формы','см.'];
const lexicalFields=new Set(['фонетический вариант','северный диалектный вариант',...groups[3]]);
function seeAlso(row){
 const items=(row['см. (id или форма)']||'').split(';').map(v=>v.trim()).filter(Boolean);
 if(!items.length)return '';
 return 'См. '+items.map(item=>{
   const target=byId.get(item);
   return target ? '<a lang="itl" href="#'+encodeURIComponent(item)+'">'+esc(target['слово'])+'</a>' : esc(item);
 }).join(', ');
}
function cells(row,showHeadword=true){
 return [...groups.map((keys,i)=>keys.filter(k=>showHeadword||k!=='слово')
   .map(k=>field(rvalue(row,k),k,k==='слово'?'lemma':lexicalFields.has(k)?'lexical-form':'')).join('')
   +(i===0?field(row['слово (латиница)'],'латиница','lexical-form')+examples(row):'')),seeAlso(row)];
}
function rvalue(row,key){return row[key]}
function rowHTML(row){
 return '<tr>'+cells(row).map((v,i)=>'<td data-label="'+labels[i]+'">'+v+'</td>').join('')+'</tr>';
}
const card=entryView?document.querySelector('main'):document.createElement('dialog');
if(entryView)card.innerHTML='<p role="status">Загрузка статьи…</p>';
else{
 card.setAttribute('aria-label','Словарная статья');
 document.body.append(card);
 card.addEventListener('close',()=>{
   if(byId.has(location.hash.slice(1)))history.replaceState(null,'',location.pathname+location.search);
 });
}
function openTarget(){
 const row=byId.get(location.hash.slice(1));
 if(entryView){
   card.innerHTML=row?'<h1>'+esc(row['слово'])+'</h1>'+cells(row,false).join(''):'<p>Статья не найдена.</p>';
   window.scrollTo(0,0);
   return;
 }
 if(!row){if(card.open)card.close();return;}
 card.innerHTML='<button type="button">Закрыть</button><h2>'+esc(row['слово'])+'</h2>'+cells(row).join('');
 card.querySelector('button').onclick=()=>card.close();
 card.style.width='min(96vw, 100rem)';card.style.maxWidth='96vw';if(!card.open)card.showModal();
}
window.addEventListener('hashchange',openTarget);
function append(){
 const batch=results.slice(shown,shown+150);$('rows').insertAdjacentHTML('beforeend',batch.map(id=>rowHTML(rows[id])).join(''));shown+=batch.length;
 $('more').hidden=shown>=results.length;$('shown').textContent=results.length?`Показано ${shown} из ${results.length}. Поиск охватывает весь словарь.`:'';
}
function downloadCsv(){
 const headers=Object.keys(rows[0]);
 const csvCell=value=>'"'+String(value??'').replaceAll('"','""')+'"';
 const csv=[headers,...results.map(id=>headers.map(key=>rows[id][key]))]
   .map(values=>values.map(csvCell).join(',')).join('\r\n');
 const link=document.createElement('a');
 link.href=URL.createObjectURL(new Blob(['\uFEFF',csv,'\r\n'],{type:'text/csv;charset=utf-8'}));
 link.download='Itelmen_dict_results.csv';
 link.click();
 setTimeout(()=>URL.revokeObjectURL(link.href),1000);
}
const dialectOf=row=>(row['диалект']||'').trim();
const partsOfSpeech=row=>(row['часть речи']||'').split(';').map(value=>value.trim()).filter(Boolean);
const dialectFilter=$('dialect-filter'), posFilter=$('pos-filter'), grammarFilter=$('grammar-filter');
const nominalParts=new Set(['существительное','имя собственное','прилагательное','местоимение','числительное']);
const numberFields={plural:'множественное число','general-number':'общее число'};
const formPlaceholders=new Set(['','-','–','—','same']);
const hasForm=(row,key)=>!formPlaceholders.has((row[key]||'').trim().toLowerCase());
function matchesDialect(row,filter){
 if(!filter)return true;
 if(filter==='northern-variant')return Boolean((row['северный диалектный вариант']||'').trim());
 return dialectOf(row)===(filter==='unmarked'?'':filter);
}
function matchesGrammar(row,filter,pos){
 if(!filter)return true;
 if(Object.hasOwn(numberFields,filter)){
   return pos.some(part=>nominalParts.has(part))&&hasForm(row,numberFields[filter]);
 }
 if(!pos.includes('глагол'))return false;
 if(filter==='infinitive')return hasForm(row,'инфинитив');
 // У непереходной пометы есть два опечаточных варианта в исходной таблице.
 const tags=(row['грамматические пометы']||'').toLowerCase().match(/[а-яё]+(?:\s*[12])?/gu)||[];
 const marks=new Set(tags.map(tag=>tag.replace(/\s+/g,'')));
 const has1=marks.has('переходный1'), has2=marks.has('переходный2');
 const transitive=has1||has2||marks.has('переходный');
 const intransitive=['непереходный','неперходный','непреходный'].some(mark=>marks.has(mark));
 if(filter==='transitive1')return has1;
 if(filter==='transitive2')return has2;
 if(filter==='intransitive')return intransitive;
 if(filter==='both-transitivities')return transitive&&intransitive;
 return transitive;
}
function syncGrammarOptions(){
 const pos=posFilter.value;
 $('verb-filters').disabled=Boolean(pos&&pos!=='глагол');
 $('nominal-filters').disabled=Boolean(pos&&!nominalParts.has(pos));
 if(grammarFilter.selectedOptions[0]?.parentElement.disabled)grammarFilter.value='';
}
function applyFilters(){
 syncGrammarOptions();
 const dialect=dialectFilter.value, pos=posFilter.value, grammar=grammarFilter.value;
 results=searchResults.filter(id=>{
   const row=rows[id], parts=partsOfSpeech(row);
   return matchesDialect(row,dialect)&&(!pos||parts.includes(pos))&&matchesGrammar(row,grammar,parts);
 });
 shown=0;$('rows').replaceChildren();
 $('status').textContent=`Найдено ${results.length} из ${rows.length} записей`;
 $('empty').hidden=results.length!==0;
 $('filter-reset').hidden=!(dialect||pos||grammar);
 downloadResults.disabled=searchPending||!results.length;
 append();
}
function clearFilters(){
 dialectFilter.value='';posFilter.value='';grammarFilter.value='';applyFilters();
}
function setupFilters(){
 const values=items=>[...new Set(items.filter(Boolean))].sort((a,b)=>a.localeCompare(b,'ru'));
 const addOptions=(control,items)=>items.forEach(value=>control.add(new Option(value[0].toUpperCase()+value.slice(1),value)));
 addOptions(dialectFilter,values(rows.map(dialectOf)));
 addOptions(posFilter,values(rows.flatMap(partsOfSpeech)));
 for(const control of [dialectFilter,posFilter,grammarFilter])control.addEventListener('change',applyFilters);
 $('filter-reset').addEventListener('click',clearFilters);
 $('reset').addEventListener('click',clearFilters);
 $('dictionary-filters').hidden=false;
}
function render(ids){
 searchPending=false;
 searchResults=ids;
 applyFilters();
}
if(!entryView){
 $('more').onclick=append;
 downloadResults.onclick=downloadCsv;
}
Promise.all([load('data/Itelmen_dict.csv'),load('data/examples.json','json')]).then(([text,counts])=>{
 exampleCounts=counts;
 rows=ItelmenSearch.parseCSV(text);
 if(!rows.length||!('слово' in rows[0]))throw Error('Не найдены ожидаемые столбцы CSV');
 for(const row of rows)byId.set(row['id статьи'],row);
 openTarget();
 if(entryView)return;
 $('data-summary').textContent=`${rows.length} записей`;
 setupFilters();
 bindSearch(rows,'dictionary',render,()=>{
   searchPending=true;
   downloadResults.disabled=true;
 });
}).catch(error=>{
 if(entryView)card.textContent='Не удалось загрузить статью. '+error.message;
 else loadError(error);
});
})();

