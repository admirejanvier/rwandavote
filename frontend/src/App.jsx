import { Link, NavLink, Navigate, Route, Routes } from 'react-router-dom';
import AdminLayout from './components/AdminLayout.jsx';
import ProtectedRoute from './components/ProtectedRoute.jsx';
import { I18nProvider, LocalizedContent, useI18n } from './i18n.jsx';
import { AuthProvider, useAuth } from './context/AuthContext.jsx';
import AccountPage from './pages/Account.jsx';
import AdminDashboardPage from './pages/AdminDashboard.jsx';
import AuditPage from './pages/Audit.jsx';
import CandidatePage from './pages/Candidate.jsx';
import DashboardPage from './pages/Dashboard.jsx';
import ElectionDetailPage from './pages/ElectionDetail.jsx';
import ElectionManagementPage from './pages/ElectionManagement.jsx';
import Home from './pages/Home.jsx';
import LoginPage from './pages/Login.jsx';
import NotFoundPage from './pages/NotFound.jsx';
import OperationsPage from './pages/Operations.jsx';
import OfficerPage from './pages/Officer.jsx';
import RegisterPage from './pages/Register.jsx';
import ResultsPage from './pages/Results.jsx';
import VotePage from './pages/Vote.jsx';

const staffRoles = ['officer', 'admin'];
const auditRoles = ['admin', 'security_auditor', 'results_officer'];

function Layout() {
  const { user, logout } = useAuth();
  const { language, setLanguage, t } = useI18n();

  return (
    <>
      <header className="nav">
        <Link to="/" className="brand">RwandaVote</Link>
        <nav>
          <NavLink to="/" end>{t('home')}</NavLink>
          {user ? (
            <>
              {user.role !== 'admin' && <NavLink to="/dashboard">{t('dashboard')}</NavLink>}
              <NavLink to="/account">{t('account')}</NavLink>
              {user.role === 'officer' && <NavLink to="/officer">{t('officerTools')}</NavLink>}
              {['officer', 'observer'].includes(user.role) && <NavLink to="/operations">{t('operations')}</NavLink>}
              {user.role === 'candidate' && <NavLink to="/candidate">{t('candidacy')}</NavLink>}
              {user.role === 'admin' && <NavLink to="/admin/dashboard">{t('adminDashboard')}</NavLink>}
              {user.role !== 'admin' && auditRoles.includes(user.role) && <NavLink to="/audit">{t('auditLog')}</NavLink>}
              <button className="btn" type="button" onClick={logout}>{t('logOut')}</button>
            </>
          ) : (
            <>
              <NavLink to="/login">{t('logIn')}</NavLink>
              <NavLink to="/register">{t('register')}</NavLink>
            </>
          )}
          <label className="language-control">
            <span className="visually-hidden">Language</span>
            <select value={language} onChange={(event) => setLanguage(event.target.value)} aria-label="Language">
              <option value="en">English</option>
              <option value="rw">Kinyarwanda</option>
              <option value="fr">Français</option>
            </select>
          </label>
        </nav>
      </header>
      <main>
        <LocalizedContent>
          <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/login" element={user ? <Navigate to="/dashboard" replace /> : <LoginPage />} />
          <Route path="/register" element={user ? <Navigate to="/dashboard" replace /> : <RegisterPage />} />
          <Route
            path="/dashboard"
            element={user?.role === 'admin' ? <Navigate to="/admin/dashboard" replace /> : (
              <ProtectedRoute>
                <DashboardPage />
              </ProtectedRoute>
            )}
          />
          <Route
            path="/admin"
            element={
              <ProtectedRoute roles={['admin']}>
                <AdminLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Navigate to="dashboard" replace />} />
            <Route path="dashboard" element={<AdminDashboardPage />} />
            <Route path="elections" element={<ElectionManagementPage />} />
            <Route path="officer" element={<OfficerPage />} />
            <Route path="operations" element={<OperationsPage />} />
            <Route path="audit" element={<AuditPage />} />
          </Route>
          <Route
            path="/results/:id"
            element={
              <ProtectedRoute>
                <ResultsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/elections/:id"
            element={<ProtectedRoute><ElectionDetailPage /></ProtectedRoute>}
          />
          <Route
            path="/elections/:id/vote"
            element={
              <ProtectedRoute roles={['voter']}>
                <VotePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/officer"
            element={user?.role === 'admin'
              ? <Navigate to="/admin/officer" replace />
              : <ProtectedRoute roles={staffRoles}><OfficerPage /></ProtectedRoute>}
          />
          <Route
            path="/audit"
            element={user?.role === 'admin' ? <Navigate to="/admin/audit" replace /> : (
              <ProtectedRoute roles={auditRoles}>
                <AuditPage />
              </ProtectedRoute>
            )}
          />
          <Route
            path="/candidate"
            element={
              <ProtectedRoute roles={['candidate']}>
                <CandidatePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/operations"
            element={user?.role === 'admin' ? <Navigate to="/admin/operations" replace /> : (
              <ProtectedRoute roles={['officer', 'observer', 'admin']}>
                <OperationsPage />
              </ProtectedRoute>
            )}
          />
          <Route
            path="/account"
            element={<ProtectedRoute><AccountPage /></ProtectedRoute>}
          />
          <Route path="*" element={<NotFoundPage />} />
          </Routes>
        </LocalizedContent>
      </main>
    </>
  );
}

export default function App() {
  return (
    <I18nProvider>
      <AuthProvider>
        <Layout />
      </AuthProvider>
    </I18nProvider>
  );
}
