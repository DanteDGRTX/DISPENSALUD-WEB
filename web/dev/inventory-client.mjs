// Static React development server. No Node process is required in production.
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {resolve, sep, dirname} from 'node:path';
import {fileURLToPath} from 'node:url';

const args = process.argv.slice(2);
if (!args.includes('--emulators'))
  throw Error(
    'Este cliente separado admite solo --emulators; la web principal mantiene el acceso real.',
  );
const option = (name, fallback) =>
  Number(args.find((value) => value.startsWith(name + '='))?.split('=')[1] ?? fallback);
const port = option('--port', 5173),
  apiPort = option('--api-port', 8000);
if (![port, apiPort].every((value) => Number.isInteger(value) && value >= 1024 && value <= 65535))
  throw Error('Puerto local no válido.');
const web = resolve(dirname(fileURLToPath(import.meta.url)), '..'),
  staticRoot = resolve(web, 'portal/static');
const apiOrigin = `http://127.0.0.1:${apiPort}`;
const mime = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.png': 'image/png',
  '.svg': 'image/svg+xml',
  '.woff2': 'font/woff2',
  '.jpg': 'image/jpeg',
};
const server = createServer(async (request, response) => {
  response.setHeader('Cache-Control', 'no-store');
  response.setHeader('X-Content-Type-Options', 'nosniff');
  response.setHeader('Referrer-Policy', 'no-referrer');
  response.setHeader(
    'Content-Security-Policy',
    `default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; connect-src 'self' ${apiOrigin} http://127.0.0.1:9098; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'`,
  );
  if (!['GET', 'HEAD'].includes(request.method)) {
    response.writeHead(405);
    response.end();
    return;
  }
  try {
    const path = decodeURIComponent(new URL(request.url, 'http://localhost').pathname);
    if (path === '/runtime.json') {
      response.setHeader('Content-Type', 'application/json');
      response.end(JSON.stringify({emulators: true, apiOrigin}));
      return;
    }
    let file;
    if (path === '/') file = resolve(web, 'dev/inventory.html');
    else if (path.startsWith('/static/')) {
      file = resolve(staticRoot, path.slice(8));
      if (!file.startsWith(staticRoot + sep)) throw Error();
    } else throw Error();
    const type = Object.entries(mime).find(([ext]) => file.endsWith(ext))?.[1];
    if (!type) throw Error();
    const bytes = await readFile(file);
    response.setHeader('Content-Type', type);
    response.end(request.method === 'HEAD' ? undefined : bytes);
  } catch {
    response.writeHead(404);
    response.end('Recurso no disponible.');
  }
});
server.listen(port, '127.0.0.1', () =>
  console.log(
    `React independiente: http://localhost:${port}/ · API Django: ${apiOrigin} · Solo emuladores`,
  ),
);
