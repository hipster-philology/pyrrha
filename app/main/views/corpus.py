from flask import request, flash, redirect, url_for, abort, current_app, jsonify
from flask_babel import gettext as _
from flask_login import current_user, login_required
import sqlalchemy.exc
from werkzeug.exceptions import NotFound
from sqlalchemy import func, distinct, text
from typing import List


from app import db, csrf

from app.models import CorpusUser, ControlLists, ControlListsUser, WordToken, ChangeRecord, Bookmark, Favorite, User, \
    CorpusCustomDictionary

from .utils import render_template_with_nav_info
from app.utils import PyrrhaError, ValidationError
from app.utils.forms import create_input_format_convertion, read_input_tokens
from app.utils.flashes import flash_duplicated_lemmas
from .. import main
from ...utils.forms import strip_or_none
from ...models import Corpus, Column
from ...utils.response import format_api_like_reply
from ...errors import MissingTokenColumnValue, NoTokensInput
from .utils import requires_corpus_admin_access, requires_corpus_access, revoke_unused_access
from ..forms import Delete
from app.utils import PreferencesUpdateError, PersonalDictionaryError
from app import logger
import logging
AUTOCOMPLETE_LIMIT = 20


def _get_available():
    """Prepare dictionary of available control lists.

    :returns: available control lists
    :rtype: dict
    """
    lists = {"public": [], "submitted": [], "private": []}
    for cl in ControlLists.get_available(current_user):
        lists[cl.str_public].append(cl)
    return lists

