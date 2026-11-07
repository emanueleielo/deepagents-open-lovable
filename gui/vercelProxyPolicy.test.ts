import { describe, expect, it } from 'vitest';
import { isVercelProxyRequestAllowed, withTeamId } from './vercelProxyPolicy';

const host = 'localhost:5173';
const sameOrigin = { host, origin: `http://${host}`, 'sec-fetch-site': 'same-origin' };

describe('isVercelProxyRequestAllowed', () => {
  it.each([
    ['POST', '/vercel-api/v13/deployments'],
    ['GET', '/vercel-api/v13/deployments/dpl_abc123'],
    ['GET', '/vercel-api/v2/deployments/dpl_abc123/events'],
    ['POST', '/vercel-api/v2/deployments/dpl_abc123/aliases'],
  ])('allows %s %s used by the app', (method, url) => {
    expect(isVercelProxyRequestAllowed({ method, url, headers: sameOrigin })).toBe(true);
  });

  it.each([
    ['DELETE', '/vercel-api/v13/deployments/dpl_abc123'],
    ['GET', '/vercel-api/v9/projects'],
    ['GET', '/vercel-api/v10/projects/p/env'],
    ['DELETE', '/vercel-api/v9/projects/my-project'],
    ['POST', '/vercel-api/v10/projects/p/domains'],
    ['GET', '/vercel-api/v13/deployments/../../v9/projects'],
    ['GET', '/somewhere-else'],
  ])('rejects %s %s', (method, url) => {
    expect(isVercelProxyRequestAllowed({ method, url, headers: sameOrigin })).toBe(false);
  });

  it('rejects cross-site requests even to allowed routes', () => {
    const url = '/vercel-api/v13/deployments';
    expect(
      isVercelProxyRequestAllowed({
        method: 'POST',
        url,
        headers: { host, origin: 'https://evil.example', 'sec-fetch-site': 'cross-site' },
      }),
    ).toBe(false);
    expect(
      isVercelProxyRequestAllowed({ method: 'POST', url, headers: { host, origin: 'https://evil.example' } }),
    ).toBe(false);
  });

  it('allows non-browser clients without Origin headers', () => {
    expect(
      isVercelProxyRequestAllowed({ method: 'GET', url: '/vercel-api/v13/deployments/dpl_1', headers: { host } }),
    ).toBe(true);
  });
});

describe('withTeamId', () => {
  it('leaves the path alone without a team', () => {
    expect(withTeamId('/v13/deployments', undefined)).toBe('/v13/deployments');
  });

  it('appends teamId as a query parameter', () => {
    expect(withTeamId('/v13/deployments', 'team_1')).toBe('/v13/deployments?teamId=team_1');
    expect(withTeamId('/v2/x?limit=1', 'team 1')).toBe('/v2/x?limit=1&teamId=team%201');
  });
});
