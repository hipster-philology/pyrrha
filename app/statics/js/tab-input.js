/*
 * Value lists are tab-separated (lemma<TAB>gloss, label<TAB>readable<TAB>POS): in the text areas marked
 * with `data-tab-input`, the Tab key types a tabulation. Shift+Tab still goes back to the previous field,
 * and Escape followed by Tab moves to the next one.
 */
(function () {
  let leaving = false;
  document.addEventListener('keydown', function (event) {
    const field = event.target;
    if (!field.matches || !field.matches('textarea[data-tab-input]')) return;
    if (event.key === 'Escape') { leaving = true; return; }
    const tab = event.key === 'Tab' && !event.shiftKey && !event.ctrlKey && !event.altKey && !event.metaKey;
    if (tab && !leaving) {
      event.preventDefault();
      // insertText keeps the undo history, setRangeText is the fallback
      if (!document.execCommand('insertText', false, '\t')) {
        field.setRangeText('\t', field.selectionStart, field.selectionEnd, 'end');
        field.dispatchEvent(new Event('input', { bubbles: true }));
      }
    }
    leaving = false;
  });
})();
