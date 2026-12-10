import test from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { dirname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';

// Gate G16: every relative link in tracked Markdown points at a tracked file.
const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const tracked = new Set(execFileSync('git', ['ls-files', '-z'], { cwd: root, encoding: 'utf8' }).split('\0').filter(Boolean).map((file) => normalize(file)));

test('relative documentation links resolve to tracked files', () => {
  const broken = [];
  for (const file of [...tracked].filter((name) => name.endsWith('.md'))) {
    const text = readFileSync(join(root, file), 'utf8').replace(/```[\s\S]*?```/g, '');
    for (const match of text.matchAll(/\]\(([^)\s]+)\)/g)) {
      const target = match[1].split('#')[0];
      if (!target || /^[a-z][a-z0-9+.-]*:/i.test(target) || target.startsWith('/')) continue;
      const resolved = normalize(join(dirname(file), decodeURIComponent(target)));
      const folder = resolved.replace(/[\\/]$/, '');
      const isTrackedFolder = existsSync(join(root, folder)) && [...tracked].some((name) => name.startsWith(folder + '/') || name.startsWith(folder + '\\'));
      if (!tracked.has(resolved) && !isTrackedFolder) broken.push(`${file} -> ${match[1]}`);
    }
  }
  assert.deepEqual(broken, []);
});
