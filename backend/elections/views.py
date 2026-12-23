from accounts.models import User
from accounts.permissions import (
    IsAdminRole, IsCandidateOrStaff, IsCandidateOwnerOrStaff,
    IsOfficerOrAdmin, is_admin, is_staff_role,
)
from rest_framework.permissions import BasePermission
from django.db import transaction
from django.db.models import Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from django.utils import timezone

from accounts.permissions import CanReviewAudit, CanVerifyResults
from .audit import record_audit_event
from .audit import verify_audit_chain
from .models import (
    AuditEvent, Candidate, Constituency, Election, ElectionEligibility,
    ElectionAssignment, ElectionResult, IncidentReport, Organization, PollingStation, Position,
)
from .serializers import (
    AuditEventSerializer, ConstituencySerializer, EDITABLE_STATUSES,
    ElectionAssignmentSerializer, ElectionEligibilitySerializer,
    CandidateSerializer, ElectionResultSerializer, ElectionSerializer, IncidentReportSerializer,
    OrganizationSerializer, PollingStationSerializer, PositionSerializer,
)
from .results_views import build_result_payload

HIDDEN_FROM_PUBLIC = (Election.Status.DRAFT, Election.Status.CANCELLED)


def assigned_election_ids(user):
    return ElectionAssignment.objects.filter(
        user=user,
        is_active=True,
    ).values_list('election_id', flat=True)


class CanViewAssignedOperations(BasePermission):
    def has_permission(self, request, view):
        return is_admin(request.user) or (
            request.user.is_authenticated
            and request.user.role in ('officer', 'observer')
        )


class CanSubmitIncident(BasePermission):
    def has_permission(self, request, view):
        if is_admin(request.user):
            return True
        election_id = request.data.get('election')
        return bool(
            request.user.is_authenticated
            and request.user.role in ('officer', 'observer')
            and election_id
            and ElectionAssignment.objects.filter(
                user=request.user,
                election_id=election_id,
                role=request.user.role,
                is_active=True,
            ).exists()
        )


class CanUpdateStation(BasePermission):
    def has_permission(self, request, view):
        return is_admin(request.user) or (
            request.user.is_authenticated and request.user.role == 'officer'
        )

    def has_object_permission(self, request, view, obj):
        return is_admin(request.user) or ElectionAssignment.objects.filter(
            election=obj.election,
            user=request.user,
            role='officer',
            is_active=True,
        ).exists()


class CanResolveIncident(BasePermission):
    def has_permission(self, request, view):
        return is_admin(request.user) or (
            request.user.is_authenticated and request.user.role == 'officer'
        )

    def has_object_permission(self, request, view, obj):
        return is_admin(request.user) or ElectionAssignment.objects.filter(
            election=obj.election,
            user=request.user,
            role='officer',
            is_active=True,
        ).exists()


