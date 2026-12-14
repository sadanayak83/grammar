'use strict';

(() => {
  const $ = id => document.getElementById(id);
  const form = $('grammar-form');
  const editor = $('editor');
  const mode = $('correction-mode');
  const resultsSection = $('results-section');
  const resultsContainer = $('sentence-results');
  const status = $('live-status');
  const example = 'She go to college every day. I am interested on NLP. He bought an university book. I have seen him yesterday.';
  let request = null;
  let requestVersion = 0;
  let correctedText = '';

  function node(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
  }

  function plural(number, singular, multiple = singular + 's') {
    return `${number} ${number === 1 ? singular : multiple}`;
  }

  function updateCount() {
    $('character-count').textContent = `${Array.from(editor.value).length.toLocaleString()} / 5,000 characters`;
    editor.removeAttribute('aria-invalid');
  }

  function hideError() {
    $('error-message').hidden = true;
    $('error-message').textContent = '';
  }

  function showError(message) {
    $('error-message').textContent = message;
    $('error-message').hidden = false;
  }

  function setBusy(busy) {
    $('submit-button').disabled = busy;
    $('submit-button').classList.toggle('is-loading', busy);
    $('submit-button').querySelector('.button-label').textContent = busy ? 'Checking…' : 'Check Grammar';
    form.setAttribute('aria-busy', String(busy));
    mode.disabled = busy;
    editor.readOnly = busy;
    $('load-example').disabled = busy;
  }

  function resetOutput() {
    resultsSection.hidden = true;
    resultsContainer.replaceChildren();
    $('summary').replaceChildren();
    $('empty-state').hidden = false;
    correctedText = '';
    setCopyButton(false);
  }

  function setCopyButton(copied) {
    const button = $('copy-button');
    const label = copied ? 'Copied' : 'Copy corrected text';
    const icon = node('span', 'copy-icon', copied ? '✓' : '⧉');
    icon.setAttribute('aria-hidden', 'true');
    button.replaceChildren(node('span', 'copy-label', label), icon);
    button.setAttribute('aria-label', copied ? 'Copy corrected text (copied)' : label);
    button.title = copied ? 'Corrected text copied' : label;
  }

  function validSpan(start, end, length) {
    return Number.isInteger(start) && Number.isInteger(end) && start >= 0 && end >= start && end <= length;
  }

  function validateResponse(data) {
    if (!data || typeof data.original !== 'string' || typeof data.corrected !== 'string' ||
        !['guarded', 'basic'].includes(data.mode) || !Array.isArray(data.results) || !data.results.length ||
        !data.summary || !Number.isInteger(data.summary.applied) || data.summary.applied < 0 ||
        data.summary.sentences !== data.results.length) {
      throw new Error('invalid-response');
    }
    let editCount = 0;
    for (const result of data.results) {
      if (!result || typeof result.original !== 'string' || typeof result.corrected !== 'string' || !Array.isArray(result.errors)) {
        throw new Error('invalid-response');
      }
      const original = Array.from(result.original);
      const corrected = Array.from(result.corrected);
      editCount += result.errors.length;
      for (const edit of result.errors) {
        if (!edit || !validSpan(edit.start, edit.end, original.length) ||
            !validSpan(edit.corrected_start, edit.corrected_end, corrected.length) ||
            !['original', 'replacement', 'category', 'explanation'].every(key => typeof edit[key] === 'string') ||
            original.slice(edit.start, edit.end).join('') !== edit.original ||
            corrected.slice(edit.corrected_start, edit.corrected_end).join('') !== edit.replacement) {
          throw new Error('invalid-response');
        }
      }
    }
    if (editCount !== data.summary.applied) throw new Error('invalid-response');
  }

  function highlightedText(text, edits, corrected) {
    const fragment = document.createDocumentFragment();
    const chars = Array.from(text);
    let position = 0;
    const sorted = [...edits].sort((a, b) => (corrected ? a.corrected_start - b.corrected_start : a.start - b.start));
    for (const edit of sorted) {
      const start = corrected ? edit.corrected_start : edit.start;
      const end = corrected ? edit.corrected_end : edit.end;
      if (start < position) continue; // Defensive fallback for unexpected overlapping spans.
      fragment.append(document.createTextNode(chars.slice(position, start).join('')));
      const label = chars.slice(start, end).join('');
      const mark = node('mark', corrected ? 'correction-highlight' : 'issue-highlight', label);
      mark.title = `${edit.category}: ${edit.explanation}`;
      if (!label) {
        mark.classList.add('empty-edit');
        mark.textContent = corrected ? 'removed' : 'insert here';
        mark.setAttribute('aria-label', corrected ? `Removed ${edit.original}` : `Insert ${edit.replacement}`);
      }
      fragment.append(mark);
      position = end;
    }
    fragment.append(document.createTextNode(chars.slice(position).join('')));
    return fragment;
  }

  function renderSentence(result, index) {
    const card = node('article', 'sentence-card');
    const header = node('div', 'sentence-top');
    const title = node('span', 'sentence-index', `Sentence ${index + 1}`);
    const hasSuppressed = Array.isArray(result.suppressed) && result.suppressed.length > 0;
    const badge = node('span', 'sentence-status' + (!result.errors.length ? ' clean' : ''),
      result.errors.length ? plural(result.errors.length, 'correction') : hasSuppressed ? 'No corrections applied' : '✓ No issues detected');
    header.append(title, badge);
    card.append(header);

    const columns = node('div', 'sentence-columns');
    for (const [corrected, label] of [[false, 'ORIGINAL'], [true, 'CORRECTED']]) {
      const column = node('section', 'sentence-column');
      column.setAttribute('aria-label', label.toLowerCase() + ' sentence');
      column.append(node('h3', 'column-label', label));
      const paragraph = node('p', 'sentence-text');
      paragraph.append(highlightedText(corrected ? result.corrected : result.original, result.errors, corrected));
      column.append(paragraph);
      columns.append(column);
    }
    card.append(columns);

    if (result.errors.length) {
      const suggestions = node('div', 'suggestions');
      for (const edit of result.errors) {
        const suggestion = node('div', 'suggestion');
        suggestion.append(node('span', 'category-label', edit.category));
        const content = node('div', 'suggestion-content');
        const preview = node('div', 'edit-preview');
        preview.append(node('span', 'edit-before', edit.original || '(insert)'),
          node('span', 'edit-arrow', '→'), node('span', 'edit-after', edit.replacement || '(remove)'));
        content.append(preview, node('p', '', edit.explanation));
        suggestion.append(content);
        suggestions.append(suggestion);
      }
      card.append(suggestions);
    }
    if (Array.isArray(result.suppressed) && result.suppressed.length) {
      card.append(node('p', 'suppressed-note', `${plural(result.suppressed.length, 'additional suggestion')} left unapplied.`));
    }
    return card;
  }

  function render(data) {
    correctedText = data.corrected;
    const applied = data.summary.applied;
    const summary = $('summary');
    for (const [count, label] of [[data.summary.sentences, data.summary.sentences === 1 ? 'sentence checked' : 'sentences checked'], [applied, applied === 1 ? 'correction applied' : 'corrections applied']]) {
      const item = node('span', 'summary-item');
      item.append(node('strong', '', String(count)), document.createTextNode(label));
      summary.append(item);
    }
    const categories = new Set(data.results.flatMap(result => result.errors.map(edit => edit.category)));
    const categoriesItem = node('span', 'summary-item');
    categoriesItem.append(node('strong', '', String(categories.size)),
      document.createTextNode(categories.size === 1 ? 'error category' : 'error categories'));
    summary.append(categoriesItem, node('span', 'summary-mode', data.mode === 'guarded' ? 'CONSERVATIVE CHECK' : 'BASIC CHECK'));
    data.results.forEach((result, index) => resultsContainer.append(renderSentence(result, index)));
    resultsSection.hidden = false;
    $('empty-state').hidden = true;
    status.textContent = `Checked ${plural(data.summary.sentences, 'sentence')}. ${plural(applied, 'correction')} applied.`;
  }

  form.addEventListener('submit', async event => {
    event.preventDefault();
    if ($('submit-button').disabled) return;
    hideError();
    const text = editor.value;
    if (!text.trim()) {
      editor.setAttribute('aria-invalid', 'true');
      showError('Add a sentence or paragraph before checking your grammar.');
      editor.focus();
      return;
    }
    if (Array.from(text).length > 5000) {
      showError('Please shorten your text to 5,000 characters or fewer.');
      editor.setAttribute('aria-invalid', 'true');
      editor.focus();
      return;
    }
    const version = ++requestVersion;
    request = new AbortController();
    const controller = request;
    const timer = window.setTimeout(() => controller.abort(), 60000);
    resetOutput();
    setBusy(true);
    status.textContent = 'Checking your grammar. Please wait.';
    try {
      const response = await fetch(form.dataset.correctUrl, {
        method: 'POST',
        headers: {'Content-Type': 'application/json', 'Accept': 'application/json'},
        body: JSON.stringify({text, mode: mode.value}),
        signal: controller.signal
      });
      let data;
      try { data = await response.json(); } catch (_) { throw new Error('invalid-response'); }
      if (!response.ok) {
        const detail = typeof data?.error === 'string' ? data.error :
          typeof data?.error?.message === 'string' ? data.error.message : '';
        throw new Error(detail || (response.status === 503 ? 'The local grammar engine is unavailable. Please start it and try again.' : 'The grammar check could not be completed. Please try again.'));
      }
      validateResponse(data);
      if (version !== requestVersion) return;
      render(data);
    } catch (error) {
      if (version !== requestVersion) return;
      let message = error.message;
      if (error.name === 'AbortError') message = 'The grammar check took too long. Please try a shorter paragraph or check that the local engine is running.';
      else if (error instanceof TypeError) message = 'Unable to connect to the application. Check that the Flask server is running, then try again.';
      else if (message === 'invalid-response') message = 'The server returned an unexpected response. Please try again or check the application logs.';
      showError(message);
      status.textContent = 'The grammar check could not be completed.';
    } finally {
      window.clearTimeout(timer);
      if (version === requestVersion) { request = null; setBusy(false); }
    }
  });

  $('clear-button').addEventListener('click', () => {
    ++requestVersion;
    if (request) request.abort();
    request = null;
    setBusy(false);
    editor.value = '';
    updateCount();
    resetOutput();
    hideError();
    status.textContent = 'Input and results cleared.';
    editor.focus();
  });

  $('load-example').addEventListener('click', () => {
    editor.value = example;
    updateCount();
    resetOutput();
    hideError();
    editor.focus();
    status.textContent = 'Example text loaded. Select Check Grammar to review it.';
  });

  $('copy-button').addEventListener('click', async () => {
    const textToCopy = correctedText;
    try {
      await navigator.clipboard.writeText(textToCopy);
      if (correctedText !== textToCopy) return;
      setCopyButton(true);
      status.textContent = 'Corrected text copied to clipboard.';
    } catch (_) {
      showError('The browser could not access the clipboard. Select the corrected sentences and copy them manually.');
    }
  });

  mode.addEventListener('change', () => {
    $('mode-help').textContent = mode.value === 'guarded' ?
      'Filters optional and uncertain edits to reduce unnecessary changes.' :
      'Applies the first available suggestions, including optional edits. Review carefully.';
    resetOutput();
    hideError();
    status.textContent = 'Correction approach changed. Check your text to see new results.';
  });
  editor.addEventListener('input', () => {
    updateCount();
    if (!resultsSection.hidden) {
      resetOutput();
      status.textContent = 'Text changed. Check your text to see new results.';
    }
    hideError();
  });
  editor.addEventListener('keydown', event => {
    if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') {
      event.preventDefault();
      form.requestSubmit();
    }
  });
  updateCount();
})();
