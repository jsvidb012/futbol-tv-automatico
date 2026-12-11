# Pruebas de Fútbol TV Automático

## Consultas reales del 11 de diciembre de 2026

Se ejecutó `python3 update.py` desde el proyecto independiente, con solicitudes HTTP reales, sin reutilizar las puntuaciones de la app de referencia. La primera consulta puso de manifiesto diferencias entre los nombres de equipos de las fuentes y referencias internas en la clasificación de ACB. Se resolvieron las referencias y se unificaron los nombres observados. Se volvió a ejecutar el actualizador y se revisaron las cantidades por competición. En la consulta de las 19:56 UTC respondieron correctamente los 44 conjuntos solicitados. Las jornadas de Euroliga ya cerradas se conservaron en el archivo local.

| Competición | Partidos de la temporada 2026/27 | Marcadores archivados de 2025/26 | Partidos 2026/27 con canal recuperado |
| --- | ---: | ---: | ---: |
| LaLiga | 380 | 380 | 20 |
| Champions League | 144 | 117 | 36 |
| Copa del Rey | 120 | 127 | 4 |
| Segunda Federación Grupo 1 | 306 | 109 | 2 |
| Liga ACB | 306 | 106 | 306 |
| Euroliga | 380 | 106 | 0 |

Las 38 jornadas de la fase regular de Euroliga tienen fecha individual de AS. En Segunda Federación, 83 partidos solo tenían fecha orientativa de jornada. Las ligas de baloncesto incorporarán la postemporada conforme las fuentes la publiquen. Los 144 partidos de Champions corresponden a la fase liga de 2026/27. El histórico de la temporada anterior tiene cobertura parcial fuera de LaLiga.

Se comprobaron los tamaños de las clasificaciones, con 20 equipos de LaLiga, 36 de Champions, 18 de Segunda Federación Grupo 1, 18 de ACB y 20 de Euroliga. Se contrastó Elche CF–Sevilla FC del 11 de diciembre con LaLiga, que publicó las 21:00 peninsulares y Movistar LALIGA.

## Interfaz

Prueba real de Chromium con ventana de 820 × 1180 y datos recuperados de las fuentes. Se verificaron la agenda del día, orden de navegación y retorno a hoy, conversión correcta a hora de Madrid con la zona del navegador en Nueva York, las cinco tablas, la vista de Copa, el filtro histórico y los favoritos. Se interceptó de forma simulada la petición del snapshot al recargar. La app recuperó los datos de su copia local e informó de que la publicación no respondía.

`node --check site/app.js` y `python -m py_compile update.py` pasaron. Safari físico en iPad y la instalación desde su pantalla de inicio siguen pendientes.

## Fallos simulados del actualizador

`python -m unittest discover -s tests -v` pasó dos casos. Un timeout de una fuente conservó los partidos, los canales y la fecha anterior de esa fuente mientras se actualizaba otra tabla. Dos respuestas vacías provocaron cero actualizaciones y conservaron ambos conjuntos.

## Automatización y publicación

El flujo está configurado para la rama principal del repositorio independiente. Su comprobación de extremo a extremo compara la huella SHA-256 del snapshot descargado de Pages con la del artefacto recién generado. Una ejecución por push o manual verifica el despliegue. Para verificar la automatización diaria se necesita además una ejecución real con el evento `schedule`, salida satisfactoria y al menos una fuente actualizada.

GitHub rechazó inicialmente con HTTP 403 la creación por API, la activación de Pages por API, el push y la escritura por el conector. El repositorio público independiente se creó desde la cuenta. El código se subió tras añadir el repositorio a la instalación del conector. La primera ejecución por push actualizó 44 conjuntos y guardó los datos. El despliegue devolvió 404 porque Pages estaba desactivado. El propietario seleccionó GitHub Actions en Pages y la siguiente ejecución manual publicó y verificó el snapshot. [Primera publicación](https://github.com/jsvidb012/futbol-tv-automatico/actions/runs/48864972284). El evento diario programado sigue pendiente de verificación.

WebKit de Playwright se probó con un perfil de iPad emulado después de descargar sus dependencias en un directorio temporal. Pasaron la agenda y la hora peninsular, la navegación, las cinco tablas, el histórico, los favoritos y la recuperación local de datos. Queda por comprobar el acceso directo en un iPad físico.

En Chromium con ventana emulada de iPad se simuló la medianoche de Madrid con la aplicación abierta. La agenda avanzó al nuevo día y el botón de día anterior quedó desactivado.

La guía de La Vanguardia devolvió 9 retransmisiones de las competiciones cubiertas en la muestra real. La coincidencia exacta Partizan–Barcelona del 11 de diciembre a las 20:45 peninsulares recuperó Movistar Plus, también citado por [AS](https://as.com/baloncesto/partizan-barcelona-horario-tv-y-donde-ver-la-euroliga-2026-27-f202612-n/). La tabla de cobertura anterior corresponde a la consulta previa a añadir la guía.

La muestra real del artículo de AS sobre la jornada 16 permitió recuperar los cuatro canales de Euroliga que publicaba para el viernes 11. El cruce exige temporada, número de jornada, ambos equipos y hora peninsular. [Programación de AS](https://as.com/baloncesto/euroliga/resultados-euroliga-jornada-16-horarios-tv-partidos-y-clasificacion-f202612-n/)

La guía de La Vanguardia funcionó en el runner de GitHub. La fuente editorial de AS respondió desde el entorno independiente y devolvió HTTP 403 desde GitHub en la primera subida que la incluía. [Ejecución con las nuevas fuentes](https://github.com/jsvidb012/futbol-tv-automatico/actions/runs/48865649948)

En otra ejecución por push se comprobó la recuperación frente a un fallo real. AS volvió a devolver 403 desde Actions. El snapshot público publicado a las 20:11 UTC conservó los cuatro canales de Euroliga recuperados a las 20:10 UTC y actualizó 45 conjuntos restantes. [Prueba real de conservación](https://github.com/jsvidb012/futbol-tv-automatico/actions/runs/48866150987)

También se verificó con WebKit emulado que Pages público devolvía HTTP 200 y mostraba los canales de Euroliga.

En otra prueba de WebKit se mantuvo la pestaña abierta y se adelantó el reloj simulado cinco minutos. La app volvió a consultar el endpoint y mostró la nueva hora de comprobación del snapshot simulado. Esta prueba verifica la consulta de la interfaz y es independiente del cron de GitHub.

El 11 de diciembre se supervisaron la ventana diaria de las 20:13 UTC y dos ventanas temporales a las 20:23 y a las 20:28 UTC. Pasadas las 20:33 UTC, Actions seguía sin devolver ejecuciones con evento `schedule`. Se comprobó que el flujo estaba activo y que el repositorio público tenía `main` como rama por defecto. Se retiraron las ventanas temporales. Sigue configurado el único horario diario de las 20:13 UTC. La actualización y la publicación por push y por ejecución manual sí están verificadas. [Historial de ejecuciones](https://github.com/jsvidb012/futbol-tv-automatico/actions/workflows/actualizar.yml)
