from rest_framework.permissions import BasePermission

from .models import User


def is_admin(user):
    return bool(
        user and user.is_authenticated
        and (user.is_superuser or user.role == User.Role.ADMIN)
    )


def is_staff_role(user):
    """Officers and administrators."""
    return bool(
        user and user.is_authenticated
        and (user.is_superuser or user.role in (User.Role.ADMIN, User.Role.OFFICER))
    )


class IsAdminRole(BasePermission):
    def has_permission(self, request, view):
        return is_admin(request.user)


class IsOfficerOrAdmin(BasePermission):
    def has_permission(self, request, view):
        return is_staff_role(request.user)


class CanReviewAudit(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (
                is_admin(request.user)
                or request.user.role in (
                    User.Role.SECURITY_AUDITOR,
                    User.Role.RESULTS_OFFICER,
                )
            )
        )


class CanVerifyResults(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (
                is_admin(request.user)
                or request.user.role == User.Role.RESULTS_OFFICER
            )
        )


class IsCandidateOrStaff(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (
                is_staff_role(request.user)
                or request.user.role == User.Role.CANDIDATE
            )
        )


class IsCandidateOwnerOrStaff(IsCandidateOrStaff):
    def has_object_permission(self, request, view, obj):
        return is_staff_role(request.user) or obj.user_id == request.user.pk