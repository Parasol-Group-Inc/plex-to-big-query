"""Record the picking-course videos on a local copy of the app (Plex TEST, file event store, Plex writes off).

    ~/.venvs/picking/bin/python record.py [scene ...]

Each scene drives the real app with Playwright, records a 1280x800 video and logs timed captions (EN/ES). Numbers in
captions are read from the screen while recording. Output: raw/<stem>/*.webm and cues/<stem>.json.
"""
import json, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8090"
HERE = Path(__file__).parent
RAW, CUES = HERE / "raw", HERE / "cues"
CREATOR = {"X-Goog-Authenticated-User-Email": "accounts.google.com:creator@parasolgroupinc.com"}
GARY = ("5f0eb6a0-c6eb-4f4e-8f2a-2f4e484ea277", "Gary Hernandez")
CARLOS = ("0a9432e7-a76e-4a48-ae23-40cb493034e7", "Carlos Leon")
W, H = 1280, 800

MARK_JS = """([x,y]) => { const d=document.createElement('div');
 d.style.cssText=`position:fixed;left:${x-18}px;top:${y-18}px;width:36px;height:36px;border-radius:50%;
 border:4px solid #ff4a1c;background:rgba(255,74,28,.18);z-index:99999;pointer-events:none;transition:opacity .5s`;
 document.body.appendChild(d); setTimeout(()=>{d.style.opacity='0'},700); setTimeout(()=>d.remove(),1300); }"""


TOGGLE_JS = """([v, on]) => { const c = document.querySelector(`input[name=serial][value="${v}"]`);
 if (c && c.checked !== on) { c.checked = on; c.dispatchEvent(new Event('change', {bubbles: true})); } }"""


def toggle(pg, v, on):
    pg.evaluate(TOGGLE_JS, [v, on])


class Rec:
    def __init__(self, browser, stem, headers=CREATOR, video=True):
        self.stem = stem
        opts = {"viewport": {"width": W, "height": H}, "extra_http_headers": headers}
        if video:
            d = RAW / stem
            d.mkdir(parents=True, exist_ok=True)
            for f in d.glob("*.webm"):
                f.unlink()
            opts.update(record_video_dir=str(d), record_video_size={"width": W, "height": H})
        self.ctx = browser.new_context(**opts)
        self.page = self.ctx.new_page()
        self.t0 = time.time()
        self.cues = []
        self.cuts = []
        self.page.set_default_timeout(30000)
        self.page.set_default_navigation_timeout(240000)

    def _now(self):
        return int((time.time() - self.t0) * 1000)

    def _wait(self, fn):
        a = self._now()
        fn()
        b = self._now()
        if b - a > 2500:
            self.cuts.append([a + 700, b - 400])

    def say(self, en, es, secs=None):
        self.cues.append({"t": int((time.time() - self.t0) * 1000), "en": en, "es": es})
        time.sleep(secs if secs is not None else max(3.2, min(9.0, len(en) / 15)))

    def go(self, path, wait=1.2):
        def f():
            self.page.goto(BASE + path, wait_until="domcontentloaded")
            self.page.wait_for_load_state("networkidle")
        self._wait(f)
        time.sleep(wait)

    def mark(self, loc):
        try:
            if not loc.count():
                return
            loc.scroll_into_view_if_needed(timeout=3000)
            b = loc.bounding_box(timeout=3000)
            if b:
                self.page.evaluate(MARK_JS, [b["x"] + b["width"] / 2, b["y"] + b["height"] / 2])
                time.sleep(0.5)
        except Exception:
            pass

    def click(self, loc, wait=1.0, nav=False):
        self.mark(loc)
        if nav:
            def f():
                with self.page.expect_navigation(wait_until="domcontentloaded"):
                    loc.click(no_wait_after=True)
                self.page.wait_for_load_state("networkidle")
            self._wait(f)
        else:
            loc.click()
        time.sleep(wait)

    def type(self, loc, text, wait=0.4):
        self.mark(loc)
        loc.click()
        loc.fill("")
        loc.type(text, delay=90)
        time.sleep(wait)

    def scroll(self, y, wait=1.0):
        self.page.evaluate(f"window.scrollTo({{top:{y},behavior:'smooth'}})")
        time.sleep(wait)

    def text(self, sel, default=""):
        try:
            return self.page.locator(sel).first.inner_text(timeout=4000).strip()
        except Exception:
            return default

    def close(self):
        time.sleep(1.0)
        self.ctx.close()
        CUES.mkdir(exist_ok=True)
        (CUES / f"{self.stem}.json").write_text(json.dumps(
            {"stem": self.stem, "duration_ms": int((time.time() - self.t0) * 1000), "cues": self.cues,
             "cuts": self.cuts}, indent=1,
            ensure_ascii=False))


