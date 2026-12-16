#!/usr/bin/env bash
# Ejecutar desde la raíz del repositorio. Sin publicar puertos.
set -euo pipefail
unset RESALE_FEED_TOKEN RESALE_OPENAI_KEY RESALE_BOT_TOKEN RESALE_CHAT_ID RESALE_EBAY_SANDBOX_ID RESALE_EBAY_SANDBOX_SECRET RESALE_EBAY_PRODUCTION_ID RESALE_EBAY_PRODUCTION_SECRET
export RESALE_EBAY_MODE=off RESALE_TELEGRAM_ENABLED=0
image=resale-empire:validation-local
docker info --format 'Docker {{.ServerVersion}}'
docker compose version
docker build --secret id=ca,src=/etc/ssl/certs/ca-certificates.crt -t "$image" .
docker image inspect --format 'Id {{.Id}} usuario {{.Config.User}}' "$image"
RESALE_TOKEN=$(python3.12 -c 'import secrets;print(secrets.token_urlsafe(32))')
export RESALE_TOKEN
docker compose config -q
echo 'Compose OK'
id=$(docker run --rm -d --network none --read-only --cap-drop ALL --security-opt no-new-privileges -v /app/data --health-interval=2s -e RESALE_TOKEN -e RESALE_EBAY_MODE -e RESALE_TELEGRAM_ENABLED "$image")
trap 'docker stop "$id" >/dev/null' EXIT
health() {
  for i in {1..20}; do
    if [ "$(docker inspect --format '{{.State.Health.Status}}' "$id")" = healthy ]; then return 0; fi
    sleep 1
  done
  return 1
}
health
docker inspect --format 'Salud {{.State.Health.Status}} red {{.HostConfig.NetworkMode}} solo lectura {{.HostConfig.ReadonlyRootfs}} capacidades retiradas {{.HostConfig.CapDrop}} seguridad {{.HostConfig.SecurityOpt}}' "$id"
docker exec -i "$id" python - <<'PY'
import os, json, urllib.request as u, urllib.error as e
assert os.getuid()==10001
client=u.build_opener(u.ProxyHandler({}))
def request(path, data=None, auth=True, method=None):
    headers={"Authorization":"Bearer "+os.environ["RESALE_TOKEN"]} if auth else {}
    if isinstance(data,dict):
        headers["Content-Type"]="application/json"
        data=json.dumps(data).encode()
    return client.open(u.Request("http://127.0.0.1:3000/"+path,data=data,headers=headers,method=method),timeout=10)
assert json.load(request("health",auth=False))=={"ok":True}
try: request("api/dashboard",auth=False)
except e.HTTPError as error: assert error.code==401
else: raise AssertionError("anónimo")
assert json.load(request("api/scan",b""))["count"]==7
dashboard=json.load(request("api/dashboard"))
assert dashboard["analytics"]["portfolios"]["sintético"]["unsupported"]==1
assert len(dashboard["rows"][0]["value"]["strategies"])==3
assert dashboard["models"]["active"]==1 and dashboard["performance"]["personal"]==0
assert dashboard["alerts"][0]["original"]["plans"]["rápida"]["version"]==1
assert request("commercial.js",auth=False).status==200
for asset in ("areas.js","shell.js","explore.js","reports.js","style.css"):
    assert request(asset,auth=False).status==200
event=json.load(request("api/inbox",{}))["items"][0]
assert json.load(request("api/read",{"event":event["id"]},method="PUT"))["ok"]
assert not json.load(request("api/inbox",{"unread":True}))["items"]
assert json.load(request("api/statement",{}))["count"]==0
assert len(json.load(request("api/capital",{"amount":3000000})))==8
assert dashboard["capital"]==json.load(request("api/dashboard"))["capital"]
assert dashboard["health"]["worker"]
assert len(json.load(request("api/notifications?after=0"))["items"])==1
assert json.load(request("api/favorites",{"item":"demo-0","enabled":True},method="PUT"))["enabled"]
assert json.load(request("api/start",b""))["running"]
print("OK UID, salud, 401, consulta autenticada, 7 anuncios, 3 estrategias, modelo, predicción original, JS y 8 escenarios sin cambio contable")
PY
docker restart "$id" >/dev/null
health
docker exec -i "$id" python - <<'PY'
import os, json, urllib.request as u
client=u.build_opener(u.ProxyHandler({}))
req=u.Request("http://127.0.0.1:3000/api/dashboard",headers={"Authorization":"Bearer "+os.environ["RESALE_TOKEN"]})
d=json.load(client.open(req,timeout=10))
assert d["total"]==7 and d["alert_count"]==1 and d["alerts"][0]["original"]["plans"]["rápida"]["version"]==1 and d["capital"]["revision"]==0
assert d["health"]["running"] and d["health"]["worker"]
assert d["summary"]["unread"]==0
assert d["favorites"][0]["item"]=="demo-0" and len(d["notifications"]["items"])==1
print("OK monitor, servicio de avisos y favorito tras reinicio")
print("OK reinicio, 7 anuncios, una alerta y predicción persistentes, revisión de caja 0")
PY
