"""Part B of the picking-app course: owning the code. Plus the coverage review (C1) and the final exam."""
from lessons_a import T, Q

B = []

B.append({
    "id": "B1", "part": "B", "minutes": 10, "videos": [], "diagram": True,
    "title": T("Architecture in one picture", "La arquitectura en una imagen"),
    "summary": T(
        "One Flask process per app, behind IAP, max one instance. It reads Plex's REST API live, three lists from our "
        "BigQuery copy, and keeps every change as a row in PlexOps.pick_events, folded in memory.",
        "Un proceso Flask por app, detrás de IAP, máximo una instancia. Lee la API REST de Plex en vivo, tres listas de "
        "nuestra copia en BigQuery, y guarda cada cambio como una fila en PlexOps.pick_events, procesada en memoria."),
    "narration": T(
        "Part B is for you as the maintainer. Start with the whole picture. "
        "The app lives in deploy slash picking tracker. Three Python files matter. app dot py has the routes, the Plex "
        "reads, the caches and the safeguards. tracker dot py is pure logic with no input or output: the rules, the "
        "suggestion, job sets, and the fold that turns events into picks. That is why it is the easiest file to test. "
        "store dot py is the event store. The Plex client, plex api dot py, is shared with the old move app folder. "
        "Reads come from two places. Plex's REST API, live: jobs, operations, bills of materials, employees, "
        "locations, containers and lots. The job list has about five thousand seven hundred jobs and comes in one "
        "second; the API ignores the number filter, so the app reads all and caches them. Three things the API lacks "
        "come from our BigQuery copy of Plex: workcenter groups, location groups and job sets, refreshed by the "
        "morning ETL. "
        "Writes go to one place: the table PlexOps dot pick events. It is append only. Every change, a pick created, a "
        "tick, a done, a config change, is one row. On start the app reads all rows and folds them into memory. A "
        "write reaches BigQuery before memory changes, in about a hundred and thirty milliseconds. "
        "That is why the service runs with max instances one. Two instances would each hold their own memory and "
        "disagree. If the app ever needs more instances or faster writes, the answer is Firestore, not a second "
        "instance. "
        "In front of everything is Google's Identity-Aware Proxy. Only signed-in company accounts reach the app, and "
        "the app verifies IAP's signed header to know who is acting. "
        "Two Cloud Run services run the same image: picking app for Plex TEST and picking app prod for Plex PROD.",
        "La parte B es para ti como responsable. Empieza con la imagen completa. "
        "La app vive en deploy diagonal picking tracker. Importan tres archivos de Python. app punto py tiene las rutas, "
        "las lecturas de Plex, las cachés y las protecciones. tracker punto py es lógica pura sin entrada ni salida: las "
        "reglas, la sugerencia, los job sets, y el fold que convierte eventos en picks. Por eso es el archivo más fácil "
        "de probar. store punto py es el almacén de eventos. El cliente de Plex, plex api punto py, se comparte con la "
        "carpeta de la app vieja de movimientos. "
        "Las lecturas vienen de dos lugares. La API REST de Plex, en vivo: jobs, operaciones, listas de materiales, "
        "empleados, ubicaciones, contenedores y lotes. La lista de jobs tiene unos cinco mil setecientos jobs y llega "
        "en un segundo; la API ignora el filtro por número, así que la app lee todos y los guarda. Tres cosas que la "
        "API no tiene vienen de nuestra copia de Plex en BigQuery: grupos de centros de trabajo, grupos de ubicaciones "
        "y job sets, actualizados por el ETL de la mañana. "
        "Las escrituras van a un lugar: la tabla PlexOps punto pick events. Es de solo agregar. Cada cambio, un pick "
        "creado, una marca, un terminado, un cambio de configuración, es una fila. Al iniciar, la app lee todas las "
        "filas y las procesa en memoria. Una escritura llega a BigQuery antes de que cambie la memoria, en unos ciento "
        "treinta milisegundos. "
        "Por eso el servicio corre con máximo una instancia. Dos instancias tendrían cada una su propia memoria y no "
        "estarían de acuerdo. Si la app algún día necesita más instancias o escrituras más rápidas, la respuesta es "
        "Firestore, no una segunda instancia. "
        "Delante de todo está el Identity-Aware Proxy de Google. Solo cuentas de la empresa con sesión llegan a la app, "
        "y la app verifica el encabezado firmado de IAP para saber quién actúa. "
        "Dos servicios de Cloud Run corren la misma imagen: picking app para Plex TEST y picking app prod para Plex PROD."),
    "keypoints": T(
        ["app.py = routes, Plex reads, caches, safeguards. tracker.py = pure logic (tested). store.py = event store.",
         "Live REST GETs: jobs (all ~5,700, cached), operations, BOMs, employees, locations, containers, lots.",
         "BigQuery copy (morning ETL): workcenter groups, location groups, job sets. PlexProd for prod, PlexTest for test.",
         "State = PlexOps.pick_events, append-only, folded in memory; write before apply (~130 ms).",
         "--max-instances=1 on purpose; more would need Firestore. IAP in front; the app verifies the IAP JWT."],
        ["app.py = rutas, lecturas de Plex, cachés, protecciones. tracker.py = lógica pura (con pruebas). store.py = almacén de eventos.",
         "Lecturas REST en vivo: jobs (todos ~5,700, en caché), operaciones, BOMs, empleados, ubicaciones, contenedores, lotes.",
         "Copia en BigQuery (ETL de la mañana): grupos de centros, grupos de ubicaciones, job sets. PlexProd para prod, PlexTest para test.",
         "Estado = PlexOps.pick_events, solo agregar, procesado en memoria; escribir antes de aplicar (~130 ms).",
         "--max-instances=1 a propósito; más requeriría Firestore. IAP adelante; la app verifica el JWT de IAP."]),
    "code": [
        {"file": "deploy/picking_tracker/app.py", "find": "def who() -> str:", "n": 17,
         "note": T("Who is acting: the verified IAP token, or the plain header when running locally.",
                   "Quién actúa: el token de IAP verificado, o el encabezado simple al correr localmente.")},
    ],
    "quiz": [
        Q(T("Why is max-instances 1?", "¿Por qué max-instances es 1?"),
          [T("To save money", "Para ahorrar dinero"), T("State is folded in one process's memory; two would disagree", "El estado está en la memoria de un proceso; dos no coincidirían"),
           T("Plex allows one connection", "Plex permite una conexión"), T("IAP requires it", "IAP lo requiere")], 1,
          T("More instances means moving state to Firestore first.", "Más instancias significa mover el estado a Firestore primero.")),
        Q(T("Which of these comes from the BigQuery copy, not the REST API?", "¿Cuál viene de la copia en BigQuery, no de la API REST?"),
          [T("Containers", "Contenedores"), T("Job set members", "Miembros de job sets"), T("BOMs", "BOMs"), T("Employees", "Empleados")], 1,
          T("The API has no job sets, workcenter groups or location groups.", "La API no tiene job sets, grupos de centros ni grupos de ubicaciones.")),
        Q(T("A BigQuery insert fails while saving a tick. What is in memory?", "Falla un insert en BigQuery al guardar una marca. ¿Qué queda en memoria?"),
          [T("The tick", "La marca"), T("Nothing changed: write first, then apply", "Nada cambió: primero escribir, luego aplicar"),
           T("Half the tick", "Media marca"), T("A retry queue", "Una cola de reintentos")], 1,
          T("store.add raises before appending; the user sees “Not saved”.", "store.add falla antes de agregar; el usuario ve “Not saved”.")),
        Q(T("Which file would you unit-test a rule change in?", "¿En qué archivo probarías un cambio de regla?"),
          [T("app.py", "app.py"), T("tracker.py (pure, no I/O)", "tracker.py (puro, sin E/S)"), T("store.py", "store.py"), T("deploy.sh", "deploy.sh")], 1,
          T("tests/test_picking_tracker.py tests it without Plex or BigQuery.", "tests/test_picking_tracker.py lo prueba sin Plex ni BigQuery.")),
        Q(T("How does the app know who pressed a button in production?", "¿Cómo sabe la app quién presionó un botón en producción?"),
          [T("A cookie it set", "Una cookie propia"), T("The IAP JWT, verified against Google's keys", "El JWT de IAP, verificado con las llaves de Google"),
           T("The IP address", "La dirección IP"), T("Plex login", "El login de Plex")], 1,
          T("PICK_IAP_REQUIRED=1: an unverified request cannot write.", "PICK_IAP_REQUIRED=1: una petición no verificada no puede escribir.")),
    ],
    "tasks": [
        {"id": "B1-1", "text": T("Open the three files and read each one's top docstring.", "Abre los tres archivos y lee el docstring de arriba de cada uno.")},
        {"id": "B1-2", "text": T("Read docs/PICKING_TRACKER.md sections “Two apps” and “Where the code lives”.", "Lee en docs/PICKING_TRACKER.md las secciones “Two apps” y “Where the code lives”.")},
    ],
    "teachback": T("Draw the picture from memory: tablet → IAP → app → Plex / BigQuery copy / pick_events.",
                   "Dibuja la imagen de memoria: tablet → IAP → app → Plex / copia en BigQuery / pick_events."),
})