@main.route('/corpus/new', methods=["POST", "GET"])
@login_required
def corpus_new():
    """ Register a new corpus
    """

    lemmatizers = current_app.config.get("LEMMATIZERS", [])

    def normal_view():
        return render_template_with_nav_info(
            'main/corpus_new.html',
            lemmatizers=lemmatizers,
            public_control_lists=_get_available(),
            tsv=request.form.get("tsv", ""),
            chunk_size=current_app.config.get("CORPUS_UPLOAD_CHUNK_SIZE", 2000),
        )

    def error():
        return normal_view(), 400

    if request.method == "POST":
        if not current_user.is_authenticated:
            abort(403)
        elif not len(strip_or_none(request.form.get("name", ""))):
            flash(_("You forgot to give a name to your corpus"), category="error")
            return error()
        else:
            form_kwargs = {
                "name": request.form.get("name"),
                "context_left": request.form.get("context_left", None),
                "context_right": request.form.get("context_right", None),
                "delimiter_token": strip_or_none(request.form.get("sep_token", "")) or None,
                "columns": [
                    Column(heading="Lemma"),
                    Column(heading="POS"),
                    Column(heading="Morph"),
                    Column(heading="Gloss"),
                    Column(heading="Similar"),
                ]
            }
            for column in form_kwargs["columns"]:
                column.hidden = bool(
                    request.form.get(f"{column.heading.lower()}Column", "")
                )
            if (
                "lemmaColumn" in request.form
                and "posColumn" in request.form
                and "morphColumn" in request.form
            ):
                flash(
                    _("You can't disable Lemma and POS and Morph. Keep at least one of them."),
                    category="error"
                )
                return error()

            if request.form.get("control_list") == "reuse":
                tokens = read_input_tokens(request.form.get("tsv"))
                try:
                    control_list = ControlLists.get_or_404(request.form.get("control_list_select"))
                    if not control_list.can_be_used_by(current_user):
                        abort(403)
                except Exception as e:
                    flash(_("This control list does not exist"), category="error")
                    logger.error(e)
                    return error()
                form_kwargs.update({"word_tokens_dict": tokens,
                                    "control_list": control_list})
                cl_owner = False
            else:
                try:
                    tokens, allowed_lemma, allowed_morph, allowed_POS = create_input_format_convertion(
                        request.form.get("tsv"),
                        request.form.get("allowed_lemma", None),
                        request.form.get("allowed_morph", None),
                        request.form.get("allowed_POS", None)
                    )
                except PyrrhaError as exception:
                    flash(str(exception), category="error")
                    return error()
                cl_owner = True
                form_kwargs.update({"word_tokens_dict": tokens, "allowed_lemma": allowed_lemma,
                                    "allowed_POS": allowed_POS, "allowed_morph": allowed_morph})

            list_filter = []
            list_filter.append(request.form.get("punct"))
            list_filter.append(request.form.get("numeral"))
            list_filter.append(request.form.get("ignore"))
            list_filter.append(request.form.get("metadata"))
            list_filter = [flt for flt in list_filter if flt]

            try:
                corpus: Corpus = Corpus.create(**form_kwargs)
                db.session.add(CorpusUser(corpus=corpus, user=current_user, is_owner=True))
                # Add a link to the control list
                ControlLists.link(corpus.control_lists_id, current_user.id, is_owner=cl_owner)
                db.session.commit()
                current_controlList = ControlLists.query.filter_by(**{"id":corpus.control_lists_id}).first_or_404()
                # The filters belong to the list: only its owners may change them
                if cl_owner or current_controlList.is_owned_by(current_user):
                    current_controlList.filter_punct = 'punct' in list_filter
                    current_controlList.filter_metadata = 'metadata' in list_filter
                    current_controlList.filter_numeral = 'numeral' in list_filter
                    current_controlList.filter_ignore = 'ignore' in list_filter
                    db.session.commit()
                flash(_("New corpus registered"), category="success")
                flash_duplicated_lemmas(form_kwargs.get("allowed_lemma"))
            except (sqlalchemy.exc.StatementError, sqlalchemy.exc.IntegrityError) as e:
                db.session.rollback()
                flash(_("The corpus cannot be registered. Check your data"), category="error")
                logger.error(e)
                if db.session.get_bind().dialect.name == "postgresql":
                    unique_constraint = 'duplicate key value violates unique constraint "corpus_name_key"'
                else:
                    unique_constraint = "unique constraint failed: corpus.name"
                if unique_constraint in str(e.orig).lower():
                    flash(_("You have already a corpus going by the name %(name)s", name=request.form.get("name")),
                          category="error")
                return error()
            except MissingTokenColumnValue as exc:
                db.session.rollback()
                flash(_("At least one line of your corpus is missing a token/form. Check line %(line)s ", line=exc.line),
                      category="error")
                logger.error(exc)
                return error()
            except NoTokensInput:
                db.session.rollback()
                flash(_("You did not input any text."), category="error")
                return error()
            except (ValidationError, PyrrhaError) as exception:
                db.session.rollback()
                flash(str(exception), category="error")
                return error()
            except Exception as e:
                db.session.rollback()
                flash(_("The corpus cannot be registered. Check your data"), category="error")
                logger.error(e)
                return error()
            return redirect(url_for(".corpus_get", corpus_id=corpus.id))

    return normal_view()


