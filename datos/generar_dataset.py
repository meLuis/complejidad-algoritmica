"""
Script de generación de datos expandidos:
  1. Regenera catalogo.csv con los plasticos del catalogo de Vidra Plastic
  2. Genera dataset_completo.csv con proveedores sinteticos para los sin cobertura
  3. Copia los CSVs a streamlit_app/datos/

Ejecutar desde la raiz del proyecto:
  python datos/generar_dataset.py
"""

import sys, shutil
import unicodedata
import re
import numpy as np
import pandas as pd
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
rng = np.random.default_rng(seed=42)
ROOT = Path(__file__).parent.parent  # raiz del proyecto
DATOS = ROOT / "datos"
APP_DATOS = ROOT / "streamlit_app" / "datos"

# ══════════════════════════════════════════════════════════════════════════════
# HELPERS DE EXTRACCIÓN (equivalentes a NB01)
# ══════════════════════════════════════════════════════════════════════════════

def quitar_tildes(t):
    return "".join(c for c in unicodedata.normalize("NFD", t)
                   if unicodedata.category(c) != "Mn")

def norm(t):
    t = quitar_tildes(str(t).upper())
    t = re.sub(r"[^A-Z0-9\s/.,]", " ", t)
    return re.sub(r"\s+", " ", t).strip()

def tipo_producto(d):
    if re.search(r"\bGOTERO\b", d): return "gotero"
    if re.search(r"\bTUBO\b", d): return "tubo"
    if re.search(r"\bESPUMERO\b", d) and re.search(r"\b(FRASCO|ENVASE)\b", d): return "frasco"
    if re.search(r"\bESPUMERO\b", d): return "espumero"
    if re.search(r"\b(CREMERO|CREME|VASELINERO)\b", d): return "cremero"
    if re.search(r"\bCAMPANA\b", d): return "frasco"  # campana siempre es frasco
    if re.search(r"\b(ATOMIZADORA?|PULVERIZADORA?|GATILLO|MINIGATILLO|TRIGGER)\b", d) and \
       not re.search(r"\b(FRASCO|POTE|BOTELLA)\b", d): return "atomizador"
    if re.search(r"\bBOMBA\b", d) and not re.search(r"\bPIPETA\b", d): return "atomizador"
    if re.search(r"\b(PASTILLERO|TALQUERA|LIPSTICK|GRADILLA|PLACA\s+PETRI|PISETA)\b", d):
        return "accesorio"
    if re.search(r"\b(PROBETAS?|PIPETAS?\s+PASTEUR|PIPETAS?|PROPIPETA|PIPETEADOR)\b", d):
        return "accesorio"
    if re.search(r"\b(VASOS?\s+GRADUADOS?|VASOS?\s+DE\s+PLASTICO|VASOS?\s+DOSIFICADOR)\b", d):
        return "accesorio"
    if re.search(r"\b(PUNTERA|PUNTAS?|EMBUDO|CUCHARA|LAINA|CRIOBOX|LANCETERO|PROBADOR|LENTES)\b", d):
        return "accesorio"
    if re.search(r"\bTAP[AO]N\b", d): return "tapa"
    if re.search(r"\bPOTE\b", d): return "pote"
    if re.search(r"\b(FRASCO|FRCO|ENVASE|BOTELLA|BTL)\b", d): return "frasco"
    if re.search(r"\bTAP[AO]S?\b", d): return "tapa"
    return None

def extraer_color(d):
    for pat, val in [
        (r"\bAMBAR\b", "AMBAR"),
        (r"\b(TRANSPARENTE|TRANSP)\b", "TRANSPARENTE"),
        (r"\bNATURAL\b", "NATURAL"),
        (r"\bBLANCO\b", "BLANCO"),
        (r"\bNEGRO\b", "NEGRO"),
        (r"\bROJO\b", "ROJO"),
        (r"\bVERDE\b", "VERDE"),
        (r"\bAMARILLO\b", "AMARILLO"),
        (r"\bAZUL\b", "AZUL"),
        (r"\bFUCSIA\b", "FUCSIA"),
        (r"\bCELESTE\b", "CELESTE"),
    ]:
        if re.search(pat, d): return val
    return None

def extraer_subtipo(d, tipo):
    if re.search(r"\bBULLET\b", d): return "bullet"
    if re.search(r"\bESPUMERO\b", d): return "espumero"
    if re.search(r"\bPASTILLERO\b", d): return "pastillero"
    if re.search(r"\bRIMEL\b", d): return "rimel"
    if re.search(r"\bCAMPANA\b", d): return "campana"
    return None

