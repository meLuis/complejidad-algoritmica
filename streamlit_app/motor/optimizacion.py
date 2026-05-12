"""
Algoritmos de optimización sobre G_opt (nx.DiGraph bipartite SKU → Proveedor).

Funciones principales
---------------------
dijkstra_precio      : minimiza costo total (heap, O((V+E) log V))
greedy_tiempo        : minimiza tiempo de entrega (sort greedy)
knapsack_presupuesto : maximiza unidades dentro de un presupuesto
k_mejores            : top-k proveedores para un SKU y criterio dado
"""

import heapq
import pandas as pd


# ── Dijkstra: menor precio ─────────────────────────────────────────────────────

def dijkstra_precio(G_opt, codigo: int, cantidad: int = 1) -> list[dict]:
    """
    Selecciona proveedores en orden de precio creciente (heap min-cost).
    Hace split automático si un solo proveedor no tiene stock suficiente.
    O((V+E) log V) donde V = nodos proveedores del SKU.

    Devuelve lista de dicts con: proveedor, precio, tiempo, stock, unidades, subtotal.
    Si no alcanza el stock, añade una entrada {'proveedor': '__FALTA__', ...}.
    """
    codigo = int(codigo)
    sku_id = f"SKU_{codigo}"
    if sku_id not in G_opt:
        return []

    heap, nodos = [], {}
    for i, prov_id in enumerate(G_opt.neighbors(sku_id)):
        attrs = G_opt[sku_id][prov_id]
        nodos[i] = {
            "proveedor": G_opt.nodes[prov_id]["nombre"],
            "precio":    float(attrs["precio"]),
            "tiempo":    int(attrs["tiempo"]),
            "stock":     int(attrs["stock"]),
        }
        heapq.heappush(heap, (attrs["precio"], i))

    visitado, resultado, restante = set(), [], cantidad
    while heap and restante > 0:
        precio, idx = heapq.heappop(heap)
        if idx in visitado:
            continue
        visitado.add(idx)
        prov = nodos[idx]
        unidades = min(prov["stock"], restante)
        resultado.append({
            "proveedor": prov["proveedor"],
            "precio":    prov["precio"],
            "tiempo":    prov["tiempo"],
            "stock":     prov["stock"],
            "unidades":  unidades,
            "subtotal":  round(unidades * prov["precio"], 2),
        })
        restante -= unidades

    if restante > 0:
        resultado.append({
            "proveedor": "__FALTA__", "precio": 0,
            "tiempo": 0, "stock": 0, "unidades": restante, "subtotal": 0,
        })
    return resultado


# ── Greedy: menor tiempo ───────────────────────────────────────────────────────

def greedy_tiempo(G_opt, codigo: int, cantidad: int = 1) -> list[dict]:
    """
    Greedy que ordena proveedores por (tiempo, precio) y asigna unidades en orden.
    Desempata por precio cuando varios proveedores tienen el mismo tiempo de entrega.
    """
    codigo = int(codigo)
    sku_id = f"SKU_{codigo}"
    if sku_id not in G_opt:
        return []

    filas = []
    for prov_id in G_opt.neighbors(sku_id):
        attrs = G_opt[sku_id][prov_id]
        filas.append({
            "proveedor": G_opt.nodes[prov_id]["nombre"],
            "precio":    float(attrs["precio"]),
            "tiempo":    int(attrs["tiempo"]),
            "stock":     int(attrs["stock"]),
        })
    filas.sort(key=lambda x: (x["tiempo"], x["precio"]))

    resultado, restante = [], cantidad
    for row in filas:
        if restante <= 0:
            break
        unidades = min(row["stock"], restante)
        resultado.append({
            "proveedor": row["proveedor"],
            "precio":    row["precio"],
            "tiempo":    row["tiempo"],
            "stock":     row["stock"],
            "unidades":  unidades,
            "subtotal":  round(unidades * row["precio"], 2),
        })
        restante -= unidades

    if restante > 0:
        resultado.append({
            "proveedor": "__FALTA__", "precio": 0,
            "tiempo": 0, "stock": 0, "unidades": restante, "subtotal": 0,
        })
    return resultado


# ── Knapsack greedy: mayor cobertura dentro del presupuesto ───────────────────