# ── helpers that make data without a video ──────────────────────────────────
def make_pick(browser, job=None, set_no=None, picker=None, priority="Normal", short="off", note=None, grouped=False):
    r = Rec(browser, "_seed", video=False)
    q = f"/new?job={job}" if job else f"/new?set={set_no}" + ("&grouped=1" if grouped else "")
    r.go(q, wait=0.2)
    pg = r.page
    for b in pg.locator(f"[data-{'partial' if short == 'partial' else 'leaveoff'}]").all():
        b.click()
    if not pg.locator("#pdest").input_value():
        opts = pg.locator("#pdest option").all()
        vals = [o.get_attribute("value") or o.inner_text() for o in opts]
        vals = [v for v in vals if v and v != "Choose where it goes"]
        if vals:
            pg.select_option("#pdest", vals[0])
    if picker:
        pg.select_option("#ppick", picker[0])
    pg.locator(f"input[name=priority][value={priority}]").check()
    if note:
        pg.fill("input[name=note]", note)
    with pg.expect_navigation():
        pg.click("#create")
    pid = re.search(r"new=([0-9a-f]+)", pg.url)
    r.ctx.close()
    return pid.group(1) if pid else None


# ── scenes ──────────────────────────────────────────────────────────────────
def s_create(b):
    r = Rec(b, "pk-02-create")
    pg = r.page
    r.go("/")
    r.say("A pick creator starts on the pick board and taps “+ New pick”.",
          "Quien crea picks empieza en el tablero de picks y toca “+ New pick”.")
    r.click(pg.locator("a", has_text="New pick").first, nav=True)
    r.say("A pick is made from a Plex job number. Here: job 3240, a 60 oz canister job.",
          "Un pick se hace a partir de un número de trabajo (job) de Plex. Aquí: el job 3240, un trabajo de canister de 60 oz.")
    r.type(pg.locator("input[name=job]"), "3240")
    r.click(pg.locator("button", has_text="Look up in Plex"), nav=True, wait=1.5)
    r.say("The app read the job, its bill of materials and the live stock from Plex (the slow first lookup is cut from this video).",
          "La app leyó el job, su lista de materiales (BOM) y el inventario en vivo de Plex (la primera lectura, lenta, se cortó de este video).")
    r.scroll(380)
    n = pg.locator("tr[data-line]").count()
    r.say(f"One row per material: {n} here. Need = job quantity × BOM. “Eligible on hand” counts only containers that pass the pick rules.",
          f"Una fila por material: {n} aquí. Necesidad = cantidad del job × BOM. “Eligible on hand” cuenta solo los contenedores que pasan las reglas de picking.")
    d0 = r.text("tr[data-line='0'] [data-describe]")
    r.say(f"“Suggested pick” is the app's plan for the first material: {d0}.",
          f"“Suggested pick” es el plan de la app para el primer material: {d0}.")
    det = pg.locator("tr[data-line] details summary").first
    if det.count():
        r.click(det, wait=0.8)
        r.say("“+ N not eligible” opens the reasons each hidden container was left out: a hold, a line, a quarantine location, another pick…",
              "“+ N not eligible” abre las razones por las que cada contenedor oculto se dejó fuera: retención, una línea, una ubicación de cuarentena, otro pick…")
    r.scroll(900)
    r.say("Two materials are short: not enough eligible stock. Create pick stays off until each short line gets a decision.",
          "Dos materiales están cortos: no hay suficiente inventario elegible. “Create pick” queda deshabilitado hasta que cada línea corta tenga una decisión.")
    bp = pg.locator("[data-partial]").first
    r.click(bp)
    r.say("“Pick partial” keeps the line as approved short, in the creator's name: the picker takes what there is.",
          "“Pick partial” mantiene la línea como corta aprobada, a nombre de quien crea el pick: el picker toma lo que hay.")
    bl = pg.locator("[data-leaveoff]").nth(1)
    r.click(bl)
    r.say("“Leave off this pick” drops the line. Every short line needs one of the two (Jennilyn's decision 5, 12-03).",
          "“Leave off this pick” quita la línea. Cada línea corta necesita una de las dos (decisión 5 de Jennilyn, 12-03).")
    r.scroll(0)
    if not pg.locator("#pdest").input_value():
        pg.select_option("#parea", "Bottling")
        r.mark(pg.locator("#pdest"))
        pg.select_option("#pdest", "Bottling 3")
    r.say(f"Destination is the line the material goes to: {pg.locator('#pdest').input_value()}. The name follows it: part / destination / job.",
          f"El destino es la línea a la que va el material: {pg.locator('#pdest').input_value()}. El nombre lo sigue: parte / destino / job.")
    r.mark(pg.locator("#ppick"))
    pg.select_option("#ppick", GARY[0])
    r.say(f"Assign it to a picker ({GARY[1]}), or leave it unassigned so anyone in the area can take it.",
          f"Se asigna a un picker ({GARY[1]}), o se deja sin asignar para que cualquiera del área lo tome.")
    r.click(pg.locator("input[name=priority][value=High]"))
    r.say("Priority and needed-by order the board. A note goes to the picker's screen.",
          "La prioridad y la hora requerida ordenan el tablero. Una nota llega a la pantalla del picker.")
    pg.fill("input[name=note]", "Line starts at 2 PM")
    r.click(pg.locator("#create"), nav=True, wait=1.5)
    r.say("Saved. The new pick is highlighted on the board, given to Gary, with its job and progress.",
          "Guardado. El pick nuevo aparece resaltado en el tablero, asignado a Gary, con su job y su avance.")
    r.close()


