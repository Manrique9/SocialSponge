"""Search, filters (category / date / distance) and the categories grid."""
#importamos asyncio para trabajar con operaciones asincronas
import asyncio
#herramientas para manejar fechas y calcular intervalos de tiempo
from datetime import date, timedelta

#importamos Flet para construir la interfaz grafica
import flet as ft
#funcion que devuelve el icono correspondiente a una categoria
from components.ui import icon_for

#clase que utilizamos para manejar errores de la API
from api import ApiError
#componente que permite seleccionar una fecha
from components.pickers import pick_date
#componentes visuales reutilizables de la aplicacion
from components.ui import (W, apply_errors, caption, card, chip, chip_wrap, empty_state, event_card, gap, h1,
                           icon_btn, labeled, link_button, loading, pad_x, picker_field, primary_button, search_pill,
                           text, top_bar)
#clase base de las pantallas
from screens.base import Screen
#importamos los colores y espacios definidos en el tema
from theme import SCREEN_PAD, T
#funciones para mostrar fechas y convertir horarios locales a UTC
from util import fmt_date, local_day_start_utc

#factor de conversion de millas a kilometros
KM_PER_MILE = 1.609344
#opciones de distancia disponibles para filtrar eventos
#None representa una busqueda sin limite de distancia
DISTANCES = [("Anywhere", None), ("1 mi", 1.0), ("5 mi", 5.0), ("10 mi", 10.0), ("25 mi", 25.0)]


#creamos un diccionario con los valores iniciales de los filtros
def blank_filters() -> dict:
    return {"category_ids": [], "date_from": None, "date_to": None, "radius_mi": None}


#comprobamos si el usuario tiene por lo menos un filtro activo
def filters_active(f: dict) -> bool:
    return bool(f["category_ids"] or f["date_from"] or f["date_to"] or f["radius_mi"])


