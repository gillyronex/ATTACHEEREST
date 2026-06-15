# core/serializers.py
from rest_framework import serializers
from django.contrib.auth import get_user_model, authenticate
from .models import (
    University,
    Application,
    Assignment,
    Submission,
    Assessment,
    StaffRemark,
    Notification,
    LecturerStudent,
)

User = get_user_model()


# ─────────────────────────────────────────────
#  University
# ─────────────────────────────────────────────
class UniversitySerializer(serializers.ModelSerializer):
    class Meta:
        model = University
        fields = "__all__"


# ─────────────────────────────────────────────
#  User
# ─────────────────────────────────────────────
class UserSerializer(serializers.ModelSerializer):
    university = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id", "username", "first_name", "last_name",
            "email", "role", "phone_number", "id_number",
            "course", "university", "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def get_university(self, obj):
        return obj.university.name if obj.university else None


class RegisterSerializer(serializers.ModelSerializer):
    university = serializers.PrimaryKeyRelatedField(
        queryset=University.objects.all(), allow_null=True, required=False
    )

    class Meta:
        model = User
        fields = [
            "first_name", "last_name", "email", "password",
            "phone_number", "id_number", "course", "university", "role",
        ]
        extra_kwargs = {"password": {"write_only": True}}

    def create(self, validated_data):
        password = validated_data.pop("password")
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        return user


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(required=True)
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        email = attrs.get("email")
        password = attrs.get("password")

        if not (email and password):
            raise serializers.ValidationError("Both email and password are required.")

        user = authenticate(
            request=self.context.get("request"),
            email=email,
            password=password,
        )
        if not user:
            raise serializers.ValidationError("Invalid email or password.")

        attrs["user"] = user
        return attrs


# ─────────────────────────────────────────────
#  Application  (Phase 2 fix — all fields exposed)
# ─────────────────────────────────────────────
class ApplicationSerializer(serializers.ModelSerializer):
    student_name  = serializers.CharField(source="student.get_full_name", read_only=True)
    student_email = serializers.EmailField(source="student.email", read_only=True)
    student_id    = serializers.SerializerMethodField()  # User pk — needed by staff to assign tasks
    cv_url        = serializers.SerializerMethodField()
    # cv must be listed as a writable field so multipart/form-data uploads are saved
    cv            = serializers.FileField(required=False, allow_null=True, write_only=False)

    class Meta:
        model = Application
        fields = [
            "id",
            "student_id",
            "student_name",
            "student_email",
            "position",
            "department",
            "start_date",
            "end_date",
            "motivation_letter",
            "status",
            "cv",          # writable — accepts the uploaded file
            "cv_url",      # read — returns the full URL for download
            "created_at",
        ]
        read_only_fields = ["student_name", "student_email", "cv_url", "created_at", "status"]

    def get_student_id(self, obj):
        """Return the student's User primary key so staff can use it in assigned_to."""
        try:
            return obj.student.id
        except Exception:
            return None

    def get_cv_url(self, obj):
        request = self.context.get("request")
        if obj.cv and hasattr(obj.cv, "url"):
            return request.build_absolute_uri(obj.cv.url) if request else obj.cv.url
        return None


# ─────────────────────────────────────────────
#  Assessment  (needed before Submission)
# ─────────────────────────────────────────────
class AssessmentSerializer(serializers.ModelSerializer):
    lecturer_name = serializers.CharField(source="lecturer.get_full_name", read_only=True)
    assignment_title = serializers.CharField(source="submission.assignment.title", read_only=True)

    class Meta:
        model = Assessment
        fields = [
            "id", "submission", "assignment_title",
            "score", "feedback", "assessment_date",
            "lecturer", "lecturer_name", "is_finalized",
        ]
        read_only_fields = ["lecturer", "lecturer_name", "assessment_date"]


# ─────────────────────────────────────────────
#  Staff Remark  (needed before Submission)
# ─────────────────────────────────────────────
class StaffRemarkSerializer(serializers.ModelSerializer):
    staff_name = serializers.CharField(source="staff.get_full_name", read_only=True)

    class Meta:
        model = StaffRemark
        fields = ["id", "submission", "remark", "created_at", "staff_name"]
        read_only_fields = ["staff_name", "created_at"]