def s_tour(b):
    r = Rec(b, "pk-01-tour")
    pg = r.page
    r.go("/")
    r.say("This is the Vox picking tracker. It makes pick lists; it never moves anything in Plex.",
          "Este es el picking tracker de Vox. Hace listas de picking; nunca mueve nada en Plex.")
    r.mark(pg.locator(".env").first)
    r.say("The badge says which Plex it reads: PLEX TEST here (amber). The production app says PLEX PROD in green.",
          "La etiqueta dice qué Plex lee: PLEX TEST aquí (ámbar). La app de producción dice PLEX PROD en verde.")
    stats = [t.strip().replace("\n", " ") for t in pg.locator(".stat").all_inner_texts()]
    r.mark(pg.locator(".stats"))
    r.say("Four counters on top: " + "; ".join(stats) + ". Each one filters the list.",
          "Cuatro contadores arriba: " + "; ".join(stats) + ". Cada uno filtra la lista.")
    r.mark(pg.locator(".chip").first)
    r.say("Pickers with their open picks: a picker with none shows in amber, so a supervisor sees who is free.",
          "Los pickers con sus picks abiertos: quien no tiene ninguno sale en ámbar, así un supervisor ve quién está libre.")
    r.scroll(260)
    r.say("Each row: needed by, pick name with job and material, area, destination line, picker, priority, progress and status.",
          "Cada fila: hora requerida, nombre del pick con job y material, área, línea destino, picker, prioridad, avance y estado.")
    r.click(pg.locator("a.chip[data-area=Blending]"), nav=True)
    r.say("Area chips filter the board, and the device remembers the last one chosen.",
          "Los chips de área filtran el tablero, y el dispositivo recuerda el último elegido.")
    r.click(pg.locator("a.chip[data-area=all]"), nav=True)
    nav = [t.strip() for t in pg.locator("header nav a, header a").all_inner_texts() if t.strip()][:9]
    r.say("The menu: " + ", ".join(nav) + ". Blend schedule shows only for blend schedulers.",
          "El menú: " + ", ".join(nav) + ". “Blend schedule” solo aparece para quienes programan mezclas.")
    r.say("The board refreshes itself every 60 seconds and right after any change, so a wall screen stays current.",
          "El tablero se actualiza solo cada 60 segundos y justo después de cualquier cambio, así una pantalla de pared se mantiene al día.")
    r.close()


