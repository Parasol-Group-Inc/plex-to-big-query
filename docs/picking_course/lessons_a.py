"""Part A of the picking-app course: the app on the floor. Bilingual (en / es). build.py turns this into the page.

A lesson: id, part, title, minutes, videos (stems in media/), summary, narration (read aloud by build.py), keypoints,
quiz (5: q, options, answer index, why), tasks (hands-on, ticked by the learner), teachback (say it back to someone).
Facts are from the code at the commit build.py records; when the app changes, change the lesson in the same PR.
"""


def T(en, es):
    return {"en": en, "es": es}


def Q(q, opts, answer, why):
    return {"q": q, "options": opts, "answer": answer, "why": why}


A = []

A.append({
    "id": "A1", "part": "A", "minutes": 8, "videos": ["pk-01-tour"],
    "title": T("What the app is, and the pick board", "Qué es la app, y el tablero de picks"),
    "summary": T(
        "The tracker turns a Plex job into a pick list, gives it to a picker and records what went to which line. "
        "It never moves anything in Plex: pickers move containers on the handheld, as always.",
        "El tracker convierte un job de Plex en una lista de picking, la asigna a un picker y registra qué fue a qué "
        "línea. Nunca mueve nada en Plex: los pickers mueven los contenedores con la handheld, como siempre."),
    "narration": T(
        "Welcome to the Vox picking tracker course. In this first lesson you will see what the app is for, and the "
        "page everyone sees first: the pick board. "
        "Before the app, a lead walked the floor, checked Plex, and told pickers out loud what to bring to each line. "
        "Nobody could see later what went where, or for which job. The tracker writes that down. "
        "A creator makes a pick from a Plex job number. The app reads the job's bill of materials and the live stock "
        "from Plex, applies the rules Jennilyn decided, and suggests which containers to take. "
        "The pick is given to a picker, or left open for anyone in the area. On the shared tablet the picker ticks "
        "what they took, moves it in Plex on the handheld, and marks it done. "
        "Remember the most important sentence of this course: the app never moves, allocates or changes anything in "
        "Plex. It only reads Plex. The one exception is the blend schedule on the test app, which you will meet in "
        "lesson A9. "
        "There are two apps built from the same code. The test app reads Plex TEST and shows an amber badge. The "
        "production app reads Plex PROD and shows a green badge. If a number looks wrong, first look at the badge. "
        "The board lists every open pick: needed-by time, name, area, destination line, picker, priority, progress "
        "and status. The counters on top filter it: open, not started, in progress, and done today. The chips filter "
        "by area: Bottling, Blending, Labeling and Label cage. Pickers with nothing open show in amber, so a "
        "supervisor sees who is free. "
        "The board checks for changes every ten seconds and refreshes itself, so it can stay on a wall screen all day.",
        "Bienvenido al curso del picking tracker de Vox. En esta primera lección verás para qué sirve la app, y la "
        "página que todos ven primero: el tablero de picks. "
        "Antes de la app, un líder recorría la planta, revisaba Plex y les decía en voz alta a los pickers qué llevar a "
        "cada línea. Después nadie podía ver qué fue a dónde, ni para qué job. El tracker lo deja por escrito. "
        "Quien crea un pick lo hace a partir de un número de job de Plex. La app lee la lista de materiales del job y "
        "el inventario en vivo de Plex, aplica las reglas que decidió Jennilyn y sugiere qué contenedores tomar. "
        "El pick se asigna a un picker, o se deja abierto para cualquiera del área. En la tablet compartida el picker "
        "marca lo que tomó, lo mueve en Plex con la handheld y lo marca como terminado. "
        "Recuerda la frase más importante del curso: la app nunca mueve, asigna ni cambia nada en Plex. Solo lee "
        "Plex. La única excepción es el blend schedule de la app de prueba, que verás en la lección A9. "
        "Hay dos apps hechas con el mismo código. La app de prueba lee Plex TEST y muestra una etiqueta ámbar. La app "
        "de producción lee Plex PROD y muestra una etiqueta verde. Si un número se ve mal, primero mira la etiqueta. "
        "El tablero lista cada pick abierto: hora requerida, nombre, área, línea destino, picker, prioridad, avance y "
        "estado. Los contadores de arriba lo filtran: abiertos, sin empezar, en proceso y terminados hoy. Los chips "
        "filtran por área: Bottling, Blending, Labeling y Label cage. Los pickers sin nada abierto salen en ámbar, así "
        "un supervisor ve quién está libre. "
        "El tablero revisa cambios cada diez segundos y se actualiza solo, así puede quedarse todo el día en una "
        "pantalla de pared."),
    "keypoints": T(
        ["Reads Plex, never moves anything in it. Pickers move on the handheld.",
         "Two apps, one build: picking-app reads Plex TEST (amber badge), picking-app-prod reads Plex PROD (green).",
         "Roles: creators make and manage picks; pickers work on the shared tablet; blend schedulers (test app) move blends.",
         "The board: counters and area chips filter it; it checks for changes every 10 s.",
         "Five pages: Pick board, Create pick, Tablet (Who's picking?), Recently picked, Admin."],
        ["Lee Plex, nunca mueve nada en él. Los pickers mueven con la handheld.",
         "Dos apps, un build: picking-app lee Plex TEST (etiqueta ámbar), picking-app-prod lee Plex PROD (verde).",
         "Roles: quienes crean hacen y manejan picks; los pickers trabajan en la tablet compartida; quienes programan "
         "mezclas (app de prueba) mueven mezclas.",
         "El tablero: los contadores y los chips de área lo filtran; revisa cambios cada 10 s.",
         "Cinco páginas: Pick board, Create pick, Tablet (Who's picking?), Recently picked, Admin."]),
    "quiz": [
        Q(T("A picker ticks three containers and presses Mark done. What happens in Plex?",
            "Un picker marca tres contenedores y presiona Mark done. ¿Qué pasa en Plex?"),
          [T("The containers move to the destination", "Los contenedores se mueven al destino"),
           T("Nothing: the app only records; the move is done on the handheld", "Nada: la app solo registra; el movimiento se hace en la handheld"),
           T("The containers are allocated to the job", "Los contenedores se asignan al job"),
           T("Plex gets a note on the job", "Plex recibe una nota en el job")], 1,
          T("The tracker reads Plex only. The picker moves containers in Plex on the handheld; the app records it.",
            "El tracker solo lee Plex. El picker mueve los contenedores en Plex con la handheld; la app lo registra.")),
        Q(T("Someone says the board shows stock that doesn't exist. What do you check first?",
            "Alguien dice que el tablero muestra inventario que no existe. ¿Qué revisas primero?"),
          [T("The badge: PLEX TEST (amber) or PLEX PROD (green)", "La etiqueta: PLEX TEST (ámbar) o PLEX PROD (verde)"),
           T("The browser's cache", "La caché del navegador"),
           T("The BigQuery copy", "La copia de BigQuery"),
           T("The tablet's Wi-Fi", "El Wi-Fi de la tablet")], 0,
          T("Two apps read two different Plex environments. A test-app link opened by the floor shows TEST stock.",
            "Dos apps leen dos ambientes de Plex distintos. Un enlace de la app de prueba abierto en planta muestra inventario de TEST.")),
        Q(T("Which page is the only one that writes to Plex, and where?",
            "¿Qué página es la única que escribe en Plex, y dónde?"),
          [T("Create pick, on both apps", "Create pick, en ambas apps"),
           T("The tablet's Mark done, on production", "El Mark done de la tablet, en producción"),
           T("Blend schedule, on the test app (Plex TEST)", "Blend schedule, en la app de prueba (Plex TEST)"),
           T("Admin, on both apps", "Admin, en ambas apps")], 2,
          T("CR5's blend schedule changes job operations' workcenters. It writes only where PICK_PLEX_WRITES is on: the test app.",
            "El blend schedule de CR5 cambia el centro de trabajo de las operaciones del job. Solo escribe donde PICK_PLEX_WRITES está encendido: la app de prueba.")),
        Q(T("A picker's chip on the board is amber. What does it mean?", "El chip de un picker en el tablero está en ámbar. ¿Qué significa?"),
          [T("The picker has an urgent pick", "El picker tiene un pick urgente"),
           T("The picker has no open picks: free for work", "El picker no tiene picks abiertos: está libre"),
           T("The picker reported a problem", "El picker reportó un problema"),
           T("The picker is not in Plex", "El picker no está en Plex")], 1,
          T("Amber marks a picker with nothing open, so a supervisor sees who can take the next pick.",
            "El ámbar marca a un picker sin nada abierto, así un supervisor ve quién puede tomar el siguiente pick.")),
        Q(T("How does a wall screen showing the board stay current?", "¿Cómo se mantiene al día una pantalla de pared con el tablero?"),
          [T("Someone presses reload", "Alguien recarga la página"),
           T("It asks the app for its version every 10 s and swaps in the new list when something changed (or each minute)",
             "Le pide a la app su versión cada 10 s y cambia la lista cuando algo cambió (o cada minuto)"),
           T("Plex pushes changes to it", "Plex le envía los cambios"),
           T("It reloads every hour", "Se recarga cada hora")], 1,
          T("base.html polls /api/version every 10 s; a new version (or 60 s passing) swaps the list in place.",
            "base.html consulta /api/version cada 10 s; una versión nueva (o 60 s) cambia la lista en su lugar.")),
    ],
    "tasks": [
        {"id": "A1-1", "text": T("Open both apps and find the badge on each (amber TEST, green PROD).",
                                 "Abre las dos apps y encuentra la etiqueta en cada una (TEST ámbar, PROD verde).")},
        {"id": "A1-2", "text": T("On the board, use each counter and each area chip once; note what the URL does.",
                                 "En el tablero, usa cada contador y cada chip de área una vez; observa qué hace la URL.")},
        {"id": "A1-3", "text": T("Read docs/PICKING_TRACKER.md, first two sections.",
                                 "Lee docs/PICKING_TRACKER.md, las dos primeras secciones.")},
    ],
    "teachback": T("Explain to a new lead, in one minute, why the app never moves anything and what it records instead.",
                   "Explícale a un líder nuevo, en un minuto, por qué la app nunca mueve nada y qué registra en su lugar."),
})

