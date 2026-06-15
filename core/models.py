from django.db import models
from django.contrib.auth.models import AbstractUser, BaseUserManager


class University(models.Model):
    name = models.CharField(max_length=255, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name


# ─────────────────────────────────────────────
#  Custom User Manager
# ─────────────────────────────────────────────
class CustomUserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("The Email field must be set")
        email = self.normalize_email(email)

        if not extra_fields.get("username"):
            base = email.split("@")[0]
            username = base
            i = 1
            while User.objects.filter(username=username).exists():
                username = f"{base}{i}"
                i += 1
            extra_fields["username"] = username

        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        return self.create_user(email, password, **extra_fields)


# ─────────────────────────────────────────────
#  Custom User
# ─────────────────────────────────────────────
class User(AbstractUser):
    ROLE_CHOICES = (
        ("student", "Student"),
        ("staff", "Staff"),
        ("lecturer", "Lecturer"),
    )

    email = models.EmailField(unique=True)
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default="student")
    phone_number = models.CharField(max_length=20, blank=True, null=True)
    id_number = models.CharField(max_length=50, unique=True, blank=True, null=True)
    course = models.CharField(max_length=255, blank=True, null=True)
    university = models.ForeignKey(
        University, on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = CustomUserManager()

    def save(self, *args, **kwargs):
        if not self.username and self.email:
            base = self.email.split("@")[0]
            username = base
            i = 1
            while User.objects.filter(username=username).exclude(pk=self.pk).exists():
                username = f"{base}{i}"
                i += 1
            self.username = username
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.email} ({self.get_full_name()})"


# ─────────────────────────────────────────────
#  Application
# ─────────────────────────────────────────────
class Application(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
        ("withdrawn", "Withdrawn"),
    ]

    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="applications")
    position = models.CharField(max_length=255, null=True, blank=True)
    department = models.CharField(max_length=255, null=True, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    motivation_letter = models.TextField(blank=True)
    cv = models.FileField(upload_to="cvs/", null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.student.email} - {self.position or 'No position'} ({self.status})"


# ─────────────────────────────────────────────
#  Assignment
# ─────────────────────────────────────────────
class Assignment(models.Model):
    title = models.CharField(max_length=255)
    description = models.TextField()
    assigned_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name="assigned_tasks")
    assigned_to = models.ForeignKey(User, on_delete=models.CASCADE, related_name="assignments")
    application = models.ForeignKey(
        Application, on_delete=models.CASCADE, related_name="assignments", null=True, blank=True
    )
    due_date = models.DateTimeField()
    attachment = models.FileField(upload_to="assignment_attachments/", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title


# ─────────────────────────────────────────────
#  Submission
# ─────────────────────────────────────────────
class Submission(models.Model):
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name="submissions")
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="submissions")
    document = models.FileField(upload_to="submissions/")
    comments = models.TextField(blank=True, null=True)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("assignment", "student")

    def __str__(self):
        return f"{self.student.email} — {self.assignment.title}"


# ─────────────────────────────────────────────
#  Assessment
# ─────────────────────────────────────────────
class Assessment(models.Model):
    submission = models.OneToOneField(Submission, on_delete=models.CASCADE, related_name="assessment")
    lecturer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="assessments")
    assessment_date = models.DateTimeField(auto_now_add=True)
    score = models.DecimalField(max_digits=5, decimal_places=2)
    feedback = models.TextField()
    is_finalized = models.BooleanField(default=False)

    def __str__(self):
        return f"Assessment for {self.submission.assignment.title}"


# ─────────────────────────────────────────────
#  Staff Remark
# ─────────────────────────────────────────────
class StaffRemark(models.Model):
    submission = models.ForeignKey(Submission, on_delete=models.CASCADE, related_name="staff_remarks")
    staff = models.ForeignKey(User, on_delete=models.CASCADE, related_name="staff_remarks")
    remark = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Remark by {self.staff.email} on {self.submission.assignment.title}"


# ─────────────────────────────────────────────
#  PHASE 5 — Notification
# ─────────────────────────────────────────────
class Notification(models.Model):
    TYPE_CHOICES = [
        ("info", "Info"),
        ("success", "Success"),
        ("error", "Error"),
        ("warning", "Warning"),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    message = models.TextField()
    notification_type = models.CharField(max_length=10, choices=TYPE_CHOICES, default="info")
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"[{self.notification_type}] {self.user.email}: {self.message[:60]}"


# ─────────────────────────────────────────────
#  Lecturer ↔ Student Assignment
#  Staff assigns a lecturer to supervise a student
# ─────────────────────────────────────────────
class LecturerStudent(models.Model):
    lecturer = models.ForeignKey(
        User, on_delete=models.CASCADE,
        related_name="supervised_students",
        limit_choices_to={"role": "lecturer"},
    )
    student = models.ForeignKey(
        User, on_delete=models.CASCADE,
        related_name="assigned_lecturers",
        limit_choices_to={"role": "student"},
    )
    assigned_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True,
        related_name="lecturer_assignments_made",
    )
    assigned_at = models.DateTimeField(auto_now_add=True)
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        unique_together = ("lecturer", "student")
        ordering = ["-assigned_at"]

    def __str__(self):
        return f"{self.lecturer.get_full_name()} → {self.student.get_full_name()}"
