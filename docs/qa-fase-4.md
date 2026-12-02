# Fase 4.0 · Aseguramiento de calidad y corte EVM

Responsable: Miguel Ángel Sanchez Osorio (Turno 5). Corte de revisión: 2 de diciembre de 2026.

## Integración automatizada de los seis módulos (4.1)

La regresión local sobre la base de integración `5297d72` y la suite del Turno 5
dio **256 pruebas aprobadas, 1 omitida y 0 fallos**. De las aprobadas, 255
corresponden a la suite heredada y una al nuevo recorrido E2E. La omitida es la
prueba opcional de Gemini que se activa con `--gemini-live`.

El recorrido usa un solo proyecto sintético y envía solicitudes a la aplicación
FastAPI. Sustituye Supabase Auth, el acceso remoto a perfiles y la llamada a
Gemini por respuestas locales. El proyecto circula por los routers reales.

| Módulo | Resultado del recorrido |
| --- | --- |
| 3.1 Autenticación y perfil | Rechazo del dominio externo, registro institucional, inicio de sesión y lectura del ciclo actualizado. |
| 3.2 Proyectos y evidencias | Alta en Borrador y carga de un notebook cuyo texto se limita a 12 000 caracteres. |
| 3.3 Extracción | Dos solicitudes con el mismo SHA-256 reutilizan el resultado tras una sola llamada al proveedor simulado. |
| 3.4 Revisión | Envío con consentimiento, observación y subsanación con historial. El reloj de prueba registra 240 segundos en la aprobación, que genera el sello con las etiquetas editadas. |
| 3.5 Portafolio | El proyecto validado aparece y su sello se verifica. Al revocar el consentimiento, deja de aparecer y las dos consultas del sello responden HTTP 404. |
| 3.6 Analítica | Con filtros de curso, ciclo y semestre, el panel y el reporte devuelven un proyecto validado. El recuento público pasa a cero tras la revocación y el ranking conserva las tecnologías acreditadas. |

Para reproducir las evidencias desde la raíz:

```powershell
.\.venv\Scripts\python.exe -m pytest -v tests/test_fase4_e2e_integration.py
.\.venv\Scripts\python.exe -m pytest -q
```

## Evaluación experimental de IA (4.2)

El [reporte del Turno 4](eval-ia-40-proyectos.md) registra 40 casos ejecutados
con Gemini 3.5 Flash Lite. La precisión global fue **98,41 %** frente a la
meta de 85 % y el recall **98,94 %** frente a la meta de 80 %. El F1 fue
98,67 %, con 186 verdaderos positivos, 3 falsos positivos y 2 falsos negativos.

## Acta UAT HU01–HU13 (4.3)

