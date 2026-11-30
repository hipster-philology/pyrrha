"""Benchmark the heavy reading and search pages on one corpus, using the app's own query code (PostgreSQL).

    DEV_DATABASE_URL=postgresql+psycopg://... PYTHONPATH=. python scripts/benchmark_pages.py <label> <corpus_id>

Each scenario is warmed once then timed 3 times (median); the slowest SQL statement of every scenario is kept in
benchmark-<label>.json so it can be explained with EXPLAIN (ANALYZE, BUFFERS). Run it on a copy of production
data, ANALYZEd, with less memory than the table size if you want cold-cache behaviour.
"""
import json, statistics, sys, time
from sqlalchemy import event, text
from app import create_app, db
from app.models import Corpus, WordToken, ChangeRecord, AllowedLemma, ControlLists
from app.models.corpus import CorpusCustomDictionary

CORPUS_ID = int(sys.argv[2]) if len(sys.argv) > 2 else 342
LABEL = sys.argv[1] if len(sys.argv) > 1 else "run"
RUNS = 3

app = create_app("dev")
captured = []


def install_hooks():
    engine = db.engine
    @event.listens_for(engine, "connect")
    def _timeout(dbapi_con, rec):
        cur = dbapi_con.cursor(); cur.execute("SET statement_timeout = 120000"); cur.close()


    @event.listens_for(engine, "before_cursor_execute")
    def _before(conn, cur, statement, params, ctx, many):
        ctx._t = time.perf_counter()


    @event.listens_for(engine, "after_cursor_execute")
    def _after(conn, cur, statement, params, ctx, many):
        captured.append((time.perf_counter() - ctx._t, statement, params))




