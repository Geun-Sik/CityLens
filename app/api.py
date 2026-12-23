import os
from fastapi import FastAPI,HTTPException
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from psycopg2.extras import RealDictCursor
import psycopg2
app=FastAPI(title="CityLens",version="1.0.0")
app.add_middleware(GZipMiddleware,minimum_size=1024)
def query(sql):
    with psycopg2.connect(os.environ["CITYLENS_DSN"]) as con,con.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("set local statement_timeout='15s'")
        cur.execute(sql);return [dict(r) for r in cur.fetchall()]
@app.get("/api/meta")
def meta():
    rows=query("select run_id,published_at,metadata from mart.current_snapshot where id=1")
    if not rows:raise HTTPException(503,"No published snapshot")
    return rows[0]
def as_geo(rows,identity):
    features=[];run_id=rows[0]["run_id"] if rows else None
    for r in rows:
        r.pop("run_id");geom=r.pop("geometry");features.append({"type":"Feature","id":r[identity],"geometry":geom,"properties":r})
    return {"type":"FeatureCollection","run_id":run_id,"features":features}
@app.get("/api/regions")
def regions():return as_geo(query("select c.*,m.run_id from mart.city c cross join mart.current_snapshot m where m.id=1 order by code"),"code")
@app.get("/api/h3")
def traffic():return as_geo(query("select t.*,m.run_id from mart.traffic t cross join mart.current_snapshot m where m.id=1 order by cell"),"cell")
app.mount("/",StaticFiles(directory="/srv/frontend",html=True),name="frontend")