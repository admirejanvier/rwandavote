from django.db import IntegrityError, transaction
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.geography import election_contains_voter
from .models import Ballot, Candidate, Position, VoteRecord


class CastVoteSerializer(serializers.Serializer):
    position = serializers.PrimaryKeyRelatedField(queryset=Position.objects.select_related('election'))
    candidate = serializers.PrimaryKeyRelatedField(queryset=Candidate.objects.all())


class CastVoteView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = CastVoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        position = serializer.validated_data['position']
        candidate = serializer.validated_data['candidate']
        user = request.user

        if not election_contains_voter(position.election, user):
            return Response(
                {'detail': 'This election is outside your registered province or district.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        if not position.election.is_user_eligible(user, position):
            return Response(
                {'detail': 'You are not eligible to vote in this election or constituency.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        if not position.election.is_voting_open:
            return Response({'detail': 'Voting is not open for this election.'},
                            status=status.HTTP_400_BAD_REQUEST)

        if candidate.position_id != position.id or not candidate.is_approved:
            return Response({'detail': 'Invalid candidate for this position.'},
                            status=status.HTTP_400_BAD_REQUEST)

        try:
            # Both rows are saved together, or neither is.
            with transaction.atomic():
                VoteRecord.objects.create(voter=user, position=position)
                Ballot.objects.create(position=position, candidate=candidate)
        except IntegrityError:
            return Response({'detail': 'You have already voted for this position.'},
                            status=status.HTTP_409_CONFLICT)

        return Response({'detail': 'Your vote has been recorded.'}, status=status.HTTP_201_CREATED)


class VoteStatusView(APIView):
    """Which positions the logged-in voter has already voted for (never WHO they chose)."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        records = VoteRecord.objects.filter(voter=request.user)
        election_id = request.query_params.get('election')
        if election_id:
            records = records.filter(position__election_id=election_id)
        return Response({'voted_positions': list(records.values_list('position_id', flat=True))})