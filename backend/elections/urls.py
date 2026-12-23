from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .results_views import ElectionResultsExportView, ElectionResultsView
from .views import (
    AuditEventViewSet, CandidateViewSet, ConstituencyViewSet,
    ElectionViewSet, IncidentReportViewSet, OrganizationViewSet,
    MyAssignmentsView, PollingStationViewSet, PositionViewSet,
)
from .voting_views import CastVoteView, VoteStatusView
from .turnout_views import AdminDashboardSummaryView, ElectionTurnoutView

router = DefaultRouter()
router.register('elections', ElectionViewSet, basename='election')
router.register('positions', PositionViewSet, basename='position')
router.register('candidates', CandidateViewSet, basename='candidate')
router.register('organizations', OrganizationViewSet, basename='organization')
router.register('constituencies', ConstituencyViewSet, basename='constituency')
router.register('audit-events', AuditEventViewSet, basename='audit-event')
router.register('stations', PollingStationViewSet, basename='polling-station')
router.register('incidents', IncidentReportViewSet, basename='incident-report')

urlpatterns = [
    path('vote/', CastVoteView.as_view(), name='cast-vote'),
    path('vote/status/', VoteStatusView.as_view(), name='vote-status'),
    path('elections/<int:pk>/results/', ElectionResultsView.as_view(), name='election-results'),
    path('elections/<int:pk>/turnout/', ElectionTurnoutView.as_view(), name='election-turnout'),
    path('admin/dashboard/summary/', AdminDashboardSummaryView.as_view(), name='admin-dashboard-summary'),
    path('elections/<int:pk>/results/export/', ElectionResultsExportView.as_view(), name='election-results-export'),
    path('my/assignments/', MyAssignmentsView.as_view(), name='my-election-assignments'),
    path('', include(router.urls)),
]