def extraer_material(d, tipo, col):
    if re.search(r"\bPET\b", d): return "PET"
    if re.search(r"\b(PEAD|HDPE)\b", d): return "PEAD"
    if re.search(r"\b(LDPE|PEBD)\b", d): return "LDPE"
    if re.search(r"\b(PP|POLIPROPILENO)\b", d): return "PP"
    if re.search(r"\bACRILICO\b", d): return "ACRILICO"
    if re.search(r"\bPOLIETILENO\b", d): return "PEAD"
    if tipo in ("tapa", "espumero", "atomizador"): return "PP"
    if tipo in ("frasco", "pote") and col in ("NATURAL", "BLANCO"): return "PEAD"
    if tipo == "tubo": return "LDPE"
    if tipo == "accesorio":
        if re.search(r"\b(PROBETA|VASO\s+GRADUADO|PROPIPETA|PIPETEADOR|PUNTERA|PUNTAS?|EMBUDO|CUCHARA|LAINA|CRIOBOX|LANCETERO|LENTES)\b", d):
            return "PP"
        if re.search(r"\bPIPETA\b", d): return "LDPE"
    return None

def extraer_volumen(d):
    m = re.search(r"(\d+[.,]?\d*)\s*(ML|CC|LTS?|L)\b", d)
    if m:
        v = float(m.group(1).replace(",", "."))
        if m.group(2).startswith("L"): v *= 1000
        return int(v)
    return None

def extraer_boca(d):
    # soporta B28, B/28, N28, N°28, T28, 28/410
    m = re.search(r"\b[BNT][/°]?(\d{2,3})\b|\b(\d{2,3})/410\b", d)
    return int(m.group(1) or m.group(2)) if m else None

def extraer_cierre(d, tipo, sub):
    if re.search(r"FLIP.?TOP|FLIT.?TOP", d): return "FLIP-TOP"
    if re.search(r"\bREJILLA\b", d): return "REJILLA"
    if re.search(r"\bROSCA\b", d): return "ROSCA"
    if tipo == "gotero": return "GOTERO"
    if tipo == "atomizador": return "ATOMIZADOR"
    if sub == "espumero": return "ESPUMERO"
    return None

FAMILIA = {
    "PP": "POLIPROPILENO", "PET": "POLIETILENO TEREFTALATO",
    "PEAD": "POLIETILENO", "LDPE": "POLIETILENO", "ACRILICO": "ACRILICO",
}

def inferir_uso(d, tipo, sub):
    if tipo in ("cremero",) or sub in ("rimel", "bullet", "espumero"): return "cosmetica"
    if any(k in d for k in ["RIMEL","CREMERO","LIPSTICK","BULLET","ESPUMERO","COSMET"]):
        return "cosmetica"
    return "general"


# ══════════════════════════════════════════════════════════════════════════════
# PASO 1: GENERAR catalogo.csv CON 281 PLÁSTICOS
# ══════════════════════════════════════════════════════════════════════════════
print("=== PASO 1: catalogo.csv ===")

df_prod = pd.read_excel(DATOS / "productos.xlsx")
df_prod.columns = ["codigo","descripcion","unidad","moneda","costo_sin_igv","venta_sin_igv",
                   "precio_compra_igv","precio_venta_igv","destacado","afectacion_igv",
                   "cod_categoria","desc_categoria","cod_sunat","stock"]

df_filtrado = df_prod[
    (df_prod["codigo"] >= 5000) &
    (~df_prod.astype(str).apply(lambda x: x.str.contains("vidrio", case=False).any(), axis=1))
][["codigo","descripcion"]].copy()

palabras_exclusion = [
    "tapa metalica","pinza","cuchara metal","acero","hierro",
    "aluminio","precinto de aluminio","precinto termoencogible",
    "vidrio","fiola","termometro","mechero","vaso dappen",
    "desecador","desacador","crisol","porcelana","ceramica","cristal",
    "papel filtro","papel lente","papel indicador","papel tornasol","alcohol pad",
    "papel","pepel","madera","corcho","mortero","balanza","phmetro","ph-metro",
    "kit de diseccion","refractrometro","agitador magnetico",
    "barra agitadora magnetica","tripode","asa siembra","mango de kolle",
    "lactodensimetro","termohidrometro","cepillo de limpieza","erlenmeyer",
    "matraz","plumon","lugol","coplin","conductimetro","isopropilico","perfume",
    "magnetica","magnetico","boeco","vernier","varilla","ceramico","metileno",
    "abrazadera","roll-on","fragancia","parafilm","seafilm","isopo","isopos",
    "guante","guantes","bolsas ziploc","ziploc","ziplock","bolsa","lata","pyrex","butilo",
    # exclusiones adicionales: no plasticos colados por el filtro inicial
    "objeto","metal"," ph ","ph (","bano maria","baño maria","refractometro",
]
serie = df_filtrado["descripcion"].astype(str).str.lower()
df_plastico = df_filtrado[
    ~serie.apply(lambda t: any(p in t for p in palabras_exclusion))
].copy()
df_plastico.columns = ["codigo", "descripcion_original"]
df_plastico["codigo"] = df_plastico["codigo"].astype(int)
df_plastico = df_plastico.reset_index(drop=True)
print(f"  Plásticos identificados: {len(df_plastico)}")