def main():
    corpus = db.session.get(Corpus, CORPUS_ID)
    cl = corpus.control_lists
    ntok = corpus.tokens_count
    common_form = db.session.execute(text(
        "select form from word_token where corpus=:c group by form order by count(*) desc offset 3 limit 1"), {"c": CORPUS_ID}).scalar()
    mid_token = db.session.query(WordToken).filter_by(corpus=CORPUS_ID, form=common_form).order_by(WordToken.order_id).first()
    deep_page = max(1, ntok // 100 - 2)
    print(f"[{LABEL}] corpus {CORPUS_ID} {corpus.name!r}: {ntok} tokens, control list {cl.id} "
          f"({corpus.get_allowed_values('lemma').count()} lemma), common form {common_form!r}, deep page {deep_page}")

    S = {}
    def scenario(group, name):
        def deco(f): S[(group, name)] = f; return f
        return deco

    # ---------------- READING ----------------
    @scenario("read", "tokens_correct page 1 (page+total+similar+changed)")
    def _():
        t = corpus.get_tokens().paginate(page=1, per_page=100)
        WordToken.get_similar_for_batch(corpus, t.items); corpus.changed(t.items)
    @scenario("read", "tokens_correct deep page (offset ~350k)")
    def _():
        t = corpus.get_tokens().paginate(page=deep_page, per_page=100)
        WordToken.get_similar_for_batch(corpus, t.items); corpus.changed(t.items)
    for kind in ("lemma", "POS", "morph"):
        @scenario("read", f"unallowed {kind} page 1")
        def _(kind=kind):
            corpus.get_unallowed(kind).paginate(page=1, per_page=100)
    @scenario("read", "corpus info / statistics()")
    def _(): corpus.statistics
    @scenario("read", "history page 1")
    def _(): corpus.get_history(page=1, limit=100)
    @scenario("read", "needs review list")
    def _(): corpus.get_needs_review().all()
    @scenario("read", "similar to token (partial) count")
    def _(): WordToken.get_nearly_similar_to(mid_token, "partial").count()
    @scenario("read", "similar to token (lemma_ex) hits")
    def _(): WordToken.get_nearly_similar_to(mid_token, "lemma_ex").all()
    big_cl = db.session.get(ControlLists, 2)
    @scenario("read", "big control list (146k lemma) page 1000")
    def _(): big_cl.get_allowed_values("lemma").paginate(page=1, per_page=1000)
    @scenario("search", "big control list kw search lemma 'ab*'")
    def _(): big_cl.get_allowed_values("lemma", kw="ab*").paginate(page=1, per_page=1000)
    @scenario("search", "big control list kw search lemma '*ier*'")
    def _(): big_cl.get_allowed_values("lemma", kw="*ier*").paginate(page=1, per_page=1000)
    @scenario("read", "control list lemma page (1000)")
    def _(): cl.get_allowed_values("lemma").paginate(page=1, per_page=1000)
    @scenario("read", "bookmark/changes: ChangeRecord by corpus (similar_remaining style)")
    def _(): db.session.query(ChangeRecord).filter(ChangeRecord.corpus == CORPUS_ID).order_by(ChangeRecord.id.desc()).limit(50).all()

    # ---------------- AUTOCOMPLETE (every keystroke on a heavy page) ----------------
    for kind, q in (("lemma", "ab"), ("lemma", "a"), ("POS", "VER"), ("morph", "NOMB")):
        @scenario("search", f"autocomplete corpus values {kind} {q!r}")
        def _(kind=kind, q=q):
            WordToken.get_like(CORPUS_ID, q, True, type_like=kind, allowed_list=False).limit(20).all()
    for kind, q in (("lemma", "ab"), ("POS", "VER"), ("morph", "nomb")):
        @scenario("search", f"autocomplete control list {kind} {q!r}")
        def _(kind=kind, q=q):
            WordToken.get_like(cl.id, q, True, type_like=kind, allowed_list=True).limit(20).all()
    @scenario("search", "autocomplete custom dictionary lemma")
    def _(): CorpusCustomDictionary.get_like(CORPUS_ID, "a", True, category="lemma").limit(20).all()

    # ---------------- SEARCH ----------------
    searches = [
        ("form exact", {"form": common_form}),
        ("form prefix de*", {"form": "de*"}),
        ("form suffix *ment", {"form": "*ment"}),
        ("lemma exact", {"lemma": "avoir"}),
        ("lemma prefix a*", {"lemma": "a*"}),
        ("lemma contains *ier*", {"lemma": "*ier*"}),
        ("POS exact", {"pos": "VERcjg"}),
        ("POS prefix VER*", {"pos": "VER*"}),
        ("morph contains *Numb=s*", {"morph": "*Numb=s*"}),
        ("form + lemma", {"form": common_form, "lemma": "*"}),
        ("lemma + POS + morph", {"lemma": "a*", "pos": "VER*", "morph": "*Numb=s*"}),
        ("empty search (all tokens)", {}),
        ("negation lemma !avoir", {"lemma": "!avoir"}),
    ]
    for name, d in searches:
        for order in ("order_id", "lemma"):
            @scenario("search", f"token_search {name} / order {order}")
            def _(d=d, order=order):
                tokens, _, _ = corpus.token_search(d, order_by_key=order)
                tokens.paginate(page=1, per_page=100)
    @scenario("search", "token_search case-sensitive lemma a*")
    def _():
        tokens, _, _ = corpus.token_search({"lemma": "a*"}, case_sensitive=True); tokens.paginate(page=1, per_page=100)

    results = []
    for (group, name), f in S.items():
        runs, stmts = [], []
        err = None
        try:
            with app.test_request_context():
                f()                       # warm
                for _ in range(RUNS):
                    captured.clear()
                    t0 = time.perf_counter(); f(); runs.append(time.perf_counter() - t0)
                    stmts = list(captured)
                    db.session.rollback()
        except Exception as e:            # statement timeout etc.
            err = type(e).__name__ + ": " + str(e).splitlines()[0][:80]
            db.session.rollback()
        worst = max(stmts, key=lambda x: x[0], default=None)
        results.append({"group": group, "name": name, "median_ms": round(statistics.median(runs) * 1000, 1) if runs else None,
                        "err": err, "n_stmts": len(stmts),
                        "worst_ms": round(worst[0] * 1000, 1) if worst else None,
                        "worst_sql": worst[1] if worst else None, "worst_params": worst[2] if worst else None})
        flag = f"ERR {err}" if err else f"{results[-1]['median_ms']:>9} ms  (worst stmt {results[-1]['worst_ms']} ms)"
        print(f"{group:6} {name:62} {flag}", flush=True)
    json.dump(results, open(f"benchmark-{LABEL}.json", "w"), default=str, indent=1)


with app.app_context():
    install_hooks()
    main()
