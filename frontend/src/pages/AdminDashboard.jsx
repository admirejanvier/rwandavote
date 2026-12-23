import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { apiRequest } from '../api.js';
import { useAuth } from '../context/AuthContext.jsx';
import { useI18n, LocalizedContent } from '../i18n.jsx';

function getItems(data) {
  return Array.isArray(data) ? data : data?.results || [];
}

function DailyTurnoutChart({ entries, label }) {
  if (!entries?.length) {
    return <p className="muted">{label}</p>;
  }
  const max = Math.max(...entries.map((entry) => entry.voters), 1);
  const points = entries.map((entry, index) => {
    const x = entries.length === 1 ? 50 : 8 + (index * 84) / (entries.length - 1);
    const y = 92 - (entry.voters / max) * 78;
    return `${x},${y}`;
  }).join(' ');

  return (
    <div className="turnout-chart">
      <svg viewBox="0 0 100 100" role="img" aria-label={label}>
        <line x1="5" y1="92" x2="95" y2="92" className="chart-axis" />
        <polyline points={points} className="chart-line" />
        {points.split(' ').map((point, index) => {
          const [cx, cy] = point.split(',');
          return <circle key={entries[index].date} cx={cx} cy={cy} r="2" className="chart-point" />;
        })}
      </svg>
      <div className="row between muted chart-labels">
        <small>{entries[0].date}</small>
        <small>{entries[entries.length - 1].date}</small>
      </div>
    </div>
  );
}

