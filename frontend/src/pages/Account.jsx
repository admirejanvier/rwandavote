import { useAuth } from '../context/AuthContext.jsx';
import { LocalizedContent } from '../i18n.jsx';

export default function AccountPage() {
  const { user } = useAuth();
  return (
    <LocalizedContent>
    <section className="card narrow">
      <h2>Account</h2>
      <dl className="account-details">
        <dt>Name</dt><dd>{[user?.first_name, user?.last_name].filter(Boolean).join(' ') || 'Not provided'}</dd>
        <dt>Username</dt><dd>{user?.username}</dd>
        <dt>Email</dt><dd>{user?.email}</dd>
        <dt>Role</dt><dd>{user?.role}</dd>
        <dt>Verification</dt><dd>{user?.is_verified ? 'Verified' : 'Pending verification'}</dd>
        {user?.national_id && <><dt>National ID</dt><dd>{user.national_id}</dd></>}
        {user?.phone_number && <><dt>Phone</dt><dd>{user.phone_number}</dd></>}
      </dl>
      <div className="msg info">
        Password changes are not available yet because the backend does not provide a change-password endpoint.
      </div>
    </section>
    </LocalizedContent>
  );
}
