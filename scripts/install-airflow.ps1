param([string]$EstateRoot = (Join-Path (Split-Path $PSScriptRoot -Parent) '..\RealEstateHub'))
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$estate=(Resolve-Path $EstateRoot).Path
$dest=Join-Path $estate 'data\citylens'
foreach($d in 'app','dbt','data','data\raw'){New-Item -ItemType Directory -Force -Path (Join-Path $dest $d)|Out-Null}
Copy-Item "$root\app\*.py" "$dest\app" -Force
Copy-Item "$root\dbt\*" "$dest\dbt" -Recurse -Force
Copy-Item "$root\data\boundary.topojson","$root\data\population.csv","$root\data\source_regions.csv" "$dest\data" -Force
Copy-Item "$root\requirements-etl.txt" "$dest\requirements-etl.txt" -Force
Copy-Item "$root\dags\citylens_dag.py" "$estate\dags\citylens_dag.py" -Force
docker compose -f "$estate\docker-compose.yml" exec -T airflow bash -lc 'python -m venv /opt/airflow/logs/citylens-venv && /opt/airflow/logs/citylens-venv/bin/pip install --no-cache-dir --disable-pip-version-check -r /srv/data/citylens/requirements-etl.txt'
if($LASTEXITCODE -ne 0){throw 'CityLens environment setup failed'}