import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';

export default function ProtectedRoute({ children, roles }) {
  const { user, loading, sessionError, reloadUser } = useAuth();
  const location = useLocation();

  if (loading) {
    return <div className="card" role="status">Checking your session...</div>;
  }

  if (sessionError) {
    return (
      <section className="card narrow">
        <div className="msg error" role="alert">{sessionError}</div>
        <button className="btn" type="button" onClick={reloadUser}>Retry</button>
      </section>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }

  if (roles && !roles.includes(user.role)) {
    return <Navigate to="/dashboard" replace />;
  }

  return children;
}
