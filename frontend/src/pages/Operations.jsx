import { useCallback, useEffect, useState } from 'react';
import { apiRequest } from '../api.js';
import { useAuth } from '../context/AuthContext.jsx';
import { LocalizedContent } from '../i18n.jsx';

function getItems(data) {
  return Array.isArray(data) ? data : data?.results || [];
}

const blankIncident = {
  election: '',
  station: '',
  category: '',
  severity: 'medium',
  description: '',
};

export default function OperationsPage() {
  const { user } = useAuth();
  const [assignments, setAssignments] = useState([]);
  const [stations, setStations] = useState([]);
  const [incidents, setIncidents] = useState([]);
  const [elections, setElections] = useState([]);
  const [incidentForm, setIncidentForm] = useState(blankIncident);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [assignmentData, stationData, incidentData, electionData] = await Promise.all([
        apiRequest('/my/assignments/', { method: 'GET' }),
        apiRequest('/stations/', { method: 'GET' }),
        apiRequest('/incidents/', { method: 'GET' }),
        apiRequest('/elections/', { method: 'GET' }),
      ]);
      const activeAssignments = getItems(assignmentData);
      const availableElections = getItems(electionData);
      setElections(availableElections);
      setAssignments(activeAssignments);
      setStations(getItems(stationData));
      setIncidents(getItems(incidentData));
      setIncidentForm((current) => ({
        ...current,
        election: current.election || String(
          activeAssignments[0]?.election
          || (user?.role === 'admin' ? availableElections[0]?.id : '')
          || ''
        ),
      }));
    } catch (requestError) {
      setError(requestError.message || 'Unable to load election operations.');
    } finally {
      setLoading(false);
    }
  }, [user?.role]);

  useEffect(() => { load(); }, [load]);

  const isAdmin = user?.role === 'admin';
  const assignedElectionIds = new Set(
    isAdmin ? elections.map((election) => election.id) : assignments.map((assignment) => assignment.election)
  );
  const electionOptions = isAdmin
    ? elections.map((election) => ({
      id: election.id,
      election: election.id,
      election_title: election.title,
    }))
    : assignments;
  const selectedStations = stations.filter(
    (station) => String(station.election) === String(incidentForm.election)
  );
  const isOfficer = user?.role === 'officer';
  const canResolve = isAdmin || isOfficer;

  const submitIncident = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await apiRequest('/incidents/', {
        method: 'POST',
        body: JSON.stringify({
          ...incidentForm,
          election: Number(incidentForm.election),
          station: incidentForm.station ? Number(incidentForm.station) : null,
        }),
      });
      setIncidentForm((current) => ({ ...blankIncident, election: current.election }));
      setNotice('Incident report submitted.');
      await load();
    } catch (requestError) {
      setError(requestError.message || 'Unable to submit this report.');
    } finally {
      setBusy(false);
    }
  };

  const updateStation = async (station, nextStatus) => {
    setBusy(true);
    setError('');
    try {
      await apiRequest(`/stations/${station.id}/`, {
        method: 'PATCH',
        body: JSON.stringify({ status: nextStatus }),
      });
      await load();
      setNotice('Polling-station status updated.');
    } catch (requestError) {
      setError(requestError.message || 'Unable to update station status.');
    } finally {
      setBusy(false);
    }
  };

  const updateIncident = async (incident, statusValue, resolution) => {
    setBusy(true);
    setError('');
    try {
      await apiRequest(`/incidents/${incident.id}/`, {
        method: 'PATCH',
        body: JSON.stringify({ status: statusValue, resolution }),
      });
      await load();
      setNotice('Incident report updated.');
    } catch (requestError) {
      setError(requestError.message || 'Unable to update incident report.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <LocalizedContent>
    <>
      <section className="card">
        <h2>Election operations</h2>
        <p className="muted">
          {isAdmin
            ? 'Review operational information across all elections.'
            : 'You can access operational information only for elections assigned to your account.'}
        </p>
        {error && <div className="msg error" role="alert" aria-live="polite">{error}</div>}
        {notice && <div className="msg ok" role="status" aria-live="polite">{notice}</div>}
        {loading ? <p role="status">Loading assigned elections...</p> : assignments.length ? (
          <ul>
            {assignments.map((assignment) => (
              <li key={assignment.id}>{assignment.election_title} — {assignment.role}</li>
            ))}
          </ul>
        ) : <p className="muted">No elections are assigned to your account.</p>}
      </section>

      <section className="card">
        <h3>Polling-station status</h3>
        {stations.length ? (
          <div className="grid">
            {stations.map((station) => (
              <article className="card pressed" key={station.id}>
                <h4>{station.name}</h4>
                <p className="muted">Election #{station.election} · {station.code}</p>
                <span className="badge">{station.status}</span>
                {canResolve && assignedElectionIds.has(station.election) && (
                  <div className="form" style={{ marginTop: '14px' }}>
                    <label htmlFor={`station-status-${station.id}`}>Update status</label>
                    <select
                      id={`station-status-${station.id}`}
                      value={station.status}
                      disabled={busy}
                      onChange={(event) => updateStation(station, event.target.value)}
                    >
                      <option value="operational">Operational</option>
                      <option value="degraded">Degraded</option>
                      <option value="offline">Offline</option>
                    </select>
                  </div>
                )}
              </article>
            ))}
          </div>
        ) : <p className="muted">{isAdmin ? 'No polling stations are available yet.' : 'No polling stations are available for your assigned elections.'}</p>}
      </section>

      <section className="card">
        <h3>Report an incident</h3>
        {electionOptions.length ? (
          <form className="form" onSubmit={submitIncident}>
            <div className="two">
              <div>
                <label htmlFor="incident-election">Election</label>
                <select id="incident-election" value={incidentForm.election} onChange={(event) => setIncidentForm({ ...incidentForm, election: event.target.value, station: '' })} required>
                  {electionOptions.map((assignment) => (
                    <option key={assignment.id} value={assignment.election}>{assignment.election_title}</option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="incident-station">Polling station (optional)</label>
                <select id="incident-station" value={incidentForm.station} onChange={(event) => setIncidentForm({ ...incidentForm, station: event.target.value })}>
                  <option value="">Not station-specific</option>
                  {selectedStations.map((station) => <option key={station.id} value={station.id}>{station.name}</option>)}
                </select>
              </div>
            </div>
            <div className="two">
              <div><label htmlFor="incident-category">Category</label><input id="incident-category" value={incidentForm.category} onChange={(event) => setIncidentForm({ ...incidentForm, category: event.target.value })} maxLength="80" required /></div>
              <div>
                <label htmlFor="incident-severity">Severity</label>
                <select id="incident-severity" value={incidentForm.severity} onChange={(event) => setIncidentForm({ ...incidentForm, severity: event.target.value })}>
                  <option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option><option value="critical">Critical</option>
                </select>
              </div>
            </div>
            <div><label htmlFor="incident-description">Description</label><textarea id="incident-description" rows="4" value={incidentForm.description} onChange={(event) => setIncidentForm({ ...incidentForm, description: event.target.value })} required /></div>
            <button className="btn primary" type="submit" disabled={busy}>Submit report</button>
          </form>
        ) : <p className="muted">{isAdmin ? 'Create an election before submitting an incident report.' : 'An election administrator must assign you before you can submit reports.'}</p>}
      </section>

      <section className="card">
        <h3>Incident reports</h3>
        {incidents.length ? (
          <div className="grid">
            {incidents.map((incident) => (
              <IncidentCard
                key={incident.id}
                incident={incident}
                canResolve={canResolve}
                disabled={busy}
                onUpdate={updateIncident}
              />
            ))}
          </div>
        ) : <p className="muted">{isAdmin ? 'No incident reports have been submitted.' : 'No incident reports for your assigned elections.'}</p>}
      </section>
    </>
    </LocalizedContent>
  );
}

function IncidentCard({ incident, canResolve, disabled, onUpdate }) {
  const [statusValue, setStatusValue] = useState(incident.status);
  const [resolution, setResolution] = useState(incident.resolution || '');

  return (
    <LocalizedContent>
    <article className="card pressed">
      <div className="row between">
        <h4>{incident.category}</h4>
        <span className={`badge ${incident.severity === 'critical' || incident.severity === 'high' ? 'closed' : 'muted'}`}>{incident.severity}</span>
      </div>
      <p>{incident.description}</p>
      <p className="muted">Election #{incident.election} · {incident.station_name || 'No station specified'} · Reported by {incident.submitted_by_name}</p>
      <p>Status: <strong>{incident.status}</strong></p>
      {incident.resolution && <p className="msg info">{incident.resolution}</p>}
      {canResolve && (
        <div className="form">
          <label htmlFor={`incident-status-${incident.id}`}>Update status</label>
          <select id={`incident-status-${incident.id}`} value={statusValue} onChange={(event) => setStatusValue(event.target.value)}>
            <option value="open">Open</option><option value="reviewing">Under review</option><option value="resolved">Resolved</option>
          </select>
          <label htmlFor={`incident-resolution-${incident.id}`}>Resolution / action taken</label>
          <textarea id={`incident-resolution-${incident.id}`} rows="2" value={resolution} onChange={(event) => setResolution(event.target.value)} />
          <button className="btn" type="button" disabled={disabled} onClick={() => onUpdate(incident, statusValue, resolution)}>Save update</button>
        </div>
      )}
    </article>
    </LocalizedContent>
  );
}