#pantalla encargada de buscar y mostrar eventos
class SearchScreen(Screen):
    #ruta utilizada para abrir la pantalla de busqueda
    route = "/search"

    #constructor que recibe una busqueda y categorias iniciales opcionales
    def __init__(self, app, query: str = "", category_ids: list[int] | None = None, **params):
        #inicializamos las propiedades de la clase padre
        super().__init__(app, query=query, category_ids=category_ids, **params)
        #creamos los filtros con sus valores predeterminados
        self.filters = blank_filters()
        #copiamos las categorias recibidas para evitar modificar la lista original
        self.filters["category_ids"] = list(category_ids or [])
        #guardamos el texto de la busqueda
        self.q = query
        #lista donde guardamos las busquedas recientes
        self.recent: list[str] = []
        #lista de eventos obtenidos del servidor
        self.results: list[dict] = []
        #contador que permite identificar cambios en el texto de busqueda
        self._version = 0
        #contenedor donde mostramos los resultados
        self.results_box = ft.Column(spacing=10)
        #creamos la barra de busqueda y asignamos las funciones de cambio y envio
        #activamos el enfoque automatico cuando no hay categorias iniciales
        self.input = search_pill("Search events...", on_change=self._on_change, on_submit=self._on_submit,
                                 autofocus=not category_ids, value=query)

    #cargamos la informacion inicial de la pantalla
    async def load(self) -> None:
        #recuperamos las busquedas recientes de las preferencias del usuario
        self.recent = await self.app.pref_get_json("recent_searches", [])
        #construimos el encabezado de la pantalla
        self._render_header()
        #agregamos el contenedor de resultados al cuerpo de la pantalla
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD), content=ft.Column(
            [self.results_box], spacing=0)), gap(24)]
        #realizamos la primera busqueda sin agregarla al historial
        await self.run_search(save=False)

    #funcion que construye la parte superior de la pantalla
    def _render_header(self) -> None:
        #creamos un punto que aparece cuando hay filtros activos
        dot = ft.Container(width=8, height=8, border_radius=4, bgcolor=T.p.primary, right=10, top=10,
                           visible=filters_active(self.filters))
        #colocamos el indicador sobre el boton de filtros
        tune = ft.Stack([icon_btn(ft.Icons.TUNE, self._open_filters), dot], width=48, height=48)
        #agregamos el boton de regreso, la barra de busqueda y los filtros
        self.set_header(ft.Container(padding=ft.Padding.only(left=8, right=24, top=4, bottom=4), content=ft.Row(
            [icon_btn(ft.Icons.ARROW_BACK, self.app.pop), ft.Container(self.input, expand=True), tune], spacing=0)))

    #abrimos la pantalla de filtros con los valores actuales
    def _open_filters(self, _=None) -> None:
        #enviamos tambien la funcion que recibe los filtros seleccionados
        self.app.push(FilterScreen, initial=self.filters, on_apply=self._apply_filters)

    #funcion que recibe los filtros despues de que el usuario los aplica
    def _apply_filters(self, filters: dict) -> None:
        #actualizamos los filtros de la busqueda
        self.filters = filters
        #actualizamos el indicador visual del encabezado
        self._render_header()
        #realizamos una nueva busqueda utilizando los filtros
        self.run(self.run_search)

    # ----- searching
    #funcion que se ejecuta cuando cambia el texto de busqueda
    async def _on_change(self, e) -> None:
        #guardamos el texto escrito por el usuario
        self.q = e.control.value or ""
        #aumentamos la version para identificar esta modificacion
        self._version += 1
        #guardamos la version correspondiente a esta llamada
        v = self._version
        #esperamos 350 milisegundos para evitar consultar por cada tecla
        await asyncio.sleep(0.35)  # debounce typing
        #solo buscamos si el texto no ha cambiado y la pantalla sigue activa
        if v == self._version and self.active:
            await self.run_search(save=False)

    #funcion que se ejecuta cuando el usuario confirma la busqueda
    async def _on_submit(self, e) -> None:
        self.q = e.control.value or ""
        #realizamos la busqueda y permitimos guardarla en el historial
        await self.run_search(save=True)

    #preparamos los parametros que enviaremos a la API
    def _params(self) -> dict:
        f = self.filters
        #eliminamos espacios al inicio y al final del texto
        #limitamos la consulta a 50 eventos
        p: dict = {"q": self.q.strip() or None, "category_id": f["category_ids"] or None, "limit": 50}
        #agregamos la fecha inicial si fue seleccionada
        if f["date_from"]:
            p["date_from"] = local_day_start_utc(f["date_from"])
        #agregamos la fecha final usando el inicio del dia siguiente
        #de esta manera incluimos el dia final en la consulta
        if f["date_to"]:
            p["date_to"] = local_day_start_utc(f["date_to"] + timedelta(days=1))  # inclusive end day
        return p

    #funcion asincrona que realiza la busqueda de eventos
    async def run_search(self, save: bool = False) -> None:
        #obtenemos los parametros generales de la consulta
        params = self._params()
        #obtenemos la distancia seleccionada por el usuario
        radius_mi = self.filters["radius_mi"]
        #solicitamos la ubicacion solamente si hay un filtro de distancia
        if radius_mi:
            loc = await self.app.get_location()
            #si tenemos coordenadas agregamos latitud y longitud a la consulta
            if loc.coords:
                #convertimos las millas a kilometros y ordenamos por distancia
                params.update(lat=loc.coords[0], lng=loc.coords[1], radius_km=radius_mi * KM_PER_MILE, sort="distance")
            else:
                #avisamos que no se puede aplicar la distancia sin ubicacion
                self.app.toast("Turn on location to filter by distance", error=True)
        #mostramos un indicador de carga mientras esperamos los resultados
        self.results_box.controls = [loading(160)]
        self.update()
        #intentamos obtener los eventos desde el servidor
        try:
            self.results = await self.app.api.get("/events", **params)
        #si ocurre un error mostramos el mensaje recibido de la API
        except ApiError as e:
            self.results_box.controls = [caption(e.message)]
            self.update()
            #terminamos la funcion para no mostrar resultados anteriores
            return
        #guardamos la busqueda si fue solicitada y contiene texto
        if save and self.q.strip():
            q = self.q.strip()
            #colocamos la busqueda al principio y evitamos duplicados
            #comparamos el texto sin distinguir mayusculas y minusculas
            self.recent = [q] + [r for r in self.recent if r.lower() != q.lower()]
            #conservamos solamente las seis busquedas mas recientes
            self.recent = self.recent[:6]
            #guardamos el historial en las preferencias de la aplicacion
            await self.app.pref_set_json("recent_searches", self.recent)
        #construimos los componentes que muestran los resultados
        self._render_results()
        self.update()

    #funcion que organiza los resultados dentro de la pantalla
    def _render_results(self) -> None:
        #lista de componentes visuales que vamos a mostrar
        rows: list[ft.Control] = []
        #mostramos las busquedas recientes cuando el campo de texto esta vacio
        if not self.q.strip() and self.recent:
            rows += [caption("Recent searches", 13, W.W_500),
                     #cada opcion permite volver a realizar una busqueda anterior
                     chip_wrap([chip(r, False, lambda _=None, r=r: self._use_recent(r)) for r in self.recent]), gap(8)]
        #obtenemos la cantidad de eventos encontrados
        n = len(self.results)
        #mostramos el numero de resultados si hay texto o filtros
        #de lo contrario mostramos el titulo de proximos eventos
        title = (f"{n} result{'s' if n != 1 else ''}" if (self.q.strip() or filters_active(self.filters))
                 else "Upcoming events")
        rows.append(text(title, 16, W.W_600))
        #comprobamos si encontramos eventos
        if self.results:
            #creamos una tarjeta por evento que abre sus detalles al presionarla
            #mostramos la distancia cuando el filtro correspondiente esta seleccionado
            rows += [event_card(e, lambda _=None, e=e: self.app.go(f"/event/{e['id']}"),
                                show_distance=self.filters["radius_mi"] is not None) for e in self.results]
        else:
            #mostramos un mensaje cuando no hay resultados
            rows.append(empty_state(ft.Icons.SEARCH_OFF, "Nothing matches", "Try fewer filters, or search for something else."))
        #agregamos todos los componentes al contenedor de resultados
        self.results_box.controls = rows

    #funcion que permite reutilizar una busqueda reciente
    def _use_recent(self, q: str) -> None:
        #actualizamos el texto guardado y el campo visible
        self.q = q
        self.input.value = q
        #ejecutamos nuevamente la busqueda y actualizamos el historial
        self.run(self.run_search, True)