@main.route('/corpus/new/init', methods=["POST"])
@login_required
def corpus_new_init():
    """Create corpus shell + control list; return corpus_id for chunked token upload."""
    data = request.get_json(silent=True) or {}

    name = strip_or_none(data.get("name", ""))
    if not name:
        return jsonify({"error": "You forgot to give a name to your corpus"}), 400

    context_left = data.get("context_left") or None
    context_right = data.get("context_right") or None
    delimiter_token = strip_or_none(data.get("delimiter_token", "")) or None

    columns = [Column(heading="Lemma"), Column(heading="POS"), Column(heading="Morph"),
               Column(heading="Gloss"), Column(heading="Similar")]
    for col in columns:
        col.hidden = bool(data.get(f"{col.heading.lower()}Column"))

    if (data.get("lemmaColumn") and data.get("posColumn") and data.get("morphColumn")):
        return jsonify({"error": "You can't disable Lemma and POS and Morph. Keep at least one."}), 400

    # Clean up any previous pending corpora for this user before creating a new one
    try:
        old_pending = (
            db.session.query(Corpus)
            .join(CorpusUser, CorpusUser.corpus_id == Corpus.id)
            .filter(CorpusUser.user_id == current_user.id, Corpus.status == 'pending')
            .all()
        )
        for old in old_pending:
            db.session.delete(old)
        if old_pending:
            db.session.commit()
    except Exception as e:
        db.session.rollback()
        logger.error(e)
        return jsonify({"error": "Could not clean up your previous unfinished corpus. Please contact an admin."}), 400

    form_kwargs = dict(
        name=name, context_left=context_left, context_right=context_right,
        delimiter_token=delimiter_token, columns=columns,
    )

    control_list_mode = data.get("control_list", "create")
    cl_owner = True
    try:
        if control_list_mode == "reuse":
            control_list = ControlLists.get_or_404(data.get("control_list_select"))
            if not control_list.can_be_used_by(current_user):
                raise NotFound()
            cl_owner = False
        else:
            tokens_placeholder, allowed_lemma, allowed_morph, allowed_POS = \
                create_input_format_convertion(
                    None,
                    data.get("allowed_lemma") or None,
                    data.get("allowed_morph") or None,
                    data.get("allowed_POS") or None,
                )
            form_kwargs.update(allowed_lemma=allowed_lemma, allowed_POS=allowed_POS,
                               allowed_morph=allowed_morph)
            control_list = None

        if control_list_mode == "reuse":
            form_kwargs["control_list"] = control_list

        corpus = Corpus.create_shell(**form_kwargs)
        db.session.add(CorpusUser(corpus=corpus, user=current_user, is_owner=True))
        ControlLists.link(corpus.control_lists_id, current_user.id, is_owner=cl_owner)
        db.session.commit()

        list_filter = [f for f in [
            data.get("punct"), data.get("numeral"),
            data.get("ignore"), data.get("metadata"),
        ] if f]
        current_cl = db.session.get(ControlLists, corpus.control_lists_id)
        # The filters belong to the list: only its owners may change them
        if cl_owner or current_cl.is_owned_by(current_user):
            current_cl.filter_punct = 'punct' in list_filter
            current_cl.filter_metadata = 'metadata' in list_filter
            current_cl.filter_numeral = 'numeral' in list_filter
            current_cl.filter_ignore = 'ignore' in list_filter
            db.session.commit()

    except NotFound:
        db.session.rollback()
        return jsonify({"error": "This control list does not exist"}), 400
    except sqlalchemy.exc.IntegrityError as e:
        db.session.rollback()
        logger.error(e)
        return jsonify({"error": "The corpus cannot be registered. Check your data."}), 400
    except PyrrhaError as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        db.session.rollback()
        logger.error(e)
        return jsonify({"error": "The corpus cannot be registered. Check your data."}), 400

    flash_duplicated_lemmas(form_kwargs.get("allowed_lemma"))
    return jsonify({"corpus_id": corpus.id})


@main.route('/corpus/<int:corpus_id>/tokens/upload', methods=["POST"])
@login_required
def corpus_tokens_upload(corpus_id):
    """Append a chunk of token dicts to a pending corpus."""
    corpus = Corpus.get_or_404(corpus_id)
    cu = CorpusUser.query.filter_by(corpus_id=corpus_id, user_id=current_user.id,
                                    is_owner=True).first()
    if not cu or corpus.status != 'pending':
        abort(403)

    data = request.get_json(silent=True) or {}
    tokens = data.get("tokens", [])
    if not tokens:
        return jsonify({"tokens_received": 0})

    offset = int(data.get("token_offset", 0))

    try:
        count = WordToken.add_batch(
            corpus_id=corpus_id,
            word_tokens_dict=tokens,
            context_left=corpus.context_left,
            context_right=corpus.context_right,
            order_id_offset=offset,
        )
        db.session.commit()
    except MissingTokenColumnValue as exc:
        db.session.rollback()
        return jsonify({"error": f"At least one line of your corpus is missing a token/form. Check line {exc.line}"}), 400
    except Exception as e:
        db.session.rollback()
        logger.error(e)
        return jsonify({"error": "Token upload failed. Check your data."}), 400

    return jsonify({"tokens_received": count})


