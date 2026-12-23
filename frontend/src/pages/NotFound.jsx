import { Link } from 'react-router-dom';
import { LocalizedContent } from '../i18n.jsx';

export default function NotFoundPage() {
  return (
    <LocalizedContent>
    <section className="card narrow center">
      <h2>Page not found</h2>
      <p className="muted">The page you requested does not exist.</p>
      <Link className="btn primary" to="/">Go to home</Link>
    </section>
    </LocalizedContent>
  );
}
