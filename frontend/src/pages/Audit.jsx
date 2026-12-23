import { useEffect, useState } from 'react';
import { apiRequest } from '../api.js';
import { formatRwandaDateTime } from '../utils/date.js';
import { LocalizedContent, useI18n } from '../i18n.jsx';

function getItems(data) {
  return Array.isArray(data) ? data : data?.results || [];
}

export default function AuditPage() {
  const { t } = useI18n();
  const [events, setEvents] = useState([]);
  const [elections, setElections] = useState([]);
  const [electionId, setElectionId] = useState('');
  const [integrity, setIntegrity] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    apiRequest('/elections/', { method: 'GET' })
      .then((data) => { if (active) setElections(getItems(data)); })
      .catch((requestError) => { if (active) setError(requestError.message); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let active = true;
    apiRequest('/audit-events/integrity/', { method: 'GET' })
      .then((data) => { if (active) setIntegrity(data); })
      .catch((requestError) => {
        if (active) setError(requestError.message || 'Unable to verify audit integrity.');
      });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    const query = electionId ? `?election=${encodeURIComponent(electionId)}` : '';
    apiRequest(`/audit-events/${query}`, { method: 'GET' })
      .then((data) => { if (active) setEvents(getItems(data)); })
      .catch((requestError) => {
        if (active) setError(requestError.message || 'Unable to load audit events.');
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [electionId]);

  return (
    <LocalizedContent>
    <section className="card">
      <h2>Privileged activity log</h2>
      <p className="msg info">
        {t('Audit log integrity limitations.')}
      </p>
      {integrity && (
        <p className={`msg ${integrity.valid ? 'ok' : 'error'}`} role={integrity.valid ? 'status' : 'alert'}>
          {integrity.valid
            ? `${t('Audit chain verified')} (${integrity.event_count} ${t('events')}).`
            : `${t('Audit chain verification failed')}${integrity.invalid_event_id ? ` ${t('at event')} ${integrity.invalid_event_id}` : ''}.`}
        </p>
      )}
      {error && <div className="msg error" role="alert" aria-live="polite">{error}</div>}
      <div className="form">
        <label htmlFor="audit-election">Filter by election</label>
        <select id="audit-election" value={electionId} onChange={(event) => setElectionId(event.target.value)}>
          <option value="">All elections</option>
          {elections.map((election) => <option key={election.id} value={election.id}>{election.title}</option>)}
        </select>
      </div>
      {loading ? <p role="status">Loading audit events...</p> : events.length ? (
        <div className="table-scroll">
          <table>
            <thead><tr><th>When</th><th>Actor</th><th>Action</th><th>Target</th><th>Details</th></tr></thead>
            <tbody>
              {events.map((event) => (
                <tr key={event.id}>
                  <td>{formatRwandaDateTime(event.created_at)}</td>
                  <td>{event.actor_name}</td>
                  <td>{event.action}</td>
                  <td>{event.object_type} #{event.object_id || '—'}</td>
                  <td><code>{JSON.stringify(event.details)}</code></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p className="muted">No activity events found.</p>}
    </section>
    </LocalizedContent>
  );
}
