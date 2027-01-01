/* Pyrrha annotation table — Vue 3 CDN, no build step */
(function () {
  'use strict';

  const { createApp, ref, reactive, computed, watch, nextTick, onMounted, onBeforeUnmount } = Vue;

  function csrfHeaders() {
    const token = document.querySelector('meta[name="csrf-token"]')?.content;
    return token ? { 'X-CSRFToken': token } : {};
  }

  // ── Allowed-list cache (session, 1 h TTL, 300 entries per category) ─────────
  const CACHE_TTL  = 60 * 60 * 1000;
  const CACHE_MAX  = 300;
  const _allowedCache = { lemma: new Map(), POS: new Map(), morph: new Map(), default: new Map() };

  function cachedAllowed(baseUrl, type, query, pos) {
    const store    = _allowedCache[type] ?? _allowedCache.default;
    const now      = Date.now();
    const cacheKey = `${baseUrl}\x00${query}\x00${pos}`;
    const entry    = store.get(cacheKey);
    if (entry && now - entry.ts < CACHE_TTL) {
      // Move to end of Map so LRU eviction keeps frequently-used entries alive
      store.delete(cacheKey);
      store.set(cacheKey, entry);
      return entry.promise;
    }
    if (store.size >= CACHE_MAX) store.delete(store.keys().next().value);
    const promise = fetch(baseUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...csrfHeaders() },
      body: JSON.stringify({ form: query, pos }),
    }).then(r => r.json()).then(d => Array.isArray(d) ? d : []).catch(() => []);
    store.set(cacheKey, { promise, ts: now });
    return promise;
  }

  // ── Autocomplete fetch ───────────────────────────────────────────────────────

  // pos: the POS of the token, so that only compatible morphologies are suggested
  async function fetchSuggestions(urls, type, query, pos = '') {
    if (!urls) return [];
    const q        = (query || '').toLowerCase();
    const postOpts = {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...csrfHeaders() },
      body: JSON.stringify({ form: q }),
    };
    const safeJson = p => p.then(r => r.json()).then(d => Array.isArray(d) ? d : []).catch(() => []);
    const [allowed, custom] = await Promise.all([
      urls.allowed ? cachedAllowed(urls.allowed, type, q, type === 'morph' ? pos : '') : Promise.resolve([]),
      urls.custom  ? safeJson(fetch(urls.custom, postOpts))  : Promise.resolve([]),
    ]);
    // Normalize to {value, label} regardless of API shape (plain string or object)
    const normalize = item => {
      if (!item) return null;
      return typeof item === 'string'
        ? { value: item, label: item }
        : { value: item.value, label: item.label || item.value };
    };
    const merged = [...allowed, ...custom].map(normalize).filter(Boolean);
    const seen = new Set();
    return merged.filter(item => {
      if (seen.has(item.value)) return false;
      seen.add(item.value); return true;
    }).sort((a, b) => a.value.localeCompare(b.value));
  }

  // ── AnnotationField ──────────────────────────────────────────────────────────

  const AnnotationField = {
    name: 'AnnotationField',
    props: {
      label: String,
      fieldKey: String,
      flagged: Boolean,           // the value, as loaded, is not in the control list
      pos: { type: String, default: '' },   // morph fields: POS of the token
      modelValue: { type: String, default: '' },
      savedValue: { type: String, default: '' },
      autocompleteUrls: Object,
      fieldType: { type: String, default: 'text' },
      invalid: { type: Boolean, default: false },
      customDictUrl: String,
    },
    emits: ['update:modelValue', 'dict-added', 'tab-next', 'tab-prev', 'save'],
    setup(props, { emit, expose }) {
      const open         = ref(false);
      const query        = ref('');
      const suggestions  = ref([]);
      const loading      = ref(false);
      const activeIndex  = ref(-1);
      const addingToDict = ref(false);
      const addedToDict  = ref(false);
      const root         = ref(null);
      const inputRef     = ref(null);   // single input for dropdown fields
      const glossRef     = ref(null);
      const ddListRef    = ref(null);
      let debounce = null;

      // Close when clicking outside — commit any typed query first so Save button click doesn't lose it
      function onDocClick(e) {
        if (root.value && !root.value.contains(e.target)) {
          confirming.value = false;
          if (open.value && query.value.trim()) emit('update:modelValue', query.value.trim());
          close();
        }
      }
      onMounted(() => document.addEventListener('mousedown', onDocClick));
      onBeforeUnmount(() => document.removeEventListener('mousedown', onDocClick));

      function close() {
        open.value = false;
        activeIndex.value = -1;
        query.value = '';
      }

      // Exposed: lets TokenRow focus this field via Tab navigation
      function focus() {
        nextTick(() => {
          if (props.autocompleteUrls) inputRef.value?.focus();
          else glossRef.value?.focus();
        });
      }

      // Commit any typed query to model value — called by TokenRow before saving
      function flush() {
        if (open.value && query.value.trim()) {
          emit('update:modelValue', query.value.trim());
        }
      }

      expose({ focus, flush });

      // Called when the autocomplete input receives focus
      function onInputFocus() {
        confirming.value = false;
        open.value = true;
        query.value = props.modelValue ?? '';
        activeIndex.value = -1;
        suggestions.value = [];
        if (props.autocompleteUrls) {
          loading.value = true;
          fetchSuggestions(props.autocompleteUrls, props.fieldType, query.value, props.pos).then(s => {
            suggestions.value = s;
            loading.value = false;
          });
        }
      }

      function onQueryInput(e) {
        if (!open.value) {
          // Field was closed (e.g. after Ctrl+Enter): start fresh from the typed character only
          open.value = true;
          query.value = e.data ?? '';
          activeIndex.value = -1;
          suggestions.value = [];
        } else {
          query.value = e.target.value;
          activeIndex.value = -1;
        }
        if (!props.autocompleteUrls) return;
        clearTimeout(debounce);
        debounce = setTimeout(() => {
          loading.value = true;
          fetchSuggestions(props.autocompleteUrls, props.fieldType, query.value, props.pos).then(s => {
            suggestions.value = s;
            loading.value = false;
          });
        }, 180);
      }

      function itemCount() {
        return filteredSuggestions.value.length + (hasCustomEntry.value ? 1 : 0);
      }

      function scrollActiveIntoView() {
        if (!ddListRef.value) return;
        const items = ddListRef.value.querySelectorAll('.dd-item');
        items[activeIndex.value]?.scrollIntoView({ block: 'nearest' });
      }

      function onInputKeydown(e) {
        if (e.ctrlKey && e.key === 'Enter') {
          e.preventDefault();
          if (query.value.trim()) emit('update:modelValue', query.value.trim());
          close();
          emit('save');
          return;
        }
        if (e.key === 'Tab') {
          e.preventDefault();
          if (query.value.trim()) emit('update:modelValue', query.value.trim());
          close();
          if (e.shiftKey) emit('tab-prev', props.fieldKey);
          else            emit('tab-next', props.fieldKey);
          return;
        }
        if (e.key === 'Escape') { e.preventDefault(); close(); return; }
        if (!open.value) return;
        if (e.key === 'ArrowDown') {
          e.preventDefault();
          activeIndex.value = Math.min(activeIndex.value + 1, itemCount() - 1);
          nextTick(scrollActiveIntoView);
        } else if (e.key === 'ArrowUp') {
          e.preventDefault();
          activeIndex.value = Math.max(activeIndex.value - 1, -1);
          nextTick(scrollActiveIntoView);
        } else if (e.key === 'Enter') {
          e.preventDefault();
          if (activeIndex.value >= 0 && activeIndex.value < filteredSuggestions.value.length) {
            pick(filteredSuggestions.value[activeIndex.value]);
          } else if (activeIndex.value === filteredSuggestions.value.length && hasCustomEntry.value) {
            pickCustom();
          } else if (query.value.trim()) {
            pickCustom();
          }
        }
      }

      function onGlossKeydown(e) {
        if (e.ctrlKey && e.key === 'Enter') {
          e.preventDefault();
          emit('save');
        } else if (e.key === 'Tab') {
          e.preventDefault();
          if (e.shiftKey) emit('tab-prev', props.fieldKey);
          else            emit('tab-next', props.fieldKey);
        }
      }

      function pick(item) {
        emit('update:modelValue', item.value);
        close();
      }

      function pickCustom() {
        if (query.value.trim()) {
          emit('update:modelValue', query.value.trim());
          close();
        }
      }

      async function addToDict() {
        if (!props.customDictUrl || !props.modelValue) return;
        addingToDict.value = true;
        try {
          const body = new FormData();
          body.append('value', props.modelValue);
          body.append('category', props.fieldKey || props.label);
          const resp = await fetch(props.customDictUrl, { method: 'PATCH', body, headers: csrfHeaders() });
          const data = await resp.json();
          if (data.status !== false) { addedToDict.value = true; emit('dict-added'); }
        } finally { addingToDict.value = false; }
      }

      function onGlossInput(e) { emit('update:modelValue', e.target.value); }

      const isDirty = computed(() => (props.modelValue ?? '') !== (props.savedValue ?? ''));

      const filteredSuggestions = computed(() => suggestions.value);

      const showFlag = computed(() => props.flagged && !props.invalid && !addedToDict.value
        && !!props.modelValue && !isDirty.value);

      // Adding a flagged value takes two steps: "+" only opens the confirmation
      const confirming = ref(false);
      const cancelRef  = ref(null);
      function askToAdd() {
        close();
        confirming.value = true;
        nextTick(() => cancelRef.value?.focus());   // a stray Enter adds nothing
      }
      function cancelAdd() { confirming.value = false; }
      async function confirmAdd() {
        await addToDict();
        confirming.value = false;
      }
      watch(showFlag, flag => { if (!flag) cancelAdd(); });

      const hasCustomEntry = computed(() =>
        query.value.trim() && !suggestions.value.some(item => item.value === query.value.trim())
      );

      watch(() => props.modelValue, () => { addedToDict.value = false; });

      return {
        open, query, loading, activeIndex, showFlag,
        confirming, cancelRef, askToAdd, cancelAdd, confirmAdd,
        addingToDict, addedToDict,
        root, inputRef, glossRef, ddListRef,
        isDirty, filteredSuggestions, hasCustomEntry,
        close, onInputFocus, onQueryInput, onInputKeydown, onGlossKeydown,
        pick, pickCustom, addToDict, onGlossInput,
      };
    },
    template: `
      <div class="anno-field" :data-field="fieldKey" ref="root">

        <!-- Gloss: plain inline input (no autocomplete) -->
        <template v-if="!autocompleteUrls">
          <div :class="['anno-field-label', isDirty && 'anno-field-label--dirty']">{{ label }}</div>
          <input
            ref="glossRef"
            :class="['anno-input--inline', isDirty && 'anno-input--dirty']"
            :value="modelValue"
            @input="onGlossInput"
            @keydown="onGlossKeydown"
            autocomplete="off" spellcheck="false" placeholder="—"
          />
        </template>

        <!-- Autocomplete fields (lemma, POS, morph) -->
        <template v-else>
          <div :class="['anno-field-label',
            isDirty && !invalid && 'anno-field-label--dirty',
            (invalid && !addedToDict || showFlag) && 'anno-field-label--invalid']">{{ label }}<button
              v-if="showFlag && customDictUrl" type="button" class="anno-dict-add" tabindex="-1"
              title="Not in the list: add it to the custom dictionary" aria-haspopup="dialog"
              @click="askToAdd">+</button></div>
          <input
            ref="inputRef"
            :class="['anno-field-input',
              open && 'open',
              isDirty && !invalid && 'dirty',
              (invalid && !addedToDict || showFlag) && 'invalid']"
            :title="showFlag ? 'Not in the ' + label + ' list' : null"
            :value="open ? query : (modelValue || '')"
            :placeholder="open ? (modelValue || '—') : '—'"
            @focus="onInputFocus"
            @input="onQueryInput"
            @keydown="onInputKeydown"
            autocomplete="off" spellcheck="false"
          />

          <!-- Confirmation before adding a value which was already on the token -->
          <div v-if="confirming" class="anno-confirm" role="dialog" aria-label="Add to custom dictionary"
               @keydown.esc.stop.prevent="cancelAdd">
            <p>Add <code>{{ modelValue }}</code> to the <strong>{{ label }}</strong> custom dictionary of this corpus?</p>
            <div class="anno-confirm-actions">
              <button ref="cancelRef" type="button" class="anno-confirm-cancel" @click="cancelAdd">Cancel</button>
              <button type="button" class="anno-confirm-add" :disabled="addingToDict" @click="confirmAdd">
                {{ addingToDict ? 'Adding…' : 'Add to dictionary' }}
              </button>
            </div>
          </div>

          <!-- Invalid popdown -->
          <div v-if="invalid && !addedToDict && !open" class="field-error-popdown">
            <div class="field-error-msg">
              <svg width="11" height="11" viewBox="0 0 12 12" fill="none">
                <circle cx="6" cy="6" r="5.5" stroke="#c0392b"/>
                <path d="M6 3.5v3M6 8h.01" stroke="#c0392b" stroke-width="1.2" stroke-linecap="round"/>
              </svg>
              <span><code>{{ modelValue }}</code> not in {{ label }} list</span>
            </div>
            <button class="field-error-action" @mousedown.prevent="addToDict" :disabled="addingToDict">
              <span class="yellow-dot"></span>
              Add <strong style="font-family:'IBM Plex Mono',monospace;margin:0 3px">{{ modelValue }}</strong> to custom dictionary
            </button>
          </div>

          <!-- Suggestion dropdown -->
          <div v-if="open" class="anno-dropdown">
            <div class="dd-list" ref="ddListRef">
              <div v-if="loading" class="dd-item" style="color:var(--at-text-muted)">Loading…</div>
              <template v-else>
                <div
                  v-for="(item, idx) in filteredSuggestions"
                  :key="item.value"
                  :data-val="item.value"
                  :class="['dd-item', item.value === modelValue && 'selected', idx === activeIndex && 'active']"
                  @mousedown.prevent="pick(item)"
                >
                  <span>{{ item.value }}</span>
                  <span v-if="item.label !== item.value" class="dd-item-label">{{ item.label }}</span>
                </div>
                <div
                  v-if="hasCustomEntry"
                  :class="['dd-item', 'dd-item--custom', activeIndex === filteredSuggestions.length && 'active']"
                  @mousedown.prevent="pickCustom"
                >
                  <span>"{{ query }}"</span>
                  <span class="dd-item-label">Use custom value</span>
                </div>
                <div v-if="!filteredSuggestions.length && !hasCustomEntry" class="dd-item" style="color:var(--at-text-muted)">
                  No matches
                </div>
              </template>
            </div>
          </div>
        </template>

      </div>
    `,
  };

  // ── SubTokenEditor ───────────────────────────────────────────────────────────
  // Edits "de+le" style values as an ordered list of sub-tokens (one card each), index-aligned across
  // lemma / POS / morph. It only reads and writes the three joined strings, so saving is unchanged.

  const ST = window.PyrrhaSubTokens;
  let _subUid = 0;

  const SubTokenEditor = {
    name: 'SubTokenEditor',
    components: { AnnotationField },
    props: {
      lemma: { type: String, default: '' },
      POS:   { type: String, default: '' },
      morph: { type: String, default: '' },
      saved: Object,              // { lemma, POS, morph } as last saved
      seps: Object,               // separator of each column: { lemma, POS, morph }
      columns: Array,             // columns edited part by part (those that have a separator)
      minRows: { type: Number, default: 1 },
      urls: Object,
      invalidFields: { type: Object, default: () => ({}) },
      flaggedFields: { type: Object, default: () => ({}) },
    },
    emits: ['update:values', 'collapse', 'tab-row-next', 'tab-row-prev', 'save', 'dict-added'],
    setup(props, { emit, expose }) {
      const labels = { lemma: 'Lemma', POS: 'POS', morph: 'Morph' };
      const withKeys = rows => rows.map(r => ({ ...r, _k: ++_subUid }));
      const current = () => ({ lemma: props.lemma, POS: props.POS, morph: props.morph });

      const rows = ref(withKeys(ST.buildRows(current(), props.seps, props.columns, props.minRows)));
      const cells = {};           // `${rowKey}:${col}` -> AnnotationField instance
      const badParts = reactive({ lemma: [], POS: [], morph: [] });
      const flaggedParts = reactive({ lemma: [], POS: [], morph: [] });

      // Values changed from outside (save response, reset): rebuild, unless rows already say the same thing
      watch(() => [props.lemma, props.POS, props.morph], () => {
        const composed = ST.composeRows(rows.value, props.seps, props.columns);
        const now = current();
        if (props.columns.some(c => composed[c] !== (now[c] ?? ''))) {
          rows.value = withKeys(ST.buildRows(now, props.seps, props.columns, 1));
        }
      });

      function push() {
        emit('update:values', ST.composeRows(rows.value, props.seps, props.columns));
      }

      function setCell(row, col, value) {
        row[col] = value ?? '';
        const idx = badParts[col].indexOf(rows.value.indexOf(row));
        if (idx >= 0) badParts[col].splice(idx, 1);
        push();
      }

      function savedPart(col, i) {
        return ST.splitParts(props.saved?.[col], props.seps[col])[i] ?? '';
      }

      function addRow() {
        const row = { lemma: '', POS: '', morph: '', _k: ++_subUid };
        rows.value.push(row);
        nextTick(() => cells[`${row._k}:${props.columns[0]}`]?.focus());
      }

      function removeRow(i) {
        if (rows.value.length <= 1) return;
        rows.value = ST.removeRow(rows.value, i);
        props.columns.forEach(c => { badParts[c] = []; });
        push();
        if (rows.value.length === 1) emit('collapse');
      }

      function moveRow(i, delta) {
        rows.value = ST.moveRow(rows.value, i, i + delta);
        props.columns.forEach(c => { badParts[c] = []; });
        push();
      }

      // ── Validation: the server flags a whole column; find which parts are the unknown ones ──
      async function locateInvalid(col, target = badParts) {
        const urls = props.urls.autocomplete?.[col];
        const type = col === 'morph' ? 'morph' : 'text';
        const bad = [];
        await Promise.all(rows.value.map(async (row, i) => {
          const part = (row[col] || '').trim();
          if (!part) return;
          const found = await fetchSuggestions(urls, type, part, col === 'morph' ? row.POS : '');
          if (!found.some(item => item.value === part)) bad.push(i);
        }));
        // Nothing individually unknown (e.g. the whole value was rejected): flag every filled part
        target[col] = bad.length ? bad : rows.value.map((r, i) => (r[col] ? i : -1)).filter(i => i >= 0);
      }

      // Values already unallowed when the page was loaded
      watch(() => props.flaggedFields, flagged => {
        props.columns.forEach(col => {
          if (flagged[col.toLowerCase()]) locateInvalid(col, flaggedParts);
          else flaggedParts[col] = [];
        });
      }, { deep: true, immediate: true });

      watch(() => props.invalidFields, inv => {
        props.columns.forEach(col => {
          if (inv[col.toLowerCase()]) locateInvalid(col);
          else badParts[col] = [];
        });
      }, { deep: true });

      function isBad(i, col) { return badParts[col].includes(i); }

      function isFlagged(i, col) { return flaggedParts[col].includes(i); }

      function onPartDictAdded(i, col) {
        const parts = badParts[col].includes(i) ? badParts : flaggedParts;
        const idx = parts[col].indexOf(i);
        if (idx >= 0) parts[col].splice(idx, 1);
        if (parts[col].length === 0) emit('dict-added', col);
      }

      const mismatch = computed(() => {
        const counts = ST.partCountMismatch(current(), props.seps, props.columns);
        return counts ? Object.entries(counts).map(([c, n]) => `${n} ${labels[c]}`).join(' · ') : null;
      });

      // ── Keyboard navigation across all cells, row by row ──
      const order = () => rows.value.flatMap(r => props.columns.map(c => `${r._k}:${c}`));
      function onTab(key, delta) {
        const keys = order();
        const idx = keys.indexOf(key);
        const target = keys[idx + delta];
        if (target) cells[target]?.focus();
        else emit(delta > 0 ? 'tab-row-next' : 'tab-row-prev');
      }
      function focusFirst() { cells[order()[0]]?.focus(); }
      function focusLast()  { const k = order(); cells[k[k.length - 1]]?.focus(); }
      function flush() { Object.values(cells).forEach(c => c?.flush?.()); }
      expose({ focusFirst, focusLast, flush });

      const setCellRef = (key) => (el) => { if (el) cells[key] = el; else delete cells[key]; };

      return {
        rows, labels, mismatch, setCell, savedPart, addRow, removeRow, moveRow,
        isBad, isFlagged, onPartDictAdded, onTab, setCellRef,
      };
    },
    template: `
      <div class="sub-editor">
        <div v-for="(row, i) in rows" :key="row._k" class="sub-card">
          <div class="sub-rail" aria-hidden="true">
            <span class="sub-index">{{ i + 1 }}</span>
          </div>
          <div class="sub-fields">
            <AnnotationField v-for="col in columns" :key="col"
              :ref="setCellRef(row._k + ':' + col)"
              :label="labels[col]" :field-key="col"
              :model-value="row[col]" :saved-value="savedPart(col, i)"
              :autocomplete-urls="urls.autocomplete?.[col]"
              :field-type="col === 'morph' ? 'morph' : 'text'"
              :invalid="isBad(i, col)"
              :flagged="isFlagged(i, col)"
              :pos="col === 'morph' ? row.POS : ''"
              :custom-dict-url="urls.custom_dict"
              @update:modelValue="v => setCell(row, col, v)"
              @dict-added="onPartDictAdded(i, col)"
              @tab-next="onTab(row._k + ':' + col, 1)"
              @tab-prev="onTab(row._k + ':' + col, -1)"
              @save="$emit('save')"
            />
          </div>
          <div class="sub-actions">
            <button type="button" class="sub-btn" tabindex="-1" title="Move up"
                    :disabled="i === 0" @click="moveRow(i, -1)">↑</button>
            <button type="button" class="sub-btn" tabindex="-1" title="Move down"
                    :disabled="i === rows.length - 1" @click="moveRow(i, 1)">↓</button>
            <button type="button" class="sub-btn sub-btn--remove" tabindex="-1" title="Remove this sub-token"
                    :disabled="rows.length <= 1" @click="removeRow(i)">×</button>
          </div>
        </div>
        <div class="sub-footer">
          <button type="button" class="sub-add-btn" tabindex="-1" @click="addRow">
            <span aria-hidden="true">+</span> sub-token
          </button>
          <span v-if="mismatch" class="sub-hint" title="Each column should have the same number of parts">
            Uneven parts: {{ mismatch }}
          </span>
        </div>
      </div>
    `,
  };

  // ── BulkBar ──────────────────────────────────────────────────────────────────
  // Give the same values to every selected token. An empty field leaves that column as it is.

  const BulkBar = {
    name: 'BulkBar',
    components: { AnnotationField },
    props: { selected: Array, visibleColumns: Array, urls: Object },
    emits: ['applied', 'clear'],
    setup(props, { emit }) {
      const labels  = { lemma: 'Lemma', POS: 'POS', morph: 'Morph' };
      const columns = ['lemma', 'POS', 'morph'].filter(k => props.visibleColumns.includes(k));
      const values  = reactive({ lemma: '', POS: '', morph: '' });
      const applying = ref(false);
      const status   = ref(null);     // { ok, message }
      const invalid  = ref({});
      const fields = {};
      const setField = col => el => { if (el) fields[col] = el; else delete fields[col]; };

      function focusNext(col, delta) { fields[columns[columns.indexOf(col) + delta]]?.focus(); }
      function setValue(col, value) { values[col] = value ?? ''; invalid.value = {}; status.value = null; }

      async function apply() {
        Object.values(fields).forEach(f => f.flush());
        await nextTick();
        const filled = Object.fromEntries(columns.filter(c => values[c]).map(c => [c, values[c]]));
        if (!Object.keys(filled).length) {
          status.value = { ok: false, message: 'Fill at least one field' };
          return;
        }
        applying.value = true;
        status.value = null;
        invalid.value = {};
        try {
          const resp = await fetch(props.urls.bulk, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', ...csrfHeaders() },
            body: JSON.stringify({ token_ids: props.selected, ...filled }),
          });
          const data = await resp.json();
          if (resp.ok) {
            const n = data.tokens.length;
            status.value = { ok: true, message: `${n} token${n > 1 ? 's' : ''} updated` };
            emit('applied', data.tokens);
          } else {
            invalid.value = Object.fromEntries(
              Object.entries(data.details || {}).filter(([, valid]) => !valid).map(([col]) => [col, true]));
            status.value = { ok: false, message: data.message || 'Error' };
          }
        } catch (_) {
          status.value = { ok: false, message: 'Network error' };
        } finally {
          applying.value = false;
        }
      }

      return { labels, columns, values, applying, status, invalid, setField, focusNext, setValue, apply };
    },
    template: `
      <div class="at-bulk">
        <span class="at-bulk-count">{{ selected.length }} selected</span>
        <div class="at-bulk-fields">
          <AnnotationField v-for="col in columns" :key="col" :ref="setField(col)"
            :label="labels[col]" :field-key="col" :field-type="col === 'morph' ? 'morph' : 'text'"
            :model-value="values[col]" saved-value="" :invalid="!!invalid[col]"
            :autocomplete-urls="urls.autocomplete?.[col]" :pos="col === 'morph' ? values.POS : ''"
            @update:modelValue="v => setValue(col, v)"
            @tab-next="focusNext(col, 1)" @tab-prev="focusNext(col, -1)" @save="apply" />
        </div>
        <button type="button" class="save-btn at-bulk-apply" :disabled="applying || !selected.length" @click="apply">
          {{ applying ? 'Applying…' : 'Apply to selected' }}
        </button>
        <button type="button" class="at-bulk-clear" @click="$emit('clear')">Clear selection</button>
        <span v-if="status" :class="['at-bulk-status', status.ok ? 'at-bulk-status--ok' : 'at-bulk-status--err']">{{ status.message }}</span>
      </div>
    `,
  };

  // ── TokenRow ─────────────────────────────────────────────────────────────────

  const TokenRow = {
    name: 'TokenRow',
    components: { AnnotationField, SubTokenEditor },
    props: {
      token: Object,
      visibleColumns: Array,
      urls: Object,
      page: Number,
      isBookmarked: Boolean,
      selected: Boolean,
    },
    emits: ['tab-row-next', 'tab-row-prev', 'toggle-select'],
    setup(props, { emit: rowEmit, expose }) {
      const state = reactive({
        lemma: props.token.lemma ?? '',
        POS:   props.token.POS   ?? '',
        morph: props.token.morph ?? '',
        gloss: props.token.gloss ?? '',
        similar: props.token.similar ?? 0,
        similarLink: props.token.similar_link ?? null,
        similarRecordLink: null,   // set only from save response → tokens_similar_to_record
        similarRecordCount: 0,
        similarLemma: null,        // { count, lemma, link }, set from the save response
        changed: props.token.changed ?? false,
        saving: false,
        saveStatus: null,
        saveMessage: '',
        invalidFields: {},
        flaggedFields: Object.fromEntries((props.token.unallowed || []).map(c => [c.toLowerCase(), true])),
        needs_review: props.token.needs_review ?? false,
        review_comment: props.token.review_comment ?? '',
        split: false,        // sub-token editor shown
        splitMin: 1,         // minimum number of sub-token cards when the editor is opened
        showReviewPanel: false,
        reviewSaving: false,
      });

      const saved = reactive({
        lemma: props.token.lemma ?? '',
        POS:   props.token.POS   ?? '',
        morph: props.token.morph ?? '',
        gloss: props.token.gloss ?? '',
      });

      const hasLemma   = computed(() => props.visibleColumns.includes('lemma'));
      const hasPOS     = computed(() => props.visibleColumns.includes('POS'));
      const hasMorph   = computed(() => props.visibleColumns.includes('morph'));
      const hasGloss   = computed(() => props.visibleColumns.includes('gloss'));
      const hasSimilar = computed(() => props.visibleColumns.includes('similar'));

      // ── Sub-tokens ("de+le"): only when the control list defines a separator ──
      const subSeps    = ST ? (props.urls.sub_separators || {}) : {};
      const subColumns = ST ? ST.splitColumns(subSeps, props.visibleColumns) : [];   // edited part by part
      const canSplit   = computed(() => subColumns.length > 0);
      // Columns shown below the sub-tokens as a single field: no separator for them, plus gloss
      const wholeKeys  = ['lemma', 'POS', 'morph', 'gloss'].filter(k => props.visibleColumns.includes(k) && !subColumns.includes(k));
      const partsInUse = () => Math.max(0, ...subColumns.map(c => ST.countParts(state[c], subSeps[c])));
      // Exact annotations win: a compound-looking value that is itself in the control list (or the corpus
      // dictionary) stays whole. Without a control list for the column, nothing says it is, so it opens.
      async function shouldOpen() {
        const cols = subColumns.filter(c => ST.countParts(state[c], subSeps[c]) > 1);
        if (!cols.length) return false;
        const known = await Promise.all(cols.map(async c => {
          const ac = props.urls.autocomplete?.[c];
          if (!ac?.controlled) return false;
          const items = await fetchSuggestions(ac, c === 'morph' ? 'morph' : 'text', state[c], state.POS);
          return items.some(item => item.value === state[c]);
        }));
        return !known.every(Boolean);
      }
      async function openIfCompound() {
        if (canSplit.value && !state.split && partsInUse() > 1 && await shouldOpen()) {
          state.splitMin = 1; state.split = true;
        }
      }
      // On load, and whenever a value now holds several parts (typed, picked, or returned by a save)
      onMounted(openIfCompound);
      watch(() => [state.lemma, state.POS, state.morph], openIfCompound);
      const refSub = ref(null);
      function startSplit() { state.splitMin = 2; state.split = true; }
      function onSubValues(vals) { subColumns.forEach(c => { state[c] = vals[c] ?? ''; }); }
      function onSubCollapse() { state.split = false; }
      const wholeRefs = () => ({ lemma: refLemma, POS: refPOS, morph: refMorph, gloss: refGloss });
      function onSubTabNext() {
        if (wholeKeys.length) wholeRefs()[wholeKeys[0]].value?.focus(); else rowEmit('tab-row-next');
      }

      const rowClass = computed(() => ['at-row', state.changed && 'at-row--changed', state.needs_review && 'at-row--needs-review', props.isBookmarked && 'at-row--bookmark']);
      const simClass = computed(() => {
        if (state.similar > 100) return 'sim-badge sim-badge--many';
        if (state.similar > 0)   return 'sim-badge sim-badge--has';
        return 'sim-badge';
      });

      const acUrls = {
        lemma: props.urls.autocomplete?.lemma ?? null,
        POS:   props.urls.autocomplete?.POS   ?? null,
        morph: props.urls.autocomplete?.morph ?? null,
        gloss: props.urls.autocomplete?.gloss ?? null,
      };

      // Named refs for tab navigation
      const refLemma = ref(null);
      const refPOS   = ref(null);
      const refMorph = ref(null);
      const refGloss = ref(null);

      const orderedFieldRefs = computed(() => {
        const pairs = [
          [hasLemma,  refLemma],
          [hasPOS,    refPOS],
          [hasMorph,  refMorph],
          [hasGloss,  refGloss],
        ];
        return pairs.filter(([vis]) => vis.value).map(([, r]) => r);
      });

      function focusByKey(key) {
        const map = { lemma: refLemma, POS: refPOS, morph: refMorph, gloss: refGloss };
        map[key]?.value?.focus();
      }

      function onTabNext(fromKey) {
        if (state.split) {   // sub-tokens first, then the whole-token fields in order
          const next = wholeKeys[wholeKeys.indexOf(fromKey) + 1];
          if (next) wholeRefs()[next].value?.focus(); else rowEmit('tab-row-next');
          return;
        }
        const refs = orderedFieldRefs.value;
        const keys = ['lemma', 'POS', 'morph', 'gloss'].filter(k => props.visibleColumns.includes(k === 'POS' ? 'POS' : k));
        const idx = keys.indexOf(fromKey);
        if (idx >= 0 && idx < refs.length - 1) refs[idx + 1].value?.focus();
        else rowEmit('tab-row-next');
      }

      function onTabPrev(fromKey) {
        if (state.split) {
          const prev = wholeKeys[wholeKeys.indexOf(fromKey) - 1];
          if (prev) wholeRefs()[prev].value?.focus(); else refSub.value?.focusLast();
          return;
        }
        const refs = orderedFieldRefs.value;
        const keys = ['lemma', 'POS', 'morph', 'gloss'].filter(k => props.visibleColumns.includes(k === 'POS' ? 'POS' : k));
        const idx = keys.indexOf(fromKey);
        if (idx > 0) refs[idx - 1].value?.focus();
        else rowEmit('tab-row-prev');
      }

      function focusFirst() {
        if (state.split) refSub.value?.focusFirst();
        else orderedFieldRefs.value[0]?.value?.focus();
      }
      function focusLast() {
        if (state.split) {
          if (wholeKeys.length) wholeRefs()[wholeKeys[wholeKeys.length - 1]].value?.focus(); else refSub.value?.focusLast();
          return;
        }
        const r = orderedFieldRefs.value; r[r.length - 1]?.value?.focus();
      }

      async function save() {
        // Commit any value the user has typed but not yet confirmed via pick/Enter
        [refLemma, refPOS, refMorph, refGloss, refSub].forEach(r => r.value?.flush?.());
        await nextTick();
        const unchanged =
          state.lemma === saved.lemma &&
          state.POS   === saved.POS   &&
          state.morph === saved.morph &&
          state.gloss === saved.gloss;
        if (unchanged) {
          state.saveStatus = 'unchanged';
          return;
        }
        state.saving = true;
        state.saveStatus = null;
        state.invalidFields = {};
        state.similarRecordLink = null;
        state.similarRecordCount = 0;
        state.similarLemma = null;
        const body = new FormData();
        if (hasLemma.value)  body.append('lemma', state.lemma);
        if (hasPOS.value)    body.append('POS',   state.POS);
        if (hasMorph.value)  body.append('morph', state.morph);
        if (hasGloss.value)  body.append('gloss', state.gloss);
        try {
          const resp = await fetch(`${props.urls.save}${props.token.id}`, { method: 'POST', body, headers: csrfHeaders() });
          const data = await resp.json();
          if (resp.ok) {
            state.changed = true;
            state.saveStatus = 'ok';
            state.similarRecordLink = null;
            state.similarRecordCount = 0;
            if (data.similar) {
              state.similar = data.similar.count;
              state.similarLink = data.similar.link;
              if (data.similar.count > 0) {
                state.similarRecordLink = data.similar.link;
                state.similarRecordCount = data.similar.count;
              }
            }
            state.similarLemma = data.similar_lemma ?? null;
            if (data.token) {
              state.lemma = data.token.lemma ?? '';
              state.POS   = data.token.POS   ?? '';
              state.morph = data.token.morph ?? '';
              state.gloss = data.token.gloss ?? '';
            }
            saved.lemma = state.lemma; saved.POS = state.POS;
            saved.morph = state.morph; saved.gloss = state.gloss;
            state.flaggedFields = {};   // a successful save means every value is allowed
          } else if (resp.status === 403 && data.details) {
            state.saveStatus = 'error';
            state.saveMessage = data.message || 'Invalid value';
            const inv = {};
            for (const [field, valid] of Object.entries(data.details)) {
              if (valid === false) inv[field.toLowerCase()] = true;
            }
            state.invalidFields = inv;
          } else if (resp.status === 400) {
            state.saveStatus = 'info';
            state.saveMessage = data.message || 'No value was changed';
          } else {
            state.saveStatus = 'error';
            state.saveMessage = data.message || 'Error';
          }
        } catch (e) {
          state.saveStatus = 'error'; state.saveMessage = 'Network error';
        } finally {
          state.saving = false;
        }
      }

      function onDictAdded(field) {
        const key = field.toLowerCase();
        if (state.flaggedFields[key]) {
          const flagged = { ...state.flaggedFields };
          delete flagged[key];
          state.flaggedFields = flagged;
          if (!state.invalidFields[key]) return;   // nothing was being saved
        }
        const inv = { ...state.invalidFields };
        delete inv[key];
        state.invalidFields = inv;
        if (Object.keys(state.invalidFields).length === 0) save();
      }

      async function saveReview(markForReview) {
        state.reviewSaving = true;
        try {
          const body = new FormData();
          body.append('needs_review', markForReview ? 'true' : 'false');
          if (markForReview && state.review_comment) {
            body.append('review_comment', state.review_comment);
          }
          const resp = await fetch(`${props.urls.review}${props.token.id}`, { method: 'POST', body, headers: csrfHeaders() });
          if (resp.ok) {
            const data = await resp.json();
            state.needs_review = data.token.needs_review;
            state.review_comment = data.token.review_comment ?? '';
            state.showReviewPanel = false;
          }
        } finally {
          state.reviewSaving = false;
        }
      }

      expose({ focusFirst, focusLast });

      return {
        state, saved, rowClass, simClass,
        hasLemma, hasPOS, hasMorph, hasGloss, hasSimilar,
        subSeps, subColumns, wholeKeys, canSplit, refSub, startSplit, onSubValues, onSubCollapse, onSubTabNext,
        acUrls, refLemma, refPOS, refMorph, refGloss,
        save, onDictAdded, onTabNext, onTabPrev, saveReview,
      };
    },
    template: `
      <div :class="rowClass" :id="'token_' + token.id + '_row'" :data-token-order="token.order_id">

        <!-- Col 1: ID spans 2 rows -->
        <div class="at-cell at-cell--id">
          <input type="checkbox" class="at-select" :checked="selected" title="Select (shift-click for a range)"
                 :aria-label="'Select token ' + token.order_id"
                 @click="$emit('toggle-select', $event.shiftKey, $event.target.checked)" tabindex="-1" />
          <a :href="urls.corpus_base_url ? urls.corpus_base_url + '?page=' + Math.ceil(token.order_id / urls.corpus_per_page) + '#tok' + token.order_id : '#tok' + token.order_id" :id="'tok' + token.order_id" class="at-order-id" tabindex="-1">{{ token.token_reference ?? token.order_id }}</a>
          <button :class="['at-review-toggle', state.needs_review && 'at-review-toggle--active']"
                  :title="state.needs_review ? (state.review_comment || 'Flagged for review') : 'Mark for review'"
                  @click="state.showReviewPanel = !state.showReviewPanel" tabindex="-1">⚑</button>
        </div>

        <!-- Col 2: Form spans 2 rows -->
        <div class="at-cell at-cell--form">{{ token.form }}<span v-if="token.no_space_after" class="at-nsa" title="No space after this token">⁀</span></div>

        <!-- Col 3 row 1: Context -->
        <div class="at-cell at-cell--ctx">
          <span v-if="token.left_context" class="ctx-side">{{ token.left_context }}&nbsp;</span>
          <span class="ctx-hi">{{ token.form }}</span>
          <span v-if="token.right_context" class="ctx-side">&nbsp;{{ token.right_context }}</span>
        </div>

        <!-- Col 4 row 1: Similar -->
        <div class="at-cell at-cell--sim">
          <a v-if="hasSimilar && state.similar > 0 && state.similarLink"
             :href="state.similarLink" :class="simClass" tabindex="-1">{{ state.similar }}</a>
          <span v-else-if="hasSimilar" :class="simClass">{{ state.similar }}</span>
        </div>

        <!-- Col 3 row 2: Annotation fields -->
        <div :class="['at-cell', 'at-cell--anno', state.split && 'at-cell--anno-split']">
          <!-- Sub-tokens: the form is split in several tokens, each with its own lemma / POS / morph -->
          <SubTokenEditor v-if="state.split"
            ref="refSub"
            :lemma="state.lemma" :POS="state.POS" :morph="state.morph"
            :saved="saved" :seps="subSeps" :columns="subColumns" :min-rows="state.splitMin"
            :urls="urls" :invalid-fields="state.invalidFields" :flagged-fields="state.flaggedFields"
            @update:values="onSubValues" @collapse="onSubCollapse"
            @dict-added="onDictAdded" @save="save"
            @tab-row-next="onSubTabNext" @tab-row-prev="$emit('tab-row-prev')"
          />
          <template v-else>
            <button v-if="canSplit" class="sub-split-btn" type="button" tabindex="-1"
                    title="Split this token into sub-tokens (e.g. de+le)" @click="startSplit">
              <span aria-hidden="true">+</span> sub-token
            </button>
            <AnnotationField v-if="hasLemma"
            ref="refLemma" label="Lemma" field-key="lemma"
            v-model="state.lemma" :saved-value="saved.lemma"
            :autocomplete-urls="acUrls.lemma" field-type="text"
            :invalid="!!state.invalidFields['lemma']"
            :custom-dict-url="urls.custom_dict"
            :flagged="!!state.flaggedFields['lemma']"
            @dict-added="onDictAdded('lemma')"
            @tab-next="onTabNext" @tab-prev="onTabPrev" @save="save"
          />
            <AnnotationField v-if="hasPOS"
            ref="refPOS" label="POS" field-key="POS"
            v-model="state.POS" :saved-value="saved.POS"
            :autocomplete-urls="acUrls.POS" field-type="text"
            :invalid="!!state.invalidFields['pos']"
            :custom-dict-url="urls.custom_dict"
            :flagged="!!state.flaggedFields['pos']"
            @dict-added="onDictAdded('POS')"
            @tab-next="onTabNext" @tab-prev="onTabPrev" @save="save"
          />
            <AnnotationField v-if="hasMorph"
            ref="refMorph" label="Morph" field-key="morph"
            v-model="state.morph" :saved-value="saved.morph"
            :autocomplete-urls="acUrls.morph" field-type="morph" :pos="state.POS"
            :invalid="!!state.invalidFields['morph']"
            :custom-dict-url="urls.custom_dict"
            :flagged="!!state.flaggedFields['morph']"
            @dict-added="onDictAdded('morph')"
            @tab-next="onTabNext" @tab-prev="onTabPrev" @save="save"
          />
            <AnnotationField v-if="hasGloss"
            ref="refGloss" label="Gloss" field-key="gloss"
            v-model="state.gloss" :saved-value="saved.gloss"
            :autocomplete-urls="acUrls.gloss" field-type="text"
            @tab-next="onTabNext" @tab-prev="onTabPrev" @save="save"
          />
          </template>
          <!-- Columns without a separator, and gloss, belong to the whole token: they stay below the sub-tokens -->
          <div v-if="state.split && wholeKeys.length" class="sub-whole">
            <AnnotationField v-if="wholeKeys.includes('lemma')"
              ref="refLemma" label="Lemma" field-key="lemma"
              v-model="state.lemma" :saved-value="saved.lemma"
              :autocomplete-urls="acUrls.lemma" field-type="text"
              :invalid="!!state.invalidFields['lemma']" :custom-dict-url="urls.custom_dict"
              :flagged="!!state.flaggedFields['lemma']"
              @dict-added="onDictAdded('lemma')"
              @tab-next="onTabNext" @tab-prev="onTabPrev" @save="save"
            />
            <AnnotationField v-if="wholeKeys.includes('POS')"
              ref="refPOS" label="POS" field-key="POS"
              v-model="state.POS" :saved-value="saved.POS"
              :autocomplete-urls="acUrls.POS" field-type="text"
              :invalid="!!state.invalidFields['pos']" :custom-dict-url="urls.custom_dict"
              :flagged="!!state.flaggedFields['pos']"
              @dict-added="onDictAdded('POS')"
              @tab-next="onTabNext" @tab-prev="onTabPrev" @save="save"
            />
            <AnnotationField v-if="wholeKeys.includes('morph')"
              ref="refMorph" label="Morph" field-key="morph"
              v-model="state.morph" :saved-value="saved.morph"
              :autocomplete-urls="acUrls.morph" field-type="morph" :pos="state.POS"
              :invalid="!!state.invalidFields['morph']" :custom-dict-url="urls.custom_dict"
              :flagged="!!state.flaggedFields['morph']"
              @dict-added="onDictAdded('morph')"
              @tab-next="onTabNext" @tab-prev="onTabPrev" @save="save"
            />
            <AnnotationField v-if="wholeKeys.includes('gloss')"
              ref="refGloss" label="Gloss" field-key="gloss"
              v-model="state.gloss" :saved-value="saved.gloss"
              :autocomplete-urls="acUrls.gloss" field-type="text"
              @tab-next="onTabNext" @tab-prev="onTabPrev" @save="save"
            />
          </div>
        </div>

        <!-- Col 4 row 2: Save -->
        <div class="at-cell at-cell--act">
          <button class="save-btn" @click="save" :disabled="state.saving" tabindex="-1">
            {{ state.saving ? '…' : 'Save' }}
          </button>

          <span v-if="state.saveStatus === 'ok'" class="save-status save-ok" title="Saved">✓</span>
          <span v-if="state.saveStatus === 'unchanged'" class="save-status save-unchanged" title="Nothing changed">=</span>
          <span v-if="state.saveStatus === 'info'" class="save-status save-info">{{ state.saveMessage }}</span>
          <span v-if="state.saveStatus === 'error'"
                class="save-status save-err" :title="state.saveMessage">✗</span>
        </div>

        <!-- Row 3: Similar hint — only shown after a save when the backend reports remaining similar tokens -->
        <a v-if="state.similarRecordLink"
           :id="'token_' + token.id + '_similar_hint'"
           :href="state.similarRecordLink" class="at-cell at-sim-hint" tabindex="-1">
          <svg width="14" height="14" viewBox="0 0 16 16" fill="none" style="flex-shrink:0">
            <circle cx="8" cy="8" r="7" stroke="currentColor" stroke-width="1.5"/>
            <path d="M8 7v5M8 5h.01" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
          </svg>
          <span>{{ state.similarRecordCount }} similar token{{ state.similarRecordCount > 1 ? 's' : '' }} share this form — click to apply the same correction</span>
        </a>

        <a v-if="state.similarLemma"
           :id="'token_' + token.id + '_lemma_hint'"
           :href="state.similarLemma.link" class="at-cell at-sim-hint at-sim-hint--lemma" tabindex="-1">
          <span>{{ state.similarLemma.count }} other token{{ state.similarLemma.count > 1 ? 's have' : ' has' }} the lemma “{{ state.similarLemma.lemma }}” — click to change only the lemma</span>
        </a>

        <!-- Review panel — full-width row, shown when user opens the review flag form -->
        <div v-if="state.showReviewPanel" class="at-cell at-review-panel">
          <textarea v-model="state.review_comment" placeholder="Optional comment…" rows="2"></textarea>
          <div class="at-review-actions">
            <button class="at-review-flag-btn" @click="saveReview(true)" :disabled="state.reviewSaving">{{ state.reviewSaving ? '…' : 'Flag for review' }}</button>
            <button v-if="state.needs_review" class="at-review-remove-btn" @click="saveReview(false)" :disabled="state.reviewSaving">Remove flag</button>
            <button class="at-review-cancel-btn" @click="state.showReviewPanel = false">Cancel</button>
          </div>
        </div>

        <!-- Col 5: ⋯ menu spans 2 rows -->
        <div class="at-cell at-cell--dd">
          <div class="at-dropdown">
            <button class="at-dd-toggle" type="button" title="More options" tabindex="-1">⋯</button>
            <ul class="at-dd-menu">
              <li><a :href="urls.edit   + token.id" tabindex="-1">Edit form</a></li>
              <li><a :href="urls.remove + token.id" tabindex="-1">Delete row</a></li>
              <li><a :href="urls.insert + token.id" tabindex="-1">Add token after</a></li>
              <li><a :href="urls.bookmark + '?token_id=' + token.id + '&page=' + page" tabindex="-1">Bookmark</a></li>
              <li><a href="#" tabindex="-1" @click.prevent="state.showReviewPanel = !state.showReviewPanel">{{ state.needs_review ? 'Edit review flag' : 'Mark for review' }}</a></li>
              <li v-if="state.needs_review"><a href="#" tabindex="-1" @click.prevent="saveReview(false)">Remove review flag</a></li>
            </ul>
          </div>
        </div>

      </div>
    `,
  };

  // ── Pagination component ─────────────────────────────────────────────────────

  function iterPages(page, pages) {
    const result = [];
    let last = 0;
    for (let p = 1; p <= pages; p++) {
      if (p <= 2 || p > pages - 2 || Math.abs(p - page) <= 2) {
        if (last && last + 1 !== p) result.push(null);
        result.push(p);
        last = p;
      }
    }
    return result;
  }

  const Pagination = {
    props: { page: Number, pages: Number, total: Number, loading: Boolean },
    emits: ['goto'],
    setup(props, { emit }) {
      const goInput = ref('');
      const pageList = computed(() => iterPages(props.page, props.pages));
      function go(n) {
        const p = parseInt(n);
        if (p >= 1 && p <= props.pages) emit('goto', p);
      }
      function submitGo() { go(goInput.value); goInput.value = ''; }
      return { pageList, goInput, go, submitGo };
    },
    template: `
      <div class="at-pagination">
        <nav aria-label="Page navigation">
          <ul class="pagination pagination-sm mb-0">
            <li class="page-item" :class="{ disabled: page <= 1 || loading }">
              <a class="page-link" href="#" @click.prevent="go(page - 1)">‹</a>
            </li>
            <template v-for="p in pageList" :key="p ?? 'ellipsis-' + Math.random()">
              <li v-if="p === null" class="page-item disabled"><span class="page-link">…</span></li>
              <li v-else class="page-item page-nb" :class="{ active: p === page }">
                <a class="page-link" href="#" @click.prevent="go(p)">{{ p }}</a>
              </li>
            </template>
            <li class="page-item page-next" :class="{ disabled: page >= pages || loading }">
              <a class="page-link" href="#" @click.prevent="go(page + 1)">›</a>
            </li>
          </ul>
        </nav>
        <form class="at-pagination-goto" @submit.prevent="submitGo">
          <button class="btn btn-primary btn-sm" type="submit" :disabled="loading">Go to</button>
          <input type="number" v-model="goInput" min="1" :max="pages" placeholder="Page" class="form-control form-control-sm" style="width:70px" />
        </form>
        <span class="at-pagination-total">{{ total }} token{{ total !== 1 ? 's' : '' }}</span>
      </div>
    `,
  };

  // ── Root app ─────────────────────────────────────────────────────────────────

  const config = JSON.parse(document.getElementById('pyrrha-config').textContent);

  createApp({
    components: { TokenRow, Pagination, BulkBar },
    setup() {
      const visibleColumns = config.visible_columns;
      const colLabels = { lemma: 'Lemma', POS: 'POS', morph: 'Morph', gloss: 'Gloss' };
      const annoHeader = ['lemma', 'POS', 'morph', 'gloss']
        .filter(k => visibleColumns.includes(k))
        .map(k => colLabels[k])
        .join(' · ');

      const tokens          = ref([]);
      const page            = ref(1);
      const pages           = ref(1);
      const total           = ref(0);
      const loading         = ref(true);
      const loadError       = ref(null);
      const bookmarkTokenId = ref(null);

      // ── Selection (current page only) ──
      const selected = ref(new Set());
      let lastToggled = null;
      function toggleSelect(idx, shift, checked) {
        const next = new Set(selected.value);
        const from = shift && lastToggled !== null ? lastToggled : idx;
        tokens.value.slice(Math.min(from, idx), Math.max(from, idx) + 1)
          .forEach(t => checked ? next.add(t.id) : next.delete(t.id));
        lastToggled = idx;
        selected.value = next;
      }
      const allSelected = computed(() =>
        tokens.value.length > 0 && tokens.value.every(t => selected.value.has(t.id)));
      function toggleAll() {
        selected.value = allSelected.value ? new Set() : new Set(tokens.value.map(t => t.id));
      }
      function clearSelection() { selected.value = new Set(); lastToggled = null; }

      // Only the updated rows are rebuilt (new key), so other rows keep what was typed in them
      function onBulkApplied(updated) {
        const byId = new Map(updated.map(t => [t.id, t]));
        tokens.value = tokens.value.map(t =>
          byId.has(t.id) ? { ...byId.get(t.id), revision: (t.revision || 0) + 1 } : t);
      }

      async function fetchPage(num) {
        clearSelection();
        loading.value = true;
        loadError.value = null;
        const url = new URL(config.urls.data, window.location.href);
        for (const [k, v] of new URLSearchParams(window.location.search)) {
          if (k !== 'page') url.searchParams.set(k, v);
        }
        url.searchParams.set('page', String(num));
        try {
          const resp = await fetch(url.toString());
          if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
          const data = await resp.json();
          tokens.value          = data.tokens;
          page.value            = data.page;
          pages.value           = data.pages;
          total.value           = data.total;
          bookmarkTokenId.value = data.bookmark_token_id ?? null;
          const newUrl = new URL(window.location.href);
          newUrl.searchParams.set('page', String(data.page));
          history.pushState({ page: data.page }, '', newUrl.toString());
          loading.value = false;
          await nextTick();
          const hash = window.location.hash;
          if (hash) {
            const target = document.getElementById(hash.slice(1));
            if (target) target.scrollIntoView({ block: 'center' });
          }
        } catch (e) {
          loadError.value = e.message || 'Failed to load tokens';
        } finally {
          loading.value = false;
        }
      }

      onMounted(() => {
        const p = parseInt(new URLSearchParams(window.location.search).get('page') || '1');
        fetchPage(p);
        window.addEventListener('popstate', e => { if (e.state?.page != null) fetchPage(e.state.page); });
      });

      const rowRefs = ref([]);

      function onTabRowNext(idx) {
        const next = rowRefs.value[idx + 1];
        if (next) next.focusFirst();
      }
      function onTabRowPrev(idx) {
        const prev = rowRefs.value[idx - 1];
        if (prev) prev.focusLast();
      }

      return {
        tokens, page, pages, total, loading, loadError, bookmarkTokenId,
        visibleColumns, urls: config.urls, annoHeader,
        fetchPage, rowRefs, onTabRowNext, onTabRowPrev,
        selected, toggleSelect, allSelected, toggleAll, clearSelection, onBulkApplied,
      };
    },
    template: `
      <div>
        <Pagination v-if="pages > 1 || total > 0" :page="page" :pages="pages" :total="total" :loading="loading" @goto="fetchPage" />
        <BulkBar v-show="selected.size" :selected="[...selected]" :visible-columns="visibleColumns" :urls="urls"
          @applied="onBulkApplied" @clear="clearSelection" />
        <div class="at-table-wrap mt-2">
          <div v-if="loading" class="at-loading">Loading…</div>
          <div v-else-if="loadError" class="at-load-error">{{ loadError }}</div>
          <template v-else>
            <div class="at-head">
              <div class="at-th at-th--id"><input type="checkbox" class="at-select-all" :checked="allSelected"
                @change="toggleAll" title="Select every token of this page" aria-label="Select every token of this page" /></div>
              <div class="at-th at-th--form">Form</div>
              <div class="at-th at-th--ctx">Context</div>
              <div class="at-th at-th--sim">Similar <br/>tokens</div>
              <div class="at-th at-th--anno">{{ annoHeader }}</div>
              <div class="at-th at-th--act">Save</div>
              <div class="at-th at-th--dd"></div>
            </div>
            <TokenRow
              v-for="(token, idx) in tokens"
              :key="token.id + ':' + (token.revision || 0)"
              :ref="el => rowRefs[idx] = el"
              :token="token"
              :visible-columns="visibleColumns"
              :urls="urls"
              :page="page"
              :is-bookmarked="token.id === bookmarkTokenId"
              :selected="selected.has(token.id)"
              @toggle-select="(shift, checked) => toggleSelect(idx, shift, checked)"
              @tab-row-next="onTabRowNext(idx)"
              @tab-row-prev="onTabRowPrev(idx)"
            />
          </template>
        </div>
        <Pagination v-if="pages > 1 || total > 0" :page="page" :pages="pages" :total="total" :loading="loading" @goto="fetchPage" class="mt-2" />
      </div>
    `,
  }).mount('#annotation-table');

}());
