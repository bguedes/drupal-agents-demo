// Lecture du SSE et du Markdown du module valmont_copilote : node --test docker/drupal/tests/*.mjs
import assert from 'node:assert/strict';
import test from 'node:test';

await import('../modules/valmont_copilote/js/format.js');
const { sseReader, markdown } = globalThis.valmontCopilote;

test('événement SSE coupé entre deux morceaux, pings ignorés', () => {
  const read = sseReader();
  assert.deepEqual(read(': ping\n\nevent: answer\nda'), []);
  assert.deepEqual(read('ta: {"answer": "é"}\n\n'), [{ event: 'answer', data: { answer: 'é' } }]);
});

test('titres, listes et gras', () => {
  const [h, item, sub] = markdown('### Constat\n\n1. **Tarif** périmé\n  - 3,60 €');
  assert.equal(h.type, 'heading');
  assert.equal(item.marker, '1.');
  assert.equal(item.children[0].type, 'strong');
  assert.deepEqual([sub.marker, sub.depth], ['•', 1]);
});

test('italique, sans confondre une multiplication ou un gras', () => {
  const types = (s) => markdown(s)[0].children.map((p) => p.type);
  assert.deepEqual(types('*Note : à compléter.*'), ['em']);
  assert.deepEqual(types('2 * 3 * 4'), ['text']);
  assert.deepEqual(types('**gras** et *italique*'), ['strong', 'text', 'em']);
});

test('URL et chemins du site cliquables, sans la ponctuation', () => {
  const links = (s) => markdown(s)[0].children.filter((p) => p.type === 'link').map((p) => p.href);
  assert.deepEqual(links('Voir /education/restauration-scolaire, puis http://localhost:8081/faq.'),
    ['/education/restauration-scolaire', 'http://localhost:8081/faq']);
  assert.deepEqual(links('le 1/2 et/ou le 3'), []);
});

test('aucun lien vers un schéma ou un site détourné', () => {
  for (const href of ['javascript:alert(1)', 'data:text/html,x', '//pirate.test', '/\\pirate.test']) {
    assert.deepEqual(markdown(`[clic](${href})`)[0].children.filter((p) => p.type === 'link'), [], href);
  }
});

test('le HTML du modèle reste du texte', () => {
  assert.deepEqual(markdown('<img src=x onerror=alert(1)>')[0].children,
    [{ type: 'text', text: '<img src=x onerror=alert(1)>' }]);
});
