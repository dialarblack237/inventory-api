from rest_framework import permissions


class IsStaffOrReadWrite(permissions.BasePermission):
    """Authenticated users can read/create/update; only staff can delete."""

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method == "DELETE":
            return request.user.is_staff
        return True
