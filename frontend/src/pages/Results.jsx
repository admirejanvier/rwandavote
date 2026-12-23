import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { apiDownload, apiRequest } from '../api.js';
import { useAuth } from '../context/AuthContext.jsx';
import { LocalizedContent } from '../i18n.jsx';

export default function ResultsPage() {
  const { id } = useParams();
  const { token, user } = useAuth();
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);

  const loadResult = async () => {
    const data = await apiRequest(`/elections/${id}/results/`, { method: 'GET' }, token);
    setResult(data);
    setError('');
  };

  useEffect(() => {
    const load = async () => {
      try {
        await loadResult();
      } catch (err) {
        setError(err.message || 'Results are not available yet.');
      }
    };

    if (token) {
      load();
    }
  }, [id, token]);

  const canManageResults = ['admin', 'results_officer'].includes(user?.role);
  const lifecycleAction = result?.status === 'closed' && result.require_result_verification
    ? 'prepare-results'
    : result?.status === 'tallying'
      ? 'verify-results'
      : result?.status === 'verified' || (result?.status === 'closed' && !result.require_result_verification)
        ? 'publish'
        : result?.status === 'published'
          ? 'archive'
          : null;
  const canPerformLifecycleAction = lifecycleAction
    && (['prepare-results', 'verify-results'].includes(lifecycleAction)
        ? canManageResults
        : user?.role === 'admin');
  const canPrepareNewVersion = result?.status === 'tallying' && canManageResults;

  const runLifecycleAction = async (action = lifecycleAction) => {
    if (!action) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await apiRequest(`/elections/${id}/${action}/`, { method: 'POST' }, token);
      await loadResult();
      const outcomes = {
        'prepare-results': 'A new result snapshot was prepared for independent verification.',
        'verify-results': 'Results verified.',
        publish: 'Results published.',
        archive: 'Election archived.',
      };
      setNotice(outcomes[action]);
    } catch (err) {
      setError(err.message || 'Unable to update the results lifecycle.');
    } finally {
      setBusy(false);
    }
  };

  const downloadCsv = async () => {
    setBusy(true);
    setError('');
    try {
      const blob = await apiDownload(`/elections/${id}/results/export/`, token);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = `election-${id}-results.csv`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 0);
    } catch (err) {
      setError(err.message || 'Unable to export results.');
    } finally {
      setBusy(false);
    }
  };

  if (error) {
    return (
      <LocalizedContent>
      <section className="card narrow">
        <h2>Election results</h2>
        <div className="msg error" role="alert" aria-live="polite">{error}</div>
        <Link to="/dashboard" className="btn">Back to dashboard</Link>
      </section>
      </LocalizedContent>
    );
  }

  if (!result) {
    return (
      <LocalizedContent>
      <section className="card narrow">
        <h2>Election results</h2>
        <p className="muted" role="status">Loading results...</p>
      </section>
      </LocalizedContent>
    );
  }

  return (
    <LocalizedContent>
    <section className="card wide">
      <div className="row between">
        <div>
          <h2>{result.title}</h2>
          <p className="muted">Status: {result.status}</p>
          {result.result_version && <p className="muted">Result version: {result.result_version}</p>}
          <p className="muted">Eligible voters: {result.eligible_voters}</p>
        </div>
        <div className="row">
          {canPerformLifecycleAction && (
            <button className="btn primary" type="button" disabled={busy} onClick={runLifecycleAction}>
              {lifecycleAction === 'prepare-results' ? 'Prepare results'
                : lifecycleAction === 'verify-results' ? 'Verify results'
                  : lifecycleAction === 'publish' ? 'Publish results'
                    : 'Archive election'}
            </button>
          )}
          {canPrepareNewVersion && (
            <button className="btn" type="button" disabled={busy} onClick={() => runLifecycleAction('prepare-results')}>
              Prepare new snapshot
            </button>
          )}
          {['admin', 'results_officer'].includes(user?.role) && (
            <button className="btn" type="button" disabled={busy} onClick={downloadCsv}>Export CSV</button>
          )}
          <Link to="/dashboard" className="btn">Back to dashboard</Link>
        </div>
      </div>
      {error && <div className="msg error" role="alert" aria-live="polite">{error}</div>}
      {notice && <div className="msg ok" role="status" aria-live="polite">{notice}</div>}

      {result.positions.map((position) => (
        <div className="card pressed" key={position.position_id}>
          <h3>{position.position}</h3>
          <p className="muted">
            Total votes: {position.total_votes} • Eligible voters: {position.eligible_voters ?? result.eligible_voters}
            {' '}• Turnout: {position.turnout_percent}%
          </p>

          {position.candidates.map((candidate) => (
            <div key={candidate.candidate_id} style={{ marginBottom: '14px' }}>
              <div className="row between">
                <strong>{candidate.name}</strong>
                <span>{candidate.votes} votes</span>
              </div>
              <div className="bar"><i style={{ width: `${candidate.percent}%` }} /></div>
              <small className="muted">{candidate.percent}% of votes</small>
            </div>
          ))}
        </div>
      ))}
    </section>
    </LocalizedContent>
  );
}
