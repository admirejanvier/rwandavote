from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone

from accounts.geography import (
    DISTRICTS,
    PROVINCES,
    district_belongs_to_province,
    election_contains_voter,
)


class Organization(models.Model):
    name = models.CharField(max_length=200, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Election(models.Model):
    class Scope(models.TextChoices):
        NATIONAL = 'national', 'National'
        PROVINCE = 'province', 'Province'
        DISTRICT = 'district', 'District'

    class Environment(models.TextChoices):
        NATIONAL = 'national', 'National'
        LOCAL_GOVERNMENT = 'local_government', 'Local government'
        UNIVERSITY = 'university', 'University'
        ORGANIZATION = 'organization', 'Organization'

    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        SCHEDULED = 'scheduled', 'Scheduled'
        OPEN = 'open', 'Open for voting'
        CLOSED = 'closed', 'Closed'
        TALLYING = 'tallying', 'Results being prepared'
        VERIFIED = 'verified', 'Results verified'
        PUBLISHED = 'published', 'Results published'
        ARCHIVED = 'archived', 'Archived'
        CANCELLED = 'cancelled', 'Cancelled'

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    environment = models.CharField(
        max_length=30,
        choices=Environment.choices,
        default=Environment.ORGANIZATION,
    )
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name='elections',
        null=True,
        blank=True,
    )
    is_simulation = models.BooleanField(default=True)
    eligibility_enforced = models.BooleanField(default=False)
    require_result_verification = models.BooleanField(default=True)
    scope = models.CharField(
        max_length=12,
        choices=Scope.choices,
        default=Scope.NATIONAL,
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
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_elections',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-start_time']

    def __str__(self):
        return f'{self.title} ({self.get_status_display()})'

    def clean(self):
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValidationError('End time must be after start time.')
        if self.organization_id and not self.organization.is_active:
            raise ValidationError({'organization': 'Choose an active organization.'})
        if self.scope == self.Scope.NATIONAL and (self.province or self.district):
            raise ValidationError({
                'scope': 'National elections cannot be limited to a province or district.'
            })
        if self.scope == self.Scope.PROVINCE and (
            not self.province or self.district
        ):
            raise ValidationError({
                'scope': 'Choose a province and leave district empty for a province election.'
            })
        if self.scope == self.Scope.DISTRICT and (
            not self.province
            or not self.district
            or not district_belongs_to_province(self.district, self.province)
        ):
            raise ValidationError({
                'district': 'Choose a district in the selected province.'
            })

    def is_user_eligible(self, user, position=None):
        if not user.is_eligible_to_vote or not election_contains_voter(self, user):
            return False
        if not self.eligibility_enforced:
            return True

        eligibility = self.eligibility_records.filter(voter=user, is_active=True)
        if position and position.constituency_id:
            eligibility = eligibility.filter(constituency=position.constituency)
        return eligibility.exists()

    @property
    def is_voting_open(self):
        now = timezone.now()
        return (
            self.status == self.Status.OPEN
            and self.start_time <= now <= self.end_time
        )


class Position(models.Model):
    """A seat being contested in an election, e.g. President, Mayor."""

    election = models.ForeignKey(
        Election,
        on_delete=models.CASCADE,
        related_name='positions',
    )
    constituency = models.ForeignKey(
        'Constituency',
        on_delete=models.PROTECT,
        related_name='positions',
        null=True,
        blank=True,
    )
    title = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    max_votes = models.PositiveSmallIntegerField(
        default=1,
        help_text='How many candidates a voter may choose for this position.',
    )
    order = models.PositiveSmallIntegerField(
        default=0,
        help_text='Display order on the ballot (lowest first).',
    )

    class Meta:
        ordering = ['election', 'order', 'title']
        constraints = [
            models.UniqueConstraint(
                fields=['election', 'title'],
                name='unique_position_title_per_election',
            ),
        ]

    def __str__(self):
        return f'{self.title} - {self.election.title}'

    def clean(self):
        if self.max_votes < 1:
            raise ValidationError('max_votes must be at least 1.')
        if (
            self.constituency_id
            and self.election_id
            and self.constituency.election_id != self.election_id
        ):
            raise ValidationError({'constituency': 'Choose a constituency in this election.'})


