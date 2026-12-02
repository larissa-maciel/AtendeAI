from routes.conversation import router as conversation_router
from routes.health import router as health_router
from routes.menu import router as menu_router
from routes.message import router as message_router
from routes.restaurant import router as restaurant_router
from routes.user import router as user_router

__all__ = [
    "conversation_router",
    "health_router",
    "menu_router",
    "message_router",
    "restaurant_router",
    "user_router",
]