B.append({
    "id": "B2", "part": "B", "minutes": 12, "videos": [],
    "title": T("Code tour: tracker.py", "Recorrido del código: tracker.py"),
    "summary": T(
        "Every decision the app makes about stock lives in tracker.py: DEFAULT_RULES, classify, units, suggest, "
        "set_lines, compare_sets, and the fold of events into picks.",
        "Cada decisión de la app sobre inventario vive en tracker.py: DEFAULT_RULES, classify, units, suggest, "
        "set_lines, compare_sets, y el fold de eventos a picks."),
    "narration": T(
        "tracker dot py is about six hundred and sixty lines, and it is the file to know best. "
        "It starts with DEFAULT RULES: Jennilyn's lists from her requirements document and the December decisions, "
        "each with a comment saying who decided what and when. Admin overrides them; rules from merges the two. "
        "classify takes every container of a part and returns each with eligible true or false and, when false, the "
        "reason. The checks run in a fixed order, and the first that matches is the reason the creator sees. "
        "units turns eligible containers into pick units: loose containers, and pallets split by lot. suggest walks "
        "the lots oldest first and uses up what cannot cover; fill lot picks the smallest unit that covers inside the "
        "lot that can. describe writes the sentence in the Suggested pick column. "
        "set lines and compare sets are the job-set logic from change requests one and four. "
        "The second half is state. fold walks events in time order and builds every pick: create makes it, then "
        "assign, edit, select, item done and item short, drop off, reopen, leave off, problem, cancel and reopen each "
        "change it. summarize gives the status: Cancelled, Done, In progress or Not started. reserved serials is the "
        "one-open-pick-per-container rule. fold config builds the Admin lists from config events, and active removes "
        "voided events before any fold. "
        "Because nothing here touches Plex or BigQuery, every rule has a unit test, and a change to a rule should "
        "start with a failing test.",
        "tracker punto py tiene unas seiscientas sesenta líneas, y es el archivo que más debes conocer. "
        "Empieza con DEFAULT RULES: las listas de Jennilyn de su documento de requisitos y las decisiones de diciembre, "
        "cada una con un comentario de quién decidió qué y cuándo. Admin las reemplaza; rules from junta las dos. "
        "classify toma cada contenedor de una parte y devuelve cada uno con elegible verdadero o falso y, si es falso, "
        "la razón. Las revisiones corren en un orden fijo, y la primera que aplica es la razón que ve quien crea. "
        "units convierte los contenedores elegibles en unidades de pick: contenedores sueltos, y tarimas separadas por "
        "lote. suggest recorre los lotes del más viejo al más nuevo y usa completo lo que no cubre; fill lot elige la "
        "unidad más pequeña que cubre dentro del lote que sí puede. describe escribe la frase de la columna Suggested pick. "
        "set lines y compare sets son la lógica de job sets de las solicitudes uno y cuatro. "
        "La segunda mitad es el estado. fold recorre los eventos en orden de tiempo y construye cada pick: create lo "
        "hace, y luego assign, edit, select, item done e item short, drop off, reopen, leave off, problem, cancel y "
        "reopen lo cambian. summarize da el estado: Cancelled, Done, In progress o Not started. reserved serials es la "
        "regla de un pick abierto por contenedor. fold config arma las listas de Admin a partir de eventos de "
        "configuración, y active quita los eventos anulados antes de cualquier fold. "
        "Como nada aquí toca Plex ni BigQuery, cada regla tiene una prueba unitaria, y un cambio de regla debería "
        "empezar con una prueba que falla."),
    "keypoints": T(
        ["DEFAULT_RULES carries who decided each list and when; rules_from() merges Admin's overrides.",
         "classify(): the eligibility checks in order; the first match is the reason shown.",
         "units() → suggest() → _fill_lot(): the 12-03 suggestion; describe() writes the plan sentence.",
         "set_lines() (CR1) and compare_sets() (CR4).",
         "active() → fold() → summarize(); reserved_serials(); fold_config(); fold_schedule() (CR5 runs)."],
        ["DEFAULT_RULES dice quién decidió cada lista y cuándo; rules_from() junta los cambios de Admin.",
         "classify(): las revisiones de elegibilidad en orden; la primera que aplica es la razón mostrada.",
         "units() → suggest() → _fill_lot(): la sugerencia del 12-03; describe() escribe la frase del plan.",
         "set_lines() (CR1) y compare_sets() (CR4).",
         "active() → fold() → summarize(); reserved_serials(); fold_config(); fold_schedule() (corridas de CR5)."]),
    "code": [
        {"file": "deploy/picking_tracker/tracker.py", "find": "def units(cands", "n": 27,
         "note": T("Pick units: a pallet with two lots is two units.", "Unidades de pick: una tarima con dos lotes son dos unidades.")},
        {"file": "deploy/picking_tracker/tracker.py", "find": "def fold(events", "n": 62,
         "note": T("Events → picks. Every event kind is one branch.", "Eventos → picks. Cada tipo de evento es una rama.")},
        {"file": "deploy/picking_tracker/tracker.py", "find": "def summarize(p", "n": 18,
         "note": T("The four statuses.", "Los cuatro estados.")},
    ],
    "quiz": [
        Q(T("A container is on hold AND expired. Which reason shows?", "Un contenedor está en Hold Y caducado. ¿Qué razón se muestra?"),
          [T("expired", "expired"), T("Hold (status is checked before expiry)", "Hold (el estado se revisa antes de la caducidad)"), T("Both", "Ambas"), T("None", "Ninguna")], 1,
          T("classify() returns the first matching check.", "classify() devuelve la primera revisión que aplica.")),
        Q(T("All of a pick's items are done or short, and one is left off. Status?", "Todos los materiales de un pick están done o short, y uno se quitó. ¿Estado?"),
          [T("In progress", "In progress"), T("Done (left-off items don't count)", "Done (los materiales quitados no cuentan)"), T("Cancelled", "Cancelled"), T("Not started", "Not started")], 1,
          T("summarize() ignores ITEM_OFF.", "summarize() ignora ITEM_OFF.")),
        Q(T("Which function enforces “one open pick per container”?", "¿Qué función aplica “un pick abierto por contenedor”?"),
          [T("suggest", "suggest"), T("reserved_serials (used by classify and held_elsewhere)", "reserved_serials (la usan classify y held_elsewhere)"), T("fold_config", "fold_config"), T("describe", "describe")], 1,
          T("It lists serials on open items of open picks.", "Lista las series en materiales abiertos de picks abiertos.")),
        Q(T("Where does a void event take effect?", "¿Dónde tiene efecto un evento void?"),
          [T("It deletes rows", "Borra filas"), T("active() drops it and the events it names before folding", "active() lo quita junto con los eventos que nombra antes del fold"),
           T("In Plex", "En Plex"), T("Only in reports", "Solo en reportes")], 1,
          T("Nothing is deleted; voids are skipped at fold time.", "Nada se borra; los void se saltan al hacer el fold.")),
        Q(T("You must change “oldest first” to “nearest location first”. Where?", "Debes cambiar “lo más viejo primero” por “la ubicación más cercana primero”. ¿Dónde?"),
          [T("Admin", "Admin"), T("tracker.units / suggest, with tests, after Jennilyn decides", "tracker.units / suggest, con pruebas, después de que Jennilyn decida"),
           T("templates", "templates"), T("Terraform", "Terraform")], 1,
          T("Order is code and a business rule: decision, test, code, docs together.", "El orden es código y regla de negocio: decisión, prueba, código y documentos juntos.")),
    ],
    "tasks": [
        {"id": "B2-1", "text": T("Read tracker.py top to bottom once (about 40 minutes).", "Lee tracker.py de principio a fin una vez (unos 40 minutos).")},
        {"id": "B2-2", "text": T("Write a new test for suggest() with your own lots and run it.", "Escribe una prueba nueva para suggest() con tus propios lotes y córrela.")},
    ],
    "teachback": T("Name every event kind fold() handles and what each changes.", "Nombra cada tipo de evento que maneja fold() y qué cambia cada uno."),
})

