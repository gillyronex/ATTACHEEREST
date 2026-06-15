# core/views.py
import logging
from django.contrib.auth import login, logout, get_user_model
from django.core.mail import send_mail
from django.conf import settings as django_settings
from rest_framework import viewsets, permissions, status
from rest_framework.generics import CreateAPIView
from rest_framework.response import Response
from rest_framework.decorators import api_view, permission_classes, action
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework.exceptions import PermissionDenied

from .models import (
    University, Application, Assignment,
    Submission, Assessment, StaffRemark, Notification, LecturerStudent
)
from .serializers import (
    UniversitySerializer,
    UserSerializer,
    RegisterSerializer,
    ApplicationSerializer,
    AssignmentSerializer,
    SubmissionSerializer,
    LoginSerializer,
    AssessmentSerializer,
    StaffRemarkSerializer,
    NotificationSerializer,
    LecturerStudentSerializer,
)

logger = logging.getLogger(__name__)
User = get_user_model()


# ─────────────────────────────────────────────
#  PHASE 1 — Authentication
# ─────────────────────────────────────────────

class RegisterView(CreateAPIView):
    """Student self-registration.  Returns both access + refresh tokens."""
    permission_classes = [AllowAny]
    serializer_class = RegisterSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        refresh = RefreshToken.for_user(user)

        # Phase 5 – welcome notification
        Notification.objects.create(
            user=user,
            message=f"Welcome {user.get_full_name()}! Your account has been created.",
            notification_type="info",
        )
        _send_email(
            subject="Welcome to Attachment Management System",
            message=(
                f"Hi {user.get_full_name()},\n\n"
                "Your student account has been created successfully.\n"
                "You can now log in and apply for an attachment.\n\n"
                "Regards,\nAMS Team"
            ),
            recipient=user.email,
        )

        return Response(
            {
                "id": user.id,
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "role": user.role,
                "university": user.university.id if user.university else None,
                # Phase 1 fix – return BOTH tokens
                "token": str(refresh.access_token),
                "refresh": str(refresh),
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    """Login with email + password.  Returns both access + refresh tokens."""
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]

        login(request, user)

        refresh = RefreshToken.for_user(user)

        return Response(
            {
                "message": "Login successful",
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "role": user.role,
                    "full_name": user.get_full_name(),
                },
                # Phase 1 fix – return BOTH tokens
                "token": str(refresh.access_token),
                "refresh": str(refresh),
            },
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        # Blacklist refresh token if provided
        refresh_token = request.data.get("refresh")
        if refresh_token:
            try:
                token = RefreshToken(refresh_token)
                token.blacklist()
            except Exception:
                pass
        logout(request)
        return Response({"message": "Logged out successfully"}, status=status.HTTP_200_OK)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = UserSerializer(request.user)
        return Response(serializer.data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me(request):
    serializer = UserSerializer(request.user)
    return Response(serializer.data)


# ─────────────────────────────────────────────
#  University
# ─────────────────────────────────────────────

class UniversityViewSet(viewsets.ModelViewSet):
    queryset = University.objects.all()
    serializer_class = UniversitySerializer
    permission_classes = [permissions.AllowAny]


# ─────────────────────────────────────────────
#  PHASE 2 — Student Portal: Applications
# ─────────────────────────────────────────────

class ApplicationViewSet(viewsets.ModelViewSet):
    serializer_class = ApplicationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if getattr(user, "role", None) == "student":
            return (
                Application.objects
                .filter(student=user)
                .select_related("student")
                .order_by("-created_at")
            )
        return (
            Application.objects
            .all()
            .select_related("student")
            .order_by("-created_at")
        )

    def perform_create(self, serializer):
        user = self.request.user
        if getattr(user, "role", None) != "student":
            raise PermissionDenied("Only students can submit applications.")

        if Application.objects.filter(student=user, status="pending").exists():
            raise PermissionDenied(
                "You already have a pending application. "
                "Please wait for it to be processed."
            )

        data = self.request.data
        for field in ["position", "department", "start_date", "motivation_letter"]:
            if not data.get(field):
                raise PermissionDenied(f"{field.replace('_', ' ').title()} is required.")

        # cv is handled by the serializer FileField — saved automatically by serializer.save()
        application = serializer.save(student=user)

        # Phase 5 – notify student
        Notification.objects.create(
            user=user,
            message=(
                f"Your application for '{application.position}' "
                f"in {application.department} has been submitted and is pending review."
            ),
            notification_type="info",
        )
        _send_email(
            subject="Application Submitted",
            message=(
                f"Hi {user.get_full_name()},\n\n"
                f"Your application for '{application.position}' in the "
                f"{application.department} department has been received.\n"
                "We will review it and update you shortly.\n\n"
                "Regards,\nAMS Team"
            ),
            recipient=user.email,
        )

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        user = request.user
        if getattr(user, "role", None) == "student":
            if instance.student != user:
                raise PermissionDenied("You cannot edit another student's application.")
            if instance.status != "pending":
                raise PermissionDenied("You cannot edit an application that is already processed.")
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        user = request.user
        if getattr(user, "role", None) == "student":
            if instance.student != user:
                raise PermissionDenied("You cannot delete another student's application.")
            if instance.status != "pending":
                raise PermissionDenied("You cannot delete an application that is already processed.")
        return super().destroy(request, *args, **kwargs)

    # ─── Phase 3 — Staff Actions ───

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        if getattr(request.user, "role", None) != "staff":
            return Response({"error": "Only staff can approve applications."}, status=403)

        application = self.get_object()
        if application.status != "pending":
            return Response({"error": "Application already processed."}, status=400)

        application.status = "approved"
        application.save()

        # Phase 5 – notify student
        Notification.objects.create(
            user=application.student,
            message=(
                f"Congratulations! Your application for '{application.position}' "
                f"has been approved."
            ),
            notification_type="success",
        )
        _send_email(
            subject="Application Approved",
            message=(
                f"Hi {application.student.get_full_name()},\n\n"
                f"Your application for '{application.position}' in "
                f"{application.department} has been APPROVED.\n\n"
                "Regards,\nAMS Team"
            ),
            recipient=application.student.email,
        )

        return Response({"status": "approved"}, status=200)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        if getattr(request.user, "role", None) != "staff":
            return Response({"error": "Only staff can reject applications."}, status=403)

        application = self.get_object()
        if application.status != "pending":
            return Response({"error": "Application already processed."}, status=400)

        application.status = "rejected"
        application.save()

        # Phase 5 – notify student
        Notification.objects.create(
            user=application.student,
            message=(
                f"Your application for '{application.position}' "
                f"has been rejected."
            ),
            notification_type="error",
        )
        _send_email(
            subject="Application Rejected",
            message=(
                f"Hi {application.student.get_full_name()},\n\n"
                f"Unfortunately, your application for '{application.position}' "
                f"in {application.department} has been rejected.\n\n"
                "Regards,\nAMS Team"
            ),
            recipient=application.student.email,
        )

        return Response({"status": "rejected"}, status=200)


# ─────────────────────────────────────────────
#  PHASE 3 — Staff Portal: Assignments
# ─────────────────────────────────────────────

class AssignmentViewSet(viewsets.ModelViewSet):
    serializer_class = AssignmentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if getattr(user, "role", None) == "student":
            return (
                Assignment.objects
                .filter(assigned_to=user)
                .select_related("assigned_to", "assigned_by")
                .prefetch_related("submissions")
                .order_by("-created_at")
            )
        return (
            Assignment.objects
            .all()
            .select_related("assigned_to", "assigned_by")
            .prefetch_related("submissions")
            .order_by("-created_at")
        )

    def perform_create(self, serializer):
        if getattr(self.request.user, "role", None) != "staff":
            raise PermissionDenied("Only staff can create assignments.")

        # Validate that assigned_to is a student, not staff/lecturer
        assigned_to = serializer.validated_data.get("assigned_to")
        if assigned_to and getattr(assigned_to, "role", None) != "student":
            raise PermissionDenied(
                f"Cannot assign tasks to a {assigned_to.role}. "
                "Please select a student."
            )

        assignment = serializer.save(assigned_by=self.request.user)

        # Phase 5 – notify student
        student = assignment.assigned_to
        Notification.objects.create(
            user=student,
            message=f"New assignment: '{assignment.title}' — due {assignment.due_date.strftime('%b %d, %Y')}.",
            notification_type="info",
        )
        _send_email(
            subject="New Assignment",
            message=(
                f"Hi {student.get_full_name()},\n\n"
                f"You have a new assignment: '{assignment.title}'.\n"
                f"Description: {assignment.description}\n"
                f"Due: {assignment.due_date.strftime('%b %d, %Y at %H:%M')}\n\n"
                "Regards,\nAMS Team"
            ),
            recipient=student.email,
        )

    # ─── Phase 2 — Student submits assignment ───

    @action(detail=True, methods=["POST"], url_path="submit")
    def submit(self, request, pk=None):
        assignment = self.get_object()
        user = request.user

        if getattr(user, "role", None) != "student":
            return Response({"error": "Only students can submit assignments."}, status=403)

        if Submission.objects.filter(assignment=assignment, student=user).exists():
            return Response({"error": "You already submitted this assignment."}, status=400)

        if "document" not in request.FILES:
            return Response({"error": "A file is required."}, status=400)

        submission = Submission.objects.create(
            assignment=assignment,
            student=user,
            document=request.FILES["document"],
            comments=request.data.get("comments", ""),
        )

        # Phase 5 – notify staff who created the assignment
        staff = assignment.assigned_by
        Notification.objects.create(
            user=staff,
            message=f"{user.get_full_name()} submitted '{assignment.title}'.",
            notification_type="info",
        )

        return Response(
            SubmissionSerializer(submission, context={"request": request}).data,
            status=201,
        )


# ─────────────────────────────────────────────
#  Submissions (read/list only — create via assignment submit action)
# ─────────────────────────────────────────────

class SubmissionViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = SubmissionSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        role = getattr(user, "role", None)

        if role == "student":
            return (
                Submission.objects
                .filter(student=user)
                .select_related("assignment", "student")
                .prefetch_related("staff_remarks", "assessment")
                .order_by("-submitted_at")
            )
        elif role == "lecturer":
            # Only see submissions from students assigned to this lecturer
            assigned_student_ids = LecturerStudent.objects.filter(
                lecturer=user
            ).values_list("student_id", flat=True)
            return (
                Submission.objects
                .filter(student_id__in=assigned_student_ids)
                .select_related("assignment", "student")
                .prefetch_related("staff_remarks", "assessment")
                .order_by("-submitted_at")
            )
        elif role == "staff":
            return (
                Submission.objects
                .all()
                .select_related("assignment", "student")
                .prefetch_related("staff_remarks", "assessment")
                .order_by("-submitted_at")
            )
        elif user.is_superuser:
            return Submission.objects.all()

        return Submission.objects.none()


# ─────────────────────────────────────────────
#  PHASE 4 — Lecturer Portal: Assessments
# ─────────────────────────────────────────────

class AssessmentViewSet(viewsets.ModelViewSet):
    serializer_class = AssessmentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        role = getattr(user, "role", None)
        if role == "lecturer":
            assigned_student_ids = LecturerStudent.objects.filter(
                lecturer=user
            ).values_list("student_id", flat=True)
            return (
                Assessment.objects
                .filter(submission__student_id__in=assigned_student_ids)
                .select_related("submission", "lecturer")
                .order_by("-assessment_date")
            )
        elif role == "student":
            return (
                Assessment.objects
                .filter(submission__student=user)
                .select_related("submission", "lecturer")
                .order_by("-assessment_date")
            )
        return Assessment.objects.none()

    def perform_create(self, serializer):
        user = self.request.user
        if getattr(user, "role", None) != "lecturer":
            raise PermissionDenied("Only lecturers can assess submissions.")

        # Prevent double-assessment
        submission_id = self.request.data.get("submission")
        if Assessment.objects.filter(submission_id=submission_id).exists():
            raise PermissionDenied("This submission has already been assessed.")

        # Ensure the submission belongs to an assigned student
        submission = Submission.objects.filter(id=submission_id).first()
        if submission:
            is_assigned = LecturerStudent.objects.filter(
                lecturer=user, student=submission.student
            ).exists()
            if not is_assigned:
                raise PermissionDenied(
                    "You can only assess submissions from students assigned to you."
                )

        assessment = serializer.save(lecturer=user)

        # Phase 5 – notify student
        student = assessment.submission.student
        Notification.objects.create(
            user=student,
            message=(
                f"Your submission for '{assessment.submission.assignment.title}' "
                f"has been assessed. Score: {assessment.score}/100."
            ),
            notification_type="success",
        )
        _send_email(
            subject="Submission Assessed",
            message=(
                f"Hi {student.get_full_name()},\n\n"
                f"Your submission for '{assessment.submission.assignment.title}' "
                f"has been graded.\n"
                f"Score: {assessment.score}/100\n"
                f"Feedback: {assessment.feedback}\n\n"
                "Regards,\nAMS Team"
            ),
            recipient=student.email,
        )

    def update(self, request, *args, **kwargs):
        if getattr(request.user, "role", None) != "lecturer":
            raise PermissionDenied("Only lecturers can update assessments.")
        return super().update(request, *args, **kwargs)


# ─────────────────────────────────────────────
#  PHASE 3 — Staff Remarks
# ─────────────────────────────────────────────

class StaffRemarkViewSet(viewsets.ModelViewSet):
    serializer_class = StaffRemarkSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        qs = StaffRemark.objects.all().select_related("submission", "staff")
        role = getattr(user, "role", None)
        if role == "staff":
            return qs.filter(staff=user).order_by("-created_at")
        elif role == "student":
            return qs.filter(submission__student=user).order_by("-created_at")
        return qs.order_by("-created_at")

    def perform_create(self, serializer):
        user = self.request.user
        if getattr(user, "role", None) != "staff":
            raise PermissionDenied("Only staff can add remarks.")

        remark = serializer.save(staff=user)

        # Phase 5 – notify student
        student = remark.submission.student
        Notification.objects.create(
            user=student,
            message=(
                f"Staff added a remark on your submission for "
                f"'{remark.submission.assignment.title}'."
            ),
            notification_type="info",
        )
        _send_email(
            subject="Staff Remark Added",
            message=(
                f"Hi {student.get_full_name()},\n\n"
                f"A supervisor has added a remark on your submission for "
                f"'{remark.submission.assignment.title}':\n\n"
                f"\"{remark.remark}\"\n\n"
                "Log in to view full details.\n\n"
                "Regards,\nAMS Team"
            ),
            recipient=student.email,
        )


# ─────────────────────────────────────────────
#  PHASE 5 — Notifications
# ─────────────────────────────────────────────

class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only list/detail for the logged-in user's notifications."""
    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return (
            Notification.objects
            .filter(user=self.request.user)
            .order_by("-created_at")
        )

    @action(detail=True, methods=["post"], url_path="read")
    def mark_read(self, request, pk=None):
        notification = self.get_object()
        if notification.user != request.user:
            return Response({"error": "Forbidden"}, status=403)
        notification.is_read = True
        notification.save()
        return Response({"status": "marked as read"})

    @action(detail=False, methods=["post"], url_path="read-all")
    def mark_all_read(self, request):
        Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        return Response({"status": "all marked as read"})

    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        count = Notification.objects.filter(user=request.user, is_read=False).count()
        return Response({"unread_count": count})


# ─────────────────────────────────────────────
#  Internal helper
# ─────────────────────────────────────────────

def _send_email(subject: str, message: str, recipient: str):
    """Fire-and-forget email.  Silently swallows errors so API calls never fail."""
    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=getattr(django_settings, "DEFAULT_FROM_EMAIL", "noreply@ams.local"),
            recipient_list=[recipient],
            fail_silently=True,
        )
    except Exception as exc:
        logger.warning("Email send failed: %s", exc)


# ─────────────────────────────────────────────
#  Lecturer ↔ Student Assignment (staff manages)
# ─────────────────────────────────────────────

class LecturerStudentViewSet(viewsets.ModelViewSet):
    """
    Staff assigns a lecturer to supervise a student.
    Lecturers can list their own assignments (read-only).
    Students can see which lecturer is assigned to them (read-only).
    """
    serializer_class = LecturerStudentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        role = getattr(user, "role", None)
        if role == "staff" or user.is_superuser:
            return LecturerStudent.objects.all().select_related(
                "lecturer", "student", "assigned_by"
            )
        elif role == "lecturer":
            return LecturerStudent.objects.filter(
                lecturer=user
            ).select_related("lecturer", "student", "assigned_by")
        elif role == "student":
            return LecturerStudent.objects.filter(
                student=user
            ).select_related("lecturer", "student", "assigned_by")
        return LecturerStudent.objects.none()

    def perform_create(self, serializer):
        if getattr(self.request.user, "role", None) != "staff":
            raise PermissionDenied("Only staff can assign lecturers to students.")

        lecturer = serializer.validated_data.get("lecturer")
        student  = serializer.validated_data.get("student")

        if getattr(lecturer, "role", None) != "lecturer":
            raise PermissionDenied("The selected user is not a lecturer.")
        if getattr(student, "role", None) != "student":
            raise PermissionDenied("The selected user is not a student.")

        assignment = serializer.save(assigned_by=self.request.user)

        # Notify lecturer
        Notification.objects.create(
            user=lecturer,
            message=(
                f"You have been assigned to supervise "
                f"{student.get_full_name()} ({student.email})."
            ),
            notification_type="info",
        )
        # Notify student
        Notification.objects.create(
            user=student,
            message=(
                f"{lecturer.get_full_name()} has been assigned as your lecturer/supervisor."
            ),
            notification_type="info",
        )
        _send_email(
            subject="Lecturer Assignment",
            message=(
                f"Hi {lecturer.get_full_name()},\n\n"
                f"You have been assigned to supervise {student.get_full_name()} "
                f"({student.email}).\n\n"
                "Log in to view their submissions.\n\nRegards,\nAMS Team"
            ),
            recipient=lecturer.email,
        )
        _send_email(
            subject="Supervisor Assigned",
            message=(
                f"Hi {student.get_full_name()},\n\n"
                f"{lecturer.get_full_name()} has been assigned as your "
                f"lecturer/supervisor.\n\n"
                "Log in for more details.\n\nRegards,\nAMS Team"
            ),
            recipient=student.email,
        )

    def perform_destroy(self, instance):
        if getattr(self.request.user, "role", None) != "staff":
            raise PermissionDenied("Only staff can remove lecturer assignments.")
        instance.delete()

    def update(self, request, *args, **kwargs):
        if getattr(request.user, "role", None) != "staff":
            raise PermissionDenied("Only staff can edit lecturer assignments.")
        return super().update(request, *args, **kwargs)


# ─────────────────────────────────────────────
#  Users list (staff only — for picker dropdowns)
# ─────────────────────────────────────────────
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def users_by_role(request):
    """
    ?role=lecturer  →  list lecturers
    ?role=student   →  list students
    Staff only.
    """
    if getattr(request.user, "role", None) != "staff" and not request.user.is_superuser:
        return Response({"error": "Staff only."}, status=403)
    role = request.query_params.get("role")
    if role not in ("lecturer", "student", "staff"):
        return Response({"error": "Invalid role."}, status=400)
    users = User.objects.filter(role=role).values("id", "first_name", "last_name", "email")
    return Response(list(users))