A.append({
    "id": "A2", "part": "A", "minutes": 10, "videos": ["pk-02-create"],
    "title": T("Creating a pick", "Crear un pick"),
    "summary": T(
        "A creator types a job number. The app reads the job, its BOM and live stock, suggests containers for every "
        "material, and refuses to save until every short line has a decision.",
        "Quien crea escribe un número de job. La app lee el job, su BOM y el inventario en vivo, sugiere contenedores "
        "para cada material, y no guarda hasta que cada línea corta tenga una decisión."),
    "narration": T(
        "Creating a pick is the creator's main job. Only approved creators see the New pick button; the list is kept "
        "on the Admin page. "
        "The creator types a Plex job number and presses Look up in Plex. The app reads the job from Plex's REST API, "
        "then its bill of materials, then, for every material, the live containers and their lots. The first lookup "
        "of a big part can take some seconds; after that the app keeps container lists for one minute. "
        "Each material gets one row. Need is the job quantity times the BOM quantity. Eligible on hand counts only "
        "containers that pass the pick rules, and the small plus line under it opens the reasons the others were "
        "left out: a lot on hold, a container at a line, a retains or quarantine location, or another open pick. "
        "Suggested pick is the app's plan: how many containers and pallets, from how many locations, and which lots. "
        "The check column says Covered, with how much over, or Short. "
        "A short line is a decision for a person, not for the app. The creator chooses Pick partial, which approves "
        "the line short in the creator's name so the picker takes what there is, or Leave off this pick, which drops "
        "the line. Create pick stays disabled until every short line has one of the two. That was Jennilyn's decision "
        "five on December third. "
        "The destination is the line the material goes to. The list depends on the area: Bottling lines for Bottling, "
        "Labeling lines for Labeling, and for Blending, Pre-Weigh Staging and the PW locations. The app proposes the "
        "line from the job's own operation when it can. The name follows the part, destination and job. "
        "Finally the creator assigns a picker or leaves it unassigned, sets priority and needed-by time, and can add a "
        "note. On save, the board shows the new pick highlighted.",
        "Crear un pick es el trabajo principal de quien crea. Solo quienes están aprobados ven el botón New pick; la "
        "lista se mantiene en la página Admin. "
        "Quien crea escribe un número de job de Plex y presiona Look up in Plex. La app lee el job de la API REST de "
        "Plex, luego su lista de materiales, y luego, para cada material, los contenedores en vivo y sus lotes. La "
        "primera lectura de una parte grande puede tardar unos segundos; después la app guarda las listas de "
        "contenedores por un minuto. "
        "Cada material tiene una fila. La necesidad es la cantidad del job por la cantidad del BOM. Eligible on hand "
        "cuenta solo los contenedores que pasan las reglas, y la pequeña línea con el signo más abre las razones por "
        "las que los demás quedaron fuera: un lote en retención, un contenedor en una línea, una ubicación de retains "
        "o cuarentena, u otro pick abierto. "
        "Suggested pick es el plan de la app: cuántos contenedores y tarimas, de cuántas ubicaciones, y qué lotes. La "
        "columna Check dice Covered, con cuánto sobra, o Short. "
        "Una línea corta es una decisión de una persona, no de la app. Quien crea elige Pick partial, que aprueba la "
        "línea corta a su nombre para que el picker tome lo que haya, o Leave off this pick, que quita la línea. "
        "Create pick queda deshabilitado hasta que cada línea corta tenga una de las dos. Esa fue la decisión cinco de "
        "Jennilyn, el tres de diciembre. "
        "El destino es la línea a la que va el material. La lista depende del área: líneas de Bottling para Bottling, "
        "líneas de Labeling para Labeling, y para Blending, Pre-Weigh Staging y las ubicaciones PW. La app propone la "
        "línea según la operación del propio job cuando puede. El nombre sigue a la parte, el destino y el job. "
        "Al final quien crea asigna un picker o lo deja sin asignar, pone prioridad y hora requerida, y puede agregar "
        "una nota. Al guardar, el tablero muestra el pick nuevo resaltado."),
    "keypoints": T(
        ["Only approved creators (Admin list) can create; a closed job (Completed, Cancelled, Closed) is refused.",
         "Need = job quantity × BOM quantity. Eligible on hand = containers that pass the rules; “+ N not eligible” says why the rest don't.",
         "Every short line needs Pick partial (approved short, in the creator's name) or Leave off (decision 5, 12-03).",
         "Destinations come from the area: lines of its workcenter groups, plus Pre-Weigh Staging and PW locations for Blending.",
         "Containers are cached 60 s for display only; an empty answer from Plex is never trusted from the cache."],
        ["Solo quienes crean (lista en Admin) pueden crear; un job cerrado (Completed, Cancelled, Closed) se rechaza.",
         "Necesidad = cantidad del job × cantidad del BOM. Eligible on hand = contenedores que pasan las reglas; “+ N not eligible” dice por qué los demás no.",
         "Cada línea corta necesita Pick partial (corta aprobada, a nombre de quien crea) o Leave off (decisión 5, 12-03).",
         "Los destinos vienen del área: líneas de sus grupos de centros de trabajo, más Pre-Weigh Staging y ubicaciones PW para Blending.",
         "Los contenedores se guardan 60 s solo para mostrar; una respuesta vacía de Plex nunca se toma de la caché."]),
    "code": [
        {"file": "deploy/picking_tracker/app.py", "find": "def source(job_no", "n": 14,
         "note": T("What a pick is made from: one job, or every open job of one or more job sets.",
                   "De qué se hace un pick: un job, o cada job abierto de uno o más job sets.")},
        {"file": "deploy/picking_tracker/app.py", "find": "def containers(part_id", "n": 10,
         "note": T("The one-minute cache, and why an empty answer is read again.",
                   "La caché de un minuto, y por qué una respuesta vacía se vuelve a leer.")},
    ],
    "quiz": [
        Q(T("Two materials are short. Create pick is grey. Why?", "Dos materiales están cortos. Create pick está gris. ¿Por qué?"),
          [T("Plex is down", "Plex está caído"),
           T("Each short line still needs Pick partial or Leave off", "Cada línea corta todavía necesita Pick partial o Leave off"),
           T("No picker is assigned", "No hay picker asignado"),
           T("The destination is missing", "Falta el destino")], 1,
          T("The app never decides a shortage; the creator does, line by line.", "La app nunca decide un faltante; lo decide quien crea, línea por línea.")),
        Q(T("What does “Pick partial” record?", "¿Qué registra “Pick partial”?"),
          [T("Nothing until the picker finishes", "Nada hasta que el picker termina"),
           T("The line is approved short in the creator's name; the picker takes what there is",
             "La línea queda aprobada corta a nombre de quien crea; el picker toma lo que haya"),
           T("A Plex shortage notice", "Un aviso de faltante en Plex"),
           T("The line is dropped", "La línea se quita")], 1,
          T("Approved short travels with the line; the tablet lets the picker close it below the need.",
            "La aprobación de corto viaja con la línea; la tablet deja al picker cerrarla por debajo de la necesidad.")),
        Q(T("A creator enters job 3241, which is Completed in Plex. What happens?", "Quien crea escribe el job 3241, que está Completed en Plex. ¿Qué pasa?"),
          [T("The pick is made with zero lines", "El pick se hace sin líneas"),
           T("Refused: closed jobs cannot be picked", "Se rechaza: los jobs cerrados no se pueden pickear"),
           T("The app reopens the job", "La app reabre el job"),
           T("It waits for the next ETL", "Espera al siguiente ETL")], 1,
          T("source() refuses Completed, Cancelled and Closed jobs.", "source() rechaza jobs Completed, Cancelled y Closed.")),
        Q(T("Where does the app read a job's BOM from?", "¿De dónde lee la app el BOM de un job?"),
          [T("Plex's REST API, live", "La API REST de Plex, en vivo"),
           T("The nightly BigQuery copy", "La copia nocturna en BigQuery"),
           T("A spreadsheet", "Una hoja de cálculo"),
           T("The handheld", "La handheld")], 0,
          T("Jobs, BOMs, containers, lots, employees and locations are live REST GETs. Only workcenter groups, location groups and job sets come from the BigQuery copy.",
            "Jobs, BOMs, contenedores, lotes, empleados y ubicaciones son lecturas REST en vivo. Solo los grupos de centros de trabajo, grupos de ubicaciones y job sets vienen de la copia en BigQuery.")),
        Q(T("Plex times out and answers “no containers”. What does the app do?", "Plex se tarda y responde “sin contenedores”. ¿Qué hace la app?"),
          [T("Shows zero for a minute", "Muestra cero por un minuto"),
           T("Reads again instead of trusting the cached empty answer", "Vuelve a leer en lugar de confiar en la respuesta vacía guardada"),
           T("Marks the material short automatically", "Marca el material corto automáticamente"),
           T("Stops the app", "Detiene la app")], 1,
          T("Audit 12-02 (B4): an empty answer is never trusted from the cache.", "Auditoría 12-02 (B4): una respuesta vacía nunca se toma de la caché.")),
    ],
    "tasks": [
        {"id": "A2-1", "text": T("On the test app, look up a job with a short material and open its “not eligible” reasons.",
                                 "En la app de prueba, busca un job con un material corto y abre sus razones “not eligible”.")},
        {"id": "A2-2", "text": T("Create a pick with one Pick partial and one Leave off; open it and check both lines.",
                                 "Crea un pick con un Pick partial y un Leave off; ábrelo y revisa las dos líneas.")},
        {"id": "A2-3", "text": T("Cancel your practice pick so its containers are free again.",
                                 "Cancela tu pick de práctica para que sus contenedores queden libres.")},
    ],
    "teachback": T("Walk a new creator through job 3240: what Need, Eligible and Suggested mean, and the two choices on a short line.",
                   "Explícale a alguien nuevo el job 3240: qué significan Need, Eligible y Suggested, y las dos opciones en una línea corta."),
})