@main.route('/corpus/<int:corpus_id>/tokens/finalize', methods=["POST"])
@login_required
def corpus_tokens_finalize(corpus_id):
    """Activate a pending corpus after all token chunks have been uploaded."""
    corpus = Corpus.get_or_404(corpus_id)
    cu = CorpusUser.query.filter_by(corpus_id=corpus_id, user_id=current_user.id,
                                    is_owner=True).first()
    if not cu or corpus.status != 'pending':
        abort(403)

    token_count = WordToken.query.filter_by(corpus=corpus_id).count()
    if token_count == 0:
        db.session.delete(corpus)
        db.session.commit()
        return jsonify({"error": "You did not input any text."}), 400

    corpus.status = 'active'
    db.session.commit()
    return jsonify({"redirect": url_for(".corpus_get", corpus_id=corpus_id)})


@main.route('/corpus/favorite/<int:corpus_id>')
@login_required
@requires_corpus_access("corpus_id")
def corpus_fav(corpus_id):
    """ Mark a corpus as favorite """
    corpus = Corpus.get_or_404(corpus_id)
    corpus.toggle_favorite(current_user.id)
    return redirect(url_for("main.index"))


@main.route('/corpus/<int:corpus_id>/info')
@login_required
@requires_corpus_access("corpus_id")
def corpus_info(corpus_id):
    """ Main page about the corpus

    :param corpus_id: ID of the corpus
    """
    corpus = Corpus.get_or_404(corpus_id)

    limit_corr = request.args.get("limit", 10)
    if isinstance(limit_corr, str):
        if limit_corr.isnumeric():
            limit_corr = min(int(limit_corr), 100)
            limit_corr = max(10, limit_corr)
        else:
            limit_corr = 10

    if "lemma" in corpus.displayed_columns_by_name:
        lemma_cor = db.session.query(
                func.count(ChangeRecord.lemma_new).label("record_count"),
                ChangeRecord.lemma_new,
                ChangeRecord.lemma
            ).group_by(
                ChangeRecord.lemma_new, ChangeRecord.lemma
            ).filter(
                ChangeRecord.corpus == corpus.id,
                ChangeRecord.lemma_new != ChangeRecord.lemma
            ).order_by(
                text("record_count DESC")
            ).limit(limit_corr).all()
    else:
        lemma_cor = None
    if "morph" in corpus.displayed_columns_by_name:
        morph_cor = db.session.query(
                func.count(ChangeRecord.morph_new).label("record_count"),
                ChangeRecord.morph_new,
                ChangeRecord.morph
            ).group_by(
                ChangeRecord.morph_new, ChangeRecord.morph
            ).filter(
                ChangeRecord.corpus == corpus.id,
                ChangeRecord.morph_new != ChangeRecord.morph
            ).order_by(
                text("record_count DESC")
            ).limit(limit_corr).all()
    else:
        morph_cor = None
    if "POS" in corpus.displayed_columns_by_name:
        pos_cor = db.session.query(
                func.count(ChangeRecord.POS_new).label("record_count"),
                ChangeRecord.POS_new,
                ChangeRecord.POS
            ).group_by(
                ChangeRecord.POS, ChangeRecord.POS_new
            ).filter(
                ChangeRecord.corpus == corpus.id,
                ChangeRecord.POS_new != ChangeRecord.POS
            ).order_by(
                text("record_count DESC")
            ).limit(limit_corr).all()
    else:
        pos_cor = None
    return render_template_with_nav_info('main/corpus_info.html', corpus=corpus, stats=corpus.statistics,
                                         lemma_cor=lemma_cor, pos_cor=pos_cor, morph_cor=morph_cor)


