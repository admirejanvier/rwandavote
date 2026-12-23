from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from .geography import district_belongs_to_province
from .models import User, MINIMUM_VOTING_AGE


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, validators=[validate_password])
    password_confirm = serializers.CharField(write_only=True)
    account_type = serializers.ChoiceField(
        choices=(User.Role.VOTER, User.Role.CANDIDATE),
        default=User.Role.VOTER,
        write_only=True,
    )

    class Meta:
        model = User
        fields = (
            'username', 'email', 'password', 'password_confirm', 'account_type',
            'first_name', 'last_name', 'national_id',
            'phone_number', 'date_of_birth', 'province', 'district',
        )
        extra_kwargs = {
            'first_name': {'required': True},
            'last_name': {'required': True},
            'national_id': {'required': True},
            'date_of_birth': {'required': True},
            'province': {'required': True},
            'district': {'required': True},
        }

    def validate_email(self, value):
        value = value.lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError('A user with this email already exists.')
        return value

    def validate(self, attrs):
        if attrs['password'] != attrs.pop('password_confirm'):
            raise serializers.ValidationError({'password_confirm': 'Passwords do not match.'})

        dob = attrs['date_of_birth']
        if not district_belongs_to_province(attrs['district'], attrs['province']):
            raise serializers.ValidationError({
                'district': 'Choose a district in the selected province.'
            })
        from datetime import date
        today = date.today()
        age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
        if age < MINIMUM_VOTING_AGE:
            raise serializers.ValidationError(
                {'date_of_birth': f'You must be at least {MINIMUM_VOTING_AGE} years old to register.'}
            )
        return attrs

    def create(self, validated_data):
        role = validated_data.pop('account_type', User.Role.VOTER)
        password = validated_data.pop('password')
        user = User(**validated_data, role=role, is_verified=False)
        user.set_password(password)
        user.save()
        return user


class UserSerializer(serializers.ModelSerializer):
    age = serializers.IntegerField(read_only=True)
    is_eligible_to_vote = serializers.BooleanField(read_only=True)

    class Meta:
        model = User
        fields = (
            'id', 'username', 'email', 'first_name', 'last_name', 'role',
            'national_id', 'phone_number', 'date_of_birth', 'is_verified',
            'province', 'district',
            'age', 'is_eligible_to_vote', 'created_at',
        )
        read_only_fields = fields


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()