#pantalla donde el usuario puede configurar los filtros de eventos
class FilterScreen(Screen):
    #ruta utilizada para acceder a los filtros
    route = "/filters"

    #constructor que recibe los filtros iniciales y una funcion para aplicarlos
    def __init__(self, app, initial: dict | None = None, on_apply=None, **params):
        super().__init__(app, initial=initial, on_apply=on_apply, **params)
        #combinamos los valores predeterminados con los filtros recibidos
        self.f = {**blank_filters(), **(initial or {})}
        #copiamos la lista de categorias para trabajar con una lista independiente
        self.f["category_ids"] = list(self.f["category_ids"])
        #guardamos la funcion que se ejecuta al aplicar los filtros
        self.on_apply = on_apply
        #lista de categorias disponibles
        self.categories: list[dict] = []
        #variable donde guardamos el mensaje de error de validacion
        self.error: str | None = None

    #cargamos las categorias disponibles desde el servidor
    async def load(self) -> None:
        self.categories = await self.app.api.get("/categories")
        self._render()

    #funcion que construye la interfaz de los filtros
    def _render(self) -> None:
        #creamos el encabezado con opciones para cerrar y restablecer
        self.set_header(top_bar("Filter Events", left=icon_btn(ft.Icons.CLOSE, self.app.pop),
                                actions=[link_button("Reset", self._reset, T.p.text_2, 14)]))
        #creamos una opcion por categoria y resaltamos las seleccionadas
        cats = [chip(c["name"], c["id"] in self.f["category_ids"],
                     lambda _=None, c=c: self._toggle_cat(c["id"])) for c in self.categories]
        #creamos las opciones de distancia disponibles
        dist = [chip(label, self.f["radius_mi"] == mi, lambda _=None, mi=mi: self._set_radius(mi))
                for label, mi in DISTANCES]
        #obtenemos las fechas inicial y final seleccionadas
        df, dt = self.f["date_from"], self.f["date_to"]
        #organizamos los filtros en tres secciones: categoria, fecha y distancia
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=8), content=ft.Column([
            text("Category", 16, W.W_600), chip_wrap(cats), gap(12),
            text("Date", 16, W.W_600),
            #creamos los campos que permiten elegir el intervalo de fechas
            ft.Row([ft.Container(labeled("From", picker_field(fmt_date(df) if df else "", "Any date", self._pick_from,
                                                              icon=ft.Icons.CALENDAR_TODAY)), expand=True),
                    ft.Container(labeled("To", picker_field(fmt_date(dt) if dt else "", "Any date", self._pick_to,
                                                            icon=ft.Icons.CALENDAR_TODAY, error=self.error)), expand=True)],
                   spacing=12, vertical_alignment=ft.CrossAxisAlignment.START),
            #indicamos que la distancia se mide desde la ubicacion del usuario
            gap(12), text("Distance", 16, W.W_600), caption("Measured from your current location", 12),
            chip_wrap(dist), gap(24)], spacing=8))]
        #agregamos el boton para aplicar los filtros al pie de la pantalla
        self.set_footer(ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=12),
                                     content=ft.Row([primary_button("Apply filters", self._apply, expand=True)])))

    #funcion que agrega o elimina una categoria seleccionada
    def _toggle_cat(self, cid: int) -> None:
        #obtenemos la lista de identificadores seleccionados
        ids = self.f["category_ids"]
        #si la categoria ya existe la eliminamos, de lo contrario la agregamos
        ids.remove(cid) if cid in ids else ids.append(cid)
        #actualizamos la interfaz para mostrar la nueva seleccion
        self._render()
        self.update()

    #funcion que guarda la distancia elegida por el usuario
    def _set_radius(self, mi) -> None:
        self.f["radius_mi"] = mi
        self._render()
        self.update()

    #abrimos el selector de fecha inicial
    #permitimos seleccionar fechas desde 30 dias antes de hoy
    def _pick_from(self, _=None) -> None:
        pick_date(self.app, self.f["date_from"], self._set_from, first=date.today() - timedelta(days=30))

    #abrimos el selector de fecha final con el mismo limite inicial
    def _pick_to(self, _=None) -> None:
        pick_date(self.app, self.f["date_to"], self._set_to, first=date.today() - timedelta(days=30))

    #guardamos la fecha inicial seleccionada y actualizamos la pantalla
    def _set_from(self, d) -> None:
        self.f["date_from"] = d
        self._render()
        self.update()

    #guardamos la fecha final seleccionada y actualizamos la pantalla
    def _set_to(self, d) -> None:
        self.f["date_to"] = d
        self._render()
        self.update()

    #funcion que restablece todos los filtros
    def _reset(self) -> None:
        #regresamos a los valores predeterminados
        self.f = blank_filters()
        #eliminamos cualquier mensaje de error anterior
        self.error = None
        self._render()
        self.update()

    #funcion que valida y aplica los filtros seleccionados
    def _apply(self) -> None:
        #obtenemos las dos fechas para comprobar el intervalo
        df, dt = self.f["date_from"], self.f["date_to"]
        #verificamos que la fecha final no sea anterior a la inicial
        if df and dt and dt < df:
            #guardamos el mensaje de error si el intervalo no es valido
            self.error = "End date must be after the start"
            self._render()
            self.update()
            #detenemos la funcion para evitar aplicar fechas incorrectas
            return
        #si existe una funcion de respuesta le enviamos los filtros
        if self.on_apply:
            self.on_apply(self.f)
        #cerramos la pantalla de filtros y regresamos a la anterior
        self.app.pop()