# Backward-compat route — Playwright tests check url_for('main.corpus_get') in page.url
# Renders directly (no redirect) so the browser URL stays at /corpus/get/<id>
@main.route('/corpus/get/<int:corpus_id>', endpoint='corpus_get')
@login_required
@requires_corpus_access("corpus_id")
def _corpus_info_compat(corpus_id):
    return corpus_info(corpus_id)


@main.route("/corpus/<int:corpus_id>/bookmark")
@login_required
@requires_corpus_access("corpus_id")
def corpus_bookmark(corpus_id):
    token = request.args.get("token_id", None)
    page = request.args.get("page", None)
    if token and page:
        bm = Bookmark.mark(corpus_id, current_user.id, token, page)
        link = "{uri}#token_{token}_row".format(
            uri=url_for("main.tokens_correct", corpus_id=corpus_id, page=bm.page),
            token=bm.token_id
        )
    else:
        bm = Corpus.get_or_404(corpus_id).get_bookmark(current_user)
        if bm:
            link = "{uri}#token_{token}_row".format(
                uri=url_for("main.tokens_correct", corpus_id=corpus_id, page=bm.page),
                token=bm.token_id
            )
        else:
            flash(_("No bookmark found for this corpus on your account"), category="warning")
            link = url_for("main.tokens_correct", corpus_id=corpus_id)
    return redirect(link)


@main.route('/corpus/<int:corpus_id>/delete', methods=["GET", "POST"])
@requires_corpus_admin_access("corpus_id")
def corpus_delete(corpus_id: int):
    corpus = Corpus.get_or_404(corpus_id)

    form = Delete(prefix="delete")
    if request.method == "POST" and form.validate():
        if form.name.data == corpus.name.strip():
            # Enjoy cascade deletion
            db.session.delete(corpus)
            db.session.commit()
            flash(_("The corpus has been removed"), category="success")
            return redirect(url_for(".index"))
        else:
            flash(_("The corpus name you entered is not the one expected."), category="error")
    return render_template_with_nav_info(
        template="main/corpus_delete.html", corpus=corpus, form=form
    )


def switch_control_lists_access(
    corpus: Corpus,
    users: List[User],
    old_control_lists_id: int,
):
    """Switch user access from one control list to another.

    :param list users: list of users to switch
    :param int old_control_lists_id: ID of old control list
    """
    old_control_list = ControlLists.get_or_404(old_control_lists_id)
    may_revoke = current_user.is_admin() or old_control_list.is_owned_by(current_user)
    for user in users:
        if may_revoke:
            revoke_unused_access(old_control_lists_id, user.id, corpus.id)
        # add access to new control list
        ControlLists.link(corpus.control_lists_id, user.id)
    db.session.commit()


@main.route('/corpus/<int:corpus_id>/switch_cl', methods=["GET", "POST"])
@login_required
@requires_corpus_admin_access("corpus_id")
def control_list_switch(corpus_id: int):
    """Switch control list."""
    corpus = Corpus.get_or_404(corpus_id)
    current_control_lists = ControlLists.get_or_404(corpus.control_lists_id)
    if request.method == "POST" and request.form.get("control_list_select"):
        try:
            control_list = ControlLists.get_or_404(
                request.form.get("control_list_select")
            )
            if not control_list.can_be_used_by(current_user):
                abort(403)
            users = [
                current_user,
                *[
                    User.query.filter(User.id == corpus_user.user_id).one()
                    for corpus_user in CorpusUser.query.filter(CorpusUser.corpus_id == corpus_id)
                ]
            ]
            corpus.control_lists_id = control_list.id
            switch_control_lists_access(corpus, users, current_control_lists.id)
            flash(
                _("The control list has been switched to %(name)s", name=control_list.name),
                category="success"
            )
            current_control_lists = control_list
        except Exception:
            db.session.rollback()
            flash(
                _("An unknown error occurred, the control list has not been switched"),
                category="error"
            )
    return render_template_with_nav_info(
        template="main/control_list_switch.html",
        corpus=corpus,
        public_control_lists=_get_available(),
        current_control_lists=current_control_lists
    )



