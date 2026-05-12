"""
Carga los CSVs y construye los tres grafos que usa toda la app.
Decorado con @st.cache_resource para que solo se ejecute una vez por sesión.

Grafos:
  G_attr  — multipartite de atributos, para búsqueda BFS por texto
  G_opt   — bipartite SKU→Proveedor, para Dijkstra/Greedy/Knapsack
  G_hist  — knowledge graph de transacciones históricas, para análisis
"""

import unicodedata
import re
from pathlib import Path

import pandas as pd
import networkx as nx
import streamlit as st

_DATOS      = Path(__file__).parent.parent / "datos"
_ITEMS_XLSX = Path(__file__).parent.parent.parent / "datos" / "items_compras.xlsx"

CAPAS_ATTR = [
    "tipo_producto", "subtipo", "uso_categoria", "familia_material",
    "material_principal", "color", "volumen_ml", "tam_boca_mm",
    "tipo_cierre", "notas",
]


# ── Carga de datos ─────────────────────────────────────────────────────────────

@st.cache_resource
def cargar_datos():
    """Devuelve (df_catalogo, df_proveedores, df_opt)."""
    df_cat = pd.read_csv(_DATOS / "catalogo.csv", encoding="utf-8-sig")
    df_prov = pd.read_csv(_DATOS / "proveedores.csv", encoding="utf-8-sig")

    df_raw = pd.read_csv(_DATOS / "dataset_completo.csv", encoding="utf-8-sig")
    df_opt = (
        df_raw.groupby(["codigo", "descripcion_original", "proveedor"])
        .agg(
            precio=("precio_unitario", "min"),
            tiempo=("tiempo_entrega_dias", "min"),
            stock=("stock", "sum"),
        )
        .reset_index()
    )

    for col in ("volumen_ml", "tam_boca_mm"):
        if col in df_cat.columns:
            df_cat[col] = pd.to_numeric(df_cat[col], errors="coerce").astype("Int64")

    return df_cat, df_prov, df_opt


# ── Grafo de atributos G_attr ──────────────────────────────────────────────────

@st.cache_resource
def construir_G_attr():
    """
    nx.Graph multipartite donde cada nodo es un valor de atributo.
    Las aristas existen porque al menos un producto conecta esos dos atributos.
    Usado por BFS para búsqueda de texto libre.
    """
    df_cat, _, _ = cargar_datos()

    INDICE = {c: i for i, c in enumerate(CAPAS_ATTR)}
    G = nx.Graph()

    for capa in CAPAS_ATTR:
        if capa not in df_cat.columns:
            continue
        for val in df_cat[capa].dropna().unique():
            sv = str(val).strip()
            if sv not in ("", "nan", "None", "<NA>"):
                G.add_node(
                    f"{capa}::{sv}",
                    subset=INDICE[capa],
                    capa=capa,
                    valor=sv,
                )

    for _, row in df_cat.iterrows():
        codigo = int(row["codigo"])
        ruta = []
        for capa in CAPAS_ATTR:
            if capa not in df_cat.columns:
                continue
            val = row[capa]
            if pd.notna(val) and str(val).strip() not in ("", "nan", "None", "<NA>"):
                ruta.append((capa, str(val).strip()))

        for i in range(len(ruta) - 1):
            ca, va = ruta[i]
            cb, vb = ruta[i + 1]
            na = f"{ca}::{va}"
            nb = f"{cb}::{vb}"
            if G.has_edge(na, nb):
                if codigo not in G[na][nb]["codigos"]:
                    G[na][nb]["codigos"].append(codigo)
            else:
                G.add_edge(na, nb, codigos=[codigo])

    return G


# ── Grafo histórico G_hist ─────────────────────────────────────────────────────

