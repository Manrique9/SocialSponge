"""Dashboard: greeting + notifications bell, search, category chips, this week, recommended for you."""

# Importamos asyncio para poder realizar varias operaciones asincronas
import asyncio

# Estas librerias nos permiten trabajar con fechas y periodos de tiempo
from datetime import datetime, timedelta

# Flet se utiliza para construir la interfaz grafica de la aplicacion
import flet as ft
from components.ui import display

# Importamos los componentes necesarios para manejar errores del servidor
from api import ApiError

# Componente utilizado para mostrar ventanas emergentes
from components.dialogs import sheet

# Importamos los diferentes componentes visuales que utilizamos en el dashboard
# Estos componentes se pueden reutilizar en otras pantallas de la aplicacion
from components.ui import (W, avatar, caption, chip, chip_scroller, divider, empty_state, event_card, event_tile, gap,
                           h2, link_button, loading, pad_x, search_pill, section_header, text)

# Importamos la clase base de nuestras pantallas
from screens.base import Screen

# Importamos los colores, estilos y espacios definidos para la aplicacion
from theme import SCREEN_PAD, T

# Funciones que nos ayudan a trabajar con fechas y mostrar tiempos relativos
from util import relative_time, to_utc_iso


# Esta clase representa la pantalla principal de SocialSponge
# Aqui el usuario puede encontrar eventos, categorias y recomendaciones
class DashboardScreen(Screen):

    # Ruta que identifica la pantalla principal
    route = "/home"

    # Identifica la pestana correspondiente en la barra de navegacion
    tab = "/home"

    # Actualizamos la informacion cuando el usuario regresa al dashboard
    reload_on_return = True

    # Constructor de la pantalla principal
    def __init__(self, app, **params):

        # Inicializamos las propiedades de la clase padre
        super().__init__(app, **params)

        # Guarda el ID de la categoria seleccionada por el usuario
        # None significa que se muestran todas las categorias
        self.category_id: int | None = None

        # Lista que almacena las categorias obtenidas del servidor
        self.categories: list[dict] = []

        # Lista de los eventos que se mostraran durante la semana
        self.week: list[dict] = []

        # Titulo inicial de la seccion de eventos
        self.week_title = "This Week"

        # Lista de eventos recomendados para el usuario
        self.recs: list[dict] = []

        # Cantidad de notificaciones que el usuario no ha leido
        self.unread = 0

        # Contenedor vertical donde se mostraran los eventos de la semana
        self.week_box = ft.Column(spacing=10)

    # Esta funcion obtiene la informacion necesaria para mostrar el dashboard
    async def load(self) -> None:

        # Realizamos tres solicitudes al servidor al mismo tiempo
        # Obtenemos las categorias, recomendaciones y notificaciones
        # asyncio.gather evita tener que esperar cada solicitud por separado
        self.categories, self.recs, notes = await asyncio.gather(
            self.app.api.get("/categories"), self.app.api.get("/events/recommended", limit=10),
            self.app.api.get("/notifications", limit=1))

        # Guardamos la cantidad de notificaciones pendientes
        self.unread = notes["unread_count"]

        # Obtenemos los eventos correspondientes a la semana
        await self._load_week()

        # Construimos la interfaz con la informacion obtenida
        self._render()

    # Funcion encargada de obtener los eventos de los proximos siete dias
    async def _load_week(self) -> None:

        # Obtenemos la fecha y hora actual con la zona horaria del dispositivo
        now = datetime.now().astimezone()

        # Si el usuario selecciono una categoria, utilizamos su ID como filtro
        # De lo contrario, no aplicamos ningun filtro de categoria
        cat = [self.category_id] if self.category_id else None

        # Solicitamos al servidor los eventos de los proximos siete dias
        # Convertimos las fechas al formato UTC para enviarlas al backend
        # Limitamos la cantidad de resultados a 20 eventos
        self.week = await self.app.api.get("/events", date_from=to_utc_iso(now), date_to=to_utc_iso(now + timedelta(days=7)),
                                           category_id=cat, limit=20)

        # Establecemos el titulo de la seccion
        self.week_title = "This Week"

        # Si no encontramos eventos durante la semana, buscamos otros eventos
        # Esto evita dejar vacia la pantalla principal cuando hay otros eventos disponibles
        if not self.week:  # quiet week: fall back to whatever is coming up

            # Obtenemos hasta cinco eventos utilizando la categoria seleccionada
            self.week = await self.app.api.get("/events", category_id=cat, limit=5)

            # Cambiamos el titulo para indicar que son eventos proximos
            self.week_title = "Upcoming"

    # ----- rendering

    # En esta seccion construimos los elementos visuales del dashboard

    # Funcion que crea el boton de notificaciones
    def _bell(self) -> ft.Control:

        # Creamos el icono de la campana utilizando los colores del tema
        # Cuando el usuario presiona el boton, abrimos sus notificaciones
        icon = ft.IconButton(icon=ft.Icons.NOTIFICATIONS_NONE, icon_color=T.p.text, icon_size=24,
                             on_click=lambda _=None: self.run(self.open_notifications))

        # Creamos un pequeno indicador sobre el icono de notificaciones
        # El indicador solamente sera visible cuando existan notificaciones sin leer
        dot = ft.Container(width=9, height=9, border_radius=5, bgcolor=T.p.primary, right=10, top=10,
                           visible=self.unread > 0)

        # Utilizamos Stack para colocar el indicador encima de la campana
        return ft.Stack([icon, dot], width=48, height=48)

    # Funcion principal encargada de construir la interfaz del dashboard
    def _render(self) -> None:

        # Obtenemos el primer nombre del usuario para mostrar un saludo personalizado
        # Si no encontramos un nombre, utilizamos "there" como valor predeterminado
        name = (self.app.user or {}).get("display_name", "there").split(" ")[0]

        # Creamos el encabezado de la pantalla principal
        # Incluye el saludo, la campana de notificaciones y la foto del usuario
        # Al presionar la foto, el usuario sera enviado a su perfil
        self.set_header(ft.Container(
            padding=ft.Padding.only(left=24, right=16, top=8),
            content=ft.Row([display(f"Hey {name}", 18, expand=True), self._bell(),
                            ft.Container(avatar((self.app.user or {}).get("display_name", "?"), 32,
                                               (self.app.user or {}).get("avatar_url")),
                                         on_click=lambda _=None: self.app.go_tab("/profile"))],
                           vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=4)))

        # Creamos la primera opcion de categorias llamada "All"
        # Esta opcion permite mostrar los eventos sin aplicar un filtro
        chips = [chip("All", self.category_id is None, lambda _=None: self._pick_cat(None))]

        # Creamos un boton por cada categoria obtenida del servidor
        # Cada boton permite filtrar los eventos utilizando el ID de su categoria
        # Tambien verificamos cual categoria esta seleccionada actualmente
        chips += [chip(c["name"], self.category_id == c["id"], lambda _=None, c=c: self._pick_cat(c["id"]))
                  for c in self.categories]

        # Construimos la seccion de eventos de la semana
        self._render_week()

        # Creamos la seccion de eventos recomendados para el usuario
        # Si existen recomendaciones, las mostramos en una fila desplazable
        # Al seleccionar un evento, abrimos su pantalla de detalles
        # Si no existen recomendaciones, mostramos un mensaje y un boton
        # que permite al usuario modificar sus intereses
        recs = (ft.Row([event_tile(e, lambda _=None, e=e: self.app.go(f"/event/{e['id']}")) for e in self.recs],
                       scroll=ft.ScrollMode.AUTO, spacing=12) if self.recs else
                empty_state(ft.Icons.FAVORITE_BORDER, "Nothing picked for you yet", "Add a few interests and we'll stop guessing.",
                            link_button("Edit interests", lambda: self.app.go("/settings/interests"))))

        # Agregamos todos los componentes al cuerpo de la pantalla
        # Primero mostramos la barra de busqueda y los filtros de categorias
        # Despues mostramos los eventos de la semana y las recomendaciones
        # Al final agregamos un enlace para explorar todas las categorias
        # Los componentes gap y pad_x nos ayudan a mantener los espacios
        # y margenes de la interfaz de manera consistente
        self.body.controls = [
            gap(8), pad_x(search_pill(on_click=lambda: self.app.go("/search"))), gap(16),
            ft.Container(chip_scroller(chips), padding=ft.Padding.symmetric(horizontal=SCREEN_PAD)), gap(20),
            pad_x(self.week_box), gap(24),
            pad_x(section_header("Recommended for You")), gap(10),
            ft.Container(recs, padding=ft.Padding.symmetric(horizontal=SCREEN_PAD)), gap(8),
            pad_x(ft.Row([link_button("Browse all categories", lambda: self.app.go("/categories"))])), gap(24)]

    # Funcion que construye la seccion de eventos de la semana
    def _render_week(self) -> None:

        # Creamos el encabezado de la seccion con su titulo correspondiente
        # El boton "See all" permite acceder a la pantalla de busqueda
        rows: list[ft.Control] = [section_header(self.week_title, "See all", lambda: self.app.go("/search"))]

        # Verificamos si existen eventos disponibles
        if self.week:

            # Creamos una tarjeta por cada evento encontrado
            # Cada tarjeta permite acceder a los detalles del evento
            rows += [event_card(e, lambda _=None, e=e: self.app.go(f"/event/{e['id']}")) for e in self.week]

        else:

            # Si no existen eventos, mostramos un mensaje informativo
            # Tambien agregamos un boton para que el usuario pueda crear un evento
            rows.append(empty_state(ft.Icons.CALENDAR_MONTH_OUTLINED, "Quiet week", "Nobody's posted anything yet. Be the first.",
                                    link_button("Create an event", lambda: self.app.go("/event/new"))))

        # Agregamos los componentes al contenedor de eventos
        self.week_box.controls = rows

    # Esta funcion se ejecuta cuando el usuario selecciona una categoria
    def _pick_cat(self, cat_id: int | None) -> None:

        # Guardamos el ID de la nueva categoria seleccionada
        self.category_id = cat_id

        # Volvemos a cargar los eventos utilizando la nueva categoria
        self.run(self._reload_week)

    # Funcion asincrona que actualiza los eventos del dashboard
    async def _reload_week(self) -> None:

        # Mostramos un indicador de carga mientras obtenemos los eventos
        self.week_box.controls = [loading(120)]

        # Actualizamos la interfaz para mostrar el indicador
        self.update()

        # Intentamos obtener los eventos utilizando el filtro seleccionado
        try:
            await self._load_week()

        # Si ocurre un error durante la solicitud, mostramos un mensaje al usuario
        except ApiError as e:
            self.app.toast(e.message, error=True)

        # Volvemos a construir la interfaz con la informacion disponible
        self._render()

        # Actualizamos la pantalla para mostrar los cambios
        self.update()

    # ----- notifications

    # En esta seccion manejamos las notificaciones del usuario

    # Funcion que abre la ventana de notificaciones
    async def open_notifications(self) -> None:

        # Creamos un contenedor desplazable para mostrar las notificaciones
        # Inicialmente mostramos un indicador de carga
        body = ft.Column([loading(120)], tight=True, scroll=ft.ScrollMode.AUTO, height=420)

        # Abrimos una ventana con el titulo y el contenido de las notificaciones
        sheet(self.app, ft.Column([text("Notifications", 18, W.W_700), gap(8), body], tight=True))

        # Solicitamos al servidor las notificaciones del usuario
        # Limitamos la cantidad de resultados a 30 notificaciones
        try:
            data = await self.app.api.get("/notifications", limit=30)

        # Si no podemos obtener las notificaciones, mostramos el mensaje de error
        except ApiError as e:
            body.controls = [caption(e.message)]
            self.update()

            # Terminamos la funcion para evitar continuar con datos inexistentes
            return

        # Si existen notificaciones, creamos una fila para cada una
        # De lo contrario, mostramos un mensaje indicando que no hay novedades
        body.controls = ([self._note_row(n) for n in data["items"]] if data["items"]
                         else [empty_state(ft.Icons.NOTIFICATIONS_NONE, "Nothing new", "Anything that happens will show up here.")])

        # Actualizamos el contenido de la ventana
        self.update()

        # Verificamos si existen notificaciones que no han sido leidas
        if data["unread_count"]:

            try:

                # Enviamos una solicitud al servidor para marcarlas como leidas
                await self.app.api.post("/notifications/read-all")

                # Reiniciamos el contador de notificaciones pendientes
                self.unread = 0

                # Actualizamos el dashboard para quitar el indicador de la campana
                self._render()
                self.update()

            # Si ocurre un error al marcar las notificaciones como leidas,
            # permitimos que el usuario continue utilizando la aplicacion
            except ApiError:
                pass

    # Funcion que construye una fila individual de notificacion
    def _note_row(self, n: dict) -> ft.Control:

        # Obtenemos la informacion del usuario que genero la notificacion
        actor = n.get("actor")

        # Dependiendo del tipo de notificacion, agregamos el nombre del usuario
        # al mensaje para identificar quien realizo la accion
        message = f"{actor['display_name']} {n['text']}" if actor and n["kind"] in ("interest", "new_event") else n["text"]

        # Funcion que se ejecuta cuando el usuario presiona una notificacion
        def tap(_=None, n=n):

            # Verificamos si la notificacion esta relacionada con un evento
            if n.get("event_id"):

                # Cerramos la ventana de notificaciones
                self.app.page.pop_dialog()

                # Enviamos al usuario a la pantalla de detalles del evento
                self.app.go(f"/event/{n['event_id']}")

        # Construimos el elemento visual de la notificacion
        # Mostramos la foto del usuario, el mensaje y el tiempo transcurrido
        # Utilizamos texto mas grueso para las notificaciones que no han sido leidas
        # Agregamos un separador para distinguir cada notificacion
        # El contenedor tambien permite abrir el evento relacionado al presionarlo
        return ft.Container(content=ft.Column([ft.Row([
            avatar(actor["display_name"] if actor else "!", 36, actor.get("avatar_url") if actor else None),
            text(message, 13, W.W_600 if not n["read"] else W.W_400, expand=True),
            caption(relative_time(n["created_at"]), 11)], spacing=12), divider()], spacing=8),
            padding=ft.Padding.symmetric(vertical=4), on_click=tap)