class Constituency(models.Model):
    election = models.ForeignKey(
        Election,
        on_delete=models.CASCADE,
        related_name='constituencies',
    )
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=50)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                fields=['election', 'name'],
                name='unique_constituency_name_per_election',
            ),
            models.UniqueConstraint(
                fields=['election', 'code'],
                name='unique_constituency_code_per_election',
            ),
        ]

    def __str__(self):
        return f'{self.name} ({self.election.title})'


class ElectionEligibility(models.Model):
    election = models.ForeignKey(
        Election,
        on_delete=models.CASCADE,
        related_name='eligibility_records',
    )
    voter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='election_eligibility',
    )
    constituency = models.ForeignKey(
        Constituency,
        on_delete=models.PROTECT,
        related_name='eligible_voters',
        null=True,
        blank=True,
    )
    is_active = models.BooleanField(default=True)
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='assigned_election_eligibility',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['voter__last_name', 'voter__first_name', 'voter__username']
        constraints = [
            models.UniqueConstraint(
                fields=['election', 'voter'],
                name='unique_election_eligibility_per_voter',
            ),
        ]

    def clean(self):
        if self.voter_id and self.voter.role != 'voter':
            raise ValidationError({'voter': 'Only voter accounts can be eligible.'})
        if (
            self.constituency_id
            and self.election_id
            and self.constituency.election_id != self.election_id
        ):
            raise ValidationError({'constituency': 'Choose a constituency in this election.'})

    def __str__(self):
        return f'{self.voter} - {self.election}'


class AuditEvent(models.Model):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='election_audit_events',
    )
    election = models.ForeignKey(
        Election,
        on_delete=models.SET_NULL,
        related_name='audit_events',
        null=True,
        blank=True,
    )
    action = models.CharField(max_length=80)
    object_type = models.CharField(max_length=80)
    object_id = models.CharField(max_length=80, blank=True)
    details = models.JSONField(default=dict, blank=True)
    previous_hash = models.CharField(max_length=64, blank=True)
    event_hash = models.CharField(max_length=64, blank=True, db_index=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.action} by {self.actor_id} at {self.created_at}'

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError('Audit events are immutable.')

        using = kwargs.get('using')
        with transaction.atomic(using=using):
            head = AuditChainHead.objects.using(using).select_for_update().get(pk=1)
            self.previous_hash = head.last_hash
            from .audit import calculate_event_hash
            self.event_hash = calculate_event_hash(self.previous_hash, self)
            super().save(*args, **kwargs)
            head.last_hash = self.event_hash
            head.save(update_fields=['last_hash'], using=using)


class AuditChainHead(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    last_hash = models.CharField(max_length=64, blank=True)


class ElectionResult(models.Model):
    election = models.ForeignKey(
        Election,
        on_delete=models.CASCADE,
        related_name='result_versions',
    )
    version = models.PositiveIntegerField()
    data = models.JSONField()
    prepared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='prepared_election_results',
    )
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='verified_election_results',
        null=True,
        blank=True,
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-version']
        constraints = [
            models.UniqueConstraint(
                fields=['election', 'version'],
                name='unique_election_result_version',
            ),
        ]


class ElectionAssignment(models.Model):
    class Role(models.TextChoices):
        OFFICER = 'officer', 'Election Officer'
        OBSERVER = 'observer', 'Election Observer'

    election = models.ForeignKey(
        Election,
        on_delete=models.CASCADE,
        related_name='assignments',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='election_assignments',
    )
    role = models.CharField(max_length=20, choices=Role.choices)
    is_active = models.BooleanField(default=True)
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_election_assignments',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['role', 'user__username']
        constraints = [
            models.UniqueConstraint(
                fields=['election', 'user', 'role'],
                name='unique_election_assignment',
            ),
        ]

    def clean(self):
        expected_role = (
            'officer' if self.role == self.Role.OFFICER else 'observer'
        )
        if self.user_id and self.user.role != expected_role:
            raise ValidationError({'user': f'The account must have the {expected_role} role.'})