def s_tablet(b, pid):
    r = Rec(b, "pk-04-tablet", headers={})
    pg = r.page
    r.go("/tablet")
    r.say("The shared tablet opens on “Who's picking?”: one tile per picker with their open picks.",
          "La tablet compartida abre en “Who's picking?”: un mosaico por picker con sus picks abiertos.")
    r.mark(pg.locator("aside"))
    r.say("On the right, unassigned picks: anyone can take one by choosing their name.",
          "A la derecha, los picks sin asignar: cualquiera puede tomar uno eligiendo su nombre.")
    r.click(pg.locator("a.card", has_text=GARY[1]), nav=True, wait=1.5)
    r.say("Gary taps his name. His picks are on the left; the open one is shown.",
          "Gary toca su nombre. Sus picks están a la izquierda; se muestra el abierto.")
    r.click(pg.locator("a.mine", has_text="3121").first, nav=True, wait=1.5)
    dest = r.text("section.grow .muted strong")
    r.say(f"Top line: move everything to {dest} in Plex, on the handheld. The app only records; Plex does the move.",
          f"Primera línea: mover todo a {dest} en Plex, con la handheld. La app solo registra; Plex hace el movimiento.")
    r.mark(pg.locator(".tab").first)
    r.say("One tab per material. The first tab: what to pick up, the lot rule, and the running total.",
          "Una pestaña por material. La primera: qué recoger, la regla de lote y el total acumulado.")
    need = r.text("section.card.pad div[style*='font-size:22px']")
    tot = r.text("#tot")
    r.say(f"{need}. The plan is already ticked: {tot}.",
          f"{need}. El plan ya viene marcado: {tot}.")
    r.scroll(300)
    r.say("Recommended rows: oldest first, partials first. Each shows pallet or container, location, lot, best-by and quantity.",
          "Filas recomendadas: lo más viejo primero, parciales primero. Cada una muestra tarima o contenedor, ubicación, lote, fecha de caducidad y cantidad.")
    ex = pg.locator("[data-expand]").first
    if ex.count():
        r.click(ex)
        r.say("A pallet opens to its containers. Taking only some cartons says “take 1 of 4 ctn”: no need to split anything.",
              "Una tarima se abre en sus contenedores. Tomar solo algunas cajas dice “take 1 of 4 ctn”: no hace falta dividir nada.")
    r.click(pg.locator("#morebtn"))
    r.say("“Show other options” lists more eligible containers in the same order, if the planned ones are not there.",
          "“Show other options” lista más contenedores elegibles en el mismo orden, si los planeados no están.")
    r.click(pg.locator("#morebtn"))
    r.scroll(0)
    r.say("Every tick is saved at once (“Saved”), so the board sees the progress.",
          "Cada marca se guarda al instante (“Saved”), así el tablero ve el avance.")
    r.close()


def s_done(b, pid):
    r = Rec(b, "pk-05-done", headers={})
    pg = r.page
    r.go(f"/tablet/{GARY[0]}?pick={pid}", wait=1.5)
    r.say("The picker moved the containers in Plex on the handheld. Now: “Moved in Plex · mark done”.",
          "El picker movió los contenedores en Plex con la handheld. Ahora: “Moved in Plex · mark done”.")
    for k in range(3):
        btn = pg.locator("#donebtn")
        if not btn.count():
            break
        for v in [x.get_attribute("value") for x in pg.locator("input[name=serial]:not(:checked)").all()]:
            if btn.is_enabled():   # put the plan back if a scene unticked it
                break
            toggle(pg, v, True)
            time.sleep(0.6)
        sub = r.text("#totsub")
        r.say(f"Covered: {sub}. The button is green only when the ticked total covers the need.",
              f"Cubierto: {sub}. El botón está verde solo cuando el total marcado cubre la necesidad.", 4)
        r.click(btn, nav=True, wait=1.5)
        msg = r.text(".flash.ok")
        r.say(f"Recorded: {msg} The next material opens by itself.",
              f"Registrado: {msg} El siguiente material se abre solo.", 5)
    r.say("When the last material is done the pick is Done, and it moves to “Done today”.",
          "Cuando el último material está listo, el pick queda “Done” y pasa a “Done today”.")
    r.go("/?status=today")
    r.say("On the board: Done today, with every material counted.",
          "En el tablero: “Done today”, con cada material contado.")
    r.close()


