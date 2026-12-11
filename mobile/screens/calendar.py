
"""Event Calendar: month grid with a dot on days that have events, and a list for the selected day."""

#importamos las herramientas necesarias para trabajar con calendarios y fechas
import calendar as pycal
from datetime import date, datetime, timedelta

#importamos Flet para construir la interfaz grafica
import flet as ft

#importamos la clase que nos permite manejar errores de la API
from api import ApiError

#componentes visuales que podemos reutilizar dentro del calendario
from components.ui import (W, caption, empty_state, event_card, gap, icon_btn, loading, pad_x, screen_title, text)

#clase base de la que heredan las pantallas de la aplicacion
from screens.base import Screen

#importamos los colores y el espacio utilizado por el tema de la aplicacion
from theme import SCREEN_PAD, T

#funciones que nos ayudan a trabajar con fechas y horarios de los eventos
from util import MONTH_NAMES, is_happening_now, local_day_start_utc

#lista con las iniciales de los dias de la semana
#el calendario comienza desde el domingo
WEEKDAYS = ["S", "M", "T", "W", "T", "F", "S"]


#esta clase representa la pantalla del calendario de eventos
class CalendarScreen(Screen):
    #ruta utilizada para acceder al calendario
    route = "/calendar"
    tab = "/calendar"

    #volvemos a cargar la informacion cuando el usuario regresa a esta pantalla
    reload_on_return = True

    #constructor de la pantalla del calendario
    def __init__(self, app, **params):
        super().__init__(app, **params)

        #obtenemos la fecha actual del dispositivo
        today = date.today()

        #guardamos el primer dia del mes actual
        self.month = today.replace(day=1)

        #por defecto seleccionamos el dia de hoy
        self.selected = today

        #diccionario donde almacenamos la cantidad de eventos por fecha
        self.counts: dict[str, int] = {}

        #lista donde guardamos los eventos del dia seleccionado
        self.day_events: list[dict] = []

        #contenedor donde se construye el calendario mensual
        self.grid = ft.Column(spacing=4)

        #contenedor donde mostramos los eventos de la fecha seleccionada
        self.day_box = ft.Column(spacing=10)

    #funcion asincrona que carga la informacion inicial del calendario
    async def load(self) -> None:
        #obtenemos primero los eventos del mes
        await self._load_month()

        #despues obtenemos los eventos del dia seleccionado
        await self._load_day()

        #mostramos los componentes visuales de la pantalla
        self._render()

    #funcion que obtiene un resumen de los eventos del mes
    async def _load_month(self) -> None:
        #calculamos la diferencia entre la zona horaria local y UTC en minutos
        offset = int(datetime.now().astimezone().utcoffset().total_seconds() // 60)

        #enviamos el año, mes y zona horaria al servidor
        data = await self.app.api.get("/events/calendar/summary", year=self.month.year, month=self.month.month,
                                      tz_offset_minutes=offset)

        #guardamos la cantidad de eventos correspondientes a cada dia
        self.counts = data["days"]

    #funcion que obtiene los eventos de una fecha especifica
    async def _load_day(self) -> None:
        #obtenemos la fecha que selecciono el usuario
        d = self.selected

        #solicitamos los eventos desde el inicio del dia hasta el inicio del siguiente dia
        #convertimos las fechas locales a UTC para realizar la consulta
        #limitamos la consulta a un maximo de 50 eventos
        events = await self.app.api.get("/events", date_from=local_day_start_utc(d),
                                        date_to=local_day_start_utc(d + timedelta(days=1)), limit=50)

        # "Near you" first when we already know where the user is, others after

        #obtenemos la ultima ubicacion conocida del usuario
        loc = self.app.last_location

        #si tenemos acceso a la ubicacion buscamos los eventos cercanos
        if loc:
            #buscamos eventos dentro de un radio de 10 kilometros
            #utilizamos la latitud y longitud del usuario
            #ordenamos los resultados de acuerdo a la distancia
            near = await self.app.api.get("/events", date_from=local_day_start_utc(d),
                                          date_to=local_day_start_utc(d + timedelta(days=1)), lat=loc[0], lng=loc[1],
                                          radius_km=10, sort="distance", limit=50)

            #creamos un conjunto con los identificadores de los eventos cercanos
            near_ids = {e["id"] for e in near}

            #colocamos primero los eventos cercanos y despues los demas
            #evitamos mostrar eventos duplicados utilizando sus identificadores
            self.day_events = near + [e for e in events if e["id"] not in near_ids]

            #guardamos los identificadores para utilizarlos al mostrar los eventos
            self._near_ids = near_ids
        else:
            #si no conocemos la ubicacion mostramos los eventos de la consulta general
            self.day_events = events
            self._near_ids = set()

    # ----- rendering

    #funcion encargada de construir la interfaz del calendario
    def _render(self) -> None:
        #establecemos el titulo de la pantalla
        self.set_header(screen_title("Calendar"))

        #construimos la cuadricula del calendario
        self._render_grid()

        #mostramos la lista de eventos del dia seleccionado
        self._render_day()

        #agregamos los componentes al cuerpo principal de la pantalla
        #tambien agregamos espacios entre las diferentes secciones
        self.body.controls = [pad_x(ft.Column([self._month_bar(), gap(8), self.grid], spacing=0)), gap(16),
                              pad_x(self.day_box), gap(24)]

    #funcion que construye la barra de navegacion entre meses
    def _month_bar(self) -> ft.Control:
        #la flecha izquierda permite regresar al mes anterior
        #en el centro mostramos el nombre del mes y el año
        #la flecha derecha permite avanzar al siguiente mes
        return ft.Row([icon_btn(ft.Icons.CHEVRON_LEFT, lambda _=None: self._shift(-1)),
                       text(f"{MONTH_NAMES[self.month.month - 1]} {self.month.year}", 16, W.W_700,
                            text_align=ft.TextAlign.CENTER, expand=True),
                       icon_btn(ft.Icons.CHEVRON_RIGHT, lambda _=None: self._shift(1))],
                      vertical_alignment=ft.CrossAxisAlignment.CENTER)

    #funcion que construye las filas y columnas del calendario
    def _render_grid(self) -> None:
        #creamos la primera fila con las iniciales de los dias de la semana
        rows: list[ft.Control] = [ft.Row([ft.Container(caption(w, 12, W.W_600, text_align=ft.TextAlign.CENTER),
                                                       expand=True, alignment=ft.Alignment.CENTER) for w in WEEKDAYS])]

        #obtenemos la fecha actual para poder resaltarla en el calendario
        today = date.today()

        #recorremos cada semana del mes
        #firstweekday=6 indica que la semana comienza el domingo
        for week in pycal.Calendar(firstweekday=6).monthdatescalendar(self.month.year, self.month.month):

            #lista donde guardamos las celdas correspondientes a una semana
            cells = []

            #recorremos cada dia de la semana
            for d in week:

                #comprobamos si el dia pertenece al mes que estamos mostrando
                in_month = d.month == self.month.month

                #comprobamos si es la fecha seleccionada por el usuario
                sel = d == self.selected

                #obtenemos la cantidad de eventos registrados para esa fecha
                n = self.counts.get(d.isoformat(), 0) if in_month else 0

                #creamos el texto que muestra el numero del dia
                #utilizamos diferentes colores dependiendo del estado de la fecha
                #el dia actual y el seleccionado utilizan un texto mas grueso
                label = text(str(d.day), 14, W.W_600 if sel or d == today else W.W_400,
                             T.p.on_primary if sel else (T.p.text if in_month else T.p.muted))

                #creamos un pequeño punto debajo del numero del dia
                #el punto tiene color solamente cuando existen eventos en esa fecha
                dot = ft.Container(width=5, height=5, border_radius=3,
                                   bgcolor=(T.p.on_primary if sel else T.p.primary) if n else None)

                #creamos el contenedor correspondiente a cada dia
                #utilizamos un color de fondo para identificar el dia seleccionado
                #tambien agregamos un borde para identificar el dia actual
                #solo permitimos seleccionar dias que pertenecen al mes actual
                cells.append(ft.Container(
                    content=ft.Column([label, dot], spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                      alignment=ft.MainAxisAlignment.CENTER),
                    expand=True, height=46, border_radius=12, bgcolor=T.p.primary if sel else None,
                    border=ft.Border.all(1, T.p.primary) if d == today and not sel else None,
                    on_click=(lambda _=None, d=d: self._select(d)) if in_month else None))

            #agregamos la semana completa a las filas del calendario
            rows.append(ft.Row(cells, spacing=2))

        #colocamos todas las filas dentro del contenedor del calendario
        self.grid.controls = rows

    #funcion que muestra los eventos correspondientes al dia seleccionado
    def _render_day(self) -> None:
        #obtenemos la fecha seleccionada
        d = self.selected

        #mostramos Today si la fecha seleccionada es el dia actual
        #de lo contrario mostramos el nombre del mes y el numero del dia
        title = "Today" if d == date.today() else f"{MONTH_NAMES[d.month - 1]} {d.day}"

        #creamos una lista de componentes comenzando con el titulo
        rows: list[ft.Control] = [text(title, 16, W.W_600)]

        #comprobamos si existen eventos para la fecha seleccionada
        if not self.day_events:

            #mostramos un mensaje cuando no hay eventos disponibles
            rows.append(empty_state(ft.Icons.EVENT_BUSY_OUTLINED, "Free day", "Nothing on this date. Pick another or post your own."))
        else:
            #separamos los eventos cercanos de los demas eventos
            #utilizamos los identificadores que guardamos anteriormente
            near = [e for e in self.day_events if e["id"] in self._near_ids]
            other = [e for e in self.day_events if e["id"] not in self._near_ids]

            #mostramos primero los eventos cercanos al usuario
            if near:
                #agregamos un titulo para identificar esta seccion
                rows.append(caption("NEAR YOU", 11, W.W_700))

                #creamos una tarjeta para cada evento cercano
                rows += [self._row(e) for e in near]

            #mostramos los eventos restantes
            if other:
                #agregamos otro titulo si tambien existen eventos cercanos
                if near:
                    rows.append(caption("OTHER EVENTS", 11, W.W_700))

                #creamos las tarjetas de los demas eventos
                rows += [self._row(e) for e in other]

        #agregamos todos los componentes al contenedor de eventos del dia
        self.day_box.controls = rows

    #funcion que crea una tarjeta individual para un evento
    def _row(self, e: dict) -> ft.Control:
        #al presionar la tarjeta abrimos la pantalla de detalles del evento
        #mostramos la etiqueta Now si el evento esta ocurriendo en ese momento
        return event_card(e, lambda _=None, e=e: self.app.go(f"/event/{e['id']}"),
                          badge_text="Now" if is_happening_now(e) else None)

    # ----- interaction

    #funcion que permite cambiar entre los diferentes meses del calendario
    def _shift(self, delta: int) -> None:
        #calculamos el nuevo mes utilizando el valor recibido
        #un valor negativo retrocede y uno positivo avanza
        m = self.month.month - 1 + delta

        #calculamos el nuevo mes y año
        #la operacion tambien permite cambiar de año cuando es necesario
        self.month = date(self.month.year + m // 12, m % 12 + 1, 1)

        #si regresamos al mes actual seleccionamos el dia de hoy
        #en cualquier otro mes seleccionamos el primer dia
        self.selected = date.today() if (self.month.year, self.month.month) == (date.today().year, date.today().month) \
            else self.month

        #volvemos a cargar la informacion del calendario
        self.run(self._reload)

    #funcion que se ejecuta cuando el usuario selecciona un dia
    def _select(self, d: date) -> None:
        #guardamos la nueva fecha seleccionada
        self.selected = d

        #actualizamos los eventos correspondientes a esa fecha
        self.run(self._reload_day)

    #funcion asincrona que actualiza la informacion del mes y del dia
    async def _reload(self) -> None:
        try:
            #obtenemos nuevamente el resumen de eventos del mes
            await self._load_month()

            #obtenemos los eventos del dia seleccionado
            await self._load_day()
        except ApiError as e:
            #mostramos un mensaje si ocurre un error durante la consulta
            self.app.toast(e.message, error=True)

        # Update the calendar and month title
        # Actualizar el calendario y el titulo del mes
        self._render()
        self.update()

    #funcion que actualiza los eventos cuando seleccionamos otra fecha
    async def _reload_day(self) -> None:
        #actualizamos el calendario para resaltar el nuevo dia seleccionado
        self._render_grid()

        #mostramos un indicador de carga mientras esperamos la respuesta
        self.day_box.controls = [loading(100)]
        self.update()

        try:
            #solicitamos los eventos de la nueva fecha seleccionada
            await self._load_day()
        except ApiError as e:
            #mostramos un mensaje si ocurre un error con la API
            self.app.toast(e.message, error=True)

        #reemplazamos el indicador de carga con la lista de eventos
        self._render_day()

        #actualizamos la interfaz para mostrar los cambios
        self.update()
