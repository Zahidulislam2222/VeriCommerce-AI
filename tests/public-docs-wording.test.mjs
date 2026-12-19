import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, existsSync } from 'node:fs';
import { execFileSync } from 'node:child_process';

// Public documentation describes a real service: no placeholder or trial wording in prose.
// Code spans and fenced blocks are skipped, because file names and API fields keep their identifiers.
const prohibited = /\b(?:demos?|demonstrat\w*|prototypes?|toy)\b/i;
const roots = ['README.md', 'SECURITY.md', 'CONTRIBUTING.md', 'CODE_OF_CONDUCT.md', 'CHANGELOG.md',
  'backend/README.md', 'infra/README.md', 'infra/core/README.md', 'infra/cloud/README.md', 'lab/README.md'];
const files = [...roots, ...readdirSync('docs').filter((name) => name.endsWith('.md')).map((name) => `docs/${name}`)]
  .filter((name) => existsSync(name));

function prose(markdown) {
  // Blank out code but keep its line breaks, so reported line numbers match the file.
  return markdown.replace(/```[\s\S]*?```/g, (block) => block.replace(/[^\n]/g, ' ')).replace(/`[^`\n]*`/g, '');
}

test('public documentation uses no placeholder or trial wording', () => {
  for (const file of files) {
    prose(readFileSync(file, 'utf8')).split('\n').forEach((line, index) => {
      assert.doesNotMatch(line, prohibited, `${file}:${index + 1}`);
    });
  }
});

test('the documentation index lists every public document', () => {
  const index = readFileSync('docs/README.md', 'utf8');
  for (const name of readdirSync('docs').filter((entry) => entry.endsWith('.md') && entry !== 'README.md')) {
    assert.ok(index.includes(`(${name})`) || index.includes(`(${name}#`), `docs/README.md does not link ${name}`);
  }
});

test('the private project view is never tracked', () => {
  assert.equal(execFileSync('git', ['ls-files', 'my-project-view'], { encoding: 'utf8' }).trim(), '');
});
