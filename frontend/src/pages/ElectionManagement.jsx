import { useCallback, useEffect, useMemo, useState } from 'react';
import { apiRequest } from '../api.js';
import { LocalizedContent } from '../i18n.jsx';
import { fromRwandaDateTimeInput, toRwandaDateTimeInput } from '../utils/date.js';

const blankElection = {
  title: '',
  description: '',
  environment: 'organization',
  organization: '',
  scope: 'national',
  province: '',
  district: '',
  is_simulation: true,
  eligibility_enforced: false,
  require_result_verification: true,
  start_time: '',
  end_time: '',
};
const blankPosition = {
  title: '',
  description: '',
  constituency: '',
  max_votes: 1,
  order: 0,
};
const blankCandidate = { user: '', position: '', manifesto: '', photo: null };
const blankOrganization = { name: '', description: '' };
const blankConstituency = { name: '', code: '', description: '' };
const blankAssignment = { user_id: '', role: 'officer' };
const blankStation = { name: '', code: '', constituency: '' };

function getItems(data) {
  return Array.isArray(data) ? data : data?.results || [];
}

const transitions = {
  draft: ['schedule', 'open', 'cancel'],
  scheduled: ['open', 'cancel'],
  open: ['close', 'cancel'],
  closed: [],
  tallying: ['prepare-results', 'verify-results'],
  verified: ['publish'],
  published: ['archive'],
  archived: [],
  cancelled: [],
};

const assignStaff = async (event) => {
  event.preventDefault();
  setBusy(true);
  setError('');
  try {
    await apiRequest(`/elections/${selectedElection.id}/assignments/`, {
      method: 'POST',
      body: JSON.stringify({
        user_id: Number(assignmentForm.user_id),
        role: assignmentForm.role,
      }),
    });
    setAssignmentForm(blankAssignment);
    await loadElectionConfiguration();
    announce('Election role assigned.');
  } catch (requestError) {
    setError(requestError.message || 'Unable to assign this user.');
  } finally {
    setBusy(false);
  }
};

const revokeAssignment = async (assignment) => {
  setBusy(true);
  setError('');
  try {
    await apiRequest(
      `/elections/${selectedElection.id}/assignments/?user_id=${encodeURIComponent(assignment.user_id)}&role=${encodeURIComponent(assignment.role)}`,
      { method: 'DELETE' }
    );
    await loadElectionConfiguration();
    announce('Election role assignment removed.');
  } catch (requestError) {
    setError(requestError.message || 'Unable to remove this assignment.');
  } finally {
    setBusy(false);
  }
};

const saveStation = async (event) => {
  event.preventDefault();
  setBusy(true);
  setError('');
  try {
    await apiRequest('/stations/', {
      method: 'POST',
      body: JSON.stringify({
        election: selectedElection.id,
        name: stationForm.name,
        code: stationForm.code,
        constituency: stationForm.constituency ? Number(stationForm.constituency) : null,
      }),
    });
    setStationForm(blankStation);
    await loadElectionConfiguration();
    announce('Polling station added.');
  } catch (requestError) {
    setError(requestError.message || 'Unable to add this polling station.');
  } finally {
    setBusy(false);
  }
};

const actionLabels = {
  schedule: 'Schedule',
  open: 'Open voting',
  close: 'Close voting',
  publish: 'Publish results',
  'prepare-results': 'Prepare result snapshot',
  'verify-results': 'Verify results',
  archive: 'Archive election',
  cancel: 'Cancel election',
};

