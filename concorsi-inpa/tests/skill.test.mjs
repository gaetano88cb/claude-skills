// Run from the repository root: node --test concorsi-inpa/tests/skill.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import vm from 'node:vm';

const root = new URL('../', import.meta.url);
const read = (p) => readFileSync(new URL(p, root), 'utf8');
const [part1, part2] = read('scripts/extract.js').split('// PART 2');

// Minimal stand-ins for the browser: tab.page.evaluate runs in this context.
function browser(pages) {
  const calls = [], out = [];
  const ctx = vm.createContext({
    window: {}, console: { log: (s) => out.push(s) },
    fetch: async (url, init) => {
      const page = Number(new URL(url).searchParams.get('page'));
      calls.push({ page, body: JSON.parse(init.body) });
      const p = pages[page];
      return p.status ? { ok: false, status: p.status } : { ok: true, json: async () => p };
    },
    DOMParser: class {
      parseFromString(html) { return { body: { textContent: html.replace(/<[^>]+>/g, '').replace(/&nbsp;/g, '\u00a0') } }; }
    },
    tab: { page: { evaluate: async (fn, arg) => fn(arg) } },
  });
  return { ctx, calls, out, run: (code) => vm.runInContext(`(async()=>{${code}\n})()`, ctx) };
}
const item = (id, extra = {}) => ({ id, titolo: `Title ${id}`, ...extra });
const pageOf = (content, totalPages, totalElements) => ({ content, totalPages, totalElements });

test('part 1 downloads every page and prints only ids', async () => {
  const b = browser([pageOf([item('a'), item('b')], 2, 3), pageOf([item('c')], 2, 3)]);
  await b.run(part1.replace('"REPLACE_ME"', '"11"'));
  assert.deepEqual(JSON.parse(b.out[0]), { pages: 2, total: 3, downloaded: 3, ids: ['a', 'b', 'c'] });
  assert.deepEqual(b.calls.map((c) => c.page), [0, 1]);
  assert.equal(b.calls[0].body.regioneId, '11');
  assert.deepEqual(b.calls[0].body.status, ['OPEN']);
});

test('part 1 accepts null for all of Italy', async () => {
  const b = browser([pageOf([], 1, 0)]);
  await b.run(part1.replace('"REPLACE_ME"', 'null'));
  assert.equal(b.calls[0].body.regioneId, null);
});

test('part 1 reports an HTTP error instead of a partial list', async () => {
  const b = browser([pageOf([item('a')], 2, 2), { status: 500 }]);
  await b.run(part1.replace('"REPLACE_ME"', '"11"'));
  assert.deepEqual(JSON.parse(b.out[0]), { error: 500, page: 1 });
  assert.equal(b.ctx.window.__inpa, undefined);
});

test('part 1 refuses a list that does not match the total', async () => {
  const b = browser([pageOf([item('a')], 1, 2)]);
  await b.run(part1.replace('"REPLACE_ME"', '"11"'));
  assert.deepEqual(JSON.parse(b.out[0]), { error: 'incomplete', total: 2, downloaded: 1 });
  assert.equal(b.ctx.window.__inpa, undefined);
});

test('part 2 formats only the requested ids', async () => {
  const b = browser([]);
  b.ctx.window.__inpa = [
    item('ID1', {
      titolo: ' Concorso per un posto ', descrizione: '<p>CONCORSO PER UN POSTO</p><p>First&nbsp;line<br>Second</p>',
      sedi: ['A', 'B', 'C', 'D', 'E'], categorie: [{ nome: 'Concorso' }], tipoProcedura: 'TITOLI_ESAMI',
      entiRiferimento: ['Comune'], numPosti: 1, figuraRicercata: 'Tecnico',
    }),
    item('ID2', { descrizione: `<p>${'x'.repeat(2000)}</p>`, sedi: [{ nome: 'Molise' }], tipoProcedura: 'OTHER' }),
    item('ID3'),
  ];
  await b.run('// PART 2' + part2);
  const [one, two, ...rest] = b.out[0].split('\n').map((l) => JSON.parse(l));
  assert.equal(rest.length, 0);
  assert.equal(one.titolo, 'Concorso per un posto');
  assert.equal(one.testo, 'First line\nSecond');
  assert.deepEqual(one.sedi, ['Piu sedi']);
  assert.deepEqual(one.categorie, ['Concorso']);
  assert.equal(one.procedura, 'Per titoli ed esami');
  assert.equal(one.ente, 'Comune');
  assert.deepEqual(two.sedi, ['Molise']);
  assert.equal(two.procedura, 'OTHER');
  assert.equal(two.testo.length, 1501);
});

test('the page has the title the skill looks for, valid scripts and no default region', () => {
  const html = read('assets/page.html');
  assert.match(html, /<title>Concorsi inPA<\/title>/);
  for (const m of html.matchAll(/<script>([\s\S]*?)<\/script>/g)) new vm.Script(m[1]);
  assert.match(html, /cfg: \{ regioneId: "", nome: "" \}/);
});

test('no file links to a personal artifact, and referenced files exist', () => {
  for (const f of readdirSync(root, { recursive: true }).filter((f) => /\.(md|html|js)$/.test(f))) {
    assert.doesNotMatch(read(f), /claude\.ai\/(code\/)?artifact\//, f);
  }
  const skill = read('SKILL.md');
  assert.match(skill, /^---\nname: "concorsi-inpa"\n/);
  assert.ok(skill.match(/^description: "(.*)"$/m)[1].length <= 1024);
  for (const m of skill.matchAll(/`((?:assets|references|scripts)\/[^`]+)`/g)) assert.ok(read(m[1]).length);
});
