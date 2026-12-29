// Offline unit and mocked integration tests. Run: node tools/test_eco_search.js
const fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const html=fs.readFileSync(path.join(__dirname,"..","index.html"),"utf8");
const app=[...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)][1][1];
async function run(app,assert){
 new Function(app);
 const s=app.indexOf("// 検索は手動送信のみ"),e=app.indexOf("/* Googleの場所検索（Places API",s);
 const n=app.indexOf("function nameParts(q){"),ne=app.indexOf("function mapCenter(){",n);
 assert.ok(s>=0&&e>s&&n>=0&&ne>n);
 const code=app.slice(s,e)+app.slice(n,ne);
 const dist=(a,b)=>Math.hypot((a[0]-b[0])*111,(a[1]-b[1])*90);
 const rows=[["海老名SA（上り）",0,3543000,13939000],["海老名SA（下り）",0,3542900,13939000]];
 let requests=[],selected=[],box={children:[],hidden:false,html:"",set innerHTML(v){this.html=v;this.children=[]},get innerHTML(){return this.html;},appendChild(n){this.children.push(n)},insertAdjacentHTML(_,v){this.html+=v}};
 let delayOld;
 const feature=(name,lat=35.8,lon=139.5)=>({properties:{name,countrycode:"JP"},geometry:{coordinates:[lon,lat]}});
 async function fakeFetch(url,opt){
   requests.push(String(url));
   if(String(url).includes("photon.komoot.io")){
     if(String(url).includes(encodeURIComponent("古い")))await new Promise(r=>delayOld=r);
     return {ok:true,json:async()=>({features:[feature(String(url).includes(encodeURIComponent("古い"))?"古い":String(url).includes(encodeURIComponent("新しい"))?"新しい":"マクドナルド 新所沢店")]})};
   }
   if(String(url).includes("overpass-api.de"))return {ok:true,json:async()=>({elements:[{type:"node",id:1,lat:35.8,lon:139.5,tags:{name:"ファミリーマート",shop:"convenience"}}]})};
   return {ok:true,json:async()=>[]};
 }
 const doc={body:{classList:{remove(){},contains(){return true;}}},createElement:()=>({innerHTML:"",addEventListener(k,fn){this.fn=fn;}})};
 const args={distKm:dist,histGet:()=>[],skiDb:async()=>[{name:"奥只見丸山スキー場",c:[37.13,139.12]}],sapaDb:async()=>rows,icDb:async()=>[{name:"所沢IC",road:"関越自動車道",v:[35.82,139.56]}],saNamed:()=>true,
   fetch:fakeFetch,$:id=>id==="results"?box:{blur(){}},document:doc,curPos:[35.8,139.5],mapCenter:()=>[35.8,139.5],LEGACY_MAP:false,gButton:()=>{throw Error("Google called in native mode");},
   rowHtml:(kind,name,sub)=>name+" "+sub,PARK_RE:/駐車場/,chooseDest:x=>selected.push(x),geoGsi:async()=>({}),DEST:null,MODE:"browse",saveRoute(){},showPreview(){}};
 const api=new Function(...Object.keys(args),"let searchSeq=0;"+code+";return {searchQuery,searchNorm,searchTokens,addressLike,coordQuery,searchCategory,rankPlace,mergeSearch,photonRows,gsiRows,wikiRows,localSearch,searchRelevant,search,localSearchHint};")(...Object.values(args));
 const c=[35.8,139.5],p=(name,addr,lat=35.8,lon=139.5,source="Photon")=>({name,addr,lat,lon,source});
 const tests=[];const t=(n,fn)=>{fn();tests.push(n);};
 t("fullwidth and chain aliases",()=>assert.equal(api.searchQuery(" セブン-イレブン　所沢 "),"セブンイレブン 所沢"));
 t("hiragana/katakana",()=>assert.equal(api.searchNorm("はくば"),api.searchNorm("ハクバ")));
 t("Japanese address numbering",()=>assert.equal(api.searchNorm("所沢市小手指町１丁目２番３号"),api.searchNorm("所沢市小手指町1-2-3")));
 t("SA abbreviation",()=>assert.equal(api.searchNorm("海老名サービスエリア"),api.searchNorm("海老名ＳＡ")));
 t("branch ranking",()=>assert.ok(api.mergeSearch([p("マクドナルド 川越店","川越市",35.86,139.49),p("マクドナルド 新所沢店","所沢市新所沢",35.80,139.45)],"マクドナルド 新所沢",c,null)[0].name.includes("新所沢")));
 t("address result wins",()=>assert.equal(api.mergeSearch([p("埼玉県所沢市小手指町1丁目","",35.81,139.44,"GSI"),p("小手指駅","埼玉県所沢市小手指町",35.81,139.44)],"埼玉県所沢市小手指町1丁目",c,null)[0].source,"GSI"));
 t("opposite SA directions remain distinct",()=>{const a=api.mergeSearch([p("海老名SA（上り）","",35.43,139.39),p("海老名SA（下り）","",35.4305,139.3905)],"海老名SA",c,null);assert.equal(a.length,2);const b=api.mergeSearch(a,"海老名SA 下り",c,null);assert.equal(b.length,1);assert.ok(b[0].name.includes("下り"));});
 t("dedupe recognises same facility, not adjacent shops",()=>assert.equal(api.mergeSearch([p("ローソン 所沢店","",35.81,139.44),p("ローソン所沢店","",35.81001,139.44001,"OSM"),p("ローソン 所沢北店","",35.8101,139.44)],"ローソン",c,null).length,2));
 t("coordinates validated",()=>{assert.equal(api.coordQuery("35.8,139.5").lat,35.8);assert.equal(api.coordQuery("139,35"),null);});
 t("Photon result parse and geography filter",()=>{const a=api.photonRows({features:[feature("東京駅",35.68,139.76),{properties:{name:"foreign",countrycode:"US"},geometry:{coordinates:[139,35]}},{properties:{name:"bad"},geometry:{coordinates:[null,null]}}]});assert.equal(a.length,1);assert.equal(a[0].name,"東京駅");});
 t("nearby category prioritises distance",()=>{const cat=api.searchCategory("近くのコンビニ");assert.equal(cat.tag.join(":"),"shop:convenience");const a=api.mergeSearch([{...p("セブン","",35.801,139.501),category:"コンビニ"},{...p("ローソン","",35.85,139.55),category:"コンビニ"}],"近くのコンビニ",c,cat);assert.equal(a[0].name,"セブン");});
 t("station clutter filtered",()=>{assert.ok(!api.searchRelevant({name:"東京駅;出口"},"東京駅"));assert.ok(api.searchRelevant({name:"東京駅出口"},"東京駅出口"));});
 const ski=await api.localSearch("奥只見丸山",c);assert.ok(ski.some(x=>x.name.includes("奥只見")));tests.push("ordinary ski destination survives");
 const sa=await api.localSearch("海老名SA 下り",c);assert.equal(sa.length,1);assert.ok(sa[0].name.includes("下り"));tests.push("local SA lookup");
 const ic=await api.localSearch("所沢IC",c);assert.ok(ic.some(x=>x.name==="所沢IC"));tests.push("local IC lookup");
 await api.search("マクドナルド 新所沢");assert.ok(box.children.some(x=>x.innerHTML.includes("新所沢")));assert.ok(requests.some(x=>x.includes("photon.komoot.io")));assert.ok(!requests.some(x=>/google|nominatim/i.test(x)));tests.push("actual native search pipeline, no Google");
 const before=requests.length;await api.search("35.8,139.5");assert.equal(requests.length,before);assert.ok(box.children[0].innerHTML.includes("指定座標"));box.children[0].fn();assert.equal(selected[0].lat,35.8);tests.push("coordinate search and selection does not query network");
 await api.search("近くのコンビニ");assert.ok(box.children.some(x=>x.innerHTML.includes("ファミリーマート")));tests.push("nearby category pipeline");
 const old=api.search("古い");await Promise.resolve();const fresh=api.search("新しい");await fresh;assert.ok(typeof delayOld==="function");delayOld();await old;assert.ok(box.children.some(x=>x.innerHTML.includes("新しい")));assert.ok(!box.children.some(x=>x.innerHTML.includes("古い")));tests.push("stale result cannot overwrite newer search");
 const hintBefore=requests.length;api.localSearchHint("奥只見");await new Promise(r=>setTimeout(r,300));assert.ok(box.children.some(x=>x.innerHTML.includes("奥只見")));assert.equal(requests.length,hintBefore);tests.push("typeahead uses local index only");
 console.log(tests.length+" Eco Navi search tests passed: "+tests.join("; "));return tests;
}
run(app,assert).catch(e=>{console.error(e);process.exitCode=1;});