A.append({
    "id": "A3", "part": "A", "minutes": 12, "videos": [], "sim": True,
    "title": T("The pick rules", "Las reglas de picking"),
    "summary": T(
        "Nine checks decide whether a container can be picked; then oldest first: a lot that cannot cover is used up, "
        "and the first lot that covers gives the smallest unit that covers. Try it in the simulator.",
        "Nueve revisiones deciden si un contenedor se puede pickear; luego lo más viejo primero: un lote que no cubre se "
        "usa completo, y el primer lote que cubre da la unidad más pequeña que cubre. Pruébalo en el simulador."),
    "narration": T(
        "This lesson is the heart of the app: which containers can be picked, and which of them it suggests. "
        "First, eligibility. A container is left out, with its reason shown, when any of these is true: "
        "its quantity is zero; its status is not OK or Released, so a Hold is never picked; its location is a "
        "workcenter, meaning it is at a line; its location is in the Retains, Sample Room or Quarantine group; the "
        "location is on the excluded list by name, like Receiving or Customer Returns; it matches a pattern like "
        "two-oh-five-star, the 205 racks, or the R-number racks; it starts with PW, which is blend staging, already "
        "picked for another blend; its lot is past its expiration; or it is already on another open pick. A pick line "
        "can also lock a lot, or a minimum expiration date, and that excludes the rest. "
        "Second, the suggestion. Jennilyn decided this on December third. Lots go oldest first by expiration. A lot "
        "that cannot cover what is still needed is used up whole, so a small older remainder never goes to waste. The "
        "first lot that can cover the rest gives the smallest single unit that covers it; if no single unit covers, "
        "the largest goes first and the app looks again. A unit is a loose container, or a pallet's containers of one "
        "lot. A pallet with two lots counts as two units. A pallet bigger than what is left gives up containers, "
        "chosen the same way. A container is never split. "
        "If there is not enough eligible stock, the app suggests everything there is and the line is short. "
        "Admin can change the lists, statuses, groups, names, patterns and prefixes, without a deploy. The order of "
        "the suggestion is code. "
        "Use the simulator below this lesson to try it: change the need, add a lot, and watch which units it takes.",
        "Esta lección es el corazón de la app: qué contenedores se pueden pickear, y cuáles sugiere. "
        "Primero, la elegibilidad. Un contenedor queda fuera, con su razón visible, cuando cualquiera de esto es "
        "cierto: su cantidad es cero; su estado no es OK ni Released, así que un Hold nunca se pickea; su ubicación es "
        "un centro de trabajo, o sea, está en una línea; su ubicación está en el grupo Retains, Sample Room o "
        "Quarantine; la ubicación está en la lista de excluidas por nombre, como Receiving o Customer Returns; "
        "coincide con un patrón como doscientos cinco asterisco, los racks 205, o los racks R-número; empieza con PW, "
        "que es la zona de mezclas, ya pickeado para otra mezcla; su lote ya caducó; o ya está en otro pick abierto. "
        "Una línea también puede fijar un lote, o una fecha mínima de caducidad, y eso excluye al resto. "
        "Segundo, la sugerencia. Jennilyn lo decidió el tres de diciembre. Los lotes van del más viejo al más nuevo "
        "por caducidad. Un lote que no alcanza a cubrir lo que falta se usa completo, así un resto viejo y pequeño "
        "nunca se desperdicia. El primer lote que sí cubre lo que falta da la unidad más pequeña que lo cubre; si "
        "ninguna unidad sola cubre, va primero la más grande y la app vuelve a buscar. Una unidad es un contenedor "
        "suelto, o los contenedores de un lote en una tarima. Una tarima con dos lotes cuenta como dos unidades. Una "
        "tarima más grande que lo que falta cede contenedores, elegidos de la misma forma. Un contenedor nunca se "
        "divide. "
        "Si no hay suficiente inventario elegible, la app sugiere todo lo que hay y la línea queda corta. "
        "Admin puede cambiar las listas, estados, grupos, nombres, patrones y prefijos, sin despliegue. El orden de la "
        "sugerencia es código. "
        "Usa el simulador debajo de esta lección: cambia la necesidad, agrega un lote, y mira qué unidades toma."),
    "keypoints": T(
        ["Eligible: quantity > 0; status OK or Released; not a workcenter; not in Retains / Sample Room / Quarantine; not an excluded name, a 205* or R#-# pattern, or a PW location; not expired; not on another open pick.",
         "Order: lots by expiration (oldest first). A lot that cannot cover is used up whole.",
         "In the lot that covers: the smallest unit that covers; else the largest, then look again. Pallets give up containers; containers are never split.",
         "A unit = a loose container, or one lot's containers on a pallet (two lots on a pallet = two units).",
         "Admin edits the lists (no deploy). The order is code: tracker.suggest and _fill_lot."],
        ["Elegible: cantidad > 0; estado OK o Released; no es un centro de trabajo; no está en Retains / Sample Room / Quarantine; no es un nombre excluido, un patrón 205* o R#-#, ni una ubicación PW; no está caducado; no está en otro pick abierto.",
         "Orden: lotes por caducidad (el más viejo primero). Un lote que no cubre se usa completo.",
         "En el lote que cubre: la unidad más pequeña que cubre; si no, la más grande y se vuelve a buscar. Las tarimas ceden contenedores; un contenedor nunca se divide.",
         "Una unidad = un contenedor suelto, o los contenedores de un lote en una tarima (dos lotes en una tarima = dos unidades).",
         "Admin edita las listas (sin despliegue). El orden es código: tracker.suggest y _fill_lot."]),
    "code": [
        {"file": "deploy/picking_tracker/tracker.py", "find": "def classify(", "n": 36,
         "note": T("Every eligibility check, in order. The first that matches is the reason shown.",
                   "Cada revisión de elegibilidad, en orden. La primera que aplica es la razón que se muestra.")},
        {"file": "deploy/picking_tracker/tracker.py", "find": "def _fill_lot(", "n": 44,
         "note": T("The suggestion: oldest lot first, use up what cannot cover, smallest unit that covers.",
                   "La sugerencia: lote más viejo primero, usar completo lo que no cubre, la unidad más pequeña que cubre.")},
    ],
    "quiz": [
        Q(T("Need 100 kg. Lot A (oldest): one 30 kg container. Lot B: containers of 50, 80 and 120 kg. What is suggested?",
            "Necesidad 100 kg. Lote A (el más viejo): un contenedor de 30 kg. Lote B: contenedores de 50, 80 y 120 kg. ¿Qué se sugiere?"),
          [T("120 from B", "120 de B"), T("30 from A, then 80 from B", "30 de A, luego 80 de B"),
           T("30 from A, then 50 and 80 from B", "30 de A, luego 50 y 80 de B"), T("80 and 30", "80 y 30")], 1,
          T("A cannot cover 100, so it is used up (30). 70 left: in B the smallest unit that covers 70 is 80.",
            "A no cubre 100, así que se usa completo (30). Faltan 70: en B la unidad más pequeña que cubre 70 es 80.")),
        Q(T("A container in “PW - B10” has the oldest lot. Is it suggested?", "Un contenedor en “PW - B10” tiene el lote más viejo. ¿Se sugiere?"),
          [T("Yes, oldest first", "Sí, lo más viejo primero"),
           T("No: PW locations are blend staging, never a source (CR2)", "No: las ubicaciones PW son zona de mezclas, nunca origen (CR2)"),
           T("Only for Blending picks", "Solo para picks de Blending"),
           T("Only if the creator locks its lot", "Solo si quien crea fija su lote")], 1,
          T("exclude_prefixes [PW]: material there is already picked for a blend. It shows as “PW blend staging”.",
            "exclude_prefixes [PW]: el material ahí ya está pickeado para una mezcla. Se muestra como “PW blend staging”.")),
        Q(T("A pallet holds 4 containers of lot X and 2 of lot Y. How many pick units is it?", "Una tarima tiene 4 contenedores del lote X y 2 del lote Y. ¿Cuántas unidades de pick son?"),
          [T("One", "Una"), T("Two, one per lot", "Dos, una por lote"), T("Six", "Seis"), T("None: mixed pallets are excluded", "Ninguna: las tarimas mezcladas se excluyen")], 1,
          T("units() groups a pallet's containers by lot (decision 3, 12-03).", "units() agrupa los contenedores de una tarima por lote (decisión 3, 12-03).")),
        Q(T("Which of these can Admin change without a deploy?", "¿Cuál de estas puede cambiar Admin sin despliegue?"),
          [T("The oldest-first order", "El orden de lo más viejo primero"),
           T("The excluded location groups", "Los grupos de ubicaciones excluidos"),
           T("Never splitting a container", "No dividir nunca un contenedor"),
           T("The CSRF check", "La revisión CSRF")], 1,
          T("Rules are config events (pick_id _config). The algorithm itself is code.", "Las reglas son eventos de configuración (pick_id _config). El algoritmo es código.")),
        Q(T("A container is in location 205-03-B. Why is it not eligible?", "Un contenedor está en la ubicación 205-03-B. ¿Por qué no es elegible?"),
          [T("It is on hold", "Está en retención"), T("It matches the 205* pattern (avoid 205, team 12-07)", "Coincide con el patrón 205* (evitar 205, equipo 12-07)"),
           T("It is at a line", "Está en una línea"), T("It is expired", "Está caducado")], 1,
          T("Quality Holding 201-204 came back in on 12-07; 205 stays out by pattern.", "Quality Holding 201-204 volvió el 12-07; 205 sigue fuera por patrón.")),
    ],
    "tasks": [
        {"id": "A3-1", "text": T("In the simulator, find a need where an older lot is used up and a pallet gives up containers.",
                                 "En el simulador, encuentra una necesidad donde un lote viejo se use completo y una tarima ceda contenedores.")},
        {"id": "A3-2", "text": T("Read tabs/12_guide_rules.md on the hub and match each check to a line of tracker.classify.",
                                 "Lee tabs/12_guide_rules.md del hub y relaciona cada revisión con una línea de tracker.classify.")},
        {"id": "A3-3", "text": T("Run the suggestion tests: pytest tests/test_picking_tracker.py -k suggest.",
                                 "Corre las pruebas de la sugerencia: pytest tests/test_picking_tracker.py -k suggest.")},
    ],
    "teachback": T("Explain to Diego why the app took a small older bag before a full newer one.",
                   "Explícale a Diego por qué la app tomó una bolsa vieja y pequeña antes de una nueva y llena."),
})

