// Offline unit tests of the map style and renderer adapter.
// node tools/test_eco_map.js
const fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const html=fs.readFileSync(path.join(__dirname,"..","index.html"),"utf8");
const app=[...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)][1][1];
run(app,assert);
function run(app,assert){
 const end=app.indexOf("window.EcoVectorMap=EcoVectorMap;window.ecoLayer=ecoLayer;window.ecoMapStyle=makeStyle;");
 assert.ok(end>0,"renderer present");const js=app.slice(0,app.indexOf("})();",end)+5);
 new Function(app);
 class MapImpl{
   constructor(opts){this.opts=opts;this.style=opts.style;this.sources={...opts.style.sources};this.layers=new Map(opts.style.layers.map(l=>[l.id,l]));this.camera={center:opts.center,zoom:opts.zoom,bearing:0,pitch:0};this.dragPan={enable(){},disable(){}};}
   addControl(){} getCenter(){return {lng:this.camera.center[0],lat:this.camera.center[1]};}getZoom(){return this.camera.zoom;}getBearing(){return this.camera.bearing;}
   jumpTo(x){Object.assign(this.camera,x);}flyTo(x){this.jumpTo(x);}
   getLayer(id){return this.layers.get(id);}getSource(id){return this.sources[id];}addLayer(l){this.layers.set(l.id,l);}addSource(id,v){this.sources[id]=v;}removeLayer(id){this.layers.delete(id);}removeSource(id){delete this.sources[id];}
   setPaintProperty(id,k,v){this.layers.get(id).paint[k]=v;}on(){}off(){}getContainer(){return {getBoundingClientRect:()=>({left:5,top:10})};}project(){return{x:10,y:12}}remove(){}
 }
 class Marker{constructor(o){this.o=o;}setLngLat(p){this.p=p;return this;}addTo(m){this.m=m;return this;}remove(){this.removed=true;}}
 const w={}, L={polyline:(p,o)=>({addTo:t=>({p,o,t})})},doc={createElement:()=>({style:{},innerHTML:"",className:""})};
 new Function("window","maplibregl","L","document",js)(w,{Map:MapImpl,Marker,AttributionControl:class{}},L,doc);
 const tests=[];function test(name,fn){fn();tests.push(name);}
 test("style is free vector data, attribution and Japanese font",()=>{const st=w.ecoMapStyle(false);assert.equal(st.version,8);assert.equal(st.sources.base.url,"https://tiles.openfreemap.org/planet");assert.ok(st.sources.base.attribution.includes("OpenStreetMap"));assert.ok(st.layers.find(l=>l.id==="road-names").layout["text-font"].includes("Noto Sans Regular"));});
 test("highway green, local white, true building extrusion",()=>{const a=w.ecoMapStyle(false);assert.equal(a.layers.find(l=>l.id==="highway").paint["line-color"],"#42a66b");assert.equal(a.layers.find(l=>l.id==="minor").paint["line-color"],"#ffffff");assert.equal(a.layers.find(l=>l.id==="buildings").type,"fill-extrusion");});
 test("bridges above base roads",()=>{const ids=w.ecoMapStyle().layers.map(l=>l.id);assert.ok(ids.indexOf("bridge-highway")>ids.indexOf("highway"));});
 const m=new w.EcoVectorMap("lmap",[35,139],16);
 test("camera accepts Leaflet-compatible zoom, pitch and heading",()=>{m.moveCamera({c:[36,140],z:16,h:90},true);assert.equal(m.native.camera.zoom,15);assert.equal(m.native.camera.pitch,55);assert.equal(m.getBearing(),90);assert.equal(m.getCenter().lat,36);m.moveCamera({c:[36,140],z:16,h:90},false);assert.equal(m.native.camera.pitch,0);});
 test("projection accounts for map container offset",()=>assert.equal(JSON.stringify(m.project([36,140])),"[15,22]"));
 test("polyline coordinates convert lat/lon, removed cleanly",()=>{const l=w.ecoLayer("polyline",[[35,139],[36,140]],{color:"#1769e8",weight:8}).addTo(m);const id=[...m.native.layers.keys()].find(x=>x.startsWith("eco-overlay"));assert.equal(JSON.stringify(m.native.sources[id].data.geometry.coordinates),"[[139,35],[140,36]]");assert.equal(m.native.layers.get(id).paint["line-color"],"#1769e8");l.remove();assert.equal(m.native.getSource(id),undefined);});
 test("day/night changes paint without deleting route overlay",()=>{const l=w.ecoLayer("polyline",[[35,139],[36,140]],{color:"#f29900"}).addTo(m);const n=m.native.layers.size;m.setNight(true);assert.equal(m.native.getLayer("background").paint["background-color"],"#17232a");assert.equal(m.native.layers.size,n);l.remove();});
 test("markers move and preserve user icon",()=>{let mk=w.ecoLayer("marker",[35,139],{icon:{options:{html:"<svg/>",iconSize:[34,34]}}}).addTo(m);assert.equal(mk.getElement().innerHTML,"<svg/>");mk.setLatLng([36,140]);mk.setOpacity(.5);assert.equal(mk.getElement().style.opacity,.5);mk.remove();});
 test("existing Leaflet inset is kept",()=>{let l=w.ecoLayer("polyline",[[1,2],[2,3]],{}).addTo({eco:false});assert.equal(l.p.length,2);});
 test("free renderer uses fallback and no paid map keys",()=>{assert.ok(app.includes("if(LEGACY_MAP&&GMAPS_KEY)loadGmaps()")||app.includes("if(LEGACY_MAP&&GMAPS_KEY){"));assert.ok(app.includes("vectorState=\"fail\""));assert.ok(app.includes("refreshLocalTraffic"));});
 console.log(tests.length+" eco map tests passed: "+tests.join("; "));return tests;
}
