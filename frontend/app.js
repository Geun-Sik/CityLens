"use strict";
const $=id=>document.getElementById(id), n=v=>Number(v), fmt=(v,d=0)=>v==null?"자료 없음":n(v).toLocaleString("ko-KR",{maximumFractionDigits:d}), dateK=v=>new Date(v).toLocaleString("ko-KR",{timeZone:"Asia/Seoul",month:"numeric",day:"numeric",hour:"2-digit",minute:"2-digit"});
const defs={
 population_density:{name:"인구밀도",unit:"명/㎢",digits:0},population:{name:"인구",unit:"명",digits:0},
 stores_per_1000:{name:"인구 1천 명당 상가",unit:"개",digits:1},amenities_per_1000:{name:"인구 1천 명당 생활 관련 상가",unit:"개",digits:1},
 stores:{name:"상가 수",unit:"개",digits:0},price_m2:{name:"아파트 중위 ㎡당 가격",unit:"만원/㎡",digits:0},
 trades_per_1000:{name:"인구 1천 명당 거래",unit:"건",digits:2},trades:{name:"아파트 거래 수",unit:"건",digits:0},
 road_km_per_100km2:{name:"100㎢당 고속도로 링크 길이",unit:"km",digits:1},avg_speed:{name:"고속도로 관측 평균속도",unit:"km/h",digits:1}
};
const format=(v,key)=>v==null?"자료 없음":fmt(v,defs[key]?.digits??0)+(defs[key]?.unit?" "+defs[key].unit:"");
let meta,city=[],hex=[],map,mode="city",three=true,ready=false,leaf=null,leafGroup=null,selected=null;
const coll=features=>({type:"FeatureCollection",features}), make=(tag,cls,txt)=>{const el=document.createElement(tag);if(cls)el.className=cls;if(txt!=null)el.textContent=txt;return el};
const sourceUrl={population:"https://jumin.mois.go.kr/statMonth.do",market:"https://www.data.go.kr/data/15083033/fileData.do",estate:"https://www.data.go.kr/data/15126469/openapi.do",traffic:"https://www.its.go.kr/opendata/opendataList?service=newTraffic"};
function setText(id,v){const e=$(id);if(e)e.textContent=v}
async function fetchJson(path){const r=await fetch(path,{cache:"no-store"});if(!r.ok)throw Error("API "+r.status);return r.json()}
function setupOptions(){
 for(const id of ["colorMetric","heightMetric"]){for(const [key,d] of Object.entries(defs)){$(id).append(new Option(d.name,key))}}
 $("colorMetric").value="amenities_per_1000";$("heightMetric").value="population_density";
 for(const p of [...new Set(city.map(f=>f.properties.province))].sort())$("province").append(new Option(p,p));
 const ordered=city.slice().sort((a,b)=>a.properties.name.localeCompare(b.properties.name,"ko"));
 for(const id of ["compareA","compareB"]){for(const f of ordered)$(id).append(new Option(f.properties.name,f.properties.code))}
 $("compareA").value=city.find(f=>f.properties.name.includes("부천시 원미구"))?.properties.code||ordered[0].properties.code;
 $("compareB").value=city.find(f=>f.properties.name==="서울특별시 강남구")?.properties.code||ordered[1].properties.code;
}
function reportMeta(){
 const m=meta.metadata;
 setText("areas",fmt(m.analysis_regions));setText("areaNote",fmt(m.source_districts)+"개 원천 지역 → 공통 권역");
 setText("pop",fmt(m.population.total));setText("popDate",m.population.month+" · 주민등록");
 setText("stores",fmt(m.market.stores));setText("storeDate",m.market.snapshot+" · 상가 CSV");
 setText("trades",fmt(m.estate.active));setText("estateDate",m.estate.month.slice(0,4)+"-"+m.estate.month.slice(4)+" · 해제 제외");
 setText("links",fmt(m.traffic.observed_links));setText("trafficDate",dateK(m.traffic.observed_at)+" · 고속도로");
 setText("state","● "+dateK(meta.published_at)+" 검증 완료");
 const container=$("sources");container.replaceChildren();
 const entries=[
  ["인구 · 행정안전부","2026-06 주민등록 · SGIS 2025 경계",sourceUrl.population],
  ["상가 · 소상공인시장진흥공단",m.market.snapshot+" · "+fmt(m.market.stores)+"개",sourceUrl.market],
  ["실거래 · 국토교통부",m.estate.month+" · "+fmt(m.estate.active)+"건 / 해제 "+fmt(m.estate.cancelled),sourceUrl.estate],
  ["교통 · 국가교통정보센터",dateK(m.traffic.observed_at)+" · 공간 조인 길이 "+m.traffic.clipped_pct+"% · H3 "+fmt(m.traffic.h3_cells)+"셀",sourceUrl.traffic]
 ];
 for(const [title,detail,url] of entries){const card=make("article");const a=make("a",null,title);a.href=url;a.target="_blank";a.rel="noopener";const strong=make("strong");strong.append(a);card.append(strong,make("small",null,detail));container.append(card)}
}
function color(v,max){if(v==null)return "#506174";const t=Math.max(0,Math.min(1,n(v)/max));const stops=[[36,77,114],[48,175,186],[92,233,189],[255,189,118]];const x=t*3,i=Math.min(2,Math.floor(x)),a=x-i;return "#"+stops[i].map((v,j)=>Math.round(v+(stops[i+1][j]-v)*a).toString(16).padStart(2,"0")).join("")}
function speedColor(v){return v==null?"#536478":v<40?"#ef765d":v<80?"#ffc17b":"#58dbbd"}
function maxMetric(key){return Math.max(1,...city.map(f=>f.properties[key]).filter(v=>v!=null).map(n))}
function colorMax(key){const values=city.map(f=>f.properties[key]).filter(v=>v!=null).map(n).sort((a,b)=>a-b);return Math.max(1,values[Math.floor(.95*(values.length-1))]||1)}
function selectedFeatures(){const p=$("province").value;return city.filter(f=>!p||f.properties.province===p)}
function cityData(){
 const cm=$("colorMetric").value,hm=$("heightMetric").value,cmax=colorMax(cm),hmax=maxMetric(hm);
 return coll(selectedFeatures().map(f=>({...f,properties:{...f.properties,_color:color(f.properties[cm],cmax),_height:f.properties[hm]==null?0:Math.max(0,n(f.properties[hm])/hmax)*55000}})));
}
function hexData(){return coll(hex.map(f=>({...f,properties:{...f.properties,_color:speedColor(f.properties.avg_speed)}})))}
function boundsOf(fs){let w=180,s=90,e=-180,no=-90;function visit(x){if(typeof x[0]==="number"){w=Math.min(w,x[0]);e=Math.max(e,x[0]);s=Math.min(s,x[1]);no=Math.max(no,x[1])}else x.forEach(visit)}fs.forEach(f=>visit(f.geometry.coordinates));return [[w,s],[e,no]]}
function drawLegend(){
 const ramp=document.querySelector(".ramp");if(mode==="h3"){setText("legendText","정체 <40 / 40~80 / ≥80 km/h");ramp.style.background="linear-gradient(90deg,#ef765d,#ffc17b,#58dbbd)";setText("legendMax","미관측 회색");setText("mapHint","H3 해상도 7 · 각 방향별 링크의 대표 좌표로 셀 집계 · 길이 가중 속도");}
 else{const cm=$("colorMetric").value,hm=$("heightMetric").value;ramp.style.background="linear-gradient(90deg,#244d72,#30afba,#5ce9bd,#ffbd76)";setText("legendText",defs[cm].name+" · 낮음");setText("legendMax","상위 5% ≥ "+format(colorMax(cm),cm));setText("mapHint",three&&!leaf?"3D 높이: "+defs[hm].name+" · 전국 최대값에 대한 선형 환산 (실제 고도가 아님) · 색상 95백분위 상한":"지역별 색상 비교 · 회색은 미관측 · 전국 95백분위 이상은 동일 색")}
}
function showLayer(id,visible){map.setLayoutProperty(id,"visibility",visible?"visible":"none")}
function refreshMap(){
 drawLegend();drawRank();
 if(leaf){leafGroup.clearLayers();const data=mode==="city"?cityData():hexData();L.geoJSON(data,{style:f=>({color:"#172c3b",weight:1,fillColor:f.properties._color,fillOpacity:.78}),onEachFeature:(f,l)=>{l.on("click",()=>mode==="city"?profileByCode(f.properties.code,true):showHex(f.properties.cell))}}).addTo(leafGroup);return}
 if(!ready)return;
 map.getSource("cities").setData(cityData());map.getSource("hex").setData(hexData());
 showLayer("city-fill",mode==="city"&&!three);showLayer("city-extrusion",mode==="city"&&three);showLayer("city-border",mode==="city"&&!three);showLayer("hex-fill",mode==="h3");
}
function fit(target){
 if(!target.length)return;const b=boundsOf(target);if(leaf){leaf.fitBounds([[b[0][1],b[0][0]],[b[1][1],b[1][0]]],{padding:[20,20],maxZoom:10});return}
 if(ready)map.fitBounds(b,{padding:35,maxZoom:10,duration:650,pitch:mode==="city"&&three?38:0,bearing:mode==="city"&&three?-12:0});
}
function fallback(){
 if(leaf)return;
 try{if(map)map.remove()}catch(e){}
 $("map").replaceChildren();three=false;$("toggle3d").disabled=true;$("toggle3d").textContent="2D 전용";
 leaf=L.map("map",{zoomSnap:.25,preferCanvas:true});L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",{maxZoom:18,attribution:"© OpenStreetMap contributors"}).addTo(leaf);leafGroup=L.layerGroup().addTo(leaf);
 fit(city);refreshMap();
}
function initMap(){
 if(!window.maplibregl){fallback();return}
 try{
 $("map").replaceChildren();
 map=new maplibregl.Map({container:"map",style:{version:8,light:{anchor:"viewport",color:"#ffffff",intensity:.45},sources:{osm:{type:"raster",tiles:["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],tileSize:256,attribution:"© OpenStreetMap contributors",maxzoom:19}},
 layers:[{id:"background",type:"background",paint:{"background-color":"#0b1c2b"}},{id:"osm",type:"raster",source:"osm",paint:{"raster-opacity":.45,"raster-saturation":-.7,"raster-brightness-max":.72}}]},
 center:[127.9,36.1],zoom:6.2,pitch:38,bearing:-12,antialias:true,maxPitch:65,minZoom:4,maxZoom:15});
 map.addControl(new maplibregl.NavigationControl({visualizePitch:true}),"top-right");
 map.on("load",()=>{
  map.addSource("cities",{type:"geojson",data:cityData(),promoteId:"code"});
  map.addSource("hex",{type:"geojson",data:hexData()});
  map.addLayer({id:"city-fill",type:"fill",source:"cities",paint:{"fill-color":["get","_color"],"fill-opacity":.82}});
  map.addLayer({id:"city-border",type:"line",source:"cities",paint:{"line-color":"#152839","line-width":.8}});
  map.addLayer({id:"city-extrusion",type:"fill-extrusion",source:"cities",paint:{"fill-extrusion-color":["get","_color"],"fill-extrusion-opacity":.9,"fill-extrusion-height":["interpolate",["linear"],["zoom"],5,["get","_height"],10,["*",.12,["get","_height"]],15,["*",.025,["get","_height"]]],"fill-extrusion-base":0}});
  map.addLayer({id:"hex-fill",type:"fill",source:"hex",paint:{"fill-color":["get","_color"],"fill-opacity":.75,"fill-outline-color":"#143044"}});
  for(const id of ["city-fill","city-extrusion","hex-fill"]){map.on("click",id,e=>{const p=e.features?.[0]?.properties;if(!p)return;if(id==="hex-fill")showHex(p.cell);else profileByCode(p.code,true)});map.on("mouseenter",id,()=>map.getCanvas().style.cursor="pointer");map.on("mouseleave",id,()=>map.getCanvas().style.cursor="")}
  ready=true;fit(city);refreshMap();
 });map.on("error",e=>{if(!ready&&e?.error?.message?.includes("WebGL"))fallback()});
 new ResizeObserver(()=>{if(map&&!leaf)map.resize()}).observe($("map"));
 }catch(e){fallback()}
}
function profileByCode(code,updateA){
 const f=city.find(f=>f.properties.code===code);if(!f)return;const p=f.properties;selected=code;
 if(updateA){$("compareA").value=code;drawCompare()}
 setText("districtName",p.name);setText("districtMeta",fmt(p.area_km2,1)+"㎢ · H3 기준 중심 "+p.h3_ref);
 const entries=[["인구",format(p.population,"population")],["인구밀도",format(p.population_density,"population_density")],["상가",format(p.stores,"stores")],["천 명당 생활 상가",format(p.amenities_per_1000,"amenities_per_1000")],["중위 ㎡당 가격",format(p.price_m2,"price_m2")],["유효 거래",format(p.trades,"trades")],["고속도로 링크",fmt(p.road_km,1)+" km"],["길이 가중 속도",format(p.avg_speed,"avg_speed")]];
 $("profile").replaceChildren(...entries.map(([title,val])=>{const el=make("div","stat");el.append(make("span",null,title),make("strong",null,val));return el}));
 const perc=$("percentile");perc.replaceChildren();mini(perc,"생활 상가",p.amenity_percentile,100,fmt(p.amenity_percentile,1)+"%");mini(perc,"점포 밀도",p.market_percentile,100,fmt(p.market_percentile,1)+"%");
 const a=$("amenities");a.replaceChildren();for(const [name,k] of [["음식","food"],["소매","retail"],["교육","education"],["보건의료","medical"]])mini(a,name,p[k],Math.max(p.food,p.retail,p.education,p.medical,1),fmt(p[k]));
 setText("detailFoot",p.speed_coverage==null?"이 권역에는 관측 대상 고속도로 링크가 없습니다.":"고속도로 관측 길이 비율 "+fmt(p.speed_coverage*100,1)+"% · 실제 생활권 접근성 아님");
}
function mini(parent,title,v,max,value){const row=make("div","minirow"),track=make("div","track"),bar=make("i");bar.style.width=Math.min(100,100*n(v)/max)+"%";track.append(bar);row.append(make("span",null,title),track,make("span","right",value));parent.append(row)}
function showHex(cell){
 const f=hex.find(f=>f.properties.cell===cell);if(!f)return;const p=f.properties;
 setText("districtName","교통 H3 · "+cell);setText("districtMeta","해상도 7 · 링크 대표 위치 기준");
 $("profile").replaceChildren(...[["고속도로 링크",fmt(p.links)],["측정 링크",fmt(p.measured_links)],["길이 가중 속도",format(p.avg_speed,"avg_speed")],["링크 길이",fmt(p.road_km,1)+" km"]].map(([t,v])=>{const e=make("div","stat");e.append(make("span",null,t),make("strong",null,v));return e}));
 $("percentile").replaceChildren(make("p",null,"H3 셀은 도시권역 순위의 대상이 아닙니다."));$("amenities").replaceChildren();setText("detailFoot","각 링크의 대표점이 속한 셀. 선형 길이를 셀 경계로 잘라서 합산한 값은 아님.");
}
function drawCompare(){
 const a=city.find(f=>f.properties.code===$("compareA").value)?.properties,b=city.find(f=>f.properties.code===$("compareB").value)?.properties;if(!a||!b)return;
 const div=$("comparison");div.replaceChildren();
 for(const key of ["population_density","stores_per_1000","amenities_per_1000","price_m2","trades_per_1000","road_km_per_100km2","avg_speed"]){
  const row=make("div","compRow"),max=Math.max(1,n(a[key]||0),n(b[key]||0));
  function val(p){const el=make("div","compVal",format(p[key],key));const bar=make("i","compareBar");bar.style.width=Math.max(0,100*n(p[key]||0)/max)+"%";el.append(bar);return el}
  row.append(val(a),make("label",null,defs[key].name),val(b));div.append(row);
 }
}
function focus(f){const p=f.properties;if(leaf)leaf.setView([p.lat,p.lon],9);else if(ready)map.flyTo({center:[p.lon,p.lat],zoom:Math.max(8.3,map.getZoom()),duration:600})}
function drawRank(){
 const el=$("rank");el.replaceChildren();
 if(mode==="h3"){setText("rankTitle","H3 저속 관측 셀");const list=hex.filter(f=>f.properties.avg_speed!=null).sort((a,b)=>a.properties.avg_speed-b.properties.avg_speed).slice(0,15);
 list.forEach((f,i)=>{const p=f.properties,b=make("button","rankRow");b.append(make("span",null,(i+1)+". "+p.cell+" · "+fmt(p.measured_links)+"링크"),make("b",null,format(p.avg_speed,"avg_speed")));b.onclick=()=>{showHex(p.cell);fit([f])};el.append(b)});return}
 const key=$("colorMetric").value;setText("rankTitle",defs[key].name+" 순위");
 selectedFeatures().filter(f=>f.properties[key]!=null).sort((a,b)=>n(b.properties[key])-n(a.properties[key])).slice(0,15).forEach((f,i)=>{const p=f.properties,b=make("button","rankRow");b.append(make("span",null,(i+1)+". "+p.name),make("b",null,format(p[key],key)));b.onclick=()=>{profileByCode(p.code,true);focus(f)};el.append(b)});
}
function setMode(m){
 mode=m;$("cityMode").classList.toggle("active",m==="city");$("h3Mode").classList.toggle("active",m==="h3");for(const id of ["colorMetric","heightMetric","province"])$(id).disabled=m==="h3";
 $("toggle3d").disabled=m==="h3"||!!leaf;
 if(!leaf&&ready)map.easeTo({pitch:m==="h3"?0:(three?38:0),bearing:m==="h3"?0:-12,duration:350});
 if(m==="city"&&selected)profileByCode(selected,false);else if(m==="h3"&&hex.length)showHex(hex.find(f=>f.properties.measured_links>0)?.properties.cell||hex[0].properties.cell);
 refreshMap();fit(m==="city"?selectedFeatures():hex);
}
async function start(){
 try{let consistent=false;
 for(let attempt=0;attempt<2&&!consistent;attempt++){
   meta=await fetchJson("api/meta?check="+Date.now());
   const pair=await Promise.all([fetchJson("api/regions?run="+meta.run_id),fetchJson("api/h3?run="+meta.run_id)]);
   city=pair[0].features;hex=pair[1].features;
   consistent=pair[0].run_id===meta.run_id&&pair[1].run_id===meta.run_id&&city.length===meta.metadata.analysis_regions&&hex.length===meta.metadata.traffic.h3_cells;
 }
 if(!consistent)throw Error("Snapshot changed; refresh");
 reportMeta();setupOptions();initMap();profileByCode($("compareA").value,false);drawCompare();drawRank();
 $("colorMetric").onchange=refreshMap;$("heightMetric").onchange=refreshMap;$("province").onchange=()=>{refreshMap();fit(selectedFeatures())};
 $("compareA").onchange=()=>{profileByCode($("compareA").value,false);drawCompare()};$("compareB").onchange=drawCompare;
 $("cityMode").onclick=()=>setMode("city");$("h3Mode").onclick=()=>setMode("h3");
 $("toggle3d").onclick=()=>{if(leaf||mode!=="city"||!ready)return;three=!three;setText("toggle3d",three?"2D":"3D");map.easeTo({pitch:three?38:0,bearing:three?-12:0,duration:400});refreshMap()};
 $("reset").onclick=()=>{if(mode==="city")$("province").value="";refreshMap();fit(mode==="city"?city:hex)};
 }catch(e){setText("state","● 데이터 조회 실패");setText("mapMessage","잠시 후 새로고침해 주세요.")}
}
start();