B.append({
    "id": "B3", "part": "B", "minutes": 9, "videos": [],
    "title": T("Events and the store", "Eventos y el store"),
    "summary": T(
        "store.add writes one row, then applies it under a lock, with a guard that sees the state first. A version "
        "number tells every open page that something changed.",
        "store.add escribe una fila, luego la aplica bajo un candado, con una protección que ve el estado antes. Un "
        "número de versión le dice a cada página abierta que algo cambió."),
    "narration": T(
        "Every change in the app goes through one function: store dot add. Learn its order by heart. "
        "First it makes the row: an event id, the time in UTC, the environment, the pick id, the kind, the actor, the "
        "picker, the item number, the data as JSON, and the Cloud Run revision. "
        "Then it takes the write lock. Inside the lock, the guard runs on the pick as it is right now. A guard returns "
        "a refusal message or nothing. A refusal raises Refused and nothing is written. That is how a double tap, or "
        "two devices at once, can never write two done events. "
        "Then the row is written to BigQuery, or to a local file when PICK STORE is file. Only after the write "
        "succeeds is the event appended in memory, and the picks are folded again from all active events. Folding "
        "everything takes milliseconds. The version number goes up by one. "
        "Last, one structured log line, pick event and the kind, with the event id. That id is what you need to undo "
        "something later. "
        "The version is what the pages poll every ten seconds through api slash version. A new version means the board "
        "or the list swaps in fresh content. "
        "Config is stored the same way, with the pick id underscore config. Blend schedule runs use pick ids starting "
        "with underscore sched underscore, which fold ignores. "
        "If the write fails, the caller logs pick event write failed. That exact phrase is what the alert watches.",
        "Cada cambio en la app pasa por una función: store punto add. Aprende su orden de memoria. "
        "Primero arma la fila: un id de evento, la hora en UTC, el ambiente, el id del pick, el tipo, quién actúa, el "
        "picker, el número de material, los datos como JSON, y la revisión de Cloud Run. "
        "Luego toma el candado de escritura. Dentro del candado, la protección corre sobre el pick como está ahora. Una "
        "protección devuelve un mensaje de rechazo o nada. Un rechazo lanza Refused y no se escribe nada. Así un doble "
        "toque, o dos dispositivos a la vez, nunca pueden escribir dos eventos done. "
        "Luego la fila se escribe en BigQuery, o en un archivo local cuando PICK STORE es file. Solo después de que la "
        "escritura funciona, el evento se agrega en memoria, y los picks se vuelven a procesar desde todos los eventos "
        "activos. Procesar todo toma milisegundos. El número de versión sube en uno. "
        "Al final, una línea de log estructurada, pick event y el tipo, con el id del evento. Ese id es lo que necesitas "
        "para deshacer algo después. "
        "La versión es lo que las páginas consultan cada diez segundos en api diagonal version. Una versión nueva "
        "significa que el tablero o la lista cambia su contenido. "
        "La configuración se guarda igual, con el id de pick guion bajo config. Las corridas del blend schedule usan "
        "ids que empiezan con guion bajo sched guion bajo, que el fold ignora. "
        "Si la escritura falla, quien llama registra pick event write failed. Esa frase exacta es la que vigila la alerta."),
    "keypoints": T(
        ["Order: build row → lock → guard → write → append → fold all → version+1 → log line.",
         "guard(pick) under the lock; a message raises Refused and writes nothing (double taps, two devices).",
         "PICK_STORE=bigquery (PlexOps.pick_events) or file (JSONL, local).",
         "Log “pick event <kind>” with event_id; failures log “pick event write failed” (the alert's filter).",
         "Special pick ids: _config (Admin), _sched_… (blend schedule runs)."],
        ["Orden: armar fila → candado → protección → escribir → agregar → fold de todo → versión+1 → línea de log.",
         "guard(pick) bajo el candado; un mensaje lanza Refused y no escribe nada (doble toque, dos dispositivos).",
         "PICK_STORE=bigquery (PlexOps.pick_events) o file (JSONL, local).",
         "Log “pick event <kind>” con event_id; los fallos registran “pick event write failed” (el filtro de la alerta).",
         "Ids especiales: _config (Admin), _sched_… (corridas del blend schedule)."]),
    "code": [
        {"file": "deploy/picking_tracker/store.py", "find": "    def add(self, pick_id", "n": 33,
         "note": T("The one write path.", "El único camino de escritura.")},
        {"file": "deploy/picking_tracker/app.py", "find": "def _write(fn):", "n": 14,
         "note": T("How routes call it: Refused becomes a message; any other failure is logged for the alert.",
                   "Cómo lo llaman las rutas: Refused se vuelve un mensaje; cualquier otro fallo se registra para la alerta.")},
    ],
    "quiz": [
        Q(T("Which comes first inside store.add?", "¿Qué va primero dentro de store.add?"),
          [T("Append to memory", "Agregar a memoria"), T("Guard, then write to BigQuery", "Protección, luego escribir en BigQuery"),
           T("Log line", "Línea de log"), T("Version + 1", "Versión + 1")], 1,
          T("Memory changes only after a successful write.", "La memoria cambia solo después de una escritura exitosa.")),
        Q(T("Why does the guard run inside the lock?", "¿Por qué la protección corre dentro del candado?"),
          [T("Speed", "Velocidad"), T("So two simultaneous requests can't both pass the check (12-07 audit)", "Para que dos peticiones simultáneas no pasen ambas la revisión (auditoría 12-07)"),
           T("BigQuery requires it", "BigQuery lo requiere"), T("Logging", "Logging")], 1,
          T("Checking outside the lock let two taps write two item_done events.", "Revisar fuera del candado dejaba que dos toques escribieran dos item_done.")),
        Q(T("You need to undo a creator's mistaken cancel. What do you need from the logs?", "Debes deshacer una cancelación equivocada. ¿Qué necesitas de los logs?"),
          [T("The pick name", "El nombre del pick"), T("The event_id of the cancel", "El event_id de la cancelación"), T("The revision", "La revisión"), T("The IP", "La IP")], 1,
          T("picking_admin.py void --event <id>.", "picking_admin.py void --event <id>.")),
        Q(T("What do open pages poll to know something changed?", "¿Qué consultan las páginas abiertas para saber que algo cambió?"),
          [T("BigQuery", "BigQuery"), T("/api/version (store.version)", "/api/version (store.version)"), T("Plex", "Plex"), T("/health", "/health")], 1,
          T("Every 10 s from base.html.", "Cada 10 s desde base.html.")),
        Q(T("What exact text does the write-failure alert match?", "¿Qué texto exacto busca la alerta de fallos de escritura?"),
          [T("ERROR", "ERROR"), T("pick event write failed", "pick event write failed"), T("Not saved", "Not saved"), T("Refused", "Refused")], 1,
          T("Terraform's log metric picking_app_write_failures. Don't reword the log line.", "La métrica de log picking_app_write_failures de Terraform. No cambies el texto del log.")),
    ],
    "tasks": [
        {"id": "B3-1", "text": T("Run the app locally with PICK_STORE=file and read the JSONL it writes.", "Corre la app localmente con PICK_STORE=file y lee el JSONL que escribe.")},
        {"id": "B3-2", "text": T("Query the last 20 rows of PlexOps.pick_events for env='test'.", "Consulta las últimas 20 filas de PlexOps.pick_events con env='test'.")},
    ],
    "teachback": T("Explain to a developer why there is no UPDATE or DELETE anywhere in the store.", "Explícale a un desarrollador por qué no hay UPDATE ni DELETE en el store."),
})

B.append({
    "id": "B4", "part": "B", "minutes": 10, "videos": [],
    "title": T("Code tour: app.py safeguards", "Recorrido del código: protecciones de app.py"),
    "summary": T(
        "Around the routes sit the guards that the audits added: role decorators, CSRF and once tokens, safe Plex "
        "reads, per-key caches, friendly error pages and the last-seen page cache.",
        "Alrededor de las rutas están las protecciones que agregaron las auditorías: decoradores de rol, tokens CSRF y "
        "once, lecturas seguras de Plex, cachés por llave, páginas de error claras y la caché de últimas páginas vistas."),
    "narration": T(
        "app dot py is about two thousand lines. Read it by layers, not top to bottom. "
        "The first layer is identity and roles. who returns the acting email from the verified IAP token. "
        "creator only and scheduler only wrap routes; the approved lists come from Admin, and the bootstrap creators "
        "from an environment variable make sure someone can always get in. "
        "The second layer runs before every request. A POST must carry the session's CSRF token, or the user gets "
        "this page was open too long. Every form also carries a once token, made when the page loaded; a token seen "
        "before is not saved again, and the user reads Already saved. "
        "The third layer is reading Plex. cached keeps a value for a time to live, with one lock per key so ten "
        "tablets asking for the same part make one Plex call. Containers live sixty seconds, lots ten minutes, "
        "workcenter ids an hour. safe wraps a read so a Plex hiccup does not take the page down. When Plex is down, "
        "the error page says so in plain words. "
        "The fourth layer is the tablet checks you met in lesson A6: not yours, bad serials, held elsewhere. "
        "Finally, the service worker, sw dot js. Cloud Run stops the app after a quiet spell, and waking it takes about "
        "six seconds. The worker keeps the last copy of three list screens, the board, Who's picking and Recently "
        "picked, and shows it greyed out, with its time, if the app has not answered within one and a half seconds. "
        "It never caches a picker view, a pick page, Create pick or Admin, where an old copy could mislead. "
        "On start, the app warms its caches: jobs, employees and locations.",
        "app punto py tiene unas dos mil líneas. Léelo por capas, no de arriba abajo. "
        "La primera capa es identidad y roles. who devuelve el correo de quien actúa a partir del token de IAP "
        "verificado. creator only y scheduler only envuelven rutas; las listas aprobadas vienen de Admin, y quienes "
        "crean por bootstrap, desde una variable de entorno, aseguran que alguien siempre pueda entrar. "
        "La segunda capa corre antes de cada petición. Un POST debe traer el token CSRF de la sesión, o el usuario ve "
        "que la página estuvo abierta demasiado tiempo. Cada formulario trae también un token once, hecho al cargar "
        "la página; un token ya visto no se guarda otra vez, y el usuario lee Already saved. "
        "La tercera capa es leer Plex. cached guarda un valor por un tiempo, con un candado por llave para que diez "
        "tablets pidiendo la misma parte hagan una sola llamada a Plex. Los contenedores duran sesenta segundos, los "
        "lotes diez minutos, los ids de centros una hora. safe envuelve una lectura para que una falla de Plex no tumbe "
        "la página. Cuando Plex está caído, la página de error lo dice en palabras simples. "
        "La cuarta capa son las revisiones de la tablet que viste en la lección A6: not yours, bad serials, held elsewhere. "
        "Por último, el service worker, sw punto js. Cloud Run apaga la app después de un rato sin uso, y despertarla "
        "toma unos seis segundos. El worker guarda la última copia de tres pantallas de lista, el tablero, Who's picking "
        "y Recently picked, y la muestra en gris, con su hora, si la app no respondió en un segundo y medio. Nunca guarda "
        "la vista del picker, la página de un pick, Create pick ni Admin, donde una copia vieja podría confundir. "
        "Al iniciar, la app calienta sus cachés: jobs, empleados y ubicaciones."),
    "keypoints": T(
        ["Roles: who() + creator_only / scheduler_only; PICK_BOOTSTRAP_CREATORS always get in.",
         "_guard(): CSRF on every POST; “once” token = double taps saved once.",
         "cached(): TTL + one lock per key. Containers 60 s, lots 10 min, workcenter ids 1 h. safe() keeps pages up.",
         "Tablet checks: not_yours, bad_serials, held_elsewhere.",
         "sw.js: last-seen copies of /, /tablet, /recent after 1.5 s; never picker, pick, create or admin pages."],
        ["Roles: who() + creator_only / scheduler_only; PICK_BOOTSTRAP_CREATORS siempre entran.",
         "_guard(): CSRF en cada POST; token “once” = el doble toque se guarda una vez.",
         "cached(): TTL + un candado por llave. Contenedores 60 s, lotes 10 min, ids de centros 1 h. safe() mantiene las páginas.",
         "Revisiones de la tablet: not_yours, bad_serials, held_elsewhere.",
         "sw.js: copias de /, /tablet, /recent después de 1.5 s; nunca páginas de picker, pick, create ni admin."]),
    "code": [
        {"file": "deploy/picking_tracker/app.py", "find": "@app.before_request", "n": 27,
         "note": T("CSRF and the once token.", "CSRF y el token once.")},
        {"file": "deploy/picking_tracker/app.py", "find": "def cached(key, ttl", "n": 16,
         "note": T("One Plex call per key, however many tablets ask.", "Una llamada a Plex por llave, sin importar cuántas tablets pregunten.")},
        {"file": "deploy/picking_tracker/sw.js", "find": "// Last-seen screens", "n": 12,
         "note": T("What the service worker may and may not show.", "Qué puede y qué no puede mostrar el service worker.")},
    ],
    "quiz": [
        Q(T("A tablet left on Create pick overnight submits in the morning. What happens?", "Una tablet dejada en Create pick toda la noche envía en la mañana. ¿Qué pasa?"),
          [T("Saved with old data", "Se guarda con datos viejos"), T("Saved if the CSRF token is still in the session; a seen once token is refused", "Se guarda si el token CSRF sigue en la sesión; un token once ya visto se rechaza"),
           T("The app crashes", "La app falla"), T("Plex rejects it", "Plex lo rechaza")], 1,
          T("The session keeps its CSRF token 30 days; the once token stops repeats. A missing token shows the “open too long” page.",
            "La sesión guarda su token CSRF 30 días; el token once evita repeticiones. Un token faltante muestra la página “abierta demasiado tiempo”.")),
        Q(T("Ten tablets open the same material at once. How many Plex container calls?", "Diez tablets abren el mismo material a la vez. ¿Cuántas llamadas de contenedores a Plex?"),
          [T("Ten", "Diez"), T("One (per-key lock in cached)", "Una (candado por llave en cached)"), T("Zero", "Cero"), T("Twenty", "Veinte")], 1,
          T("The others wait on the key's lock and reuse the answer.", "Las demás esperan el candado de la llave y reusan la respuesta.")),
        Q(T("Why does sw.js never cache the picker view?", "¿Por qué sw.js nunca guarda la vista del picker?"),
          [T("Too big", "Muy grande"), T("An old copy could show a container another pick has taken", "Una copia vieja podría mostrar un contenedor que otro pick ya tomó"),
           T("IAP forbids it", "IAP lo prohíbe"), T("It has no list", "No tiene lista")], 1,
          T("Only list screens are safe to show stale, greyed out, buttons blocked.", "Solo las listas son seguras de mostrar viejas, en gris, con botones bloqueados.")),
        Q(T("Nobody is on Admin's creator list. Can anyone create?", "No hay nadie en la lista de creadores de Admin. ¿Alguien puede crear?"),
          [T("No one", "Nadie"), T("Yes: PICK_BOOTSTRAP_CREATORS (Emilio, Jennilyn by default)", "Sí: PICK_BOOTSTRAP_CREATORS (Emilio, Jennilyn por defecto)"), T("Everyone", "Todos"), T("Only pickers", "Solo pickers")], 1,
          T("Set by deploy.sh so the app can never lock everyone out.", "Lo pone deploy.sh para que la app nunca deje fuera a todos.")),
        Q(T("Plex times out while loading the board's picker list. What does the user see?", "Plex se tarda al cargar la lista de pickers del tablero. ¿Qué ve el usuario?"),
          [T("A 500 page", "Una página 500"), T("The board, without what failed (safe() returned a default)", "El tablero, sin lo que falló (safe() devolvió un valor por defecto)"),
           T("A blank page", "Una página en blanco"), T("The Plex login", "El login de Plex")], 1,
          T("safe() logs a warning and returns the default.", "safe() registra una advertencia y devuelve el valor por defecto.")),
    ],
    "tasks": [
        {"id": "B4-1", "text": T("List every @creator_only and @scheduler_only route (grep).", "Lista cada ruta @creator_only y @scheduler_only (grep).")},
        {"id": "B4-2", "text": T("Run node tests/picking_sw_test.mjs and read what it checks.", "Corre node tests/picking_sw_test.mjs y lee qué revisa.")},
    ],
    "teachback": T("Name the four layers of app.py and one audit finding behind each.", "Nombra las cuatro capas de app.py y un hallazgo de auditoría detrás de cada una."),
})

