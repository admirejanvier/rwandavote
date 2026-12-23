import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';
import { apiRequest } from '../api.js';
import { LocalizedContent } from '../i18n.jsx';

const emptyForm = {
  username: '',
  email: '',
  account_type: 'voter',
  password: '',
  password_confirm: '',
  first_name: '',
  last_name: '',
  national_id: '',
  phone_number: '',
  date_of_birth: '',
  province: '',
  district: '',
};

export default function RegisterPage() {
  const navigate = useNavigate();
  const { register } = useAuth();
  const [showPasswords, setShowPasswords] = useState(false);
  const [form, setForm] = useState(emptyForm);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [geography, setGeography] = useState([]);
  const [geographyError, setGeographyError] = useState('');

  useEffect(() => {
    apiRequest('/auth/geography/', { method: 'GET' })
      .then((data) => setGeography(data.provinces || []))
      .catch((requestError) => setGeographyError(
        requestError.message || 'Unable to load province and district choices.'
      ));
  }, []);

  const selectedProvince = geography.find((item) => item.code === form.province);

  const handleChange = (event) => {
    const { name, value } = event.target;
    setForm((prev) => ({ ...prev, [name]: value }));
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError('');
    const nationalId = /^\d{16}$/;
    const rwandanPhone = /^(\+250|0)7[2389]\d{7}$/;
    const birthDate = new Date(`${form.date_of_birth}T00:00:00`);
    const today = new Date();
    let age = today.getFullYear() - birthDate.getFullYear();
    if (
      today.getMonth() < birthDate.getMonth()
      || (today.getMonth() === birthDate.getMonth() && today.getDate() < birthDate.getDate())
    ) age -= 1;

    if (!nationalId.test(form.national_id)) {
      setError('National ID must be exactly 16 digits.');
      return;
    }
    if (!rwandanPhone.test(form.phone_number)) {
      setError('Enter a valid Rwandan phone number, for example 0788123456 or +250788123456.');
      return;
    }
    if (age < 18 || Number.isNaN(age)) {
      setError('You must be at least 18 years old to register.');
      return;
    }
    if (form.password !== form.password_confirm) {
      setError('Passwords do not match.');
      return;
    }

    setLoading(true);
    setMessage('');

    try {
      const result = await register(form);
      setMessage(result.message);
      setForm(emptyForm);
      navigate('/login', { state: { message: result.message } });
    } catch (err) {
      setError(err.message || 'Registration failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <LocalizedContent>
    <section className="card wide">
      <h2>Create an account</h2>
      {message ? <div className="msg ok" role="status" aria-live="polite">{message}</div> : null}
      {error ? <div className="msg error" role="alert" aria-live="polite">{error}</div> : null}
      <p className="muted">Use a 16-digit National ID, a valid Rwandan mobile number, and a password of at least 8 characters.</p>

      <form className="form" onSubmit={handleSubmit}>
        <div className="two">
          <div>
            <label htmlFor="first_name">First name</label>
            <input id="first_name" name="first_name" value={form.first_name} onChange={handleChange} required />
          </div>
          <div>
            <label htmlFor="last_name">Last name</label>
            <input id="last_name" name="last_name" value={form.last_name} onChange={handleChange} required />
          </div>
        </div>

        <div className="two">
          <div>
            <label htmlFor="username">Username</label>
            <input id="username" name="username" value={form.username} onChange={handleChange} required />
          </div>
          <div>
            <label htmlFor="email">Email</label>
            <input id="email" type="email" name="email" value={form.email} onChange={handleChange} required />
          </div>
        </div>

        <div>
          <label htmlFor="account_type">Account type</label>
          <select id="account_type" name="account_type" value={form.account_type} onChange={handleChange} required>
            <option value="voter">Voter</option>
            <option value="candidate">Candidate</option>
          </select>
          <p className="muted">
            Candidate registration does not grant voting rights or bypass officer identity and application review.
          </p>
        </div>

        <div className="two">
          <div>
            <label htmlFor="password">Password</label>
            <input id="password" type={showPasswords ? 'text' : 'password'} name="password" value={form.password} onChange={handleChange} minLength="8" required />
          </div>
          <div>
            <label htmlFor="password_confirm">Confirm password</label>
            <input id="password_confirm" type={showPasswords ? 'text' : 'password'} name="password_confirm" value={form.password_confirm} onChange={handleChange} minLength="8" required />
          </div>
        </div>
        <button className="text-button" type="button" aria-label={showPasswords ? 'Hide passwords' : 'Show passwords'} aria-pressed={showPasswords} onClick={() => setShowPasswords((visible) => !visible)}>
          {showPasswords ? 'Hide passwords' : 'Show passwords'}
        </button>

        <div className="two">
          <div>
            <label htmlFor="national_id">National ID</label>
            <input id="national_id" name="national_id" inputMode="numeric" pattern="\d{16}" maxLength="16" title="Enter exactly 16 digits." value={form.national_id} onChange={handleChange} required />
          </div>
          <div>
            <label htmlFor="phone_number">Phone number</label>
            <input id="phone_number" name="phone_number" type="tel" pattern="(\+250|0)7[2389][0-9]{7}" title="Use a number such as 0788123456 or +250788123456." value={form.phone_number} onChange={handleChange} required />
          </div>
        </div>

        <div>
          <label htmlFor="date_of_birth">Date of birth</label>
          <input id="date_of_birth" type="date" name="date_of_birth" value={form.date_of_birth} onChange={handleChange} required />
        </div>

        <div className="two">
          <div>
            <label htmlFor="province">Province</label>
            <select id="province" name="province" value={form.province} onChange={(event) => setForm((prev) => ({ ...prev, province: event.target.value, district: '' }))} required>
              <option value="">Select a province</option>
              {geography.map((province) => <option key={province.code} value={province.code}>{province.name}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="district">District</label>
            <select id="district" name="district" value={form.district} onChange={handleChange} disabled={!selectedProvince} required>
              <option value="">Select a district</option>
              {(selectedProvince?.districts || []).map((district) => <option key={district} value={district}>{district.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())}</option>)}
            </select>
          </div>
        </div>
        {geographyError && <p className="msg error" role="alert">{geographyError}</p>}

        <button className="btn primary" disabled={loading || geography.length === 0}>
          {loading ? 'Creating account...' : 'Register'}
        </button>
      </form>

      <p className="muted" style={{ marginTop: '16px' }}>
        Already registered? <Link to="/login">Log in</Link>
      </p>
    </section>
    </LocalizedContent>
  );
}
