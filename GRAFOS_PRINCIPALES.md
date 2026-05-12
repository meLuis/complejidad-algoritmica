# Grafos principales — Vidra Plastic

---

## G_attr — Grafo de Atributos de Productos

**Notebook:** `02_grafo_atributos/02_grafo_atributos.ipynb`
**Imagen:** `02_grafo_atributos/02_grafo_atributos.png`

### Estructura

Grafo **multipartite de 10 capas**. Cada nodo representa un valor de atributo;
cada arista existe porque al menos un producto real conecta esos dos atributos
consecutivos.

```
tipo → subtipo → uso → familia → material → color → volumen(ml) → boca(mm) → cierre → notas
```

| Elemento | Cantidad |
|---|---|
| Nodos (valores de atributo) | 63 |
| Aristas (conexiones entre atributos) | 124 |
| Productos modelados | 85 (catálogo filtrado por el notebook 01) |

Cada arista guarda la lista de `codigos` de productos que la atraviesan.
Las aristas más gruesas en la visualización indican más productos en común.

### Utilidad

**Motor de búsqueda por texto libre.** El usuario escribe una descripción parcial
(ej. "frasco pet transparente 100ml") y el grafo encuentra los productos más
probables sin necesidad de conocer los campos exactos.

Flujo de búsqueda:

1. `extraer_atributos_query(query)` parsea el texto y detecta atributos reconocibles.
2. Los nodos del grafo que coinciden con esos atributos se convierten en **semillas**.
3. **BFS O(V+E)** recorre el grafo desde las semillas. Los nodos más cercanos reciben
   mayor peso (decaimiento por distancia: 5, 4, 3, 2, 1).
4. Cada producto acumula puntos por cada arista BFS que lo contiene.
5. Un **multiplicador por cobertura** premia a los productos que tocan más semillas.
6. Variante `bfs_ponderado`: multiplica el puntaje BFS por la **frecuencia histórica
   de compra** del producto, subiendo al tope los artículos más pedidos realmente.

### Algoritmos

| Algoritmo | Complejidad | Uso en G_attr |
|---|---|---|
| BFS | O(V+E) | Traversal desde semillas de atributos |
| Filtro post-BFS | O(resultados) | Exactitud en campos numéricos (ml, mm) |

### Limitaciones

- Cubre solo los 85 productos del catálogo inicial (no los 282 del dataset completo).
- El parser de texto extrae atributos por regex; palabras no reconocidas son ignoradas.

---

## G_opt — Grafo de Optimización SKU×Proveedor

**Notebook:** `06_grafo_sku_proveedor/06_grafo_sku_proveedor.ipynb`
**Imágenes:** `06_grafo_sku_proveedor/G_opt_completo.png`, `grafos/sku_*.png`, `grafos/opt_*.png`

### Estructura

Grafo **bipartite** con dos capas de nodos:

```
[SKU_codigo]  ───(precio, tiempo, stock)───  [PROV_nombre_sede]
```

| Elemento | Cantidad |
|---|---|
| Nodos SKU (productos) | hasta 282 |
| Nodos Proveedor (sedes) | 31 sedes de 16 empresas |
| Aristas (relaciones SKU×sede) | 503 (dataset_completo.csv) |

Cada arista tiene tres atributos métricos:
- `precio` — precio unitario en soles
- `tiempo` — tiempo de entrega en días
- `stock` — unidades disponibles en esa sede

### Utilidad

**Motor de optimización de compras.** El usuario especifica un pedido
(`{codigo: cantidad}`) y una restricción, y el sistema asigna óptimamente
cada SKU a su mejor proveedor.

Tres modos de restricción:

| Restricción | Algoritmo | Objetivo |
|---|---|---|
| `precio` | Dijkstra | Minimizar costo total del pedido |
| `tiempo` | Greedy | Minimizar tiempo máximo de entrega |
| `presupuesto` | Greedy Knapsack | Maximizar unidades compradas sin superar un tope |

El grafo es también la **base visual** de la app Streamlit:
- `grafo_sku(codigo)` → subgrafo bipartite de 1 SKU con todos sus proveedores.
- `visualizar_plan(plan)` → grafo con las aristas elegidas resaltadas en verde.

### Algoritmos