B.append({
    "id": "B5", "part": "B", "minutes": 10, "videos": [],
    "title": T("Deploy: two apps, switches, Terraform", "Despliegue: dos apps, switches, Terraform"),
    "summary": T(
        "Terraform owns the table, backups, alert and shift schedulers; deploy.sh builds one image and deploys it to "
        "both services from a clean main. Three switches decide what each app may do.",
        "Terraform maneja la tabla, los respaldos, la alerta y los schedulers de turno; deploy.sh construye una imagen "
        "y la despliega a ambos servicios desde un main limpio. Tres switches deciden qué puede hacer cada app."),
    "narration": T(
        "Deploying has two halves, and the order matters: Terraform first, then the app. "
        "Terraform, through scripts slash deploy dot sh in the primary folder, owns the infrastructure: the pick events "
        "table, the daily backup of it, the log metric and alert for write failures, the picks done view, and the shift "
        "schedulers. Shift on runs every hour at half past, from five thirty to two thirty on weekdays, Mountain time, "
        "and sets the production app's minimum instances to one, so the floor never waits for a cold start. Shift off "
        "at three thirty sets it back to zero. A dedicated service account with a custom role does only that. "
        "The app itself is not in Terraform, because the pinned provider cannot set IAP. deploy slash picking tracker "
        "slash deploy dot sh builds the image once, tagged with the commit, and deploys it. PLEX ENV FOR APP equals "
        "both is the normal deploy; test alone is for an experiment ahead of production. The script refuses to run "
        "unless you are on a clean main, and refuses if the pick events table does not exist yet. It deploys with IAP, "
        "max instances one, and prints the access commands an admin must paste, because the operator account cannot "
        "set IAM. "
        "Three switches. PICK JOBSET, on by default, allows picks by job set. PICK BLEND PICKS, on by default only on "
        "the test app, enables grouped blend picks. PICK PLEX WRITES, on by default only on the test app, enables the "
        "blend schedule's writes. The production app turns the last two on only when someone sets them, after the test "
        "app has proven them. "
        "If the two apps run different builds for two days, the watchdog emails, so test never drifts far ahead.",
        "Desplegar tiene dos mitades, y el orden importa: primero Terraform, luego la app. "
        "Terraform, con scripts diagonal deploy punto sh en la carpeta principal, maneja la infraestructura: la tabla "
        "pick events, su respaldo diario, la métrica de log y la alerta de fallos de escritura, la vista picks done, y "
        "los schedulers de turno. Shift on corre cada hora a la media, de las cinco y media a las dos y media en días "
        "hábiles, hora de Montaña, y pone el mínimo de instancias de la app de producción en uno, así la planta nunca "
        "espera un arranque en frío. Shift off a las tres y media lo regresa a cero. Una cuenta de servicio dedicada "
        "con un rol propio hace solo eso. "
        "La app en sí no está en Terraform, porque el proveedor fijado no puede poner IAP. deploy diagonal picking "
        "tracker diagonal deploy punto sh construye la imagen una vez, etiquetada con el commit, y la despliega. PLEX "
        "ENV FOR APP igual a both es el despliegue normal; test solo es para un experimento adelantado a producción. El "
        "script se niega a correr si no estás en un main limpio, y si la tabla pick events todavía no existe. Despliega "
        "con IAP, máximo una instancia, e imprime los comandos de acceso que un administrador debe pegar, porque la "
        "cuenta operadora no puede poner IAM. "
        "Tres switches. PICK JOBSET, encendido por defecto, permite picks por job set. PICK BLEND PICKS, encendido por "
        "defecto solo en la app de prueba, activa los picks de mezcla agrupados. PICK PLEX WRITES, encendido por "
        "defecto solo en la app de prueba, activa las escrituras del blend schedule. La app de producción enciende los "
        "dos últimos solo cuando alguien los pone, después de que la app de prueba los probó. "
        "Si las dos apps corren builds distintos por dos días, el watchdog manda un correo, así prueba nunca se adelanta mucho."),
    "keypoints": T(
        ["Order: ./scripts/deploy.sh (Terraform) first, then PLEX_ENV_FOR_APP=both ./deploy/picking_tracker/deploy.sh from a clean main.",
         "Terraform: pick_events, backup_pick_events_daily, picking_app_write_failures + alert, picks_done, picking-app-shift-on/-off.",
         "Shift on: “30 5-14 * * 1-5” MT → minInstanceCount 1 on picking-app-prod; shift off 15:30 → 0.",
         "Switches: PICK_JOBSET (on), PICK_BLEND_PICKS and PICK_PLEX_WRITES (on for test only by default).",
         "IAP: claude-operator cannot set IAM; the script prints the commands for an admin. Watchdog: builds differ ≥ 2 days → email."],
        ["Orden: ./scripts/deploy.sh (Terraform) primero, luego PLEX_ENV_FOR_APP=both ./deploy/picking_tracker/deploy.sh desde un main limpio.",
         "Terraform: pick_events, backup_pick_events_daily, picking_app_write_failures + alerta, picks_done, picking-app-shift-on/-off.",
         "Shift on: “30 5-14 * * 1-5” MT → minInstanceCount 1 en picking-app-prod; shift off 15:30 → 0.",
         "Switches: PICK_JOBSET (encendido), PICK_BLEND_PICKS y PICK_PLEX_WRITES (encendidos solo en test por defecto).",
         "IAP: claude-operator no puede poner IAM; el script imprime los comandos para un admin. Watchdog: builds distintos ≥ 2 días → correo."]),
    "code": [
        {"file": "deploy/picking_tracker/app.py", "find": "JOBSET_PICKS = os.environ", "n": 6,
         "note": T("The three switches and their defaults.", "Los tres switches y sus valores por defecto.")},
        {"file": "deploy/picking_tracker/deploy.sh", "find": "case \"${PLEX_ENV_FOR_APP:-}\" in", "n": 6,
         "note": T("both, test or prod.", "both, test o prod.")},
        {"file": "watchdog.py", "find": "def picking_apps_drift(", "n": 13,
         "note": T("The drift check.", "La revisión de diferencia de builds.")},
    ],
    "quiz": [
        Q(T("You add a column to pick_events. What runs first?", "Agregas una columna a pick_events. ¿Qué corre primero?"),
          [T("deploy.sh", "deploy.sh"), T("Terraform via ./scripts/deploy.sh", "Terraform con ./scripts/deploy.sh"), T("Cloud Build", "Cloud Build"), T("Nothing", "Nada")], 1,
          T("The app would write a column that doesn't exist yet.", "La app escribiría una columna que todavía no existe.")),
        Q(T("You run deploy.sh from ptbq-picking-tracker on dev-picking-tracker. Result?", "Corres deploy.sh desde ptbq-picking-tracker en dev-picking-tracker. ¿Resultado?"),
          [T("Deploys the branch", "Despliega la rama"), T("Refused: run from a clean main", "Se rechaza: correr desde un main limpio"), T("Deploys test only", "Despliega solo test"), T("Asks for confirmation", "Pide confirmación")], 1,
          T("Only merged code reaches the apps.", "Solo el código mezclado llega a las apps.")),
        Q(T("Why is production warm from 5:30 to 15:30 on weekdays?", "¿Por qué producción está encendida de 5:30 a 15:30 en días hábiles?"),
          [T("Plex requires it", "Plex lo requiere"), T("Shift schedulers set min instances 1, so no ~6 s cold start on the floor", "Los schedulers de turno ponen mínimo 1, así no hay arranque en frío de ~6 s en la planta"),
           T("Backups", "Respaldos"), T("Watchdog", "Watchdog")], 1,
          T("Outside the shift it scales to zero and sw.js covers the wake-up.", "Fuera del turno baja a cero y sw.js cubre el arranque.")),
        Q(T("To turn on grouped blend picks in production you…", "Para encender los picks de mezcla agrupados en producción…"),
          [T("Edit Admin", "Editas Admin"), T("Set PICK_BLEND_PICKS=1 on picking-app-prod (after the test app proved it)", "Pones PICK_BLEND_PICKS=1 en picking-app-prod (después de probarlo en la app de prueba)"),
           T("Change Terraform", "Cambias Terraform"), T("Can't", "No se puede")], 1,
          T("Decision 12-11: production has CR1-CR3; CR4 after Tuesday.", "Decisión 12-11: producción tiene CR1-CR3; CR4 después del martes.")),
        Q(T("Test runs build A, production build B for three days. What happens?", "Prueba corre el build A y producción el B por tres días. ¿Qué pasa?"),
          [T("Nothing", "Nada"), T("The watchdog emails: deploy both, or note why test is ahead", "El watchdog manda correo: despliega ambas, o anota por qué prueba va adelante"),
           T("Production auto-updates", "Producción se actualiza sola"), T("Test rolls back", "Prueba se revierte")], 1,
          T("PICKING_DRIFT_DAYS = 2.", "PICKING_DRIFT_DAYS = 2.")),
    ],
    "tasks": [
        {"id": "B5-1", "text": T("Read terraform/main.tf from resource \"google_bigquery_table\" \"pick_events\" to the shift schedulers.",
                                 "Lee terraform/main.tf desde resource \"google_bigquery_table\" \"pick_events\" hasta los schedulers de turno.")},
        {"id": "B5-2", "text": T("Read deploy.sh fully; list every env var it sets.", "Lee deploy.sh completo; lista cada variable de entorno que pone.")},
        {"id": "B5-3", "text": T("gcloud run services describe picking-app-prod: find the image tag and env vars (read-only).",
                                 "gcloud run services describe picking-app-prod: encuentra el tag de la imagen y las variables (solo lectura).")},
    ],
    "teachback": T("Explain to Jennilyn what “deploy both” means and why test can be one step ahead.",
                   "Explícale a Jennilyn qué significa “desplegar ambas” y por qué prueba puede ir un paso adelante."),
})

