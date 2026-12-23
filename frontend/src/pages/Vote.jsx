import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ApiError, apiRequest } from '../api.js';
import { useAuth } from '../context/AuthContext.jsx';
import { formatRwandaDateTime } from '../utils/date.js';
import { LocalizedContent } from '../i18n.jsx';

function positionsFrom(data) {
  return data?.positions || [];
}

export default function VotePage() {
  const { id } = useParams();
  const { user } = useAuth();
  const [election, setElection] = useState(null);
  const [votedPositions, setVotedPositions] = useState(new Set());
  const [selections, setSelections] = useState({});
  const [confirming, setConfirming] = useState(null);
  const [busyPosition, setBusyPosition] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    Promise.all([
      apiRequest(`/elections/${id}/`, { method: 'GET' }),
      apiRequest(`/vote/status/?election=${encodeURIComponent(id)}`, { method: 'GET' }),
    ])
      .then(([electionData, statusData]) => {
        if (!active) return;
        setElection(electionData);
        setVotedPositions(new Set((statusData?.voted_positions || []).map(Number)));
      })
      .catch((requestError) => {
        if (active) setError(requestError.message || 'Unable to load this ballot.');
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [id]);

  const submitVote = async (positionId) => {
    const candidateId = selections[positionId];
    if (!candidateId) return;
    setBusyPosition(positionId);
    setError('');
    setNotice('');
    try {
      await apiRequest('/vote/', {
        method: 'POST',
        body: JSON.stringify({ position: positionId, candidate: candidateId }),
      });
      setVotedPositions((current) => new Set([...current, Number(positionId)]));
      setConfirming(null);
      setNotice('Your vote has been recorded. Your choice is private.');
    } catch (requestError) {
      const message = requestError instanceof ApiError
        ? requestError.status === 403
          ? 'Your account is not eligible to vote. Please contact an election officer if you think this is wrong.'
          : requestError.status === 409
            ? 'A vote has already been recorded for this position. The ballot has been updated.'
            : requestError.status === 400
              ? 'Voting is closed or this candidate is no longer available.'
              : requestError.message
        : requestError.message;
      setError(message || 'Unable to submit your vote.');
      if (requestError.status === 409) {
        setVotedPositions((current) => new Set([...current, Number(positionId)]));
      }
    } finally {
      setBusyPosition(null);
    }
  };

  if (loading) return <LocalizedContent><section className="card" role="status">Loading ballot...</section></LocalizedContent>;
  if (error && !election) return <LocalizedContent><section className="card"><div className="msg error" role="alert">{error}</div><Link className="btn" to="/dashboard">Back to elections</Link></section></LocalizedContent>;
  if (!election) return null;

  const positions = positionsFrom(election);
  const eligible = user?.is_eligible_to_vote === true;

  return (
    <LocalizedContent>
    <section className="card">
      <div className="row between">
        <div>
          <h2>Ballot: {election.title}</h2>
          <p className="muted">Select one candidate for each position. Your selections are private.</p>
        </div>
        <Link className="btn" to={`/elections/${id}`}>Election details</Link>
      </div>

      {!user?.is_verified && (
        <div className="msg info" role="status" aria-live="polite">
          Your account is pending verification. You cannot vote until an election officer verifies you.
        </div>
      )}
      {user?.is_verified && !eligible && (
        <div className="msg info" role="status">Your account is not currently eligible to vote.</div>
      )}
      {!election.is_voting_open && (
        <div className="msg info" role="status">
          Voting is not open now. {election.status === 'open' ? `Scheduled to close at ${formatRwandaDateTime(election.end_time)}.` : `Election status: ${election.status}.`}
        </div>
      )}
      {error && <div className="msg error" role="alert" aria-live="polite">{error}</div>}
      {notice && <div className="msg ok" role="status" aria-live="polite">{notice}</div>}

      {positions.map((position) => {
        const alreadyVoted = votedPositions.has(Number(position.id));
        const selected = selections[position.id];
        return (
          <article className="card pressed" key={position.id}>
            <h3>{position.title}</h3>
            {position.description && <p className="muted">{position.description}</p>}
            {alreadyVoted ? (
              <p className="msg ok" role="status">You have already voted for this position.</p>
            ) : !position.candidates?.length ? (
              <p className="muted">No approved candidates are available.</p>
            ) : (
              <>
                <div className="stack">
                  {position.candidates.map((candidate) => (
                    <button
                      className={`choice ${String(selected) === String(candidate.id) ? 'selected' : ''}`}
                      type="button"
                      key={candidate.id}
                      disabled={!eligible || !election.is_voting_open || busyPosition !== null}
                      aria-pressed={String(selected) === String(candidate.id)}
                      onClick={() => {
                        setSelections((current) => ({ ...current, [position.id]: candidate.id }));
                        setConfirming(null);
                      }}
                    >
                      {candidate.photo && <img className="candidate-photo" src={candidate.photo} alt="" />}
                      <strong>{candidate.full_name}</strong>
                      <small>{candidate.manifesto || 'No manifesto provided.'}</small>
                    </button>
                  ))}
                </div>
                {selected && confirming !== position.id ? (
                  <button className="btn primary" type="button" onClick={() => setConfirming(position.id)}>
                    Review selection
                  </button>
                ) : null}
                {confirming === position.id && (
                  <div className="confirm-box" role="group" aria-label={`Confirm vote for ${position.title}`}>
                    <p>Confirm your selection? Your vote cannot be changed after it is submitted.</p>
                    <div className="row">
                      <button
                        className="btn primary"
                        type="button"
                        disabled={busyPosition === position.id}
                        onClick={() => submitVote(position.id)}
                      >
                        {busyPosition === position.id ? 'Submitting...' : 'Confirm and submit vote'}
                      </button>
                      <button className="btn" type="button" onClick={() => setConfirming(null)}>Change selection</button>
                    </div>
                  </div>
                )}
              </>
            )}
          </article>
        );
      })}
      {!positions.length && <p className="muted">This election has no positions yet.</p>}
    </section>
    </LocalizedContent>
  );
}
