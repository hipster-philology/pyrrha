/* Pyrrha sub-tokens — pure helpers to edit "de+le" style values as a list of sub-tokens.
 *
 * A token keeps a single string per annotation column (lemma, POS, morph); when its control list has a
 * sub-element separator, that string is the ordered list of its sub-tokens' values joined by the separator.
 * Sub-tokens are index-aligned across columns: part i of lemma, POS and morph describe sub-token i. */
(function (root) {
  'use strict';

  const COLUMNS = ['lemma', 'POS', 'morph'];

  // Punctuation-only and numeric values ("." or "1.2") are single values, whatever the separator
  const NOT_COMPOUND = /^(?:[^\p{L}\p{N}_\s]+|\d+(?:[.,]\d+)*)$/u;

  /**
   * "de+le" -> ["de", "le"]. Parts are trimmed and empty parts are kept so columns stay index-aligned.
   * Single values are never split: it takes at least two non-empty parts to be a compound, and
   * punctuation-only or numeric values are always single.
   */
  function splitParts(value, sep) {
    if (value === null || value === undefined || value === '') return [];
    const text = String(value);
    if (!sep || NOT_COMPOUND.test(text.trim())) return [text];
    const parts = text.split(sep).map(p => p.trim());
    return parts.filter(Boolean).length > 1 ? parts : [text];
  }

  /** ["de", "le", ""] -> "de+le". Trailing empty parts are dropped. */
  function joinParts(parts, sep) {
    const out = parts.slice();
    while (out.length && !String(out[out.length - 1] ?? '').trim()) out.pop();
    return out.map(p => String(p ?? '').trim()).join(sep || '');
  }

  /** Number of sub-tokens implied by a value. */
  function countParts(value, sep) {
    return splitParts(value, sep).length;
  }

  /** Displayed columns that have a separator: those are edited part by part. */
  function splitColumns(seps, visible) {
    return (visible || COLUMNS).filter(c => COLUMNS.includes(c) && seps && seps[c]);
  }

  /**
   * Build the sub-token rows from the column values.
   * @param {{lemma?: string, POS?: string, morph?: string}} values
   * @param {{lemma?: string, POS?: string, morph?: string}} seps separator of each column
   * @param {string[]} columns columns to split (see splitColumns)
   * @param {number} [minRows] minimum number of rows (e.g. 2 when the user just asked for a split)
   * @returns {Array<{lemma: string, POS: string, morph: string}>}
   */
  function buildRows(values, seps, columns, minRows) {
    const cols = columns || COLUMNS;
    const parts = {};
    let n = minRows || 1;
    cols.forEach(c => {
      parts[c] = splitParts(values[c], seps[c]);
      n = Math.max(n, parts[c].length);
    });
    const rows = [];
    for (let i = 0; i < n; i++) {
      const row = { lemma: '', POS: '', morph: '' };
      cols.forEach(c => { row[c] = parts[c][i] ?? ''; });
      rows.push(row);
    }
    return rows;
  }

  /** Inverse of buildRows: one joined string per split column. */
  function composeRows(rows, seps, columns) {
    const out = {};
    (columns || COLUMNS).forEach(c => { out[c] = joinParts(rows.map(r => r[c]), seps[c]); });
    return out;
  }

  /** Split columns whose number of parts differs from the others (only filled columns count). */
  function partCountMismatch(values, seps, columns) {
    const counts = {};
    (columns || COLUMNS).forEach(c => {
      const n = splitParts(values[c], seps[c]).length;
      if (n > 0) counts[c] = n;
    });
    const distinct = new Set(Object.values(counts));
    return distinct.size > 1 ? counts : null;
  }

  function moveRow(rows, from, to) {
    if (to < 0 || to >= rows.length || from === to) return rows;
    const copy = rows.slice();
    const [item] = copy.splice(from, 1);
    copy.splice(to, 0, item);
    return copy;
  }

  function removeRow(rows, index) {
    return rows.filter((_, i) => i !== index);
  }

  const api = { COLUMNS, splitParts, joinParts, countParts, splitColumns, buildRows, composeRows, partCountMismatch, moveRow, removeRow };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.PyrrhaSubTokens = api;
})(typeof window !== 'undefined' ? window : this);
