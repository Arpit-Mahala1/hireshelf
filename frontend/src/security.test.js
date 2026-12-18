import { describe, expect, it } from 'vitest';

const sources = import.meta.glob('/src/**/*.{js,jsx}', {
  query: '?raw',
  import: 'default',
  eager: true,
});

describe('rendering safety', () => {
  const app = Object.entries(sources).filter(
    ([path]) => !path.includes('.test.') && !path.includes('/test/'),
  );

  it('never uses dangerouslySetInnerHTML or raw HTML sinks', () => {
    expect(app.length).toBeGreaterThan(20);
    for (const [path, code] of app) {
      expect(code, path).not.toMatch(
        /dangerouslySetInnerHTML|\.innerHTML\s*=|insertAdjacentHTML|document\.write/,
      );
    }
  });

  it('never evaluates strings as code', () => {
    for (const [path, code] of app) {
      expect(code, path).not.toMatch(/\beval\(|new Function\(/);
    }
  });

  it('keeps tokens out of localStorage', () => {
    for (const [path, code] of app) {
      expect(code, path).not.toMatch(/localStorage/);
    }
  });
});
