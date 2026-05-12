"""
Búsqueda por texto libre usando BFS sobre G_attr (grafo de atributos).

Flujo:
  query (texto) → extraer_atributos_query → nodos semilla en G_attr
               → BFS O(V+E) → puntaje por producto
               → ranking top-k de SKUs
"""

import re
import unicodedata
from collections import deque

import pandas as pd


# ── Normalización ──────────────────────────────────────────────────────────────

def _quitar_tildes(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", texto)
        if unicodedata.category(c) != "Mn"
    )


def extraer_atributos_query(query: str) -> dict:
    """
    Parsea el texto libre del usuario y devuelve un dict con los atributos
    reconocibles. Ejemplo: 'frasco pet 100ml' → {'tipo_producto':'frasco',
    'material_principal':'PET', 'volumen_ml':100}
    """
    d = re.sub(r"\s+", " ", _quitar_tildes(query).upper().strip())
    at = {}

    # tipo_producto — orden: más específico primero
    if re.search(r"\bGOTEROS?\b", d):
        at["tipo_producto"] = "gotero"
    elif re.search(r"\bTUBOS?\b", d):
        at["tipo_producto"] = "tubo"
    elif re.search(r"\b(CREMEROS?|CREMES?|VASELINERO)\b", d):
        at["tipo_producto"] = "cremero"
    elif re.search(r"\b(ATOMIZADORA?|PULVERIZADORA?|GATILLO|MINIGATILLO|TRIGGER)\b", d):
        at["tipo_producto"] = "atomizador"
    elif re.search(r"\bBOMBA\b", d) and not re.search(r"\bPIPETA\b", d):
        at["tipo_producto"] = "atomizador"
    elif re.search(r"\bCAMPANA\b", d):
        at["tipo_producto"] = "frasco"
    elif re.search(r"\bPOTES?\b", d):
        at["tipo_producto"] = "pote"
    elif re.search(r"\b(FRASCOS?|ENVASES?|BOTELLA)\b", d):
        at["tipo_producto"] = "frasco"
    elif re.search(r"\bTAP[AO]N\b|\bTAP[AO]NES?\b", d):
        at["tipo_producto"] = "tapa"
    elif re.search(r"\bTAP[AO]\b", d):
        at["tipo_producto"] = "tapa"
    elif re.search(r"\b(PROBETAS?|VASOS?\s+GRADUADOS?|VASOS?\s+DE\s+PLASTICO|VASOS?\s+DOSIFICADOR|PIPETEADOR|PROPIPETA|PIPETAS?\s+PASTEUR|PUNTERA|PUNTAS?|EMBUDO|CUCHARA|LAINA|CRIOBOX|LANCETERO|GRADILLA|PLACA|PISETA|TALQUERA|PASTILLERO|LIPSTICK)\b", d):
        at["tipo_producto"] = "accesorio"

    # subtipo
    if re.search(r"\bBULLETS?\b", d):
        at["subtipo"] = "bullet"
    elif re.search(r"\bESPUMEROS?\b", d):
        at["subtipo"] = "espumero"
    elif re.search(r"\bPASTILLERO\b", d):
        at["subtipo"] = "pastillero"
    elif re.search(r"\bRIMEL\b", d):
        at["subtipo"] = "rimel"
    elif re.search(r"\bCAMPANA\b", d):
        at["subtipo"] = "campana"

    # material
    if re.search(r"\bPET\b", d):
        at["material_principal"] = "PET"
    elif re.search(r"\b(PEAD|HDPE)\b", d):
        at["material_principal"] = "PEAD"
    elif re.search(r"\b(LDPE|PEBD)\b", d):
        at["material_principal"] = "LDPE"
    elif re.search(r"\b(PP|POLIPROPILENO)\b", d):
        at["material_principal"] = "PP"
    elif re.search(r"\bACRILICO\b", d):
        at["material_principal"] = "ACRILICO"
    elif re.search(r"\bPOLIETILENO\b", d):
        at["material_principal"] = "PEAD"

    # color — incluye todos los que maneja el catálogo
    if re.search(r"\bAMBAR\b", d):
        at["color"] = "AMBAR"
    elif re.search(r"\b(TRANSPARENTE|TRANSP)\b", d):
        at["color"] = "TRANSPARENTE"
    elif re.search(r"\bNATURAL\b", d):
        at["color"] = "NATURAL"
    elif re.search(r"\bBLANCO\b", d):
        at["color"] = "BLANCO"
    elif re.search(r"\bNEGRO\b", d):
        at["color"] = "NEGRO"
    elif re.search(r"\bROJO\b", d):
        at["color"] = "ROJO"
    elif re.search(r"\bVERDE\b", d):
        at["color"] = "VERDE"
    elif re.search(r"\bAMARILLO\b", d):
        at["color"] = "AMARILLO"
    elif re.search(r"\bAZUL\b", d):
        at["color"] = "AZUL"
    elif re.search(r"\bFUCSIA\b", d):
        at["color"] = "FUCSIA"
    elif re.search(r"\bCELESTE\b", d):
        at["color"] = "CELESTE"

    # volumen
    m = re.search(r"(\d+[.,]?\d*)\s*(ML|CC|LTS?|L)\b", d)
    if m:
        v = float(m.group(1).replace(",", "."))
        if re.match(r"L", m.group(2)):
            v *= 1000
        at["volumen_ml"] = int(v)

    # boca — soporta B28, B/28, N28, N°28, T28, 28/410
    m = re.search(r"\b[BNT][°/]?(\d{2,3})\b|\b(\d{2,3})/410\b", d)
    if m:
        at["tam_boca_mm"] = int(m.group(1) or m.group(2))

    # cierre
    if re.search(r"FLIP.?TOP|FLIT.?TOP", d):
        at["tipo_cierre"] = "FLIP-TOP"
    elif re.search(r"\bREJILLA\b", d):
        at["tipo_cierre"] = "REJILLA"
    elif re.search(r"\bROSCA\b", d):
        at["tipo_cierre"] = "ROSCA"
    elif re.search(r"\bESPUMERO\b", d):
        at["tipo_cierre"] = "ESPUMERO"

    return at