@main.route('/corpus/<int:corpus_id>/fixtures')
def corpus_generate_fixtures(corpus_id):
    corpus = Corpus.get_or_404(corpus_id)
    if not corpus.has_access(current_user):
        abort(403)
    tokens = corpus.get_tokens().all()
    allowed_lemma = corpus.get_allowed_values(allowed_type="lemma")
    allowed_POS = corpus.get_allowed_values(allowed_type="POS")
    return render_template_with_nav_info(
        template="main/corpus_generate_fixtures.html", tokens=tokens,
        allowed_lemma=allowed_lemma, allowed_pos=allowed_POS
    )


@main.route('/corpus/<int:corpus_id>/api/<allowed_type>', methods=["GET", "POST"])
@csrf.exempt
def search_value_api(corpus_id, allowed_type):
    """ Find allowed values

    :param corpus_id: Id of the Corpus
    :param allowed_type: Type of allowed value (lemma, morph, POS)
    """
    form = (request.get_json(silent=True) or {}).get("form") or request.args.get("form", "")
    if not form.strip():
        return jsonify([])
    corpus = Corpus.get_or_404(corpus_id)
    if not corpus.has_access(current_user):
        abort(403)
    return jsonify(
        [
            format_api_like_reply(result, allowed_type)
            for result in WordToken.get_like(
                filter_id=corpus_id,
                form=form,
                group_by=True,
                type_like=allowed_type,
                allowed_list=False
            ).limit(AUTOCOMPLETE_LIMIT)
            if result is not None
        ]
    )


@main.route('/corpus/<int:corpus_id>/api/custom-dictionary/<category>', methods=["GET", "POST"])
@csrf.exempt
def custom_dictionary_search_value_api(corpus_id, category):
    """ Find values in the corpus custom dictionary

    :param corpus_id: Id of the Corpus
    :param category: Type of value (lemma, morph, POS)
    """
    form = (request.get_json(silent=True) or {}).get("form") or request.args.get("form", "")
    if not form.strip():
        return jsonify([])
    corpus = Corpus.get_or_404(corpus_id)
    if not corpus.has_access(current_user):
        abort(403)
    return jsonify(
        [
            format_api_like_reply(result, category)
            for result in CorpusCustomDictionary.get_like(
                corpus_id=corpus_id,
                form=form,
                group_by=True,
                category=category
            ).limit(AUTOCOMPLETE_LIMIT)
            if result is not None
        ]
    )


@main.route('/corpus/<int:corpus_id>/api/gloss', methods=["GET", "POST"])
@csrf.exempt
@login_required
@requires_corpus_access("corpus_id")
def gloss_search_value_api(corpus_id):
    """ Autocomplete endpoint: distinct gloss values already in the corpus. """
    form = ((request.get_json(silent=True) or {}).get("form") or request.args.get("form", "")).strip()
    corpus = Corpus.get_or_404(corpus_id)
    if not corpus.has_access(current_user):
        abort(403)
    q = db.session.query(WordToken.gloss).filter(
        WordToken.corpus == corpus_id,
        WordToken.gloss.isnot(None),
        WordToken.gloss != '',
    )
    if form:
        q = q.filter(WordToken.gloss.ilike(f'%{form}%'))
    q = q.distinct().order_by(WordToken.gloss).limit(AUTOCOMPLETE_LIMIT)
    return jsonify([row[0] for row in q.all()])


