"""Prueba de la app: entrada manual con foto adjunta y «Copiar al mes siguiente».

Usa datos sintéticos y una «foto» falsa (solo la cabecera JPEG): nunca una nómina real.

    DATA_DIR=$(mktemp -d) python -m tests.test_app      (necesita: pip install httpx)
"""
import os
import re
import tempfile

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
os.environ["APP_USER"] = "prueba"

from app import auth  # noqa: E402

os.environ["APP_PASSWORD_HASH"] = auth.generar_hash("clave-de-prueba")

from starlette.testclient import TestClient  # noqa: E402

from app import db  # noqa: E402
from app.main import app  # noqa: E402

c = TestClient(app)
r = c.post("/login", data={"usuario": "prueba", "password": "clave-de-prueba"})
assert r.status_code == 200 and "/login" not in str(r.url), "login"

FOTO = b"\xff\xd8\xff\xe0" + b"\x00" * 64  # cabecera JPEG mínima

form = {
    "empresa": "COOPERATIVA EJEMPLO", "mes": "11", "anio": "2026", "tipo": "Mensual",
    "dias": "30", "origen": "manual",
    # Una línea con importe y otras de la plantilla vacías: las vacías se ignoran
    "l_cat": ["salarial", "ss", "irpf"], "l_cod": ["", "", ""],
    "l_concepto": ["Salario base", "Cotización Contingencias Comunes", "Retención IRPF"],
    "l_importe": ["100,00", "", ""],
    "total_devengado": "100,00", "liquido": "100,00", "base_irpf": "100,00",
    "irpf_pct": "0", "coste_empresa": "100,00",
}

# Adjunto que no es foto ni PDF -> error y no guarda
r = c.post("/guardar", data=form, files={"archivo": ("x.txt", b"hola", "text/plain")})
assert r.status_code == 422 and "foto (JPG" in r.text, "rechaza adjuntos raros"

r = c.post("/guardar", data=form, files={"archivo": ("nomina.jpg", FOTO, "image/jpeg")},
           follow_redirects=False)
assert r.status_code == 303, r.text[:500]
nid = int(re.search(r"/nomina/(\d+)", r.headers["location"]).group(1))
n = db.obtener(nid)
assert len(n["lineas"]) == 1 and n["cuadra"], n
assert n["archivo"].endswith(".jpg"), n["archivo"]

r = c.get(f"/nomina/{nid}/original")
assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
assert r.content == FOTO

# La entrada manual ofrece partir de la última de esa empresa
r = c.get("/nueva")
assert f"/nueva?copiar={nid}" in r.text, "atajo de copiar"

# Copiar -> diciembre, mismos importes, sin original
r = c.get(f"/nueva?copiar={nid}")
assert r.status_code == 200
assert 'value="12" selected' in r.text and 'value="100,00"' in r.text
assert "Copiada de Noviembre 2026" in r.text

# Copiar desde diciembre pasa a enero del año siguiente
form2 = {**form, "mes": "12"}
r = c.post("/guardar", data=form2, follow_redirects=False)
nid2 = int(re.search(r"/nomina/(\d+)", r.headers["location"]).group(1))
r = c.get(f"/nueva?copiar={nid2}")
assert 'value="1" selected' in r.text and 'value="2027"' in r.text

print("OK — entrada manual con foto y copia al mes siguiente")
