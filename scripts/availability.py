"""Optional check from another authorized machine inside the same private VPN."""

import re
import sys

import httpx

if len(sys.argv) != 2 or not re.fullmatch(
    r"[a-z0-9-]+[.][a-z0-9-]+[.]ts[.]net", sys.argv[1]
):
    sys.exit("Indica el nombre privado completo del HP")
try:
    result = httpx.get("https://" + sys.argv[1] + "/health", timeout=8, trust_env=False)
    if result.status_code == 200 and result.json() == {"ok": True}:
        print("Servidor accesible")
        sys.exit(0)
except (httpx.HTTPError, ValueError):
    pass
sys.exit("Sin respuesta válida. Comprueba también la VPN y la conexión del observador.")