El 2 de diciembre se verificaron por consulta HTTP el endpoint de salud y
las dos rutas analíticas del [backend de staging](https://skillfisi-unmsm.onrender.com).
Las tres respondieron HTTP 200, la salud informó seis módulos activos y las
rutas analíticas indicaron origen Supabase con 0 proyectos. Las siete rutas
del [frontend de staging](https://frontend-one-neon-22.vercel.app), identificado
en el [PR del Turno 3](https://github.com/arnolCP/skillfisi-unmsm/pull/23),
devolvieron HTTP 200 en una consulta por ruta. Los tiempos HTTP observados
fueron de 339 a 1160 ms. La carga completa en navegador queda por medir.

**Bloqueo de staging.** El preflight `OPTIONS /api/v1/analytics/dashboard`
con el origen de Vercel devolvió HTTP 400, y el GET con ese origen no incluyó
`Access-Control-Allow-Origin`. El mismo GET con origen `http://localhost:3000`
sí incluyó el encabezado. El equipo de staging debe configurar el dominio de
Vercel en `CORS_ALLOWED_ORIGINS` y volver a verificar antes de la UAT.

El
[Turno 2](staging-fase4.md#8-limitaciones-conocidas-para-el-turno-3-y-la-uat)
documenta que los routers de proyectos, revisión y portafolio escriben en
memoria mientras las métricas de staging consultan Supabase. Para validar
HU12–HU13 con datos, el equipo debe disponer de una muestra persistida conocida
y verificar si el proyecto creado durante la sesión llega a esa misma fuente.

Sesión grupal pendiente. Antes de iniciar, confirmar las cuentas de prueba
de estudiante, docente y autoridad. Para cada historia,
anotar Pass o Fail, tiempo observado y enlace a la evidencia. En las mediciones
de carga, registrar por separado la primera respuesta tras el arranque en frío.

| HU | Perfil y prueba | Criterio | Resultado en staging |
| --- | --- | --- | --- |
| HU01 | Estudiante registra cuenta e inicia sesión. Docente usa su cuenta asignada. | Rol correcto y correo externo rechazado. | Pendiente |
| HU02 | Estudiante actualiza ciclo, especialidad y enlaces y vuelve a cargar el perfil. | Los datos guardados se recuperan. | Pendiente |
| HU03 | Estudiante crea un proyecto con evidencia válida. | Estado inicial Borrador. | Pendiente |
| HU04 | Estudiante procesa una evidencia con más de 12 000 caracteres. | Texto extraído con tope de 12 000 caracteres. | Pendiente |
| HU05 | Estudiante solicita extracción con Gemini y repite la evidencia. | Resumen y etiquetas en JSON válido, segunda solicitud desde caché. | Pendiente |
| HU06 | Estudiante edita resumen y etiquetas, acepta el consentimiento y envía. | Estado En Revisión con consentimiento registrado. | Pendiente |
| HU07 | Docente abre el proyecto de su bandeja y emite un dictamen. | Tiempo activo registrado de hasta 300 segundos. | Pendiente |
| HU08 | Docente observa y estudiante corrige y reenvía. | Vuelve a En Revisión y conserva la observación anterior. | Pendiente |
| HU09 | Docente ajusta etiquetas antes de aprobar. | Stack definitivo con las categorías esperadas. | Pendiente |
| HU10 | Docente aprueba y se consulta el sello emitido. | Proyecto Validado y código institucional verificable. | Pendiente |
| HU11 | Visitante abre el portafolio. Estudiante revoca el consentimiento. | El proyecto y la verificación pública del sello dejan de estar disponibles. | Pendiente |
| HU12 | Autoridad compara KPIs, ranking y SLA con una muestra conocida. | Las métricas curriculares incluyen los validados correspondientes. | Pendiente de muestra persistida |
| HU13 | Autoridad combina curso, ciclo y semestre y consulta el reporte. | Conteos exactos y carga medida inferior a 3 segundos. | Pendiente de muestra persistida |

Conformidad del equipo y decisión de congelamiento de código pendientes del
registro de la sesión y de la revisión de sus observaciones.

## Control de Valor Ganado (1.3)

Línea base del Manual PE2, sección 9.2.2, y de la planificación de Fase 4.0.

| Periodo | Esfuerzo planificado | PV del periodo | PV acumulado |
| --- | ---: | ---: | ---: |
| Semanas 1–2 · CC-01 | 80 HH | S/ 2 400 | S/ 2 400 |
| Semanas 3–8 · CC-02 | 240 HH | S/ 6 750 | S/ 9 150 |
| Semana 9 · CC-03 parcial | 35 HH | S/ 1 125 | S/ 10 275 |
| Total del corte | **355 HH** | **S/ 10 275** | **S/ 10 275** |

El PV de la Semana 9 incluye S/ 875 de esfuerzo planificado y S/ 250 de
presupuesto de API. El total representa el 88,75 % de las 400 HH y el 85,63 %
de los S/ 12 000 de costos directos planificados.

| Indicador | Dato al corte |
| --- | --- |
| PV acumulado | S/ 10 275 según línea base. |
| EV acumulado | Pendiente de confirmar aceptación de paquetes según regla 0/100 y consolidación con el cierre anterior. |
| AC acumulado | Pendiente de horas efectivas, consumo facturado de API y otros gastos reales de la matriz. |
| SPI = EV / PV | Pendiente de EV. Meta ≥ 0,95. |
| CPI = EV / AC | Pendiente de EV y AC. Meta ≥ 0,90. |