A.append({
    "id": "A4", "part": "A", "minutes": 8, "videos": ["pk-04-tablet"],
    "title": T("The tablet: picking", "La tablet: pickear"),
    "summary": T(
        "The shared tablet opens on Who's picking?. The picker taps their name, opens a pick, and sees one tab per "
        "material with the plan already ticked. Every tick is saved at once.",
        "La tablet compartida abre en Who's picking?. El picker toca su nombre, abre un pick y ve una pestaña por "
        "material con el plan ya marcado. Cada marca se guarda al instante."),
    "narration": T(
        "The tablet is where pickers work. It is a shared device, so it does not know who is holding it. It opens on "
        "Who's picking?: one tile per picker with their open picks, and on the side the unassigned picks, which "
        "anyone can take by choosing their name. "
        "The picker taps their name. Their picks are listed; the open one is shown. The top line says where "
        "everything goes: move it to that destination in Plex, on the handheld. "
        "There is one tab per material. A tab shows what to pick, the lot rule if the creator locked one, and the "
        "running total against the need. The plan is already ticked, so in the normal case the picker just takes "
        "what is listed. "
        "The recommended rows are in the same order the rules chose: oldest first, partial containers first. Each row "
        "shows the pallet or container, the location, the lot, the best-by date and the quantity. A pallet opens to "
        "its containers. If the plan takes only some cartons of a pallet, the row says, for example, take one of four "
        "cartons. Nobody has to split anything in Plex. "
        "If a planned container is not there, Show other options lists more eligible containers, in the same order. "
        "Every tick is saved immediately, and the word Saved appears, so the board sees progress. If the connection "
        "drops, a red bar appears and unsaved ticks are sent again every ten seconds. "
        "After five minutes without a touch, the tablet returns to Who's picking?, so the next person does not act "
        "as the last one.",
        "La tablet es donde trabajan los pickers. Es un dispositivo compartido, así que no sabe quién la tiene. Abre en "
        "Who's picking?: un mosaico por picker con sus picks abiertos, y al lado los picks sin asignar, que cualquiera "
        "puede tomar eligiendo su nombre. "
        "El picker toca su nombre. Se listan sus picks; se muestra el abierto. La primera línea dice a dónde va todo: "
        "moverlo a ese destino en Plex, con la handheld. "
        "Hay una pestaña por material. Una pestaña muestra qué pickear, la regla de lote si quien creó fijó una, y el "
        "total acumulado contra la necesidad. El plan ya viene marcado, así que en el caso normal el picker solo toma "
        "lo que está en la lista. "
        "Las filas recomendadas siguen el orden que eligieron las reglas: lo más viejo primero, los contenedores "
        "parciales primero. Cada fila muestra la tarima o el contenedor, la ubicación, el lote, la fecha de "
        "caducidad y la cantidad. Una tarima se abre en sus contenedores. Si el plan toma solo algunas cajas de una "
        "tarima, la fila dice, por ejemplo, tomar una de cuatro cajas. Nadie tiene que dividir nada en Plex. "
        "Si un contenedor planeado no está, Show other options lista más contenedores elegibles, en el mismo orden. "
        "Cada marca se guarda al instante, y aparece la palabra Saved, así el tablero ve el avance. Si se cae la "
        "conexión, aparece una barra roja y las marcas sin guardar se reenvían cada diez segundos. "
        "Después de cinco minutos sin tocarla, la tablet regresa a Who's picking?, así la siguiente persona no actúa "
        "como la anterior."),
    "keypoints": T(
        ["Who's picking?: a tile per picker; unassigned picks on the side (choose your name to take one).",
         "One tab per material; the plan comes ticked; the total runs against the need.",
         "Rows in rule order; a pallet opens to its containers; “take 1 of 4 ctn” instead of splitting.",
         "“Show other options”: more eligible containers in the same order.",
         "Ticks save at once; offline = red bar and resend every 10 s; 5 idle minutes = back to Who's picking?."],
        ["Who's picking?: un mosaico por picker; picks sin asignar al lado (elige tu nombre para tomar uno).",
         "Una pestaña por material; el plan viene marcado; el total corre contra la necesidad.",
         "Filas en el orden de las reglas; una tarima se abre en sus contenedores; “take 1 of 4 ctn” en lugar de dividir.",
         "“Show other options”: más contenedores elegibles en el mismo orden.",
         "Las marcas se guardan al instante; sin conexión = barra roja y reenvío cada 10 s; 5 minutos sin uso = de vuelta a Who's picking?."]),
    "code": [
        {"file": "deploy/picking_tracker/app.py", "find": "@app.post(\"/picks/<pid>/items/<int:n>/select\")", "n": 22,
         "note": T("A tick: checked against the live list (bad_serials, held_elsewhere), saved with a snapshot of each container (CR3).",
                   "Una marca: revisada contra la lista en vivo (bad_serials, held_elsewhere), guardada con una foto de cada contenedor (CR3).")},
    ],
    "quiz": [
        Q(T("How does the tablet know who is picking?", "¿Cómo sabe la tablet quién está pickeando?"),
          [T("The Google sign-in on the tablet", "El inicio de sesión de Google en la tablet"),
           T("The picker taps their name on Who's picking?", "El picker toca su nombre en Who's picking?"),
           T("A badge scan", "Un escaneo de gafete"),
           T("Plex's handheld login", "El inicio de sesión de la handheld de Plex")], 1,
          T("The tablet is shared: the name tapped is the picker on every save (and only that picker's picks can be changed).",
            "La tablet es compartida: el nombre tocado es el picker en cada guardado (y solo se pueden cambiar los picks de ese picker).")),
        Q(T("The plan takes 1 of 4 cartons on a pallet. What does the picker do in Plex?", "El plan toma 1 de 4 cajas de una tarima. ¿Qué hace el picker en Plex?"),
          [T("Split the pallet first", "Dividir la tarima primero"),
           T("Move that carton's container; no split needed", "Mover el contenedor de esa caja; no hace falta dividir"),
           T("Move the whole pallet", "Mover toda la tarima"),
           T("Nothing", "Nada")], 1,
          T("The row names the containers to take; a container is never split.", "La fila nombra los contenedores a tomar; un contenedor nunca se divide.")),
        Q(T("The Wi-Fi drops while ticking. What happens to the ticks?", "Se cae el Wi-Fi mientras marca. ¿Qué pasa con las marcas?"),
          [T("Lost", "Se pierden"), T("Red bar; resent every 10 s until saved", "Barra roja; se reenvían cada 10 s hasta guardarse"),
           T("Saved in Plex", "Se guardan en Plex"), T("The tablet reloads", "La tablet se recarga")], 1,
          T("picker.html resends unsaved ticks every 10 s when the browser is online.", "picker.html reenvía las marcas sin guardar cada 10 s cuando el navegador tiene conexión.")),
        Q(T("Why does the tablet go back to Who's picking? after 5 idle minutes?", "¿Por qué la tablet regresa a Who's picking? después de 5 minutos sin uso?"),
          [T("To save battery", "Para ahorrar batería"), T("So the next person doesn't act as the last one", "Para que la siguiente persona no actúe como la anterior"),
           T("To refresh Plex data", "Para refrescar los datos de Plex"), T("To log out of Google", "Para cerrar sesión en Google")], 1,
          T("Shared device: the name on screen is who gets credit for every tick.", "Dispositivo compartido: el nombre en pantalla es a quien se le acredita cada marca.")),
        Q(T("A planned container is not on the rack. First step?", "Un contenedor planeado no está en el rack. ¿Primer paso?"),
          [T("Mark done anyway", "Marcar done de todos modos"), T("Show other options and tick another eligible one", "Show other options y marcar otro elegible"),
           T("Cancel the pick", "Cancelar el pick"), T("Call IT", "Llamar a TI")], 1,
          T("Other options keeps the rule order; if nothing fits, report a problem (lesson A6).", "Other options mantiene el orden de las reglas; si nada sirve, reportar un problema (lección A6).")),
    ],
    "tasks": [
        {"id": "A4-1", "text": T("On the test app, open the tablet as a picker, open a pick, untick and re-tick one container; watch “Saved”.",
                                 "En la app de prueba, abre la tablet como picker, abre un pick, desmarca y vuelve a marcar un contenedor; mira “Saved”.")},
        {"id": "A4-2", "text": T("Open a pallet row and find a “take N of M” line.", "Abre una fila de tarima y encuentra una línea “take N of M”.")},
    ],
    "teachback": T("Show a new picker the tablet in two minutes: name, pick, tab, ticks, other options.",
                   "Muéstrale la tablet a un picker nuevo en dos minutos: nombre, pick, pestaña, marcas, otras opciones."),
})

