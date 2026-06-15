# core/permissions.py
from rest_framework import permissions

class IsStudent(permissions.BasePermission):
    """Allow access only to users marked as students."""
    def has_permission(self, request, view):
        return bool(request.user and getattr(request.user, 'is_student', False))


class IsLecturer(permissions.BasePermission):
    """Allow access only to lecturers."""
    def has_permission(self, request, view):
        return bool(request.user and getattr(request.user, 'is_lecturer', False))


class IsStaffOrLecturer(permissions.BasePermission):
    """Allow access to staff or lecturers."""
    def has_permission(self, request, view):
        return bool(
            request.user and (
                request.user.is_staff or getattr(request.user, 'is_lecturer', False)
            )
        )


class IsOwnerOrReadOnly(permissions.BasePermission):
    """Allow object editing only by the owner."""
    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return hasattr(obj, 'student') and obj.student == request.user
