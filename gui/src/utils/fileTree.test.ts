import { describe, expect, it } from 'vitest';
import {
  findNodeByPath,
  flatFilesToTree,
  pathToId,
  updateTreeContent,
} from './fileTree';

describe('flatFilesToTree', () => {
  it('builds folders first, sorted, and skips memory files', () => {
    const tree = flatFilesToTree({
      '/app/src/page.tsx': 'p',
      '/app/README.md': 'r',
      '/app/package.json': '{}',
      '/memory/notes.md': 'm',
    });
    expect(tree.map((n) => n.name)).toEqual(['app']);
    const app = tree[0];
    expect(app.children!.map((n) => n.name)).toEqual(['src', 'package.json', 'README.md']);
    expect(findNodeByPath(tree, '/app/src/page.tsx')?.content).toBe('p');
  });

  it('gives distinct files distinct ids', () => {
    const files = {
      '/app/a-b.ts': 'dash',
      '/app/a_b.ts': 'underscore',
      '/app/a.b.ts': 'dot',
      '/app/app/[id]/page.tsx': 'dynamic',
      '/app/app/(id)/page.tsx': 'group',
    };
    const tree = flatFilesToTree(files);
    for (const [path, content] of Object.entries(files)) {
      expect(findNodeByPath(tree, path)?.content).toBe(content);
    }
  });
});

describe('updateTreeContent', () => {
  it('updates only the changed file and keeps other nodes', () => {
    const files = { '/app/a-b.ts': 'old', '/app/a_b.ts': 'other' };
    const tree = flatFilesToTree(files);
    const updated = updateTreeContent(tree, { ...files, '/app/a-b.ts': 'new' }, ['/app/a-b.ts']);
    expect(findNodeByPath(updated, '/app/a-b.ts')?.content).toBe('new');
    expect(findNodeByPath(updated, '/app/a_b.ts')).toBe(findNodeByPath(tree, '/app/a_b.ts'));
  });

  it('returns the same tree when nothing changed', () => {
    const tree = flatFilesToTree({ '/app/x.ts': 'x' });
    expect(updateTreeContent(tree, { '/app/x.ts': 'x' }, [])).toBe(tree);
  });
});

describe('pathToId', () => {
  it('matches the id of the node for that path', () => {
    const tree = flatFilesToTree({ '/app/src/page.tsx': '' });
    expect(findNodeByPath(tree, '/app/src/page.tsx')?.id).toBe(pathToId('/app/src/page.tsx'));
  });
});
