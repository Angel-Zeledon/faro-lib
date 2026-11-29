set -e
D=/root/qa-client; rm -rf $D; mkdir -p $D/certs; cd $D/certs
openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj "/CN=QA Client CA" -keyout ca.key -out ca.crt 2>/dev/null
openssl req -newkey rsa:2048 -nodes -subj "/CN=179.236.228.223" -keyout server.key -out server.csr 2>/dev/null
printf "subjectAltName=IP:179.236.228.223\n" > ext.cnf
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 30 -extfile ext.cnf -out server.crt 2>/dev/null
chown 70:70 server.key server.crt; chmod 600 server.key
docker rm -f qa-client-db >/dev/null 2>&1 || true
docker run -d --name qa-client-db --memory 512m -p 6543:5432 -e POSTGRES_PASSWORD="$ROOTPW" -e TZ=America/Costa_Rica \
  -v $D/certs:/certs:ro postgres:16-alpine -c ssl=on -c ssl_cert_file=/certs/server.crt -c ssl_key_file=/certs/server.key >/dev/null
for i in $(seq 1 30); do docker exec qa-client-db pg_isready -U postgres >/dev/null 2>&1 && break; sleep 1; done; sleep 2
docker exec -i qa-client-db psql -U postgres -v ON_ERROR_STOP=1 -v ropw="$ROPW" -q < /root/qa-erp.sql
docker exec qa-client-db psql -U postgres -Atc "select count(*) from erp.ventas; select count(*) from erp.productos; select min(fecha),max(fecha) from erp.ventas"