B.append({
    "id": "B6", "part": "B", "minutes": 11, "videos": [],
    "title": T("Operating it: alerts, undo, backups, rollback", "Operarla: alertas, deshacer, respaldos, reversión"),
    "summary": T(
        "When something goes wrong: read the logs and pick_events, undo a creator action with picking_admin.py "
        "(a void event, then restart), restore from the backup layers, or roll a revision back.",
        "Cuando algo sale mal: lee los logs y pick_events, deshaz una acción con picking_admin.py (un evento void, "
        "luego reiniciar), restaura desde las capas de respaldo, o regresa a una revisión anterior."),
    "narration": T(
        "This lesson is your runbook. "
        "If the app cannot save, the alert fires and an email says Picking app could not save a change. Users see Not "
        "saved, nothing changed, try again. Look at the Cloud Run logs for pick event write failed: usually BigQuery "
        "permissions or quota. "
        "If a creator did something by mistake, for example cancelled the wrong pick or removed a rule, use scripts "
        "slash picking admin dot py. history lists events, filtered by pick, actor or time. show rebuilds one pick as "
        "it was at any moment. void writes a void event that names the mistaken events, with a reason; restore voids "
        "everything on a pick after a given time. Without dash dash yes they only print what they would do. Because "
        "the app reads the table only at start, finish with restart, which makes a new revision with the same image. "
        "Nothing is ever deleted: the original rows stay as evidence. Choose the app with dash dash env prod or test. "
        "If the table itself is damaged, there are five layers: BigQuery time travel for seven days, the daily snapshot "
        "Backups dot PlexOps pick events daily, kept thirty five days, the weekly snapshot, kept ninety, and the weekly "
        "off-project copy in the disaster recovery project, kept a hundred and twenty. "
        "If a deploy broke the app, roll back the revision: gcloud run services update traffic, to the previous "
        "revision, a hundred percent. Then fix forward on a branch. "
        "Each morning, check the watchdog digest: it covers the picking apps' builds, and the backup jobs. And when "
        "Plex itself is down, the app shows a clear page; nothing in the app can fix Plex.",
        "Esta lección es tu manual de operación. "
        "Si la app no puede guardar, la alerta se dispara y un correo dice Picking app could not save a change. Los "
        "usuarios ven Not saved, nada cambió, intenta otra vez. Busca en los logs de Cloud Run pick event write failed: "
        "normalmente son permisos o cuota de BigQuery. "
        "Si quien crea hizo algo por error, por ejemplo canceló el pick equivocado o quitó una regla, usa scripts "
        "diagonal picking admin punto py. history lista eventos, filtrados por pick, actor o tiempo. show reconstruye un "
        "pick como estaba en cualquier momento. void escribe un evento void que nombra los eventos equivocados, con una "
        "razón; restore anula todo lo de un pick después de una hora dada. Sin guion guion yes solo imprimen lo que "
        "harían. Como la app lee la tabla solo al iniciar, termina con restart, que hace una revisión nueva con la misma "
        "imagen. Nunca se borra nada: las filas originales quedan como evidencia. Elige la app con guion guion env prod o test. "
        "Si la tabla misma está dañada, hay cinco capas: time travel de BigQuery por siete días, el snapshot diario "
        "Backups punto PlexOps pick events daily, guardado treinta y cinco días, el snapshot semanal, guardado noventa, "
        "y la copia semanal fuera del proyecto en el proyecto de recuperación, guardada ciento veinte. "
        "Si un despliegue rompió la app, regresa la revisión: gcloud run services update traffic, a la revisión "
        "anterior, al cien por ciento. Luego arregla hacia adelante en una rama. "
        "Cada mañana, revisa el resumen del watchdog: cubre los builds de las apps de picking y los respaldos. Y cuando "
        "Plex mismo está caído, la app muestra una página clara; nada en la app puede arreglar Plex."),
    "keypoints": T(
        ["Alert “Picking app could not save a change” ← log “pick event write failed” (metric picking_app_write_failures).",
         "picking_admin.py: history · show --as-of · void --event … --reason · restore --pick --as-of · restart. --yes to write; --env prod|test.",
         "Undo = void event + restart (the app folds only at start). Nothing deleted.",
         "Backups: time travel 7 d · daily snapshot 35 d · weekly 90 d · DR copy 120 d.",
         "Rollback: gcloud run services update-traffic <service> --to-revisions=<previous>=100, then fix forward."],
        ["Alerta “Picking app could not save a change” ← log “pick event write failed” (métrica picking_app_write_failures).",
         "picking_admin.py: history · show --as-of · void --event … --reason · restore --pick --as-of · restart. --yes para escribir; --env prod|test.",
         "Deshacer = evento void + restart (la app procesa solo al iniciar). Nada se borra.",
         "Respaldos: time travel 7 d · snapshot diario 35 d · semanal 90 d · copia DR 120 d.",
         "Reversión: gcloud run services update-traffic <servicio> --to-revisions=<anterior>=100, luego arreglar hacia adelante."]),
    "code": [
        {"file": "scripts/picking_admin.py", "find": "\"\"\"Picking tracker admin fail-safe", "n": 21,
         "note": T("The admin tool's own manual.", "El manual de la herramienta de admin.")},
        {"file": "deploy/picking_tracker/tracker.py", "find": "def active(events", "n": 7,
         "note": T("How a void takes effect.", "Cómo tiene efecto un void.")},
    ],
    "quiz": [
        Q(T("A creator cancelled the wrong pick at 9:30. Steps?", "Quien crea canceló el pick equivocado a las 9:30. ¿Pasos?"),
          [T("Delete the row in BigQuery", "Borrar la fila en BigQuery"), T("Undo cancel on the pick page, or picking_admin.py void the cancel event, then restart", "Undo cancel en la página del pick, o picking_admin.py void del evento cancel, luego restart"),
           T("Redeploy", "Volver a desplegar"), T("Restore yesterday's snapshot", "Restaurar el snapshot de ayer")], 1,
          T("Undo cancel first if its containers are free; the admin tool when it isn't.", "Primero Undo cancel si sus contenedores están libres; la herramienta de admin si no.")),
        Q(T("You ran void --yes but the app still shows the old state. Why?", "Corriste void --yes pero la app sigue mostrando el estado viejo. ¿Por qué?"),
          [T("It failed", "Falló"), T("The app reads the table only at start: run restart", "La app lee la tabla solo al iniciar: corre restart"), T("Cache 60 s", "Caché de 60 s"), T("IAP", "IAP")], 1,
          T("restart makes a new revision of the same image.", "restart hace una revisión nueva de la misma imagen.")),
        Q(T("Rows written 10 days ago are wrong. Which backup layer?", "Filas escritas hace 10 días están mal. ¿Qué capa de respaldo?"),
          [T("Time travel", "Time travel"), T("The daily snapshot (35 days)", "El snapshot diario (35 días)"), T("None", "Ninguna"), T("Plex", "Plex")], 1,
          T("Time travel reaches back only 7 days.", "Time travel solo llega 7 días atrás.")),
        Q(T("Without --yes, what does picking_admin.py void do?", "Sin --yes, ¿qué hace picking_admin.py void?"),
          [T("Writes anyway", "Escribe de todos modos"), T("Prints what it would do", "Imprime lo que haría"), T("Errors", "Da error"), T("Asks Jennilyn", "Le pregunta a Jennilyn")], 1,
          T("Every write command is a dry run by default.", "Cada comando de escritura es una simulación por defecto.")),
        Q(T("A deploy at 7 AM breaks the tablet. First move?", "Un despliegue a las 7 AM rompe la tablet. ¿Primer paso?"),
          [T("Debug live", "Depurar en vivo"), T("Send traffic back to the previous revision, then fix forward", "Regresar el tráfico a la revisión anterior, luego arreglar hacia adelante"),
           T("Delete the service", "Borrar el servicio"), T("Wait for the shift to end", "Esperar a que termine el turno")], 1,
          T("Revisions keep the old image; the events table is unaffected.", "Las revisiones guardan la imagen vieja; la tabla de eventos no se afecta.")),
    ],
    "tasks": [
        {"id": "B6-1", "text": T("Run picking_admin.py history --env test --limit 20 (read-only).", "Corre picking_admin.py history --env test --limit 20 (solo lectura).")},
        {"id": "B6-2", "text": T("Run show --pick <id> --as-of for a pick before and after a change.", "Corre show --pick <id> --as-of para un pick antes y después de un cambio.")},
        {"id": "B6-3", "text": T("List the revisions of picking-app-prod and note the previous one.", "Lista las revisiones de picking-app-prod y anota la anterior.")},
    ],
    "teachback": T("Walk through undoing a mistaken Admin rule removal, end to end, out loud.", "Explica en voz alta cómo deshacer el borrado equivocado de una regla en Admin, de principio a fin."),
})

