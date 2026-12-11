"""Event page (title, topic, host, about, share, RSVP, save) and the attendee list."""
#importamos Flet para construir la interfaz grafica de la pantalla
import flet as ft
from components.ui import icon_for

#importamos la configuracion general de la aplicacion
import config
from api import ApiError
from components.dialogs import confirm, sheet

#componentes visuales reutilizables, como botones, tarjetas y textos
from components.ui import (W, avatar, badge, banner, caption, card, divider, empty_state, gap, h2, icon_btn, info_row,
                           link_button, outline_button, pad_x, primary_button, secondary_button, set_busy,
                           static_chip, text, top_bar)
#clase base de la que heredan las pantallas de la aplicacion
from screens.base import Screen
from theme import SCREEN_PAD, T
from util import money, relative_time, when_long

#diccionario con los mensajes que se muestran segun el estado del evento.
#cada estado tiene un mensaje y un tipo de aviso visual.
STATUS_NOTES = {
    #el evento esta pendiente de aprobacion
    "pending": ("Waiting for approval. Only you can see this until a moderator approves it.", "warn"),
    "flagged": ("This event was flagged for review and is hidden for now.", "warn"),
    "cancelled": ("This event has been cancelled.", "error"),
    #el evento fue eliminado por un moderador
    "removed": ("This event was removed by a moderator.", "error"),
}


#preparamos el texto que se enviara al compartir un evento
def share_text(ev: dict) -> str:
    #incluimos el titulo, las fechas, la ubicacion y el enlace del evento
    return f"{ev['title']}\n{when_long(ev['starts_at'], ev['ends_at'])}\n{ev['location_name']}\n\n{share_link(ev)}"


#construimos el enlace utilizando la URL base y el ID del evento
def share_link(ev: dict) -> str:
    return f"{config.SHARE_BASE_URL}/{ev['id']}"


#funcion asincrona que permite compartir un evento desde la aplicacion
async def share_event(app, ev: dict) -> None:
    """Open the OS share sheet. If the platform can't, fall back to copying the link."""
    try:
        await app.share.share_text(share_text(ev), title=ev["title"], subject=ev["title"])
    except Exception:
        await app.copy(share_link(ev), "Link copied")

#esta clase representa la pantalla de detalles de un evento
class EventScreen(Screen):
    #ruta utilizada para identificar esta pantalla
    route = "/event"
    #volvemos a cargar los datos cuando el usuario regresa a la pantalla
    reload_on_return = True

#constructor que recibe la aplicacion y el ID del evento
    def __init__(self, app, event_id: int, **params):
        #inicializamos las propiedades de la clase padre
        super().__init__(app, event_id=event_id, **params)
        #guardamos el identificador del evento que estamos mostrando
        self.event_id = event_id
        #diccionario donde almacenamos los detalles del evento
        self.ev: dict = {}
        #lista de usuarios que indicaron estar interesados
        self.attendees: list[dict] = []
        self.people: list[dict] = []
        #referencia al boton que permite indicar interes en el evento
        self.rsvp_btn = None
