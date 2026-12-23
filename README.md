# CityLens | 전국 도시 데이터 통합 분석 플랫폼

[Live demonstration](https://gsleelab.com/citylens/) · integrated public-data engineering and 3D geospatial visualization.

## What this project demonstrates
Four independently refreshed public datasets are reconciled to a stable common spatial geography. Airflow orchestrates source validation, Python/SQL ingestion, PostGIS spatial intersection, H3 indexing, dbt builds and tests, and atomic publication of a read-only aggregate mart. The web interface supports independent 3D height and color metrics, district drill-down, two-region comparisons, percentile ranking, and a separate H3 highway-speed layer. The 2D Leaflet fallback is available for devices without WebGL.

### End-to-end architecture
```text
Population / MarketAtlas / RealEstateHub / TrafficFlow
            |
Airflow (daily 06:20 Asia/Seoul) -> source validation / hashed raw snapshots
            |
PostGIS stage: administrative crosswalk + spatial intersection
            |                      H3 directed-link representative cells
            +------------------------+
                             dbt build and data tests
                                      |
                         atomic mart + audit snapshot pointer
                                      |
                read-only FastAPI -> gateway -> MapLibre UI
```

## Actual validation (2026-12-23)
- 252 historical population polygons, 251 common analytical units, 256 current source codes; population **51,091,769** (June 2026).
- **2,753,778** public store records (September 2026) including 1,708,129 food/retail/education/medical businesses.
- **33,798** active November 2026 apartment transactions, 929 cancellation reports, exact pooled medians computed from source trades.
- **29,420** highway links, 27,995 observed in the first live frame; 99.66% of directional geometry length intersected common boundaries.
- 3,172 H3 resolution-7 cells in the initial observation; all links reconciled.
- 2 dbt table models, 10 passing data tests. Simulated unavailable upstream source retained previous published snapshot.
- All public endpoints are read-only. The API principal cannot select stage, build or raw records.

## Geography and metrics
The population denominator is explicitly fixed to June 2026 and SGIS 2025 boundary shapes; other sources have their own dates. Region names are deliberately historical analysis units, not current governmental jurisdictions after the following changes:
- Incheon pre-reorganization Jung + Dong combined into one analytical unit (current Jemulpo + Yeongjong); former Seo is combined from current Seohae + Geomdan.
- Four current Hwaseong districts are aggregated into former Hwaseong city.
- Integrated Jeonnam–Gwangju source codes map to former Gwangju and Jeonnam district names; no population is proportionally allocated to new boundaries.
- Exact matching by names elsewhere, with hard failure on unknown/duplicate codes or uncovered units. See app/geography.py.

The four category counts are point-of-sale/business registrations, not walkable accessibility. Per-capita indices divide by the historical population. Housing price is the median of actual transaction amount per exclusive square meter (not a median of medians, and not income-adjusted affordability). PostGIS assigns highway geometry lengths by polygon intersection and calculates observed length-weighted mean speed. H3 uses the whole directed link's representative point, not a clipped hex length or measured road access. Missing measurements remain null. Map heights are linear visual transforms, not elevations; color saturation starts at the national 95th percentile.

## Sources
- [MOIS resident population](https://jumin.mois.go.kr/statMonth.do), June 2026; [SGIS public boundaries](https://sgis.mods.go.kr/view/pss/openDataIntrcn), 2025 analytical geography from [KoreaPopulationAtlas](https://github.com/Geun-Sik/KoreaPopulationAtlas). Included public-derived population CSV and TopoJSON.
- [SEMAS store and commercial area data](https://www.data.go.kr/data/15083033/fileData.do), September 2026 via [MarketAtlas](https://github.com/Geun-Sik/MarketAtlas).
- [MOLIT apartment transaction API](https://www.data.go.kr/data/15126469/openapi.do) via [RealEstateHub](https://github.com/Geun-Sik/RealEstateHub).
- [ITS Korea traffic data](https://www.its.go.kr/opendata/opendataList?service=newTraffic) via [TrafficFlow](https://github.com/Geun-Sik/TrafficFlow).
- [Incheon reorganization](https://www.incheon.go.kr/IC01070101), [MOIS July 2026 administrative change notice](https://www.mois.go.kr/frt/bbs/type001/commonSelectBoardArticle.do?bbsId=BBSMSTR_000000000052&nttId=127039).
- MapLibre GL JS 4.7.1 and Leaflet (vendored licenses in frontend/vendor); base tiles © OpenStreetMap contributors.

## Local reproducibility
This project intentionally reuses the already running RealEstateHub PostGIS server and Airflow scheduler instead of launching another heavy database/scheduler. The independent database is named citylens. MarketAtlas and TrafficFlow REST endpoints must be running before the ETL (defaults are host.docker.internal:8095 and :8096 inside the Airflow container; override CITY_MARKET_API and CITY_TRAFFIC_API if needed). No upstream API keys are copied to CityLens.

1. Provision database citylens in the existing PostGIS server. Run sql/init.sql as its owner. Create a dedicated citylens_reader login with a random password, CONNECT to citylens and USAGE on mart only; the pipeline grants SELECT only on the published aggregate tables.
2. On Windows run scripts/install-airflow.ps1, which copies the DAG and project inputs into the RealEstateHub Airflow-mounted data directory and installs a separate Python environment (requirements-etl.txt); wait for the scheduler to register citylens_integrated_urban_metrics, unpause and trigger it. It uses the existing ETL-only ESTATE_DSN, switches dbname to citylens for stage/mart operations and executes dbt locally. The API never sees this owner credential.
3. Copy .env.example to .env and insert the same random reader password. Run docker compose up -d --build. Open http://127.0.0.1:8098/. The Nginx container is an internal read-only gateway, not host-published. Optional HTTPS route uses an existing external reverse proxy.
4. Validate /api/meta, /api/regions and /api/h3. The dashboard checks the run_id of all three responses and retries on a concurrent publication.

No credentials, raw snapshots or private infrastructure configuration are included. The public site intentionally exposes only aggregate observations.