B.append({
    "id": "B7", "part": "B", "minutes": 9, "videos": [],
    "title": T("Changing it safely", "Cambiarla con seguridad"),
    "summary": T(
        "Branch dev-picking-tracker in its own folder; a failing test first; run the app locally on Plex TEST; update "
        "CHANGELOG, PICKING_TRACKER.md, the hub tabs and this course; PR; merge; deploy both.",
        "Rama dev-picking-tracker en su propia carpeta; primero una prueba que falla; correr la app localmente en Plex "
        "TEST; actualizar CHANGELOG, PICKING_TRACKER.md, las pestañas del hub y este curso; PR; merge; desplegar ambas."),
    "narration": T(
        "Last maintainer lesson: how to change the app without surprising the floor. "
        "Work in the ptbq picking tracker folder, on the branch dev picking tracker. The git hooks block cross-project "
        "files and a deployable change without a changelog entry. "
        "Start with a test. tests slash test picking tracker dot py covers the rules and the fold, about sixty tests. "
        "tests slash test picking app dot py covers the routes, with Plex faked. test watchdog picking apps covers the "
        "drift check, and picking sw test dot mjs runs the service worker under node. One detail: the tracker's folder "
        "must come first on the Python path, because the old app dot py of the move app has the same name. "
        "Then run it for real on Plex TEST from your laptop: the Plex key from Secret Manager through the operator "
        "account, BigQuery read with the read-only key, PICK STORE equals file so nothing reaches the real table, and "
        "the header X Goog Authenticated User Email to act as any user. Turn PICK PLEX WRITES off unless you are "
        "testing the schedule on purpose. "
        "When a rule or decision changes, change the docs in the same pull request: CHANGELOG, docs slash PICKING "
        "TRACKER, the hub tabs for rules, exceptions and questions, then rebuild and republish the hub page, and update "
        "this course. Open items D46 tracks the app. "
        "Then pull request, merge, and from the primary folder on a clean main: Terraform if infrastructure changed, "
        "then deploy both apps. Verify on the test app, then on production with the green badge. "
        "And remember who decides. Jennilyn owns the rules. Diego and the floor report what happens. You own the code, "
        "the deploy and the safety net.",
        "Última lección para el responsable: cómo cambiar la app sin sorprender a la planta. "
        "Trabaja en la carpeta ptbq picking tracker, en la rama dev picking tracker. Los hooks de git bloquean archivos "
        "de otros proyectos y un cambio desplegable sin entrada en el changelog. "
        "Empieza con una prueba. tests diagonal test picking tracker punto py cubre las reglas y el fold, unas sesenta "
        "pruebas. tests diagonal test picking app punto py cubre las rutas, con Plex simulado. test watchdog picking "
        "apps cubre la revisión de builds, y picking sw test punto mjs corre el service worker con node. Un detalle: la "
        "carpeta del tracker debe ir primero en el path de Python, porque el app punto py viejo de la app de "
        "movimientos tiene el mismo nombre. "
        "Luego córrela de verdad en Plex TEST desde tu laptop: la llave de Plex de Secret Manager con la cuenta "
        "operadora, BigQuery leído con la llave de solo lectura, PICK STORE igual a file para que nada llegue a la tabla "
        "real, y el encabezado X Goog Authenticated User Email para actuar como cualquier usuario. Apaga PICK PLEX "
        "WRITES a menos que estés probando el schedule a propósito. "
        "Cuando cambia una regla o una decisión, cambia los documentos en el mismo pull request: CHANGELOG, docs "
        "diagonal PICKING TRACKER, las pestañas del hub de reglas, excepciones y preguntas, luego reconstruye y vuelve a "
        "publicar la página del hub, y actualiza este curso. El pendiente D46 sigue la app. "
        "Luego pull request, merge, y desde la carpeta principal en un main limpio: Terraform si cambió la "
        "infraestructura, luego desplegar ambas apps. Verifica en la app de prueba, luego en producción con la etiqueta verde. "
        "Y recuerda quién decide. Jennilyn es dueña de las reglas. Diego y la planta reportan lo que pasa. Tú eres "
        "dueño del código, el despliegue y la red de seguridad."),
    "keypoints": T(
        ["Folder ptbq-picking-tracker, branch dev-picking-tracker; hooks block cross-project files and missing CHANGELOG.",
         "Tests: test_picking_tracker.py, test_picking_app.py, test_watchdog_picking_apps.py, picking_sw_test.mjs. Tracker folder first on sys.path.",
         "Local on TEST: PLEX_API_KEY/SECRET via claude-operator, readonly BigQuery key, PICK_STORE=file, X-Goog-Authenticated-User-Email, PICK_PLEX_WRITES=0.",
         "Same PR: CHANGELOG, docs/PICKING_TRACKER.md, hub tabs (12/13/01, rebuild + publish), this course, OPEN_ITEMS D46.",
         "Merge → primary folder, clean main → Terraform if needed → deploy both → check test, then the green badge."],
        ["Carpeta ptbq-picking-tracker, rama dev-picking-tracker; los hooks bloquean archivos de otros proyectos y falta de CHANGELOG.",
         "Pruebas: test_picking_tracker.py, test_picking_app.py, test_watchdog_picking_apps.py, picking_sw_test.mjs. Carpeta del tracker primero en sys.path.",
         "Local en TEST: PLEX_API_KEY/SECRET con claude-operator, llave de solo lectura de BigQuery, PICK_STORE=file, X-Goog-Authenticated-User-Email, PICK_PLEX_WRITES=0.",
         "Mismo PR: CHANGELOG, docs/PICKING_TRACKER.md, pestañas del hub (12/13/01, reconstruir + publicar), este curso, OPEN_ITEMS D46.",
         "Merge → carpeta principal, main limpio → Terraform si hace falta → desplegar ambas → revisar prueba, luego la etiqueta verde."]),
    "quiz": [
        Q(T("Jennilyn changes decision 6 (locations). Which files change in the same PR?", "Jennilyn cambia la decisión 6 (ubicaciones). ¿Qué archivos cambian en el mismo PR?"),
          [T("tracker.py only", "Solo tracker.py"), T("tracker.py + tests + CHANGELOG + PICKING_TRACKER.md + hub tabs 12/01 + this course", "tracker.py + pruebas + CHANGELOG + PICKING_TRACKER.md + pestañas 12/01 del hub + este curso"),
           T("Admin only", "Solo Admin"), T("Nothing until prod", "Nada hasta prod")], 1,
          T("Rules and docs move together (CLAUDE.md, picking tracker section).", "Reglas y documentos van juntos (CLAUDE.md, sección del picking tracker).")),
        Q(T("Running locally, how do you act as a picker without IAP?", "Corriendo localmente, ¿cómo actúas como picker sin IAP?"),
          [T("Edit the database", "Editar la base de datos"), T("Send X-Goog-Authenticated-User-Email", "Enviar X-Goog-Authenticated-User-Email"), T("Log in to Plex", "Entrar a Plex"), T("Impossible", "Imposible")], 1,
          T("Without PICK_IAP_REQUIRED, who() reads that header.", "Sin PICK_IAP_REQUIRED, who() lee ese encabezado.")),
        Q(T("Why PICK_STORE=file locally?", "¿Por qué PICK_STORE=file localmente?"),
          [T("Faster", "Más rápido"), T("So your practice events never reach the real pick_events table", "Para que tus eventos de práctica nunca lleguen a la tabla real pick_events"), T("Required by Plex", "Lo requiere Plex"), T("No reason", "Sin razón")], 1,
          T("The local run reads real Plex TEST but writes a local JSONL.", "La corrida local lee Plex TEST real pero escribe un JSONL local.")),
        Q(T("Tests fail with an import from the move app. Fix?", "Las pruebas fallan con un import de la app de movimientos. ¿Arreglo?"),
          [T("Delete the move app", "Borrar la app de movimientos"), T("Put deploy/picking_tracker first on sys.path", "Poner deploy/picking_tracker primero en sys.path"), T("Rename app.py", "Renombrar app.py"), T("Skip tests", "Saltar pruebas")], 1,
          T("Both folders have an app.py.", "Ambas carpetas tienen un app.py.")),
        Q(T("Who decides a pick rule?", "¿Quién decide una regla de picking?"),
          [T("The maintainer", "El responsable"), T("Jennilyn; the floor reports, you implement", "Jennilyn; la planta reporta, tú implementas"), T("Plex", "Plex"), T("Whoever edits Admin", "Quien edite Admin")], 1,
          T("Every rule in DEFAULT_RULES names who decided it.", "Cada regla en DEFAULT_RULES nombra quién la decidió.")),
    ],
    "tasks": [
        {"id": "B7-1", "text": T("Run all picking tests locally and note the counts.", "Corre todas las pruebas de picking localmente y anota los totales.")},
        {"id": "B7-2", "text": T("Run the app locally on Plex TEST with PICK_STORE=file; create and cancel a pick.", "Corre la app localmente en Plex TEST con PICK_STORE=file; crea y cancela un pick.")},
        {"id": "B7-3", "text": T("Read the newest CHANGELOG entries about picking and PR #212.", "Lee las entradas más nuevas del CHANGELOG sobre picking y el PR #212.")},
    ],
    "teachback": T("Explain the full path of a one-line rule change from Jennilyn's message to the green badge.",
                   "Explica el camino completo de un cambio de regla de una línea, desde el mensaje de Jennilyn hasta la etiqueta verde."),
})