class ElectionViewSet(viewsets.ModelViewSet):
    serializer_class = ElectionSerializer

    def get_queryset(self):
        queryset = Election.objects.select_related('created_by').prefetch_related(
            'positions__candidates__user'
        )
        if is_staff_role(self.request.user):
            return queryset
        queryset = queryset.exclude(status__in=HIDDEN_FROM_PUBLIC)
        if self.request.user.role == 'voter':
            queryset = queryset.filter(
                Q(eligibility_enforced=False)
                | Q(
                    eligibility_records__voter=self.request.user,
                    eligibility_records__is_active=True,
                )
            ).distinct()
        return queryset

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [IsAuthenticated()]
        if self.action in ('prepare_results', 'verify_results'):
            return [CanVerifyResults()]
        return [IsAdminRole()]

    def perform_create(self, serializer):
        election = serializer.save(created_by=self.request.user)
        record_audit_event(
            actor=self.request.user,
            action='election.created',
            object_type='election',
            object_id=election.pk,
            election=election,
            details={'environment': election.environment, 'is_simulation': election.is_simulation},
        )

    def perform_update(self, serializer):
        if serializer.instance.status not in EDITABLE_STATUSES:
            from rest_framework.exceptions import ValidationError
            raise ValidationError('An election can only be edited before voting opens.')
        election = serializer.save()
        record_audit_event(
            actor=self.request.user,
            action='election.updated',
            object_type='election',
            object_id=election.pk,
            election=election,
        )

    def perform_destroy(self, instance):
        if instance.status != Election.Status.DRAFT:
            from rest_framework.exceptions import ValidationError
            raise ValidationError('Only draft elections can be deleted. Cancel it instead.')
        record_audit_event(
            actor=self.request.user,
            action='election.deleted',
            object_type='election',
            object_id=instance.pk,
            election=instance,
        )
        instance.delete()

    def _move(self, election, allowed_from, new_status):
        if election.status not in allowed_from:
            return Response(
                {'detail': f'Cannot change an election from "{election.status}" to "{new_status}".'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        previous_status = election.status
        election.status = new_status
        election.save(update_fields=['status', 'updated_at'])
        record_audit_event(
            actor=self.request.user,
            action=f'election.{new_status}',
            object_type='election',
            object_id=election.pk,
            election=election,
            details={'previous_status': previous_status, 'new_status': new_status},
        )
        return Response(self.get_serializer(election).data)

    @action(detail=True, methods=['post'])
    def schedule(self, request, pk=None):
        return self._move(self.get_object(), (Election.Status.DRAFT,), Election.Status.SCHEDULED)

    @action(detail=True, methods=['post'], url_path='open')
    def open_voting(self, request, pk=None):
        election = self.get_object()
        positions = election.positions.all()
        if not positions.exists():
            return Response({'detail': 'Add at least one position first.'},
                            status=status.HTTP_400_BAD_REQUEST)
        for position in positions:
            if not position.candidates.filter(is_approved=True).exists():
                return Response(
                    {'detail': f'Position "{position.title}" has no approved candidates.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        return self._move(
            election,
            (Election.Status.DRAFT, Election.Status.SCHEDULED),
            Election.Status.OPEN,
        )

    @action(detail=True, methods=['post'])
    def close(self, request, pk=None):
        return self._move(self.get_object(), (Election.Status.OPEN,), Election.Status.CLOSED)

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def publish(self, request, pk=None):
        election = self.get_object()
        election = Election.objects.select_for_update().get(pk=election.pk)
        if election.require_result_verification:
            if election.status != Election.Status.VERIFIED:
                return Response(
                    {'detail': 'Results must be independently verified before publication.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            result = election.result_versions.filter(verified_at__isnull=False).first()
            if result is None:
                return Response(
                    {'detail': 'No verified result snapshot is available.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if request.user.pk in (election.created_by_id, result.verified_by_id):
                return Response(
                    {'detail': 'The election creator and results verifier cannot publish these results.'},
                    status=status.HTTP_403_FORBIDDEN,
                )
            result.data['status'] = Election.Status.PUBLISHED
            result.published_at = timezone.now()
            result.save(update_fields=['data', 'published_at'])
            return self._move(
                election,
                (Election.Status.VERIFIED,),
                Election.Status.PUBLISHED,
            )
        return self._move(election, (Election.Status.CLOSED,), Election.Status.PUBLISHED)

    @action(detail=True, methods=['post'], url_path='prepare-results')
    @transaction.atomic
    def prepare_results(self, request, pk=None):
        election = self.get_object()
        election = Election.objects.select_for_update().get(pk=election.pk)
        if not election.require_result_verification:
            return Response(
                {'detail': 'This election does not require result verification.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if election.status not in (Election.Status.CLOSED, Election.Status.TALLYING):
            return Response(
                {'detail': 'Results can only be prepared after voting closes.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        latest = election.result_versions.first()
        version = (latest.version + 1) if latest else 1
        snapshot = build_result_payload(election)
        snapshot['result_version'] = version
        result = ElectionResult.objects.create(
            election=election,
            version=version,
            data=snapshot,
            prepared_by=request.user,
        )
        if election.status != Election.Status.TALLYING:
            election.status = Election.Status.TALLYING
            election.save(update_fields=['status', 'updated_at'])
        record_audit_event(
            actor=request.user,
            action='election.results_prepared',
            object_type='election_result',
            object_id=result.pk,
            election=election,
            details={'version': result.version},
        )
        return Response({
            'election': self.get_serializer(election).data,
            'result': ElectionResultSerializer(result).data,
        }, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], url_path='verify-results')
    @transaction.atomic
    def verify_results(self, request, pk=None):
        election = self.get_object()
        election = Election.objects.select_for_update().get(pk=election.pk)
        if election.status != Election.Status.TALLYING:
            return Response(
                {'detail': 'Results must be prepared before they can be verified.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        result = election.result_versions.filter(verified_at__isnull=True).first()
        if result is None:
            return Response(
                {'detail': 'No unverified result snapshot is available.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if request.user.pk in (election.created_by_id, result.prepared_by_id):
            return Response(
                {'detail': 'The election creator and results preparer cannot verify these results.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        result.verified_by = request.user
        result.verified_at = timezone.now()
        result.data['status'] = Election.Status.VERIFIED
        result.save(update_fields=['verified_by', 'verified_at', 'data'])
        election.status = Election.Status.VERIFIED
        election.save(update_fields=['status', 'updated_at'])
        record_audit_event(
            actor=request.user,
            action='election.results_verified',
            object_type='election_result',
            object_id=result.pk,
            election=election,
            details={'version': result.version},
        )
        return Response({
            'election': self.get_serializer(election).data,
            'result': ElectionResultSerializer(result).data,
        })

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def archive(self, request, pk=None):
        election = self.get_object()
        election = Election.objects.select_for_update().get(pk=election.pk)
        response = self._move(
            election,
            (Election.Status.PUBLISHED,),
            Election.Status.ARCHIVED,
        )
        if response.status_code == status.HTTP_200_OK:
            result = election.result_versions.filter(published_at__isnull=False).first()
            if result:
                result.data['status'] = Election.Status.ARCHIVED
                result.save(update_fields=['data'])
        return response

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        return self._move(
            self.get_object(),
            (Election.Status.DRAFT, Election.Status.SCHEDULED, Election.Status.OPEN),
            Election.Status.CANCELLED,
        )

    @action(detail=True, methods=['get', 'post', 'delete'])
    def eligibility(self, request, pk=None):
        election = self.get_object()
        if request.method == 'GET':
            records = election.eligibility_records.select_related(
                'voter', 'constituency'
            ).filter(is_active=True)
            return Response(ElectionEligibilitySerializer(records, many=True).data)

        if election.status not in EDITABLE_STATUSES:
            return Response(
                {'detail': 'Eligibility can only be changed before voting opens.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if request.method == 'DELETE':
            voter_id = request.data.get('voter_id') or request.query_params.get('voter_id')
            try:
                record = election.eligibility_records.get(
                    voter_id=voter_id,
                    is_active=True,
                )
            except (ElectionEligibility.DoesNotExist, ValueError):
                return Response(
                    {'detail': 'Active eligibility record not found.'},
                    status=status.HTTP_404_NOT_FOUND,
                )
            record.is_active = False
            record.save(update_fields=['is_active', 'updated_at'])
            record_audit_event(
                actor=request.user,
                action='eligibility.revoked',
                object_type='election_eligibility',
                object_id=record.pk,
                election=election,
            )
            return Response(status=status.HTTP_204_NO_CONTENT)

        serializer = ElectionEligibilitySerializer(
            data=request.data,
            context={'request': request, 'election': election},
        )
        serializer.is_valid(raise_exception=True)
        voter = serializer.context['voter']
        record = election.eligibility_records.filter(voter=voter).first()
        if record and record.is_active:
            return Response(
                {'detail': 'This voter is already on the election register.'},
                status=status.HTTP_409_CONFLICT,
            )
        if record:
            record.is_active = True
            record.constituency = serializer.validated_data.get('constituency')
            record.assigned_by = request.user
            record.save(update_fields=[
                'is_active', 'constituency', 'assigned_by', 'updated_at',
            ])
            created = False
        else:
            record = serializer.save()
            created = True
        record_audit_event(
            actor=request.user,
            action='eligibility.assigned',
            object_type='election_eligibility',
            object_id=record.pk,
            election=election,
            details={'voter_id': voter.pk, 'created': created},
        )
        return Response(
            ElectionEligibilitySerializer(record).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @action(detail=True, methods=['get', 'post', 'delete'])
    def assignments(self, request, pk=None):
        election = self.get_object()
        if request.method == 'GET':
            records = election.assignments.select_related('user').filter(is_active=True)
            return Response(ElectionAssignmentSerializer(records, many=True).data)
        if election.status not in EDITABLE_STATUSES:
            return Response(
                {'detail': 'Assignments can only be changed before voting opens.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if request.method == 'DELETE':
            user_id = request.data.get('user_id') or request.query_params.get('user_id')
            role = request.data.get('role') or request.query_params.get('role')
            record = election.assignments.filter(
                user_id=user_id,
                role=role,
                is_active=True,
            ).first()
            if not record:
                return Response(
                    {'detail': 'Active election assignment not found.'},
                    status=status.HTTP_404_NOT_FOUND,
                )
            record.is_active = False
            record.save(update_fields=['is_active'])
            record_audit_event(
                actor=request.user,
                action='assignment.revoked',
                object_type='election_assignment',
                object_id=record.pk,
                election=election,
            )
            return Response(status=status.HTTP_204_NO_CONTENT)

        serializer = ElectionAssignmentSerializer(
            data=request.data,
            context={'request': request, 'election': election},
        )
        serializer.is_valid(raise_exception=True)
        user = serializer.context['assigned_user']
        role = serializer.validated_data['role']
        record = election.assignments.filter(user=user, role=role).first()
        if record and record.is_active:
            return Response(
                {'detail': 'This user is already assigned to the election.'},
                status=status.HTTP_409_CONFLICT,
            )
        if record:
            record.is_active = True
            record.assigned_by = request.user
            record.save(update_fields=['is_active', 'assigned_by'])
            created = False
        else:
            record = serializer.save()
            created = True
        record_audit_event(
            actor=request.user,
            action='assignment.created' if created else 'assignment.restored',
            object_type='election_assignment',
            object_id=record.pk,
            election=election,
            details={'user_id': user.pk, 'role': role},
        )
        return Response(
            ElectionAssignmentSerializer(record).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class PositionViewSet(viewsets.ModelViewSet):
    serializer_class = PositionSerializer

    def get_queryset(self):
        queryset = Position.objects.select_related('election').prefetch_related('candidates__user')
        election_id = self.request.query_params.get('election')
        if election_id:
            queryset = queryset.filter(election_id=election_id)
        if not is_staff_role(self.request.user):
            queryset = queryset.exclude(election__status__in=HIDDEN_FROM_PUBLIC)
        return queryset

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [IsAuthenticated()]
        return [IsAdminRole()]

    def perform_create(self, serializer):
        constituency = serializer.validated_data.get('constituency')
        position = serializer.save()
        record_audit_event(
            actor=self.request.user,
            action='position.created',
            object_type='position',
            object_id=position.pk,
            election=position.election,
            details={'constituency_id': constituency.pk if constituency else None},
        )

    def perform_update(self, serializer):
        position = serializer.save()
        record_audit_event(
            actor=self.request.user,
            action='position.updated',
            object_type='position',
            object_id=position.pk,
            election=position.election,
        )

    def perform_destroy(self, instance):
        election = instance.election
        position_id = instance.pk
        instance.delete()
        record_audit_event(
            actor=self.request.user,
            action='position.deleted',
            object_type='position',
            object_id=position_id,
            election=election,
        )


class CandidateViewSet(viewsets.ModelViewSet):
    serializer_class = CandidateSerializer

    def get_queryset(self):
        queryset = Candidate.objects.select_related('user', 'position__election')
        position_id = self.request.query_params.get('position')
        if position_id:
            queryset = queryset.filter(position_id=position_id)
        if self.request.user.role == User.Role.CANDIDATE:
            queryset = queryset.filter(user=self.request.user)
        elif not is_staff_role(self.request.user):
            queryset = queryset.filter(is_approved=True).exclude(
                position__election__status__in=HIDDEN_FROM_PUBLIC
            )
        return queryset

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [IsAuthenticated()]
        if self.action == 'create':
            return [IsCandidateOrStaff()]
        if self.action in ('update', 'partial_update', 'destroy'):
            return [IsCandidateOwnerOrStaff()]
        return [IsOfficerOrAdmin()]

    def perform_create(self, serializer):
        if self.request.user.role == User.Role.CANDIDATE:
            candidate = serializer.save(user=self.request.user)
        else:
            candidate = serializer.save()
        record_audit_event(
            actor=self.request.user,
            action='candidate.created',
            object_type='candidate',
            object_id=candidate.pk,
            election=candidate.position.election,
        )

    def perform_update(self, serializer):
        candidate = serializer.save()
        if self.request.user.role == User.Role.CANDIDATE:
            candidate.is_approved = False
            candidate.application_status = Candidate.ApplicationStatus.PENDING
            candidate.review_reason = ''
            candidate.reviewed_by = None
            candidate.reviewed_at = None
            candidate.save(update_fields=[
                'is_approved', 'application_status', 'review_reason',
                'reviewed_by', 'reviewed_at',
            ])
        record_audit_event(
            actor=self.request.user,
            action='candidate.updated',
            object_type='candidate',
            object_id=candidate.pk,
            election=candidate.position.election,
        )

    def perform_destroy(self, instance):
        election = instance.position.election
        candidate_id = instance.pk
        instance.delete()
        record_audit_event(
            actor=self.request.user,
            action='candidate.deleted',
            object_type='candidate',
            object_id=candidate_id,
            election=election,
        )

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        candidate = self.get_object()
        if candidate.position.election.status not in EDITABLE_STATUSES:
            return Response({'detail': 'Candidates can only be approved before voting opens.'},
                            status=status.HTTP_400_BAD_REQUEST)
        if not candidate.user.is_verified:
            return Response(
                {'detail': 'Verify the candidate account before approving the application.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        reason = str(request.data.get('reason', '')).strip()
        if not reason:
            return Response(
                {'reason': 'Provide a reason for approving this application.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        candidate.is_approved = True
        candidate.application_status = Candidate.ApplicationStatus.APPROVED
        candidate.review_reason = reason
        candidate.reviewed_by = request.user
        candidate.reviewed_at = timezone.now()
        candidate.save(update_fields=[
            'is_approved', 'application_status', 'review_reason',
            'reviewed_by', 'reviewed_at',
        ])
        record_audit_event(
            actor=request.user,
            action='candidate.approved',
            object_type='candidate',
            object_id=candidate.pk,
            election=candidate.position.election,
            details={'reason': reason},
        )
        return Response(self.get_serializer(candidate).data)

    @action(detail=True, methods=['post'])
    def reject(self, request, pk=None):
        candidate = self.get_object()
        if candidate.position.election.status not in EDITABLE_STATUSES:
            return Response({'detail': 'Candidates can only be changed before voting opens.'},
                            status=status.HTTP_400_BAD_REQUEST)
        reason = str(request.data.get('reason', '')).strip()
        if not reason:
            return Response(
                {'reason': 'Provide a reason for rejecting this application.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        candidate.is_approved = False
        candidate.application_status = Candidate.ApplicationStatus.REJECTED
        candidate.review_reason = reason
        candidate.reviewed_by = request.user
        candidate.reviewed_at = timezone.now()
        candidate.save(update_fields=[
            'is_approved', 'application_status', 'review_reason',
            'reviewed_by', 'reviewed_at',
        ])
        record_audit_event(
            actor=request.user,
            action='candidate.rejected',
            object_type='candidate',
            object_id=candidate.pk,
            election=candidate.position.election,
            details={'reason': reason},
        )
        return Response(self.get_serializer(candidate).data)


class OrganizationViewSet(viewsets.ModelViewSet):
    queryset = Organization.objects.all()
    serializer_class = OrganizationSerializer
    permission_classes = [IsAdminRole]


class ConstituencyViewSet(viewsets.ModelViewSet):
    serializer_class = ConstituencySerializer

    def get_queryset(self):
        queryset = Constituency.objects.select_related('election')
        election_id = self.request.query_params.get('election')
        if election_id:
            queryset = queryset.filter(election_id=election_id)
        if not is_staff_role(self.request.user):
            queryset = queryset.exclude(election__status__in=HIDDEN_FROM_PUBLIC)
            if self.request.user.role == 'voter':
                queryset = queryset.filter(
                    Q(election__eligibility_enforced=False)
                    | Q(
                        election__eligibility_records__voter=self.request.user,
                        election__eligibility_records__is_active=True,
                    )
                ).filter(
                    Q(constituency__isnull=True)
                    | Q(constituency__eligible_voters__voter=self.request.user)
                ).distinct()
        return queryset

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [IsAuthenticated()]
        return [IsAdminRole()]

    def perform_create(self, serializer):
        constituency = serializer.save()
        record_audit_event(
            actor=self.request.user,
            action='constituency.created',
            object_type='constituency',
            object_id=constituency.pk,
            election=constituency.election,
        )

    def perform_update(self, serializer):
        constituency = serializer.save()
        record_audit_event(
            actor=self.request.user,
            action='constituency.updated',
            object_type='constituency',
            object_id=constituency.pk,
            election=constituency.election,
        )

    def perform_destroy(self, instance):
        election = instance.election
        constituency_id = instance.pk
        instance.delete()
        record_audit_event(
            actor=self.request.user,
            action='constituency.deleted',
            object_type='constituency',
            object_id=constituency_id,
            election=election,
        )


class AuditEventViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AuditEventSerializer
    permission_classes = [CanReviewAudit]

    def get_queryset(self):
        queryset = AuditEvent.objects.select_related('actor', 'election')
        election_id = self.request.query_params.get('election')
        if election_id:
            queryset = queryset.filter(election_id=election_id)
        return queryset

    @action(detail=False, methods=['get'])
    def integrity(self, request):
        return Response(verify_audit_chain())


class MyAssignmentsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        assignments = ElectionAssignment.objects.select_related(
            'election', 'user'
        ).filter(user=request.user, is_active=True)
        return Response(ElectionAssignmentSerializer(assignments, many=True).data)


class PollingStationViewSet(viewsets.ModelViewSet):
    serializer_class = PollingStationSerializer

    def get_queryset(self):
        queryset = PollingStation.objects.select_related(
            'election', 'constituency', 'status_updated_by'
        )
        election_id = self.request.query_params.get('election')
        if election_id:
            queryset = queryset.filter(election_id=election_id)
        if is_admin(self.request.user):
            return queryset
        if self.request.user.role not in ('officer', 'observer'):
            return queryset.none()
        return queryset.filter(election_id__in=assigned_election_ids(self.request.user))

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [CanViewAssignedOperations()]
        if self.action in ('create', 'destroy'):
            return [IsAdminRole()]
        return [CanUpdateStation()]

    def perform_create(self, serializer):
        station = serializer.save(status_updated_by=self.request.user)
        record_audit_event(
            actor=self.request.user,
            action='polling_station.created',
            object_type='polling_station',
            object_id=station.pk,
            election=station.election,
        )

    def perform_update(self, serializer):
        station = serializer.save(status_updated_by=self.request.user)
        record_audit_event(
            actor=self.request.user,
            action='polling_station.status_updated',
            object_type='polling_station',
            object_id=station.pk,
            election=station.election,
            details={'status': station.status},
        )

    def perform_destroy(self, instance):
        election = instance.election
        station_id = instance.pk
        instance.delete()
        record_audit_event(
            actor=self.request.user,
            action='polling_station.deleted',
            object_type='polling_station',
            object_id=station_id,
            election=election,
        )


class IncidentReportViewSet(viewsets.ModelViewSet):
    serializer_class = IncidentReportSerializer

    def get_queryset(self):
        queryset = IncidentReport.objects.select_related(
            'election', 'station', 'submitted_by', 'assigned_to'
        )
        if is_admin(self.request.user):
            return queryset
        if self.request.user.role not in ('officer', 'observer'):
            return queryset.none()
        return queryset.filter(election_id__in=assigned_election_ids(self.request.user))

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [CanViewAssignedOperations()]
        if self.action == 'create':
            return [CanSubmitIncident()]
        if self.action in ('update', 'partial_update'):
            return [CanResolveIncident()]
        return [IsAdminRole()]

    def perform_create(self, serializer):
        report = serializer.save()
        record_audit_event(
            actor=self.request.user,
            action='incident.created',
            object_type='incident_report',
            object_id=report.pk,
            election=report.election,
            details={'severity': report.severity, 'category': report.category},
        )

    def perform_update(self, serializer):
        report = serializer.save()
        record_audit_event(
            actor=self.request.user,
            action='incident.updated',
            object_type='incident_report',
            object_id=report.pk,
            election=report.election,
            details={'status': report.status},
        )