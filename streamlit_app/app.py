"""
App Streamlit — Vidra Plastic: Sistema de Inteligencia de Compras

Pestañas
--------
1. Modo Express  → escribe lo que necesitas en lenguaje natural → plan directo
2. Modo Manual   → buscador + carrito + criterio → plan de compra
3. Historial     → análisis histórico de un SKU (precios, frecuencia, co-compras)
"""

import streamlit as st
import pandas as pd

from motor.datos        import cargar_datos, construir_G_attr, construir_G_opt, construir_G_hist
from motor.bfs          import extraer_intent_completo, bfs_busqueda
from motor.optimizacion import optimizar, k_mejores
from motor.historico    import (
    precio_historico, frecuencia_compra,
    proveedores_usados, co_compras, dependencia_proveedor,
)

# ── Configuración ──────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Vidra Plastic — Compras inteligentes",
    page_icon="🧴",
    layout="wide",
)

# ── Carga (cacheado, una vez por sesión) ───────────────────────────────────────

df_catalogo, df_proveedores, df_opt_raw = cargar_datos()
G_attr = construir_G_attr()
G_opt  = construir_G_opt()
G_hist = construir_G_hist()

# ── Helpers ────────────────────────────────────────────────────────────────────

def _desc(codigo: int) -> str:
    fila = df_catalogo[df_catalogo["codigo"] == codigo]
    return fila.iloc[0]["descripcion_original"][:50] if not fila.empty else str(codigo)


def _mostrar_plan(plan: list[dict], saldo: float, criterio: str):
    lineas_ok  = [x for x in plan if x.get("proveedor") != "__FALTA__"]
    lineas_err = [x for x in plan if x.get("proveedor") == "__FALTA__"]

    if lineas_err:
        faltantes = {x.get("codigo", "?"): x["unidades"] for x in lineas_err}
        st.warning(f"Stock insuficiente para: {faltantes}")

    if not lineas_ok:
        st.info("No se generaron líneas de compra con los parámetros indicados.")
        return

    total_s  = sum(x["subtotal"] for x in lineas_ok)
    max_dias = max(x["tiempo"] for x in lineas_ok)
    n_provs  = len({x["proveedor"] for x in lineas_ok})

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Costo total",     f"S/ {total_s:,.2f}")
    m2.metric("Entrega máxima",  f"{max_dias} días")
    m3.metric("Proveedores",     n_provs)
    if criterio == "presupuesto":
        m4.metric("Saldo restante", f"S/ {saldo:,.2f}")

    df_plan = pd.DataFrame(lineas_ok)
    cols = [c for c in ["codigo","desc","proveedor","precio","tiempo","unidades","subtotal"]
            if c in df_plan.columns]
    df_plan = df_plan[cols].rename(columns={
        "codigo":"SKU","desc":"Descripción","proveedor":"Proveedor",
        "precio":"S/unit","tiempo":"Días","unidades":"Unidades","subtotal":"Subtotal S/",
    })
    st.dataframe(
        df_plan.style.format({"S/unit":"{:.2f}","Subtotal S/":"{:,.2f}"}),
        use_container_width=True, hide_index=True,
    )

    st.markdown("**Alternativas por SKU** (si un proveedor falla):")
    codigos_plan = list({x.get("codigo") for x in lineas_ok if "codigo" in x})
    for cod in codigos_plan:
        with st.expander(f"SKU {cod} — {_desc(cod)}"):
            alts = k_mejores(G_opt, cod, 1, k=4, criterio="precio")
            if alts:
                df_a = pd.DataFrame(alts).rename(columns={
                    "proveedor":"Proveedor","precio":"S/unit",
                    "tiempo":"Días","stock":"Stock","cubre":"¿Cubre?",
                })
                df_a["¿Cubre?"] = df_a.get("¿Cubre?", "").map(
                    lambda x: "✅" if x is True else ("⚠️" if x is False else x)
                )
                cols_a = [c for c in ["Proveedor","S/unit","Días","Stock"] if c in df_a.columns]
                st.dataframe(df_a[cols_a].style.format({"S/unit":"{:.2f}"}),
                             use_container_width=True, hide_index=True)