# ── C1: does the hub page cover the full flow? ──────────────────────────────
COVERAGE = [
    # step, hub (tab or ""), course lesson, verdict: full | part | none
    (T("Why the app exists; reads Plex, never moves", "Por qué existe; lee Plex, nunca mueve"), "What it is", "A1", "full"),
    (T("Two apps (TEST amber / PROD green)", "Dos apps (TEST ámbar / PROD verde)"), "What it is", "A1", "full"),
    (T("Pick board: counters, chips, refresh", "Tablero: contadores, chips, actualización"), "What it is (pages)", "A1", "part"),
    (T("Create pick: need, eligible, suggested, not eligible", "Create pick: necesidad, elegible, sugerido, no elegible"), "What it is, Rules", "A2", "full"),
    (T("Short lines: Pick partial / Leave off", "Líneas cortas: Pick partial / Leave off"), "Your decisions, Exceptions", "A2", "full"),
    (T("Eligibility checks and the suggestion order", "Revisiones de elegibilidad y orden de sugerencia"), "Rules, Your decisions", "A3", "full"),
    (T("Tablet: Who's picking, tabs, ticks, other options", "Tablet: Who's picking, pestañas, marcas, otras opciones"), "What it is, Videos (pre-CR)", "A4", "part"),
    (T("Mark done; CR3 snapshot and Drop off", "Mark done; foto de CR3 y Drop off"), "Change requests, Exceptions", "A5", "full"),
    (T("Problems, pick page, cancel / undo, safeguards", "Problemas, página del pick, cancelar / deshacer, protecciones"), "Exceptions, Audit findings", "A6", "full"),
    (T("Recently picked; PlexOps.picks_done", "Recently picked; PlexOps.picks_done"), "What it is", "A7", "part"),
    (T("Job sets (CR1), PW destinations (CR2)", "Job sets (CR1), destinos PW (CR2)"), "Blend picks, Change requests", "A8", "full"),
    (T("Grouped blend picks (CR4)", "Picks de mezcla agrupados (CR4)"), "Blend picks, Change requests", "A8", "full"),
    (T("Blend schedule (CR5) and its read-back", "Blend schedule (CR5) y su verificación"), "Blend picks, Change requests", "A9", "full"),
    (T("Admin: creators, schedulers, rules, pickers", "Admin: quienes crean, quienes programan, reglas, pickers"), "Rules (Admin), Videos", "A9", "full"),
    (T("Architecture: REST vs BigQuery copy, one instance, IAP", "Arquitectura: REST vs copia BigQuery, una instancia, IAP"), "", "B1", "none"),
    (T("tracker.py: classify, suggest, fold", "tracker.py: classify, suggest, fold"), "Rules (names the file)", "B2", "part"),
    (T("Event store: write-then-apply, guard, version", "Almacén de eventos: escribir y luego aplicar, protección, versión"), "", "B3", "none"),
    (T("CSRF / once tokens, caches, sw.js last-seen pages", "Tokens CSRF / once, cachés, páginas guardadas de sw.js"), "Exceptions (user side only)", "B4", "part"),
    (T("Deploy: deploy.sh both, switches, Terraform, shift hours", "Despliegue: deploy.sh both, switches, Terraform, horas de turno"), "Blend picks (switches only)", "B5", "part"),
    (T("Alert, picking_admin.py undo, backups, rollback, watchdog", "Alerta, deshacer con picking_admin.py, respaldos, reversión, watchdog"), "", "B6", "none"),
    (T("Tests, local run, docs-with-code, PR → deploy", "Pruebas, corrida local, documentos con el código, PR → despliegue"), "", "B7", "none"),
    (T("Videos of every step after CR1-CR5", "Videos de cada paso después de CR1-CR5"), "3 videos, recorded before the CRs", "A1-A9 (13 videos)", "part"),
    (T("Self-check: quizzes, exam, tasks", "Autoevaluación: quizzes, examen, tareas"), "", "every lesson", "none"),
]

C1 = {
    "id": "C1", "part": "C", "minutes": 6, "videos": [], "coverage": True,
    "title": T("Does the hub page cover the full flow?", "¿La página del hub cubre todo el flujo?"),
    "summary": T(
        "The hub covers the floor fully: decisions, rules, exceptions, change requests, blends. It does not cover how the "
        "app is built, deployed, watched or repaired, and its 3 videos predate CR1-CR5. This course fills those gaps.",
        "El hub cubre la planta por completo: decisiones, reglas, excepciones, solicitudes de cambio, mezclas. No cubre "
        "cómo está hecha la app, cómo se despliega, se vigila o se repara, y sus 3 videos son anteriores a CR1-CR5. Este "
        "curso llena esos huecos."),
    "narration": T(
        "You asked whether the existing hub page covers the full flow. Here is the comparison, step by step. "
        "For the floor, the hub is strong. It has Jennilyn's decisions and what the app does with each, the full rules, "
        "every exception and edge case, the audit findings, the change requests with Monday and Tuesday test scripts, "
        "and a guide to job sets, blend picks and the blend schedule. "
        "It is thinner in three places for operation: its three videos were recorded before change requests one to five, "
        "so there is no video of drop off, job sets, blend picks, the schedule or recently picked; the board and the "
        "tablet are described but not walked through; and recently picked has no section of its own. "
        "For the maintainer, the hub has almost nothing, by design: it was written for Jennilyn and the floor. "
        "Architecture, the event store, the code's safeguards, deployment, switches, alerts, the admin undo tool, "
        "backups, rollback, tests and the change process are not there. Parts B and the thirteen new videos of this "
        "course fill those gaps. "
        "My recommendation: keep the hub as the page for Jennilyn and the floor, link it to this course, and keep both "
        "built from the repo, so a change in the app updates both in one pull request.",
        "Preguntaste si la página del hub existente cubre todo el flujo. Aquí está la comparación, paso por paso. "
        "Para la planta, el hub es fuerte. Tiene las decisiones de Jennilyn y qué hace la app con cada una, todas las "
        "reglas, cada excepción y caso límite, los hallazgos de auditoría, las solicitudes de cambio con guiones de "
        "prueba de lunes y martes, y una guía de job sets, picks de mezcla y el blend schedule. "
        "Es más delgado en tres lugares de la operación: sus tres videos se grabaron antes de las solicitudes uno a "
        "cinco, así que no hay video de drop off, job sets, picks de mezcla, el schedule ni recently picked; el tablero "
        "y la tablet se describen pero no se recorren; y recently picked no tiene sección propia. "
        "Para el responsable, el hub casi no tiene nada, a propósito: se escribió para Jennilyn y la planta. "
        "Arquitectura, el almacén de eventos, las protecciones del código, el despliegue, los switches, las alertas, la "
        "herramienta de deshacer, los respaldos, la reversión, las pruebas y el proceso de cambio no están. La parte B y "
        "los trece videos nuevos de este curso llenan esos huecos. "
        "Mi recomendación: mantener el hub como la página para Jennilyn y la planta, enlazarlo a este curso, y construir "
        "ambos desde el repositorio, así un cambio en la app actualiza los dos en un solo pull request."),
    "keypoints": T(
        ["Floor flow: covered (14 of 14 steps, 3 only in part).",
         "Maintainer: 0 of 7 topics fully covered; 3 in part.",
         "Videos: 3, all before CR1-CR5. This course: 13 new, after the CRs.",
         "No self-check in the hub. This course: 80 quiz questions + a 20-question exam.",
         "Keep both pages, built from git, changed in the same PR."],
        ["Flujo de planta: cubierto (14 de 14 pasos, 3 solo en parte).",
         "Responsable: 0 de 7 temas cubiertos por completo; 3 en parte.",
         "Videos: 3, todos antes de CR1-CR5. Este curso: 13 nuevos, después de los CRs.",
         "Sin autoevaluación en el hub. Este curso: 80 preguntas de quiz + un examen de 20.",
         "Mantener las dos páginas, hechas desde git, cambiadas en el mismo PR."]),
    "quiz": [], "tasks": [
        {"id": "C1-1", "text": T("Open the hub page and check two rows of the table yourself.", "Abre la página del hub y revisa tú mismo dos filas de la tabla.")},
    ],
    "teachback": T("Tell Jennilyn which page to send a new lead to, and which one is yours.", "Dile a Jennilyn a qué página mandar a un líder nuevo, y cuál es la tuya."),
}

