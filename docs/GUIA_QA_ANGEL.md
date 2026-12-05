# Traspaso a Ángel para pruebas

**Responsable de QA:** Ángel Yazzib. Frida entrega implementación y documentación del código. Ángel ejecuta, amplía y documenta las pruebas formales. Los archivos existentes en `tests/` son una base automatizada; no constituyen una firma ni un reporte de QA atribuido a Ángel.

## Material para revisar

- `rutas_app/`: base P2 y pruebas heredadas.
- `fabrica/`: integración P1/P3 y comandos de simulación.
- `datos/`: caso inicial reproducible.
- `tests/`: suites automáticas existentes.
- [Arquitectura](ARQUITECTURA_CODIGO.md), [API](API_FABRICA.md) y [CSV](DATOS_CSV.md): contratos para comparar resultados.

## Preparación en VS Code

Desde la raíz del repositorio:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m fabrica verificar
python -m fabrica demo
```

Las pruebas que cambien CSV deben usar datos temporales; `demo` ya usa una copia. Ángel debe registrar en su reporte fecha, commit, entorno, casos ejecutados, resultado, incidencias y evidencia. Si encuentra un defecto, lo comunica con pasos reproducibles; Frida corrige el código y Ángel repite la regresión.

El caso requiere revisar suficiencia de cuatro materiales, alerta de pintura, retiro integral, secuencia de seis estaciones, rechazo y reinspección en EST-03/04/06, cierre de veinte unidades y despacho con ruta compatible. P2 además incluye clientes, rutas, pedidos, limpieza y carga por lote. **Ángel decide el alcance final y reporta sus resultados; este archivo no afirma su aprobación.**
