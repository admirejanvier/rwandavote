from datetime import date
from datetime import timedelta
import uuid

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models

from .geography import DISTRICTS, PROVINCES, district_belongs_to_province

MINIMUM_VOTING_AGE = 18

national_id_validator = RegexValidator(
    regex=r'^\d{16}$',
    message='National ID must be exactly 16 digits.',
)

phone_validator = RegexValidator(
    regex=r'^(\+250|0)7[2389]\d{7}$',
    message='Enter a valid Rwandan phone number, e.g. 0788123456 or +250788123456.',
)


def validate_not_future(value):
    if value > date.today():
        raise ValidationError('Date of birth cannot be in the future.')


class User(AbstractUser):
    class Role(models.TextChoices):
        VOTER = 'voter', 'Voter'
        CANDIDATE = 'candidate', 'Candidate'
        OFFICER = 'officer', 'Election Officer'
        OBSERVER = 'observer', 'Observer'
        ADMIN = 'admin', 'Administrator'
        SECURITY_AUDITOR = 'security_auditor', 'Security Auditor'
        RESULTS_OFFICER = 'results_officer', 'Results Officer'

    email = models.EmailField(unique=True)
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.VOTER,
        db_index=True,
    )
    national_id = models.CharField(
        max_length=16,
        unique=True,
        null=True,
        blank=True,
        validators=[national_id_validator],
        help_text='16-digit Rwandan National ID.',
    )
    phone_number = models.CharField(
        max_length=15,
        blank=True,
        validators=[phone_validator],
    )
    date_of_birth = models.DateField(
        null=True,
        blank=True,
        validators=[validate_not_future],
    )
    province = models.CharField(
        max_length=20,
        choices=PROVINCES,
        null=True,
        blank=True,
    )
    district = models.CharField(
        max_length=20,
        choices=DISTRICTS,
        null=True,
        blank=True,
    )
    is_verified = models.BooleanField(
        default=False,
        help_text='Set to True once an officer has verified this person\'s identity.',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.username} ({self.get_role_display()})'

    def save(self, *args, **kwargs):
        # Superusers created with createsuperuser are always administrators.
        if self.is_superuser:
            self.role = self.Role.ADMIN
        if self.province and self.district and not district_belongs_to_province(
            self.district, self.province
        ):
            raise ValidationError({'district': 'Choose a district in the selected province.'})
        super().save(*args, **kwargs)

    @property
    def age(self):
        if not self.date_of_birth:
            return None
        today = date.today()
        years = today.year - self.date_of_birth.year
        if (today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day):
            years -= 1
        return years

    @property
    def is_eligible_to_vote(self):
        return (
            self.role == self.Role.VOTER
            and self.is_active
            and self.is_verified
            and self.age is not None
            and self.age >= MINIMUM_VOTING_AGE
        )


class LoginChallenge(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='login_challenges',
    )
    code_digest = models.CharField(max_length=64)
    attempts = models.PositiveSmallIntegerField(default=0)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['user', 'expires_at'])]

    @classmethod
    def expiry_time(cls):
        from django.utils import timezone
        return timezone.now() + timedelta(minutes=5)