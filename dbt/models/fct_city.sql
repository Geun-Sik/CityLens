with source as (
 select b.code,b.name,b.province,b.population,b.area_km2,b.geom,
        m.stores,m.amenities,m.food,m.retail,m.education,m.medical,m.trades,m.cancelled,m.price_m2,
        m.road_km,m.measured_km,m.avg_speed,m.h3_ref,
        b.population/b.area_km2 as population_density,
        1000.0*m.stores/b.population as stores_per_1000,
        1000.0*m.amenities/b.population as amenities_per_1000,
        1000.0*m.trades/b.population as trades_per_1000,
        100.0*m.road_km/b.area_km2 as road_km_per_100km2,
        case when m.road_km>0 then m.measured_km/m.road_km end as speed_coverage
 from {{ source('city_stage','boundary') }} b join {{ source('city_stage','metrics') }} m using(code)
)
select code,name,province,population,area_km2,stores,amenities,food,retail,education,medical,trades,cancelled,price_m2,
 road_km,measured_km,avg_speed,h3_ref,population_density,stores_per_1000,amenities_per_1000,trades_per_1000,road_km_per_100km2,speed_coverage,
 round((100*percent_rank() over(order by amenities_per_1000))::numeric,1)::float as amenity_percentile,
 round((100*percent_rank() over(order by stores_per_1000))::numeric,1)::float as market_percentile,
 ST_X(ST_Transform(ST_PointOnSurface(geom),4326)) as lon,
 ST_Y(ST_Transform(ST_PointOnSurface(geom),4326)) as lat,
 ST_AsGeoJSON(ST_Transform(ST_SimplifyPreserveTopology(geom,60),4326),6)::jsonb as geometry
from source