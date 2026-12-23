import { useCallback, useEffect, useState } from 'react';
import { apiRequest } from '../api.js';
import { LocalizedContent } from '../i18n.jsx';

function getItems(data) {
  return Array.isArray(data) ? data : data?.results || [];
}

export default function CandidatePage() {
  const [elections, setElections] = useState([]);
  const [applications, setApplications] = useState([]);
  const [positionId, setPositionId] = useState('');
  const [manifesto, setManifesto] = useState('');
  const [photo, setPhoto] = useState(null);
  const [editingId, setEditingId] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [electionData, candidateData] = await Promise.all([
        apiRequest('/elections/', { method: 'GET' }),
        apiRequest('/candidates/', { method: 'GET' }),
      ]);
      setElections(getItems(electionData));
      setApplications(getItems(candidateData));
    } catch (requestError) {
      setError(requestError.message || 'Unable to load candidate information.');
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const save = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    setNotice('');
    const body = new FormData();
    body.append('position', String(Number(positionId)));
    body.append('manifesto', manifesto);
    if (photo) body.append('photo', photo);
    try {
      await apiRequest(
        editingId ? `/candidates/${editingId}/` : '/candidates/',
        { method: editingId ? 'PATCH' : 'POST', body }
      );
      setPositionId('');
      setManifesto('');
      setPhoto(null);
      setEditingId(null);
      await load();
      setNotice('Application saved. An officer must approve it before it appears on the ballot.');
    } catch (requestError) {
      setError(requestError.message || 'Unable to save this application.');
    } finally {
      setBusy(false);
    }
  };

  const edit = (application) => {
    setEditingId(application.id);
    setPositionId(String(application.position));
    setManifesto(application.manifesto || '');
    setPhoto(null);
  };

  const positions = elections
    .filter((election) => ['draft', 'scheduled'].includes(election.status))
    .flatMap((election) => election.positions.map((position) => ({
      ...position,
      election_title: election.title,
      election_status: election.status,
    })));

  return (
    <LocalizedContent>
    <>
      <section className="card">
        <h2>Candidate applications</h2>
        <p className="muted">Apply for an available position and manage your manifesto. Changes to an application send it back for review.</p>
        {error && <div className="msg error" role="alert" aria-live="polite">{error}</div>}
        {notice && <div className="msg ok" role="status" aria-live="polite">{notice}</div>}
        {positions.length ? (
          <form className="form" onSubmit={save}>
            <div>
              <label htmlFor="candidate-position">Position</label>
              <select id="candidate-position" value={positionId} onChange={(event) => setPositionId(event.target.value)} required>
                <option value="">Choose an election position</option>
                {positions.map((position) => (
                  <option key={position.id} value={position.id}>
                    {position.election_title} — {position.title}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="candidate-manifesto">Manifesto</label>
              <textarea id="candidate-manifesto" rows="5" value={manifesto} onChange={(event) => setManifesto(event.target.value)} />
            </div>
            <div>
              <label htmlFor="candidate-photo">Profile photo (optional)</label>
              <input id="candidate-photo" type="file" accept="image/*" onChange={(event) => setPhoto(event.target.files?.[0] || null)} />
            </div>
            <div className="row">
              <button className="btn primary" type="submit" disabled={busy}>{busy ? 'Saving...' : editingId ? 'Save changes' : 'Submit application'}</button>
              {editingId && <button className="btn" type="button" onClick={() => { setEditingId(null); setPositionId(''); setManifesto(''); setPhoto(null); }}>Cancel</button>}
            </div>
          </form>
        ) : <p className="muted">There are no elections open for candidate applications right now.</p>}
      </section>

      <section className="card">
        <h3>Your applications</h3>
        {applications.length ? (
          <div className="grid">
            {applications.map((application) => (
              <article className="card pressed" key={application.id}>
                <div className="row between">
                  <h3>{application.full_name}</h3>
                  <span className={`badge ${application.application_status === 'approved' ? 'open' : 'muted'}`}>
                    {application.application_status || (application.is_approved ? 'approved' : 'pending')}
                  </span>
                </div>
                <p>{application.manifesto || 'No manifesto submitted.'}</p>
                {application.review_reason && <p className="msg info">Review note: {application.review_reason}</p>}
                {['pending', 'rejected'].includes(application.application_status) && (
                  <button className="btn" type="button" onClick={() => edit(application)}>Edit and resubmit</button>
                )}
              </article>
            ))}
          </div>
        ) : <p className="muted">You have not submitted an application.</p>}
      </section>
    </>
    </LocalizedContent>
  );
}
