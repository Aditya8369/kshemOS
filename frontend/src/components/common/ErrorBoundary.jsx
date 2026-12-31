import React from 'react';

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  componentDidCatch(error, info) {
    // Report only safe diagnostic metadata. Never send component props or user data.
    const telemetry = {
      type: 'frontend_component_error',
      message: String(error?.message || 'Unknown error').slice(0, 200),
      componentStack: String(info?.componentStack || '').slice(0, 1000),
      timestamp: new Date().toISOString(),
    };

    console.error('[Frontend Error]', telemetry);
  }

  handleRetry = () => {
    this.setState({ hasError: false });
  };

  render() {
    if (this.state.hasError) {
      return (
        <main role="alert" aria-live="assertive">
          <h2>Something went wrong</h2>
          <p>This section could not be displayed. You can try again.</p>
          <button type="button" onClick={this.handleRetry}>
            Try again
          </button>
        </main>
      );
    }

    return this.props.children;
  }
}
