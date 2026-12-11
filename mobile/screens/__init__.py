"""Route table: (regex, factory(match) -> (screen class, params)). First match wins."""
from screens.admin import AdminCategoriesScreen, AdminEventsScreen, AdminUsersScreen
from screens.auth import AuthScreen, ForgotPasswordScreen
from screens.calendar import CalendarScreen
from screens.clubs import ClubsScreen
from screens.discover import CategoriesScreen, FilterScreen, SearchScreen
from screens.event import AttendeesScreen, EventScreen
from screens.event_form import EventFormScreen
from screens.home import DashboardScreen
from screens.messages import ChatScreen, MessagesScreen, NewChatScreen
from screens.near import NearScreen
from screens.onboarding import OnboardingScreen
from screens.payment import CheckoutScreen, MyTicketsScreen, TicketScreen
from screens.profile import EditProfileScreen, FollowListScreen, ProfileScreen, SavedScreen, UserScreen
from screens.settings import EditInterestsScreen, FaqScreen, SettingsScreen
from screens.splash import SplashScreen


def _id(cls, key="event_id", **extra):
    return lambda m: (cls, {key: int(m.group(1)), **extra})


def _fixed(cls, **params):
    return lambda m: (cls, params)


ROUTES = [
    (r"/", _fixed(SplashScreen)),
    (r"/login", _fixed(AuthScreen, mode="login")),
    (r"/signup", _fixed(AuthScreen, mode="signup")),
    (r"/forgot", _fixed(ForgotPasswordScreen)),
    (r"/onboarding", _fixed(OnboardingScreen)),
    (r"/home", _fixed(DashboardScreen)),
    (r"/near", _fixed(NearScreen)),
    (r"/calendar", _fixed(CalendarScreen)),
    (r"/clubs", _fixed(ClubsScreen)),
    (r"/messages", _fixed(MessagesScreen)),
    (r"/messages/new", _fixed(NewChatScreen)),
    (r"/profile", _fixed(ProfileScreen)),
    (r"/profile/edit", _fixed(EditProfileScreen)),
    (r"/search", _fixed(SearchScreen)),
    (r"/filters", _fixed(FilterScreen)),
    (r"/categories", _fixed(CategoriesScreen)),
    (r"/saved", _fixed(SavedScreen)),
    (r"/tickets", _fixed(MyTicketsScreen)),
    (r"/ticket/(\d+)", _id(TicketScreen, "order_id")),
    (r"/event/new", _fixed(EventFormScreen)),
    (r"/event/(\d+)", _id(EventScreen)),
    (r"/event/(\d+)/edit", _id(EventFormScreen)),
    (r"/event/(\d+)/attendees", _id(AttendeesScreen)),
    (r"/event/(\d+)/checkout", _id(CheckoutScreen)),
    (r"/user/(\d+)", _id(UserScreen, "user_id")),
    (r"/user/(\d+)/(followers|following)", lambda m: (FollowListScreen, {"user_id": int(m.group(1)), "kind": m.group(2)})),
    (r"/chat/(direct|club)/(\d+)", lambda m: (ChatScreen, {"kind": m.group(1), "target_id": int(m.group(2))})),
    (r"/settings", _fixed(SettingsScreen)),
    (r"/settings/interests", _fixed(EditInterestsScreen)),
    (r"/settings/faq", _fixed(FaqScreen)),
    (r"/admin/events", _fixed(AdminEventsScreen)),
    (r"/admin/users", _fixed(AdminUsersScreen)),
    (r"/admin/categories", _fixed(AdminCategoriesScreen)),
]