#pantalla que muestra todas las categorias de eventos
class CategoriesScreen(Screen):
    """Grid of categories with live event counts; tapping one opens search pre-filtered."""
    #ruta utilizada para abrir la lista de categorias
    route = "/categories"

    #funcion que carga y muestra las categorias disponibles
    async def load(self) -> None:
        #obtenemos las categorias y sus cantidades de eventos desde la API
        cats = await self.app.api.get("/categories")
        #creamos el encabezado con un boton para regresar
        self.set_header(top_bar("Categories", on_back=self.app.pop))
        #creamos una tarjeta por categoria
        #cada tarjeta muestra el icono, nombre y cantidad de eventos
        tiles = [ft.Container(
            content=ft.Column([ft.Row([ft.Icon(icon_for(c["name"]), size=18, color=T.p.primary), text(c["name"], 12, W.W_700, expand=True)], spacing=6),
                               caption(f"{c['event_count']} event{'' if c['event_count'] == 1 else 's'}", 12)],
                              spacing=6, alignment=ft.MainAxisAlignment.CENTER),
            #definimos el color, tamaño y bordes de las tarjetas
            bgcolor=T.p.surface, border_radius=6, padding=16, width=159, height=94, ink=True,
            #al presionar una categoria abrimos la busqueda con ese filtro
            on_click=lambda _=None, c=c: self.app.push(SearchScreen, category_ids=[c["id"]])) for c in cats]
        #organizamos las tarjetas en filas que se ajustan al ancho disponible
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=12),
                                           content=ft.Row(tiles, wrap=True, spacing=12, run_spacing=12))]
