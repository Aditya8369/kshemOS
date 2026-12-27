import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createElement as h, lazy, Suspense } from 'react';
import { renderToString } from 'react-dom/server';
import { RouteErrorBoundary, RouteLoading } from './components/RouteBoundary.js';

test('pending lazy route renders an accessible loading status', () => {
  const Pending = lazy(() => new Promise(() => {}));
  const html = renderToString(h(Suspense, { fallback: h(RouteLoading) }, h(Pending)));
  assert.match(html, /role="status"/);
  assert.match(html, /Loading page/);
});

test('route error boundary offers working home and reload callbacks without exposing the error', () => {
  const calls = [];
  const boundary = new RouteErrorBoundary({ children: 'page', onHome: () => calls.push('home'), onReload: () => calls.push('reload') });
  assert.equal(boundary.render(), 'page');
  boundary.state = RouteErrorBoundary.getDerivedStateFromError(new Error('sensitive detail'));
  const tree = boundary.render();
  const html = renderToString(tree);
  assert.match(html, /role="alert"/);
  assert.match(html, /Return home/);
  assert.match(html, /Reload application/);
  assert.doesNotMatch(html, /sensitive detail/);
  tree.props.children[1].props.children.forEach(button => button.props.onClick());
  assert.deepEqual(calls, ['home', 'reload']);
});

test('App keeps the shell outside the route boundary, resets it on navigation and preserves portal and deep links', () => {
  const app = readFileSync(new URL('./App.jsx', import.meta.url), 'utf8');
  assert.match(app, /<Shell[^>]*>\s*<RouteErrorBoundary/);
  assert.match(app, /key=\{activeView === 'portal' \? `portal:\$\{portal\}` : activeView\}/);
  assert.match(app, /<Suspense fallback=\{<RouteLoading \/>\}>\s*\{renderContent\(\)\}/);
  assert.match(app, /onHome=\{\(\) => setActiveView\('home'\)\}/);
  assert.match(app, /params.get\('token'\) \|\| params.get\('view'\) === 'evidence-upload'/);
  assert.match(app, /portal === 'citizen' \? <CitizenPortal[^>]*> : <OfficerCommandCenter \/>/);
  assert.match(app, /return <HomePage setActiveView=\{setActiveView\} \/>/);
});
