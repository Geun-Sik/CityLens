"""CityLens four-source ETL. Publish only after reconciliation and dbt tests."""
import collections, datetime as dt, gzip, hashlib, json, os, pathlib, subprocess, sys, uuid
import h3, psycopg2, requests
from psycopg2.extensions import parse_dsn
from psycopg2.extras import execute_values, Json
from app.geography import crosswalk
ROOT=pathlib.Path(__file__).resolve().parents[1]
DATA=ROOT/"data"
MARKET=os.getenv("CITY_MARKET_API","http://host.docker.internal:8095")
TRAFFIC=os.getenv("CITY_TRAFFIC_API","http://host.docker.internal:8096")
CATEGORIES={"food":"I2","retail":"G2","education":"P1","medical":"Q1"}
def source_conn():
    return psycopg2.connect(os.environ["ESTATE_DSN"])
def city_conn():
    return psycopg2.connect(os.environ["ESTATE_DSN"],dbname="citylens")
def raw(run_id,name,obj):
    payload=json.dumps(obj,ensure_ascii=False,separators=(",",":"),default=str).encode()
    sha=hashlib.sha256(payload).hexdigest()
    folder=DATA/"raw"/run_id;folder.mkdir(parents=True,exist_ok=True)
    with gzip.open(folder/(name+"-"+sha+".json.gz"),"wb") as fp:fp.write(payload)
    return sha
def request_json(session,base,path,params=None):
    r=session.get(base+path,params=params,timeout=(10,90));r.raise_for_status();return r.json()
def fetch_market(s,run_id,mapping):
    code_map={r[0]:r[1] for r in mapping}
    result=request_json(s,MARKET,"/api/overview")
    districts=result["districts"];codes={r["code"] for r in districts}
    if codes!=set(code_map) or len(codes)!=len(districts):raise ValueError("Market district coverage changed")
    if sum(x["stores"] for x in districts)!=result["totals"]["stores"]:raise ValueError("Market count mismatch")
    totals=collections.defaultdict(lambda:collections.Counter())
    for d in districts:totals[code_map[d["code"]]]["stores"]+=d["stores"]
    hashes={"all":raw(run_id,"market",result)}
    cats={x["code"]:x["stores"] for x in result["categories"]}
    for name,code in CATEGORIES.items():
        data=request_json(s,MARKET,"/api/overview",{"category":code})
        rows=data["districts"]
        if data["snapshot"]!=result["snapshot"] or len({x["code"] for x in rows})!=len(rows) or not {x["code"] for x in rows}<=codes:
            raise ValueError("Market category snapshot mismatch")
        if sum(x["stores"] for x in rows)!=data["totals"]["stores"] or data["totals"]["stores"]!=cats[code]:raise ValueError("Market category count mismatch")
        for d in rows:totals[code_map[d["code"]]][name]+=d["stores"]
        hashes[name]=raw(run_id,"market-"+name,data)
    return totals,{"snapshot":result["snapshot"],"stores":result["totals"]["stores"],
                   "amenities":sum(cats[code] for code in CATEGORIES.values()),"districts":len(codes),"source_hashes":hashes}
def fetch_estate(run_id,mapping):
    codes,units=zip(*[(r[0],r[1]) for r in mapping])
    current=dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y%m")
    with source_conn() as con, con.cursor() as c:
        con.set_session(isolation_level="REPEATABLE READ",readonly=True)
        c.execute("""select month,count(*),sum(source_count-cancelled_count),sum(cancelled_count),max(observed_at)
          from audit.partition where month<%s group by month having count(*)=%s order by month desc limit 1""",(current,len(codes)))
        row=c.fetchone()
        if not row:raise ValueError("No complete prior-month estate snapshot")
        month,coverage,active,cancelled,observed=row
        c.execute("select code::text from audit.partition where month=%s",(month,))
        if {r[0] for r in c.fetchall()}!=set(codes):raise ValueError("Estate partition coverage changed")
        c.execute("""with m as (select * from unnest(%s::text[],%s::text[]) as q(code,unit))
         select m.unit,count(t.fingerprint) filter(where not t.cancelled),
          count(t.fingerprint) filter(where t.cancelled),
          percentile_cont(0.5) within group(order by t.amount_manwon/t.area_m2) filter(where not t.cancelled)
         from m left join silver.trade t on t.code=m.code and t.month=%s group by m.unit""",(list(codes),list(units),month))
        rows=c.fetchall()
    if sum(r[1] for r in rows)!=active or sum(r[2] for r in rows)!=cancelled:raise ValueError("Estate count mismatch")
    digest=raw(run_id,"estate-aggregate",rows)
    return {r[0]:r[1:] for r in rows},{"month":month,"active":active,"cancelled":cancelled,"observed_at":observed.isoformat(),"districts":coverage,"source_hash":digest}
