from datetime import date, timedelta

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User

from .models import (
    AuditChainHead, AuditEvent, Candidate, Constituency, Election, ElectionAssignment,
    ElectionEligibility, ElectionResult, IncidentReport, PollingStation, Position, Ballot,
    VoteRecord,
)
from .audit import verify_audit_chain


class ElectionEligibilityTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username='admin',
            email='admin@example.test',
            password='test-password',
            role=User.Role.ADMIN,
        )
        self.voter = User.objects.create_user(
            username='voter',
            email='voter@example.test',
            password='test-password',
            role=User.Role.VOTER,
            is_verified=True,
            date_of_birth=date(1990, 1, 1),
        )
        now = timezone.now()
        self.election = Election.objects.create(
            title='Sample election',
            start_time=now - timedelta(minutes=5),
            end_time=now + timedelta(hours=1),
            status=Election.Status.SCHEDULED,
            created_by=self.admin,
            eligibility_enforced=True,
        )
        self.position = Position.objects.create(
            election=self.election,
            title='Representative',
        )
        self.candidate_user = User.objects.create_user(
            username='candidate',
            email='candidate@example.test',
            password='test-password',
            role=User.Role.CANDIDATE,
        )
        self.candidate = Candidate.objects.create(
            position=self.position,
            user=self.candidate_user,
            is_approved=True,
        )

    def test_vote_requires_election_register_assignment(self):
        self.election.status = Election.Status.OPEN
        self.election.save(update_fields=['status'])
        self.client.force_authenticate(user=self.voter)
        response = self.client.post('/api/vote/', {
            'position': self.position.pk,
            'candidate': self.candidate.pk,
        })

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.position.ballots.count(), 0)

    def test_admin_can_assign_and_revoke_eligibility(self):
        self.client.force_authenticate(user=self.admin)
        url = f'/api/elections/{self.election.pk}/eligibility/'
        response = self.client.post(url, {'voter_id': self.voter.pk})

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data['voter_id'], self.voter.pk)
        self.assertEqual(
            self.election.eligibility_records.filter(is_active=True).count(),
            1,
            list(ElectionEligibility.objects.values('id', 'election_id', 'voter_id', 'is_active')),
        )
        self.assertEqual(AuditEvent.objects.filter(action='eligibility.assigned').count(), 1)

        self.client.force_authenticate(user=self.admin)
        response = self.client.delete(f'{url}?voter_id={self.voter.pk}')
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT, response.data)
        self.assertEqual(AuditEvent.objects.filter(action='eligibility.revoked').count(), 1)

        response = self.client.post(url, {'voter_id': self.voter.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.election.status = Election.Status.OPEN
        self.election.save(update_fields=['status'])

        self.client.force_authenticate(user=self.voter)
        elections = self.client.get('/api/elections/')
        self.assertIn(self.election.pk, [item['id'] for item in elections.data])

    def test_voter_without_assignment_cannot_see_enforced_election(self):
        self.client.force_authenticate(user=self.voter)
        response = self.client.get('/api/elections/')
        self.assertNotIn(self.election.pk, [item['id'] for item in response.data])

    def test_constituency_must_belong_to_same_election(self):
        other_election = Election.objects.create(
            title='Other election',
            start_time=self.election.start_time,
            end_time=self.election.end_time,
            created_by=self.admin,
        )
        constituency = Constituency.objects.create(
            election=other_election,
            name='North',
            code='N',
        )
        self.client.force_authenticate(user=self.admin)
        response = self.client.post(
            f'/api/elections/{self.election.pk}/eligibility/',
            {'voter_id': self.voter.pk, 'constituency': constituency.pk},
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_security_auditor_can_read_audit_events_but_voter_cannot(self):
        event = AuditEvent.objects.create(
            actor=self.admin,
            election=self.election,
            action='election.open',
            object_type='election',
            object_id=str(self.election.pk),
        )
        auditor = User.objects.create_user(
            username='auditor',
            email='auditor@example.test',
            password='test-password',
            role=User.Role.SECURITY_AUDITOR,
        )
        self.client.force_authenticate(user=auditor)
        response = self.client.get('/api/audit-events/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        integrity = self.client.get('/api/audit-events/integrity/')
        self.assertEqual(integrity.status_code, status.HTTP_200_OK)
        self.assertTrue(integrity.data['valid'])

        self.client.force_authenticate(user=self.voter)
        response = self.client.get('/api/audit-events/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.assertEqual(len(event.event_hash), 64)
        self.assertEqual(event.previous_hash, '')
        self.assertEqual(verify_audit_chain()['valid'], True)

    def test_admin_dashboard_separates_verified_eligible_and_participating_voters(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.get('/api/admin/dashboard/summary/')

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data['registered_voters'], 1)
        self.assertEqual(response.data['eligible_voters'], 1)
        self.assertEqual(response.data['participating_voters'], 0)

        VoteRecord.objects.create(voter=self.voter, position=self.position)
        response = self.client.get('/api/admin/dashboard/summary/')

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data['participating_voters'], 1)

    def test_audit_chain_detects_event_edits(self):
        event = AuditEvent.objects.create(
            actor=self.admin,
            election=self.election,
            action='election.open',
            object_type='election',
            object_id=str(self.election.pk),
            details={'status': 'open'},
        )
        next_event = AuditEvent.objects.create(
            actor=self.admin,
            election=self.election,
            action='election.close',
            object_type='election',
            object_id=str(self.election.pk),
        )

        self.assertTrue(verify_audit_chain()['valid'])
        self.assertEqual(next_event.previous_hash, event.event_hash)
        AuditEvent.objects.filter(pk=event.pk).update(details={'status': 'changed'})

        result = verify_audit_chain()
        self.assertFalse(result['valid'])
        self.assertEqual(result['invalid_event_id'], event.pk)

    def test_existing_elections_keep_account_level_eligibility_by_default(self):
        self.election.eligibility_enforced = False
        self.election.save(update_fields=['eligibility_enforced'])
        self.assertTrue(self.election.is_user_eligible(self.voter))

    def test_candidate_can_apply_and_officer_review_reason_is_recorded(self):
        candidate_user = User.objects.create_user(
            username='applicant',
            email='applicant@example.test',
            password='test-password',
            role=User.Role.CANDIDATE,
        )
        self.client.force_authenticate(user=candidate_user)
        response = self.client.post('/api/candidates/', {
            'position': self.position.pk,
            'manifesto': 'A platform for the community.',
        })

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        candidate_id = response.data['id']
        self.assertEqual(response.data['application_status'], 'pending')
        self.assertEqual(response.data['user'], candidate_user.pk)

        self.client.force_authenticate(user=self.admin)
        response = self.client.post(f'/api/candidates/{candidate_id}/approve/', {})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        response = self.client.post(
            f'/api/candidates/{candidate_id}/approve/',
            {'reason': 'Eligibility requirements reviewed.'},
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Verify the candidate account', response.data['detail'])

        candidate_user.is_verified = True
        candidate_user.save(update_fields=['is_verified'])
        response = self.client.post(
            f'/api/candidates/{candidate_id}/approve/',
            {'reason': 'Eligibility requirements reviewed.'},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data['application_status'], 'approved')
        self.assertEqual(
            AuditEvent.objects.get(action='candidate.approved').details['reason'],
            'Eligibility requirements reviewed.',
        )

    def test_candidate_application_is_private_to_candidate_and_staff(self):
        other_candidate = User.objects.create_user(
            username='other-candidate',
            email='other-candidate@example.test',
            password='test-password',
            role=User.Role.CANDIDATE,
        )
        application = Candidate.objects.create(
            position=self.position,
            user=other_candidate,
        )
        self.client.force_authenticate(user=self.candidate_user)
        response = self.client.get('/api/candidates/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn(application.pk, [item['id'] for item in response.data])

    def test_assigned_observer_can_report_and_view_incidents(self):
        observer = User.objects.create_user(
            username='observer',
            email='observer@example.test',
            password='test-password',
            role=User.Role.OBSERVER,
        )
        ElectionAssignment.objects.create(
            election=self.election,
            user=observer,
            role=ElectionAssignment.Role.OBSERVER,
            assigned_by=self.admin,
        )
        station = PollingStation.objects.create(
            election=self.election,
            name='Main station',
            code='MAIN',
        )

        self.client.force_authenticate(user=observer)
        response = self.client.post('/api/incidents/', {
            'election': self.election.pk,
            'station': station.pk,
            'category': 'Queue delay',
            'severity': 'medium',
            'description': 'A long queue is forming.',
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        report_id = response.data['id']

        response = self.client.get('/api/incidents/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual([item['id'] for item in response.data], [report_id])

        response = self.client.patch(
            f'/api/incidents/{report_id}/',
            {'status': 'resolved', 'resolution': 'Queue addressed.'},
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_only_assigned_officer_can_update_station_status(self):
        officer = User.objects.create_user(
            username='assigned-officer',
            email='assigned-officer@example.test',
            password='test-password',
            role=User.Role.OFFICER,
        )
        station = PollingStation.objects.create(
            election=self.election,
            name='Main station',
            code='MAIN',
        )
        self.client.force_authenticate(user=officer)
        response = self.client.patch(
            f'/api/stations/{station.pk}/',
            {'status': 'offline'},
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        ElectionAssignment.objects.create(
            election=self.election,
            user=officer,
            role=ElectionAssignment.Role.OFFICER,
            assigned_by=self.admin,
        )
        response = self.client.patch(
            f'/api/stations/{station.pk}/',
            {'status': 'offline'},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        station.refresh_from_db()
        self.assertEqual(station.status, PollingStation.Status.OFFLINE)

    def test_inactive_election_assignment_cannot_be_used(self):
        observer = User.objects.create_user(
            username='inactive-observer',
            email='inactive-observer@example.test',
            password='test-password',
            role=User.Role.OBSERVER,
        )
        ElectionAssignment.objects.create(
            election=self.election,
            user=observer,
            role=ElectionAssignment.Role.OBSERVER,
            assigned_by=self.admin,
            is_active=False,
        )
        self.client.force_authenticate(user=observer)
        response = self.client.post('/api/incidents/', {
            'election': self.election.pk,
            'category': 'Concern',
            'severity': 'low',
            'description': 'Test report.',
        })
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(IncidentReport.objects.count(), 0)

    def test_turnout_uses_election_register_when_enforced(self):
        ElectionEligibility.objects.create(
            election=self.election,
            voter=self.voter,
            assigned_by=self.admin,
        )
        other_voter = User.objects.create_user(
            username='other-voter',
            email='other-voter@example.test',
            password='test-password',
            role=User.Role.VOTER,
            is_verified=True,
            date_of_birth=date(1990, 1, 1),
        )
        Ballot.objects.create(position=self.position, candidate=self.candidate)
        VoteRecord.objects.create(voter=self.voter, position=self.position)
        self.election.status = Election.Status.CLOSED
        self.election.save(update_fields=['status'])

        self.client.force_authenticate(user=self.admin)
        response = self.client.get(f'/api/elections/{self.election.pk}/results/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['eligible_voters'], 1)
        self.assertEqual(response.data['positions'][0]['eligible_voters'], 1)
        self.assertEqual(response.data['positions'][0]['turnout_percent'], 100.0)
        self.assertNotEqual(response.data['eligible_voters'], 2)


class VerifiedResultsTests(APITestCase):
    def setUp(self):
        now = timezone.now()
        self.creator = User.objects.create_user(
            username='election-creator',
            email='election-creator@example.test',
            password='test-password',
            role=User.Role.ADMIN,
        )
        self.preparer = User.objects.create_user(
            username='results-preparer',
            email='results-preparer@example.test',
            password='test-password',
            role=User.Role.RESULTS_OFFICER,
        )
        self.verifier = User.objects.create_user(
            username='results-verifier',
            email='results-verifier@example.test',
            password='test-password',
            role=User.Role.RESULTS_OFFICER,
        )
        self.publisher = User.objects.create_user(
            username='results-publisher',
            email='results-publisher@example.test',
            password='test-password',
            role=User.Role.ADMIN,
        )
        self.voter = User.objects.create_user(
            username='results-voter',
            email='results-voter@example.test',
            password='test-password',
            role=User.Role.VOTER,
        )
        self.election = Election.objects.create(
            title='Verified election',
            start_time=now - timedelta(hours=2),
            end_time=now - timedelta(hours=1),
            status=Election.Status.CLOSED,
            created_by=self.creator,
            require_result_verification=True,
        )
        self.position = Position.objects.create(
            election=self.election,
            title='Representative',
        )
        candidate_user = User.objects.create_user(
            username='results-candidate',
            email='results-candidate@example.test',
            password='test-password',
            role=User.Role.CANDIDATE,
            first_name='=HYPERLINK("https://example.test")',
        )
        Candidate.objects.create(
            position=self.position,
            user=candidate_user,
            is_approved=True,
        )

    def test_results_need_independent_preparation_verification_and_publication(self):
        self.client.force_authenticate(user=self.creator)
        response = self.client.post(f'/api/elections/{self.election.pk}/publish/')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        self.client.force_authenticate(user=self.preparer)
        response = self.client.post(
            f'/api/elections/{self.election.pk}/prepare-results/'
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data['election']['status'], Election.Status.TALLYING)
        result = ElectionResult.objects.get(election=self.election)
        self.assertEqual(result.prepared_by, self.preparer)

        response = self.client.post(
            f'/api/elections/{self.election.pk}/prepare-results/'
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data['result']['version'], 2)
        result = ElectionResult.objects.get(election=self.election, version=2)

        response = self.client.post(
            f'/api/elections/{self.election.pk}/verify-results/'
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.creator)
        response = self.client.post(
            f'/api/elections/{self.election.pk}/verify-results/'
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.verifier)
        response = self.client.post(
            f'/api/elections/{self.election.pk}/verify-results/'
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data['result']['verified_by'], self.verifier.pk)
        self.assertEqual(response.data['result']['version'], 2)
        self.assertEqual(response.data['election']['status'], Election.Status.VERIFIED)

        response = self.client.get(f'/api/elections/{self.election.pk}/results/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], Election.Status.VERIFIED)

        self.client.force_authenticate(user=self.creator)
        response = self.client.post(f'/api/elections/{self.election.pk}/publish/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.publisher)
        response = self.client.post(f'/api/elections/{self.election.pk}/publish/')
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        result.refresh_from_db()
        self.assertIsNotNone(result.published_at)

        self.client.force_authenticate(user=self.verifier)
        response = self.client.get(
            f'/api/elections/{self.election.pk}/results/export/'
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response['Content-Type'].startswith('text/csv'))
        csv_content = response.content.decode()
        self.assertIn('Representative', csv_content)
        self.assertIn('\'=HYPERLINK', csv_content)

        self.client.force_authenticate(user=self.voter)
        response = self.client.get(f'/api/elections/{self.election.pk}/results/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], Election.Status.PUBLISHED)

        self.client.force_authenticate(user=self.publisher)
        response = self.client.post(f'/api/elections/{self.election.pk}/archive/')
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.client.force_authenticate(user=self.voter)
        response = self.client.get(f'/api/elections/{self.election.pk}/results/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], Election.Status.ARCHIVED)

    def test_existing_unverified_elections_can_still_publish_from_closed(self):
        election = Election.objects.create(
            title='Legacy election',
            start_time=self.election.start_time,
            end_time=self.election.end_time,
            status=Election.Status.CLOSED,
            created_by=self.creator,
            require_result_verification=False,
        )
        self.client.force_authenticate(user=self.creator)
        response = self.client.post(f'/api/elections/{election.pk}/publish/')
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        election.refresh_from_db()
        self.assertEqual(election.status, Election.Status.PUBLISHED)


class ElectionGeographyAndTurnoutTests(APITestCase):
    def setUp(self):
        now = timezone.now()
        self.admin = User.objects.create_user(
            username='geo-admin',
            email='geo-admin@example.test',
            password='test-password',
            role=User.Role.ADMIN,
        )
        self.voter = User.objects.create_user(
            username='geo-voter',
            email='geo-voter@example.test',
            password='test-password',
            role=User.Role.VOTER,
            is_verified=True,
            date_of_birth=date(1990, 1, 1),
            province='kigali',
            district='gasabo',
        )
        self.election = Election.objects.create(
            title='Gasabo election',
            start_time=now - timedelta(hours=1),
            end_time=now + timedelta(hours=1),
            status=Election.Status.OPEN,
            created_by=self.admin,
            scope=Election.Scope.DISTRICT,
            province='kigali',
            district='gasabo',
        )
        self.position = Position.objects.create(
            election=self.election,
            title='District representative',
        )
        candidate_user = User.objects.create_user(
            username='geo-candidate',
            email='geo-candidate@example.test',
            password='test-password',
            role=User.Role.CANDIDATE,
        )
        self.candidate = Candidate.objects.create(
            position=self.position,
            user=candidate_user,
            is_approved=True,
        )

    def test_vote_is_rejected_when_voter_is_outside_election_scope(self):
        outside_voter = User.objects.create_user(
            username='outside-voter',
            email='outside-voter@example.test',
            password='test-password',
            role=User.Role.VOTER,
            is_verified=True,
            date_of_birth=date(1990, 1, 1),
            province='northern',
            district='burera',
        )
        self.client.force_authenticate(user=outside_voter)
        response = self.client.post('/api/vote/', {
            'position': self.position.pk,
            'candidate': self.candidate.pk,
        })
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn('outside your registered province or district', response.data['detail'])
        self.assertEqual(VoteRecord.objects.count(), 0)

    def test_second_vote_for_same_position_is_rejected(self):
        self.client.force_authenticate(user=self.voter)
        payload = {'position': self.position.pk, 'candidate': self.candidate.pk}
        self.assertEqual(
            self.client.post('/api/vote/', payload).status_code,
            status.HTTP_201_CREATED,
        )
        response = self.client.post('/api/vote/', payload)
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(VoteRecord.objects.filter(voter=self.voter).count(), 1)
        self.assertEqual(Ballot.objects.filter(position=self.position).count(), 1)

    def test_turnout_permissions_follow_role_and_status(self):
        self.client.force_authenticate(user=self.voter)
        response = self.client.get(f'/api/elections/{self.election.pk}/turnout/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.admin)
        response = self.client.get(f'/api/elections/{self.election.pk}/turnout/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['registered_voters'], 1)

        self.election.status = Election.Status.PUBLISHED
        self.election.save(update_fields=['status'])
        self.client.force_authenticate(user=self.voter)
        response = self.client.get(f'/api/elections/{self.election.pk}/turnout/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['registered_voters'], 1)

        self.election.status = Election.Status.SCHEDULED
        self.election.save(update_fields=['status'])
        response = self.client.get(f'/api/elections/{self.election.pk}/turnout/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_published_turnout_suppresses_small_district_counts(self):
        self.election.status = Election.Status.PUBLISHED
        self.election.save(update_fields=['status'])
        VoteRecord.objects.create(voter=self.voter, position=self.position)

        self.client.force_authenticate(user=self.voter)
        response = self.client.get(f'/api/elections/{self.election.pk}/turnout/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        gasabo = next(
            district for district in response.data['districts']
            if district['code'] == 'gasabo'
        )
        self.assertIsNone(gasabo['registered'])
        self.assertIsNone(gasabo['voted'])
        self.assertEqual(response.data['voters_who_voted'], 1)
