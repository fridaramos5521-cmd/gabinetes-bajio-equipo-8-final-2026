# Diccionario de archivos CSV

Todos los CSV tienen encabezado en la primera fila y separador coma. Los ID son texto y funcionan como claves lógicas; CSV no impone relaciones por sí mismo. Los gestores y `Fabrica` verifican referencias al operar.

## Datos P2

| Archivo | Columnas en orden | Identidad y relación |
| --- | --- | --- |
| `clientes.csv` | `clave,nombre,ciudad,telefono` | `clave` única. `pedidos.cliente` debe existir. |
| `rutas.csv` | `clave,origen,destino,distancia,tiempo,transportista` | `clave` única. Origen y destino compatibles con el pedido. |
| `pedidos.csv` | `folio,cliente,producto,cantidad,origen,destino,fecha,situacion,ruta` | `folio` único; `ruta` puede estar vacía mientras el pedido está pendiente. |

PED-0101 solicita 20 GAB-400, sale de Celaya hacia Guanajuato Capital y empieza `pendiente` sin ruta. `RUTA-010`, su distancia, tiempo y transportista son **ficticios** para la demo.

## Inventario y producción P1/P3

| Archivo | Columnas en orden | Regla principal |
| --- | --- | --- |
| `inventario.csv` | `material_id,nombre,unidad,existencia,stock_minimo` | ID único; cantidades no negativas. |
| `lista_materiales.csv` | `producto_id,material_id,cantidad_por_unidad,unidad` | Producto/material único; unidad igual a inventario. |
| `estaciones.csv` | `estacion_id,nombre,secuencia,tiempo_estandar_min,requiere_inspeccion` | Secuencia 1–6; tiempo positivo; inspección `si` o `no`. |
| `ordenes.csv` | `orden_id,pedido_id,producto_id,cantidad,estado` | ID único; `pedido_id` opcional para inventario. |
| `movimientos.csv` | `orden_id,material_id,cantidad,tipo` | Retiro de material al liberar orden. |
| `avances.csv` | `orden_id,unidad,estacion_id,resultado,observaciones` | Una fila por etapa; rechazo con observación. |

## Materiales de PED-0101

| Material | BOM por unidad | Inicial | Para 20 | Saldo calculado |
| --- | ---: | ---: | ---: | ---: |
| Lámina | 6 kg | 450 kg | 120 kg | 330 kg |
| Tornillos | 16 piezas | 12 000 piezas | 320 piezas | 11 680 piezas |
| Pintura | 0.5 L | 80 L | 10 L | 70 L |
| Cable | 3 m | 300 m | 60 m | 240 m |

El mínimo de pintura es 100 L. Los 80 L iniciales están bajo ese mínimo, pero alcanzan para el lote; el mínimo genera alerta. Los saldos son **cálculos académicos**, no inventario observado tras producción física.

`ordenes.csv`, `movimientos.csv` y `avances.csv` empiezan sin registros de la orden. `verificar` no escribe. `demo` copia todos los CSV a un directorio temporal, ejecuta el caso allí y elimina la copia al salir.