export default function AdminDashboardPage() {
  const { user } = useAuth();
  const { t } = useI18n();
  const [summary, setSummary] = useState(null);
  const [elections, setElections] = useState([]);
  const [turnout, setTurnout] = useState(null);
  const [summaryError, setSummaryError] = useState('');
  const [electionsError, setElectionsError] = useState('');
  const [turnoutError, setTurnoutError] = useState('');
  const [loadingSummary, setLoadingSummary] = useState(true);
  const [loadingElections, setLoadingElections] = useState(true);

  useEffect(() => {
    let active = true;
    apiRequest('/admin/dashboard/summary/', { method: 'GET' })
      .then((data) => { if (active) setSummary(data); })
      .catch((error) => { if (active) setSummaryError(error.message || t('Unable to load dashboard statistics.')); })
      .finally(() => { if (active) setLoadingSummary(false); });
    return () => { active = false; };
  }, [t]);

  useEffect(() => {
    let active = true;
    apiRequest('/elections/', { method: 'GET' })
      .then((data) => { if (active) setElections(getItems(data)); })
      .catch((error) => { if (active) setElectionsError(error.message || t('Unable to load elections.')); })
      .finally(() => { if (active) setLoadingElections(false); });
    return () => { active = false; };
  }, [t]);

  const turnoutElection = useMemo(
    () => elections.find((election) => election.status === 'open')
      || elections.find((election) => ['closed', 'tallying', 'verified', 'published', 'archived'].includes(election.status)),
    [elections]
  );

  useEffect(() => {
    if (!turnoutElection) {
      setTurnout(null);
      setTurnoutError('');
      return undefined;
    }
    let active = true;
    setTurnout(null);
    setTurnoutError('');
    apiRequest(`/elections/${turnoutElection.id}/turnout/`, { method: 'GET' })
      .then((data) => { if (active) setTurnout(data); })
      .catch((error) => { if (active) setTurnoutError(error.message || t('Unable to load election turnout.')); });
    return () => { active = false; };
  }, [turnoutElection?.id, t]);

  const stats = [
    { label: t('totalElections'), value: summary?.total_elections },
    { label: t('activeElections'), value: summary?.active_elections },
    { label: t('verifiedVoters'), value: summary?.registered_voters },
    { label: t('eligibleVoters'), value: summary?.eligible_voters },
    { label: t('participatingVoters'), value: summary?.participating_voters },
    { label: t('votesRecorded'), value: summary?.votes_cast },
    { label: t('pendingVoterChecks'), value: summary?.pending_voters },
    { label: t('candidateApprovals'), value: summary?.pending_candidates },
  ];

  return (
    <LocalizedContent>
      <section className="admin-welcome">
        <div>
          <h2>{t('Welcome, ')}{user?.first_name || user?.username}</h2>
          <p className="muted">{t('adminControlCenterDescription')}</p>
        </div>
        <Link className="btn primary" to="/admin/elections">{t('createManageElections')}</Link>
      </section>

      <section className="admin-section" aria-labelledby="admin-stats-heading">
        <div className="admin-section-heading">
          <div>
            <h2 id="admin-stats-heading">{t('atAGlance')}</h2>
            <p className="muted">{t('adminStatsDescription')}</p>
          </div>
        </div>
        {summaryError && <div className="msg error" role="alert">{summaryError}</div>}
        <div className="grid stats-grid">
          {stats.map(({ label, value }) => (
            <article className="card pressed stat-tile" key={label} aria-busy={loadingSummary}>
              <span className="muted">{label}</span>
              {loadingSummary ? (
                <span className="skeleton stat-skeleton" aria-label={t('Loading...')} />
              ) : (
                <strong>{value ?? '—'}</strong>
              )}
            </article>
          ))}
        </div>
      </section>

      {summary && (summary.pending_voters > 0 || summary.pending_candidates > 0) && (
        <section className="admin-attention" aria-label={t('Needs attention')}>
          <strong>{t('Needs attention')}</strong>
          <div className="row">
            {summary.pending_voters > 0 && (
              <Link to="/admin/officer">
                {summary.pending_voters} {t('pending voter checks')}
              </Link>
            )}
            {summary.pending_candidates > 0 && (
              <Link to="/admin/officer">
                {summary.pending_candidates} {t('candidate approvals')}
              </Link>
            )}
          </div>
        </section>
      )}

      <section className="grid admin-panels">
        <article className="card">
          <div className="admin-section-heading">
            <div>
              <h2>{t('electionActivity')}</h2>
              <p className="muted">{turnoutElection?.title || t('turnoutSummaryHelp')}</p>
            </div>
          </div>
          {turnoutError && <div className="msg error" role="alert">{turnoutError}</div>}
          {turnout ? (
            <>
              <div className="turnout-metrics">
                <div><span className="muted">{t('eligibleVoters')}</span><strong>{turnout.registered_voters}</strong></div>
                <div><span className="muted">{t('participatingVoters')}</span><strong>{turnout.voters_who_voted}</strong></div>
              </div>
              <DailyTurnoutChart entries={turnout.daily} label={t('Daily voters who cast votes')} />
            </>
          ) : !turnoutError && (
            <p className="empty-state">{t('turnoutSummaryHelp')}</p>
          )}
        </article>

        <article className="card">
          <div className="admin-section-heading">
            <div>
              <h2>{t('administration')}</h2>
              <p className="muted">{t('adminQuickActionsDescription')}</p>
            </div>
          </div>
          <div className="admin-quick-links">
            <Link className="btn" to="/admin/elections">{t('electionSetupLink')}</Link>
            <Link className="btn" to="/admin/officer">{t('voterCandidateLink')}</Link>
            <Link className="btn" to="/admin/operations">{t('operationsLink')}</Link>
            <Link className="btn" to="/admin/audit">{t('auditLink')}</Link>
          </div>
        </article>
      </section>

      <section className="card admin-section">
        <div className="admin-section-heading">
          <div>
            <h2>{t('recentElections')}</h2>
            <p className="muted">{t('reviewElectionStatus')}</p>
          </div>
          <Link className="btn" to="/admin/elections">{t('manageElections')}</Link>
        </div>
        {electionsError && <div className="msg error" role="alert">{electionsError}</div>}
        {loadingElections ? (
          <div className="admin-election-list" aria-label={t('Loading elections...')} aria-busy="true">
            {[0, 1, 2].map((item) => <div className="skeleton election-skeleton" key={item} />)}
          </div>
        ) : elections.length ? (
          <div className="admin-election-list">
            {elections.slice(0, 5).map((election) => (
              <article className="admin-election-row" key={election.id}>
                <div>
                  <Link to={`/elections/${election.id}`} className="admin-election-title">{election.title}</Link>
                  <p className="muted">{election.environment.replaceAll('_', ' ')} · {election.scope}</p>
                </div>
                <span className={`badge ${election.status === 'open' ? 'open' : ['published', 'verified'].includes(election.status) ? 'published' : 'muted'}`}>
                  {election.status}
                </span>
              </article>
            ))}
          </div>
        ) : (
          <div className="empty-state">
            <h3>{t('No elections are available yet.')}</h3>
            <p className="muted">{t('createFirstElectionHelp')}</p>
            <Link className="btn primary" to="/admin/elections">{t('createManageElections')}</Link>
          </div>
        )}
      </section>
    </LocalizedContent>
  );
}
