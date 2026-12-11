
"""Near You: interactive map with a placemarker per event, a selected-event card and location permission handling."""

#importamos Flet y los componentes necesarios para utilizar el mapa
import flet as ft
from components.ui import icon_for
import flet_map as ftm

#importamos la configuracion general y el manejo de errores de la API
import config
from api import ApiError

#componentes visuales que podemos reutilizar dentro de la pantalla
from components.ui import (W, badge, banner, caption, icon_btn, link_button, loading, primary_button, screen_title,
                           text)
from screens.base import Screen
from theme import RADIUS_PILL, T
from util import distance_label, is_happening_now, when_short


#configuramos las interacciones que el usuario puede realizar en el mapa
#esto permite mover el mapa, acercar y alejar la vista
F = ftm.InteractionFlag
_FLAGS = (F.DRAG | F.FLING_ANIMATION | F.PINCH_MOVE | F.PINCH_ZOOM | F.DOUBLE_TAP_ZOOM | F.SCROLL_WHEEL_ZOOM)


#clase que representa la pantalla de eventos cercanos
class NearScreen(Screen):
    #ruta utilizada para acceder a esta pantalla
    route = "/near"
    tab = "/near"

    #actualizamos la informacion cuando el usuario regresa a la pantalla
    reload_on_return = True

    #constructor de la pantalla Near You
    def __init__(self, app, **params):
        super().__init__(app, **params)

        #lista donde almacenamos los eventos obtenidos del servidor
        self.events: list[dict] = []

        #utilizamos la ultima ubicacion conocida o la ubicacion predeterminada
        self.center = app.last_location or config.DEFAULT_CENTER

        #coordenadas actuales del usuario
        self.me: tuple[float, float] | None = None

        #estado inicial de los permisos de ubicacion
        self.loc_status = "unknown"

        #guardamos el evento que el usuario selecciona en el mapa
        self.selected: dict | None = None

        #contenedores para la tarjeta del evento, avisos y mapa
        self.card = ft.Container()
        self.banner_box = ft.Container()
        self.map_box = ft.Container(expand=True)

    #funcion asincrona que obtiene la ubicacion y los eventos
    async def load(self) -> None:
        result = await self.app.get_location()

        #guardamos el estado y las coordenadas de la ubicacion
        self.loc_status = result.status
        self.me = result.coords

        #si tenemos una ubicacion valida centramos el mapa en ella
        if self.me:
            self.center = self.me

        #establecemos un limite de 100 eventos por solicitud
        params = {"limit": 100}

        #si conocemos la ubicacion buscamos eventos cercanos
        #tambien ordenamos los resultados por distancia
        if self.me:
            params.update(lat=self.me[0], lng=self.me[1], radius_km=config.NEAR_RADIUS_KM * 2, sort="distance")

        #obtenemos los eventos y descartamos los que no tienen latitud
        self.events = [e for e in await self.app.api.get("/events", **params) if e.get("latitude") is not None]

        #actualizamos el evento seleccionado si todavia existe en la lista
        if self.selected:
            self.selected = next((e for e in self.events if e["id"] == self.selected["id"]), None)

        #mostramos la informacion obtenida en la pantalla
        self._render(result)

    #funcion encargada de construir la interfaz de Near You
    def _render(self, result=None) -> None:
        #boton que permite regresar a la ubicacion actual del usuario
        recenter = icon_btn(ft.Icons.MY_LOCATION, lambda _=None: self.run(self.recenter), tooltip="My location")
        self.set_header(screen_title("Near You", recenter))

        #mostramos un aviso si existe algun problema con la ubicacion
        self.banner_box.content = self._permission_banner(result) if self.loc_status not in ("ok", "unknown") else None
        self.banner_box.padding = ft.Padding.symmetric(horizontal=24, vertical=4) if self.banner_box.content else 0

        #construimos el mapa y la tarjeta del evento seleccionado
        self._render_map()
        self._render_card()

        #permitimos que el mapa ocupe el espacio disponible
        self.body.expand = True
        self.body.scroll = None

        #etiqueta que muestra Denton, Texas en la parte superior del mapa
        place = ft.Container(text("Denton, Texas", 13, W.W_700), bgcolor=T.p.bg, border_radius=RADIUS_PILL,
                             padding=ft.Padding.symmetric(horizontal=14, vertical=7), top=12, left=16,
                             shadow=ft.BoxShadow(blur_radius=6, color="#33000000"))

        #colocamos los componentes visuales dentro del cuerpo de la pantalla
        #utilizamos Stack para mostrar la tarjeta y la etiqueta sobre el mapa
        self.body.controls = [self.banner_box, ft.Stack([self.map_box, place,
                                                         ft.Container(self.card, bottom=16, left=16, right=16)],
                                                         expand=True)]

    #funcion que muestra mensajes relacionados con los permisos de ubicacion
    def _permission_banner(self, result) -> ft.Control | None:
        #diccionario con los mensajes correspondientes a cada estado
        msgs = {"denied": "Location is off. Allow it to see events around you.",
                "denied_forever": "Location access is blocked. Enable it in Settings.",
                "disabled": "Turn on location services to see what's near you.",
                "unavailable": "Couldn't determine your location."}

        action = None

        #si la ubicacion esta bloqueada o desactivada podemos abrir la configuracion
        if self.loc_status in ("denied_forever", "disabled"):
            action = link_button("Open settings", lambda: self.run(self._open_settings, result))

        #si el permiso fue rechazado permitimos solicitarlo nuevamente
        elif self.loc_status == "denied":
            action = link_button("Allow", lambda: self.run(self.recenter))

        #regresamos un aviso visual con el mensaje correspondiente
        return banner(msgs.get(self.loc_status, ""), tone="warn", action=action)

    #funcion que abre la configuracion de ubicacion del dispositivo
    async def _open_settings(self, result) -> None:
        await self.app.open_location_settings(result)

    #creamos un marcador individual para cada evento
    def _event_marker(self, ev: dict) -> ftm.Marker:
        #comprobamos si este evento es el que actualmente esta seleccionado
        sel = self.selected is not None and self.selected["id"] == ev["id"]

        #creamos el marcador utilizando el icono de la categoria del evento
        #cambiamos su color y tamano cuando el usuario lo selecciona
        pin = ft.Container(
            content=ft.Icon(icon_for(ev["category"]["name"]), size=18 if not sel else 22, color=T.p.on_primary if sel else T.p.primary),
            width=40 if sel else 34, height=40 if sel else 34, border_radius=20, alignment=ft.Alignment.CENTER,
            bgcolor=T.p.primary if sel else T.p.bg, border=ft.Border.all(2, T.p.primary),
            shadow=ft.BoxShadow(blur_radius=6, color="#33000000"),
            on_click=lambda _=None, ev=ev: self._select(ev))

        #colocamos el marcador utilizando la latitud y longitud del evento
        return ftm.Marker(content=pin, coordinates=ftm.MapLatitudeLongitude(ev["latitude"], ev["longitude"]),
                          width=44, height=44)

    #funcion encargada de construir el mapa interactivo
    def _render_map(self) -> None:
        #agregamos la capa principal que contiene las imagenes del mapa
        layers: list = [ftm.TileLayer(url_template=config.MAP_TILE_URL, user_agent_package_name=config.MAP_USER_AGENT)]

        #si conocemos la ubicacion del usuario mostramos un circulo azul
        #este circulo representa su posicion dentro del mapa
        if self.me:
            layers.append(ftm.CircleLayer(circles=[
                ftm.CircleMarker(radius=9, coordinates=ftm.MapLatitudeLongitude(*self.me), color="#4A90E2",
                                 border_color="#FFFFFF", border_stroke_width=3)]))

        #agregamos una capa con todos los marcadores de los eventos
        layers.append(ftm.MarkerLayer(markers=[self._event_marker(e) for e in self.events]))

        #creamos el mapa con su ubicacion inicial y nivel de zoom
        #al presionar un espacio del mapa quitamos la seleccion actual
        self.map_box.content = ftm.Map(
            layers=layers, initial_center=ftm.MapLatitudeLongitude(*self.center), initial_zoom=13,
            on_tap=lambda _=None: self._select(None),
            interaction_configuration=ftm.InteractionConfiguration(
                flags=_FLAGS))

    #funcion que muestra la tarjeta inferior del mapa
    def _render_card(self) -> None:
        ev = self.selected

        #si no hay un evento seleccionado mostramos la cantidad de eventos
        #si no existen eventos mostramos un mensaje diferente
        if not ev:
            self.card.content = (ft.Container(content=caption(
                f"{len(self.events)} event{'s' if len(self.events) != 1 else ''} nearby. Tap a pin for details.", 13),
                bgcolor=T.p.bg, border_radius=12, padding=12, shadow=ft.BoxShadow(blur_radius=8, color="#22000000"))
                if self.events else ft.Container(content=caption("No mapped events nearby yet.", 13), bgcolor=T.p.bg,
                                                 border_radius=12, padding=12))
            return

        #obtenemos la distancia entre el usuario y el evento si esta disponible
        extra = distance_label(ev.get("distance_km"))

        #agregamos una etiqueta si el evento esta ocurriendo en este momento
        tags = [badge("Happening now")] if is_happening_now(ev) else []

        #creamos una tarjeta con la informacion principal del evento
        self.card.content = ft.Container(
            content=ft.Column([
                ft.Row(tags, spacing=6) if tags else ft.Container(height=0),

                #mostramos el titulo del evento
                text(ev["title"], 16, W.W_700, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),

                #mostramos la fecha y hora de inicio
                caption(when_short(ev["starts_at"]), 13),

                #mostramos el nombre de la ubicacion y la distancia
                caption(ev["location_name"] + (f" · {extra}" if extra else ""), 13),

                #boton que permite abrir la pantalla con los detalles del evento
                primary_button("View Event", lambda: self.app.go(f"/event/{ev['id']}"), height=44)], spacing=6),
            bgcolor=T.p.bg, border_radius=16, padding=16, shadow=ft.BoxShadow(blur_radius=12, color="#33000000"))

    #funcion que cambia el evento seleccionado por el usuario
    def _select(self, ev: dict | None) -> None:
        self.selected = ev

        #actualizamos los marcadores y la informacion de la tarjeta
        self._render_map()
        self._render_card()
        self.update()

    #funcion que permite volver a centrar el mapa en la ubicacion del usuario
    async def recenter(self) -> None:
        #solicitamos nuevamente la ubicacion del dispositivo
        result = await self.app.get_location()
        self.loc_status = result.status

        #actualizamos las coordenadas y el centro del mapa
        if result.coords:
            self.me = self.center = result.coords

        #actualizamos los componentes visuales de la pantalla
        self._render(result)
        self.update()

        #mostramos un mensaje de error si la ubicacion no esta disponible
        if result.status != "ok":
            self.app.toast("Location unavailable", error=True)