# ─────────────────────────────────────────────
#  Submission
# ─────────────────────────────────────────────
class SubmissionSerializer(serializers.ModelSerializer):
    assignment_title = serializers.CharField(source="assignment.title", read_only=True)
    student_name = serializers.CharField(source="student.get_full_name", read_only=True)
    student_email = serializers.EmailField(source="student.email", read_only=True)
    document_url = serializers.SerializerMethodField()
    lecturer_assessment = AssessmentSerializer(source="assessment", read_only=True)
    staff_remarks = StaffRemarkSerializer(many=True, read_only=True)

    class Meta:
        model = Submission
        fields = [
            "id", "assignment", "assignment_title",
            "student_name", "student_email",
            "document_url", "comments", "submitted_at",
            "lecturer_assessment",
            "staff_remarks",
        ]
        read_only_fields = ["submitted_at"]

    def get_document_url(self, obj):
        request = self.context.get("request")
        if obj.document and hasattr(obj.document, "url"):
            return request.build_absolute_uri(obj.document.url) if request else obj.document.url
        return None


# ─────────────────────────────────────────────
#  Assignment  (Phase 2/3 fix — uses correct related name "submissions")
# ─────────────────────────────────────────────
class AssignmentSerializer(serializers.ModelSerializer):
    assigned_to_name  = serializers.CharField(source="assigned_to.get_full_name", read_only=True)
    assigned_to_email = serializers.EmailField(source="assigned_to.email", read_only=True)
    assigned_by_name  = serializers.CharField(source="assigned_by.get_full_name", read_only=True)
    attachment_url    = serializers.SerializerMethodField()
    attachment        = serializers.FileField(required=False, allow_null=True)
    submission        = serializers.SerializerMethodField()
    all_submissions   = serializers.SerializerMethodField()

    class Meta:
        model = Assignment
        fields = [
            "id", "title", "description", "due_date",
            "assigned_to", "assigned_to_name", "assigned_to_email",
            "assigned_by", "assigned_by_name",
            "application", "created_at",
            "attachment",       # writable — accepts uploaded file
            "attachment_url",   # read — full URL for download
            "submission",
            "all_submissions",
        ]
        read_only_fields = ["assigned_by", "assigned_by_name", "created_at", "attachment_url"]

    def get_attachment_url(self, obj):
        request = self.context.get("request")
        if obj.attachment and hasattr(obj.attachment, "url"):
            return request.build_absolute_uri(obj.attachment.url) if request else obj.attachment.url
        return None

    def get_submission(self, obj):
        request = self.context.get("request")
        if not request:
            return None
        user = request.user
        role = getattr(user, "role", None)

        if role == "student":
            # Student sees only their own submission
            submission = obj.submissions.filter(student=user).first()
        else:
            # Staff and Lecturer see all submissions for this assignment
            submission = obj.submissions.select_related("student").prefetch_related(
                "staff_remarks", "assessment"
            ).first()

        if submission:
            return SubmissionSerializer(submission, context=self.context).data
        return None

    def get_all_submissions(self, obj):
        """Used by staff/lecturer to see every submission on this assignment."""
        request = self.context.get("request")
        if not request:
            return []
        role = getattr(request.user, "role", None)
        if role in ("staff", "lecturer"):
            subs = obj.submissions.select_related("student").prefetch_related(
                "staff_remarks", "assessment"
            ).all()
            return SubmissionSerializer(subs, many=True, context=self.context).data
        return []


# ─────────────────────────────────────────────
#  PHASE 5 — Notification
# ─────────────────────────────────────────────
class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "message", "notification_type", "is_read", "created_at"]
        read_only_fields = ["id", "created_at"]


# ─────────────────────────────────────────────
#  LecturerStudent (staff assigns a lecturer to supervise a student)
# ─────────────────────────────────────────────
class LecturerStudentSerializer(serializers.ModelSerializer):
    lecturer_name  = serializers.CharField(source="lecturer.get_full_name", read_only=True)
    lecturer_email = serializers.EmailField(source="lecturer.email", read_only=True)
    student_name   = serializers.CharField(source="student.get_full_name", read_only=True)
    student_email  = serializers.EmailField(source="student.email", read_only=True)
    assigned_by_name = serializers.CharField(source="assigned_by.get_full_name", read_only=True)

    class Meta:
        model = LecturerStudent
        fields = [
            "id",
            "lecturer", "lecturer_name", "lecturer_email",
            "student",  "student_name",  "student_email",
            "assigned_by", "assigned_by_name",
            "note", "assigned_at",
        ]
        read_only_fields = ["assigned_by", "assigned_by_name", "assigned_at",
                            "lecturer_name", "lecturer_email",
                            "student_name",  "student_email"]