A.append({
    "id": "A5", "part": "A", "minutes": 9, "videos": ["pk-05-done", "pk-06-dropoff"],
    "title": T("Mark done and Drop off", "Mark done y Drop off"),
    "summary": T(
        "Mark done records a material when the ticked total covers the need, or the line was approved short. Since "
        "CR3 (12-10), moved containers stay selected, and Drop off lets the picker confirm what is at the line.",
        "Mark done registra un material cuando el total marcado cubre la necesidad, o la línea se aprobó corta. Desde "
        "CR3 (12-10), los contenedores movidos se quedan seleccionados, y Drop off deja al picker confirmar qué está en la línea."),
    "narration": T(
        "When the picker has moved the containers in Plex, they press Moved in Plex, mark done. The button is green "
        "only when the ticked total covers the need, or when the creator approved the line short. The app records "
        "each container with its quantity, lot, pallet and the location it came from, and opens the next material by "
        "itself. When the last material is done, the pick is Done and moves to Done today on the board. "
        "Change request three, from December tenth, fixed a real problem from the floor. Pickers often move containers "
        "to the line before pressing anything. Before the fix, the next live read no longer found those containers "
        "where they were, so they fell off the pick and the total dropped. "
        "Now the app keeps a snapshot of every selected container, its quantity, lot and pallet, taken when it was "
        "planned or ticked. Coverage counts the snapshot, not the live read. A moved container stays on the pick. "
        "Live reads still help: if Plex already shows a container at the destination, it reads Delivered. If it is "
        "somewhere unexpected, gone from stock, or its quantity changed, the row shows a warning. A warning never "
        "blocks Mark done. "
        "Drop off is the picker's way to say: this is at the line. Each selected pallet or container has a Drop off "
        "button, and there is Drop off all selected. When every selected container is dropped off or delivered, and "
        "the selection covers the need, the material closes by itself. Drop off can be undone while the material is "
        "open.",
        "Cuando el picker ya movió los contenedores en Plex, presiona Moved in Plex, mark done. El botón está verde "
        "solo cuando el total marcado cubre la necesidad, o cuando quien creó aprobó la línea corta. La app registra "
        "cada contenedor con su cantidad, lote, tarima y la ubicación de donde salió, y abre el siguiente material "
        "sola. Cuando el último material está listo, el pick queda Done y pasa a Done today en el tablero. "
        "La solicitud de cambio tres, del diez de diciembre, arregló un problema real de la planta. Los pickers muchas "
        "veces mueven los contenedores a la línea antes de presionar nada. Antes del arreglo, la siguiente lectura en "
        "vivo ya no encontraba esos contenedores donde estaban, así que se caían del pick y el total bajaba. "
        "Ahora la app guarda una foto de cada contenedor seleccionado, su cantidad, lote y tarima, tomada cuando se "
        "planeó o se marcó. La cobertura cuenta la foto, no la lectura en vivo. Un contenedor movido se queda en el "
        "pick. "
        "Las lecturas en vivo todavía ayudan: si Plex ya muestra un contenedor en el destino, dice Delivered. Si está "
        "en un lugar inesperado, ya no está en inventario, o cambió su cantidad, la fila muestra una advertencia. Una "
        "advertencia nunca bloquea Mark done. "
        "Drop off es la forma del picker de decir: esto ya está en la línea. Cada tarima o contenedor seleccionado "
        "tiene un botón Drop off, y existe Drop off all selected. Cuando todo lo seleccionado está entregado o "
        "delivered, y la selección cubre la necesidad, el material se cierra solo. Drop off se puede deshacer mientras "
        "el material está abierto."),
    "keypoints": T(
        ["Mark done: green only when ticked ≥ need, or the line is approved short. Records serial, qty, lot, pallet, from-location.",
         "CR3: each selected container keeps a snapshot (qty, lot, pallet) from plan or tick; coverage counts the snapshot.",
         "Live states: Delivered (Plex shows it at the destination); warnings (elsewhere, gone, new qty) never block Done.",
         "Drop off per row, or Drop off all selected. All dropped/delivered + covered = the material closes by itself.",
         "The last material done = the pick is Done (“Done today” on the board)."],
        ["Mark done: verde solo cuando marcado ≥ necesidad, o la línea está aprobada corta. Registra serie, cantidad, lote, tarima, ubicación de origen.",
         "CR3: cada contenedor seleccionado guarda una foto (cantidad, lote, tarima) del plan o de la marca; la cobertura cuenta la foto.",
         "Estados en vivo: Delivered (Plex lo muestra en el destino); las advertencias (en otro lugar, desaparecido, otra cantidad) nunca bloquean Done.",
         "Drop off por fila, o Drop off all selected. Todo entregado + cubierto = el material se cierra solo.",
         "El último material listo = el pick queda Done (“Done today” en el tablero)."]),
    "code": [
        {"file": "deploy/picking_tracker/app.py", "find": "def selection_state(", "n": 26,
         "note": T("CR3: what each ticked container is doing now. Live reads never untick a container.",
                   "CR3: qué está haciendo cada contenedor marcado. Las lecturas en vivo nunca desmarcan un contenedor.")},
        {"file": "deploy/picking_tracker/app.py", "find": "def item_done(pid, n)", "n": 30,
         "note": T("Mark done: the checks, then one event, guarded against a double tap.",
                   "Mark done: las revisiones, luego un evento, protegido contra el doble toque.")},
    ],
    "quiz": [
        Q(T("A picker moved a pallet to the line, then opened the tablet. Does it still count?", "Un picker movió una tarima a la línea y luego abrió la tablet. ¿Todavía cuenta?"),
          [T("No, Plex no longer has it at the rack", "No, Plex ya no la tiene en el rack"),
           T("Yes: coverage counts the snapshot taken when it was planned or ticked", "Sí: la cobertura cuenta la foto tomada cuando se planeó o marcó"),
           T("Only after a creator approves it", "Solo después de que quien crea lo apruebe"),
           T("Only on the test app", "Solo en la app de prueba")], 1,
          T("CR3 (12-10). Before it, the live read dropped moved containers.", "CR3 (12-10). Antes, la lectura en vivo quitaba los contenedores movidos.")),
        Q(T("A container shows “quantity now 12 (was 20)”. Can the picker mark done?", "Un contenedor muestra “quantity now 12 (was 20)”. ¿Puede el picker marcar done?"),
          [T("No, the warning blocks it", "No, la advertencia lo bloquea"), T("Yes: a warning never blocks Done", "Sí: una advertencia nunca bloquea Done"),
           T("Only if it is dropped off", "Solo si está entregado"), T("Only with a creator", "Solo con quien crea")], 1,
          T("The line may already be using it. Warnings inform; they don't stop the floor.", "La línea puede ya estar usándolo. Las advertencias informan; no detienen la planta.")),
        Q(T("When does a material close by itself?", "¿Cuándo se cierra solo un material?"),
          [T("After 60 minutes", "Después de 60 minutos"),
           T("When every selected container is dropped off or delivered and the selection covers the need (or approved short)",
             "Cuando todo lo seleccionado está entregado (dropped off o delivered) y la selección cubre la necesidad (o es corta aprobada)"),
           T("When Plex closes the job", "Cuando Plex cierra el job"),
           T("Never; only Mark done closes", "Nunca; solo Mark done cierra")], 1,
          T("dropoff() writes item_done (or item_short) with closed_by: dropoff.", "dropoff() escribe item_done (o item_short) con closed_by: dropoff.")),
        Q(T("Two people press Mark done at the same moment. How many done events are saved?", "Dos personas presionan Mark done al mismo tiempo. ¿Cuántos eventos done se guardan?"),
          [T("Two", "Dos"), T("One: the guard runs under the store's write lock", "Uno: la protección corre bajo el candado de escritura del store"),
           T("None", "Ninguno"), T("It depends on Plex", "Depende de Plex")], 1,
          T("store.add(guard=…) refuses “Already marked done.” for the second (12-07 audit).", "store.add(guard=…) rechaza “Already marked done.” para el segundo (auditoría 12-07).")),
        Q(T("What does Delivered mean on a row?", "¿Qué significa Delivered en una fila?"),
          [T("The picker pressed Drop off", "El picker presionó Drop off"),
           T("Plex shows the container at the pick's destination", "Plex muestra el contenedor en el destino del pick"),
           T("The job consumed it", "El job lo consumió"), T("A creator confirmed it", "Quien crea lo confirmó")], 1,
          T("Dropped off is the picker's word; Delivered is Plex's.", "Dropped off es la palabra del picker; Delivered es la de Plex.")),
    ],
    "tasks": [
        {"id": "A5-1", "text": T("Follow the Monday 12-14 CR3 test script in the hub's Change requests tab.",
                                 "Sigue el guion de prueba de CR3 del lunes 12-14 en la pestaña Change requests del hub.")},
        {"id": "A5-2", "text": T("Drop off one pallet, undo it, then Drop off all selected and watch the material close.",
                                 "Entrega una tarima, deshazlo, luego Drop off all selected y mira cómo se cierra el material.")},
    ],
    "teachback": T("Explain to Jennilyn, in plain words, what CR3 changed and why nothing falls off a pick now.",
                   "Explícale a Jennilyn, en palabras simples, qué cambió CR3 y por qué ya nada se cae de un pick."),
})