EXAM = [
    Q(T("Which statement is true?", "¿Qué afirmación es verdadera?"),
      [T("The tracker moves containers when a pick is done", "El tracker mueve contenedores cuando un pick termina"),
       T("The tracker reads Plex; its only Plex write is the test app's blend schedule", "El tracker lee Plex; su única escritura a Plex es el blend schedule de la app de prueba"),
       T("The tracker allocates containers to jobs", "El tracker asigna contenedores a jobs"),
       T("The tracker writes job numbers onto containers", "El tracker escribe números de job en los contenedores")], 1,
      T("Lessons A1, A9.", "Lecciones A1, A9.")),
    Q(T("Need 50. Lot 1 (oldest): 20 + 20. Lot 2: 10, 35, 60. Suggestion?", "Necesidad 50. Lote 1 (el más viejo): 20 + 20. Lote 2: 10, 35, 60. ¿Sugerencia?"),
      [T("60", "60"), T("20 + 20 + 10", "20 + 20 + 10"), T("20 + 20 + 35", "20 + 20 + 35"), T("35 + 20", "35 + 20")], 1,
      T("Lot 1 (40) can't cover 50: used up. 10 left: smallest unit in lot 2 covering 10 is 10.", "El lote 1 (40) no cubre 50: se usa completo. Faltan 10: la unidad más pequeña del lote 2 que cubre 10 es 10.")),
    Q(T("A container is “Released” in a PW location. Eligible?", "Un contenedor está “Released” en una ubicación PW. ¿Elegible?"),
      [T("Yes", "Sí"), T("No: PW blend staging", "No: zona de mezclas PW"), T("Only for Blending", "Solo para Blending"), T("Only if expired", "Solo si caducó")], 1, T("A3, CR2.", "A3, CR2.")),
    Q(T("What makes Create pick available when a line is short?", "¿Qué habilita Create pick cuando una línea está corta?"),
      [T("A picker", "Un picker"), T("Pick partial or Leave off on that line", "Pick partial o Leave off en esa línea"), T("Waiting a minute", "Esperar un minuto"), T("A rule change", "Un cambio de regla")], 1, T("A2.", "A2.")),
    Q(T("After CR3, what does coverage count?", "Después de CR3, ¿qué cuenta la cobertura?"),
      [T("Live quantities", "Cantidades en vivo"), T("The snapshot taken at plan or tick", "La foto tomada al planear o marcar"), T("Plex allocations", "Asignaciones de Plex"), T("Dropped-off only", "Solo lo entregado")], 1, T("A5.", "A5.")),
    Q(T("A warning “now at Bottling 2 (picked from 108-14B-01)” appears. Mark done?", "Aparece la advertencia “now at Bottling 2 (picked from 108-14B-01)”. ¿Mark done?"),
      [T("Blocked", "Bloqueado"), T("Allowed", "Permitido"), T("Needs a creator", "Necesita a quien crea"), T("Needs Plex", "Necesita Plex")], 1, T("A5: warnings never block.", "A5: las advertencias nunca bloquean.")),
    Q(T("Carlos opens Gary's pick from his tile. He can…", "Carlos abre el pick de Gary desde su mosaico. Puede…"),
      [T("tick but not close", "marcar pero no cerrar"), T("do nothing until reassigned", "no hacer nada hasta que se reasigne"), T("close it", "cerrarlo"), T("cancel it", "cancelarlo")], 1, T("A6.", "A6.")),
    Q(T("Where does the floor find which job a tote at a line is for?", "¿Dónde encuentra la planta para qué job es un contenedor en una línea?"),
      [T("Plex", "Plex"), T("Recently picked", "Recently picked"), T("Admin", "Admin"), T("The board", "El tablero")], 1, T("A7.", "A7.")),
    Q(T("CR1 drops a set's BOM line when…", "CR1 quita una línea del BOM de un set cuando…"),
      [T("it is short", "está corta"), T("another job of the same set makes that material", "otro job del mismo set hace ese material"), T("it is in kg", "está en kg"), T("it is a label", "es una etiqueta")], 1, T("A8.", "A8.")),
    Q(T("A blend schedule change counts as done when…", "Un cambio del blend schedule cuenta como hecho cuando…"),
      [T("Plex answers 201", "Plex responde 201"), T("the read-back shows the new workcenter", "la lectura de vuelta muestra el centro nuevo"), T("Preview shows it", "La vista previa lo muestra"), T("the ETL runs", "corre el ETL")], 1, T("A9.", "A9.")),
    Q(T("Why only one Cloud Run instance?", "¿Por qué solo una instancia de Cloud Run?"),
      [T("Cost", "Costo"), T("State is in one process's memory", "El estado está en la memoria de un proceso"), T("Plex limit", "Límite de Plex"), T("IAP", "IAP")], 1, T("B1.", "B1.")),
    Q(T("Which comes from the BigQuery copy?", "¿Qué viene de la copia en BigQuery?"),
      [T("Lots", "Lotes"), T("Location groups", "Grupos de ubicaciones"), T("Containers", "Contenedores"), T("Jobs", "Jobs")], 1, T("B1.", "B1.")),
    Q(T("store.add order:", "Orden de store.add:"),
      [T("apply → write", "aplicar → escribir"), T("guard → write → apply → version → log", "protección → escribir → aplicar → versión → log"), T("log → write", "log → escribir"), T("write → guard", "escribir → protección")], 1, T("B3.", "B3.")),
    Q(T("Undo a mistaken Admin change in production:", "Deshacer un cambio equivocado de Admin en producción:"),
      [T("Delete the row", "Borrar la fila"), T("picking_admin.py void --event … --env prod --yes, then restart --yes", "picking_admin.py void --event … --env prod --yes, luego restart --yes"), T("Redeploy", "Volver a desplegar"), T("Edit tracker.py", "Editar tracker.py")], 1, T("B6.", "B6.")),
    Q(T("Which text must never be reworded in app.py?", "¿Qué texto nunca se debe cambiar en app.py?"),
      [T("Saved", "Saved"), T("pick event write failed", "pick event write failed"), T("Who's picking?", "Who's picking?"), T("Done today", "Done today")], 1, T("B3, B6: the alert's filter.", "B3, B6: el filtro de la alerta.")),
    Q(T("The normal deploy is…", "El despliegue normal es…"),
      [T("gcloud run deploy by hand", "gcloud run deploy a mano"), T("PLEX_ENV_FOR_APP=both ./deploy/picking_tracker/deploy.sh from a clean main", "PLEX_ENV_FOR_APP=both ./deploy/picking_tracker/deploy.sh desde un main limpio"), T("terraform apply", "terraform apply"), T("Cloud Build trigger", "Trigger de Cloud Build")], 1, T("B5.", "B5.")),
    Q(T("Which switch enables the blend schedule's Plex writes?", "¿Qué switch activa las escrituras a Plex del blend schedule?"),
      [T("PICK_JOBSET", "PICK_JOBSET"), T("PICK_PLEX_WRITES", "PICK_PLEX_WRITES"), T("PICK_BLEND_PICKS", "PICK_BLEND_PICKS"), T("PICK_STORE", "PICK_STORE")], 1, T("B5.", "B5.")),
    Q(T("Rows from 20 days ago need restoring. Use…", "Hay que restaurar filas de hace 20 días. Usa…"),
      [T("Time travel", "Time travel"), T("The daily snapshot", "El snapshot diario"), T("Plex", "Plex"), T("Nothing", "Nada")], 1, T("B6: 35 days.", "B6: 35 días.")),
    Q(T("The board on a wall screen while the app is waking up shows…", "El tablero en una pantalla de pared mientras la app despierta muestra…"),
      [T("A blank page", "Una página en blanco"), T("The last-seen copy, greyed, buttons blocked, “as of HH:MM”", "La última copia vista, en gris, botones bloqueados, “as of HH:MM”"), T("An error", "Un error"), T("Plex", "Plex")], 1, T("B4.", "B4.")),
    Q(T("A rule change ships with…", "Un cambio de regla se entrega con…"),
      [T("Code only", "Solo código"), T("Code, tests, CHANGELOG, PICKING_TRACKER.md, hub tabs, this course", "Código, pruebas, CHANGELOG, PICKING_TRACKER.md, pestañas del hub, este curso"), T("A Slack message", "Un mensaje de Slack"), T("An Admin edit", "Una edición en Admin")], 1, T("B7.", "B7.")),
]

VTITLES = {
    "pk-01-tour": T("Tour of the pick board", "Recorrido del tablero de picks"),
    "pk-02-create": T("Creating a pick from job 3240", "Crear un pick del job 3240"),
    "pk-04-tablet": T("Picking on the tablet", "Pickear en la tablet"),
    "pk-05-done": T("Mark done, material by material", "Mark done, material por material"),
    "pk-06-dropoff": T("Drop off (CR3)", "Drop off (CR3)"),
    "pk-07-problem": T("Reporting a problem", "Reportar un problema"),
    "pk-08-pickpage": T("The pick page: reassign, cancel, undo", "La página del pick: reasignar, cancelar, deshacer"),
    "pk-09-recent": T("Recently picked", "Recently picked"),
    "pk-10-jobset": T("A job set pick (CR1, CR2)", "Un pick de job set (CR1, CR2)"),
    "pk-11-blend": T("Grouped blend pick (CR4)", "Pick de mezcla agrupado (CR4)"),
    "pk-12-schedule": T("Blend schedule preview (CR5)", "Vista previa del blend schedule (CR5)"),
    "pk-13-admin": T("Admin", "Admin"),
    "pk-14-guards": T("Safeguards on the tablet", "Protecciones en la tablet"),
}
