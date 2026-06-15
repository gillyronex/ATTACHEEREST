# core/urls.py
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .views import (
    users_by_role,
    UniversityViewSet,
    ApplicationViewSet,
    AssignmentViewSet,
    SubmissionViewSet,
    AssessmentViewSet,
    StaffRemarkViewSet,
    NotificationViewSet,
    LecturerStudentViewSet,
    RegisterView,
    LoginView,
    LogoutView,
    MeView,
)

router = DefaultRouter()
router.register(r"universities",   UniversityViewSet,   basename="university")
router.register(r"applications",   ApplicationViewSet,  basename="application")
router.register(r"assignments",    AssignmentViewSet,   basename="assignment")
router.register(r"submissions",    SubmissionViewSet,   basename="submission")
router.register(r"assessments",    AssessmentViewSet,   basename="assessment")
router.register(r"staff-remarks",  StaffRemarkViewSet,  basename="staff-remark")
router.register(r"notifications",        NotificationViewSet,    basename="notification")
router.register(r"lecturer-assignments",   LecturerStudentViewSet, basename="lecturer-assignment")

urlpatterns = [
    path("", include(router.urls)),

    # Auth
    path("register/",      RegisterView.as_view(),       name="register"),
    path("login/",         LoginView.as_view(),           name="login"),
    path("logout/",        LogoutView.as_view(),          name="logout"),
    path("me/",            MeView.as_view(),              name="me"),
    path("users/",         users_by_role,                  name="users-by-role"),

    # JWT token endpoints
    path("token/",         TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("token/refresh/", TokenRefreshView.as_view(),    name="token_refresh"),
]
