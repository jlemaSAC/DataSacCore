# Revisión de Control diario de cartera

## Módulo

- La pantalla vive en `/dashboard/negocios/cartera-de-credito/control-diario-cartera`. Los filtros aplicados son fecha inicio, fecha fin, agencia y diferidos. **Consultar** carga la pestaña activa e invalida la caché y las solicitudes pendientes de la consulta anterior. Al abrir otra pestaña, el store usa los filtros aplicados y comparte su resultado o su solicitud pendiente al volver.
- Las tres pestañas llaman a `POST /negocios/cartera-de-credito/control-diario-cartera/mensual` con el `tipo_variacion` correspondiente. El endpoint exige Bearer y valida el rango con la fecha del sistema. El servicio arma los pares de comparación y el repositorio agrega los cortes en MongoDB.
- MongoDB es el origen de los saldos. El histórico usa `SituacionCrediticia`, con índices de `fecha_corte` y de `fecha_corte` más `EstadoPrestamo`. `SituacionCrediticiaActual` aporta el corte de la fecha de `as_of` si falta en el histórico. La inspección confirmó los índices del histórico y la ausencia de un índice de `as_of` en la colección actual.
- La respuesta contiene las fechas de cada par y si existen ambos cortes. La tabla agrupa por agencia en **Resumen** y usa código de asesor más agencia como identidad en **Detalle**. Nombre, cargo y agencia identifican las filas y el cargo sirve para filtrar localmente. De las tres métricas devueltas, el usuario elige saldo de capital, cartera improductiva o provisiones. La pestaña Diaria suma los días disponibles en la columna **Total**. Las otras dos pestañas muestran la variación por fecha.
- La cartera improductiva suma el capital que no devenga y el vencido. En el histórico se usa la provisión calculada si es positiva y la requerida en los demás casos. El repositorio excluye préstamos cancelados y filtra diferidos cuando corresponde. La existencia de un corte se consulta sin esos filtros, de modo que un asesor ausente en un corte existente aporte cero y un corte faltante deje la variación sin calcular.

## Comparación y decisión

Prueba de solo lectura del 3 de diciembre de 2026. Se alternó el orden y se tomaron tres mediciones por variante y escenario. La tabla muestra la mediana del tiempo de servicio, incluida la lectura de MongoDB. Se comparó en memoria la respuesta completa, incluidas las filas en su orden, los montos, los nulos y la disponibilidad de cada corte. Se registraron la igualdad y los tiempos.

| Caso y filtros | Rango inclusivo | Respuesta completa | Original | Candidata |
| --- | --- | --- | ---: | ---: |
| Consolidado actual, cierre, ambos | 01–03 dic 2026 | Igual | 1.828 ms | 1.823 ms |
| Consolidado actual, mismo día, ambos | 01–03 dic 2026 | Igual | 16.324 ms | 4.377 ms |
| Agencia histórica, cierre, solo diferidos | 23–27 nov 2026 | Igual | 3.242 ms | 2.487 ms |
| Agencia histórica, mismo día, sin diferidos | 23–27 nov 2026 | Igual | 5.587 ms | 4.627 ms |
| Agencia histórica, diaria, ambos | 23–27 nov 2026 | Igual | 563 ms | 567 ms |
| Consolidado histórico, cierre, ambos | 01–30 nov 2026 | Igual | 15.445 ms | 15.559 ms |
| Consolidado sin cortes, mismo día, ambos | 03–05 ene 1900 | Igual | 64 ms | 70 ms |

El histórico usa un filtro por rango si los días consultados y sus referencias forman un bloque continuo. Si hay huecos, usa el rango solicitado más las fechas base anteriores que intervienen en el cálculo. El consolidado actual de «Mismo día del mes anterior» mejoró un 73,2 %. El repositorio es privado del módulo y sirve a las tres pestañas mediante el mismo endpoint. Una segunda comparación verificó la implementación final contra la versión base en los cuatro escenarios con fechas intermedias omitidas.

## Verificación

- **Pruebas del módulo.** Pasaron las pruebas Angular y 49 de DataSacCore. Se cubrieron carga, error, vacío, resultado, caché por pestaña, solicitudes tardías y autenticación Bearer del endpoint.
- **Navegador.** Chrome verificó el desplazamiento interno de la tabla con datos ficticios a 390 px y en escritorio con tema oscuro. La compilación de producción pasó con `NG_BUILD_CACHE_STORE=sqlite`, tras detectar un fallo nativo en la caché LMDB de Angular.
- **Suites completas.** Angular registró 463 pruebas aprobadas y 14 fallos fuera del módulo, todos presentes en la corrida previa a los cambios. Entre ellos hay un error de configuración de una redirección del panel que impide certificar en esa suite la navegación con sesión y el flujo hacia `403`. DataSacCore registró 821 pruebas aprobadas y 3 fallos reproducidos en `HEAD` en formato de modelos, Matriz de transición y Resumen diario de cartera por asesores.
- **Alcance de agencias.** El formulario limita sus opciones a las oficinas de la sesión. El endpoint autentica el token y toma la agencia del cuerpo de la solicitud. Queda por definir qué alcance de agencias debe aplicar el servidor a la consulta consolidada y a las agencias individuales.