# ── Parser de intención completa ───────────────────────────────────────────────

def extraer_intent_completo(texto: str) -> dict:
    """
    Parsea texto libre del usuario y extrae tanto los atributos del producto
    como la intención, cantidad y restricciones de la compra.

    Reglas de criterio
    ------------------
    - Si hay urgencia → criterio = 'tiempo'
    - Si hay presupuesto (sin urgencia) → criterio = 'presupuesto'
    - Si hay tiempo_max (sin urgencia) → criterio = 'tiempo'
    - Si no hay nada → criterio = 'precio'
    """
    d = re.sub(r"\s+", " ", _quitar_tildes(texto).upper().strip())

    urgente = bool(re.search(r"\b(APURADO|URGENTE|URGENCIA|RAPIDO|RAPIDA|YA|HOY|INMEDIATO)\b", d))

    presupuesto = None
    m = re.search(r"(?:TENGO|PRESUPUESTO\s+DE|CON)\s+S[/.]?\s*(\d+[.,]?\d*)", d)
    if not m:
        m = re.search(r"S[/.]?\s*(\d{2,6}(?:[.,]\d{1,2})?)\b", d)
    if m:
        presupuesto = float(m.group(1).replace(",", "."))

    tiempo_max = None
    m = re.search(r"(?:EN|MAXIMO|PLAZO\s+DE)\s+(\d+)\s*D[IÍ]AS?", d)
    if m:
        tiempo_max = int(m.group(1))

    cantidad = None
    m = re.search(r"(\d{3,6})\s*(?:UNIDADES?|UND?|PIEZAS?|U\b)", d)
    if not m:
        m = re.search(
            r"(\d{3,6})\s+(?:FRASCOS?|GOTEROS?|TUBOS?|CREMEROS?|ATOMIZADORES?|POTES?|TAPAS?|BULLETS?|ACCESORIOS?)",
            d,
        )
    if m:
        cantidad = int(m.group(1))

    if urgente or tiempo_max is not None:
        criterio = "tiempo"
    elif presupuesto is not None:
        criterio = "presupuesto"
    else:
        criterio = "precio"

    return {
        "atributos":   extraer_atributos_query(texto),
        "criterio":    criterio,
        "presupuesto": presupuesto,
        "cantidad":    cantidad,
        "tiempo_max":  tiempo_max,
        "urgente":     urgente,
    }


# ── BFS sobre G_attr ───────────────────────────────────────────────────────────

_CAMPOS_NUMERICOS = ("volumen_ml", "tam_boca_mm")


