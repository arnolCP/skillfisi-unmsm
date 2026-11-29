# Fase 4.0 · Turno 2: Supabase y backend en staging

Responsable: Demian Joseph Ninamango Mucha (Líder Cloud / DevOps). Rama: `feature/fase4-supabase-staging`.
Verificación: 29 de noviembre de 2026, desde una PC en Lima.

## 1. Backend en staging

| Dato | Valor |
| --- | --- |
| URL pública | https://skillfisi-unmsm.onrender.com |
| Documentación interactiva (Swagger) | https://skillfisi-unmsm.onrender.com/docs |
| Proveedor | Render, Web Service en el plan gratuito |
| Rama y commit desplegados | `main`, `735eb0c` (merge del PR #21) |
| Base de datos | Supabase, proyecto `skillfisi-dev` (migraciones 01 a 05) |

## 2. Configuración del servicio en Render

| Campo | Valor |
| --- | --- |
| Language | Python 3 |
| Branch | `main` |
| Root Directory | `backend` |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `uvicorn main:app --host 0.0.0.0 --port $PORT` |
| Versión de Python | La misma de la CI (3.12), fijada con `PYTHON_VERSION` |

Variables de entorno del servicio (solo nombres; los valores están en el panel de Render):

| Variable | Uso | ¿Secreta? |
| --- | --- | --- |
| `SUPABASE_URL` | URL del proyecto de Supabase. | No |
| `SUPABASE_ANON_KEY` | Clave pública; el backend la usa para iniciar sesión. | No, pero no se publica |
| `SUPABASE_SERVICE_ROLE_KEY` | Clave secreta del backend; omite RLS. Nunca va al frontend. | Sí |
| `APP_ENV` | Modo producción: exige Supabase y nunca usa el modo local. | No |
| `PYTHON_VERSION` | Versión completa de Python (Render no acepta solo `3.12`). | No |

Variables opcionales que aún no están configuradas:

| Variable | Efecto mientras falte |
| --- | --- |
| `CORS_ALLOWED_ORIGINS` | Solo se aceptan `http://localhost:3000` y `http://127.0.0.1:3000`. Se agrega con el dominio de Vercel del Turno 3 (sección 7). |
| `LLM_API_KEY` | La extracción con IA usa la heurística local en lugar de Gemini. Hace falta para la prueba HU05 de la UAT. |

`PORT` la define Render. `SKILLFISI_PERSISTENCE` no se configura: con `APP_ENV` en producción
el backend rechaza el modo local.

## 3. Verificación de la URL pública

| Prueba | Resultado |
| --- | --- |
| `GET /` | HTTP 200. `module_3_1` a `module_3_6` en `active`. |
| `GET /docs` | HTTP 200. Swagger UI de "SkillFISI API - UNMSM", versión 2.2.0, 22 rutas. |
| `GET /api/v1/analytics/dashboard` | HTTP 200 con `"data_source": "supabase"` (0 proyectos en `skillfisi-dev`). |
| `GET /api/v1/analytics/syllabus-report` | HTTP 200 con `"data_source": "supabase"`. |
| Modo de persistencia | Supabase. El campo `data_source` vale `local_memory` cuando el backend no puede leer Supabase. |
| CORS desde `http://localhost:3000` | Preflight HTTP 200 con `Access-Control-Allow-Origin: http://localhost:3000` y `Access-Control-Allow-Credentials: true`. |
| CORS desde `http://127.0.0.1:3000` | Preflight HTTP 200. |
| CORS desde un dominio no autorizado | Preflight HTTP 400, sin `Access-Control-Allow-Origin`. |

## 4. Auditoría de `skillfisi-dev`

Consulta de solo lectura sobre el catálogo de PostgreSQL, ejecutada en el SQL Editor de
`skillfisi-dev` el 29 de noviembre de 2026. Devuelve 77 filas: **75 correctas, 1 informativa y
1 hallazgo**.

**Migraciones 01 a 05 (62 objetos, todos correctos).** Las 5 tablas, la extensión `uuid-ossp`
y las restricciones, columnas, índices y vistas clave de cada migración existen con la definición
esperada. Entre ellos:

- 02: `users_id_fkey` hacia `auth.users`, con borrado en cascada.
- 04: las versiones de `projects_consent_check` y `projects_submission_check` con `consent_revoked_at`.
- 05: `courses.semester` como NOT NULL con valor por defecto `2026-2`.
- Las vistas `public_verified_portfolios`, `vw_curriculum_tech_metrics` y
  `vw_teacher_sla_performance` tienen `security_invoker` y solo `service_role` puede leerlas.

No existen el índice reemplazado `courses_teacher_name_key` ni los duplicados `fk_users_auth_id` y
`unique_student_code`.

**Políticas RLS reales (seguridad a nivel de fila).** RLS está activado en las 5 tablas y no hay
tablas de `public` sin RLS.

| Tabla | Políticas | Nombres |
| --- | --- | --- |
| `users` | 2 | `users_select_own` (SELECT), `users_update_own` (UPDATE) |
| `courses` | 1 | `courses_select_authenticated` (SELECT) |
| `projects` | 1 | `projects_select_owner_or_course_teacher` (SELECT) |
| `evidences` | 1 | `evidences_select_like_project` (SELECT) |
| `project_technologies` | 1 | `project_technologies_select_like_project` (SELECT) |
| **Total** | **6** | Todas para el rol `authenticated`. Otros esquemas: ninguna. |

El plan de la Fase 4.0 mencionaba 20 políticas. El número real es 6 y coincide con
`database/03_rls_policies.sql`. Cada política cubre solo lo necesario: los cambios pasan por el
backend, que usa `service_role`.

**Privilegios.**

- `anon`: 0 privilegios en tablas, vistas y columnas de `public`, sin permisos por defecto para
  tablas nuevas y sin acceso al esquema `private`.
- Comprobación por la API con la clave `anon`: las 5 tablas y las 3 vistas responden
  HTTP 401 con el código 42501 (permiso denegado).
- `authenticated`: solo SELECT en las 5 tablas y UPDATE en 5 columnas de `users`
  (`current_cycle`, `github_url`, `linkedin_url`, `school` y `student_code`).
- La función `private.is_course_teacher` es SECURITY DEFINER con `search_path` vacío.

**Hallazgo.** `anon` puede ejecutar la función `public.rls_auto_enable()`. Ninguna migración del
repositorio la crea. Por su nombre parece la función de Supabase que activa RLS en las tablas
nuevas: si es de tipo event trigger, no se puede llamar directamente. Queda pendiente revisar su
definición y, si corresponde, quitar el permiso EXECUTE a `anon`.

## 5. Tiempos de respuesta

Meta: menos de 500 ms para las vistas BI y menos de 3 s de carga.

**Vistas BI** (Data API de Supabase con la clave `service_role`; 15 llamadas por consulta):

| Consulta | Ida y vuelta (mediana) | p95 | Tiempo en el servidor (mediana) |
| --- | --- | --- | --- |
| Referencia: 1 fila de `courses` | 182 ms | 196 ms | 5 ms |
| `vw_curriculum_tech_metrics` | 181 ms | 195 ms | 5 ms |
| `vw_teacher_sla_performance` | 182 ms | 191 ms | 5 ms |
| `vw_curriculum_tech_metrics` con `semester = 2026-2` | 180 ms | 187 ms | 5 ms |
| `vw_teacher_sla_performance` con `semester = 2026-2` | 184 ms | 189 ms | 4 ms |

Las dos vistas cumplen la meta. Casi todo el tiempo es red: una consulta de una fila tarda
lo mismo. El tiempo en el servidor sale de la cabecera `x-envoy-upstream-service-time`.
Limitación: `skillfisi-dev` no tiene cursos ni proyectos, así que las vistas devolvieron 0 filas.
Conviene repetir la medición con los datos de la UAT.

**API en Render** (servidor despierto; 10 llamadas por ruta):

| Ruta | Mediana | Mínimo | Máximo |
| --- | --- | --- | --- |
| `GET /` | 210 ms | 203 ms | 245 ms |
| `GET /openapi.json` | 210 ms | 204 ms | 278 ms |
| `GET /api/v1/analytics/dashboard` | 292 ms | 265 ms | 605 ms |
| `GET /api/v1/analytics/syllabus-report` | 267 ms | 238 ms | 294 ms |

## 6. Arranque en frío del plan gratuito

En el plan gratuito, Render suspende el servicio cuando pasa unos 15 minutos sin recibir
peticiones. La siguiente petición lo vuelve a levantar y tarda bastante más que las demás.

Medición del 29 de noviembre de 2026, después de 17 minutos sin tráfico:

| Petición | Tiempo |
| --- | --- |
| Primera `GET /` (servicio dormido) | 27,8 s |
| Segunda `GET /` | 0,25 s |
| Primer `GET /api/v1/analytics/dashboard` tras despertar (abre la conexión con Supabase) | 1,59 s |
| Segundo `GET /api/v1/analytics/dashboard` | 0,30 s |

Consecuencias:

- La primera carga del frontend tras un rato sin uso supera la meta de 3 s. Antes de la UAT
  y de la revisión con el docente, abrir `https://skillfisi-unmsm.onrender.com/` y esperar el
  HTTP 200 (unos 30 s).
- Al dormirse, el servicio pierde todo lo que guarda en memoria (ver la sección 8). Durante
  la UAT conviene no dejar pasar más de 15 minutos entre pruebas.
- Un plan pagado de Render no se duerme; no hace falta para la Fase 4.0.

## 7. Agregar el dominio de Vercel en `CORS_ALLOWED_ORIGINS`

El backend lee esta variable solo al arrancar. `http://localhost:3000` y `http://127.0.0.1:3000`
están permitidos siempre, aunque la variable esté vacía.

1. En el panel de Render, abre el servicio del backend y entra a **Environment**.
2. Agrega la variable `CORS_ALLOWED_ORIGINS`, o edítala si ya existe.
3. Escribe el dominio de Vercel con `https://` y sin barra final, por ejemplo
   `https://skillfisi.vercel.app`. Si son varios, sepáralos con comas.
4. Guarda con la opción que vuelve a desplegar (**Save and deploy**). Con **Save only** el cambio
   no se aplica hasta el siguiente despliegue.
5. Cuando el despliegue termine, comprueba que la respuesta incluya
   `access-control-allow-origin` con el dominio de Vercel:

   ```bash
   curl -i -X OPTIONS https://skillfisi-unmsm.onrender.com/api/v1/analytics/dashboard \
     -H "Origin: https://skillfisi.vercel.app" -H "Access-Control-Request-Method: GET"
   ```

No se admite `*`: el backend lo ignora porque acepta credenciales. Las URL de vista previa de
Vercel cambian con cada despliegue; conviene usar el dominio de producción del proyecto.

## 8. Limitaciones conocidas para el Turno 3 y la UAT

- `routers/projects.py`, `routers/teacher_reviews.py` y `routers/public_portfolio.py` guardan los
  proyectos en memoria (`PROJECTS_DB`). En staging esos datos se pierden cada vez que el servicio
  se duerme o se reinicia, y el panel de autoridades no los ve porque lee Supabase.
- La caché SHA-256 de la extracción con IA también vive en memoria y se pierde al dormir.
- Si Supabase falla, el panel de autoridades responde con datos en memoria. Revisar que
  `data_source` diga `supabase` antes de registrar resultados de la UAT.
