import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { apiRequest } from '../api.js';
import { useAuth } from '../context/AuthContext.jsx';
import { formatRwandaDateTime } from '../utils/date.js';
import { LocalizedContent } from '../i18n.jsx';

export default function ElectionDetailPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const [election, setElection] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    apiRequest(`/elections/${id}/`, { method: 'GET' })
      .then((data) => { if (active) setElection(data); })
      .catch((requestError) => {
        if (active) setError(requestError.message || 'Unable to load this election.');
      });
    return () => { active = false; };
  }, [id]);

  if (error) return <LocalizedContent><section className="card"><div className="msg error" role="alert">{error}</div><Link className="btn" to="/dashboard">Back to elections</Link></section></LocalizedContent>;
  if (!election) return <LocalizedContent><section className="card" role="status">Loading election...</section></LocalizedContent>;

  const mayViewResults = ['published', 'archived'].includes(election.status)
    || (['officer', 'admin', 'results_officer'].includes(user?.role)
      && ['closed', 'tallying', 'verified'].includes(election.status));
  const inArea = election.scope === 'national'
    || !election.scope
    || (election.scope === 'province' && user?.province === election.province)
    || (election.scope === 'district' && user?.district === election.district);

  return (
    <LocalizedContent>
    <section className="card">
      <div className="row between">
        <div>
          <h2>{election.title}</h2>
          <span className="badge">{election.status}</span>
        </div>
        <Link className="btn" to="/dashboard">Back to elections</Link>
      </div>
      <p>{election.description || 'No description provided.'}</p>
      <p className="muted">
        Starts: {formatRwandaDateTime(election.start_time)}<br />
        Closes: {formatRwandaDateTime(election.end_time)}
      </p>
      <p className="muted">Scope: {election.scope === 'district'
        ? `${election.district}, ${election.province}`
        : election.scope === 'province' ? election.province : 'National'}</p>

      {election.is_voting_open && user?.role === 'voter' && user?.is_eligible_to_vote && inArea ? (
        <div className="msg info">
          Voting is open. It closes at {formatRwandaDateTime(election.end_time)}.
          <p><Link className="btn primary" to={`/elections/${election.id}/vote`}>Vote now</Link></p>
        </div>
      ) : election.is_voting_open && user?.role === 'voter' && !inArea ? (
        <p className="msg info" role="status">
          This election is outside your registered province or district. You cannot vote in it.
        </p>
      ) : election.is_voting_open && user?.role === 'voter' ? (
        <p className="msg info" role="status">
          Voting is open, but your account is not eligible to vote yet. Contact an election officer for help.
        </p>
      ) : ['draft', 'scheduled'].includes(election.status) ? (
        <p className="msg info">Voting has not opened yet. Check back when this election is open.</p>
      ) : election.status === 'open' ? (
        <p className="msg info">Voting is not currently available. Check the election dates or your account eligibility.</p>
      ) : null}

      <h3>Positions</h3>
      {election.positions?.length ? (
        <div className="grid">
          {election.positions.map((position) => (
            <article className="card pressed" key={position.id}>
              <h3>{position.title}</h3>
              <p className="muted">{position.description || 'No description provided.'}</p>
              <p>{position.candidates?.length || 0} candidate(s)</p>
            </article>
          ))}
        </div>
      ) : <p className="muted">Positions have not been added yet.</p>}

      {mayViewResults && <p><Link className="btn" to={`/results/${election.id}`}>View results</Link></p>}
    </section>
    </LocalizedContent>
  );
}
