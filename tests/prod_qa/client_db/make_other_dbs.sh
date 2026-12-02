#!/bin/bash
# The other fake customer systems areas 7 and 8 read (run ON the server, as root,
# after copying this folder's erp_mysql.sql, erp_mssql.sql and make_cloud_excel.py
# to /root). Same shapes as the containers used on 2026-11-29..12-01:
#
#   qa-client-mysql  mysql:8.4         port 3316   600 MB   db erp, user stockai_ro (TLS)
#   qa-client-mssql  SQL Server 2022   port 14333  2.2 GB   db erp, login stockai_ro
#   qa-files         nginx:alpine      port 8099    64 MB   serves /root/qa-files/ventas.xlsx
#
# Passwords come from the environment, never from this file:
#   MYSQL_ROOT_PW, MSSQL_SA_PW (SQL Server's complexity rules), RO_PW (read-only user)
# and the flows read the read-only password from tests/prod_qa/.run (see README).
#
# Remove everything:  docker rm -f qa-client-mysql qa-client-mssql qa-files; rm -rf /root/qa-files
set -euo pipefail
: "${MYSQL_ROOT_PW:?}" "${MSSQL_SA_PW:?}" "${RO_PW:?}"

docker rm -f qa-client-mysql qa-client-mssql qa-files >/dev/null 2>&1 || true

# MySQL 8.4 (TLS on by default with its self-signed certificate).
docker run -d --name qa-client-mysql --memory 600m -p 3316:3306 \
  -e MYSQL_ROOT_PASSWORD="$MYSQL_ROOT_PW" -e TZ=America/Costa_Rica mysql:8.4 >/dev/null
for i in $(seq 1 60); do docker exec qa-client-mysql mysqladmin -uroot -p"$MYSQL_ROOT_PW" ping >/dev/null 2>&1 && break; sleep 2; done
sed "s/CHANGE_ME/$RO_PW/" /root/erp_mysql.sql | docker exec -i qa-client-mysql mysql -uroot -p"$MYSQL_ROOT_PW"
docker exec qa-client-mysql mysql -uroot -p"$MYSQL_ROOT_PW" -N -e "select count(*) from erp.ventas"

# SQL Server 2022 Developer.
docker run -d --name qa-client-mssql --memory 2200m -p 14333:1433 \
  -e ACCEPT_EULA=Y -e MSSQL_PID=Developer -e MSSQL_SA_PASSWORD="$MSSQL_SA_PW" \
  mcr.microsoft.com/mssql/server:2022-latest >/dev/null
T=""
for i in $(seq 1 90); do
  T=$(docker exec qa-client-mssql sh -c "ls -d /opt/mssql-tools*/bin 2>/dev/null | head -1" || true)
  [ -n "$T" ] && docker exec qa-client-mssql "$T/sqlcmd" -S localhost -U sa -P "$MSSQL_SA_PW" -C -Q "select 1" >/dev/null 2>&1 && break
  sleep 2
done
docker cp /root/erp_mssql.sql qa-client-mssql:/tmp/erp_mssql.sql
docker exec qa-client-mssql "$T/sqlcmd" -S localhost -U sa -P "$MSSQL_SA_PW" -C -v ROPW="$RO_PW" -i /tmp/erp_mssql.sql
docker exec qa-client-mssql "$T/sqlcmd" -S localhost -U sa -P "$MSSQL_SA_PW" -C -h -1 -Q "set nocount on; select count(*) from erp.dbo.ventas"

# The "Excel in the cloud" a link points to.
mkdir -p /root/qa-files
python3 /root/make_cloud_excel.py /root/qa-files/ventas.xlsx
docker run -d --name qa-files --memory 64m -p 8099:80 -v /root/qa-files:/usr/share/nginx/html:ro nginx:alpine >/dev/null
curl -s -o /dev/null -w "qa-files %{http_code}\n" http://127.0.0.1:8099/ventas.xlsx
