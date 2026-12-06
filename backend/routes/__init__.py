from routes.health import router as health_router
from routes.menu import router as menu_router
from routes.restaurant import router as restaurant_router
from routes.widget_message import router as widget_message_router
from routes.widget_session import router as widget_session_router

__all__ = [
    "health_router",
    "menu_router",
    "restaurant_router",
    "widget_message_router",
    "widget_session_router",
]
