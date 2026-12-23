CREATE EXTENSION IF NOT EXISTS postgis;
CREATE SCHEMA IF NOT EXISTS stage;
CREATE SCHEMA IF NOT EXISTS build;
CREATE SCHEMA IF NOT EXISTS mart;
CREATE SCHEMA IF NOT EXISTS audit;
CREATE TABLE IF NOT EXISTS stage.boundary(
 code text PRIMARY KEY, name text NOT NULL, province text NOT NULL, population bigint NOT NULL CHECK(population>0),
 area_km2 double precision NOT NULL CHECK(area_km2>0), geom geometry(MultiPolygon,5179) NOT NULL
);
CREATE INDEX IF NOT EXISTS boundary_geom ON stage.boundary USING gist(geom);
CREATE TABLE IF NOT EXISTS stage.region_map(
 source_code text PRIMARY KEY, analysis_code text NOT NULL REFERENCES stage.boundary(code),
 source_name text NOT NULL, rule text NOT NULL
);
CREATE TABLE IF NOT EXISTS stage.metrics(
 code text PRIMARY KEY REFERENCES stage.boundary(code),
 stores bigint NOT NULL CHECK(stores>=0), amenities bigint NOT NULL CHECK(amenities BETWEEN 0 AND stores),
 food bigint NOT NULL, retail bigint NOT NULL, education bigint NOT NULL, medical bigint NOT NULL,
 trades bigint NOT NULL CHECK(trades>=0), cancelled bigint NOT NULL CHECK(cancelled>=0),
 price_m2 double precision, road_km double precision, measured_km double precision, avg_speed double precision,
 h3_ref text NOT NULL
);
CREATE TABLE IF NOT EXISTS stage.traffic_h3(
 cell text PRIMARY KEY, geometry jsonb NOT NULL, links bigint NOT NULL, measured_links bigint NOT NULL,
 road_km double precision NOT NULL, avg_speed double precision
);
CREATE TABLE IF NOT EXISTS mart.current_snapshot(
 id integer PRIMARY KEY CHECK(id=1), run_id text NOT NULL, published_at timestamptz NOT NULL DEFAULT now(),
 metadata jsonb NOT NULL
);
CREATE TABLE IF NOT EXISTS audit.runs(
 run_id text PRIMARY KEY, started_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz,
 status text NOT NULL, metadata jsonb, failure_type text
);