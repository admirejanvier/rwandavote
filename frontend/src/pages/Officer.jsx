import { useCallback, useEffect, useState } from 'react';
import { apiRequest } from '../api.js';
import { LocalizedContent } from '../i18n.jsx';

function getItems(data) {
  return Array.isArray(data) ? data : data?.results || [];
}

export default function OfficerPage() {
  const [voters, setVoters] = useState([]);
  const [candidates, setCandidates] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [accountData, candidateData] = await Promise.all([
        apiRequest('/auth/officer/accounts/pending/', { method: 'GET' }),
        apiRequest('/candidates/', { method: 'GET' }),
      ]);
      setVoters(getItems(accountData));
      setCandidates(getItems(candidateData).filter(
        (candidate) => candidate.application_status === 'pending' || !candidate.application_status && !candidate.is_approved
      ));
    } catch (requestError) {
      setError(requestError.message || 'Unable to load officer tasks.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const verify = async (voterId) => {
    setBusy(`voter-${voterId}`);
    setError('');
    setNotice('');
    try {
      await apiRequest(`/auth/officer/accounts/${voterId}/verify/`, { method: 'POST' });
      setVoters((current) => current.filter((voter) => voter.id !== voterId));
      setNotice('Account verified successfully.');
    } catch (requestError) {
      setError(requestError.message || 'Unable to verify this voter. You cannot verify your own account.');
    } finally {
      setBusy(null);
    }
  };

  const reviewCandidate = async (candidateId, action) => {
    const reason = window.prompt(`Enter the reason to ${action} this candidate:`);
    if (!reason?.trim()) return;
    setBusy(`candidate-${candidateId}`);
    setError('');
    setNotice('');
    try {
      await apiRequest(`/candidates/${candidateId}/${action}/`, {
        method: 'POST',
        body: JSON.stringify({ reason: reason.trim() }),
      });
      setCandidates((current) => current.filter((candidate) => candidate.id !== candidateId));
      setNotice(action === 'approve' ? 'Candidate approved.' : 'Candidate rejected.');
    } catch (requestError) {
      setError(requestError.message || 'Unable to update this candidate.');
    } finally {
      setBusy(null);
    }
  };

  return (
    <LocalizedContent>
    <>
      <section className="card">
        <h2>Officer tools</h2>
        {error && <div className="msg error" role="alert" aria-live="polite">{error}</div>}
        {notice && <div className="msg ok" role="status" aria-live="polite">{notice}</div>}
        <button className="btn" type="button" onClick={load} disabled={loading}>Refresh lists</button>
      </section>

      <section className="card">
        <h3>Accounts awaiting identity verification</h3>
        {loading ? <p role="status">Loading pending voters...</p> : voters.length ? (
          <div className="table-scroll">
            <table>
              <thead><tr><th>Name</th><th>Username</th><th>Account type</th><th>National ID</th><th>Action</th></tr></thead>
              <tbody>
                {voters.map((voter) => (
                  <tr key={voter.id}>
                    <td>{voter.first_name} {voter.last_name}</td>
                    <td>{voter.username}</td>
                    <td>{voter.role}</td>
                    <td>{voter.national_id}</td>
                    <td>
                      <button className="btn primary" type="button" disabled={busy !== null} onClick={() => verify(voter.id)}>
                        {busy === `voter-${voter.id}` ? 'Verifying...' : 'Verify'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <p className="muted">There are no voters awaiting verification.</p>}
      </section>

      <section className="card">
        <h3>Candidates awaiting approval</h3>
        {loading ? <p role="status">Loading candidates...</p> : candidates.length ? (
          <div className="grid">
            {candidates.map((candidate) => (
              <article className="card pressed" key={candidate.id}>
                <h3>{candidate.full_name}</h3>
                <p className="muted">Position ID: {candidate.position}</p>
                <p>{candidate.manifesto || 'No manifesto provided.'}</p>
                <div className="row">
                  <button className="btn primary" type="button" disabled={busy !== null} onClick={() => reviewCandidate(candidate.id, 'approve')}>Approve</button>
                  <button className="btn danger" type="button" disabled={busy !== null} onClick={() => reviewCandidate(candidate.id, 'reject')}>Reject</button>
                </div>
              </article>
            ))}
          </div>
        ) : <p className="muted">There are no candidates awaiting approval.</p>}
      </section>
    </>
    </LocalizedContent>
  );
}