def fetch_traffic(s,run_id):
    meta=request_json(s,TRAFFIC,"/api/meta")
    frames=[x for x in meta["times"] if x["source"]=="live"]
    if not frames:raise ValueError("No live traffic frame")
    frame=max(frames,key=lambda x:x["observed_at"])
    if dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(frame["observed_at"])>dt.timedelta(hours=3):raise ValueError("Traffic frame too old")
    data=request_json(s,TRAFFIC,"/api/map",{"source":"live","ts":frame["observed_at"],"zoom":12,
       "west":124,"south":32,"east":132,"north":39})
    features=data["features"]; ids=[f["properties"]["link_id"] for f in features]
    matched=sum(f["properties"]["speed"] is not None for f in features)
    if data["truncated"] or len(ids)!=len(set(ids)) or len(ids)!=meta["geometry"]["links"] or matched!=frame["links"]:
        raise ValueError("Traffic source coverage mismatch")
    return features,{"observed_at":frame["observed_at"],"source_links":len(ids),"observed_links":matched,"source_hash":raw(run_id,"traffic",data)}
def stage(run_id,boundaries,mapping,market,estate,features):
    with city_conn() as con,con.cursor() as c:
        c.execute("truncate stage.metrics,stage.region_map,stage.boundary,stage.traffic_h3")
        execute_values(c,"""insert into stage.boundary(code,name,province,population,area_km2,geom)
          select code,name,province,population,ST_Area(g)/1000000,g from (select code,name,province,population,
          ST_Multi(ST_CollectionExtract(ST_UnaryUnion(ST_MakeValid(ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(geo),4326),5179))),3)) as g
          from (values %s) as v(code,name,province,population,geo)) q""",boundaries,page_size=100)
        execute_values(c,"insert into stage.region_map values %s",mapping)
        c.execute("create temp table links(id text primary key,length_m double precision,speed real,g geometry(MultiLineString,5179)) on commit drop")
        road_rows=[(f["properties"]["link_id"],f["properties"]["length_m"],f["properties"]["speed"],json.dumps(f["geometry"])) for f in features]
        execute_values(c,"insert into links values %s",road_rows,template="(%s,%s,%s,ST_Multi(ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s),4326),5179)))",page_size=500)
        c.execute("create index on links using gist(g); analyze links; analyze stage.boundary")
        # Clip actual geometry to common district boundary; directed link lengths, not physical road length.
        c.execute("""with clipped as materialized (
          select b.code,l.speed,ST_Length(ST_Intersection(b.geom,l.g))/1000.0 as km
          from links l join stage.boundary b on ST_Intersects(l.g,b.geom))
          select code,sum(km),coalesce(sum(km) filter(where speed is not null),0),
          sum(speed*km) filter(where speed is not null)/nullif(sum(km) filter(where speed is not null),0)
          from clipped where km>0 group by code""")
        road={r[0]:r[1:] for r in c.fetchall()}
        c.execute("select sum(ST_Length(g))/1000.0 from links");total_geo=c.fetchone()[0]
        clipped=sum(x[0] for x in road.values())
        if not (0.8*total_geo<=clipped<=1.02*total_geo):raise ValueError("Unexpected road spatial coverage")
        # H3 res7 on each whole directed link's representative point; not polygon-clipped hex length.
        c.execute("""select id,length_m,speed,ST_Y(p),ST_X(p) from
          (select id,length_m,speed,ST_Transform(ST_PointOnSurface(g),4326) p from links) q""")
        bins=collections.defaultdict(lambda:[0,0,0.0,0.0,0.0])
        for _,length,speed,lat,lon in c.fetchall():
            cell=h3.latlng_to_cell(lat,lon,7);a=bins[cell];a[0]+=1;a[2]+=length/1000
            if speed is not None:a[1]+=1;a[3]+=length/1000;a[4]+=speed*length/1000
        hrows=[]
        for cell,a in bins.items():
            ring=[[lon,lat] for lat,lon in h3.cell_to_boundary(cell)];ring.append(ring[0])
            hrows.append((cell,Json({"type":"Polygon","coordinates":[ring]}),a[0],a[1],a[2],a[4]/a[3] if a[3] else None))
        if sum(r[2] for r in hrows)!=len(features):raise ValueError("H3 count mismatch")
        execute_values(c,"insert into stage.traffic_h3 values %s",hrows)
        c.execute("select code,ST_Y(p),ST_X(p) from (select code,ST_Transform(ST_PointOnSurface(geom),4326) p from stage.boundary) q")
        centers={r[0]:h3.latlng_to_cell(r[1],r[2],6) for r in c.fetchall()}
        metrics=[]
        for unit,_,_,_,_ in boundaries:
            a=market[unit];t=estate[unit];r=road.get(unit,(0.0,0.0,None))
            metrics.append((unit,a["stores"],sum(a[k] for k in CATEGORIES),*[a[k] for k in CATEGORIES],*t,*r,centers[unit]))
        execute_values(c,"insert into stage.metrics values %s",metrics)
        return {"geometry_km":round(total_geo,2),"clipped_km":round(clipped,2),"clipped_pct":round(100*clipped/total_geo,2),
                "regions_with_roads":len(road),"h3_cells":len(hrows),"h3_links":sum(r[2] for r in hrows)}
