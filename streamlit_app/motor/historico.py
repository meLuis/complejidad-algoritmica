"""
Análisis histórico usando BFS sobre G_hist.

Cada función parte de un nodo PROD o PROV y atraviesa el grafo para
extraer inteligencia real del historial de compras de Vidra Plastic.

Todas las funciones son O(V+E) sobre el subgrafo relevante.
"""

from collections import deque


# ── Helpers internos ───────────────────────────────────────────────────────────

def _vecinos_tipo(G, nodo: str, tipo: str, max_depth: int = 2) -> list[str]:
    """BFS desde nodo, devuelve vecinos del tipo indicado hasta max_depth."""
    visitados = {nodo: 0}
    cola = deque([(nodo, 0)])
    resultado = []
    while cola:
        n, dist = cola.popleft()
        if dist >= max_depth:
            continue
        for v in G.neighbors(n):
            if v not in visitados:
                visitados[v] = dist + 1
                cola.append((v, dist + 1))
                if G.nodes[v].get("tipo") == tipo:
                    resultado.append(v)
    return resultado


# ── Funciones públicas ─────────────────────────────────────────────────────────

def precio_historico(G_hist, codigo: int | str) -> dict:
    """
    BFS desde PROD_{codigo} → ITEM neighbors → extrae precios pagados.

    Devuelve
    --------
    {
      'min': float, 'max': float, 'avg': float,
      'n_compras': int, 'ultima_fecha': str,
      'precios': list[float]   ← todos los precios registrados
    }
    Devuelve dict vacío si el producto no tiene historial.
    """
    prod_id = f"PROD_{codigo}"
    if prod_id not in G_hist:
        return {}

    items = [v for v in G_hist.neighbors(prod_id)
             if G_hist.nodes[v].get("tipo") == "item"]
    if not items:
        return {}

    precios = [G_hist[prod_id][it].get("peso", 0.0) for it in items]
    fechas  = [G_hist.nodes[it].get("fecha", "") for it in items]
    fechas_validas = [f for f in fechas if f and f != "nan"]
    ultima = max(fechas_validas) if fechas_validas else ""

    precios_validos = [p for p in precios if p > 0]
    if not precios_validos:
        return {}

    return {
        "min":       round(min(precios_validos), 4),
        "max":       round(max(precios_validos), 4),
        "avg":       round(sum(precios_validos) / len(precios_validos), 4),
        "n_compras": len(items),
        "ultima_fecha": ultima,
        "precios":   sorted(precios_validos),
    }


def frecuencia_compra(G_hist, codigo: int | str) -> dict:
    """
    Cuántas veces se compró el producto y cada cuánto tiempo (en días).

    Devuelve
    --------
    {'total_compras': int, 'intervalo_promedio_dias': float | None}
    """
    prod_id = f"PROD_{codigo}"
    if prod_id not in G_hist:
        return {"total_compras": 0, "intervalo_promedio_dias": None}

    items = [v for v in G_hist.neighbors(prod_id)
             if G_hist.nodes[v].get("tipo") == "item"]
    n = len(items)
    if n == 0:
        return {"total_compras": 0, "intervalo_promedio_dias": None}

    # Extraer fechas de los ITEM neighbors
    from datetime import datetime
    fechas = []
    for it in items:
        f = G_hist.nodes[it].get("fecha", "")
        for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%m/%d/%Y"):
            try:
                fechas.append(datetime.strptime(f, fmt))
                break
            except (ValueError, TypeError):
                continue

    intervalo = None
    if len(fechas) >= 2:
        fechas_ord = sorted(fechas)
        deltas = [(fechas_ord[i+1] - fechas_ord[i]).days
                  for i in range(len(fechas_ord) - 1)]
        deltas_pos = [d for d in deltas if d > 0]
        if deltas_pos:
            intervalo = round(sum(deltas_pos) / len(deltas_pos), 1)

    return {"total_compras": n, "intervalo_promedio_dias": intervalo}


