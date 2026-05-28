# claims/permissions.py

from rest_framework.permissions import BasePermission

from users.models import UserRole

from claims.models import Claim, ClaimStatus


# =========================================
# EMPLOYEE PERMISSION
# =========================================

class IsEmployee(BasePermission):

    def has_permission(self, request, view):

        return (
            request.user.is_authenticated
            and request.user.role == UserRole.EMPLOYEE
        )


# =========================================
# REVIEWER PERMISSION
# =========================================

class IsReviewer(BasePermission):

    def has_permission(self, request, view):

        return (
            request.user.is_authenticated
            and request.user.role == UserRole.REVIEWER
        )


# =========================================
# CONTROLLER PERMISSION
# =========================================

class IsController(BasePermission):

    def has_permission(self, request, view):

        return (
            request.user.is_authenticated
            and request.user.role == UserRole.CONTROLLER
        )


# =========================================
# CLAIM OWNER PERMISSION
# =========================================

class IsClaimOwner(BasePermission):

    def has_object_permission(
        self,
        request,
        view,
        obj
    ):

        return obj.employee == request.user


# =========================================
# EMPLOYEE CAN EDIT ONLY
# DRAFT OR CHANGES_REQUESTED
# =========================================

class CanEditClaim(BasePermission):

    def has_object_permission(
        self,
        request,
        view,
        obj
    ):

        if obj.employee != request.user:
            return False

        return obj.status in [
            ClaimStatus.DRAFT,
            ClaimStatus.CHANGES_REQUESTED
        ]


# =========================================
# REVIEWABLE CLAIM
# =========================================

class IsReviewableClaim(BasePermission):

    def has_object_permission(
        self,
        request,
        view,
        obj
    ):

        return obj.status in [
            ClaimStatus.SUBMITTED,
            ClaimStatus.RESUBMITTED
        ]


# =========================================
# FINALIZABLE CLAIM
# =========================================

class IsFinalizableClaim(BasePermission):

    def has_object_permission(
        self,
        request,
        view,
        obj
    ):

        return obj.status == ClaimStatus.APPROVED