def bfs_busqueda(query: str, G_attr, df_catalogo: pd.DataFrame, k: int = 10) -> list[dict]:
    """
    BFS O(V+E) sobre el grafo de atributos G_attr.

    Parámetros
    ----------
    query       : texto libre del usuario
    G_attr      : nx.Graph construido por datos.construir_G_attr()
    df_catalogo : DataFrame con todos los productos
    k           : máximo de resultados a devolver

    Devuelve
    --------
    Lista de dicts ordenada por relevancia desc:
      [{'codigo', 'descripcion', 'relevancia', atributos...}, ...]

    Notas
    -----
    - Atributos numéricos (volumen_ml, tam_boca_mm) aplican filtro EXACTO post-BFS.
      Si el usuario especificó 100ml, solo devuelve productos de exactamente 100ml.
    - Productos con pocos atributos (accesorio simple) reciben boost per-atributo:
      cada semilla que coincide vale más cuando el producto tiene menos atributos en total.
    """
    at = extraer_atributos_query(query)
    if not at:
        return []

    filtros_exactos = {kk: int(v) for kk, v in at.items() if kk in _CAMPOS_NUMERICOS}

    semillas = [f"{col}::{val}" for col, val in at.items() if f"{col}::{val}" in G_attr]
    if not semillas:
        return []

    total_seeds = len(semillas)

    # Cobertura: cuántas semillas distintas toca cada producto (solo via aristas directas)
    cobertura: dict[int, int] = {}
    for seed in semillas:
        tocados: set[int] = set()
        for vecino in G_attr.neighbors(seed):
            for cod in G_attr[seed][vecino].get("codigos", []):
                tocados.add(cod)
        for cod in tocados:
            cobertura[cod] = cobertura.get(cod, 0) + 1

    # BFS O(V+E): acumula puntos por cada arista visitada (productos en aristas adyacentes)
    visitados: set[str] = set(semillas)
    cola: deque = deque()
    for s in semillas:
        cola.append((s, 0))

    puntaje: dict[int, float] = {}

    while cola:
        nodo, dist = cola.popleft()
        peso_dist = max(1, 5 - dist)

        for vecino in G_attr.neighbors(nodo):
            # Acumular puntos para productos en esta arista
            for cod in G_attr[nodo][vecino].get("codigos", []):
                puntaje[cod] = puntaje.get(cod, 0) + peso_dist

            # Expandir solo nodos no visitados (BFS estándar)
            if vecino not in visitados:
                visitados.add(vecino)
                cola.append((vecino, dist + 1))

    if not puntaje:
        return []

    # Boost por cobertura de semillas: cuantas más semillas coinciden, mayor el multiplicador.
    # Productos con pocos atributos (pocos nodos en G_attr) tienen ventaja adicional:
    # cada arista que los conecta es más "exclusiva", por lo que el peso relativo es mayor.
    for cod in puntaje:
        cob = cobertura.get(cod, 0)
        # Grado del producto en G_attr: productos con menos aristas (pocos atributos)
        # son más "exactos" — un match es más significativo
        fila = df_catalogo[df_catalogo["codigo"] == cod]
        if not fila.empty:
            n_atributos = fila.iloc[0][
                ["tipo_producto", "subtipo", "material_principal", "color",
                 "volumen_ml", "tam_boca_mm", "tipo_cierre", "familia_material"]
            ].notna().sum()
            # Boost inverso: producto con 2 atributos y 2 semillas coincidiendo
            # es más exacto que uno con 8 atributos y 2 semillas
            precision_boost = max(1.0, (total_seeds / max(n_atributos, 1)) * 0.5 + 0.5)
        else:
            precision_boost = 1.0

        puntaje[cod] *= ((cob / total_seeds) ** 2 * 20 + 1) * precision_boost

    top_codigos = sorted(puntaje, key=puntaje.get, reverse=True)[:k]

    resultado = []
    for cod in top_codigos:
        fila = df_catalogo[df_catalogo["codigo"] == cod]
        if fila.empty:
            continue
        r = fila.iloc[0].to_dict()

        if filtros_exactos:
            descartado = False
            for campo, valor_buscado in filtros_exactos.items():
                val_prod = r.get(campo)
                if val_prod is None or pd.isna(val_prod) or int(val_prod) != valor_buscado:
                    descartado = True
                    break
            if descartado:
                continue

        r["relevancia"] = round(puntaje[cod], 1)
        resultado.append(r)

    return resultado
