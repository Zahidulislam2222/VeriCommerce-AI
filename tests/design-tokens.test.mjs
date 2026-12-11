import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { URL } from 'node:url';

// Gate G15 ratchet: design debt may only fall. Tokens live once, in src/styles.css :root.
const baseline = JSON.parse(readFileSync(new URL('../src/design-baseline.json', import.meta.url)));
// Catches a size anywhere in a declaration: `font-size: 9px`, `font:11px/1.8 x` and `font:500 11px/1 x`.
const size = /(?:font-size:\s*|font:\s*(?:[^;}]*?\s)?)([0-9]+(?:\.[0-9]+)?)px/g;
const hex = /#[0-9a-fA-F]{3,8}\b/g;

function measure(file) {
  const body = readFileSync(new URL(`../${file}`, import.meta.url), 'utf8').replace(/:root\{[^}]*\}/g, '');
  return {
    text_below_min: [...body.matchAll(size)].filter((match) => Number(match[1]) < 12).length,
    raw_colours_outside_tokens: (body.match(hex) ?? []).length,
  };
}

test('the token block defines type, spacing, radius and the minimum text size', () => {
  const root = readFileSync(new URL('../src/styles.css', import.meta.url), 'utf8').match(/:root\{[^}]*\}/)[0];
  for (const token of ['--text-min:12px', '--space-4', '--radius-sm', '--font-mono', '--wine', '--paper']) assert.ok(root.includes(token), token);
});

test('no stylesheet adds text below the minimum or raw colours outside the tokens', () => {
  for (const [file, limit] of Object.entries(baseline.files)) {
    const now = measure(file);
    assert.ok(now.text_below_min <= limit.text_below_min, `${file}: ${now.text_below_min} sizes below 12px (baseline ${limit.text_below_min})`);
    assert.ok(now.raw_colours_outside_tokens <= limit.raw_colours_outside_tokens, `${file}: ${now.raw_colours_outside_tokens} raw colours (baseline ${limit.raw_colours_outside_tokens})`);
  }
});
