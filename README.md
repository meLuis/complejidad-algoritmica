# Vidra Plastic — Motor de Optimización de Compras

Proyecto universitario UPC. Sistema de recomendación de proveedores para Vidra Plastic,
una empresa peruana que compra envases plásticos a 16+ proveedores.

## Descripción

El usuario describe lo que necesita en texto libre ("frasco PET 100ml, 500 unidades,
presupuesto S/300") y el sistema recomienda la asignación óptima SKU→Proveedor
usando tres grafos y tres algoritmos de optimización.

### Algoritmos implementados

| Algoritmo | Complejidad | Criterio |
|-----------|-------------|----------|
| **BFS** sobre G_attr | O(V+E) | Búsqueda por texto libre |
| **Dijkstra** sobre G_opt | O((V+E) log V) | Minimizar precio total |
| **Greedy** sobre G_opt | O(n log n) | Minimizar tiempo de entrega |
| **Knapsack DP** sobre G_opt | O(n·W) — fallback greedy O(n log n) | Maximizar compra con presupuesto fijo |

### Grafos

| Grafo | Tipo | Nodos | Aristas |
|-------|------|-------|---------|
| **G_attr** | Multipartite no dirigido | 87 atributos | 230 |
| **G_opt** | Bipartite dirigido ponderado | 275 SKUs + 22 proveedores | 676 |
| **G_hist** | Knowledge graph no dirigido | 2,779 | ~5,000+ |

## Requisitos

```bash
pip install streamlit networkx pandas matplotlib openpyxl
```

O con requirements.txt (si existe):
```bash
pip install -r requirements.txt
```

Python 3.10+

## Ejecutar la app Streamlit

```bash
cd streamlit_app
streamlit run app.py
```

La app abre en `http://localhost:8501`. Usar el **Modo Express**: escribir en lenguaje
natural lo que se necesita comprar.

## Estructura del proyecto

```
Proyecto_Complejidad_Algorítmica_UPC/
│
├── datos/                          # Datos fuente (no incluidos en repo)
│   ├── productos.xlsx              # Catálogo Vidra Plastic (630 productos)
│   ├── items_compras.xlsx          # Historial de compras (~4,000 líneas)
│   ├── catalogo.csv                # 275 productos plásticos × 12 columnas
│   ├── dataset_completo.csv        # 676 filas SKU×Proveedor (real+sintético)
│   ├── proveedores.csv             # 16 proveedores con geo y tiempos
│   └── generar_dataset.py          # Genera catalogo.csv y dataset_completo.csv
│
├── 01_limpieza/                    # NB01: limpieza y normalización (→ 275 productos)
├── 02_grafo_atributos/             # NB02: G_attr multipartite + BFS educativo
├── 03_grafo_proveedores/           # NB03: análisis de proveedores
├── 04_grafo_estructura/            # NB04: grafo de 14 capas producto×geografía
├── 05_grafo_dataset/               # NB05: integración de los 3 grafos + demo pipeline
├── 06_grafo_sku_proveedor/         # NB06: G_opt + Dijkstra/Greedy/Knapsack
├── 07_grafo_completo/              # NB07: G_hist knowledge graph histórico
│
└── streamlit_app/                  # App interactiva
    ├── app.py                      # UI Streamlit (Modo Express + Modo Manual)
    ├── datos/                      # Copia espejo de datos/
    └── motor/
        ├── datos.py                # Carga CSVs y construye G_attr, G_opt, G_hist
        ├── bfs.py                  # Parser + BFS sobre G_attr
        ├── optimizacion.py         # Dijkstra, Greedy, Knapsack DP
        └── historico.py            # Análisis BFS sobre G_hist
```

## Ejecutar los notebooks

Abrir Jupyter Lab/Notebook en la raíz del proyecto y ejecutar en orden:

```
01 → 02 → 03 → 04 → 05 → 06 → 07
```

> **Nota:** Los archivos `.xlsx` en `datos/` son necesarios para NB01 y NB04.
> `datos/catalogo.csv` y `datos/dataset_completo.csv` son los archivos intermedios
> generados — no modificar manualmente.

## Regenerar los datos desde cero

```bash
python datos/generar_dataset.py
```

Esto regenera `catalogo.csv` y `dataset_completo.csv` desde `productos.xlsx` e
`items_compras.xlsx`, y los copia a `streamlit_app/datos/`.

## Contexto del proyecto

- **Empresa:** Vidra Plastic (Lima, Perú) — proveedora de envases plásticos
- **Problema:** 275 SKUs × 16+ proveedores → decisión de compra compleja
- **Solución:** Motor de grafos que optimiza la asignación según criterio del comprador
- **Datos reales:** historial de compras 2022-2024 de Vidra Plastic
- **Datos sintéticos:** proveedores adicionales generados para garantizar 2+ opciones por SKU