def s_dropoff(b, pid):
    r = Rec(b, "pk-06-dropoff", headers={})
    pg = r.page
    r.go(f"/tablet/{CARLOS[0]}?pick={pid}", wait=1.5)
    r.say("Change request 3 (12-10): pickers often move containers to the line before pressing anything.",
          "Solicitud de cambio 3 (12-10): los pickers muchas veces mueven los contenedores a la línea antes de presionar nada.")
    r.say("The app remembers each selected container as it was when planned or ticked (quantity, lot, pallet), so a moved container stays on the pick.",
          "La app recuerda cada contenedor seleccionado como estaba al planearse o marcarse (cantidad, lote, tarima), así un contenedor movido se queda en el pick.")
    r.scroll(260)
    db = pg.locator("[data-drop]").first
    if db.count():
        r.mark(db)
        r.say("Each selected pallet or container has “Drop off”: the picker's “this is at the line”.",
              "Cada tarima o contenedor seleccionado tiene “Drop off”: el “esto ya está en la línea” del picker.")
        r.click(db, wait=2.5)
        r.page.wait_for_load_state("networkidle")
        r.say("It shows ✓ Dropped off, and the counter reads how many of the selected are delivered.",
              "Muestra ✓ Dropped off, y el contador dice cuántos de los seleccionados están entregados.")
    da = pg.locator("#dropall")
    if da.count() and da.is_enabled():
        r.click(da, wait=3)
        r.page.wait_for_load_state("networkidle")
        msg = r.text(".flash.ok")
        r.say("“Drop off all selected”: when everything selected is dropped off and covers the need, the material closes by itself. " + msg,
              "“Drop off all selected”: cuando todo lo seleccionado está entregado y cubre la necesidad, el material se cierra solo. " + msg)
    r.say("If Plex already shows a container at the destination it reads Delivered. Somewhere else, gone or with a new quantity: a warning that never blocks Done.",
          "Si Plex ya muestra un contenedor en el destino, dice Delivered. En otro lugar, desaparecido o con otra cantidad: una advertencia que nunca bloquea Done.")
    r.close()


def s_problem(b, pid):
    r = Rec(b, "pk-07-problem", headers={})
    pg = r.page
    r.go(f"/tablet/{CARLOS[0]}?pick={pid}", wait=1.5)
    r.say("Something is wrong at the rack: the container is not where Plex says.",
          "Algo está mal en el rack: el contenedor no está donde dice Plex.")
    r.click(pg.locator("#probbtn"))
    r.say("“Report a problem”: a reason and a few words.",
          "“Report a problem”: una razón y unas palabras.")
    pg.locator("dialog input[type=radio]").first.check()
    r.type(pg.locator("dialog input[name=text]"), "S0xxxxx not at 108-14B-01")
    r.click(pg.locator("dialog button", has_text="Report it"), nav=True, wait=1.5)
    r.say("Saved. The picker's own line shows it too.",
          "Guardado. La línea del propio picker también lo muestra.")
    pc = Rec(b, "_x", video=False)
    pc.ctx.close()
    r.page.set_extra_http_headers(CREATOR)
    r.go("/")
    r.mark(pg.locator("text=Problem:").first)
    r.say("On the board the pick carries the problem in red, so the creator can decide: another container, short, or cancel.",
          "En el tablero el pick muestra el problema en rojo, así quien lo creó decide: otro contenedor, corto o cancelar.")
    r.close()


def s_pickpage(b, pid):
    r = Rec(b, "pk-08-pickpage")
    pg = r.page
    r.go(f"/picks/{pid}", wait=1.5)
    r.say("A pick's own page, for creators: who made it, when, the destination and every material.",
          "La página de un pick, para quien crea: quién lo hizo, cuándo, el destino y cada material.")
    r.mark(pg.locator("#assign"))
    r.say("Reassign to another picker, or unassign. Edit the name, priority, area, destination, needed-by and note.",
          "Reasignar a otro picker, o desasignar. Editar nombre, prioridad, área, destino, hora requerida y nota.")
    r.scroll(420)
    lo = pg.locator("button", has_text="Leave off").first
    if lo.count():
        r.mark(lo)
        r.say("Leave a material off (tap twice: “Tap again to leave it off”). Its containers are free for other picks at once.",
              "Quitar un material (tocar dos veces: “Tap again to leave it off”). Sus contenedores quedan libres para otros picks al instante.")
    wb = pg.locator("#wherebtn")
    if wb.count():
        r.click(wb, wait=4)
        r.say("“Where are they now in Plex?” reads each container's live location.",
              "“Where are they now in Plex?” lee la ubicación en vivo de cada contenedor.")
    r.scroll(2000)
    h = pg.locator("summary", has_text="History").first
    if h.count():
        r.click(h)
        r.say("History: every change, who made it and when. Nothing is ever deleted.",
              "Historial: cada cambio, quién lo hizo y cuándo. Nunca se borra nada.")
    cp = pg.locator("summary", has_text="Cancel pick").first
    if cp.count():
        r.click(cp)
        pg.fill("input[name=reason]", "Demo: line changed")
        r.say("Cancel needs a confirm and takes an optional reason; it frees the containers.",
              "Cancelar pide confirmación y acepta una razón opcional; libera los contenedores.")
        r.click(pg.locator("button.danger", has_text="Yes, cancel it"), nav=True, wait=1.5)
        r.say("Cancelled. Nothing on it can be ticked any more, and the tablet no longer shows it.",
              "Cancelado. Ya no se puede marcar nada en él, y la tablet ya no lo muestra.")
        uc = pg.locator("button", has_text="Undo cancel")
        if uc.count():
            r.click(uc, nav=True, wait=1.5)
            r.say("“Undo cancel” brings it back, only if no other open pick took its containers in between.",
                  "“Undo cancel” lo regresa, solo si ningún otro pick abierto tomó sus contenedores mientras tanto.")
    r.close()


