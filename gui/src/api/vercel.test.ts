import { afterEach, describe, expect, it, vi } from 'vitest';
import { deployToVercel, prepareFilesForVercel } from './vercel';
import { getBase64FilePaths } from '../types';

// 1x1 transparent PNG
const PNG_BASE64 =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==';

describe('prepareFilesForVercel', () => {
  it('base64-encodes text files as UTF-8', () => {
    const result = prepareFilesForVercel({ 'page.tsx': 'caffè ☕' });
    const bytes = Uint8Array.from(atob(result['page.tsx'].file), (c) => c.charCodeAt(0));
    expect(new TextDecoder().decode(bytes)).toBe('caffè ☕');
    expect(result['page.tsx'].encoding).toBe('base64');
  });

  it('sends content that is already base64 unchanged', () => {
    const result = prepareFilesForVercel(
      { 'public/logo.png': PNG_BASE64, 'page.tsx': 'x' },
      new Set(['public/logo.png'])
    );
    expect(result['public/logo.png']).toEqual({ file: PNG_BASE64, encoding: 'base64' });
    expect(result['page.tsx'].file).toBe(btoa('x'));
  });
});

describe('getBase64FilePaths', () => {
  it('returns only files whose FileData is base64-encoded', () => {
    const paths = getBase64FilePaths({
      '/app/public/logo.png': { content: PNG_BASE64, encoding: 'base64' },
      '/app/page.tsx': { content: 'x', encoding: 'utf-8' },
      '/app/legacy.tsx': { content: ['a', 'b'] },
      '/app/plain.txt': 'plain',
      '/app/null.txt': null,
    });
    expect([...paths]).toEqual(['/app/public/logo.png']);
  });
});

describe('deployToVercel', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('deploys binary files as their original bytes', async () => {
    const requests: { url: string; body?: string }[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        requests.push({ url, body: init?.body as string | undefined });
        const json = url.endsWith('/v13/deployments')
          ? { id: 'dpl_1', readyState: 'QUEUED', state: 'QUEUED', url: 'x.vercel.app' }
          : { id: 'dpl_1', readyState: 'READY', state: 'READY', url: 'x.vercel.app' };
        return new Response(JSON.stringify(json), { status: 200 });
      })
    );

    const rawFiles = {
      '/app/public/logo.png': { content: PNG_BASE64, encoding: 'base64' },
      '/app/src/app/page.tsx': { content: 'export default 1', encoding: 'utf-8' },
    };
    await deployToVercel(
      { '/app/public/logo.png': PNG_BASE64, '/app/src/app/page.tsx': 'export default 1' },
      'preview-test',
      undefined,
      getBase64FilePaths(rawFiles)
    );

    const create = requests.find((r) => r.url.endsWith('/v13/deployments'));
    const files = JSON.parse(create!.body!).files as { file: string; data: string }[];
    const logo = files.find((f) => f.file === 'public/logo.png');
    const page = files.find((f) => f.file === 'src/app/page.tsx');
    expect(logo?.data).toBe(PNG_BASE64);
    expect(atob(page!.data)).toBe('export default 1');
  });
});
