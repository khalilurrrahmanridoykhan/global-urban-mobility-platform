FROM python:3.11-slim
RUN pip install --no-cache-dir dbt-postgres==1.11.0
WORKDIR /opt/project/dbt/gump_analytics
ENTRYPOINT ["dbt"]
