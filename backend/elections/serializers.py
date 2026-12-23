from accounts.models import User
from accounts.permissions import is_admin, is_staff_role
from accounts.geography import district_belongs_to_province
from django.db.models import Q
from rest_framework import serializers

from .models import (
    AuditEvent, Candidate, Constituency, Election, ElectionAssignment, ElectionResult,
    ElectionEligibility, IncidentReport, Organization, PollingStation, Position,
)

EDITABLE_STATUSES = (Election.Status.DRAFT, Election.Status.SCHEDULED)


class CandidateSerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()
    reviewed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Candidate
        fields = (
            'id', 'position', 'user', 'full_name', 'manifesto',
            'photo', 'is_approved', 'application_status', 'review_reason',
            'reviewed_by_name', 'reviewed_at', 'created_at',
        )
        read_only_fields = (
            'is_approved', 'application_status', 'review_reason',
            'reviewed_by_name', 'reviewed_at', 'created_at',
        )

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get('request')
        if (
            request
            and request.user.is_authenticated
            and request.user.role == User.Role.CANDIDATE
        ):
            fields['user'].read_only = True
        return fields

    def get_full_name(self, obj):
        return obj.user.get_full_name() or obj.user.username

    def get_reviewed_by_name(self, obj):
        if not obj.reviewed_by_id:
            return None
        return obj.reviewed_by.get_full_name() or obj.reviewed_by.username

    def validate_user(self, value):
        if value.role != User.Role.CANDIDATE:
            raise serializers.ValidationError('This user does not have the candidate role.')
        return value

    def validate_position(self, value):
        if value.election.status not in EDITABLE_STATUSES:
            raise serializers.ValidationError('Candidates can only be changed before voting opens.')
        return value


class PositionSerializer(serializers.ModelSerializer):
    candidates = serializers.SerializerMethodField()
    constituency_name = serializers.CharField(source='constituency.name', read_only=True)

    class Meta:
        model = Position
        fields = (
            'id', 'election', 'constituency', 'constituency_name', 'title', 'description',
            'max_votes', 'order', 'candidates',
        )

    def get_candidates(self, obj):
        queryset = obj.candidates.select_related('user')
        if not is_staff_role(self.context['request'].user):
            queryset = queryset.filter(is_approved=True)
        return CandidateSerializer(queryset, many=True, context=self.context).data

    def validate(self, attrs):
        election = attrs.get('election') or (self.instance.election if self.instance else None)
        if election and election.status not in EDITABLE_STATUSES:
            raise serializers.ValidationError('Positions can only be changed before voting opens.')
        constituency = attrs.get(
            'constituency',
            getattr(self.instance, 'constituency', None) if self.instance else None,
        )
        if constituency and election and constituency.election_id != election.id:
            raise serializers.ValidationError(
                {'constituency': 'Choose a constituency in this election.'}
            )
        return attrs


class ElectionSerializer(serializers.ModelSerializer):
    positions = serializers.SerializerMethodField()
    created_by = serializers.StringRelatedField(read_only=True)
    is_voting_open = serializers.BooleanField(read_only=True)
    organization_name = serializers.CharField(source='organization.name', read_only=True)
    is_eligible = serializers.SerializerMethodField()

    class Meta:
        model = Election
        fields = (
            'id', 'title', 'description', 'environment', 'organization',
            'organization_name', 'is_simulation', 'eligibility_enforced',
            'require_result_verification',
            'scope', 'province', 'district',
            'is_eligible', 'start_time', 'end_time',
            'status', 'is_voting_open', 'created_by', 'positions',
            'created_at', 'updated_at',
        )
        # Status only changes through the dedicated actions (open, close, ...).
        read_only_fields = ('status', 'created_at', 'updated_at')

    def get_is_eligible(self, obj):
        user = self.context['request'].user
        if not user.is_authenticated or user.role != User.Role.VOTER:
            return None
        return obj.is_user_eligible(user)

    def get_positions(self, obj):
        positions = obj.positions.all()
        user = self.context['request'].user
        if (
            user.is_authenticated
            and user.role == User.Role.VOTER
            and obj.eligibility_enforced
        ):
            eligibility = obj.eligibility_records.filter(
                voter=user,
                is_active=True,
            ).first()
            if eligibility:
                positions = positions.filter(
                    Q(constituency__isnull=True)
                    | Q(constituency=eligibility.constituency)
                )
        return PositionSerializer(positions, many=True, context=self.context).data

    def validate(self, attrs):
        start = attrs.get('start_time', getattr(self.instance, 'start_time', None))
        end = attrs.get('end_time', getattr(self.instance, 'end_time', None))
        if start and end and end <= start:
            raise serializers.ValidationError({'end_time': 'End time must be after start time.'})
        scope = attrs.get('scope', getattr(self.instance, 'scope', Election.Scope.NATIONAL))
        province = attrs.get('province', getattr(self.instance, 'province', None))
        district = attrs.get('district', getattr(self.instance, 'district', None))
        if scope == Election.Scope.NATIONAL and (province or district):
            raise serializers.ValidationError({
                'scope': 'National elections cannot be limited to a province or district.'
            })
        if scope == Election.Scope.PROVINCE and (not province or district):
            raise serializers.ValidationError({
                'scope': 'Choose a province and leave district empty for a province election.'
            })
        if scope == Election.Scope.DISTRICT and (
            not province or not district_belongs_to_province(district, province)
        ):
            raise serializers.ValidationError({
                'district': 'Choose a district in the selected province.'
            })
        environment = attrs.get(
            'environment',
            getattr(self.instance, 'environment', Election.Environment.ORGANIZATION),
        )
        is_simulation = attrs.get(
            'is_simulation',
            getattr(self.instance, 'is_simulation', True),
        )
        if environment in (Election.Environment.NATIONAL, Election.Environment.LOCAL_GOVERNMENT) and not is_simulation:
            raise serializers.ValidationError({
                'is_simulation': 'National and local-government elections must remain simulations without explicit authorization.'
            })
        return attrs


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ('id', 'name', 'description', 'is_active', 'created_at')
        read_only_fields = ('created_at',)