def s_recent(b):
    r = Rec(b, "pk-09-recent", headers={})
    pg = r.page
    r.go("/recent", wait=1.5)
    r.say("Recently picked: what went to which line for which job, for the last 5 business days.",
          "Recently picked: qué fue a qué línea para qué job, en los últimos 5 días hábiles.")
    r.say("The job cannot be written on a container in Plex, so this is how the floor tells what material at a line is for.",
          "El job no se puede escribir en un contenedor en Plex, así que así sabe la planta para qué es el material que está en una línea.")
    r.type(pg.locator("input[name=q]"), "3121")
    pg.keyboard.press("Enter")
    pg.wait_for_load_state("networkidle")
    time.sleep(1.2)
    r.say("Search by job, lot, pallet (LP), serial, material or line.",
          "Buscar por job, lote, tarima (LP), serie, material o línea.")
    s = pg.locator("summary", has_text="every serial").first
    if s.count():
        r.click(s)
        r.say("Each row lists every serial, the lot, the pallet, who picked it and when.",
              "Cada fila lista cada serie, el lote, la tarima, quién lo recogió y cuándo.")
    r.close()


def s_jobset(b):
    r = Rec(b, "pk-10-jobset")
    pg = r.page
    r.go("/new")
    r.say("Blending picks are made by job set: one blend job plus one weighing job per raw material.",
          "Los picks de mezcla se hacen por job set: un job de mezcla más un job de pesado por cada materia prima.")
    r.type(pg.locator("input[name=set]"), "1060")
    r.click(pg.locator("button", has_text="Look up in Plex"), nav=True, wait=1.5)
    head = r.text("form strong")
    r.say(f"{head}. Every open job of the set is read live from Plex; closed jobs are left out and counted.",
          f"{head}. Cada job abierto del set se lee en vivo de Plex; los cerrados se dejan fuera y se cuentan.")
    note = r.text("form .small[style*='margin-top:4px']")
    r.mark(pg.locator("form .small[style*='margin-top:4px']").first)
    r.say("Change request 1: one line per material. The blend job's own lines are left out, because its weighing jobs make exactly those.",
          "Solicitud de cambio 1: una línea por material. Las líneas del propio job de mezcla se dejan fuera, porque sus jobs de pesado hacen exactamente esas.")
    r.scroll(400)
    r.say("Each line says which jobs it covers. Before 12-11 a blend set asked for every weighed material twice.",
          "Cada línea dice qué jobs cubre. Antes del 12-11 un set de mezcla pedía cada material pesado dos veces.")
    r.scroll(0)
    r.mark(pg.locator("#pdest"))
    r.say("Blending destinations include Pre-Weigh Staging and the 9 PW locations (change request 2). PW stock is never a source.",
          "Los destinos de mezcla incluyen Pre-Weigh Staging y las 9 ubicaciones PW (solicitud de cambio 2). El inventario en PW nunca es origen.")
    r.close()


