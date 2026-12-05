# Gabinetes Eléctricos del Bajío · caso académico

Proyecto Python para abrir directamente en VS Code. Integra la base **Rutas del Bajío** del segundo parcial (clientes, rutas, pedidos y carga por lote) con inventario de materia prima, órdenes de producción y control de calidad del caso P3. El código simula registros digitales: no representa fabricación ni mediciones en una planta real.

## Abrir y ejecutar en VS Code

1. Abrir esta carpeta con **File → Open Folder**.
2. Seleccionar Python 3.10 o superior en **Python: Select Interpreter**.
3. Abrir una terminal en la raíz de la carpeta.
4. Ejecutar `python -m fabrica verificar` para consultar materiales, capacidad y puntos de inspección sin modificar archivos.
5. Ejecutar `python -m fabrica demo` para simular la cadena PED-0101 → OP-0101 → retiro de materiales → 20 gabinetes aprobados → ruta. La demostración usa una carpeta temporal y deja `datos/` intacta.
6. Para las pruebas, instalar `pytest` con `python -m pip install pytest` y ejecutar `python -m pytest -q`.

Las dos configuraciones de `.vscode/launch.json` permiten iniciar los comandos con **Run and Debug**. No se requiere una interfaz gráfica ni servicios externos.

## Resultado esperado del caso

| Indicador | Resultado |
|---|---:|
| Material para 20 gabinetes | Suficiente |
| Lámina / tornillos / pintura / cable requeridos | 120 kg / 320 piezas / 10 L / 60 m |
| Pintura posterior al retiro | 70 L (bajo mínimo de 100 L) |
| Primera unidad | 50 min |
| Lote ideal con solapamiento | 278 min |
| Cuello de botella | EST-03, 12 min/unidad |
| Takt supuesto | 450 / 20 = 22.5 min/unidad |
| Inspecciones | EST-03, EST-04, EST-06 |

**Supuestos:** turno de 8 horas con 30 minutos de descanso, una unidad simultánea por estación, transferencia inmediata, sin paros ni retrabajo en el cálculo ideal. El caso solo proporciona tiempos estándar. El programa no calcula una fecha real de entrega porque el caso no especifica hora ni calendario de trabajo.

## Estructura

```text
fabrica/       inventario, órdenes, calidad, capacidad y comandos
rutas_app/     base P2 extraída del cuaderno aportado por el equipo
datos/         CSV del caso y registros de demostración
tests/         86 pruebas de P2 y 7 de integración P1–P3
.vscode/       configuraciones de ejecución
```

Los registros de `CLI-010` y `PED-0101` provienen del caso. **El teléfono, `RUTA-010`, su distancia, tiempo y transportista son datos ficticios añadidos únicamente para mostrar el despacho digital**. El pedido comienza pendiente y sin ruta, tal como indica el caso. No se presenta la ruta ficticia como un dato oficial.

## Reglas de integridad

- `Fabrica.validar_orden` comprueba el pedido y la lista de materiales.
- `Fabrica.liberar_orden` rechaza faltantes y escribe juntos inventario, movimientos y orden. Un diario de recuperación restaura los CSV previos si la escritura falla o se interrumpe.
- El mínimo de stock genera alerta, pero por sí solo no bloquea la orden; el caso no prescribe ese bloqueo.
- `Fabrica.procesar_unidad` exige secuencia EST-01→EST-06. Un rechazo en EST-03, EST-04 o EST-06 retiene la orden hasta `retrabajar` y aprobar nuevamente la etapa.
- `Fabrica.terminar_orden` exige que todas las unidades estén aprobadas y empacadas.
- `Fabrica.despachar` exige orden terminada, pedido vinculado y ruta compatible; utiliza los métodos P2 para asignar ruta y pasar a `en_transito`.

**Límite técnico:** el diario P3 presupone un único proceso escritor. Los gestores originales P2 conservan sus propias reglas de persistencia; su operación de despacho no forma una transacción atómica con los CSV de producción. Para concurrencia o uso real se recomienda una base de datos con transacciones.

El PDF de documentación de Eli y Frida se entrega por separado del repositorio. Este repositorio contiene únicamente el proyecto de Python para VS Code, sus datos de demostración y las pruebas.

## Procedencia

`rutas_app/` y sus cuatro archivos de pruebas se extrajeron del cuaderno del segundo parcial aportado por el equipo. `fabrica/`, los CSV P3, las siete pruebas de integración y esta documentación se añadieron para la entrega final. Los resultados de 93 pruebas aprobadas corresponden a una ejecución local de esta versión; no son una medición de planta.
