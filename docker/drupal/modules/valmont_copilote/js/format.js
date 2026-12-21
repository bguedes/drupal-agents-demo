/**
 * @file
 * Lecture du flux SSE et du Markdown des réponses. Fonctions pures, testées par docker/drupal/tests.
 * Le Markdown devient une structure de données, jamais du HTML : panel.js l'affiche avec textContent.
 */
((root) => {
  /** Découpe un flux SSE reçu par morceaux ; `push` renvoie les événements complets. */
  function sseReader() {
    let buffer = '';
    return (chunk) => {
      buffer = (buffer + chunk).replace(/\r\n/g, '\n');
      const blocks = buffer.split('\n\n');
      buffer = blocks.pop();
      return blocks.flatMap((block) => {
        const lines = block.split('\n');
        const field = (name) =>
          lines.filter((l) => l.startsWith(`${name}:`)).map((l) => l.slice(name.length + 1).trim()).join('\n');
        const data = field('data');
        return data ? [{ event: field('event'), data: JSON.parse(data) }] : [];
      });
    };
  }

  // Lien Markdown, gras, code, URL http(s), chemin du site (/education/restauration-scolaire), italique
  const INLINE =
    /\[([^\]]+)\]\(([^)\s]+)\)|\*\*(.+?)\*\*|`([^`]+)`|(https?:\/\/[^\s)<>«»]+)|(?<=^|[\s(])(\/[a-z0-9-]+(?:\/[a-z0-9-]+)*)(?=$|[\s),.;:])|(?<![*\w])\*([^*\s](?:[^*]*[^*\s])?)\*(?![*\w])/g;

  /** Seulement http(s) ou un chemin du site : ni javascript:, ni data:, ni « //autre-site ». */
  const safeHref = (href) => (/^(https?:\/\/|\/(?![/\\]))/i.test(href) ? href : null);

  const link = (text, href) => (safeHref(href) ? { type: 'link', text, href } : { type: 'text', text });

  function inline(text) {
    const parts = [];
    let last = 0;
    for (const m of text.matchAll(INLINE)) {
      if (m.index > last) parts.push({ type: 'text', text: text.slice(last, m.index) });
      last = m.index + m[0].length;
      if (m[1]) parts.push(link(m[1], m[2]));
      else if (m[3]) parts.push({ type: 'strong', children: inline(m[3]) });
      else if (m[4]) parts.push({ type: 'code', text: m[4] });
      else if (m[5]) {
        const url = m[5].replace(/[.,;:]+$/, '');
        last -= m[5].length - url.length;
        parts.push(link(url, url));
      } else if (m[6]) parts.push(link(m[6], m[6]));
      else parts.push({ type: 'em', children: inline(m[7]) });
    }
    if (last < text.length) parts.push({ type: 'text', text: text.slice(last) });
    return parts;
  }

  /** Titres, listes (avec retrait), séparateurs et paragraphes. */
  function markdown(source) {
    return source.split('\n').flatMap((line) => {
      let m;
      if (!line.trim()) return [];
      if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) return [{ type: 'rule' }];
      if ((m = line.match(/^\s*#{1,6}\s+(.*)$/))) return [{ type: 'heading', children: inline(m[1]) }];
      if ((m = line.match(/^(\s*)([-*•]|\d+[.)])\s+(.*)$/))) {
        const marker = /\d/.test(m[2]) ? m[2] : '•';
        return [{ type: 'item', depth: Math.min(3, Math.floor(m[1].length / 2)), marker, children: inline(m[3]) }];
      }
      return [{ type: 'paragraph', children: inline(line.trim()) }];
    });
  }

  root.valmontCopilote = { sseReader, markdown };
})(globalThis);
