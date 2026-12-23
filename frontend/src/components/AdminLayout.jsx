import { NavLink, Outlet } from 'react-router-dom';
import { useI18n } from '../i18n.jsx';

const adminSections = [
  { to: '/admin/dashboard', key: 'adminOverview' },
  { to: '/admin/elections', key: 'manageElections' },
  { to: '/admin/officer', key: 'officerTools' },
  { to: '/admin/operations', key: 'operations' },
  { to: '/admin/audit', key: 'auditLog' },
];

export default function AdminLayout() {
  const { t } = useI18n();

  return (
    <div className="admin-shell">
      <header className="admin-heading">
        <div>
          <p className="admin-eyebrow">{t('adminWorkspace')}</p>
          <h1>{t('adminDashboard')}</h1>
        </div>
        <p className="muted">{t('prototypeOverview')}</p>
      </header>
      <nav className="admin-nav" aria-label={t('adminNavigation')}>
        {adminSections.map(({ to, key }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) => `admin-nav-link${isActive ? ' active' : ''}`}
          >
            {t(key)}
          </NavLink>
        ))}
      </nav>
      <div className="admin-content">
        <Outlet />
      </div>
    </div>
  );
}
