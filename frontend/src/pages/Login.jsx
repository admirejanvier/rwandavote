import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';
import { LocalizedContent } from '../i18n.jsx';

export default function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { login, completeLogin } = useAuth();
  const [showPassword, setShowPassword] = useState(false);
  const [form, setForm] = useState({ username: '', password: '' });
  const [challenge, setChallenge] = useState(null);
  const [code, setCode] = useState('');
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleChange = (event) => {
    const { name, value } = event.target;
    setForm((prev) => ({ ...prev, [name]: value }));
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setLoading(true);
    setError('');

    try {
      if (challenge) {
        await completeLogin({ challenge_id: challenge.challenge_id, code });
        navigate(location.state?.from || '/dashboard', { replace: true });
        return;
      }
      const result = await login(form);
      if (result.mfa_required) {
        setChallenge(result);
        setNotice(result.development_code
          ? 'Local development sign-in code is shown below. It expires in 5 minutes.'
          : `A six-digit sign-in code was sent to ${result.destination}.`);
        return;
      }
      navigate(location.state?.from || '/dashboard', { replace: true });
    } catch (err) {
      setError(err.message || 'Unable to log in right now.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <LocalizedContent>
    <section className="card narrow">
      <h2>Log in</h2>
      {location.state?.message && <div className="msg ok" role="status" aria-live="polite">{location.state.message}</div>}
      {notice && <div className="msg info" role="status" aria-live="polite">{notice}</div>}
      {error ? <div className="msg error" role="alert" aria-live="polite">{error}</div> : null}
      {challenge?.development_code && (
        <div className="msg info" role="status" aria-live="polite">
          <strong>Development email code:</strong>{' '}
          <code className="development-code">{challenge.development_code}</code>
          <button
            className="text-button"
            type="button"
            onClick={() => setCode(challenge.development_code)}
          >
            Use this code
          </button>
        </div>
      )}

      <form className="form" onSubmit={handleSubmit}>
        {!challenge && <div>
          <label htmlFor="username">Username</label>
          <input
            id="username"
            name="username"
            value={form.username}
            onChange={handleChange}
            required
          />
        </div>}

        {!challenge && <div>
          <label htmlFor="password">Password</label>
          <input
            id="password"
            type={showPassword ? 'text' : 'password'}
            name="password"
            value={form.password}
            onChange={handleChange}
            required
          />
          <button className="text-button" type="button" aria-label={showPassword ? 'Hide password' : 'Show password'} aria-pressed={showPassword} onClick={() => setShowPassword((visible) => !visible)}>
            {showPassword ? 'Hide password' : 'Show password'}
          </button>
        </div>}

        {challenge && (
          <div>
            <label htmlFor="login-code">Six-digit sign-in code</label>
            <input
              id="login-code"
              inputMode="numeric"
              autoComplete="one-time-code"
              pattern="[0-9]{6}"
              maxLength="6"
              value={code}
              onChange={(event) => setCode(event.target.value)}
              required
            />
          </div>
        )}

        <button className="btn primary" disabled={loading}>
          {loading ? 'Checking...' : challenge ? 'Verify code and log in' : 'Log in'}
        </button>
        {challenge && <button className="btn" type="button" onClick={() => { setChallenge(null); setCode(''); setNotice(''); setError(''); }}>Start over</button>}
      </form>

      <p className="muted" style={{ marginTop: '16px' }}>
        No account yet? <Link to="/register">Register here</Link>
      </p>
    </section>
    </LocalizedContent>
  );
}