def dbt_build():
    parts=parse_dsn(os.environ["ESTATE_DSN"])
    env=os.environ.copy();env.update(CITY_DB_HOST=parts["host"],CITY_DB_USER=parts["user"],CITY_DB_PASSWORD=parts["password"],
       DBT_SEND_ANONYMOUS_USAGE_STATS="false")
    cmd=[str(pathlib.Path(sys.executable).with_name("dbt")),"build","--project-dir",str(ROOT/"dbt"),"--profiles-dir",str(ROOT/"dbt"),"--no-use-colors"]
    subprocess.run(cmd,env=env,check=True)
def publish(run_id,meta):
    with city_conn() as con,con.cursor() as c:
        c.execute("select count(*),sum(population),sum(stores),sum(trades),sum(cancelled) from build.fct_city")
        n,p,s,t,can=c.fetchone()
        if (n,p,s,t,can)!=(meta["analysis_regions"],meta["population"]["total"],meta["market"]["stores"],meta["estate"]["active"],meta["estate"]["cancelled"]):
            raise ValueError("Final dbt reconciliation mismatch")
        c.execute("select sum(links),sum(measured_links) from build.fct_traffic_h3")
        if c.fetchone()!=(meta["traffic"]["source_links"],meta["traffic"]["observed_links"]):raise ValueError("H3 mart totals mismatch")
        c.execute("create table if not exists mart.city as select * from build.fct_city with no data")
        c.execute("create table if not exists mart.traffic as select * from build.fct_traffic_h3 with no data")
        c.execute("truncate mart.city,mart.traffic")
        c.execute("insert into mart.city select * from build.fct_city; insert into mart.traffic select * from build.fct_traffic_h3")
        c.execute("grant select on mart.city,mart.traffic,mart.current_snapshot to citylens_reader")
        c.execute("""insert into mart.current_snapshot(id,run_id,metadata) values(1,%s,%s)
          on conflict(id) do update set run_id=excluded.run_id,metadata=excluded.metadata,published_at=now()""",(run_id,Json(meta)))
        c.execute("update audit.runs set status='success',finished_at=now(),metadata=%s where run_id=%s",(Json(meta),run_id))
def run():
    run_id=dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S")+"-"+uuid.uuid4().hex[:8]
    lock=city_conn();lock.autocommit=True
    with lock.cursor() as c:
        c.execute("select pg_try_advisory_lock(hashtext('citylens_etl'))")
        if not c.fetchone()[0]:raise RuntimeError("CityLens ETL already running")
        c.execute("insert into audit.runs(run_id,status) values(%s,'running')",(run_id,))
    try:
        boundaries,mapping=crosswalk(DATA)
        with requests.Session() as s:
            market,m=fetch_market(s,run_id,mapping)
            estate,e=fetch_estate(run_id,mapping)
            features,t=fetch_traffic(s,run_id)
        details=stage(run_id,boundaries,mapping,market,estate,features)
        meta={"analysis_regions":len(boundaries),"source_districts":len(mapping),"population":{"month":"2026-06","total":sum(r[3] for r in boundaries),"boundary":"SGIS 2025"},
              "market":m,"estate":e,"traffic":dict(t,**details),"method":"2025/2026-06 common geography; no population disaggregation; source dates differ"}
        dbt_build();publish(run_id,meta)
        print(json.dumps({"run_id":run_id,**meta},ensure_ascii=False),flush=True)
    except Exception as err:
        with lock.cursor() as c:c.execute("update audit.runs set status='failed',finished_at=now(),failure_type=%s where run_id=%s",(type(err).__name__,run_id))
        raise
    finally:lock.close()
if __name__=="__main__":run()