@st.cache_resource
def construir_G_hist():
    """
    Knowledge graph de transacciones históricas filtrado a los productos del catálogo (282).

    Nodos
    -----
    ITEM_{i}        : línea de factura — attrs: precio, cantidad, fecha
    PROD_{codigo}   : producto del catálogo
    PROV_{nombre}   : proveedor histórico
    DATE_{fecha}    : fecha de emisión
    FAC_{serie}_{n} : factura completa (permite detectar co-compras)

    Aristas
    -------
    ITEM → PROD  (peso = precio_unitario pagado)
    ITEM → PROV  (peso = precio_unitario pagado)
    ITEM → DATE
    ITEM → FAC

    Uso
    ---
    BFS desde PROD_X → todos los ITEM vecinos → precios históricos pagados
    BFS desde PROV_X → todos los ITEM vecinos → productos que nos vende
    PROD → ITEM → FAC → ITEM_otros → PROD_otros  →  co-compras
    """
    df_cat, _, _ = cargar_datos()
    codigos_cat = set(df_cat["codigo"].astype(str).str.strip())

    df = pd.read_excel(_ITEMS_XLSX)
    df.columns = [
        "fecha", "serie", "numero", "doc_entidad", "proveedor", "moneda",
        "tipo_cambio", "unidad", "codigo", "descripcion", "cantidad",
        "valor_unitario", "precio_unitario", "descuento", "subtotal",
        "tipo_igv", "igv", "tipo_isc", "isc", "total",
    ]
    df["codigo"]          = df["codigo"].astype(str).str.strip()
    df["proveedor"]       = df["proveedor"].astype(str).str.strip()
    df["fecha"]           = df["fecha"].astype(str).str.strip()
    df["precio_unitario"] = pd.to_numeric(df["precio_unitario"], errors="coerce").fillna(0.0)
    df["cantidad"]        = pd.to_numeric(df["cantidad"], errors="coerce").fillna(0.0)
    df["serie"]           = df["serie"].astype(str).str.strip()
    df["numero"]          = df["numero"].astype(str).str.strip()

    # Filtrar a los productos del catálogo (282 plásticos)
    df = df[df["codigo"].isin(codigos_cat)].reset_index(drop=True)

    G = nx.Graph()

    for i, row in df.iterrows():
        item_id = f"ITEM_{i}"
        prod_id = f"PROD_{row['codigo']}"
        prov_id = f"PROV_{row['proveedor']}"
        date_id = f"DATE_{row['fecha']}"
        fac_id  = f"FAC_{row['serie']}_{row['numero']}"

        precio  = float(row["precio_unitario"])
        cant    = float(row["cantidad"])

        G.add_node(item_id, tipo="item",
                   codigo=row["codigo"], precio=precio, cantidad=cant, fecha=row["fecha"])
        G.add_node(prod_id, tipo="producto",
                   codigo=row["codigo"],
                   descripcion=str(row["descripcion"])[:60])
        G.add_node(prov_id, tipo="proveedor", nombre=row["proveedor"])
        G.add_node(date_id, tipo="fecha",     fecha=row["fecha"])
        G.add_node(fac_id,  tipo="factura",
                   serie=row["serie"], numero=row["numero"])

        G.add_edge(item_id, prod_id, peso=precio)
        G.add_edge(item_id, prov_id, peso=precio)
        G.add_edge(item_id, date_id, peso=1.0)
        G.add_edge(item_id, fac_id,  peso=1.0)

    return G


# ── Grafo bipartite G_opt ──────────────────────────────────────────────────────

@st.cache_resource
def construir_G_opt():
    """
    nx.DiGraph bipartite dirigido SKU → Proveedor.
    Cada arista tiene atributos: precio, tiempo, stock.
    Usado por Dijkstra, Greedy y Knapsack.

    Nodos SKU   : 'SKU_5007', 'SKU_5013', ...
    Nodos Prov  : 'PROV_ENVIPLAST E.I.R.L.', ...
    """
    _, _, df_opt = cargar_datos()

    G = nx.DiGraph()

    for _, row in df_opt.iterrows():
        cod = int(row["codigo"])
        sku_id = f"SKU_{cod}"
        prov_id = f"PROV_{row['proveedor']}"

        if sku_id not in G:
            G.add_node(sku_id, tipo="sku", codigo=cod,
                       descripcion=row["descripcion_original"])
        if prov_id not in G:
            G.add_node(prov_id, tipo="proveedor", nombre=row["proveedor"])

        G.add_edge(
            sku_id,
            prov_id,
            precio=float(row["precio"]),
            tiempo=int(row["tiempo"]),
            stock=int(row["stock"]),
        )

    return G
