// Measure the cold JS/CSS closure of each representative route from a Vite build.
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, resolve, relative, isAbsolute } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { gzipSync } from 'node:zlib';
import { parseArgs } from 'node:util';

export function measureRoutes(dist, config) {
  const manifest = JSON.parse(readFileSync(resolve(dist, '.vite/manifest.json'), 'utf8'));
  if (!manifest[config.entry]?.isEntry) throw new Error(`Missing entry: ${config.entry}`);
  if (!Array.isArray(config.routes) || !config.routes.length) throw new Error('No route budgets configured');
  const sizes = new Map();
  function size(file) {
    if (!sizes.has(file)) {
      const path = resolve(dist, file);
      const rel = relative(dist, path);
      if (isAbsolute(rel) || rel === '..' || rel.startsWith('../') || rel.startsWith('..\\')) {
        throw new Error(`Asset outside dist: ${file}`);
      }
      const bytes = readFileSync(path);
      sizes.set(file, { raw: bytes.length, gzip: gzipSync(bytes, { level: 9 }).length });
    }
    return sizes.get(file);
  }
  function closure(keys) {
    const seen = new Set();
    const files = new Set();
    function visit(key) {
      if (seen.has(key)) return;
      seen.add(key);
      const item = manifest[key];
      if (!item?.file) throw new Error(`Missing manifest item: ${key}`);
      files.add(item.file);
      for (const css of item.css ?? []) files.add(css);
      for (const imported of item.imports ?? []) visit(imported);
    }
    keys.forEach(visit);
    return { seen, files };
  }
  const home = closure([config.entry]);
  const dynamicEntries = new Set([...home.seen].flatMap(key => manifest[key].dynamicImports ?? []));
  return config.routes.map(route => {
    if (!Number.isSafeInteger(route.maxGzipBytes) || route.maxGzipBytes <= 0) {
      throw new Error(`Invalid budget for ${route.name}`);
    }
    if (route.module && (!dynamicEntries.has(route.module) || home.seen.has(route.module))) {
      throw new Error(`Route ${route.name} is not a separate dynamic entry: ${route.module}`);
    }
    const { files } = closure([config.entry, ...(route.module ? [route.module] : [])]);
    const totals = { jsRaw: 0, jsGzip: 0, cssRaw: 0, cssGzip: 0 };
    for (const file of [...files].sort()) {
      const kind = /\.m?js$/.test(file) ? 'js' : /\.css$/.test(file) ? 'css' : null;
      if (!kind) continue;
      const { raw, gzip } = size(file);
      totals[kind + 'Raw'] += raw;
      totals[kind + 'Gzip'] += gzip;
    }
    const gzipBytes = totals.jsGzip + totals.cssGzip;
    return { name: route.name, ...totals, gzipBytes, maxGzipBytes: route.maxGzipBytes,
      passed: gzipBytes <= route.maxGzipBytes, files: [...files].sort() };
  });
}

function main() {
  const { values } = parseArgs({ options: {
    dist: { type: 'string' }, config: { type: 'string' }, report: { type: 'string' },
  } });
  const frontend = resolve(dirname(fileURLToPath(import.meta.url)), '..');
  const config = JSON.parse(readFileSync(values.config ?? resolve(frontend, 'performance-budgets.json'), 'utf8'));
  const routes = measureRoutes(resolve(values.dist ?? resolve(frontend, 'dist')), config);
  console.table(routes.map(({ name, jsRaw, jsGzip, cssGzip, gzipBytes, maxGzipBytes, passed }) =>
    ({ route: name, jsRaw, jsGzip, cssGzip, gzipBytes, maxGzipBytes, passed })));
  if (values.report) writeFileSync(values.report, JSON.stringify({ routes }, null, 2) + '\n');
  for (const route of routes.filter(route => !route.passed)) {
    console.error(`Performance budget exceeded: ${route.name}: ${route.gzipBytes} > ${route.maxGzipBytes} gzip bytes`);
    process.exitCode = 1;
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  try { main(); } catch (error) {
    console.error(`Performance budget check failed: ${error.message}`);
    process.exitCode = 1;
  }
}
