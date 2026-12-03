# Guía para revisar y mejorar un módulo de DataSac

Usa esta guía al revisar un reporte o una pantalla de DataSacWebApp y sus endpoints en DataSacCore. El recorrido parte de lo que ve el usuario, comprueba los resultados de las consultas y termina con pruebas del flujo completo.

## 1. Revisar qué datos se utilizan

1. Ubica la pantalla, sus filtros y los endpoints que llama. Identifica qué acción dispara cada solicitud.
2. Sigue cada endpoint hasta el servicio, el repositorio y la fuente de datos. Si usa SQL Server, inspecciona tablas, claves e índices con `datasac_sql`.
3. Relaciona los campos de la respuesta con las tarjetas, tablas, gráficos y exportaciones que los consumen. Incluye los campos que sirven para filtrar, agrupar, ordenar o calcular un indicador.
4. Antes de retirar un campo de la consulta, revisa si lo usa otra pantalla, un cálculo del servicio o un repositorio compartido. Un campo puede ser necesario aunque no aparezca en la tabla.

## 2. Comparar antes de optimizar

- Empieza por una búsqueda directa con claves y filtros parametrizados. Revisa si la consulta puede devolver menos columnas o hacer menos trabajo sin cambiar qué filas incluye. Conserva los campos que intervienen en el filtrado, el cálculo o el orden, aunque no se devuelvan.
- Ejecuta la versión original y la candidata antes de aplicar el cambio. Usa los mismos filtros y el mismo corte de datos. Cubre los casos que existan en el reporte, como consolidado, agencia, cortes actuales e históricos, diferidos y consultas vacías.
- Compara las respuestas completas. Verifica claves, filas, duplicados, valores nulos, montos, redondeos, totales y el orden cuando forme parte del contrato. Si el repositorio es compartido, comprueba también sus otros consumidores.
- Mide con rangos y filtros que representen el uso real. Registra los tiempos o el volumen de datos leído, según qué mejora se pretende obtener.
- Aplica la candidata cuando la respuesta coincida y la medición justifique el cambio. Si hay diferencias o la candidata empeora el recorrido habitual, conserva la original y deja constancia del resultado.

## 3. Consultar desde la acción del usuario

- En una pantalla con pestañas independientes, carga el endpoint correspondiente al abrir cada pestaña. Si se conserva la respuesta al volver, asóciala a los filtros aplicados y evita solicitudes duplicadas mientras la misma consulta esté pendiente.
- Cuando `Consultar` o `Buscar` aplica filtros comunes, carga la pestaña activa e invalida las respuestas de los filtros anteriores. Evita que una respuesta tardía sobrescriba los datos nuevos.
- En un reporte de una sola vista, usa el botón de consulta existente. Abrir la ayuda, cambiar columnas o alternar una vista local puede reutilizar los datos que ya están cargados.

## 4. Explicar el reporte en pantalla

Cuando la pantalla necesite ayuda, coloca el botón **Guía del reporte** junto a **Consultar** o **Buscar**. El diálogo puede incluir estos elementos.

- Un párrafo breve que diga qué compara o calcula el reporte y qué puede revisar el usuario.
- Una mini tabla con los mismos términos de la pantalla y unas pocas cifras ilustrativas claramente identificadas. Si una variación o un porcentaje se entiende mejor con un gráfico, incorpora uno pequeño con sus valores visibles.
- Las fechas tomadas del formulario. Si el reporte calcula un corte de referencia, aplica la misma regla del backend. En Evaluación de asesores, por ejemplo, se compara el último día del mes anterior con la fecha fin seleccionada.
- Un mensaje breve si falta una fecha o el rango no permite construir el ejemplo. Abrir o cerrar el diálogo no envía el formulario, y al cerrar el foco vuelve al botón.

## 5. Verificar y registrar

- Ejecuta las pruebas Angular de la funcionalidad y la compilación de DataSacWebApp cuando cambie la pantalla. Verifica que el botón correcto dispare cada solicitud, que se distingan carga, error y resultado vacío, y que la tabla o el diálogo se puedan usar en pantallas estrechas.
- Ejecuta las pruebas de los servicios y endpoints afectados cuando cambie DataSacCore. Si falla una suite completa, contrasta los fallos con la versión base antes de atribuirlos al cambio.
- Registra qué cambió, con qué casos se compararon las consultas y qué pruebas se ejecutaron. Indica si el rendimiento se midió en tiempo, cantidad de consultas o volumen de datos.

## Ejemplos aplicados

| Módulo | Decisión y evidencia |
| --- | --- |
| Resumen Actual de Negocios | Cartera, Colocación, Recuperación y Depósitos a Plazo cargan al abrir su pestaña. Volver a una pestaña reutiliza su respuesta y `Buscar` aplica los filtros a la pestaña activa. La candidata SQL de Colocación coincidió en cinco casos, pero la original fue más rápida en los cortes diarios consolidados medidos. |
| Evaluación de asesores | La guía quedó junto a `Consultar`, con un párrafo breve, fechas dinámicas y una mini tabla. Se retiró de la proyección SQL una fecha usada solo para ordenar y se redujo la proyección de MongoDB. Las respuestas completas coincidieron en cinco escenarios del reporte y también en el resumen y detalle de Cartera improductiva. El volumen BSON de los documentos medidos bajó un 20,2 %. |

## Plantilla para el siguiente módulo

Copia este bloque en la revisión del siguiente reporte.

```md
## Módulo

- Pantalla y ruta →
- Endpoints y fuentes →
- Datos mostrados y campos usados en cálculos, filtros o agrupaciones →
- Consultas que se disparan y acción que las inicia →

## Comparación y decisión

| Caso y filtros | ¿Coincide la respuesta completa? | Medición original | Medición candidata |
| --- | --- | --- | --- |
| | | | |

- Cambio aplicado y motivo →
- Consumidores compartidos verificados →

## Guía y verificación

- Texto introductorio y ejemplo del diálogo, si aplica →
- Fechas y regla del comparativo →
- Pruebas, compilación y fallos preexistentes verificados →
```