A.append({
    "id": "A6", "part": "A", "minutes": 10, "videos": ["pk-07-problem", "pk-08-pickpage", "pk-14-guards"],
    "title": T("Problems, changes and safeguards", "Problemas, cambios y protecciones"),
    "summary": T(
        "Pickers report problems; creators reassign, edit, leave off, cancel and undo cancel on the pick's page. "
        "Safeguards stop the wrong person, a double tap, a cancelled pick and a container held by another pick.",
        "Los pickers reportan problemas; quienes crean reasignan, editan, quitan, cancelan y deshacen la cancelación "
        "en la página del pick. Las protecciones detienen a la persona equivocada, el doble toque, un pick cancelado y "
        "un contenedor que tiene otro pick."),
    "narration": T(
        "Things go wrong on the floor, and the app has an answer for each one. "
        "When a container is not where Plex says, has the wrong quantity, or is damaged, the picker presses Report a "
        "problem, picks a reason and writes a few words. The board shows the problem in red on that pick, so the "
        "creator decides: another container, short, or cancel. "
        "The creator works on the pick's own page. From there they can reassign to another picker or unassign; edit "
        "the name, priority, area, destination, needed-by and note; leave a material off, which takes two taps and "
        "frees its containers at once; and ask Where are they now in Plex, which reads each container's live "
        "location. History lists every change with who made it and when. Nothing is ever deleted. "
        "Cancel asks for a confirm and an optional reason, and frees the containers. Undo cancel brings the pick back, "
        "but only if no other open pick took its containers in the meantime. "
        "Now the safeguards. A pick given to Gary, opened from Carlos's name on the tablet, says this is Gary's pick "
        "now, and nothing can be ticked or closed: a creator must reassign it. A cancelled pick cannot be ticked. A "
        "container can be on one open pick only; trying to bring it back onto another is refused with the pick that "
        "holds it. A tick of a serial that is not a container of that material is refused. A double tap saves once and "
        "says Already saved. And a form left open too long is refused with a clear message instead of saving old data.",
        "En la planta las cosas fallan, y la app tiene una respuesta para cada una. "
        "Cuando un contenedor no está donde dice Plex, tiene otra cantidad o está dañado, el picker presiona Report a "
        "problem, elige una razón y escribe unas palabras. El tablero muestra el problema en rojo en ese pick, así quien "
        "lo creó decide: otro contenedor, corto o cancelar. "
        "Quien crea trabaja en la página del pick. Desde ahí puede reasignar a otro picker o desasignar; editar el "
        "nombre, la prioridad, el área, el destino, la hora requerida y la nota; quitar un material, que pide dos "
        "toques y libera sus contenedores al instante; y preguntar Where are they now in Plex, que lee la ubicación en "
        "vivo de cada contenedor. El historial lista cada cambio con quién lo hizo y cuándo. Nunca se borra nada. "
        "Cancelar pide confirmación y una razón opcional, y libera los contenedores. Undo cancel regresa el pick, pero "
        "solo si ningún otro pick abierto tomó sus contenedores mientras tanto. "
        "Ahora las protecciones. Un pick asignado a Gary, abierto desde el nombre de Carlos en la tablet, dice que ahora "
        "es el pick de Gary, y no se puede marcar ni cerrar nada: quien crea debe reasignarlo. Un pick cancelado no se "
        "puede marcar. Un contenedor solo puede estar en un pick abierto; intentar regresarlo a otro se rechaza "
        "nombrando el pick que lo tiene. Una marca de una serie que no es contenedor de ese material se rechaza. Un "
        "doble toque se guarda una vez y dice Already saved. Y un formulario abierto demasiado tiempo se rechaza con un "
        "mensaje claro en lugar de guardar datos viejos."),
    "keypoints": T(
        ["Report a problem (picker): reason + text; shows in red on the board for the creator to decide.",
         "Pick page (creator): reassign/unassign, edit, leave off (two taps), Where are they now, History, Cancel, Undo cancel.",
         "Undo cancel only if no other open pick took its containers (held_elsewhere).",
         "not_yours: another picker's pick or a cancelled pick cannot be changed from the tablet.",
         "bad_serials: only containers of this material; one open pick per container; double taps save once (“once” token)."],
        ["Report a problem (picker): razón + texto; sale en rojo en el tablero para que quien creó decida.",
         "Página del pick (quien crea): reasignar/desasignar, editar, quitar (dos toques), Where are they now, History, Cancel, Undo cancel.",
         "Undo cancel solo si ningún otro pick abierto tomó sus contenedores (held_elsewhere).",
         "not_yours: el pick de otro picker o un pick cancelado no se pueden cambiar desde la tablet.",
         "bad_serials: solo contenedores de este material; un pick abierto por contenedor; el doble toque se guarda una vez (token “once”)."]),
    "code": [
        {"file": "deploy/picking_tracker/app.py", "find": "def not_yours(p: dict)", "n": 22,
         "note": T("The two checks every tablet write passes: whose pick, and which serials.",
                   "Las dos revisiones de cada escritura de la tablet: de quién es el pick, y qué series.")},
        {"file": "deploy/picking_tracker/app.py", "find": "def held_elsewhere(", "n": 12,
         "note": T("One open pick per container, on every path that brings containers back.",
                   "Un pick abierto por contenedor, en cada camino que regresa contenedores.")},
    ],
    "quiz": [
        Q(T("Carlos opens Gary's pick on the tablet. What can he do?", "Carlos abre el pick de Gary en la tablet. ¿Qué puede hacer?"),
          [T("Tick and close it", "Marcarlo y cerrarlo"), T("Nothing until a creator reassigns it", "Nada hasta que quien crea lo reasigne"),
           T("Only Drop off", "Solo Drop off"), T("Only report a problem", "Solo reportar un problema")], 1,
          T("Audit 12-02: any name could tick anyone's pick. not_yours() stops it.", "Auditoría 12-02: cualquier nombre podía marcar el pick de cualquiera. not_yours() lo detiene.")),
        Q(T("A creator cancels a pick, then another pick takes one of its containers. Undo cancel?", "Quien crea cancela un pick, luego otro pick toma uno de sus contenedores. ¿Undo cancel?"),
          [T("Works and moves the container back", "Funciona y regresa el contenedor"),
           T("Refused, naming the pick that holds the container", "Se rechaza, nombrando el pick que tiene el contenedor"),
           T("Works and both picks share it", "Funciona y ambos picks lo comparten"), T("Deletes the other pick", "Borra el otro pick")], 1,
          T("held_elsewhere on every path that brings containers back (audit 12-02).", "held_elsewhere en cada camino que regresa contenedores (auditoría 12-02).")),
        Q(T("Where does a picker's “Report a problem” show up for the creator?", "¿Dónde ve quien crea el “Report a problem” de un picker?"),
          [T("Email", "Correo"), T("In red on the pick, on the board", "En rojo en el pick, en el tablero"), T("In Plex", "En Plex"), T("Only in History", "Solo en History")], 1,
          T("Problems are events on the pick; the board shows them.", "Los problemas son eventos del pick; el tablero los muestra.")),
        Q(T("Why does Leave off on the pick page need two taps?", "¿Por qué Leave off en la página del pick pide dos toques?"),
          [T("Plex needs time", "Plex necesita tiempo"), T("It frees the containers at once; the second tap confirms", "Libera los contenedores al instante; el segundo toque confirma"),
           T("It deletes the material", "Borra el material"), T("It's a bug", "Es un error")], 1,
          T("“Tap again to leave it off”: an easy mistake to make on a touch screen.", "“Tap again to leave it off”: un error fácil en una pantalla táctil.")),
        Q(T("Is a cancelled pick deleted?", "¿Se borra un pick cancelado?"),
          [T("Yes", "Sí"), T("No: cancel is an event; History keeps everything", "No: cancelar es un evento; History guarda todo"),
           T("After 5 days", "Después de 5 días"), T("Only on production", "Solo en producción")], 1,
          T("The store is append-only. Even an admin undo is a new “void” event.", "El store es de solo agregar. Incluso un deshacer de admin es un evento “void” nuevo.")),
    ],
    "tasks": [
        {"id": "A6-1", "text": T("Report a problem on a practice pick and find it on the board.", "Reporta un problema en un pick de práctica y encuéntralo en el tablero.")},
        {"id": "A6-2", "text": T("Cancel and Undo cancel a practice pick; read its History.", "Cancela y deshaz la cancelación de un pick de práctica; lee su History.")},
        {"id": "A6-3", "text": T("Read the hub's “Exceptions” tab end to end.", "Lee completa la pestaña “Exceptions” del hub.")},
    ],
    "teachback": T("List the five safeguards from memory and the audit that added each.", "Enumera de memoria las cinco protecciones y la auditoría que agregó cada una."),
})

A.append({
    "id": "A7", "part": "A", "minutes": 5, "videos": ["pk-09-recent"],
    "title": T("Recently picked", "Recently picked"),
    "summary": T(
        "What went to which line for which job, over the last 5 business days, searchable by job, lot, pallet, serial, "
        "material or line. The job cannot be written on a container in Plex; this page is how the floor knows.",
        "Qué fue a qué línea para qué job, en los últimos 5 días hábiles, con búsqueda por job, lote, tarima, serie, "
        "material o línea. El job no se puede escribir en un contenedor en Plex; esta página es cómo lo sabe la planta."),
    "narration": T(
        "Recently picked answers a question the floor asks every day: this material is at my line, what job is it "
        "for? Plex cannot hold the job on a container, so the app keeps it. "
        "The page lists every material marked done in the last five business days, newest first: the job, or jobs, "
        "the line it went to, the material, the quantity, the lots and pallets, who picked it and when. "
        "The search box takes a job number, a lot, a pallet LP number, a serial, a material or a line. Each row opens "
        "to every serial with its lot and pallet. "
        "For a job-set pick, change request one made the row list every job the line covers, not only the first. "
        "A cancelled pick's lines are marked, so nobody thinks that material went to the line. "
        "For reporting outside the app, the same facts are in BigQuery, in the view PlexOps dot picks done.",
        "Recently picked responde una pregunta que la planta hace cada día: este material está en mi línea, ¿para qué "
        "job es? Plex no puede guardar el job en un contenedor, así que la app lo guarda. "
        "La página lista cada material marcado como terminado en los últimos cinco días hábiles, lo más nuevo primero: "
        "el job, o los jobs, la línea a la que fue, el material, la cantidad, los lotes y tarimas, quién lo pickeó y "
        "cuándo. "
        "La búsqueda acepta un número de job, un lote, un número de tarima LP, una serie, un material o una línea. Cada "
        "fila se abre en cada serie con su lote y tarima. "
        "Para un pick de job set, la solicitud de cambio uno hizo que la fila liste cada job que cubre la línea, no "
        "solo el primero. "
        "Las líneas de un pick cancelado se marcan, para que nadie piense que ese material fue a la línea. "
        "Para reportes fuera de la app, los mismos datos están en BigQuery, en la vista PlexOps punto picks done."),
    "keypoints": T(
        ["Last 5 business days (PICK_RECENT_DAYS), newest first.",
         "Search: job, lot, LP, serial, material or line; each row lists every serial.",
         "Job-set lines list every job they cover (CR1).",
         "Cancelled picks are marked, not hidden.",
         "Reporting: BigQuery view PlexOps.picks_done."],
        ["Últimos 5 días hábiles (PICK_RECENT_DAYS), lo más nuevo primero.",
         "Búsqueda: job, lote, LP, serie, material o línea; cada fila lista cada serie.",
         "Las líneas de job set listan cada job que cubren (CR1).",
         "Los picks cancelados se marcan, no se ocultan.",
         "Reportes: vista de BigQuery PlexOps.picks_done."]),
    "quiz": [
        Q(T("A lead finds a tote at Bottling 3 and wants to know its job. Where?", "Un líder encuentra un contenedor en Bottling 3 y quiere saber su job. ¿Dónde?"),
          [T("Plex container screen", "Pantalla de contenedor de Plex"), T("Recently picked, search the serial", "Recently picked, buscar la serie"),
           T("The board", "El tablero"), T("Admin", "Admin")], 1,
          T("Plex has no job on a container; the app recorded it.", "Plex no tiene el job en un contenedor; la app lo registró.")),
        Q(T("How far back does Recently picked go?", "¿Qué tan atrás llega Recently picked?"),
          [T("24 hours", "24 horas"), T("5 business days", "5 días hábiles"), T("30 days", "30 días"), T("Forever", "Siempre")], 1,
          T("RECENT_DAYS = 5 business days; older history is in PlexOps.picks_done.", "RECENT_DAYS = 5 días hábiles; la historia anterior está en PlexOps.picks_done.")),
        Q(T("A job-set line covered jobs 4306, 4307 and 4308. What does its row show?", "Una línea de job set cubrió los jobs 4306, 4307 y 4308. ¿Qué muestra su fila?"),
          [T("4306 only", "Solo 4306"), T("All three jobs", "Los tres jobs"), T("The set number only", "Solo el número de set"), T("Nothing", "Nada")], 1,
          T("CR1: every job the line covers.", "CR1: cada job que cubre la línea.")),
        Q(T("Where would an analyst query picks for a monthly report?", "¿Dónde consultaría un analista los picks para un reporte mensual?"),
          [T("PlexOps.picks_done", "PlexOps.picks_done"), T("Plex ODBC", "ODBC de Plex"), T("The tablet", "La tablet"), T("sw.js", "sw.js")], 0,
          T("The view over pick_events built for reporting.", "La vista sobre pick_events hecha para reportes.")),
        Q(T("A cancelled pick had one material done. Is it on Recently picked?", "Un pick cancelado tenía un material terminado. ¿Está en Recently picked?"),
          [T("Hidden", "Oculto"), T("Shown, marked cancelled", "Se muestra, marcado como cancelado"), T("Shown as normal", "Se muestra normal"), T("Deleted", "Borrado")], 1,
          T("12-07 review: cancelled lines used to look like they went to the line.", "Revisión 12-07: las líneas canceladas parecían haber ido a la línea.")),
    ],
    "tasks": [
        {"id": "A7-1", "text": T("Search Recently picked by a lot number and by an LP number.", "Busca en Recently picked por un número de lote y por un número LP.")},
        {"id": "A7-2", "text": T("Query PlexOps.picks_done for the last 7 days (bq, read-only).", "Consulta PlexOps.picks_done de los últimos 7 días (bq, solo lectura).")},
    ],
    "teachback": T("Explain why this page exists, in one sentence a picker would understand.", "Explica por qué existe esta página, en una frase que un picker entienda."),
})

