import { Component, createElement as h } from 'react';

const panel = 'rounded-xl border border-slate-200 bg-white p-6 text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100';
const button = 'rounded-lg border px-4 py-2 focus-visible:outline-2 focus-visible:outline-offset-2';

export function RouteLoading() {
  return h('div', { role: 'status', 'aria-live': 'polite', className: panel },
    'Loading page…');
}

// A failed lazy import is cached by React. Navigation to another view resets
// this boundary; a full reload is the recovery path for the failed import.
export class RouteErrorBoundary extends Component {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return h('section', { className: panel },
      h('p', { role: 'alert' }, 'This page could not be loaded. You can navigate home or reload the application.'),
      h('div', { className: 'mt-4 flex flex-wrap gap-3' },
        h('button', { type: 'button', className: button, onClick: this.props.onHome }, 'Return home'),
        h('button', { type: 'button', className: button, onClick: this.props.onReload }, 'Reload application')));
  }
}