class PollingStation(models.Model):
    class Status(models.TextChoices):
        OPERATIONAL = 'operational', 'Operational'
        DEGRADED = 'degraded', 'Degraded'
        OFFLINE = 'offline', 'Offline'

    election = models.ForeignKey(
        Election,
        on_delete=models.CASCADE,
        related_name='polling_stations',
    )
    constituency = models.ForeignKey(
        Constituency,
        on_delete=models.PROTECT,
        related_name='polling_stations',
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=50)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.OPERATIONAL,
    )
    status_updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='updated_polling_stations',
        null=True,
        blank=True,
    )
    status_updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                fields=['election', 'code'],
                name='unique_station_code_per_election',
            ),
        ]

    def clean(self):
        if (
            self.constituency_id
            and self.election_id
            and self.constituency.election_id != self.election_id
        ):
            raise ValidationError({'constituency': 'Choose a constituency in this election.'})


class IncidentReport(models.Model):
    class Severity(models.TextChoices):
        LOW = 'low', 'Low'
        MEDIUM = 'medium', 'Medium'
        HIGH = 'high', 'High'
        CRITICAL = 'critical', 'Critical'

    class Status(models.TextChoices):
        OPEN = 'open', 'Open'
        REVIEWING = 'reviewing', 'Under review'
        RESOLVED = 'resolved', 'Resolved'

    election = models.ForeignKey(
        Election,
        on_delete=models.CASCADE,
        related_name='incident_reports',
    )
    station = models.ForeignKey(
        PollingStation,
        on_delete=models.SET_NULL,
        related_name='incident_reports',
        null=True,
        blank=True,
    )
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='submitted_incident_reports',
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='assigned_incident_reports',
        null=True,
        blank=True,
    )
    category = models.CharField(max_length=80)
    severity = models.CharField(max_length=20, choices=Severity.choices)
    description = models.TextField()
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.OPEN,
    )
    resolution = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def clean(self):
        if self.station_id and self.election_id != self.station.election_id:
            raise ValidationError({'station': 'Choose a station in this election.'})


class Candidate(models.Model):
    class ApplicationStatus(models.TextChoices):
        PENDING = 'pending', 'Pending review'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'

    position = models.ForeignKey(
        Position,
        on_delete=models.CASCADE,
        related_name='candidates',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='candidacies',
        limit_choices_to={'role': 'candidate'},
    )
    manifesto = models.TextField(blank=True)
    photo = models.ImageField(upload_to='candidates/', blank=True)
    is_approved = models.BooleanField(
        default=False,
        help_text='An officer must approve a candidate before they appear on the ballot.',
    )
    application_status = models.CharField(
        max_length=20,
        choices=ApplicationStatus.choices,
        default=ApplicationStatus.PENDING,
    )
    review_reason = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='reviewed_candidacies',
        null=True,
        blank=True,
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['position', 'user__last_name', 'user__first_name']
        constraints = [
            models.UniqueConstraint(
                fields=['position', 'user'],
                name='unique_candidate_per_position',
            ),
        ]

    def __str__(self):
        return f'{self.user.get_full_name() or self.user.username} - {self.position.title}'


class VoteRecord(models.Model):
    """Records THAT a voter voted for a position. It never stores WHO they chose."""

    voter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='vote_records',
    )
    position = models.ForeignKey(
        Position,
        on_delete=models.PROTECT,
        related_name='vote_records',
    )
    voted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-voted_at']
        constraints = [
            # The database itself blocks double voting.
            models.UniqueConstraint(
                fields=['voter', 'position'],
                name='one_vote_per_voter_per_position',
            ),
        ]

    def __str__(self):
        return f'{self.voter.username} voted for {self.position.title}'


class Ballot(models.Model):
    """The anonymous choice. It has NO link to the voter and NO timestamp."""

    position = models.ForeignKey(
        Position,
        on_delete=models.PROTECT,
        related_name='ballots',
    )
    candidate = models.ForeignKey(
        Candidate,
        on_delete=models.PROTECT,
        related_name='ballots',
    )

    def __str__(self):
        return f'Ballot #{self.pk} - {self.position.title}'

    def clean(self):
        if self.candidate_id and self.position_id:
            if self.candidate.position_id != self.position_id:
                raise ValidationError('Candidate does not belong to this position.')