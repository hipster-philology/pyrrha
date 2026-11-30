/* Pyrrha sub-tokens — pure helpers to edit "de+le" style values as a list of sub-tokens.
 *
 * A token keeps a single string per annotation column (lemma, POS, morph); when its control list has a
 * sub-element separator, that string is the ordered list of its sub-tokens' values joined by the separator.
 * Sub-tokens are index-aligned across columns: part i of lemma, POS and morph describe sub-token i. */
(function (root) {
  'use strict';

  const COLUMNS = ['lemma', 'POS', 'morph'];

  /** "de+le" -> ["de", "le"]. Parts are trimmed, empty parts are kept so columns stay index-aligned. */
  function splitParts(value, sep) {
    if (value === null || value === undefined || value === '') return [];
    if (!sep) return [String(value)];
    return String(value).split(sep).map(p => p.trim());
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

  /**
   * Build the sub-token rows from the column values.
   * @param {{lemma?: string, POS?: string, morph?: string}} values
   * @param {string} sep
   * @param {string[]} columns columns that are displayed
   * @param {number} [minRows] minimum number of rows (e.g. 2 when the user just asked for a split)
   * @returns {Array<{lemma: string, POS: string, morph: string}>}
   */
  function buildRows(values, sep, columns, minRows) {
    const cols = columns || COLUMNS;
    const parts = {};
    let n = minRows || 1;
    cols.forEach(c => {
      parts[c] = splitParts(values[c], sep);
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

  /** Inverse of buildRows: one joined string per displayed column. */
  function composeRows(rows, sep, columns) {
    const out = {};
    (columns || COLUMNS).forEach(c => { out[c] = joinParts(rows.map(r => r[c]), sep); });
    return out;
  }

  /** Columns whose number of non-trailing-empty parts differs from the others (only filled columns count). */
  function partCountMismatch(values, sep, columns) {
    const counts = {};
    (columns || COLUMNS).forEach(c => {
      const n = joinParts(splitParts(values[c], sep), sep) ? splitParts(values[c], sep).length : 0;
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

  const api = { COLUMNS, splitParts, joinParts, countParts, buildRows, composeRows, partCountMismatch, moveRow, removeRow };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.PyrrhaSubTokens = api;
})(typeof window !== 'undefined' ? window : this);
