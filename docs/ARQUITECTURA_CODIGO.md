# Arquitectura y recorrido del código

## Módulos y límites

`rutas_app/` contiene `Cliente`, `Ruta`, `Pedido`, sus gestores y la carga por lote P2. `fabrica/` contiene `Fabrica`, que coordina inventario, órdenes, avances por estación, calidad y la llamada de despacho a `GestorPedidos`. `fabrica/__main__.py` ofrece una entrada de consola. `datos/` guarda CSV locales; no es una base de datos concurrente.

```text
PED-0101 (P2) ──pedido_id──> OP-0101 (Fabrica)
                              ├── BOM + inventario → retiros
                              ├── EST-01 … EST-06 → avances por unidad
                              └── orden terminada → ruta P2 → en_transito
```

El estado de fabricación es independiente del logístico. `terminada` exige que todas las unidades aprueben EST-06. `en_transito` exige ruta compatible y transición del pedido P2. Una orden puede no tener pedido si produce para inventario.

## Secuencia de PED-0101

1. `Fabrica` carga los CSV y gestores; al iniciar recupera un diario P3 pendiente.
2. `disponibilidad("GAB-400", 20)` multiplica la BOM por el lote y consulta cuatro insumos sin descontarlos.
3. `crear_orden("OP-0101", "PED-0101", "GAB-400", 20)` valida vínculo, producto y cantidad, y guarda `creada`.
4. `validar_orden` pasa a `validada` o `espera_material`. `liberar_orden` revalida, registra retiros y pasa a `liberada`.
5. `procesar_unidad` exige EST-01 a EST-06 en secuencia. EST-03/04/06 admiten rechazo con observación; el rechazo retiene hasta `retrabajar` y repetir la inspección.
6. `terminar_orden` exige 20 unidades aprobadas y empacadas. `despachar` delega a P2 la ruta compatible y el paso a `en_transito`.

## Estados de la orden

| Estado | Siguiente acción admitida |
| --- | --- |
| `creada` | Validar o cancelar antes del retiro. |
| `espera_material` | Revalidar tras corregir existencias o cancelar. |
| `validada` | Liberar o cancelar. |
| `liberada` | Registrar la primera estación. |
| `en_produccion` | Registrar la estación siguiente, retener por rechazo o terminar cuando estén todas las unidades. |
| `retenida_calidad` | Pasar a retrabajo. |
| `retrabajo` | Repetir la inspección pendiente; aprobar o retener de nuevo. |
| `terminada`, `cancelada` | Estados finales de la operación normal. |

## Capacidad y persistencia

`capacidad(cantidad, turno_min=450)` usa **tiempos estándar**, no observados. La primera unidad suma 50 min, el ciclo lo determina EST-03 con 12 min, y para 20 unidades solapadas se estiman `50 + 19 × 12 = 278 min`. El takt del turno supuesto es `450 / 20 = 22.5 min/unidad`. El cálculo ideal excluye paros y retrabajo.

`Fabrica._guardar` conserva en un diario los bytes previos de los CSV afectados, publica temporales y restaura el respaldo si falla. Al iniciar, `_recuperar` atiende un diario pendiente. El mecanismo presupone un solo escritor y solo cubre los archivos P3 incluidos en esa llamada. Los gestores P2 tienen su propia persistencia: asignar ruta y cambiar estado no forman una única transacción con los retiros.
