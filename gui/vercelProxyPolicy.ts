/**
 * Request policy for the dev-server proxy that forwards /vercel-api/* to
 * api.vercel.com with the VERCEL_API_TOKEN attached.
 *
 * Without it the proxy hands the full power of the token (delete projects,
 * read env vars, manage domains, ...) to anything that can make a request to
 * the dev server, including cross-site "simple" requests from other pages
 * open in the browser. Only the calls made by src/api/vercel.ts are allowed,
 * and only from the GUI's own origin.
 */

export interface ProxyRequestLike {
  method?: string;
  url?: string;
  headers: Record<string, string | string[] | undefined>;
}

const PREFIX = '/vercel-api';
const ID = '[A-Za-z0-9_-]+';

const ALLOWED_ROUTES: ReadonlyArray<readonly [string, RegExp]> = [
  ['POST', /^\/v13\/deployments$/],
  ['GET', new RegExp(`^/v13/deployments/${ID}$`)],
  ['GET', new RegExp(`^/v2/deployments/${ID}/events$`)],
  ['POST', new RegExp(`^/v2/deployments/${ID}/aliases$`)],
];

function header(req: ProxyRequestLike, name: string): string | undefined {
  const value = req.headers[name];
  return Array.isArray(value) ? value[0] : value;
}

function isSameOrigin(req: ProxyRequestLike): boolean {
  const fetchSite = header(req, 'sec-fetch-site');
  if (fetchSite && fetchSite !== 'same-origin') {
    return false;
  }
  const origin = header(req, 'origin');
  if (!origin) {
    return true;
  }
  try {
    return new URL(origin).host === header(req, 'host');
  } catch {
    return false;
  }
}

export function isVercelProxyRequestAllowed(req: ProxyRequestLike): boolean {
  if (!req.url || !req.url.startsWith(`${PREFIX}/`)) {
    return false;
  }
  const path = req.url.slice(PREFIX.length).split('?')[0];
  const method = (req.method ?? 'GET').toUpperCase();
  const routeAllowed = ALLOWED_ROUTES.some(([m, re]) => m === method && re.test(path));
  return routeAllowed && isSameOrigin(req);
}

/** Append teamId (VERCEL_TEAM_ID) so deployments go to the team account. */
export function withTeamId(path: string, teamId: string | undefined): string {
  if (!teamId) {
    return path;
  }
  const sep = path.includes('?') ? '&' : '?';
  return `${path}${sep}teamId=${encodeURIComponent(teamId)}`;
}
