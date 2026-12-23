select * from {{ ref('fct_city') }}
where population<=0 or stores<0 or trades<0 or amenities<>food+retail+education+medical
 or amenities>stores or road_km<0 or measured_km>road_km+0.000001
 or (price_m2 is not null and price_m2<=0)
 or (speed_coverage is not null and (speed_coverage<0 or speed_coverage>1.000001))