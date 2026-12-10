FROM apache/superset:4.0.2
USER root
RUN pip install --no-cache-dir \
      "cryptography>=42.0.4,<43.0.0" \
      "sqlalchemy>=1.4,<2.0" \
      snowflake-sqlalchemy
# Fail the BUILD (not the container) if Superset's own pinned requirements are broken
RUN python -c "import pkg_resources; pkg_resources.require('apache-superset'); print('superset deps OK')"
USER superset
COPY superset_config.py /app/pythonpath/superset_config.py