# ── Navegación ─────────────────────────────────────────────────────────────────

st.title("🧴 Vidra Plastic — Compras inteligentes")

tab_express, tab_manual, tab_hist = st.tabs([
    "💬 Modo Express", "🔍 Modo Manual", "📊 Historial"
])

# ══════════════════════════════════════════════════════════════════════════════
# PESTAÑA 1: MODO EXPRESS
# ══════════════════════════════════════════════════════════════════════════════

with tab_express:
    st.subheader("Describe tu necesidad en lenguaje natural")
    st.caption(
        "Escribe qué producto necesitas, en qué cantidad y con qué restricciones. "
        "El sistema entiende urgencia, presupuesto y tiempo límite."
    )

    col_q, col_btn = st.columns([5, 1])
    with col_q:
        texto_express = st.text_input(
            "Consulta",
            placeholder="Ej: estoy apurado, necesito 2000 frascos PET 100ml, tengo S/800",
            label_visibility="collapsed",
            key="express_input",
        )
    with col_btn:
        ok_express = st.button("Generar plan", type="primary",
                               use_container_width=True, key="btn_express")

    if ok_express and texto_express.strip():
        intent = extraer_intent_completo(texto_express)
        at     = intent["atributos"]

        # Mostrar resumen de lo que entendió
        resumen_parts = []
        if at.get("tipo_producto"):  resumen_parts.append(at["tipo_producto"])
        if at.get("material_principal"): resumen_parts.append(at["material_principal"])
        if at.get("color"):          resumen_parts.append(at["color"])
        if at.get("volumen_ml"):     resumen_parts.append(f"{at['volumen_ml']}ml")
        if intent["urgente"]:        resumen_parts.append("**urgente**")
        if intent["presupuesto"]:    resumen_parts.append(f"S/{intent['presupuesto']:.0f} presupuesto")
        if intent["cantidad"]:       resumen_parts.append(f"{intent['cantidad']:,} u")
        if intent["tiempo_max"]:     resumen_parts.append(f"máx {intent['tiempo_max']} días")

        if resumen_parts:
            st.info(f"Entendí: {' · '.join(resumen_parts)}  —  criterio: **{intent['criterio']}**")
        else:
            st.warning("No pude identificar el producto. Intenta ser más específico (tipo, material, volumen).")
            st.stop()

        if not at:
            st.stop()

        with st.spinner("Buscando productos con BFS..."):
            resultados = bfs_busqueda(texto_express, G_attr, df_catalogo, k=6)

        if not resultados:
            st.warning("No encontré productos que coincidan. Intenta con otras palabras clave.")
            st.stop()

        top_resultado = resultados[0]
        cod_top = int(top_resultado["codigo"])
        cantidad = intent["cantidad"] or 1000

        pedido = {cod_top: cantidad}

        with st.spinner(f"Optimizando ({intent['criterio']})..."):
            plan, saldo = optimizar(
                G_opt,
                pedido,
                criterio=intent["criterio"],
                presupuesto=intent["presupuesto"] or 0.0,
            )

        st.markdown("---")
        st.subheader("📋 Plan de compra")
        _mostrar_plan(plan, saldo, intent["criterio"])


# ══════════════════════════════════════════════════════════════════════════════
# PESTAÑA 2: MODO MANUAL
# ══════════════════════════════════════════════════════════════════════════════