def s_blend(b):
    r = Rec(b, "pk-11-blend")
    pg = r.page
    r.go("/new/blend", wait=1.5)
    r.say("Change request 4 (test app): one pick for several blends of the same product. “+ Blend pick”.",
          "Solicitud de cambio 4 (app de prueba): un pick para varias mezclas del mismo producto. “+ Blend pick”.")
    r.type(pg.locator("input[name=q]"), "23049")
    r.click(pg.locator("button", has_text="Find blends"), nav=True, wait=1.5)
    r.say("Find the blend by part number or name. Weighed parts are not listed: they are not blends.",
          "Buscar la mezcla por número de parte o nombre. Las partes pesadas no aparecen: no son mezclas.")
    lk = pg.locator("a", has_text="Choose job sets").first
    if lk.count():
        r.click(lk, nav=True, wait=2)
    r.say("Its open job sets with their jobs and due dates. Ticked to start: not picked yet and due within 14 days.",
          "Sus job sets abiertos con sus jobs y fechas. Marcados al inicio: los que no tienen pick y vencen en 14 días.")
    r.scroll(300)
    r.say("A set is flagged “Differs” when its materials are not the same as most, or a quantity is more than 10% from the middle value. It stays unticked.",
          "Un set se marca “Differs” cuando sus materiales no son los mismos que la mayoría, o una cantidad está a más de 10% del valor medio. Se queda sin marcar.")
    go = pg.locator("#go")
    if go.count() and not go.is_enabled():
        for cb in pg.locator("#bform input[type=checkbox]").all()[:3]:
            cb.check()
            time.sleep(0.5)
        r.say("No set was due within 14 days, so three are ticked here by hand.",
              "Ningún set vencía en 14 días, así que aquí se marcan tres a mano.", 4)
    if go.count() and go.is_enabled():
        r.click(go, nav=True, wait=2)
        r.say("Create pick shows one line per raw material over all the ticked sets.",
              "Create pick muestra una línea por materia prima sobre todos los sets marcados.")
        r.scroll(380)
        r.say("“How to split the work”: put materials in groups 1-4, each group a pick with its own picker. Cancelling one cancels the group.",
              "“How to split the work”: poner los materiales en grupos 1-4, cada grupo un pick con su propio picker. Cancelar uno cancela todo el grupo.")
        r.scroll(900)
        r.say("Each line's breakdown shows the job sets and the quantity each one needs.",
              "El desglose de cada línea muestra los job sets y la cantidad que necesita cada uno.")
    r.close()


def s_schedule(b):
    r = Rec(b, "pk-12-schedule")
    pg = r.page
    r.go("/schedule", wait=2)
    r.say("Change request 5 (test app): the Blend schedule. The only page that changes Plex, and only for blend schedulers.",
          "Solicitud de cambio 5 (app de prueba): Blend schedule. La única página que cambia Plex, y solo para quienes programan mezclas.")
    pg.fill("input[name=q]", "23049")
    r.click(pg.locator("button", has_text="Search"), nav=True, wait=1.5)
    boxes = pg.locator("input[name=set]")
    for i in range(min(2, boxes.count())):
        boxes.nth(i).check()
    r.say("Tick the blends to move.", "Marcar las mezclas a mover.")
    u = pg.locator("button", has_text="Use the ticked blends")
    if u.count():
        r.click(u, nav=True, wait=2)
    r.scroll(300)
    r.say("Only workcenters Plex approves for every selected job are offered. Plex itself would accept any; this check is the app's.",
          "Solo se ofrecen centros de trabajo que Plex aprueba para cada job seleccionado. Plex aceptaría cualquiera; esta revisión es de la app.")
    ws = pg.locator("select[name=weigh_wc] option")
    bs = pg.locator("select[name=blend_wc] option")
    if ws.count() > 1:
        pg.select_option("select[name=weigh_wc]", index=1)
    if bs.count() > 1:
        pg.select_option("select[name=blend_wc]", index=1)
    pv = pg.locator("button", has_text="Preview")
    if pv.count():
        r.click(pv, nav=True, wait=3)
        r.say("Preview lists every job operation that would change, from what to what. Nothing is sent yet.",
              "La vista previa lista cada operación de job que cambiaría, de qué a qué. Todavía no se envía nada.")
        r.scroll(300)
        r.say("Apply re-plans live, sends the changes 10 at a time and reads each one back from Plex. Only a matching read counts as changed.",
              "Aplicar vuelve a planear en vivo, envía los cambios de 10 en 10 y vuelve a leer cada uno en Plex. Solo una lectura que coincide cuenta como cambiado.")
        r.say("In this recording Plex writes are switched off, so Apply is disabled: the same switch keeps it off in production.",
              "En esta grabación las escrituras a Plex están apagadas, así que Apply está deshabilitado: el mismo switch lo mantiene apagado en producción.")
    r.close()