#obtenemos del servidor la informacion necesaria para esta pantalla
    async def load(self) -> None:
        #solicitamos los detalles del evento utilizando su ID
        self.ev = await self.app.api.get(f"/events/{self.event_id}")
        #intentamos obtener la lista de personas interesadas
        try:
            self.attendees = await self.app.api.get(f"/events/{self.event_id}/attendees")
       #si la solicitud falla, utilizamos una lista vacia
        except ApiError:
            self.attendees = []
        #obtenemos tambien la lista general de personas del evento
        try:
            self.people = await self.app.api.get(f"/events/{self.event_id}/people")
        # Si ocurre un error, continuamos sin mostrar esa lista
        except ApiError:
            self.people = []
        # Construimos la interfaz con la informacion disponible
        self._render()

    # ----- rendering
    # Funcion principal encargada de construir los elementos visuales 
    def _render(self) -> None:
        # Utilizamos una referencia a los datos del evento para simplificar el codigo
        ev = self.ev
        # Verificamos si el evento se encuentra activo
        live = ev["status"] == "active"
        # Consultamos si el usuario ya guardo el evento
        saved = ev["is_saved"]
        #creamos el encabezado con el boton para regresar.
        #ls botones para compartir y guardar solamente aparecen si el evento esta activo
        #el icono de guardar cambia dependiendo del estado actual
        self.set_header(top_bar(
            on_back=self.app.pop,
            actions=[icon_btn(ft.Icons.IOS_SHARE, lambda _=None: self.run(share_event, self.app, self.ev),
                              tooltip="Share"),
                     icon_btn(ft.Icons.BOOKMARK if saved else ft.Icons.BOOKMARK_BORDER,
                              lambda _=None: self.run(self.toggle_save),
                              color=T.p.primary if saved else None, tooltip="Save")] if live else None))

        #creamos el contenedor de la imagen principal del evento
        #si no existe una imagen de portada, mostramos un icono de la categoria
        hero = ft.Container(
            height=170, bgcolor=T.p.primary_tint, alignment=ft.Alignment.CENTER, border_radius=8,
            image=ft.DecorationImage(src=ev["cover_url"], fit=ft.BoxFit.COVER) if ev.get("cover_url") else None,
            content=None if ev.get("cover_url") else ft.Icon(icon_for(ev["category"]["name"]), size=64, color=T.p.primary))
        # Obtenemos los datos del usuario que organiza el evento
        host = ev["host"]
        # Lista donde agregaremos los componentes de la pantalla
        rows: list[ft.Control] = []
        # Revisamos si el estado del evento requiere mostrar un aviso
        if ev["status"] in STATUS_NOTES:
            msg, tone = STATUS_NOTES[ev["status"]]
            rows += [banner(msg, tone=tone), gap(12)]
        rows += [
            hero, gap(16),
            ft.Row([static_chip(ev["category"]["name"]),
                    static_chip(money(ev["price_cents"]))], spacing=8),
            # Mostramos el titulo con un tamano de letra mayor
            gap(10), text(ev["title"], 22, W.W_700), gap(8),
            # Mostramos la foto y el nombre del organizador
            # Al presionar este contenedor podemos abrir su perfil
            ft.Container(ft.Row([avatar(host["display_name"], 36, host.get("avatar_url")),
                                 ft.Column([caption("Hosted by", 11), text(host["display_name"], 14, W.W_600)],
                                           spacing=0, expand=True),
                                 ft.Icon(ft.Icons.CHEVRON_RIGHT, size=20, color=T.p.muted)], spacing=10),
                         on_click=lambda _=None: self.app.go(f"/user/{host['id']}"), ink=True),
            gap(8), divider(), gap(8),
            # Mostramos las fechas de inicio y finalizacion del evento
            info_row(ft.Icons.CALENDAR_MONTH_OUTLINED, when_long(ev["starts_at"], ev["ends_at"])),
            # Mostramos el nombre de la ubicacion
            info_row(ft.Icons.PLACE_OUTLINED, ev["location_name"]),
            gap(8), divider(), gap(12),
            h2("About"), gap(4), text(ev["description"], 14), gap(16),
            self._going_block(), gap(12), self._people_block(), gap(24)]
        #colocamos todos los componentes dentro del cuerpo de la pantalla
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD), content=ft.Column(rows, spacing=0))]
        
        self._render_footer()
    # Funcion que muestra un resumen de las personas interesadas
    def _going_block(self) -> ft.Control:
        n = self.ev["interested_count"]
        title = f"{n} interested" if n else "Be the first to say you're interested"
        faces = ft.Row([ft.Container(avatar(a["user"]["display_name"], 32, a["user"].get("avatar_url")),
                                     margin=ft.Margin.only(left=-8 if i else 0))
                        for i, a in enumerate(self.attendees[:5])], spacing=0)
        return card(ft.Row([ft.Column([text(title, 14, W.W_600), caption("See who's going")] if n else
                                      [text(title, 14, W.W_600)], spacing=2, expand=True),
                            faces, ft.Icon(ft.Icons.CHEVRON_RIGHT, size=20, color=T.p.muted)], spacing=8,
                           vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    on_click=(lambda _=None: self.app.go(f"/event/{self.event_id}/attendees")) if n else None)

    def _people_block(self) -> ft.Control:
        """Dropdown listing everyone on this event: the organizer on top, attendees underneath."""
        rows = []
        for p in self.people:
            u = p["user"]
            organizer = p["role"] == "organizer"
            rows.append(ft.Container(
                content=ft.Row([avatar(u["display_name"], 36, u.get("avatar_url")),
                                ft.Column([text(u["display_name"], 14, W.W_600), caption(f"@{u['username']}")],
                                          spacing=1, expand=True),
                                badge("Organizer") if organizer else badge("Attendee", T.p.border, T.p.text_2)],
                               spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.Padding.symmetric(horizontal=4, vertical=6), ink=True,
                on_click=lambda _=None, u=u: self.app.go(f"/user/{u['id']}")))
        # creamos un componente desplegable con el total de personas
        # utilizamos los colores y bordes del tema de la aplicacion
        return ft.ExpansionTile(
            title=ft.Text(f"People ({len(self.people)})", size=14, weight=W.W_600, color=T.p.text),
            subtitle=ft.Text("Organizer and attendees", size=12, color=T.p.text_2),
            controls=rows, bgcolor=T.p.surface, collapsed_bgcolor=T.p.surface,
            shape=ft.RoundedRectangleBorder(radius=6), collapsed_shape=ft.RoundedRectangleBorder(radius=6),
            controls_padding=ft.Padding.symmetric(horizontal=12, vertical=4))

    # Funcion encargada de mostrar los botones inferiores segun el usuario y el estado
    def _render_footer(self) -> None:
        ev = self.ev
        # No mostramos botones si el evento fue cancelado o eliminado
        if ev["status"] in ("cancelled", "removed"):
            self.set_footer(None)
            return
        # Lista donde guardaremos los botones disponibles
        buttons: list[ft.Control] = []
        # Si el usuario es el organizador, puede acceder a la edicion del evento
        if ev["is_host"]:
            buttons.append(secondary_button("Edit event", lambda: self.app.go(f"/event/{self.event_id}/edit"),
                                            expand=True))
            if ev["status"] != "cancelled":
                buttons.append(outline_button("Attendees", lambda: self.app.go(f"/event/{self.event_id}/attendees"),
                                              expand=True))
        elif ev["status"] == "active":
            if ev["is_interested"]:
                self.rsvp_btn = secondary_button("Interested", lambda: self.run(self.toggle_interest), expand=True, icon=ft.Icons.CHECK)
            else:
                self.rsvp_btn = primary_button("I'm Interested", lambda: self.run(self.toggle_interest), expand=True)
            buttons.append(self.rsvp_btn)
            if ev["price_cents"] > 0:
                buttons.append(outline_button(f"Get ticket · {money(ev['price_cents'])}",
                                              lambda: self.app.go(f"/event/{self.event_id}/checkout"), expand=True))
        if not buttons:
            self.set_footer(None)
            return
        self.set_footer(ft.Container(content=ft.Row(buttons, spacing=12),
                                     padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=12),
                                     border=ft.Border.only(top=ft.BorderSide(1, T.p.border)), bgcolor=T.p.bg))

    # ----- actions
    #funcion asincrona para agregar o quitar el interes del usuario
    async def toggle_interest(self) -> None:
        if self.rsvp_btn:
            set_busy(self.rsvp_btn, True)
            self.update()
        #intentamos actualizar el estado de interes en el servidor
        try:
            #si el usuario ya estaba interesado, enviamos una solicitud DELETE
            if self.ev["is_interested"]:
                state = await self.app.api.delete(f"/events/{self.event_id}/interest")
            else:
                state = await self.app.api.post(f"/events/{self.event_id}/interest")
            self.ev["is_interested"] = state["interested"]
            self.ev["interested_count"] = state["interested_count"]
            self.attendees = await self.app.api.get(f"/events/{self.event_id}/attendees")
            self.people = await self.app.api.get(f"/events/{self.event_id}/people")
            if state["interested"]:
                self.app.toast("Added. We'll remind you before it starts.")
        except ApiError as e:
            self.app.toast(e.message, error=True)
        self._render()
        self.update()

    #funcion que permite guardar un evento o quitarlo de la lista de guardados
    async def toggle_save(self) -> None:
        #intentamos realizar el cambio mediante la API
        try:
            #si el evento ya estaba guardado, eliminamos esa relacion
            if self.ev["is_saved"]:
                await self.app.api.delete(f"/events/{self.event_id}/save")
            else:
                await self.app.api.post(f"/events/{self.event_id}/save")
            #invertimos el estado local despues de completar la solicitud
            self.ev["is_saved"] = not self.ev["is_saved"]
            self.app.toast("Saved to your list" if self.ev["is_saved"] else "Removed from saved")
        #manejamos los errores de comunicacion con el servidor
        except ApiError as e:
            self.app.toast(e.message, error=True)
        self._render()
        self.update()

#pantalla que muestra a los usuarios que indicaron interes en un evento
class AttendeesScreen(Screen):
    """'View interest': everyone who tapped Interested."""
    #ruta utilizada para acceder a la lista de interesados
    route = "/event/attendees"

    #constructor que recibe el ID del evento correspondiente
    def __init__(self, app, event_id: int, **params):
        super().__init__(app, event_id=event_id, **params)
        self.event_id = event_id

    #funcion que obtiene y muestra la lista de personas interesadas
    async def load(self) -> None:
        people = await self.app.api.get(f"/events/{self.event_id}/attendees")
        self.set_header(top_bar(f"Interested ({len(people)})", on_back=self.app.pop))
        if not people:
            self.body.controls = [empty_state(ft.Icons.PEOPLE, "Nobody yet", "Tap Interested and you're first on the list.")]
            return
        rows = []
        for a in people:
            #extraemos los datos del usuario asociado al registro
            u = a["user"]
            #creamos una fila con la foto, nombre y nombre de usuario
            #tambien mostramos el tiempo desde que registro su interes
            #al presionar la fila se abre el perfil del usuario
            rows.append(ft.Container(
                content=ft.Row([avatar(u["display_name"], 44, u.get("avatar_url")),
                                ft.Column([text(u["display_name"], 14, W.W_600), caption(f"@{u['username']}")],
                                          spacing=2, expand=True),
                                caption(relative_time(a["interested_at"]))], spacing=12),
                padding=ft.Padding.symmetric(vertical=8), ink=True,
                on_click=lambda _=None, u=u: self.app.go(f"/user/{u['id']}")))
        #agregamos la lista completa al cuerpo de la pantalla con sus margenes
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=8),
                                           content=ft.Column(rows, spacing=0))]
