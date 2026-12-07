# Gabinetes Eléctricos del Bajío

Proyecto académico en Python para VS Code. Integra clientes, rutas y pedidos del segundo parcial con inventario de materiales, órdenes de producción y calidad. Los registros representan una **simulación digital** de PED-0101: no se fabrican gabinetes ni se miden tiempos en planta.

## Inicio rápido

Abre la carpeta raíz del repositorio en VS Code, selecciona Python 3.10 o superior y ejecuta desde la terminal integrada:

```powershell
python -m fabrica verificar
python -m fabrica demo
python -m fabrica demo --confirmar-entrega
```

`verificar` consulta los CSV sin modificarlos. `demo` trabaja con una copia temporal: crea OP-0101, retira materiales, registra 20 unidades conformes y usa una ruta **ficticia** para mostrar el despacho. La opción `--confirmar-entrega` agrega la transición digital de `en_transito` a `entregado` para una demostración completa. Esta confirmación es simulada; no representa una entrega física. Los archivos originales de `datos/` conservan PED-0101 pendiente y sin ruta. `.vscode/launch.json` ofrece los comandos básicos en **Run and Debug**.

## Estructura

| Ruta | Contenido |
| --- | --- |
| `fabrica/sistema.py` | Inventario, órdenes, avances, calidad, capacidad y persistencia P3. |
| `fabrica/__main__.py` | Comandos `verificar` y `demo`. |
| `rutas_app/` | Entidades y gestores P2 recuperados del cuaderno del equipo. |
| `datos/` | CSV iniciales del caso y registros vacíos de producción. |
| `tests/` | Comprobaciones automatizadas heredadas de P2 y de integración para revisión de QA. |
| `docs/` | Contratos del código, datos y traspaso a pruebas. |

## Documentación del código

- [Arquitectura y recorrido](docs/ARQUITECTURA_CODIGO.md)
- [API de `Fabrica`](docs/API_FABRICA.md)
- [Diccionario de CSV](docs/DATOS_CSV.md)
- [Entrega a Ángel para pruebas](docs/GUIA_QA_ANGEL.md)

## Verificación de la entrega

La versión integrada en `main` reúne las pruebas heredadas de P2 y los casos de integración de fábrica ampliados por Ángel. Para repetir la comprobación desde la raíz del repositorio:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m fabrica verificar
python -m fabrica demo
```

Para presentar el recorrido completo con identificadores, estados y pausas legibles en una grabación, ejecutar `python -m fabrica demo --confirmar-entrega --ritmo-video`. La confirmación de entrega y la ruta son simuladas; la demostración trabaja sobre una copia temporal de los CSV.

En la revisión local del 6 de diciembre de 2026, `pytest` informó **114 pruebas aprobadas** y `verificar` confirmó el pedido de 20 unidades, la suficiencia de materiales, la alerta de pintura, el cuello en EST-03 y el takt de 22.5 min/unidad. Las capturas fechadas de ejecución corresponden al Anexo B del informe, a cargo de Ángel.

## Cifras y supuestos del caso

PED-0101 solicita 20 gabinetes GAB-400. La BOM total es 120 kg de lámina, 320 tornillos, 10 L de pintura y 60 m de cable. La pintura inicial (80 L) está por debajo del mínimo (100 L), pero alcanza para el pedido: el mínimo genera alerta, no bloqueo. Los tiempos estándar de EST-01 a EST-06 son 6, 8, 12, 10, 9 y 5 min. Con un turno **supuesto** de 450 min, el cuello es EST-03 (12 min/unidad), el takt es 22.5 min/unidad y el lote ideal solapado requiere 278 min. No se calcula una fecha real de entrega.

`RUTA-010`, su distancia, tiempo y transportista, así como el teléfono de demostración, son datos ficticios. No se presentan como información oficial del caso.

## Responsabilidades

- **Elizabeth Ramírez:** arquitectura, flujo e integración.
- **Frida Alondra Ramos Hernández:** implementación y documentación técnica del código.
- **Ángel Yazzib:** ejecución, ampliación, evidencia y reporte formal de pruebas. Los archivos de `tests/` no sustituyen su revisión ni constituyen aprobación atribuida a él.
- **Villalpando:** integración editorial del trabajo de equipo.

La escritura conjunta de inventario, movimientos y orden usa un diario de recuperación bajo el supuesto de **un solo proceso escritor**. El despacho P2 y los CSV de producción no comparten una transacción única.
