import csv

from accounts.models import User
from accounts.permissions import CanVerifyResults, is_staff_role
from accounts.geography import scope_user_queryset
from django.db.models import Count
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils.text import slugify
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Election


def csv_safe(value):
    if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r')):
        return "'" + value
    return value


def build_result_payload(election):
    eligible_voters = User.objects.filter(
        role=User.Role.VOTER,
        is_verified=True,
        is_active=True,
    )
    eligible_voters = scope_user_queryset(eligible_voters, election)
    if election.eligibility_enforced:
        eligible_voter_ids = eligible_voters.values('id')
        eligible_records = election.eligibility_records.filter(
            is_active=True,
            voter_id__in=eligible_voter_ids,
        )
        eligible_voters_count = eligible_records.values('voter_id').distinct().count()
    else:
        eligible_records = None
        eligible_voters_count = eligible_voters.count()

    positions = []
    for position in election.positions.all():
        if eligible_records is not None:
            position_records = eligible_records
            if position.constituency_id:
                position_records = position_records.filter(
                    constituency=position.constituency,
                )
            position_eligible_voters = position_records.values('voter_id').distinct().count()
        else:
            position_eligible_voters = eligible_voters_count
        candidates = (
            position.candidates.filter(is_approved=True)
            .select_related('user')
            .annotate(votes=Count('ballots'))
            .order_by('-votes', 'user__last_name')
        )
        total = sum(candidate.votes for candidate in candidates)
        positions.append({
            'position_id': position.id,
            'position': position.title,
            'eligible_voters': position_eligible_voters,
            'total_votes': total,
            'turnout_percent': (
                round(total / position_eligible_voters * 100, 1)
                if position_eligible_voters else 0
            ),
            'candidates': [
                {
                    'candidate_id': candidate.id,
                    'name': candidate.user.get_full_name() or candidate.user.username,
                    'votes': candidate.votes,
                    'percent': round(candidate.votes / total * 100, 1) if total else 0,
                }
                for candidate in candidates
            ],
        })

    return {
        'election_id': election.id,
        'title': election.title,
        'status': election.status,
        'require_result_verification': election.require_result_verification,
        'eligible_voters': eligible_voters_count,
        'positions': positions,
    }


class ElectionResultsView(APIView):
    """Public results are available after publication; authorized staff can view earlier."""
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        election = get_object_or_404(Election, pk=pk)

        if is_staff_role(request.user) or request.user.role == User.Role.RESULTS_OFFICER:
            visible = (
                Election.Status.CLOSED,
                Election.Status.TALLYING,
                Election.Status.VERIFIED,
                Election.Status.PUBLISHED,
                Election.Status.ARCHIVED,
            )
        else:
            visible = (Election.Status.PUBLISHED, Election.Status.ARCHIVED)

        if election.status not in visible:
            return Response({'detail': 'Results are not available yet.'},
                            status=status.HTTP_403_FORBIDDEN)

        if election.require_result_verification:
            if election.status in (
                Election.Status.VERIFIED,
                Election.Status.PUBLISHED,
                Election.Status.ARCHIVED,
            ):
                result = election.result_versions.filter(verified_at__isnull=False).first()
                if result is None:
                    return Response(
                        {'detail': 'The verified result snapshot is unavailable.'},
                        status=status.HTTP_409_CONFLICT,
                    )
                return Response(result.data)
            if election.status == Election.Status.TALLYING:
                result = election.result_versions.first()
                if result is None:
                    return Response(
                        {'detail': 'The prepared result snapshot is unavailable.'},
                        status=status.HTTP_409_CONFLICT,
                    )
                payload = result.data.copy()
                payload['status'] = Election.Status.TALLYING
                return Response(payload)
        return Response(build_result_payload(election))


class ElectionResultsExportView(APIView):
    permission_classes = [CanVerifyResults]

    def get(self, request, pk):
        election = get_object_or_404(Election, pk=pk)
        if election.status not in (
            Election.Status.CLOSED,
            Election.Status.TALLYING,
            Election.Status.VERIFIED,
            Election.Status.PUBLISHED,
            Election.Status.ARCHIVED,
        ):
            return Response(
                {'detail': 'Results can only be exported after voting closes.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        payload = build_result_payload(election)
        if election.require_result_verification:
            if election.status in (
                Election.Status.VERIFIED,
                Election.Status.PUBLISHED,
                Election.Status.ARCHIVED,
            ):
                result = election.result_versions.filter(verified_at__isnull=False).first()
                if result is None:
                    return Response(
                        {'detail': 'The verified result snapshot is unavailable.'},
                        status=status.HTTP_409_CONFLICT,
                    )
                payload = result.data
            elif election.status == Election.Status.TALLYING:
                result = election.result_versions.first()
                if result is None:
                    return Response(
                        {'detail': 'The prepared result snapshot is unavailable.'},
                        status=status.HTTP_409_CONFLICT,
                    )
                payload = result.data.copy()
                payload['status'] = Election.Status.TALLYING

        response = HttpResponse(content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = (
            f'attachment; filename="{slugify(election.title) or "election"}-results.csv"'
        )
        writer = csv.writer(response)
        writer.writerow([
            'Election', 'Status', 'Position', 'Candidate', 'Votes',
            'Vote share (%)', 'Eligible voters', 'Turnout (%)',
        ])
        for position in payload['positions']:
            for candidate in position['candidates']:
                writer.writerow([
                    csv_safe(payload['title']),
                    csv_safe(payload['status']),
                    csv_safe(position['position']),
                    csv_safe(candidate['name']),
                    candidate['votes'],
                    candidate['percent'],
                    position['eligible_voters'],
                    position['turnout_percent'],
                ])
        return response