export default function ElectionManagementPage() {
  const [elections, setElections] = useState([]);
  const [selectedId, setSelectedId] = useState('');
  const [electionForm, setElectionForm] = useState(blankElection);
  const [editingElectionId, setEditingElectionId] = useState(null);
  const [positionForm, setPositionForm] = useState(blankPosition);
  const [editingPositionId, setEditingPositionId] = useState(null);
  const [candidateForm, setCandidateForm] = useState(blankCandidate);
  const [editingCandidateId, setEditingCandidateId] = useState(null);
  const [organizations, setOrganizations] = useState([]);
  const [geography, setGeography] = useState([]);
  const [organizationForm, setOrganizationForm] = useState(blankOrganization);
  const [constituencies, setConstituencies] = useState([]);
  const [constituencyForm, setConstituencyForm] = useState(blankConstituency);
  const [eligibility, setEligibility] = useState([]);
  const [voterId, setVoterId] = useState('');
  const [eligibilityConstituency, setEligibilityConstituency] = useState('');
  const [assignments, setAssignments] = useState([]);
  const [stations, setStations] = useState([]);
  const [assignmentForm, setAssignmentForm] = useState(blankAssignment);
  const [stationForm, setStationForm] = useState(blankStation);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const loadElections = useCallback(async () => {
    setLoading(true);
    try {
      const data = await apiRequest('/elections/', { method: 'GET' });
      const items = getItems(data);
      setElections(items);
      setError('');
      setSelectedId((current) => items.some((election) => String(election.id) === current)
        ? current
        : String(items[0]?.id || ''));
      return true;
    } catch (requestError) {
      setError(requestError.message || 'Unable to load elections.');
      return false;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadElections(); }, [loadElections]);

  useEffect(() => {
    let active = true;
    Promise.all([
      apiRequest('/organizations/', { method: 'GET' }),
      apiRequest('/auth/geography/', { method: 'GET' }),
    ])
      .then(([organizationData, geographyData]) => {
        if (active) {
          setOrganizations(getItems(organizationData));
          setGeography(geographyData.provinces || []);
        }
      })
      .catch((requestError) => {
        if (active) setError(requestError.message || 'Unable to load organizations.');
      });
    return () => { active = false; };
  }, []);

  const selectedElection = elections.find((election) => String(election.id) === selectedId);
  const editable = selectedElection && ['draft', 'scheduled'].includes(selectedElection.status);
  const positions = selectedElection?.positions || [];
  const lifecycleActions = selectedElection?.status === 'closed'
    ? [selectedElection.require_result_verification ? 'prepare-results' : 'publish']
    : transitions[selectedElection?.status] || [];
  const candidates = useMemo(
    () => positions.flatMap((position) => (position.candidates || []).map((candidate) => ({
      ...candidate,
      position_title: position.title,
      position_id: position.id,
    }))),
    [positions]
  );

  const loadElectionConfiguration = useCallback(async () => {
    if (!selectedId) {
      setConstituencies([]);
      setEligibility([]);
      setAssignments([]);
      setStations([]);
      return;
    }
    try {
      const [constituencyData, eligibilityData] = await Promise.all([
        apiRequest(`/constituencies/?election=${encodeURIComponent(selectedId)}`, { method: 'GET' }),
        apiRequest(`/elections/${selectedId}/eligibility/`, { method: 'GET' }),
      ]);
      setConstituencies(getItems(constituencyData));
      setEligibility(getItems(eligibilityData));
      const [assignmentData, stationData] = await Promise.all([
        apiRequest(`/elections/${selectedId}/assignments/`, { method: 'GET' }),
        apiRequest(`/stations/?election=${encodeURIComponent(selectedId)}`, { method: 'GET' }),
      ]);
      setAssignments(getItems(assignmentData));
      setStations(getItems(stationData));
    } catch (requestError) {
      setError(requestError.message || 'Unable to load election configuration.');
    }
  }, [selectedId]);

  useEffect(() => { loadElectionConfiguration(); }, [loadElectionConfiguration]);

  const announce = (message) => {
    setError('');
    setNotice(message);
  };

  const saveElection = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    setNotice('');
    const body = {
      ...electionForm,
      organization: electionForm.organization ? Number(electionForm.organization) : null,
      province: electionForm.province || null,
      district: electionForm.district || null,
      start_time: fromRwandaDateTimeInput(electionForm.start_time),
      end_time: fromRwandaDateTimeInput(electionForm.end_time),
    };
    try {
      const result = await apiRequest(
        editingElectionId ? `/elections/${editingElectionId}/` : '/elections/',
        { method: editingElectionId ? 'PUT' : 'POST', body: JSON.stringify(body) }
      );
      const refreshed = await loadElections();
      setSelectedId(String(result.id));
      setEditingElectionId(null);
      setElectionForm(blankElection);
      if (refreshed) {
        announce(editingElectionId ? 'Election updated.' : 'Election created.');
      } else {
        setNotice('Election saved, but the list could not be refreshed. Reload the page to see the latest state.');
      }
    } catch (requestError) {
      setError(requestError.message || 'Unable to save this election.');
    } finally {
      setBusy(false);
    }
  };

  const startEditingElection = (election) => {
    setEditingElectionId(election.id);
    setElectionForm({
      title: election.title,
      description: election.description || '',
      environment: election.environment || 'organization',
      organization: election.organization ? String(election.organization) : '',
      scope: election.scope || 'national',
      province: election.province || '',
      district: election.district || '',
      is_simulation: election.is_simulation,
      eligibility_enforced: election.eligibility_enforced,
      require_result_verification: election.require_result_verification,
      start_time: toRwandaDateTimeInput(election.start_time),
      end_time: toRwandaDateTimeInput(election.end_time),
    });
  };

  const saveOrganization = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      const result = await apiRequest('/organizations/', {
        method: 'POST',
        body: JSON.stringify(organizationForm),
      });
      setOrganizations((current) => [...current, result].sort((a, b) => a.name.localeCompare(b.name)));
      setOrganizationForm(blankOrganization);
      announce('Organization added.');
    } catch (requestError) {
      setError(requestError.message || 'Unable to add this organization.');
    } finally {
      setBusy(false);
    }
  };

  const saveConstituency = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      await apiRequest('/constituencies/', {
        method: 'POST',
        body: JSON.stringify({ ...constituencyForm, election: selectedElection.id }),
      });
      await loadElectionConfiguration();
      setConstituencyForm(blankConstituency);
      announce('Constituency added.');
    } catch (requestError) {
      setError(requestError.message || 'Unable to add this constituency.');
    } finally {
      setBusy(false);
    }
  };

  const assignVoter = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      await apiRequest(`/elections/${selectedElection.id}/eligibility/`, {
        method: 'POST',
        body: JSON.stringify({
          voter_id: Number(voterId),
          constituency: eligibilityConstituency ? Number(eligibilityConstituency) : null,
        }),
      });
      setVoterId('');
      setEligibilityConstituency('');
      await loadElectionConfiguration();
      announce('Verified voter added to the election register.');
    } catch (requestError) {
      setError(requestError.message || 'Unable to add voter to this election register.');
    } finally {
      setBusy(false);
    }
  };

  const revokeVoter = async (record) => {
    setBusy(true);
    setError('');
    try {
      await apiRequest(
        `/elections/${selectedElection.id}/eligibility/?voter_id=${encodeURIComponent(record.voter_id)}`,
        { method: 'DELETE' }
      );
      await loadElectionConfiguration();
      announce('Voter removed from the election register.');
    } catch (requestError) {
      setError(requestError.message || 'Unable to remove voter from the register.');
    } finally {
      setBusy(false);
    }
  };

  const deleteElection = async () => {
    if (!selectedElection || selectedElection.status !== 'draft') return;
    if (!window.confirm(`Delete the draft election "${selectedElection.title}"?`)) return;
    setBusy(true);
    setError('');
    try {
      await apiRequest(`/elections/${selectedElection.id}/`, { method: 'DELETE' });
      const refreshed = await loadElections();
      if (refreshed) announce('Draft election deleted.');
      else setNotice('Draft election deleted, but the list could not be refreshed. Reload the page.');
    } catch (requestError) {
      setError(requestError.message || 'Unable to delete this election.');
    } finally {
      setBusy(false);
    }
  };

  const runLifecycleAction = async (action) => {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await apiRequest(`/elections/${selectedElection.id}/${action}/`, { method: 'POST' });
      const refreshed = await loadElections();
      const outcomes = {
        schedule: 'scheduled',
        open: 'opened',
        close: 'closed',
        publish: 'published',
        'prepare-results': 'prepared for verification',
        'verify-results': 'verified',
        archive: 'archived',
        cancel: 'cancelled',
      };
      if (refreshed) announce(`Election ${outcomes[action]}.`);
      else setNotice(`Election ${outcomes[action]}, but the list could not be refreshed. Reload the page.`);
    } catch (requestError) {
      setError(requestError.message || `Unable to ${action} this election.`);
    } finally {
      setBusy(false);
    }
  };

  const savePosition = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      const body = {
        ...positionForm,
        election: selectedElection.id,
        constituency: positionForm.constituency ? Number(positionForm.constituency) : null,
        max_votes: Number(positionForm.max_votes),
        order: Number(positionForm.order),
      };
      await apiRequest(
        editingPositionId ? `/positions/${editingPositionId}/` : '/positions/',
        { method: editingPositionId ? 'PUT' : 'POST', body: JSON.stringify(body) }
      );
      const refreshed = await loadElections();
      setPositionForm(blankPosition);
      setEditingPositionId(null);
      if (refreshed) announce(editingPositionId ? 'Position updated.' : 'Position added.');
      else setNotice('Position saved, but the election could not be refreshed. Reload the page.');
    } catch (requestError) {
      setError(requestError.message || 'Unable to save this position.');
    } finally {
      setBusy(false);
    }
  };

  const deletePosition = async (position) => {
    if (!window.confirm(`Delete the position "${position.title}"?`)) return;
    setBusy(true);
    setError('');
    try {
      await apiRequest(`/positions/${position.id}/`, { method: 'DELETE' });
      const refreshed = await loadElections();
      if (refreshed) announce('Position deleted.');
      else setNotice('Position deleted, but the election could not be refreshed. Reload the page.');
    } catch (requestError) {
      setError(requestError.message || 'Unable to delete this position.');
    } finally {
      setBusy(false);
    }
  };

  const saveCandidate = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      const body = new FormData();
      body.append('user', String(Number(candidateForm.user)));
      body.append('position', String(Number(candidateForm.position)));
      body.append('manifesto', candidateForm.manifesto);
      if (candidateForm.photo) body.append('photo', candidateForm.photo);
      await apiRequest(
        editingCandidateId ? `/candidates/${editingCandidateId}/` : '/candidates/',
        { method: editingCandidateId ? 'PUT' : 'POST', body }
      );
      const refreshed = await loadElections();
      setCandidateForm(blankCandidate);
      setEditingCandidateId(null);
      if (refreshed) {
        announce(editingCandidateId ? 'Candidate updated.' : 'Candidate added. They must be approved before voting opens.');
      } else {
        setNotice('Candidate saved, but the election could not be refreshed. Reload the page.');
      }
    } catch (requestError) {
      setError(requestError.message || 'Unable to save this candidate.');
    } finally {
      setBusy(false);
    }
  };

  const deleteCandidate = async (candidate) => {
    if (!window.confirm(`Remove ${candidate.full_name} from this position?`)) return;
    setBusy(true);
    setError('');
    try {
      await apiRequest(`/candidates/${candidate.id}/`, { method: 'DELETE' });
      const refreshed = await loadElections();
      if (refreshed) announce('Candidate removed.');
      else setNotice('Candidate removed, but the election could not be refreshed. Reload the page.');
    } catch (requestError) {
      setError(requestError.message || 'Unable to remove this candidate.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <LocalizedContent>
    <>
      <section className="card">
        <h2>Election management</h2>
        {error && <div className="msg error" role="alert" aria-live="polite">{error}</div>}
        {notice && <div className="msg ok" role="status" aria-live="polite">{notice}</div>}
        {loading ? <p role="status">Loading elections...</p> : (
          <div className="form">
            <label htmlFor="managed-election">Select an election</label>
            <select id="managed-election" value={selectedId} onChange={(event) => setSelectedId(event.target.value)}>
              <option value="">Choose an election</option>
              {elections.map((election) => (
                <option key={election.id} value={election.id}>{election.title} ({election.status})</option>
              ))}
            </select>
          </div>
        )}
      </section>

      <section className="card">
        <h3>Election officers and observers</h3>
        <p className="muted">Assign existing user accounts by ID. Assignments grant access only to this election’s operations.</p>
        {assignments.map((assignment) => (
          <div className="row between candidate-row" key={assignment.id}>
            <span>{assignment.username} — {assignment.role}</span>
            {editable && <button className="btn danger" type="button" disabled={busy} onClick={() => revokeAssignment(assignment)}>Remove</button>}
          </div>
        ))}
        {editable && (
          <form className="row" onSubmit={assignStaff}>
            <div className="field-grow">
              <label htmlFor="assignment-user">Existing account ID</label>
              <input id="assignment-user" type="number" min="1" value={assignmentForm.user_id} onChange={(event) => setAssignmentForm({ ...assignmentForm, user_id: event.target.value })} required />
            </div>
            <div className="field-grow">
              <label htmlFor="assignment-role">Election role</label>
              <select id="assignment-role" value={assignmentForm.role} onChange={(event) => setAssignmentForm({ ...assignmentForm, role: event.target.value })}>
                <option value="officer">Officer</option>
                <option value="observer">Observer</option>
              </select>
            </div>
            <button className="btn primary" type="submit" disabled={busy}>Assign</button>
          </form>
        )}
      </section>

      <section className="card">
        <h3>Polling stations</h3>
        {stations.map((station) => (
          <div className="row between candidate-row" key={station.id}>
            <span>{station.name} ({station.code}) — {station.constituency ? constituencies.find((item) => item.id === station.constituency)?.name || 'Constituency' : 'General'} · {station.status}</span>
          </div>
        ))}
        {editable && (
          <form className="form" onSubmit={saveStation}>
            <h4>Add polling station</h4>
            <div className="two">
              <div><label htmlFor="station-name">Station name</label><input id="station-name" value={stationForm.name} onChange={(event) => setStationForm({ ...stationForm, name: event.target.value })} required /></div>
              <div><label htmlFor="station-code">Station code</label><input id="station-code" value={stationForm.code} onChange={(event) => setStationForm({ ...stationForm, code: event.target.value })} required /></div>
            </div>
            <div>
              <label htmlFor="station-constituency">Constituency</label>
              <select id="station-constituency" value={stationForm.constituency} onChange={(event) => setStationForm({ ...stationForm, constituency: event.target.value })}>
                <option value="">General</option>
                {constituencies.map((constituency) => <option key={constituency.id} value={constituency.id}>{constituency.name}</option>)}
              </select>
            </div>
            <button className="btn primary" type="submit" disabled={busy}>Add station</button>
          </form>
        )}
      </section>

      <section className="card">
        <h3>Organizations</h3>
        <form className="form" onSubmit={saveOrganization}>
          <div className="two">
            <div><label htmlFor="organization-name">Name</label><input id="organization-name" value={organizationForm.name} onChange={(event) => setOrganizationForm({ ...organizationForm, name: event.target.value })} required /></div>
            <div><label htmlFor="organization-description">Description</label><input id="organization-description" value={organizationForm.description} onChange={(event) => setOrganizationForm({ ...organizationForm, description: event.target.value })} /></div>
          </div>
          <button className="btn" type="submit" disabled={busy}>Add organization</button>
        </form>
      </section>

      <section className="card">
        <h3>{editingElectionId ? 'Edit election' : 'Create election'}</h3>
        <form className="form" onSubmit={saveElection}>
          <div>
            <label htmlFor="election-title">Title</label>
            <input id="election-title" value={electionForm.title} onChange={(event) => setElectionForm({ ...electionForm, title: event.target.value })} maxLength="200" required />
          </div>
          <div>
            <label htmlFor="election-description">Description</label>
            <textarea id="election-description" rows="3" value={electionForm.description} onChange={(event) => setElectionForm({ ...electionForm, description: event.target.value })} />
          </div>
          <div className="two">
            <div>
              <label htmlFor="election-environment">Election environment</label>
              <select id="election-environment" value={electionForm.environment} onChange={(event) => setElectionForm({ ...electionForm, environment: event.target.value, is_simulation: ['national', 'local_government'].includes(event.target.value) ? true : electionForm.is_simulation })}>
                <option value="national">National (simulation)</option>
                <option value="local_government">Local government (simulation)</option>
                <option value="university">University</option>
                <option value="organization">Organization</option>
              </select>
            </div>
            <div>
              <label htmlFor="election-organization">Organization (optional)</label>
              <select id="election-organization" value={electionForm.organization} onChange={(event) => setElectionForm({ ...electionForm, organization: event.target.value })}>
                <option value="">No organization selected</option>
                {organizations.filter((organization) => organization.is_active).map((organization) => (
                  <option key={organization.id} value={organization.id}>{organization.name}</option>
                ))}
              </select>
            </div>
          </div>
          <div className="two">
            <div>
              <label htmlFor="election-scope">Geographic scope</label>
              <select id="election-scope" value={electionForm.scope} onChange={(event) => setElectionForm({ ...electionForm, scope: event.target.value, province: '', district: '' })}>
                <option value="national">National</option>
                <option value="province">Province</option>
                <option value="district">District</option>
              </select>
            </div>
            {electionForm.scope !== 'national' && (
              <div>
                <label htmlFor="election-province">Province</label>
                <select id="election-province" value={electionForm.province} onChange={(event) => setElectionForm({ ...electionForm, province: event.target.value, district: '' })} required>
                  <option value="">Select a province</option>
                  {geography.map((province) => <option key={province.code} value={province.code}>{province.name}</option>)}
                </select>
              </div>
            )}
          </div>
          {electionForm.scope === 'district' && (
            <div>
              <label htmlFor="election-district">District</label>
              <select id="election-district" value={electionForm.district} onChange={(event) => setElectionForm({ ...electionForm, district: event.target.value })} required disabled={!electionForm.province}>
                <option value="">Select a district</option>
                {(geography.find((province) => province.code === electionForm.province)?.districts || []).map((district) => <option key={district} value={district}>{district.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())}</option>)}
              </select>
            </div>
          )}
          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={electionForm.is_simulation}
              disabled={['national', 'local_government'].includes(electionForm.environment)}
              onChange={(event) => setElectionForm({ ...electionForm, is_simulation: event.target.checked })}
            />
            This election uses simulated data
          </label>
          {['national', 'local_government'].includes(electionForm.environment) && (
            <p className="muted">National and local-government elections stay in simulation mode unless authorization is granted and recorded through a future backend workflow.</p>
          )}
          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={electionForm.eligibility_enforced}
              onChange={(event) => setElectionForm({ ...electionForm, eligibility_enforced: event.target.checked })}
            />
            Enforce this election’s voter register
          </label>
          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={electionForm.require_result_verification}
              onChange={(event) => setElectionForm({ ...electionForm, require_result_verification: event.target.checked })}
            />
            Require independent results verification before publication
          </label>
          <div className="two">
            <div>
              <label htmlFor="election-start">Start time</label>
              <input id="election-start" type="datetime-local" value={electionForm.start_time} onChange={(event) => setElectionForm({ ...electionForm, start_time: event.target.value })} required />
            </div>
            <div>
              <label htmlFor="election-end">End time</label>
              <input id="election-end" type="datetime-local" value={electionForm.end_time} onChange={(event) => setElectionForm({ ...electionForm, end_time: event.target.value })} required />
            </div>
          </div>
          <div className="row">
            <button className="btn primary" type="submit" disabled={busy}>{busy ? 'Saving...' : editingElectionId ? 'Save election' : 'Create election'}</button>
            {editingElectionId && <button className="btn" type="button" onClick={() => { setEditingElectionId(null); setElectionForm(blankElection); }}>Cancel edit</button>}
          </div>
        </form>
      </section>

      {selectedElection && (
        <>
          <section className="card">
            <div className="row between">
              <div><h3>{selectedElection.title}</h3><span className="badge">{selectedElection.status}</span></div>
              <div className="row">
                {editable && <button className="btn" type="button" onClick={() => startEditingElection(selectedElection)}>Edit</button>}
                {selectedElection.status === 'draft' && <button className="btn danger" type="button" disabled={busy} onClick={deleteElection}>Delete draft</button>}
              </div>
            </div>
            <h4>Lifecycle</h4>
            <div className="row">
              {lifecycleActions.map((action) => (
                <button
                  className={`btn ${action === 'cancel' ? 'danger' : 'primary'}`}
                  type="button"
                  key={action}
                  disabled={busy}
                  onClick={() => runLifecycleAction(action)}
                >{actionLabels[action]}</button>
              ))}
            </div>
          </section>

          <section className="card">
            <h3>Positions</h3>
            {!editable && <p className="msg info">Positions and candidates can only be changed before voting opens.</p>}
            {positions.map((position) => (
              <article className="card pressed" key={position.id}>
                <div className="row between">
                  <div><h4>{position.title}</h4><p className="muted">{position.description || 'No description'}</p></div>
                  {editable && <div className="row">
                    <button className="btn" type="button" onClick={() => { setEditingPositionId(position.id); setPositionForm({ title: position.title, description: position.description || '', constituency: position.constituency ? String(position.constituency) : '', max_votes: position.max_votes, order: position.order }); }}>Edit</button>
                    <button className="btn danger" type="button" disabled={busy} onClick={() => deletePosition(position)}>Delete</button>
                  </div>}
                </div>
              </article>
            ))}
            {editable && (
              <form className="form" onSubmit={savePosition}>
                <h4>{editingPositionId ? 'Edit position' : 'Add position'}</h4>
                <div className="two">
                  <div><label htmlFor="position-title">Title</label><input id="position-title" value={positionForm.title} onChange={(event) => setPositionForm({ ...positionForm, title: event.target.value })} required /></div>
                  <div><label htmlFor="position-description">Description</label><input id="position-description" value={positionForm.description} onChange={(event) => setPositionForm({ ...positionForm, description: event.target.value })} /></div>
                </div>
                <div>
                  <label htmlFor="position-constituency">Constituency (optional)</label>
                  <select id="position-constituency" value={positionForm.constituency} onChange={(event) => setPositionForm({ ...positionForm, constituency: event.target.value })}>
                    <option value="">All eligible voters</option>
                    {constituencies.map((constituency) => <option key={constituency.id} value={constituency.id}>{constituency.name}</option>)}
                  </select>
                </div>
                <div className="two">
                  <div><label htmlFor="position-max-votes">Maximum selections</label><input id="position-max-votes" type="number" min="1" max="1" value={positionForm.max_votes} onChange={(event) => setPositionForm({ ...positionForm, max_votes: event.target.value })} required /><small className="muted">The current voting API supports one selection per position.</small></div>
                  <div><label htmlFor="position-order">Display order</label><input id="position-order" type="number" min="0" value={positionForm.order} onChange={(event) => setPositionForm({ ...positionForm, order: event.target.value })} required /></div>
                </div>
                <div className="row">
                  <button className="btn primary" type="submit" disabled={busy}>{editingPositionId ? 'Save position' : 'Add position'}</button>
                  {editingPositionId && <button className="btn" type="button" onClick={() => { setEditingPositionId(null); setPositionForm(blankPosition); }}>Cancel edit</button>}
                </div>
              </form>
            )}
          </section>

          <section className="card">
            <h3>Constituencies and voter register</h3>
            <p className="muted">
              {selectedElection.eligibility_enforced
                ? 'Only verified voters on this register can access the ballot.'
                : 'Register enforcement is off. Existing account-level eligibility rules remain in effect.'}
            </p>
            {constituencies.map((constituency) => (
              <p className="candidate-row" key={constituency.id}>
                <strong>{constituency.name}</strong> <span className="muted">({constituency.code})</span>
                {constituency.description && <><br /><span className="muted">{constituency.description}</span></>}
              </p>
            ))}
            {editable && (
              <form className="form" onSubmit={saveConstituency}>
                <h4>Add constituency</h4>
                <div className="two">
                  <div><label htmlFor="constituency-name">Name</label><input id="constituency-name" value={constituencyForm.name} onChange={(event) => setConstituencyForm({ ...constituencyForm, name: event.target.value })} required /></div>
                  <div><label htmlFor="constituency-code">Code</label><input id="constituency-code" value={constituencyForm.code} onChange={(event) => setConstituencyForm({ ...constituencyForm, code: event.target.value })} required /></div>
                </div>
                <div><label htmlFor="constituency-description">Description</label><input id="constituency-description" value={constituencyForm.description} onChange={(event) => setConstituencyForm({ ...constituencyForm, description: event.target.value })} /></div>
                <button className="btn primary" type="submit" disabled={busy}>Add constituency</button>
              </form>
            )}
            {selectedElection.eligibility_enforced && (
              <>
                <h4>Eligible voters ({eligibility.length})</h4>
                {eligibility.map((record) => (
                  <div className="row between candidate-row" key={record.id}>
                    <span>{record.voter_name} <small className="muted">({record.username}, ID {record.voter_id})</small>
                      {record.constituency_name && <small className="muted"> — {record.constituency_name}</small>}
                    </span>
                    {editable && <button className="btn danger" type="button" disabled={busy} onClick={() => revokeVoter(record)}>Remove</button>}
                  </div>
                ))}
                {editable && (
                  <form className="row" onSubmit={assignVoter}>
                    <div className="field-grow">
                      <label htmlFor="eligibility-voter-id">Verified voter account ID</label>
                      <input id="eligibility-voter-id" type="number" min="1" value={voterId} onChange={(event) => setVoterId(event.target.value)} required />
                    </div>
                    <div className="field-grow">
                      <label htmlFor="eligibility-constituency">Constituency</label>
                      <select id="eligibility-constituency" value={eligibilityConstituency} onChange={(event) => setEligibilityConstituency(event.target.value)}>
                        <option value="">All constituencies</option>
                        {constituencies.map((constituency) => <option key={constituency.id} value={constituency.id}>{constituency.name}</option>)}
                      </select>
                    </div>
                    <button className="btn primary" type="submit" disabled={busy}>Add to register</button>
                  </form>
                )}
              </>
            )}
          </section>

          <section className="card">
            <h3>Candidates</h3>
            {!editable && <p className="msg info">Candidates can only be changed before voting opens.</p>}
            {candidates.map((candidate) => (
              <article className="row between candidate-row" key={candidate.id}>
                <div><strong>{candidate.full_name}</strong> — {candidate.position_title}<br /><small className="muted">{candidate.is_approved ? 'Approved' : 'Awaiting approval'} · {candidate.manifesto || 'No manifesto'}</small></div>
                {editable && <div className="row">
                  <button className="btn" type="button" onClick={() => { setEditingCandidateId(candidate.id); setCandidateForm({ user: candidate.user, position: candidate.position_id, manifesto: candidate.manifesto || '', photo: null }); }}>Edit</button>
                  <button className="btn danger" type="button" disabled={busy} onClick={() => deleteCandidate(candidate)}>Remove</button>
                </div>}
              </article>
            ))}
            {editable && (
              <form className="form" onSubmit={saveCandidate}>
                <h4>{editingCandidateId ? 'Edit candidate' : 'Add candidate'}</h4>
                <p className="muted">Enter the user ID of an existing account with the candidate role. Candidate accounts cannot be created through the current API.</p>
                <div className="two">
                  <div><label htmlFor="candidate-user">Candidate user ID</label><input id="candidate-user" type="number" min="1" value={candidateForm.user} onChange={(event) => setCandidateForm({ ...candidateForm, user: event.target.value })} required /></div>
                  <div><label htmlFor="candidate-position">Position</label><select id="candidate-position" value={candidateForm.position} onChange={(event) => setCandidateForm({ ...candidateForm, position: event.target.value })} required><option value="">Choose a position</option>{positions.map((position) => <option key={position.id} value={position.id}>{position.title}</option>)}</select></div>
                </div>
                <div><label htmlFor="candidate-manifesto">Manifesto</label><textarea id="candidate-manifesto" rows="3" value={candidateForm.manifesto} onChange={(event) => setCandidateForm({ ...candidateForm, manifesto: event.target.value })} /></div>
                <div><label htmlFor="candidate-photo">Photo (optional)</label><input id="candidate-photo" type="file" accept="image/*" onChange={(event) => setCandidateForm({ ...candidateForm, photo: event.target.files?.[0] || null })} /></div>
                <div className="row">
                  <button className="btn primary" type="submit" disabled={busy || positions.length === 0}>{editingCandidateId ? 'Save candidate' : 'Add candidate'}</button>
                  {editingCandidateId && <button className="btn" type="button" onClick={() => { setEditingCandidateId(null); setCandidateForm(blankCandidate); }}>Cancel edit</button>}
                </div>
              </form>
            )}
          </section>
        </>
      )}
    </>
    </LocalizedContent>
  );
}
