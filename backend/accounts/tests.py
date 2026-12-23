import re

from django.core import mail
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from .models import LoginChallenge, User


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class LoginMfaTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='mfa-user',
            email='mfa-user@example.test',
            password='test-password',
        )

    def start_challenge(self):
        response = self.client.post('/api/auth/login/', {
            'username': self.user.username,
            'password': 'test-password',
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(response.data['mfa_required'])
        self.assertNotIn('access', response.data)
        code = re.search(r'code is (\d{6})', mail.outbox[-1].body).group(1)
        return response.data['challenge_id'], code

    def test_password_login_requires_email_code_before_issuing_tokens(self):
        challenge_id, code = self.start_challenge()

        response = self.client.post('/api/auth/login/verify/', {
            'challenge_id': challenge_id,
            'code': code,
        })

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)
        challenge = LoginChallenge.objects.get(pk=challenge_id)
        self.assertIsNotNone(challenge.consumed_at)

    def test_development_code_is_only_returned_for_debug_console_email(self):
        with self.settings(
            DEBUG=True,
            EMAIL_BACKEND='django.core.mail.backends.console.EmailBackend',
        ):
            response = self.client.post('/api/auth/login/', {
                'username': self.user.username,
                'password': 'test-password',
            })

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertRegex(response.data['development_code'], r'^\d{6}$')

    def test_development_code_is_not_returned_outside_debug_console_email(self):
        with self.settings(DEBUG=False):
            response = self.client.post('/api/auth/login/', {
                'username': self.user.username,
                'password': 'test-password',
            })

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertNotIn('development_code', response.data)

    def test_challenge_is_one_time_and_wrong_attempts_are_counted(self):
        challenge_id, code = self.start_challenge()
        for _ in range(2):
            response = self.client.post('/api/auth/login/verify/', {
                'challenge_id': challenge_id,
                'code': '000000' if code != '000000' else '000001',
            })
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(LoginChallenge.objects.get(pk=challenge_id).attempts, 2)

        response = self.client.post('/api/auth/login/verify/', {
            'challenge_id': challenge_id,
            'code': code,
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response = self.client.post('/api/auth/login/verify/', {
            'challenge_id': challenge_id,
            'code': code,
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class RegistrationGeographyTests(APITestCase):
    def registration_payload(self, **overrides):
        payload = {
            'username': 'candidate-user',
            'email': 'candidate-user@example.test',
            'password': 'Vote-Zebra#9042',
            'password_confirm': 'Vote-Zebra#9042',
            'first_name': 'Candidate',
            'last_name': 'User',
            'national_id': '1234567890123456',
            'phone_number': '0788123456',
            'date_of_birth': '1990-01-01',
            'province': 'kigali',
            'district': 'gasabo',
        }
        return {**payload, **overrides}

    def test_registration_rejects_district_outside_selected_province(self):
        response = self.client.post(
            '/api/auth/register/',
            self.registration_payload(username='geography-user', email='geography-user@example.test', district='burera'),
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('district', response.data)

    def test_public_candidate_registration_creates_unverified_candidate_only(self):
        response = self.client.post(
            '/api/auth/register/',
            self.registration_payload(account_type=User.Role.CANDIDATE),
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        candidate = User.objects.get(username='candidate-user')
        self.assertEqual(candidate.role, User.Role.CANDIDATE)
        self.assertFalse(candidate.is_verified)
        self.assertFalse(candidate.is_eligible_to_vote)
        self.assertIn('verify your identity', response.data['message'])

    def test_public_registration_cannot_assign_privileged_roles(self):
        response = self.client.post(
            '/api/auth/register/',
            self.registration_payload(account_type=User.Role.ADMIN),
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(User.objects.filter(username='candidate-user').exists())

    def test_officers_can_verify_candidate_accounts(self):
        candidate = User.objects.create_user(
            username='candidate',
            email='candidate@example.test',
            password='test-password',
            role=User.Role.CANDIDATE,
        )
        officer = User.objects.create_user(
            username='officer',
            email='officer@example.test',
            password='test-password',
            role=User.Role.OFFICER,
        )
        self.client.force_authenticate(user=officer)

        pending = self.client.get('/api/auth/officer/accounts/pending/')
        self.assertEqual(pending.status_code, status.HTTP_200_OK)
        self.assertIn(candidate.pk, [item['id'] for item in pending.data])

        response = self.client.post(f'/api/auth/officer/accounts/{candidate.pk}/verify/')
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        candidate.refresh_from_db()
        self.assertTrue(candidate.is_verified)