@main.route("/corpus/<int:corpus_id>/preferences", methods=["GET", "POST"])
@login_required
@requires_corpus_access("corpus_id")
def corpus_preferences(corpus_id: int):
    """Show preferences view."""
    corpus = Corpus.get_or_404(corpus_id)
    corpus_user = CorpusUser.query.filter(
        CorpusUser.corpus_id == corpus_id,
        CorpusUser.user_id == current_user.id
    ).one_or_none()
    if corpus_user:
        is_owner = corpus_user.is_owner
    else:
        is_owner = current_user.id in (admin.id for admin in User.get_admins())
    if is_owner and request.method == "POST":
        context_left = corpus.context_left
        context_right = corpus.context_right
        new_context_left = int(request.form.get("context_left", context_left))
        new_context_right = int(request.form.get("context_right", context_right))
        try:
            corpus.update_delimiter_token(
                delimiter_token=request.form.get("sep_token", "").strip()
            )
            corpus.update_contexts(
                context_left=new_context_left,
                context_right=new_context_right,
            )
            corpus.update_columns(
                {
                    column.heading.lower(): bool(request.form.get(f"{column.heading.lower()}Column", ""))
                    for column in corpus.columns
                }
            )
        except PreferencesUpdateError as exception:
            flash(
                _("Failed to update preferences: %(error)s", error=exception),
                category="error"
            )
        else:
            flash(
                _("Updated preferences"),
                category="success"
            )
    # Ensure Gloss column exists for corpora created before it was introduced
    existing_headings = {col.heading for col in corpus.columns}
    if "Gloss" not in existing_headings:
        gloss_col = Column(heading="Gloss", hidden=True)
        gloss_col.corpus_id = corpus.id
        db.session.add(gloss_col)
        db.session.commit()

    return render_template_with_nav_info(
        "main/corpus_preferences.html",
        sep_token=corpus.delimiter_token or "",
        read_only=not is_owner,
        corpus_id=corpus_id,
        context_left=corpus.context_left,
        context_right=corpus.context_right,
        corpus=corpus
    )


@main.route("/corpus/<int:corpus_id>/custom-dict", methods=["GET", "POST", "PATCH"])
@csrf.exempt
@login_required
@requires_corpus_access("corpus_id")
def corpus_custom_dictionary(corpus_id: int):
    """Show preferences view."""
    corpus = Corpus.get_or_404(corpus_id)

    if request.method == "PATCH":
        category = request.form.get("category", None)
        value = request.form.get("value", None)
        try:
            if not category:
                raise PersonalDictionaryError("Category is missing")
            elif not value:
                raise PersonalDictionaryError("Value is missing")
            corpus.insert_custom_dictionary_value(category=category, string=value)
            return jsonify({
                "status": True,
                "message": _("New value saved.")
            })
        except PersonalDictionaryError:
            resp = jsonify({
                "message": _("Unable to add to custom dictionary"),
                "status": False
            })
            resp.status_code = 403
            return resp
    elif request.method == "POST":
        pos = request.form.get("POS", "")
        lemma = request.form.get("lemma", "")
        morph = request.form.get("morph", "")
        try:
            corpus.custom_dictionaries_update(
                "POS", pos
            )
            corpus.custom_dictionaries_update(
                "lemma", lemma
            )
            corpus.custom_dictionaries_update(
                "morph", morph
            )
        except PersonalDictionaryError as exception:
            flash(
                _("Failed to update dictionary: %(error)s", error=exception),
                category="error"
            )
        else:
            flash(
                _("Updated custom dictionary"),
                category="success"
            )
    return render_template_with_nav_info(
        "main/corpus_custom_dictionary.html",
        POS=corpus.get_custom_dictionary("POS", formatted=True),
        lemma=corpus.get_custom_dictionary("lemma", formatted=True),
        morph=corpus.get_custom_dictionary("morph", formatted=True),
        corpus=corpus
    )
