import { describe, expect, it } from 'vitest';
import { normalizeFilePath, prepareFilesForDeploy } from './vercelFiles';

describe('prepareFilesForDeploy', () => {
  it('strips the /app/ prefix and drops memory files', () => {
    const result = prepareFilesForDeploy({
      '/app/package.json': '{"name":"x"}',
      '/app/src/app/page.tsx': 'export default 1',
      '/memory/notes.md': 'secret notes',
    });

    expect(result['package.json']).toBe('{"name":"x"}');
    expect(result['src/app/page.tsx']).toBe('export default 1');
    expect(Object.keys(result).some((p) => p.includes('notes.md'))).toBe(false);
  });

  it('adds missing config files', () => {
    const result = prepareFilesForDeploy({ '/app/src/app/page.tsx': '' });
    expect(result).toHaveProperty('package.json');
    expect(result).toHaveProperty('tsconfig.json');
    expect(result).toHaveProperty('next.config.js');
    expect(result).toHaveProperty('postcss.config.js');
  });
});

describe('normalizeFilePath', () => {
  it('strips the /app/ project root', () => {
    expect(normalizeFilePath('/app/src/app/page.tsx')).toBe('src/app/page.tsx');
    expect(normalizeFilePath('/app/package.json')).toBe('package.json');
  });

  it('only strips /app as a whole path segment', () => {
    expect(normalizeFilePath('/apple-touch-icon.png')).toBe('apple-touch-icon.png');
    expect(normalizeFilePath('/application.tsx')).toBe('application.tsx');
    expect(normalizeFilePath('/apps/web/page.tsx')).toBe('apps/web/page.tsx');
  });

  it('makes other absolute paths relative', () => {
    expect(normalizeFilePath('/public/logo.svg')).toBe('public/logo.svg');
  });
});
