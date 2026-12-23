from django.shortcuts import get_object_or_404
from django.db import transaction
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import User
from .permissions import IsOfficerOrAdmin
from .serializers import UserSerializer
from elections.audit import record_audit_event


class PendingAccountsView(generics.ListAPIView):
    """Voters and candidates waiting for identity verification."""
    serializer_class = UserSerializer
    permission_classes = [IsOfficerOrAdmin]

    def get_queryset(self):
        return User.objects.filter(
            role__in=(User.Role.VOTER, User.Role.CANDIDATE),
            is_verified=False,
            is_active=True,
        ).order_by('created_at')


class VerifyAccountView(APIView):
    permission_classes = [IsOfficerOrAdmin]

    @transaction.atomic
    def post(self, request, pk):
        account = get_object_or_404(
            User.objects.select_for_update(),
            pk=pk,
            role__in=(User.Role.VOTER, User.Role.CANDIDATE),
        )
        if account.pk == request.user.pk:
            return Response(
                {'detail': 'You cannot verify your own account.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if account.is_verified:
            return Response({'detail': 'This account is already verified.'},
                            status=status.HTTP_400_BAD_REQUEST)
        account.is_verified = True
        account.save(update_fields=['is_verified', 'updated_at'])
        record_audit_event(
            actor=request.user,
            action='account.identity_verified',
            object_type='user',
            object_id=account.pk,
            details={'role': account.role},
        )
        return Response(UserSerializer(account).data)