import { Component } from 'react';

export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  render() {
    if (this.state.error) {
      return (
        <main>
          <section className="card narrow">
            <h1>Something went wrong</h1>
            <p className="msg error" role="alert">This page could not be displayed. Reload the page to try again.</p>
            <button className="btn primary" type="button" onClick={() => window.location.reload()}>Reload</button>
          </section>
        </main>
      );
    }
    return this.props.children;
  }
}
