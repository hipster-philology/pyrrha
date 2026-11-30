'use strict';

const S = require('../../app/statics/js/sub-tokens');

describe('splitParts / joinParts', () => {
  test('splits and trims', () => {
    expect(S.splitParts('de+le', '+')).toEqual(['de', 'le']);
    expect(S.splitParts(' de + le ', '+')).toEqual(['de', 'le']);
  });
  test('empty and null values give no parts', () => {
    expect(S.splitParts('', '+')).toEqual([]);
    expect(S.splitParts(null, '+')).toEqual([]);
  });
  test('without separator the value is a single part', () => {
    expect(S.splitParts('de+le', '')).toEqual(['de+le']);
  });
  test('keeps empty inner parts so columns stay aligned', () => {
    expect(S.splitParts('+le', '+')).toEqual(['', 'le']);
  });
  test('join drops trailing empty parts only', () => {
    expect(S.joinParts(['de', 'le', ''], '+')).toBe('de+le');
    expect(S.joinParts(['', 'le'], '+')).toBe('+le');
    expect(S.joinParts(['', ''], '+')).toBe('');
  });
  test('round trip', () => {
    expect(S.joinParts(S.splitParts('PRE+ART', '+'), '+')).toBe('PRE+ART');
  });
});

describe('buildRows / composeRows', () => {
  const cols = ['lemma', 'POS', 'morph'];
  test('aligns columns by index', () => {
    const rows = S.buildRows({ lemma: 'de+le', POS: 'PRE+ART', morph: 'None+Gend=Masc' }, '+', cols);
    expect(rows).toEqual([
      { lemma: 'de', POS: 'PRE', morph: 'None' },
      { lemma: 'le', POS: 'ART', morph: 'Gend=Masc' },
    ]);
  });
  test('pads the shorter columns', () => {
    const rows = S.buildRows({ lemma: 'de+le', POS: 'PRE', morph: '' }, '+', cols);
    expect(rows[1]).toEqual({ lemma: 'le', POS: '', morph: '' });
  });
  test('minRows asks for an extra empty row', () => {
    const rows = S.buildRows({ lemma: 'roi', POS: 'NOM', morph: '' }, '+', cols, 2);
    expect(rows).toHaveLength(2);
    expect(S.composeRows(rows, '+', cols)).toEqual({ lemma: 'roi', POS: 'NOM', morph: '' });
  });
  test('only displayed columns are used', () => {
    const rows = S.buildRows({ lemma: 'de+le', POS: 'PRE+ART', morph: 'x' }, '+', ['lemma']);
    expect(rows).toEqual([{ lemma: 'de', POS: '', morph: '' }, { lemma: 'le', POS: '', morph: '' }]);
  });
  test('composeRows is the inverse of buildRows', () => {
    const values = { lemma: 'de+le', POS: 'PRE+ART', morph: 'None+Gend=Masc' };
    expect(S.composeRows(S.buildRows(values, '+', cols), '+', cols)).toEqual(values);
  });
});

describe('partCountMismatch', () => {
  const cols = ['lemma', 'POS', 'morph'];
  test('null when counts agree or a column is empty', () => {
    expect(S.partCountMismatch({ lemma: 'de+le', POS: 'PRE+ART', morph: '' }, '+', cols)).toBeNull();
  });
  test('reports counts when they differ', () => {
    expect(S.partCountMismatch({ lemma: 'de+le', POS: 'PRE', morph: '' }, '+', cols)).toEqual({ lemma: 2, POS: 1 });
  });
});

describe('moveRow / removeRow', () => {
  const rows = [{ lemma: 'a' }, { lemma: 'b' }, { lemma: 'c' }];
  test('moves a row', () => {
    expect(S.moveRow(rows, 0, 1).map(r => r.lemma)).toEqual(['b', 'a', 'c']);
  });
  test('ignores out-of-range moves', () => {
    expect(S.moveRow(rows, 0, -1)).toBe(rows);
    expect(S.moveRow(rows, 2, 3)).toBe(rows);
  });
  test('removes a row without mutating', () => {
    expect(S.removeRow(rows, 1).map(r => r.lemma)).toEqual(['a', 'c']);
    expect(rows).toHaveLength(3);
  });
});