A.append({
    "id": "A8", "part": "A", "minutes": 11, "videos": ["pk-10-jobset", "pk-11-blend"],
    "title": T("Job sets and grouped blend picks", "Job sets y picks de mezcla agrupados"),
    "summary": T(
        "A blend in Plex is a job set: one blend job plus one weighing job per raw material. CR1 makes one line per "
        "material and drops what the set makes itself. CR4 (test app) puts several blends of one product into one pick.",
        "Una mezcla en Plex es un job set: un job de mezcla más un job de pesado por materia prima. CR1 hace una línea "
        "por material y quita lo que el set hace por sí mismo. CR4 (app de prueba) junta varias mezclas de un producto en un pick."),
    "narration": T(
        "Blending is different, because in Plex a blend is a job set. One blend job, plus one weighing job, a "
        "Pre-Weigh job, for each raw material. A weighing job's part revision starts with the word Weigh. "
        "A creator types the set number instead of a job number. The app reads the set's members from our BigQuery "
        "copy, refreshed every morning, then reads every member job live from Plex. Closed jobs are left out and "
        "counted. "
        "Change request one fixed a double count. The blend job's own bill of materials lists the weighed materials, "
        "and the weighing jobs make exactly those. Before the fix, a blend set asked for every weighed material twice. "
        "Now a line is dropped when another job of the same set makes that material, and the rest is combined: one line "
        "per material and unit, with the need summed and every job it covers listed. "
        "Change request two made the PW locations valid destinations for Blending, along with Pre-Weigh Staging, and "
        "never a source. "
        "Change request four, on the test app only for now, is the grouped blend pick: one pick for several blends of "
        "the same product. Find the blend by part number or name. Its open job sets are listed with their jobs and due "
        "dates. Sets not picked yet and due within fourteen days start ticked. A set is flagged Differs when its "
        "materials are not the same as most sets, or a quantity is more than ten percent from the middle value; a "
        "flagged set starts unticked. "
        "Create pick then shows one line per raw material over all ticked sets, with a breakdown of what each set "
        "needs. How to split the work lets the creator put materials into groups one to four; each group becomes its "
        "own pick with its own picker. Cancelling one pick of the group cancels the whole group.",
        "Blending es diferente, porque en Plex una mezcla es un job set. Un job de mezcla, más un job de pesado, un job "
        "de Pre-Weigh, por cada materia prima. La revisión de parte de un job de pesado empieza con la palabra Weigh. "
        "Quien crea escribe el número de set en lugar de un número de job. La app lee los miembros del set de nuestra "
        "copia en BigQuery, que se actualiza cada mañana, y luego lee cada job en vivo de Plex. Los jobs cerrados se "
        "dejan fuera y se cuentan. "
        "La solicitud de cambio uno arregló un conteo doble. La lista de materiales del job de mezcla incluye los "
        "materiales pesados, y los jobs de pesado hacen exactamente esos. Antes del arreglo, un set de mezcla pedía "
        "cada material pesado dos veces. Ahora una línea se quita cuando otro job del mismo set hace ese material, y "
        "el resto se combina: una línea por material y unidad, con la necesidad sumada y cada job que cubre listado. "
        "La solicitud de cambio dos hizo que las ubicaciones PW sean destinos válidos para Blending, junto con "
        "Pre-Weigh Staging, y nunca origen. "
        "La solicitud de cambio cuatro, por ahora solo en la app de prueba, es el pick de mezcla agrupado: un pick para "
        "varias mezclas del mismo producto. Busca la mezcla por número de parte o nombre. Se listan sus job sets "
        "abiertos con sus jobs y fechas. Los sets sin pick y que vencen en catorce días empiezan marcados. Un set se "
        "marca Differs cuando sus materiales no son los mismos que la mayoría, o una cantidad está a más de diez por "
        "ciento del valor medio; un set marcado empieza sin marcar. "
        "Create pick muestra entonces una línea por materia prima sobre todos los sets marcados, con un desglose de lo "
        "que necesita cada set. How to split the work deja a quien crea poner materiales en grupos del uno al cuatro; "
        "cada grupo es su propio pick con su propio picker. Cancelar un pick del grupo cancela todo el grupo."),
    "keypoints": T(
        ["Job set = blend job + one weighing job (revision Weigh…) per raw material. Members from the BigQuery copy (refreshed each morning); jobs live.",
         "CR1 (both apps): drop a line another job of the set makes; combine the rest (one per material and unit, need summed, jobs listed).",
         "CR2 (both apps): PW locations are Blending destinations, never sources.",
         "CR4 (test app, PICK_BLEND_PICKS): several sets of one blend; default = not picked and due within 14 days; “Differs” = other materials or > 10% from the median.",
         "Groups 1-4 = one pick each with its own picker; cancelling one cancels the group."],
        ["Job set = job de mezcla + un job de pesado (revisión Weigh…) por materia prima. Miembros de la copia en BigQuery (cada mañana); jobs en vivo.",
         "CR1 (ambas apps): quitar una línea que otro job del set hace; combinar el resto (una por material y unidad, necesidad sumada, jobs listados).",
         "CR2 (ambas apps): las ubicaciones PW son destinos de Blending, nunca origen.",
         "CR4 (app de prueba, PICK_BLEND_PICKS): varios sets de una mezcla; por defecto = sin pick y vencen en 14 días; “Differs” = otros materiales o > 10% de la mediana.",
         "Grupos 1-4 = un pick cada uno con su propio picker; cancelar uno cancela el grupo."]),
    "code": [
        {"file": "deploy/picking_tracker/tracker.py", "find": "def set_lines(", "n": 34,
         "note": T("CR1: drop what the set makes itself, combine the rest.", "CR1: quitar lo que el set hace por sí mismo, combinar el resto.")},
        {"file": "deploy/picking_tracker/tracker.py", "find": "def compare_sets(", "n": 27,
         "note": T("CR4: the “Differs” flag.", "CR4: la marca “Differs”.")},
    ],
    "quiz": [
        Q(T("Blend job 4306 needs 5.35 kg of material M; weighing job 4307 of the same set makes M. How many lines for M?",
            "El job de mezcla 4306 necesita 5.35 kg del material M; el job de pesado 4307 del mismo set hace M. ¿Cuántas líneas para M?"),
          [T("Two", "Dos"), T("One: 4307's own line (the raw M it weighs); 4306's is dropped", "Una: la de 4307 (el M crudo que pesa); la de 4306 se quita"),
           T("None", "Ninguna"), T("Three", "Tres")], 1,
          T("set_lines drops a line another job of the set makes (Plex PROD set 800 example).", "set_lines quita una línea que otro job del set hace (ejemplo del set 800 en Plex PROD).")),
        Q(T("Where do job set members come from?", "¿De dónde vienen los miembros de un job set?"),
          [T("Plex REST API", "API REST de Plex"), T("Our BigQuery copy (Part_v_Job_Set_Member), refreshed every morning", "Nuestra copia en BigQuery (Part_v_Job_Set_Member), actualizada cada mañana"),
           T("The creator types them", "Quien crea los escribe"), T("Monday.com", "Monday.com")], 1,
          T("The API has no job sets; part_routing extracts them since 12-01. A set made today may not be there until tomorrow.",
            "La API no tiene job sets; part_routing los extrae desde el 12-01. Un set hecho hoy puede no estar hasta mañana.")),
        Q(T("A set's quantity of one material is 15% above the median. What happens on Blend pick?", "La cantidad de un material en un set está 15% arriba de la mediana. ¿Qué pasa en Blend pick?"),
          [T("It is refused", "Se rechaza"), T("Flagged “Differs” and unticked; the creator may still tick it", "Se marca “Differs” y sin marcar; quien crea todavía puede marcarlo"),
           T("Quantities are averaged", "Se promedian las cantidades"), T("Nothing", "Nada")], 1,
          T("compare_sets tolerance 10%.", "compare_sets tolerancia 10%.")),
        Q(T("A grouped blend pick has 3 groups. A creator cancels group 2's pick. Result?", "Un pick de mezcla agrupado tiene 3 grupos. Quien crea cancela el pick del grupo 2. ¿Resultado?"),
          [T("Only group 2 is cancelled", "Solo se cancela el grupo 2"), T("All three picks are cancelled and their containers freed", "Los tres picks se cancelan y sus contenedores se liberan"),
           T("Refused", "Se rechaza"), T("Group 2 merges into group 1", "El grupo 2 se une al grupo 1")], 1,
          T("cancel() cancels every pick with the same group_id.", "cancel() cancela cada pick con el mismo group_id.")),
        Q(T("Why is /new/blend a 404 on the production app today?", "¿Por qué /new/blend es 404 en la app de producción hoy?"),
          [T("A bug", "Un error"), T("PICK_BLEND_PICKS is off there until CR4 is tried on the test app", "PICK_BLEND_PICKS está apagado ahí hasta probar CR4 en la app de prueba"),
           T("Production has no blends", "Producción no tiene mezclas"), T("IAP blocks it", "IAP lo bloquea")], 1,
          T("Decision 12-11: production got CR1-CR3; CR4 after Tuesday's test.", "Decisión 12-11: producción recibió CR1-CR3; CR4 después de la prueba del martes.")),
    ],
    "tasks": [
        {"id": "A8-1", "text": T("Look up job set 1060 on the test app; count the lines and read the “dropped” note.",
                                 "Busca el job set 1060 en la app de prueba; cuenta las líneas y lee la nota de “dropped”.")},
        {"id": "A8-2", "text": T("Follow the Tuesday 12-15 CR4 script (hub, Change requests).", "Sigue el guion de CR4 del martes 12-15 (hub, Change requests).")},
    ],
    "teachback": T("Draw a job set on paper and show which BOM line CR1 drops, and why.", "Dibuja un job set en papel y muestra qué línea del BOM quita CR1, y por qué."),
})