# Extraer atributos para los 281
registros = []
for _, row in df_plastico.iterrows():
    d   = norm(row["descripcion_original"])
    tp  = tipo_producto(d)
    col = extraer_color(d)
    sub = extraer_subtipo(d, tp)
    mat = extraer_material(d, tp, col)
    registros.append({
        "codigo":              row["codigo"],
        "descripcion_original": row["descripcion_original"],
        "tipo_producto":       tp,
        "subtipo":             sub,
        "material_principal":  mat,
        "color":               col,
        "volumen_ml":          extraer_volumen(d),
        "tam_boca_mm":         extraer_boca(d),
        "tipo_cierre":         extraer_cierre(d, tp, sub),
        "uso_categoria":       inferir_uso(d, tp, sub),
        "familia_material":    FAMILIA.get(mat) if mat else None,
        "notas":               None,
    })

df_cat = pd.DataFrame(registros)
for c in ("volumen_ml", "tam_boca_mm"):
    df_cat[c] = pd.array(df_cat[c], dtype=pd.Int64Dtype())

df_cat.to_csv(DATOS / "catalogo.csv", index=False, encoding="utf-8-sig")
print(f"  catalogo.csv guardado: {len(df_cat)} productos")


# ══════════════════════════════════════════════════════════════════════════════
# PASO 2: GENERAR dataset_completo.csv CON PROVEEDORES SINTÉTICOS
# ══════════════════════════════════════════════════════════════════════════════
print("\n=== PASO 2: dataset_completo.csv ===")

# Cargar asignaciones reales del historial de compras
# Lo construimos desde items_compras + proveedores
df_items_raw = pd.read_excel(DATOS / "items_compras.xlsx")
df_items_raw.columns = [
    "fecha","serie","numero","doc_entidad","proveedor","moneda","tipo_cambio",
    "unidad","codigo","descripcion","cantidad","valor_unitario","precio_unitario",
    "descuento","subtotal","tipo_igv","igv","tipo_isc","isc","total"
]
df_items_raw["codigo"] = df_items_raw["codigo"].astype(str).str.strip()
df_items_raw = df_items_raw[
    ~df_items_raw["codigo"].str.contains("ANULADO", case=False, na=False)
].copy()
df_items_raw["codigo"] = df_items_raw["codigo"].str.split("-").str[0]
df_items_raw = df_items_raw[
    pd.to_numeric(df_items_raw["codigo"], errors="coerce").notna()
].copy()
df_items_raw["codigo"] = df_items_raw["codigo"].astype(int)
df_items_raw["precio_unitario"] = pd.to_numeric(
    df_items_raw["precio_unitario"], errors="coerce").fillna(0)

codigos_cat = set(df_cat["codigo"])
df_items = df_items_raw[df_items_raw["codigo"].isin(codigos_cat)].copy()
df_items["proveedor"] = df_items["proveedor"].str.strip().replace(
    "COMERCIAL FERRETERA SARASARA S.A.C.", "ENVIPLAST E.I.R.L."
)

# Reasignar QUESITO SA
provs_disp = sorted([p for p in df_items["proveedor"].unique()
                     if p not in {"ENVIPLAST E.I.R.L.", "QUESITO SA"}])
mask_q = df_items["proveedor"].eq("QUESITO SA")
if mask_q.any() and provs_disp:
    df_items.loc[mask_q, "proveedor"] = rng.choice(provs_disp, size=mask_q.sum(), replace=True)

# Construir dataset real: precio mínimo y tiempo mínimo por (codigo, proveedor)
df_prov = pd.read_csv(DATOS / "proveedores.csv", encoding="utf-8-sig")
tiempo_prov = (df_prov.groupby("proveedor")["tiempo_entrega_dias"].min().to_dict())