| Algoritmo | Complejidad | Uso en G_opt |
|---|---|---|
| Dijkstra | O((V+E) log V) | Camino mínimo por precio sobre el bipartite |
| Greedy tiempo | O(n log n) | Ordenar proveedores por tiempo, asignar primero |
| Greedy Knapsack | O(n log n) | Maximizar compra dentro de presupuesto fijo |

El split automático de stock cubre el caso donde un proveedor no tiene suficiente
stock y se divide el pedido entre dos o más sedes.

---

## G_hist — Grafo de Historial de Transacciones

**Notebook:** `07_grafo_completo/07_grafo_completo.ipynb`
**Imágenes:** `07_grafo_completo/G_hist_muestra.png`, `07_grafo_completo/G_hist_enviplast.png`

### Estructura

Grafo de **conocimiento heterogéneo** (knowledge graph) con 4 tipos de nodos:

```
ITEM_i ──→ PROD_codigo      (relación: pertenece)
ITEM_i ──→ PROV_nombre      (relación: comprado_a)
ITEM_i ──→ DATE_fecha        (relación: en_fecha)
```

| Tipo de nodo | Cantidad | Descripción |
|---|---|---|
| `ITEM_i` | ~1 907 | Una línea de la factura de compra |
| `PROD_codigo` | ~566 | Código de producto único |
| `PROV_nombre` | ~30 | Nombre de proveedor único en el historial |
| `DATE_fecha` | ~276 | Fecha de emisión única |
| **Total** | **≥ 2 779** | Supera el requisito del curso (1 500 nodos) |

Cada `ITEM_i` es el nodo central que une producto + proveedor + fecha en una
sola transacción. El grafo tiene ~3 200 aristas en total.

### Utilidad

**Análisis del historial real de compras de Vidra Plastic.** A diferencia de
G_opt (que modela el catálogo posible), G_hist modela lo que *realmente ocurrió*.

Consultas que habilita:

- **¿Qué productos compró Vidra a ENVIPLAST?** → BFS desde el nodo proveedor,
  distancia 2 (proveedor → item → producto).
- **¿Qué proveedores vendieron el producto 5007?** → BFS inverso desde el nodo
  producto, distancia 2.
- **¿Cuál es la cadena completa de compras de un proveedor?** → DFS desde ese nodo.
- **¿Quiénes son los proveedores más activos?** → Análisis de grado (mayor grado
  = más ítems comprados).
- **¿Qué productos se compran más?** → Grado de nodos PROD o suma de cantidades
  por BFS.

El historial también alimenta la app Streamlit a través de `motor/historico.py`.

### Algoritmos

| Algoritmo | Complejidad | Uso en G_hist |
|---|---|---|
| BFS | O(V+E) | Vecindad producto↔proveedor, consultas directas e inversas |
| DFS iterativo | O(V+E) | Recorrido completo de cadena de compras desde un nodo |
| Análisis de grado | O(V+E) | Ranking de proveedores y productos más activos |

### Nota sobre la visualización

`G_hist_muestra.png` muestra una **muestra aleatoria** de 100 transacciones,
no el grafo completo. Solo los proveedores que aparecen en esas transacciones
tienen nodo visible, y los labels se truncan a 15 caracteres. El grafo completo
tiene ~30 nombres de proveedor únicos en el historial (distinto de los 16
proveedores-empresa del catálogo, porque el historial registra nombres por sede
y puede tener variaciones de nombre).

---

## Comparativa de los 3 grafos

| | G_attr | G_opt | G_hist |
|---|---|---|---|
| **Tipo** | Multipartite 10 capas | Bipartite 2 capas | Knowledge graph 4 tipos |
| **Nodos** | 63 (valores de atributo) | ~313 (SKU + sedes) | ~2 779 (items + prod + prov + fecha) |
| **Aristas** | 124 | 503 | ~3 200 |
| **Dato fuente** | `catalogo.csv` | `dataset_completo.csv` | `items_compras.xlsx` |
| **Pregunta que responde** | ¿Qué producto busca el cliente? | ¿A quién comprarle? | ¿Qué compró Vidra históricamente? |
| **Algoritmos** | BFS + filtro exacto | Dijkstra, Greedy, Knapsack | BFS, DFS, análisis de grado |
| **Usado en app** | Búsqueda Streamlit | Motor de optimización | Panel de historial |
