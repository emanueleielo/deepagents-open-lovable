import { describe, expect, it } from 'vitest';
import { DEFAULT_RECURSION_LIMIT, parseRecursionLimit } from './runConfig';

describe('parseRecursionLimit', () => {
  it('uses the default when unset or invalid', () => {
    for (const raw of [undefined, '', 'abc', '-5', '0', '1.5', '1e3', '99999999999999999999']) {
      expect(parseRecursionLimit(raw)).toBe(DEFAULT_RECURSION_LIMIT);
    }
  });

  it('accepts a positive integer', () => {
    expect(parseRecursionLimit('50')).toBe(50);
    expect(parseRecursionLimit(' 1000 ')).toBe(1000);
  });
});
