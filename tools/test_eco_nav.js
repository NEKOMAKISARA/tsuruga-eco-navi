// Offline regression tests for the actual inline navigation implementation.
// Usage: node tools/test_eco_nav.js
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const html = fs.readFileSync(path.join(__dirname,'..','index.html'),'utf8');
const src = [...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)][1][1];
run(src, assert);
function run(src,assert){
  const section=(a,b)=>{const x=src.indexOf(a),y=src.indexOf(b,x+1);assert.ok(x>=0&&y>x,a);return src.slice(x,y)};
  new Function(src);
  const results=[];
  function test(name,code){code();results.push(name);}
  const track=section('function project(lat,lon,','// 高速の札に出す短い呼び名');
  const hw=section('function markHX(){','function onHighway(){');
  const sa=section('function saDirection','function pickSA');
  const time=section('function paceFactor(){','// 一般道の混み具合')+section('function measuredJamEnd','/* ===================== 燃費最適化')+section('function jamDelayAhead','const yen=');
  const arrive=section('let arrived=false,arriveCount=','/* ---- 道路の種類');
  const voice=section('function voiceGuide(nj,d,city){','/* 夜：');
  const scope=new Function('assert','test',`
    let P=[],RCUM=[],TOTAL=0,ATTR=[],TOLLS=[],GUIDE=[],SAKM=[],hist=[],GINFO=null,JAMS=[],offD=0,DEST=null,curPos=null,onRouteF=true,MODE="nav";
    const xy=(lat,lon)=>[lon,lat], distKm=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
    function route(points){P=points.map(p=>xy(...p));RCUM=[0];for(let i=1;i<P.length;i++)RCUM.push(RCUM[i-1]+Math.hypot(P[i][0]-P[i-1][0],P[i][1]-P[i-1][1]));TOTAL=RCUM.at(-1);ATTR=[{a:0,b:TOTAL,hw:true,hx:true}];resetTrack();}
    function posAt(k){k=Math.max(0,Math.min(TOTAL,k));let i=RCUM.findIndex((v,i)=>i>0&&v>=k)-1;if(i<0)i=P.length-2;let t=(k-RCUM[i])/(RCUM[i+1]-RCUM[i]||1);return [P[i][1]+(P[i+1][1]-P[i][1])*t,P[i][0]+(P[i+1][0]-P[i][0])*t];}
    function attrAt(k){return ATTR.find(a=>k>=a.a&&k<a.b)||ATTR.at(-1)||{};}
    function inSaArea(){return true;}
    const driveMin=(a,b)=>Math.max(0,b-a);
    const spoken=new Set(),said=[];function speak(t){said.push(t);}function fmtSay(d){return String(d)}function phraseOf(g){return g.text}
    const syncNav=()=>{},clearRoute=()=>{},setTimeout=()=>{},routeKey=()=>String(TOTAL);
    ${track}\n${hw}\n${sa}\n${time}\n${arrive}\n${voice}
    test("projection window clamps a long segment",()=>{route([[0,0],[0,10]]);const p=project(0,8,0.1,0.3);assert.ok(Math.abs(p.km-0.3)<1e-8);});
    test("opposite-direction parallel road",()=>{route([[0,0],[0,2],[0.01,2],[0.01,0]]);const q=project(0.006,1,null,null,90);assert.ok(q.km<2);});
    test("overpass doesn't jump at crossing",()=>{route([[0,0],[0,2],[1,2],[1,1],[-1,1]]);projectTrack(0,0.9,1000,30,90,8);assert.ok(projectTrack(0,1,2000,30,90,8).km<1.2);});
    test("remote reacquisition waits three fixes",()=>{route([[0,0],[0,10]]);projectTrack(0,1,1000,60,90,8);assert.equal(projectTrack(0,5,2000,60,90,8).matched,false);assert.equal(projectTrack(0,5.02,3000,60,90,8).matched,false);assert.equal(projectTrack(0,5.04,4000,60,90,8).reacquired,true);});
    test("stationary GPS jitter cannot advance route",()=>{route([[0,0],[0,1]]);projectTrack(0,0.4,1000,0,null,8);assert.ok(Math.abs(projectTrack(0,0.42,2000,0,null,8).km-0.4)<1e-9);});
    test("junction remains highway",()=>{ATTR=[{a:0,b:1,hw:true},{a:1,b:5,hw:false,ramp:true},{a:5,b:10,hw:true}];TOLLS=[];GUIDE=[{km:1,sig:{jct:true}}];markHX();assert.equal(ATTR[1].hx,true);});
    test("actual exit past toll is not highway",()=>{ATTR=[{a:0,b:1,hw:true},{a:1,b:1.4,hw:false,ramp:true},{a:1.4,b:3,hw:false},{a:3,b:4,hw:true}];TOLLS=[1.4];GUIDE=[];markHX();assert.equal(ATTR[2].hx,false);assert.equal(ATTR[1].hx,true);});
    test("highway hysteresis suppresses brief false exits",()=>{hwOn=true;resetHighwayPending();highwayEvidence(false,1000);highwayEvidence(false,2000);highwayEvidence(false,3000);assert.equal(hwOn,true);highwayEvidence(true,4000);assert.equal(hwOn,true);for(let t=5000;t<=12000;t+=1000)highwayEvidence(false,t);assert.equal(hwOn,false);});
    test("SA on-route still remains highway",()=>{route([[0,0],[0,1]]);hwOn=true;ATTR=[{a:0,b:1,hw:false,hx:false}];SAKM=[{lat:0,lon:0.5,fc:[0,0,[],[]]}];offD=0;hwUpdate(0,0.5,90,0.5);assert.equal(hwOn,true);assert.equal(hwOut,0);SAKM=[];});
    test("multiple highway direction labels retain all local left SA/PA",()=>{route([[0,0],[0,10]]);const e=(name,lat,lon)=>({lat,lon,tags:{name}});let a=selectSA([e("A SA（下り）",.1,1),e("A SA（上り）",-.1,1),e("B PA（外回り）",.1,4),e("B PA（内回り）",-.1,4),e("C PA（東行き）",.1,7),e("C PA（西行き）",-.1,7),e("道の駅",.1,6)]);assert.equal(a.length,3);assert.ok(a.every(x=>x.lat>0));});
    test("shared SA uses direction-specific parking coordinates",()=>{route([[0,0],[0,4]]);let a=selectSA([{lat:0,lon:2,tags:{name:"共用SA"},row:["共用SA",0,0,200000,[],[["p",10000,0,"下り",[]],["p",-10000,0,"上り",[]]]]}]);assert.equal(a.length,1);assert.ok(a[0].name.includes("下り"));assert.ok(a[0].lat>0);});
    test("GPS jumps are excluded from pace",()=>{hist=[{t:0,km:0,spd:40},{t:1000,km:10,spd:50},{t:60000,km:11,spd:60}];assert.equal(paceFactor(),1);});
    test("ETA excludes measured-jam overlap but includes remaining delay",()=>{TOTAL=20;GINFO={same:true,t:Date.now()};JAMS=[{a:0,b:10,delay:20}];const tr={state:"jam",v:20,city:false};assert.equal(measuredJamEnd(0,20,tr),8);assert.equal(etaMinutes(0,20,tr,1),40);});
    test("ETA to a rest stop excludes jams beyond the stop",()=>{GINFO={same:true,t:Date.now()};JAMS=[{a:12,b:15,delay:10}];assert.equal(etaMinutes(0,10,{state:"none"},1),10);GINFO.same=false;assert.equal(etaMinutes(0,20,{state:"none"},1),20);});
    test("arrival needs destination and progress, not merely nearby",()=>{route([[0,0],[0,1],[1,1],[1,0],[0,0.01]]);DEST={lat:0,lon:.01};curPos=[0,.01];offD=0;arrived=false;arriveCount=0;arriveT=0;checkArrive(.01,1000,5,10);assert.equal(arrived,false);checkArrive(TOTAL,2000,5,10);assert.equal(arrived,false);checkArrive(TOTAL,3000,5,10);assert.equal(arrived,true);});
    test("300m and 80m navigation prompts both fire once",()=>{spoken.clear();said.length=0;const j={km:3,text:"右折"};voiceGuide(j,.15,true);voiceGuide(j,.07,true);voiceGuide(j,.05,true);assert.equal(said.length,2);});
  `);
  scope(assert,test); console.log(results.length+" tests passed: "+results.join("; "));return results;
}