real_rows = []
for (cod, prov), grp in df_items.groupby(["codigo","proveedor"]):
    fila_cat = df_cat[df_cat["codigo"] == cod]
    if fila_cat.empty: continue
    precios_validos = grp["precio_unitario"][grp["precio_unitario"] > 0]
    if precios_validos.empty: continue
    precio = float(precios_validos.min())
    real_rows.append({
        **fila_cat.iloc[0].to_dict(),
        "proveedor": prov,
        "departamento": "Lima",
        "provincia": "Lima",
        "distrito": "Cercado de Lima",
        "tipo_sede": "Real",
        "tiempo_entrega_dias": tiempo_prov.get(prov, 2),
        "precio_unitario": round(precio, 4),
        "stock": int(rng.integers(2000, 20000)),
    })

df_real = pd.DataFrame(real_rows)
print(f"  Filas reales (historial): {len(df_real)}")
print(f"  Productos con dato real: {df_real['codigo'].nunique()}")

# Productos que ya tienen 2+ proveedores reales (no necesitan sintéticos)
n_prov_real = df_real.groupby("codigo")["proveedor"].nunique()
cod_ok    = set(n_prov_real[n_prov_real >= 2].index)
cod_falta = codigos_cat - cod_ok
print(f"  Productos que necesitan proveedores sintéticos: {len(cod_falta)}")

# ── Configuración de proveedores sintéticos ────────────────────────────────────

# Todos los proveedores disponibles (reales + nuevos ficticios)
TODOS_PROVS = sorted(df_prov["proveedor"].unique())
TODOS_PROVS = [p for p in TODOS_PROVS if p != "VARIOS"]  # excluir genérico

# Factores de precio por proveedor (1.0 = referencia ENVIPLAST)
FACTOR_PRECIO = {
    "PLASTICOS DEL NORTE S.A.C.":    0.88,
    "QUIMIPLAST INDUSTRIAL S.A.C.":   1.06,
    "PROVIPLAST PERU E.I.R.L.":       0.94,
    "ENVIPLAST E.I.R.L.":             1.00,
    "GENPLAST S.A.C.":                0.96,
    "VIPLASTIC S.A.C.":               1.02,
    "IMPORTACIONES JIM SAN CHANG S.A.C.": 0.92,
    "CORPORACION PROMELAB E.I.R.L.":  1.04,
    "INVERSIONES AGO S.A.C.":         0.98,
    "IMPORTADORA ANDINA E.I.R.L":     1.08,
    "BOTICA IRSA MEDICAL S.A.C.":     1.10,
    "MULTIGLASS & PLASTIC E.I.R.L.":  0.95,
    "MATRAZ PERU E.I.R.L.":           1.05,
    "BIO CHEMICALSS S.A.C.":          1.01,
    "ESNA MEDIC INVERSIONES S.A.C.":  0.97,
    "RIVERA BAILON CIRO FELIX":        1.03,
    "CRISTOFER IMPORT EIRL":          0.99,
    "VELARDE FLORES JENNY CARMEN":     1.07,
}
# Precio base por tipo de producto
PRECIO_BASE = {
    "tapa":       (0.08, 0.45),
    "gotero":     (0.40, 1.20),
    "frasco":     (0.50, 3.00),
    "pote":       (0.80, 3.50),
    "cremero":    (1.20, 4.00),
    "atomizador": (1.00, 3.50),
    "tubo":       (0.60, 2.00),
    "espumero":   (0.80, 2.50),
    "accesorio":  (0.30, 2.00),
}

# Cuotas de asignación: qué % de los productos faltantes puede tomar cada proveedor
CUOTA = {
    "PLASTICOS DEL NORTE S.A.C.":    0.25,
    "QUIMIPLAST INDUSTRIAL S.A.C.":   0.20,
    "PROVIPLAST PERU E.I.R.L.":       0.18,
    "ENVIPLAST E.I.R.L.":             0.12,   # reducir su dominio
    "GENPLAST S.A.C.":                0.08,
    "VIPLASTIC S.A.C.":               0.07,
    "IMPORTACIONES JIM SAN CHANG S.A.C.": 0.06,
    "CORPORACION PROMELAB E.I.R.L.":  0.04,
}
provs_con_cuota = list(CUOTA.keys())

def precio_sintetico(tipo, factor):
    lo, hi = PRECIO_BASE.get(tipo, (0.50, 2.50))
    base = rng.uniform(lo, hi)
    return round(base * factor * rng.uniform(0.90, 1.10), 4)

