import { describe, expect, it } from 'vitest';
import { parseDeepLink } from './deep-link';

describe('KIM links', () => {
  it('opens kim:// links and no other scheme', () => {
    expect(parseDeepLink('kim://research/abc')).toEqual({ type: 'research', id: 'abc' });
    expect(parseDeepLink('openjarvis://research/abc')).toBeNull();
  });
});