def proveedores_usados(G_hist, codigo: int | str) -> list[dict]:
    """
    BFS PROD → ITEM (dist 1) → PROV (dist 2).
    Para cada proveedor histórico: frecuencia y precio promedio pagado.

    Devuelve lista ordenada por frecuencia desc:
    [{'proveedor': str, 'n_compras': int, 'precio_avg': float}, ...]
    """
    prod_id = f"PROD_{codigo}"
    if prod_id not in G_hist:
        return []

    items = [v for v in G_hist.neighbors(prod_id)
             if G_hist.nodes[v].get("tipo") == "item"]

    prov_stats: dict[str, dict] = {}
    for it in items:
        precio = G_hist[prod_id][it].get("peso", 0.0)
        for v in G_hist.neighbors(it):
            if G_hist.nodes[v].get("tipo") == "proveedor":
                nombre = G_hist.nodes[v]["nombre"]
                if nombre not in prov_stats:
                    prov_stats[nombre] = {"n": 0, "suma": 0.0}
                prov_stats[nombre]["n"]    += 1
                prov_stats[nombre]["suma"] += precio

    resultado = [
        {
            "proveedor":   nombre,
            "n_compras":   s["n"],
            "precio_avg":  round(s["suma"] / s["n"], 4) if s["n"] else 0.0,
        }
        for nombre, s in prov_stats.items()
    ]
    return sorted(resultado, key=lambda x: -x["n_compras"])


def co_compras(G_hist, codigo: int | str, top_k: int = 8) -> list[dict]:
    """
    Productos comprados en la misma factura que el producto dado.
    BFS: PROD → ITEM (d1) → FAC (d2) → ITEM_otros (d3) → PROD_otros (d4)

    Devuelve lista ordenada por co-ocurrencias desc:
    [{'codigo': str, 'descripcion': str, 'co_ocurrencias': int}, ...]
    """
    prod_id = f"PROD_{codigo}"
    if prod_id not in G_hist:
        return []

    # Facturas que contienen este producto
    items_propios = {v for v in G_hist.neighbors(prod_id)
                     if G_hist.nodes[v].get("tipo") == "item"}
    facturas = set()
    for it in items_propios:
        for v in G_hist.neighbors(it):
            if G_hist.nodes[v].get("tipo") == "factura":
                facturas.add(v)

    # Productos en esas facturas (distintos al propio)
    conteo: dict[str, int] = {}
    for fac in facturas:
        items_fac = {v for v in G_hist.neighbors(fac)
                     if G_hist.nodes[v].get("tipo") == "item"}
        prods_fac = set()
        for it in items_fac:
            for v in G_hist.neighbors(it):
                if G_hist.nodes[v].get("tipo") == "producto" and v != prod_id:
                    prods_fac.add(v)
        for p in prods_fac:
            conteo[p] = conteo.get(p, 0) + 1

    resultado = []
    for prod_vecino, veces in sorted(conteo.items(), key=lambda x: -x[1])[:top_k]:
        desc = G_hist.nodes[prod_vecino].get("descripcion", "")[:50]
        cod  = G_hist.nodes[prod_vecino].get("codigo", prod_vecino.replace("PROD_", ""))
        resultado.append({
            "codigo":        cod,
            "descripcion":   desc,
            "co_ocurrencias": veces,
        })
    return resultado


def dependencia_proveedor(G_hist, nombre_prov: str) -> dict:
    """
    ¿Qué tan dependientes somos de este proveedor?
    Calcula el % de líneas de compra (de plásticos) que viene de él.

    Devuelve
    --------
    {
      'n_compras_prov': int,
      'n_compras_total': int,
      'porcentaje': float,
      'productos': list[str]   ← códigos únicos que nos vende
    }
    """
    prov_id = f"PROV_{nombre_prov}"
    if prov_id not in G_hist:
        return {}

    items_prov = [v for v in G_hist.neighbors(prov_id)
                  if G_hist.nodes[v].get("tipo") == "item"]

    total_items = sum(1 for n, d in G_hist.nodes(data=True) if d.get("tipo") == "item")

    prods_prov = set()
    for it in items_prov:
        for v in G_hist.neighbors(it):
            if G_hist.nodes[v].get("tipo") == "producto":
                prods_prov.add(G_hist.nodes[v].get("codigo", ""))

    pct = round(len(items_prov) / total_items * 100, 1) if total_items else 0.0
    return {
        "n_compras_prov":  len(items_prov),
        "n_compras_total": total_items,
        "porcentaje":      pct,
        "productos":       sorted(prods_prov),
    }