# Generar filas sintéticas
sintetico_rows = []
asignaciones = {p: 0 for p in TODOS_PROVS}   # contador de cuota

for cod in sorted(cod_falta):
    fila_cat = df_cat[df_cat["codigo"] == cod]
    if fila_cat.empty: continue
    tipo = fila_cat.iloc[0].get("tipo_producto", None)

    # Proveedores que ya tiene (reales)
    ya_tiene = set(df_real[df_real["codigo"] == cod]["proveedor"])

    # Cuántos más necesita (objetivo: 2-4 proveedores)
    n_ya = len(ya_tiene)
    n_objetivo = int(rng.choice([2, 2, 3, 3, 4], p=[0.15, 0.40, 0.25, 0.15, 0.05]))
    n_agregar = max(0, n_objetivo - n_ya)

    # Candidatos ordenados por cuota disponible y no repetidos
    candidatos = [p for p in provs_con_cuota if p not in ya_tiene]
    rng.shuffle(candidatos)

    elegidos = []
    for p in candidatos:
        if len(elegidos) >= n_agregar: break
        elegidos.append(p)
        asignaciones[p] += 1

    # Si no alcanza con candidatos priorizados, completar con el resto
    if len(elegidos) < n_agregar:
        resto = [p for p in TODOS_PROVS if p not in ya_tiene and p not in elegidos]
        rng.shuffle(resto)
        for p in resto:
            if len(elegidos) >= n_agregar: break
            elegidos.append(p)

    for prov in elegidos:
        factor = FACTOR_PRECIO.get(prov, 1.0)
        sintetico_rows.append({
            **fila_cat.iloc[0].to_dict(),
            "proveedor":           prov,
            "departamento":        "Lima",
            "provincia":           "Lima",
            "distrito":            "Cercado de Lima",
            "tipo_sede":           "Sintética",
            "tiempo_entrega_dias": tiempo_prov.get(prov, 2),
            "precio_unitario":     precio_sintetico(tipo, factor),
            "stock":               int(rng.integers(1000, 20000)),
        })

df_sint = pd.DataFrame(sintetico_rows)
print(f"  Filas sintéticas generadas: {len(df_sint)}")

# Combinar y guardar
df_completo = pd.concat([df_real, df_sint], ignore_index=True)
df_completo.to_csv(DATOS / "dataset_completo.csv", index=False, encoding="utf-8-sig")

# Verificaciones
n_prov_final = df_completo.groupby("codigo")["proveedor"].nunique()
pct_env = (df_completo["proveedor"] == "ENVIPLAST E.I.R.L.").mean()
print(f"  dataset_completo.csv guardado: {len(df_completo)} filas")
print(f"  Productos con 2+ proveedores: {(n_prov_final >= 2).sum()} / {len(n_prov_final)}")
print(f"  ENVIPLAST market share: {pct_env:.1%}")
print(f"  Productos únicos: {df_completo['codigo'].nunique()}")


# ══════════════════════════════════════════════════════════════════════════════
# PASO 3: COPIAR CSVs A streamlit_app/datos/
# ══════════════════════════════════════════════════════════════════════════════
print("\n=== PASO 3: Copiar a streamlit_app/datos/ ===")
APP_DATOS.mkdir(exist_ok=True)
for fname in ["catalogo.csv", "dataset_completo.csv", "proveedores.csv"]:
    shutil.copy2(DATOS / fname, APP_DATOS / fname)
    print(f"  Copiado: {fname}")

print("\n=== VERIFICACIÓN FINAL ===")
df_v1 = pd.read_csv(DATOS / "catalogo.csv", encoding="utf-8-sig")
df_v2 = pd.read_csv(DATOS / "dataset_completo.csv", encoding="utf-8-sig")
n_prov_v = df_v2.groupby("codigo")["proveedor"].nunique()
ok_2plus = (n_prov_v >= 2).all()
print(f"  catalogo.csv:         {len(df_v1)} productos")
print(f"  dataset_completo.csv: {len(df_v2)} filas")
print(f"  Todos tienen 2+ prov: {'SI' if ok_2plus else 'NO — FALLA'}")
print(f"  ENVIPLAST share:      {(df_v2['proveedor']=='ENVIPLAST E.I.R.L.').mean():.1%}")
print(f"\n  Proveedores únicos en dataset:")
for p, n in df_v2.groupby('proveedor').size().sort_values(ascending=False).items():
    pct = n / len(df_v2) * 100
    print(f"    {p[:45]:45} {n:4} filas  {pct:5.1f}%")