def knapsack_presupuesto(
    G_opt, pedido: dict[int, int], presupuesto: float
) -> tuple[list[dict], float]:
    """
    Greedy que ordena todas las opciones de compra por precio unitario y asigna
    unidades respetando stock y saldo restante.

    Parámetros
    ----------
    pedido      : {codigo: cantidad_deseada, ...}
    presupuesto : saldo total disponible (S/)

    Devuelve
    --------
    (lista de líneas de compra, saldo_restante)
    """
    opciones = []
    for codigo, cantidad in pedido.items():
        codigo = int(codigo)
        sku_id = f"SKU_{codigo}"
        if sku_id not in G_opt:
            continue
        desc = G_opt.nodes[sku_id].get("descripcion", str(codigo))[:28]
        for prov_id in G_opt.neighbors(sku_id):
            attrs = G_opt[sku_id][prov_id]
            opciones.append({
                "codigo":           codigo,
                "desc":             desc,
                "proveedor":        G_opt.nodes[prov_id]["nombre"],
                "precio":           float(attrs["precio"]),
                "tiempo":           int(attrs["tiempo"]),
                "stock":            int(attrs["stock"]),
                "cantidad_deseada": cantidad,
            })
    opciones.sort(key=lambda x: x["precio"])

    resultado, saldo = [], presupuesto
    cubierto: dict[int, int] = {int(c): 0 for c in pedido}

    for op in opciones:
        cod = op["codigo"]
        if cubierto[cod] >= op["cantidad_deseada"]:
            continue
        restante   = op["cantidad_deseada"] - cubierto[cod]
        por_stock  = min(op["stock"], restante)
        por_dinero = int(saldo // op["precio"]) if op["precio"] > 0 else por_stock
        unidades   = min(por_stock, por_dinero)
        if unidades <= 0:
            continue
        costo = round(unidades * op["precio"], 2)
        resultado.append({
            "codigo":    cod,
            "desc":      op["desc"],
            "proveedor": op["proveedor"],
            "precio":    op["precio"],
            "tiempo":    op["tiempo"],
            "stock":     op["stock"],
            "unidades":  unidades,
            "subtotal":  costo,
        })
        saldo -= costo
        cubierto[cod] += unidades

    return resultado, round(saldo, 2)


# ── Knapsack DP real (0/1 sobre lotes de unidades) ────────────────────────────

def knapsack_dp(
    G_opt, pedido: dict[int, int], presupuesto: float
) -> tuple[list[dict], float]:
    """
    Programación dinámica 0/1 para maximizar unidades compradas dentro del presupuesto.

    Modelo
    ------
    Cada "ítem" del DP es una opción (SKU, proveedor, lote).
    Un lote = min(stock_disponible, cantidad_deseada - ya_cubierta) unidades.
    Se discretiza el presupuesto en centavos (x100) para la tabla DP entera.
    Fallback a knapsack_presupuesto() si presupuesto > 5000 (tabla demasiado grande).

    Devuelve
    --------
    (lista de líneas de compra, saldo_restante)
    """
    W = int(round(presupuesto * 100))  # presupuesto en centavos

    if W > 500_000:  # > S/5000 → tabla demasiado grande, usar greedy
        return knapsack_presupuesto(G_opt, pedido, presupuesto)

    # Construir ítems del DP
    items_dp = []
    for codigo, cantidad in pedido.items():
        codigo = int(codigo)
        sku_id = f"SKU_{codigo}"
        if sku_id not in G_opt:
            continue
        desc = G_opt.nodes[sku_id].get("descripcion", str(codigo))[:28]
        for prov_id in G_opt.neighbors(sku_id):
            attrs = G_opt[sku_id][prov_id]
            lote = min(int(attrs["stock"]), cantidad)
            if lote <= 0 or float(attrs["precio"]) <= 0:
                continue
            costo_lote_c = int(round(float(attrs["precio"]) * lote * 100))
            if costo_lote_c > W:
                # Ajustar lote al máximo que cabe en el presupuesto
                lote = max(1, int(presupuesto // float(attrs["precio"])))
                lote = min(lote, int(attrs["stock"]))
                costo_lote_c = int(round(float(attrs["precio"]) * lote * 100))
            if lote <= 0:
                continue
            items_dp.append({
                "codigo":  codigo,
                "desc":    desc,
                "proveedor": G_opt.nodes[prov_id]["nombre"],
                "precio":  float(attrs["precio"]),
                "tiempo":  int(attrs["tiempo"]),
                "stock":   int(attrs["stock"]),
                "lote":    lote,
                "valor":   lote,           # maximizamos unidades
                "costo_c": costo_lote_c,   # costo en centavos
            })

    n = len(items_dp)
    if n == 0:
        return [], round(presupuesto, 2)

    # Tabla DP: dp[i][w] = máximo de unidades usando items 0..i con presupuesto w centavos
    dp = [[0] * (W + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        it = items_dp[i - 1]
        c  = it["costo_c"]
        v  = it["valor"]
        for w in range(W + 1):
            dp[i][w] = dp[i - 1][w]
            if w >= c and dp[i - 1][w - c] + v > dp[i][w]:
                dp[i][w] = dp[i - 1][w - c] + v

    # Backtracking para recuperar los ítems seleccionados
    seleccionados = []
    w = W
    for i in range(n, 0, -1):
        if dp[i][w] != dp[i - 1][w]:
            seleccionados.append(items_dp[i - 1])
            w -= items_dp[i - 1]["costo_c"]

    gasto_c = sum(it["costo_c"] for it in seleccionados)
    saldo   = round((W - gasto_c) / 100, 2)

    resultado = [
        {
            "codigo":    it["codigo"],
            "desc":      it["desc"],
            "proveedor": it["proveedor"],
            "precio":    it["precio"],
            "tiempo":    it["tiempo"],
            "stock":     it["stock"],
            "unidades":  it["lote"],
            "subtotal":  round(it["precio"] * it["lote"], 2),
        }
        for it in seleccionados
    ]
    return resultado, saldo


# ── Top-k proveedores para alternativas ───────────────────────────────────────

def k_mejores(
    G_opt, codigo: int, cantidad: int, k: int = 3, criterio: str = "precio"
) -> list[dict]:
    """
    Devuelve los k mejores proveedores individuales para un SKU dado.
    criterio = 'precio' | 'tiempo'
    No hace split; muestra cada proveedor como candidato alternativo.
    """
    codigo = int(codigo)
    sku_id = f"SKU_{codigo}"
    if sku_id not in G_opt:
        return []

    filas = []
    for prov_id in G_opt.neighbors(sku_id):
        attrs = G_opt[sku_id][prov_id]
        cubre = int(attrs["stock"]) >= cantidad
        filas.append({
            "proveedor": G_opt.nodes[prov_id]["nombre"],
            "precio":    float(attrs["precio"]),
            "tiempo":    int(attrs["tiempo"]),
            "stock":     int(attrs["stock"]),
            "cubre":     cubre,
        })

    key = (lambda x: (x["precio"], x["tiempo"])) if criterio == "precio" \
          else (lambda x: (x["tiempo"], x["precio"]))
    filas.sort(key=key)
    return filas[:k]


# ── Función unificada para la UI ───────────────────────────────────────────────

def optimizar(
    G_opt,
    pedido: dict[int, int],
    criterio: str = "precio",
    presupuesto: float = 0.0,
) -> tuple[list[dict], float]:
    """
    Punto de entrada único para la UI de Streamlit.

    criterio = 'precio'       → Dijkstra (mín costo)
               'tiempo'       → Greedy (mín tiempo)
               'presupuesto'  → Knapsack (máx cobertura en S/)

    Devuelve (lista_de_líneas, saldo_restante).
    saldo_restante solo es relevante para criterio='presupuesto'.
    """
    if criterio == "presupuesto":
        return knapsack_dp(G_opt, pedido, presupuesto)

    resultado_total = []
    for codigo, cantidad in pedido.items():
        if criterio == "precio":
            lineas = dijkstra_precio(G_opt, int(codigo), cantidad)
        else:
            lineas = greedy_tiempo(G_opt, int(codigo), cantidad)

        sku_id = f"SKU_{int(codigo)}"
        desc = G_opt.nodes[sku_id].get("descripcion", str(codigo))[:28] \
               if sku_id in G_opt else str(codigo)
        for ln in lineas:
            ln["codigo"] = int(codigo)
            ln["desc"] = desc
        resultado_total.extend(lineas)

    return resultado_total, 0.0
