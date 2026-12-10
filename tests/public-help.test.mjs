import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { Buffer } from 'node:buffer';
import { URL } from 'node:url';
import ts from 'typescript';

// Execute the actual help module (transpiled), against the actual public pages.
const source = readFileSync(new URL('../src/help/helpSearch.ts', import.meta.url), 'utf8');
const output = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } }).outputText;
const help = await import(`data:text/javascript;base64,${Buffer.from(output).toString('base64')}`);
const pages = JSON.parse(readFileSync(new URL('../src/data/public-pages.json', import.meta.url))).pages;
const copy = JSON.parse(readFileSync(new URL('../src/data/public-help.json', import.meta.url)));
const evaluation = JSON.parse(readFileSync(new URL('./public-help-eval.json', import.meta.url)));
const index = help.buildIndex(pages, copy.settings);

const development = JSON.parse(readFileSync(new URL('./public-help-dev.json', import.meta.url)));
const hitRate = (set) => set.answerable.filter((item) => help.ask(index, item.q, copy.settings).some((result) => item.pages.includes(result.path))).length / set.answerable.length;

test('recall does not regress below the measured floor (the 0.85 target is not met)', () => {
  // Honest bound, not the goal: see tests/public-help-eval.json for the held-out measurement.
  assert.ok(hitRate(evaluation) >= evaluation.thresholds.regression_floor, `held-out v1 hit rate ${hitRate(evaluation)}`);
  assert.ok(hitRate(development) >= evaluation.thresholds.regression_floor, `development hit rate ${hitRate(development)}`);
});

test('off-topic, account and injection questions get no answer', () => {
  const answered = [...evaluation.abstain, ...development.abstain].filter((q) => help.ask(index, q, copy.settings).length > 0);
  assert.deepEqual(answered, []);
});

test('answers are verbatim quotations from the cited section with working anchors', () => {
  for (const item of evaluation.answerable) for (const result of help.ask(index, item.q, copy.settings)) {
    const page = pages.find((candidate) => candidate.path === result.path);
    const section = page.sections.find((candidate) => candidate.id === result.anchor);
    const text = [...(section.body ?? []), ...(section.items ?? [])];
    const quoted = result.excerpt.replace(/…$/, '');
    assert.ok(text.some((paragraph) => paragraph.startsWith(quoted)), `${result.path}#${result.anchor} quotes its source`);
    assert.ok(result.excerpt.length <= copy.settings.excerptChars + 1);
  }
});

test('empty and stopword-only questions abstain', () => {
  assert.deepEqual(help.ask(index, '', copy.settings), []);
  assert.deepEqual(help.ask(index, 'what is the', copy.settings), []);
});