with tab_manual:
    if "resultados_bfs" not in st.session_state:
        st.session_state.resultados_bfs = []
    if "pedido" not in st.session_state:
        st.session_state.pedido = {}

    # ── Buscador ──────────────────────────────────────────────────────────────
    st.subheader("🔍 Buscar producto")
    col_i, col_b = st.columns([5, 1])
    with col_i:
        query = st.text_input("Buscar", placeholder="frasco PET transparente 100ml",
                              label_visibility="collapsed", key="manual_query")
    with col_b:
        if st.button("Buscar", use_container_width=True, key="btn_manual_buscar"):
            if query.strip():
                st.session_state.resultados_bfs = bfs_busqueda(query, G_attr, df_catalogo, k=12)

    if st.session_state.resultados_bfs:
        st.caption(f"{len(st.session_state.resultados_bfs)} productos encontrados")
        cols_h = st.columns([0.5, 1.5, 5, 2, 2, 1.5])
        for lbl, col in zip(["Sel.","Cód.","Descripción","Tipo","Material","Relev."], cols_h):
            col.markdown(f"**{lbl}**")

        for res in st.session_state.resultados_bfs:
            cod  = int(res["codigo"])
            cols = st.columns([0.5, 1.5, 5, 2, 2, 1.5])
            ya   = cod in st.session_state.pedido
            if cols[0].checkbox("", value=ya, key=f"chk_{cod}"):
                if cod not in st.session_state.pedido:
                    st.session_state.pedido[cod] = 1000
            else:
                st.session_state.pedido.pop(cod, None)
            cols[1].write(cod)
            cols[2].write(str(res.get("descripcion_original",""))[:55])
            cols[3].write(str(res.get("tipo_producto","")))
            cols[4].write(str(res.get("material_principal","")))
            cols[5].write(f"{res.get('relevancia',0):.1f}")

    # ── Pedido ────────────────────────────────────────────────────────────────
    if st.session_state.pedido:
        st.markdown("---")
        st.subheader("🛒 Mi pedido")
        for cod in list(st.session_state.pedido):
            c1, c2, c3 = st.columns([4, 2, 1])
            c1.write(f"**{cod}** — {_desc(cod)}")
            qty = c2.number_input("u", min_value=1, max_value=500_000,
                                  value=st.session_state.pedido.get(cod, 1000),
                                  step=500, key=f"qty_{cod}", label_visibility="collapsed")
            st.session_state.pedido[cod] = qty
            if c3.button("✕", key=f"del_{cod}"):
                del st.session_state.pedido[cod]
                st.rerun()

        st.markdown("**Criterio:**")
        criterio_m = st.radio("Criterio", ["precio","tiempo","presupuesto"],
                              format_func=lambda x: {
                                  "precio":      "💰 Menor precio (Dijkstra)",
                                  "tiempo":      "⚡ Menor tiempo (Greedy)",
                                  "presupuesto": "🎯 Dentro de presupuesto (Knapsack DP)",
                              }[x],
                              horizontal=True, label_visibility="collapsed", key="criterio_m")

        ppto_m = 0.0
        if criterio_m == "presupuesto":
            ppto_m = st.number_input("Presupuesto (S/)", min_value=1.0,
                                     value=500.0, step=50.0, key="ppto_m")

        if st.button("Generar plan", type="primary", use_container_width=True, key="btn_generar"):
            plan_m, saldo_m = optimizar(G_opt, st.session_state.pedido,
                                        criterio=criterio_m, presupuesto=ppto_m)
            st.session_state["plan_m"]  = plan_m
            st.session_state["saldo_m"] = saldo_m
            st.session_state["crit_m"]  = criterio_m

    if st.session_state.get("plan_m"):
        st.markdown("---")
        st.subheader("📋 Plan óptimo")
        _mostrar_plan(st.session_state["plan_m"],
                      st.session_state.get("saldo_m", 0.0),
                      st.session_state.get("crit_m", "precio"))


# ══════════════════════════════════════════════════════════════════════════════
# PESTAÑA 3: HISTORIAL
# ══════════════════════════════════════════════════════════════════════════════

