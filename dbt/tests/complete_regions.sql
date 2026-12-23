select 1 as mismatch where
 (select count(*) from {{ ref('fct_city') }})<>(select count(*) from {{ source('city_stage','boundary') }})
 or (select sum(population) from {{ ref('fct_city') }})<>(select sum(population) from {{ source('city_stage','boundary') }})