class ConstituencySerializer(serializers.ModelSerializer):
    class Meta:
        model = Constituency
        fields = ('id', 'election', 'name', 'code', 'description')

    def validate(self, attrs):
        election = attrs.get('election') or (
            self.instance.election if self.instance else None
        )
        if election and election.status not in EDITABLE_STATUSES:
            raise serializers.ValidationError(
                'Constituencies can only be changed before voting opens.'
            )
        return attrs


class ElectionEligibilitySerializer(serializers.ModelSerializer):
    voter_id = serializers.IntegerField(source='voter.id')
    voter_name = serializers.SerializerMethodField()
    username = serializers.CharField(source='voter.username', read_only=True)
    constituency_name = serializers.CharField(
        source='constituency.name',
        read_only=True,
    )

    class Meta:
        model = ElectionEligibility
        fields = (
            'id', 'election', 'voter_id', 'voter_name', 'username',
            'constituency', 'constituency_name', 'is_active', 'created_at',
        )
        read_only_fields = (
            'id', 'election', 'voter_name', 'username',
            'constituency_name', 'is_active', 'created_at',
        )

    def get_voter_name(self, obj):
        return obj.voter.get_full_name() or obj.voter.username

    def validate_voter_id(self, value):
        try:
            voter = User.objects.get(pk=value)
        except User.DoesNotExist as exc:
            raise serializers.ValidationError('Voter account was not found.') from exc
        if voter.role != User.Role.VOTER:
            raise serializers.ValidationError('Only voter accounts can be assigned.')
        if not voter.is_active or not voter.is_verified or not voter.is_eligible_to_vote:
            raise serializers.ValidationError('Only active, verified, eligible voters can be assigned.')
        self.context['voter'] = voter
        return value

    def validate(self, attrs):
        election = self.context['election']
        constituency = attrs.get('constituency')
        if constituency and constituency.election_id != election.id:
            raise serializers.ValidationError({
                'constituency': 'Choose a constituency in this election.'
            })
        if self.instance and election.status not in EDITABLE_STATUSES:
            raise serializers.ValidationError(
                'Eligibility can only be changed before voting opens.'
            )
        return attrs

    def create(self, validated_data):
        return ElectionEligibility.objects.create(
            election=self.context['election'],
            voter=self.context['voter'],
            assigned_by=self.context['request'].user,
            constituency=validated_data.get('constituency'),
            is_active=validated_data.get('is_active', True),
        )


class AuditEventSerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = AuditEvent
        fields = (
            'id', 'actor', 'actor_name', 'election', 'action',
            'object_type', 'object_id', 'details', 'previous_hash',
            'event_hash', 'created_at',
        )
        read_only_fields = fields

    def get_actor_name(self, obj):
        return obj.actor.get_full_name() or obj.actor.username


class ElectionResultSerializer(serializers.ModelSerializer):
    prepared_by_name = serializers.SerializerMethodField()
    verified_by_name = serializers.SerializerMethodField()

    class Meta:
        model = ElectionResult
        fields = (
            'id', 'election', 'version', 'data', 'prepared_by',
            'prepared_by_name', 'verified_by', 'verified_by_name',
            'verified_at', 'published_at', 'created_at',
        )
        read_only_fields = fields

    def get_prepared_by_name(self, obj):
        return obj.prepared_by.get_full_name() or obj.prepared_by.username

    def get_verified_by_name(self, obj):
        if not obj.verified_by_id:
            return None
        return obj.verified_by.get_full_name() or obj.verified_by.username


class ElectionAssignmentSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(source='user.id')
    username = serializers.CharField(source='user.username', read_only=True)
    election_title = serializers.CharField(source='election.title', read_only=True)

    class Meta:
        model = ElectionAssignment
        fields = (
            'id', 'election', 'election_title', 'user_id',
            'username', 'role', 'is_active', 'created_at',
        )
        read_only_fields = (
            'id', 'election', 'election_title', 'username',
            'is_active', 'created_at',
        )

    def validate_user_id(self, value):
        try:
            user = User.objects.get(pk=value, is_active=True)
        except User.DoesNotExist as exc:
            raise serializers.ValidationError('Active account was not found.') from exc
        self.context['assigned_user'] = user
        return value

    def validate(self, attrs):
        election = self.context['election']
        if election.status not in EDITABLE_STATUSES:
            raise serializers.ValidationError(
                'Election assignments can only be changed before voting opens.'
            )
        user = self.context.get('assigned_user')
        role = attrs.get('role')
        if user and role and user.role != role:
            raise serializers.ValidationError({
                'user_id': f'The account must have the {role} role.'
            })
        return attrs

    def create(self, validated_data):
        return ElectionAssignment.objects.create(
            election=self.context['election'],
            user=self.context['assigned_user'],
            role=validated_data['role'],
            assigned_by=self.context['request'].user,
        )


class PollingStationSerializer(serializers.ModelSerializer):
    status_updated_by_name = serializers.SerializerMethodField()

    class Meta:
        model = PollingStation
        fields = (
            'id', 'election', 'constituency', 'name', 'code', 'status',
            'status_updated_by', 'status_updated_by_name', 'status_updated_at',
        )
        read_only_fields = ('status_updated_by', 'status_updated_by_name', 'status_updated_at')

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get('request')
        if request and not is_admin(request.user):
            for name in ('election', 'constituency', 'name', 'code'):
                fields[name].read_only = True
        return fields

    def get_status_updated_by_name(self, obj):
        if not obj.status_updated_by_id:
            return None
        return obj.status_updated_by.get_full_name() or obj.status_updated_by.username

    def validate(self, attrs):
        election = attrs.get('election') or (
            self.instance.election if self.instance else None
        )
        constituency = attrs.get(
            'constituency',
            self.instance.constituency if self.instance else None,
        )
        if constituency and election and constituency.election_id != election.id:
            raise serializers.ValidationError({
                'constituency': 'Choose a constituency in this election.'
            })
        return attrs


class IncidentReportSerializer(serializers.ModelSerializer):
    submitted_by_name = serializers.SerializerMethodField()
    station_name = serializers.CharField(source='station.name', read_only=True)
    assigned_to_name = serializers.SerializerMethodField()

    class Meta:
        model = IncidentReport
        fields = (
            'id', 'election', 'station', 'station_name', 'submitted_by',
            'submitted_by_name', 'assigned_to', 'assigned_to_name',
            'category', 'severity', 'description', 'status', 'resolution',
            'created_at', 'updated_at',
        )
        read_only_fields = (
            'submitted_by', 'submitted_by_name', 'station_name',
            'assigned_to_name', 'created_at', 'updated_at',
        )

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get('request')
        can_resolve = request and (
            is_staff_role(request.user) or request.user.role == User.Role.OFFICER
        )
        if not can_resolve or self.instance is None:
            for name in ('assigned_to', 'status', 'resolution'):
                fields[name].read_only = True
        return fields

    def get_submitted_by_name(self, obj):
        return obj.submitted_by.get_full_name() or obj.submitted_by.username

    def get_assigned_to_name(self, obj):
        if not obj.assigned_to_id:
            return None
        return obj.assigned_to.get_full_name() or obj.assigned_to.username

    def validate(self, attrs):
        election = attrs.get('election') or (
            self.instance.election if self.instance else None
        )
        station = attrs.get('station')
        if station and election and station.election_id != election.id:
            raise serializers.ValidationError({
                'station': 'Choose a polling station in this election.'
            })
        assigned_to = attrs.get('assigned_to')
        if assigned_to and assigned_to.role != User.Role.OFFICER:
            raise serializers.ValidationError({
                'assigned_to': 'Incidents can only be assigned to an officer account.'
            })
        if assigned_to and election and not ElectionAssignment.objects.filter(
            election=election,
            user=assigned_to,
            role=ElectionAssignment.Role.OFFICER,
            is_active=True,
        ).exists():
            raise serializers.ValidationError({
                'assigned_to': 'Assign incidents to an officer assigned to this election.'
            })
        return attrs

    def create(self, validated_data):
        return IncidentReport.objects.create(
            **validated_data,
            submitted_by=self.context['request'].user,
        )