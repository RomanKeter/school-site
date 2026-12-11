"""Автовход ребёнка по cookie устройства, если сессия уже истекла (D-711)."""

from django.utils.deprecation import MiddlewareMixin

from . import devices
from .utils import get_child, get_parent


class ChildDeviceAuthMiddleware(MiddlewareMixin):
    def process_request(self, request):
        # Уже вошли как ребёнок или родитель — токен не подменяет сессию.
        if get_child(request) or get_parent(request) or request.user.is_authenticated:
            return None
        child = devices.authenticate_device(request)
        if child is None:
            return None
        devices.login_from_device(request, child)
        return None

    def process_response(self, request, response):
        devices.apply_rotation(request, response)
        return response
