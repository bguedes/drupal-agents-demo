/**
 * @file
 * Panneau du copilote : envoie la question au relais Drupal et affiche les étapes, puis la réponse.
 */
((Drupal, once, drupalSettings, { sseReader, markdown }) => {
  const TOOLS = {
    list_stale_content: 'Recherche des contenus anciens',
    compare_sources: 'Comparaison des contenus',
    audit_page: 'Lecture et audit de la page',
    query_content: 'Inventaire des contenus',
  };
  const LOST = 'La connexion avec le copilote a été interrompue. Réessayez.';

  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };

  const inlineNodes = (parts) =>
    parts.map((part) => {
      if (part.type === 'text') return document.createTextNode(part.text);
      if (part.type === 'code') return el('code', '', part.text);
      if (part.type === 'strong' || part.type === 'em') {
        const node = el(part.type);
        node.append(...inlineNodes(part.children));
        return node;
      }
      const a = el('a', '', part.text);
      a.href = part.href;
      a.target = '_blank';
      a.rel = 'noopener';
      return a;
    });

  const renderAnswer = (text) => {
    const box = el('div', 'copilote__answer');
    markdown(text).forEach((block) => {
      if (block.type === 'rule') {
        box.append(el('hr'));
        return;
      }
      const node = el(block.type === 'heading' ? 'h3' : 'p', `copilote__${block.type}`);
      if (block.type === 'item') {
        node.style.setProperty('--depth', block.depth);
        node.append(el('span', 'copilote__marker', block.marker));
        const content = el('span');
        content.append(...inlineNodes(block.children));
        node.append(content);
      } else node.append(...inlineNodes(block.children));
      box.append(node);
    });
    return box;
  };

  /** POST avec jeton CSRF de Drupal ; lève une Error au message affichable. */
  async function post(url, body, signal) {
    let response;
    try {
      const token = await (await fetch(drupalSettings.valmontCopilote.token, { signal })).text();
      response = await fetch(url, {
        method: 'POST',
        signal,
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': token },
        body: JSON.stringify(body),
      });
    } catch (e) {
      throw e.name === 'AbortError' ? e : new Error(LOST);
    }
    if (response.ok) return response;
    const data = await response.json().catch(() => ({}));
    throw new Error(data.message || 'Accès refusé ou session expirée : rechargez la page.');
  }

  function init(panel) {
    const log = panel.querySelector('[data-log]');
    const status = panel.querySelector('[data-status]');
    const form = panel.querySelector('[data-form]');
    let threadId = null;
    let started = 0;
    let step = '';
    let timer;
    let abort;

    const tick = () => {
      status.textContent = `${step}… ${Math.round((Date.now() - started) / 1000)} s`;
    };
    const setStep = (text) => {
      step = text;
      tick();
    };

    /** Une seule action à la fois ; le LLM local peut prendre une minute, d'où le compteur. */
    async function run(firstStep, action) {
      if (abort) return;
      abort = new AbortController();
      panel.querySelectorAll('button').forEach((b) => { b.disabled = true; });
      started = Date.now();
      setStep(firstStep);
      timer = setInterval(tick, 1000);
      let final = '';
      try {
        final = (await action(abort.signal)) || '';
      } catch (e) {
        if (e.name !== 'AbortError') log.append(el('p', 'copilote__error', e.message));
      } finally {
        clearInterval(timer);
        abort = null;
        status.textContent = final;
        panel.querySelectorAll('button').forEach((b) => { b.disabled = false; });
      }
    }

    function show({ event, data }) {
      if (event === 'start') threadId = data.thread_id;
      else if (event === 'tool_call') setStep(TOOLS[data.name] || 'Lecture du site');
      else if (event === 'tool_result') {
        setStep('Rédaction de la réponse');
        if (data.content) {
          const details = el('details', 'copilote__source');
          details.append(el('summary', '', `Constats de l'outil : ${TOOLS[data.name] || data.name}`));
          details.append(el('pre', '', data.content));
          log.append(details);
        }
      } else if (event === 'guardrail') {
        log.append(el('p', 'copilote__guardrail', `Contrôle automatique déclenché : ${data.name.replaceAll('_', ' ')}`));
      } else if (event === 'answer') {
        log.append(renderAnswer(data.answer));
        if (data.trace_url && /^https?:\/\//.test(data.trace_url)) {
          const a = el('a', 'copilote__trace', 'Voir la trace dans Langfuse');
          a.href = data.trace_url;
          a.target = '_blank';
          a.rel = 'noopener';
          log.append(a);
        }
      } else if (event === 'error') throw new Error(data.message);
      return event === 'answer';
    }

    const ask = (label, body) =>
      run('Le copilote réfléchit', async (signal) => {
        log.append(el('p', 'copilote__question', label));
        const response = await post(
          drupalSettings.valmontCopilote.chat,
          threadId ? { ...body, thread_id: threadId } : body,
          signal,
        );
        const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
        const read = sseReader();
        let answered = false;
        for (;;) {
          const { done, value } = await reader.read().catch((e) => {
            throw e.name === 'AbortError' ? e : new Error(LOST);
          });
          if (done) break;
          read(value).forEach((event) => { answered = show(event) || answered; });
        }
        if (!answered) throw new Error(LOST);
      });

    const audit = () => ask('Auditer cette page', { audit: Number(panel.dataset.audit) });

    panel.querySelector('[data-ask-audit]')?.addEventListener('click', audit);
    panel.querySelectorAll('[data-ask]').forEach((button) => {
      button.addEventListener('click', () => ask(button.dataset.ask, { question: button.dataset.ask }));
    });
    panel.querySelector('[data-refresh]').addEventListener('click', () =>
      run('Relecture des contenus publiés', async (signal) => {
        await post(drupalSettings.valmontCopilote.refresh, {}, signal);
        return 'Contenus relus : le copilote connaît les dernières versions publiées.';
      }));
    form.addEventListener('submit', (event) => {
      event.preventDefault();
      const question = form.elements.question.value.trim();
      if (!question || abort) return;
      form.reset();
      ask(question, { question });
    });
    form.elements.question.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        form.requestSubmit();
      }
    });

    panel.copiloteStop = () => abort?.abort();
    if ('auto' in panel.dataset) audit();
  }

  Drupal.behaviors.valmontCopilote = {
    attach(context) {
      // Dans le panneau latéral, Drupal passe le panneau lui-même : once() seul ne chercherait que ses descendants.
      const panels = [...context.querySelectorAll('[data-copilote]')];
      if (context.matches?.('[data-copilote]')) panels.push(context);
      once('valmont-copilote', panels).forEach(init);
    },
    detach(context, settings, trigger) {
      if (trigger === 'unload') {
        once.remove('valmont-copilote', '[data-copilote]', context).forEach((panel) => panel.copiloteStop?.());
      }
    },
  };
})(Drupal, once, drupalSettings, globalThis.valmontCopilote);