A.append({
    "id": "A9", "part": "A", "minutes": 9, "videos": ["pk-12-schedule", "pk-13-admin"],
    "title": T("Blend schedule and Admin", "Blend schedule y Admin"),
    "summary": T(
        "The Blend schedule (CR5, test app) moves blends' job operations to other workcenters in Plex: preview first, "
        "then 10 at a time, each read back. Admin holds creators, schedulers, rules and pickers, all as events.",
        "El Blend schedule (CR5, app de prueba) mueve las operaciones de jobs de mezclas a otros centros de trabajo en "
        "Plex: primero la vista previa, luego de 10 en 10, cada una verificada. Admin guarda quienes crean, quienes "
        "programan, reglas y pickers, todo como eventos."),
    "narration": T(
        "The Blend schedule is the only page that changes Plex, and only for blend schedulers, a role set on Admin. "
        "It exists on the test app, where Plex writes are switched on. "
        "The scheduler searches a blend, ticks the job sets to move, and chooses a weighing workcenter and a blend "
        "workcenter. Only workcenters that Plex approves for every selected job are offered. Plex itself would accept "
        "any workcenter; this check is the app's. "
        "Preview lists every job operation that would change, from which workcenter to which. Nothing is sent yet. "
        "Apply plans again live, then sends the changes ten at a time, at most four at once. Each change reads the "
        "operation first, skips a closed one, sends the new workcenter, and reads it back. Plex answers success even "
        "to a workcenter it ignores, so only a matching read-back counts as changed. Failures are listed and can be "
        "retried. "
        "Admin is for approved creators. It holds four lists: who can create picks, who can schedule blends, the pick "
        "rules, and the picker list. Pickers are Plex employees whose position is warehouse technician or lead, plus "
        "people added as Other; a picker can be hidden from the tablet. "
        "Every change on Admin is an event with who and when, like every pick change, and it works at once, with no "
        "deploy. Back to default returns a rule to Jennilyn's list.",
        "El Blend schedule es la única página que cambia Plex, y solo para quienes programan mezclas, un rol que se "
        "pone en Admin. Existe en la app de prueba, donde las escrituras a Plex están encendidas. "
        "Quien programa busca una mezcla, marca los job sets a mover, y elige un centro de trabajo de pesado y uno de "
        "mezcla. Solo se ofrecen centros que Plex aprueba para cada job seleccionado. Plex aceptaría cualquier centro; "
        "esta revisión es de la app. "
        "La vista previa lista cada operación de job que cambiaría, de qué centro a cuál. Todavía no se envía nada. "
        "Aplicar vuelve a planear en vivo, y luego envía los cambios de diez en diez, como máximo cuatro a la vez. Cada "
        "cambio lee primero la operación, se salta una cerrada, envía el centro nuevo, y lo vuelve a leer. Plex "
        "responde éxito incluso a un centro que ignora, así que solo una lectura que coincide cuenta como cambiado. "
        "Los fallos se listan y se pueden reintentar. "
        "Admin es para quienes crean. Tiene cuatro listas: quién puede crear picks, quién puede programar mezclas, las "
        "reglas de picking, y la lista de pickers. Los pickers son empleados de Plex cuyo puesto es técnico o líder de "
        "almacén, más personas agregadas como Other; un picker se puede ocultar de la tablet. "
        "Cada cambio en Admin es un evento con quién y cuándo, igual que cada cambio de un pick, y funciona al "
        "instante, sin despliegue. Back to default regresa una regla a la lista de Jennilyn."),
    "keypoints": T(
        ["Blend schedule: blend schedulers only; writes only where PICK_PLEX_WRITES=1 (test app).",
         "Only workcenters approved for every selected job; Preview sends nothing.",
         "Apply: re-plan live, batches of 10 (PICK_SCHED_BATCH), 4 at once; read → skip closed → PUT → read back. Only a matching read-back counts.",
         "Admin: creators, schedulers, rules, pickers. Config events (pick_id _config); effective at once.",
         "Pickers = Plex position matching ^(Technician|Lead)…Warehouse, plus “Other”; can be hidden."],
        ["Blend schedule: solo quienes programan mezclas; escribe solo donde PICK_PLEX_WRITES=1 (app de prueba).",
         "Solo centros aprobados para cada job seleccionado; la vista previa no envía nada.",
         "Aplicar: volver a planear en vivo, lotes de 10 (PICK_SCHED_BATCH), 4 a la vez; leer → saltar cerradas → PUT → volver a leer. Solo cuenta una lectura que coincide.",
         "Admin: quienes crean, quienes programan, reglas, pickers. Eventos de configuración (pick_id _config); efectivos al instante.",
         "Pickers = puesto en Plex que coincide con ^(Technician|Lead)…Warehouse, más “Other”; se pueden ocultar."]),
    "code": [
        {"file": "deploy/picking_tracker/app.py", "find": "def _apply_one(u: dict)", "n": 24,
         "note": T("One workcenter change: read, skip closed, PUT, read back.", "Un cambio de centro: leer, saltar cerradas, PUT, volver a leer.")},
    ],
    "quiz": [
        Q(T("Plex answers 201 to a workcenter PUT. Is it changed?", "Plex responde 201 a un PUT de centro de trabajo. ¿Está cambiado?"),
          [T("Yes", "Sí"), T("Only if the read-back shows the new workcenter", "Solo si la lectura de vuelta muestra el centro nuevo"),
           T("After the next ETL", "Después del siguiente ETL"), T("Only on production", "Solo en producción")], 1,
          T("Tested 12-11: Plex answers 201 even to a workcenter id it ignores.", "Probado el 12-11: Plex responde 201 incluso a un id de centro que ignora.")),
        Q(T("Who can open the Blend schedule?", "¿Quién puede abrir el Blend schedule?"),
          [T("Any creator", "Cualquiera que crea"), T("Blend schedulers set on Admin", "Quienes programan mezclas, puestos en Admin"),
           T("Pickers", "Pickers"), T("Anyone", "Cualquiera")], 1,
          T("scheduler_only; chris.bible@ is to be added on the test app before Tuesday.", "scheduler_only; chris.bible@ se debe agregar en la app de prueba antes del martes.")),
        Q(T("A creator adds “Bulk Room 2” to excluded locations on Admin. When does it apply?", "Quien crea agrega “Bulk Room 2” a las ubicaciones excluidas en Admin. ¿Cuándo aplica?"),
          [T("After a deploy", "Después de un despliegue"), T("At once, for new suggestions", "Al instante, para sugerencias nuevas"),
           T("Tomorrow morning", "Mañana en la mañana"), T("After Jennilyn approves", "Después de que Jennilyn apruebe")], 1,
          T("Rules are config events folded by fold_config.", "Las reglas son eventos de configuración que procesa fold_config.")),
        Q(T("A new hire's Plex position is “Technician II, Warehouse”. Are they on the tablet?", "El puesto en Plex de alguien nuevo es “Technician II, Warehouse”. ¿Aparece en la tablet?"),
          [T("Yes, automatically", "Sí, automáticamente"), T("Only if added as Other", "Solo si se agrega como Other"), T("No", "No"), T("Only on test", "Solo en prueba")], 0,
          T("picker_positions matches Technician/Lead … Warehouse.", "picker_positions coincide con Technician/Lead … Warehouse.")),
        Q(T("What does Preview send to Plex?", "¿Qué envía a Plex la vista previa?"),
          [T("Everything", "Todo"), T("Nothing", "Nada"), T("The first 10", "Los primeros 10"), T("A test write", "Una escritura de prueba")], 1,
          T("Preview only plans; Apply plans again live before sending.", "La vista previa solo planea; Aplicar vuelve a planear en vivo antes de enviar.")),
    ],
    "tasks": [
        {"id": "A9-1", "text": T("On the test app's Admin, add chris.bible@voxnutrition.com as a blend scheduler.",
                                 "En el Admin de la app de prueba, agrega chris.bible@voxnutrition.com como quien programa mezclas.")},
        {"id": "A9-2", "text": T("Preview a schedule for one blend (do not Apply); read every row.", "Haz la vista previa de una mezcla (no apliques); lee cada fila.")},
        {"id": "A9-3", "text": T("Change one rule on the test app's Admin, then Back to default.", "Cambia una regla en el Admin de la app de prueba, luego Back to default.")},
    ],
    "teachback": T("Explain why the app reads every workcenter change back instead of trusting Plex's answer.",
                   "Explica por qué la app vuelve a leer cada cambio de centro en lugar de confiar en la respuesta de Plex."),
})
