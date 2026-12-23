from datetime import date
from zoneinfo import ZoneInfo

from accounts.geography import (
    DISTRICTS_BY_PROVINCE,
    PROVINCES,
    scope_user_queryset,
)
from accounts.models import User
from accounts.permissions import IsAdminRole, is_staff_role
from django.db.models import Count
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Candidate, Election, PollingStation, VoteRecord


class ElectionTurnoutView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        election = get_object_or_404(Election, pk=pk)
        can_view_early = (
            is_staff_role(request.user)
            or request.user.role == User.Role.RESULTS_OFFICER
        )
        staff_visible_statuses = (
            Election.Status.OPEN,
            Election.Status.CLOSED,
            Election.Status.TALLYING,
            Election.Status.VERIFIED,
            Election.Status.PUBLISHED,
            Election.Status.ARCHIVED,
        )
        if can_view_early:
            visible = staff_visible_statuses
        else:
            visible = (Election.Status.PUBLISHED,)
        if election.status not in visible:
            return Response(
                {'detail': 'Turnout is not available for this election yet.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        registered = User.objects.filter(
            role=User.Role.VOTER,
            is_verified=True,
            is_active=True,
        )
        registered = scope_user_queryset(registered, election)
        if election.eligibility_enforced:
            registered = registered.filter(
                pk__in=election.eligibility_records.filter(
                    is_active=True,
                ).values('voter_id')
            )

        votes = VoteRecord.objects.filter(position__election=election)
        scoped_votes = votes.filter(voter__in=registered)
        registered_voters = registered.count()
        voters_who_voted = scoped_votes.values('voter_id').distinct().count()
        daily = (
            scoped_votes
            .annotate(local_date=TruncDate('voted_at', tzinfo=ZoneInfo('Africa/Kigali')))
            .values('local_date')
            .annotate(voters=Count('voter_id', distinct=True))
            .order_by('local_date')
        )

        province_registered = dict(
            registered.values('province')
            .annotate(count=Count('id'))
            .values_list('province', 'count')
        )
        province_voted = dict(
            scoped_votes.values('voter__province')
            .annotate(count=Count('voter_id', distinct=True))
            .values_list('voter__province', 'count')
        )
        provinces = [
            {
                'code': code,
                'registered': province_registered.get(code, 0),
                'voted': province_voted.get(code, 0),
            }
            for code, _ in PROVINCES
        ]

        district_registered = dict(
            registered.values('district')
            .annotate(count=Count('id'))
            .values_list('district', 'count')
        )
        district_voted = dict(
            scoped_votes.values('voter__district')
            .annotate(count=Count('voter_id', distinct=True))
            .values_list('voter__district', 'count')
        )
        suppress_small_counts = election.status in (
            Election.Status.PUBLISHED,
            Election.Status.ARCHIVED,
        )
        districts = []
        for province, district_codes in DISTRICTS_BY_PROVINCE.items():
            for code in district_codes:
                voted = district_voted.get(code, 0)
                suppressed = suppress_small_counts and voted < 10
                districts.append({
                    'code': code,
                    'province': province,
                    'registered': None if suppressed else district_registered.get(code, 0),
                    'voted': None if suppressed else voted,
                })

        return Response({
            'registered_voters': registered_voters,
            'voters_who_voted': voters_who_voted,
            'daily': [
                {'date': row['local_date'].isoformat(), 'voters': row['voters']}
                for row in daily
            ],
            'provinces': provinces,
            'districts': districts,
        })


class AdminDashboardSummaryView(APIView):
    permission_classes = [IsAdminRole]

    def get(self, request):
        elections = Election.objects.all()
        today = date.today()
        try:
            eligible_birth_date = today.replace(year=today.year - 18)
        except ValueError:
            eligible_birth_date = date(today.year - 18, 2, 28)
        eligible_voters = User.objects.filter(
            role=User.Role.VOTER,
            is_verified=True,
            is_active=True,
            date_of_birth__lte=eligible_birth_date,
        )
        return Response({
            'total_elections': elections.count(),
            'active_elections': elections.filter(status=Election.Status.OPEN).count(),
            'upcoming_elections': elections.filter(
                status__in=(Election.Status.DRAFT, Election.Status.SCHEDULED)
            ).count(),
            'published_elections': elections.filter(
                status__in=(Election.Status.PUBLISHED, Election.Status.ARCHIVED)
            ).count(),
            'registered_voters': User.objects.filter(
                role=User.Role.VOTER,
                is_verified=True,
                is_active=True,
            ).count(),
            'eligible_voters': eligible_voters.count(),
            'participating_voters': VoteRecord.objects.values('voter_id').distinct().count(),
            'pending_voters': User.objects.filter(
                role=User.Role.VOTER,
                is_verified=False,
                is_active=True,
            ).count(),
            'pending_candidates': Candidate.objects.filter(
                application_status=Candidate.ApplicationStatus.PENDING,
            ).count(),
            'stations': PollingStation.objects.count(),
            'votes_cast': VoteRecord.objects.count(),
        })
