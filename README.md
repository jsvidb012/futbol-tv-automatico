# Fútbol TV Automático

Agenda deportiva con horarios de España peninsular, canales españoles cuando están identificados, clasificaciones, calendarios y resultados. El proyecto es independiente de [Fútbol TV 2.0](https://jsvidb012.github.io/futbol-tv/), consultado en modo lectura como referencia visual y de navegación.

## Uso

- **Partidos** abre el día actual de `Europe/Madrid`. Usa los botones de fecha, los filtros o los favoritos.
- **Clasificación** incluye cinco tablas. La Copa del Rey se consulta por rondas en **Calendario**.
- **Calendario** permite seleccionar meses o resultados históricos. Si la fuente solo publica la fecha de jornada, la app la muestra como orientativa. Los horarios de esos partidos quedan pendientes de confirmación.
- En Safari para iPad, abre la web, toca **Compartir** y elige **Añadir a pantalla de inicio**.

## Actualización

`python3 update.py` consulta las fuentes y actualiza `site/data/snapshot.json` mediante sustitución atómica. Cada fuente conserva su última descarga válida por separado. La interfaz muestra la fecha de comprobación y el estado de cada fuente. También conserva una copia local si la publicación no responde.

El flujo `.github/workflows/actualizar.yml` está limitado a la rama `main` de `jsvidb012/futbol-tv-automatico`. Programa una ejecución diaria a las 20:13 UTC, guarda el snapshot en el repositorio y publica `site/` en Pages. GitHub puede retrasar los eventos programados. La ejecución inicial por push consulta datos y despliega. Su resultado se comprueba por separado de una ejecución con evento `schedule`.

### Fuentes

| Competición | Fuentes activas |
| --- | --- |
| LaLiga | [LaLiga](https://www.laliga.com/laliga-easports/resultados) para TV de la jornada y tabla, [OpenFootball](https://github.com/openfootball/football.json) para el calendario, [Flashscore](https://www.flashscore.es/futbol/espana/laliga-ea-sports/) para marcadores y [Football-Data](https://www.football-data.co.uk/spainm.php) para el archivo |
| Champions League | [Flashscore](https://www.flashscore.es/futbol/europa/champions-league/) para marcadores, calendario y TV publicada, [ESPN](https://www.espn.com/soccer/standings/_/league/uefa.champions) para la tabla |
| Copa del Rey | [Flashscore](https://www.flashscore.es/futbol/espana/copa-del-rey/) para partidos, rondas y TV publicada |
| Segunda Federación Grupo 1 | [Futbolme](https://futbolme.com/resultados-directo/torneo/segunda-federacion-grupo-1/3057/calendario) para calendario y tabla, [Flashscore](https://www.flashscore.es/futbol/espana/segunda-rfef-grupo-1/) para completar fechas, horarios, resultados y TV |
| Liga ACB | [ACB](https://www.acb.com/calendario) para calendario, resultados, TV y tabla, [Flashscore](https://www.flashscore.es/baloncesto/espana/liga-endesa/) para el archivo |
| Euroliga | [AS](https://as.com/resultados/baloncesto/euroliga/calendario/) para las 38 jornadas y tabla, [Flashscore](https://www.flashscore.es/baloncesto/europa/euroliga/) para el archivo y datos complementarios |

Las fuentes de calendarios y clasificaciones se enumeran con sus enlaces en la aplicación. Donde una jornada completa de Futbolme o AS discrepa con la lista de cruces de Flashscore, prevalece el calendario de Futbolme o AS. En las copas las rondas futuras dependen del sorteo. Los archivos históricos de Flashscore tienen cobertura parcial por paginación. La guía de [La Vanguardia](https://www.lavanguardia.com/deportes-hoy/) aporta canales españoles cuando coinciden la competición, los dos equipos y la hora del partido. Su cobertura no incluye todos los cruces. La app muestra «Canal por confirmar» cuando falta evidencia.

### Alternativas estudiadas

- **GitHub Actions y Pages** permite ejecutar Python y alojar el resultado en el mismo repositorio público, con runners estándar y sin contratar otro servicio. El cron, la persistencia, la publicación y el estado de ejecución se pueden auditar en GitHub. [Documentación de la programación](https://docs.github.com/actions/using-workflows/events-that-trigger-workflows#schedule)
- **Cloudflare Workers Cron y almacenamiento** podría ejecutar el cron sin depender de un ordenador. Añade una cuenta, un despliegue y un almacén persistente. El plan gratuito tiene límites de CPU y operaciones que se deben considerar para el volumen de consultas. [Cron Triggers](https://developers.cloudflare.com/workers/configuration/cron-triggers/)
- **APIs deportivas**. ESPN sirvió la clasificación de Champions y partidos de Copa, pero varias consultas de rango fallaron y la TV devuelta era de EE. UU. Football-Data.org ofrece un plan gratuito para ciertas competiciones de fútbol y requiere token. Su catálogo gratuito por sí solo resulta insuficiente para las seis competiciones y TV española. Las rutas probadas de Sofascore, RFEF, Euroliga y guías de TV devolvieron bloqueos en este entorno. [Cobertura de Football-Data.org](https://www.football-data.org/coverage)
- Un temporizador en el iPad o una tarea local requiere que el dispositivo pueda ejecutarla. La actualización está configurada en un servicio externo.

No se contrató ningún servicio. Consulta [PRUEBAS.md](PRUEBAS.md) para el estado de validación.
