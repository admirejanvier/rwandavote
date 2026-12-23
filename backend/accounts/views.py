import hmac
import secrets
import smtplib

from django.conf import settings
from django.contrib.auth import authenticate
from django.core.mail import send_mail
from django.core.mail.message import BadHeaderError
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac
from rest_framework import serializers
from rest_framework import generics, status
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework_simplejwt.tokens import RefreshToken

from .models import LoginChallenge, User
from .geography import geography_payload
from .serializers import LogoutSerializer, RegisterSerializer, UserSerializer


class AuthRateThrottle(AnonRateThrottle):
    """Stricter limit on register/login to slow down brute-force attempts."""
    rate = '20/hour'


class GeographyView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(geography_payload())


def otp_digest(code):
    return salted_hmac(
        'accounts.login_challenge',
        code,
        secret=settings.SECRET_KEY,
        algorithm='sha256',
    ).hexdigest()


def masked_email(email):
    local, separator, domain = email.partition('@')
    if not separator:
        return 'your registered email'
    return f'{local[:1]}{"*" * max(len(local) - 1, 1)}@{domain}'


class LoginChallengeSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        user = authenticate(
            request=self.context.get('request'),
            username=attrs['username'],
            password=attrs['password'],
        )
        if not user or not user.is_active:
            raise AuthenticationFailed('No active account found with the given credentials.')

        code = f'{secrets.randbelow(1_000_000):06d}'
        challenge = LoginChallenge.objects.create(
            user=user,
            code_digest=otp_digest(code),
            expires_at=LoginChallenge.expiry_time(),
        )
        try:
            send_mail(
                'Your RwandaVote sign-in code',
                f'Your sign-in code is {code}. It expires in 5 minutes. Do not share it.',
                settings.DEFAULT_FROM_EMAIL,
                [user.email],
                fail_silently=False,
            )
        except (BadHeaderError, OSError, smtplib.SMTPException):
            challenge.delete()
            raise

        response_data = {
            'mfa_required': True,
            'challenge_id': str(challenge.pk),
            'destination': masked_email(user.email),
        }
        if (
            settings.DEBUG
            and settings.EMAIL_BACKEND == 'django.core.mail.backends.console.EmailBackend'
        ):
            response_data['development_code'] = code
        return response_data


class LoginView(TokenObtainPairView):
    serializer_class = LoginChallengeSerializer
    throttle_classes = [AuthRateThrottle]
    permission_classes = [AllowAny]


class VerifyLoginOTPView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [AuthRateThrottle]

    def post(self, request):
        challenge_id = request.data.get('challenge_id')
        code = str(request.data.get('code', '')).strip()
        if not challenge_id or len(code) != 6 or not code.isdigit():
            return Response(
                {'detail': 'Enter the six-digit sign-in code.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            challenge = LoginChallenge.objects.select_for_update().select_related(
                'user'
            ).filter(pk=challenge_id).first()
            if (
                challenge is None
                or challenge.consumed_at is not None
                or challenge.expires_at <= timezone.now()
            ):
                return Response(
                    {'detail': 'This sign-in challenge is invalid or expired. Please log in again.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if challenge.attempts >= 5:
                return Response(
                    {'detail': 'Too many code attempts. Please log in again.'},
                    status=status.HTTP_429_TOO_MANY_REQUESTS,
                )
            if not hmac.compare_digest(challenge.code_digest, otp_digest(code)):
                challenge.attempts += 1
                challenge.save(update_fields=['attempts'])
                return Response(
                    {'code': 'The sign-in code is incorrect.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            challenge.consumed_at = timezone.now()
            challenge.save(update_fields=['consumed_at'])
            refresh = RefreshToken.for_user(challenge.user)
            return Response({
                'refresh': str(refresh),
                'access': str(refresh.access_token),
            })


class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]
    throttle_classes = [AuthRateThrottle]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        account_type = serializer.validated_data.get('account_type', User.Role.VOTER)
        message = (
            'Registration successful. An officer must verify your identity before you can vote.'
            if account_type == User.Role.VOTER
            else 'Registration successful. An officer must verify your identity before your candidate application can be approved.'
        )
        return Response(
            {
                'message': message,
                'user': UserSerializer(user).data,
            },
            status=status.HTTP_201_CREATED,
        )


class MeView(generics.RetrieveAPIView):
    """Returns the currently logged-in user."""
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            RefreshToken(serializer.validated_data['refresh']).blacklist()
        except TokenError:
            return Response({'detail': 'Invalid or expired token.'}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_205_RESET_CONTENT)