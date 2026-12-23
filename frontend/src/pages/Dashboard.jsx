import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { apiRequest } from '../api.js';
import { useAuth } from '../context/AuthContext.jsx';
import { useI18n } from '../i18n.jsx';
import { LocalizedContent } from '../i18n.jsx';
import { formatRwandaDateTime } from '../utils/date.js';

const statusColors = {
  draft: 'muted',
  scheduled: 'muted',
  open: 'open',
  closed: 'closed',
  tallying: 'muted',
  verified: 'published',
  published: 'published',
  archived: 'muted',
  cancelled: 'cancelled',
};

function getItems(data) {
  return Array.isArray(data) ? data : data?.results || [];
}

function inElectionArea(election, user) {
  if (election.scope === 'national' || !election.scope) return true;
  if (!user?.province) return false;
  if (election.scope === 'province') return user.province === election.province;
  return user.district === election.district;
}

export default function DashboardPage() {
  const { user } = useAuth();
  const { t } = useI18n();
  const [elections, setElections] = useState([]);
  const [fetching, setFetching] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    apiRequest('/elections/', { method: 'GET' })
      .then((data) => {
        if (active) setElections(getItems(data));
      })
      .catch((requestError) => {
        if (active) setError(requestError.message || 'Unable to load elections.');
      })
      .finally(() => {
        if (active) setFetching(false);
      });
    return () => { active = false; };
  }, []);

  const eligible = user?.is_eligible_to_vote === true;
  const canSeeClosedResults = ['officer', 'results_officer'].includes(user?.role);

  return (
    <LocalizedContent>
    <>
      <section className="card">
        <div className="row between">
          <div>
            <h2>Welcome, {user?.first_name || user?.username}</h2>
            <p className="muted" style={{ margin: 0 }}>
              {user?.role} account
            </p>
          </div>
          <span className={`badge ${eligible ? 'open' : 'muted'}`}>
            {user?.role !== 'voter'
              ? `${user?.role} account`
              : eligible
                ? 'Eligible to vote'
                : user?.is_verified
                  ? 'Not eligible to vote'
                  : 'Pending verification'}
          </span>
        </div>
        {user?.role === 'voter' && !user?.is_verified && (
          <div className="msg info" role="status" aria-live="polite">
            Your account is awaiting officer verification. You can explore elections, but voting is unavailable until your account is verified.
          </div>
        )}
        {user?.role === 'candidate' && (
          <div className="msg info" role="status">
            Submit and track your candidate applications using the candidate tools.
            {' '}<Link to="/candidate">Manage your candidacy</Link>
          </div>
        )}
        {user?.role === 'observer' && (
          <div className="msg info" role="status">
            You can browse election information and published results. Voting is not enabled for observer accounts.
          </div>
        )}
      </section>

      <section className="card">
        <h3>Elections</h3>
        {fetching ? (
          <p className="muted" role="status">Loading elections...</p>
        ) : error ? (
          <div className="msg error" role="alert" aria-live="polite">{error}</div>
        ) : elections.length === 0 ? (
          <p className="muted">No elections are available yet.</p>
        ) : (
          <div className="grid">
            {elections.map((election) => {
              const areaEligible = inElectionArea(election, user);
              const resultsAvailable = ['published', 'archived'].includes(election.status)
                || (canSeeClosedResults && ['closed', 'tallying', 'verified'].includes(election.status));
              return (
                <article className="card pressed" key={election.id} style={{ margin: 0 }}>
                  <div className="row between">
                    <h3>{election.title}</h3>
                    <span className={`badge ${statusColors[election.status] || 'muted'}`}>
                      {election.status}
                    </span>
                  </div>
                  <p className="muted election-description">
                    {election.description || 'No description yet.'}
                  </p>
                  <p className="muted">{t('scope')}: {election.scope === 'district'
                    ? `${election.district}, ${election.province}`
                    : election.scope === 'province' ? election.province : t('national')}</p>
                  <p className="muted" style={{ margin: '0 0 12px' }}>
                    Starts: {formatRwandaDateTime(election.start_time)}<br />
                    Closes: {formatRwandaDateTime(election.end_time)}
                  </p>
                  <div className="row">
                    <Link className="btn" to={`/elections/${election.id}`}>View details</Link>
                    {election.is_voting_open && eligible && areaEligible && (
                      <Link className="btn primary" to={`/elections/${election.id}/vote`}>Vote now</Link>
                    )}
                    {election.is_voting_open && user?.role === 'voter' && !areaEligible && (
                      <span className="badge muted" role="status">{t('notInArea')}</span>
                    )}
                    {resultsAvailable && (
                      <Link className="btn" to={`/results/${election.id}`}>View results</Link>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>
    </>
    </LocalizedContent>
  );
}