def s_admin(b):
    r = Rec(b, "pk-13-admin")
    pg = r.page
    r.go("/admin", wait=1.5)
    r.say("Admin, for approved creators: who can create picks, who can schedule blends, the pick rules and the picker list. No deploy needed.",
          "Admin, para quienes crean picks: quién puede crear, quién puede programar mezclas, las reglas de picking y la lista de pickers. Sin despliegue.")
    r.say("Every change here is an event with who made it and when, like every pick change.",
          "Cada cambio aquí es un evento con quién lo hizo y cuándo, igual que cada cambio de un pick.")
    r.scroll(500)
    r.say("Rules: container statuses, location types, groups, names, patterns and prefixes never picked from; areas and their destinations.",
          "Reglas: estados de contenedor, tipos de ubicación, grupos, nombres, patrones y prefijos de los que nunca se recoge; áreas y sus destinos.")
    r.scroll(1100)
    r.say("“Back to default” returns a rule to Jennilyn's list. New suggestions use a saved rule at once.",
          "“Back to default” regresa una regla a la lista de Jennilyn. Las sugerencias nuevas usan una regla guardada al instante.")
    r.scroll(2600)
    r.say("Pickers: Plex employees whose position is warehouse technician or lead, plus people added as “Other”. A picker can be hidden from the tablet.",
          "Pickers: empleados de Plex cuyo puesto es técnico o líder de almacén, más personas agregadas como “Other”. Un picker se puede ocultar de la tablet.")
    r.close()


def s_guards(b, pid):
    r = Rec(b, "pk-14-guards", headers={})
    pg = r.page
    r.go(f"/tablet/{CARLOS[0]}?pick={pid}", wait=1.5)
    r.say("Safeguards. A pick given to Gary, opened from Carlos's name:",
          "Protecciones. Un pick asignado a Gary, abierto desde el nombre de Carlos:")
    r.mark(pg.locator(".flash.error").first)
    r.say("“This is Gary's pick now.” Nothing can be ticked or closed here; a creator must reassign it.",
          "“This is Gary's pick now.” Aquí no se puede marcar ni cerrar nada; un creador debe reasignarlo.")
    r.go(f"/tablet/{GARY[0]}?pick={pid}", wait=1.5)
    boxes = pg.locator("input[name=serial]:checked")
    undone = [boxes.nth(i).get_attribute("value") for i in range(boxes.count())]
    for v in undone:
        try:
            toggle(pg, v, False)
            time.sleep(0.5)
        except Exception:
            pass
    time.sleep(1.5)
    r.say("Unticking everything leaves the planned containers in Recommended, unticked, so they can be ticked back.",
          "Desmarcar todo deja los contenedores planeados en Recommended, sin marcar, para poder volver a marcarlos.")
    r.mark(pg.locator("#donebtn"))
    r.say("Mark done stays grey until the ticked total covers the need, or the creator approved the line short.",
          "Mark done queda gris hasta que el total marcado cubre la necesidad, o quien creó el pick aprobó la línea corta.")
    r.say("A double tap is saved once (“Already saved”). A lost connection shows a red bar and resends ticks by itself. Five idle minutes send the tablet back to “Who's picking?”.",
          "Un doble toque se guarda una vez (“Already saved”). Si se pierde la conexión aparece una barra roja y las marcas se reenvían solas. Cinco minutos sin uso regresan la tablet a “Who's picking?”.")
    for v in undone:  # put the plan back so the Done scene starts covered
        try:
            toggle(pg, v, True)
            time.sleep(0.5)
        except Exception:
            pass
    time.sleep(1.5)
    r.close()


def main():
    want = sys.argv[1:]
    state = HERE / "state.json"
    st = json.loads(state.read_text()) if state.exists() else {}
    with sync_playwright() as p:
        b = p.chromium.launch()

        def run(name, fn, *a):
            if want and name not in want:
                return
            print("scene", name, flush=True)
            try:
                fn(b, *a)
            except Exception as e:  # noqa: BLE001
                print("  FAILED", name, repr(e)[:300], flush=True)

        if not st.get("seeded"):
            st["p3121"] = make_pick(b, job="3121", picker=GARY, priority="Urgent", short="partial")
            st["p6083"] = make_pick(b, job="6083", picker=None, note="Pre-Weigh 2 first")
            st["p6100"] = make_pick(b, job="6100", picker=CARLOS, priority="High")
            st["p6500"] = make_pick(b, job="6500", picker=CARLOS)
            st["p6400"] = make_pick(b, job="6400", picker=None, short="partial")
            st["seeded"] = True
            state.write_text(json.dumps(st))
            print("seeded", st, flush=True)
        run("create", s_create)
        run("tour", s_tour)
        run("tablet", s_tablet, st["p3121"])
        run("guards", s_guards, st["p3121"])
        run("done", s_done, st["p3121"])
        run("dropoff", s_dropoff, st["p6100"])
        run("problem", s_problem, st["p6500"])
        run("pickpage", s_pickpage, st["p6500"])
        run("recent", s_recent)
        run("jobset", s_jobset)
        run("blend", s_blend)
        run("schedule", s_schedule)
        run("admin", s_admin)
        b.close()


if __name__ == "__main__":
    main()
