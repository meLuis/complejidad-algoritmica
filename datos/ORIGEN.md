# Origen de los archivos en esta carpeta

## Datos crudos — NO tocar

| Archivo | Descripcion |
|---------|-------------|
| `productos.xlsx` | Catalogo completo de Vidra Plastic (630 productos) |
| `items_compras.xlsx` | Historial real de compras (precios, proveedores, fechas) |
| `proveedores.csv` | 22 proveedores con sede y tiempo de entrega (19 reales + 3 ficticios para cobertura) |

---

## Archivos generados — pipeline canonico

El script **`generar_dataset.py`** (en esta misma carpeta) es el unico punto de entrada
para regenerar los datos. Ejecutar:

```
python datos/generar_dataset.py
```

| Archivo generado | Descripcion |
|-----------------|-------------|
| `catalogo.csv` | 282 productos plasticos extraidos de productos.xlsx |
| `dataset_completo.csv` | 686 filas: asignaciones reales + sinteticas, 2-4 proveedores por SKU |

Los mismos CSVs se copian automaticamente a `streamlit_app/datos/`.

---

## Cadena de dependencia

```
productos.xlsx      ──┐
items_compras.xlsx  ──┤   generar_dataset.py   -->  catalogo.csv
proveedores.csv     ──┘                         -->  dataset_completo.csv
                                                      |
                                              streamlit_app/datos/
                                              (copia automatica)
```

### Logica de asignacion sintetica

Para productos con menos de 2 proveedores reales, `generar_dataset.py` asigna
proveedores adicionales con precios sinteticos (rango por tipo de producto) y stock
aleatorio (seed=42). Cuotas de mercado controladas: ENVIPLAST <= 25%.

---

## Notebooks de exploracion (no regeneran datos)

| Notebook | Contenido |
|----------|-----------|
| `01_limpieza/` | Limpieza y filtrado de productos.xlsx; justifica los 282 plasticos |
| `02_grafo_atributos/` | Construccion y visualizacion de G_attr (BFS textual) |
| `03_grafo_proveedores/` | Analisis de red de proveedores |
| `04_grafo_estructura/` | Estructura del grafo de datos; exploracion sintética |
| `06_grafo_sku_proveedor/` | G_opt: grafo bipartito SKU->Proveedor; ejemplos de Dijkstra/Knapsack |
| `07_grafo_completo/` | G_hist: 2779 nodos (TB1); BFS/DFS sobre historial real |
