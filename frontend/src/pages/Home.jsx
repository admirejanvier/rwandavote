import { Link } from 'react-router-dom';
import { LocalizedContent } from '../i18n.jsx';

const steps = [
  { title: 'Register', text: 'Create your account with your National ID. You must be 18 or older.' },
  { title: 'Get verified', text: 'An election officer checks your identity before you can vote.' },
  { title: 'Vote', text: 'Pick your candidate once per position. Your choice stays anonymous.' },
  { title: 'See results', text: 'Once the election is published, view the counts for every candidate.' },
];

export default function Home() {
  return (
    <LocalizedContent>
    <>
      <section className="card hero">
        <h1>Community elections, built for Rwanda</h1>
        <p className="muted">
          RwandaVote is a prototype for elections run by organisations and communities.
          It is not an official government service or an authorised public election system.
        </p>
        <div className="row">
          <Link to="/register" className="btn primary">Register to vote</Link>
          <Link to="/login" className="btn">Log in</Link>
        </div>
      </section>

      <h2>How it works</h2>
      <div className="grid">
        {steps.map((s) => (
          <article className="card pressed" key={s.title} style={{ margin: 0 }}>
            <h3>{s.title}</h3>
            <p className="muted" style={{ margin: 0 }}>{s.text}</p>
          </article>
        ))}
      </div>
    </>
    </LocalizedContent>
  );
}
