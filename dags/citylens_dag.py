from airflow.decorators import dag, task
import pendulum
from datetime import timedelta
import subprocess,os
@dag(dag_id="citylens_integrated_urban_metrics",schedule="20 6 * * *",
 start_date=pendulum.datetime(2026,12,23,tz="Asia/Seoul"),catchup=False,max_active_runs=1,max_active_tasks=1,
 default_args={"retries":1,"retry_delay":timedelta(minutes=15)},tags=["citylens","dbt","public-data","postgis"])
def citylens():
    @task
    def collect_transform_publish():
        root="/srv/data/citylens"
        env=os.environ.copy();env["PYTHONPATH"]=root
        subprocess.run(["/opt/airflow/logs/citylens-venv/bin/python","-m","app.pipeline"],cwd=root,env=env,check=True)
    collect_transform_publish()
citylens()