with tab_hist:
    st.subheader("📊 Inteligencia histórica de compras")
    st.caption(
        "Análisis sobre el grafo de transacciones G_hist "
        f"({G_hist.number_of_nodes():,} nodos · {G_hist.number_of_edges():,} aristas). "
        "BFS O(V+E) sobre historial real de Vidra Plastic."
    )

    col_sel, col_dep = st.columns([3, 2])

    with col_sel:
        # Selector de SKU
        opciones_sku = sorted(df_catalogo["codigo"].unique())
        sku_sel = st.selectbox(
            "Selecciona un SKU",
            opciones_sku,
            format_func=lambda c: f"{c} — {_desc(c)}",
            key="hist_sku",
        )

        if sku_sel:
            h  = precio_historico(G_hist, sku_sel)
            fr = frecuencia_compra(G_hist, sku_sel)
            pv = proveedores_usados(G_hist, sku_sel)
            cc = co_compras(G_hist, sku_sel, top_k=6)

            if not h:
                st.info(f"SKU {sku_sel} no tiene transacciones históricas registradas.")
            else:
                st.markdown(f"#### SKU {sku_sel} — {_desc(sku_sel)}")

                p1, p2, p3 = st.columns(3)
                p1.metric("Precio mín pagado", f"S/ {h['min']:.3f}")
                p2.metric("Precio máx pagado", f"S/ {h['max']:.3f}")
                p3.metric("Precio promedio",   f"S/ {h['avg']:.3f}")

                q1, q2 = st.columns(2)
                q1.metric("Total compras", fr["total_compras"])
                intv = fr["intervalo_promedio_dias"]
                q2.metric("Intervalo promedio",
                          f"{intv:.0f} días" if intv else "N/A")

                st.caption(f"Última compra registrada: {h['ultima_fecha']}")

                # Proveedores históricos
                if pv:
                    st.markdown("**Proveedores históricos:**")
                    df_pv = pd.DataFrame(pv).rename(columns={
                        "proveedor":"Proveedor","n_compras":"# Compras","precio_avg":"S/ promedio pagado"
                    })
                    st.dataframe(df_pv.style.format({"S/ promedio pagado":"{:.3f}"}),
                                 use_container_width=True, hide_index=True)

                # Co-compras
                if cc:
                    st.markdown("**Comprado junto con:**")
                    df_cc = pd.DataFrame(cc).rename(columns={
                        "codigo":"SKU","descripcion":"Descripción","co_ocurrencias":"Veces juntos"
                    })
                    st.dataframe(df_cc, use_container_width=True, hide_index=True)

    with col_dep:
        # Análisis de dependencia de proveedores
        st.markdown("#### Dependencia de proveedores")
        st.caption("% de compras plásticas que concentra cada proveedor")

        provs_hist = sorted(set(
            G_hist.nodes[n]["nombre"]
            for n in G_hist.nodes
            if G_hist.nodes[n].get("tipo") == "proveedor"
        ))
        prov_dep = st.selectbox("Proveedor", provs_hist, key="dep_prov")
        if prov_dep:
            dep = dependencia_proveedor(G_hist, prov_dep)
            if dep:
                st.metric("Concentración",
                          f"{dep['porcentaje']}%",
                          f"{dep['n_compras_prov']} / {dep['n_compras_total']} compras")
                if dep["porcentaje"] >= 30:
                    st.error("⚠️ Dependencia crítica: más del 30% del volumen en un solo proveedor.")
                elif dep["porcentaje"] >= 15:
                    st.warning("Dependencia moderada.")
                else:
                    st.success("Dependencia baja.")
                st.caption(f"Productos que nos vende: {len(dep['productos'])}")
                st.write(", ".join(dep["productos"][:20]))

# ── Footer ─────────────────────────────────────────────────────────────────────

st.markdown("---")
st.caption(
    f"G_attr: {G_attr.number_of_nodes()} nodos · {G_attr.number_of_edges()} aristas  |  "
    f"G_opt: {G_opt.number_of_nodes()} nodos · {G_opt.number_of_edges()} aristas  |  "
    f"G_hist: {G_hist.number_of_nodes()} nodos · {G_hist.number_of_edges()} aristas"
)
