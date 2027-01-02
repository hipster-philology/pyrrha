from flask import request, flash, redirect, url_for, Blueprint, abort, jsonify, make_response, current_app
from flask_babel import gettext as _
from flask_login import current_user, login_required
from functools import wraps

import sqlalchemy.exc
from werkzeug.exceptions import BadRequest, NotFound, Forbidden


from app.main.views.utils import render_template_with_nav_info
from app.models import Corpus, ControlLists, ControlListsUser, AllowedLemma, AllowedMorph, WordToken, User, PublicationStatus, CorpusCustomDictionary
from app import db, email, csrf
from ..utils import PyrrhaError
from ..utils.forms import strip_or_none, read_input_morph, read_input_POS
from ..utils.response import format_api_like_reply
from .forms import SendMailToAdmin, Rename
from ..utils.flashes import flash_duplicated_lemmas

AUTOCOMPLETE_LIMIT = 20


# Create the current blueprint
control_lists_bp = Blueprint('control_lists_bp', __name__)


def cl_editable(control_list_param: str):
    """ Rewrites a function by checking that the use have the rights to edit the CL. Passes
    the control list as an object in kwargs

    :param control_list_param: Name of the control list param
    :return: Wrapped function
    """

    def wrapper(func):
        @wraps(func)
        def decorated_view(*args, **kwargs):
            control_list, is_owner = ControlLists.get_linked_or_404(
                control_list_id=kwargs[control_list_param],
                user=current_user
            )
            can_edit = is_owner or current_user.is_admin()
            if not can_edit:
                flash(_("You are not an owner of the list."), category="error")
                return redirect(url_for(".get", control_list_id=kwargs[control_list_param]))
            return func(*args, control_list=control_list, **kwargs)
        return decorated_view
    return wrapper


@control_lists_bp.route('/controls', methods=["GET"])
@login_required
def home():
    return "Not written", 404


@control_lists_bp.route('/controls/<int:control_list_id>', methods=["GET"])
@login_required
def get(control_list_id):
    control_list, is_owner = ControlLists.get_linked_or_404(control_list_id=control_list_id, user=current_user)
    return render_template_with_nav_info(
        "control_lists/control_list.html",
        control_list=control_list,
        is_owner=is_owner,
        can_edit=is_owner or current_user.is_admin(),
    )


@control_lists_bp.route('/controls/<int:control_list_id>/read/lemma', methods=["GET", "UPDATE", "DELETE"])
@login_required
def lemma_list(control_list_id):
    control_list, is_owner = ControlLists.get_linked_or_404(control_list_id=control_list_id, user=current_user)
    can_edit = is_owner or current_user.is_admin()
    if request.method == "DELETE" and can_edit:
        value = request.args.get("id")
        lemma = AllowedLemma.get_or_404(value)
        try:
            AllowedLemma.query.filter(
                AllowedLemma.id == lemma.id,
                AllowedLemma.control_list == control_list_id
            ).delete()
            db.session.commit()
            return "", 200
        except Exception as E:
            db.session.rollback()
            return abort(403)
    elif request.method == "UPDATE" and request.mimetype == "application/json" and can_edit:
        form = request.get_json().get("lemmas", None)
        if not form:
            return abort(400, jsonify({"message": _("No lemma were passed.")}))
        # A line with a tabulation is "lemma<TAB>gloss"; other lines may hold several lemmas
        lemmas = list({
            lemma
            for line in form.splitlines()
            for lemma in ([line.strip(" \r")] if "\t" in line.rstrip() else line.split())
        })
        try:
            skipped = AllowedLemma.add_batch(lemmas, control_list.id, _commit=True)
            if skipped:
                return jsonify({"message": _("Data saved") + " (" + _(
                    "%(count)s already existing lemma(s) skipped", count=len(skipped)) + ")"})
            return jsonify({"message": _("Data saved")})
        except (ValueError, PyrrhaError) as E:
            db.session.rollback()
            return make_response(jsonify({"message": str(E)}), 400)
        except sqlalchemy.exc.StatementError as E:
            db.session.rollback()
            error = str(E.orig)
            if isinstance(E, sqlalchemy.exc.IntegrityError) or error.startswith("UNIQUE constraint failed"):
                return make_response(jsonify({"message": _("One of the lemma you submitted already exist. "
                                                         "Remove this lemma and resubmit.")}), 400)
            return make_response(jsonify({"message": _("Database error. Contact the administrator.")}), 400)
        except Exception as E:
            db.session.rollback()
            return make_response(jsonify({"message": _("Unknown Error")}), 400)
    elif request.method == "GET":
        kwargs = {}
        page = request.args.get("page", 1, type=int)

        limit = max(1, min(request.args.get("limit", 1000, type=int), 5000))
        kw = strip_or_none(request.args.get("kw", ""))
        template = "control_lists/read_lemma.html"
        allowed_values = control_list.get_allowed_values(
            allowed_type="lemma",
            kw=kw
        ).paginate(page=page, per_page=limit)
        kwargs["kw"] = kw

        return render_template_with_nav_info(
            template=template,
            control_list=control_list,
            is_owner=is_owner,
            allowed_type="lemma",
            can_edit=is_owner or current_user.is_admin(),
            allowed_values=allowed_values,
            readable=False,
            **kwargs
        )
    return abort(405)


@control_lists_bp.route('/controls/<int:control_list_id>/read/<allowed_type>', methods=["GET"])
@login_required
def read_allowed_values(control_list_id, allowed_type):
    if allowed_type not in ["POS", "morph"]:
        flash(_("The category you selected is wrong petit coquin !"), category="error")
        return redirect(url_for(".get", control_list_id=control_list_id))

    control_list, is_owner = ControlLists.get_linked_or_404(control_list_id=control_list_id, user=current_user)
    kwargs = {}

    template = "control_lists/read.html"
    allowed_values = control_list.get_allowed_values(allowed_type=allowed_type).all()

    return render_template_with_nav_info(
        template=template,
        control_list=control_list,
        is_owner=is_owner,
        can_edit=is_owner or current_user.is_admin(),
        allowed_type=allowed_type,
        allowed_values=allowed_values,
        readable=allowed_type == "morph",
        **kwargs
    )


@control_lists_bp.route('/controls/<int:cl_id>/edit/<allowed_type>', methods=["GET", "POST"])
@login_required
@cl_editable("cl_id")
def edit(cl_id, allowed_type, control_list):
    """ Find allowed values and allow their edition

    :param cl_id: Id of the Control List
    :param allowed_type: Type of allowed value (lemma, morph, POS)
    """
    if allowed_type not in ["lemma", "POS", "morph"]:
        raise NotFound("Unknown type of resource.")

    # In case of Post
    if request.method == "POST":
        allowed_values = request.form.get("allowed_values")
        # The morph list is parsed below, where errors are reported
        if allowed_type == "lemma":
            allowed_values = [
                x.replace('\r', '')
                for x in allowed_values.split("\n")
                if len(x.replace('\r', '').strip()) > 0
            ]
        elif allowed_type == "POS":
            allowed_values = read_input_POS(allowed_values)
        try:
            if allowed_type == "morph":
                allowed_values = read_input_morph(allowed_values)
            control_list.update_allowed_values(allowed_type, allowed_values)
            flash(_("Control List Updated"), category="success")
            if allowed_type == "lemma":
                flash_duplicated_lemmas(allowed_values)
        except PyrrhaError as exception:
            flash(_("A Pyrrha error occurred: %(error)s", error=exception), category="error")
        except:
            flash(_("An unknown error occurred"), category="error")

    values = control_list.get_allowed_values(allowed_type=allowed_type, order_by="id")
    if allowed_type == "lemma":
        format_message = _("This should be formatted as a list of lemma separated by new line, each optionally followed by a tabulation and a gloss")
        values = "\n".join([d.to_line() for d in values])
    elif allowed_type == "POS":
        format_message = _("This should be formatted as a list of POS separated by comma and no space")
        values = ",".join([d.label for d in values])
    else:
        format_message = _("The TSV should at least have the header : label and could have a readable column for human, and a POS column listing, separated by spaces, the POS each value can be used with")
        values = AllowedMorph.to_input_format(values.order_by(None)).replace("\r", "").rstrip("\n")
    return render_template_with_nav_info(
        "control_lists/edit.html",
        format_message=format_message,
        values=values,
        allowed_type=allowed_type,
        control_list=control_list
    )


def _pos_candidates(control_list_id, pos):
    """ The POS a morphology suggestion may be compatible with: the token's one, and its parts """
    if not isinstance(pos, str) or not pos.strip():
        return None
    control_list = ControlLists.get_or_404(control_list_id)
    return list({pos.strip(), *control_list.split_value(pos.strip(), "POS")})


@control_lists_bp.route('/controls/<int:control_list_id>/api/<allowed_type>', methods=["GET", "POST"])
@csrf.exempt
@login_required
def search_api(control_list_id, allowed_type):
    """ Find allowed values

    :param control_list_id: Id of the Control List
    :param allowed_type: Type of allowed value (lemma, morph, POS)
    """
    control_list = ControlLists.get_or_404(control_list_id)
    # The users of a corpus need the suggestions of its list, even if they are not linked to the list itself
    if not control_list.can_be_used_by(current_user) and not any(
            corpus.control_lists_id == control_list_id for corpus in Corpus.for_user(current_user)
    ):
        abort(403)
    payload = request.get_json(silent=True)
    form = (payload.get("form") if isinstance(payload, dict) else None) or request.args.get("form") or ""
    pos = (payload.get("pos") if isinstance(payload, dict) else None) or request.args.get("pos") or ""
    if not isinstance(form, str) or not form.strip():
        return jsonify([])
    return jsonify(
        [
            format_api_like_reply(result, allowed_type)
            for result in WordToken.get_like(
                filter_id=control_list_id,
                form=form,
                group_by=True,
                type_like=allowed_type,
                allowed_list=True,
                pos=_pos_candidates(control_list_id, pos) if allowed_type == "morph" else None
            ).limit(AUTOCOMPLETE_LIMIT)
            if result is not None
        ]
    )


@control_lists_bp.route('/controls/<int:control_list_id>/contact', methods=["GET", "POST"])
@login_required
def contact(control_list_id):
    """ This routes allows user to send email to list administrators
    """
    control_list, is_owner = ControlLists.get_linked_or_404(control_list_id=control_list_id, user=current_user)

    form = SendMailToAdmin(prefix="mail")

    if request.method == "POST" and form.validate_on_submit():
        control_list_link = url_for('control_lists_bp.get', control_list_id=control_list_id, _external=True)
        email.send_email_async(
            app=current_app._get_current_object(),
            bcc=[u[3] for u in control_list.owners] + [current_user.email],
            recipient=[],
            subject='[Pyrrha Control List] ' + form.title.data,
            template='control_lists/email/contact',
            # current_user is a LocalProxy, we want the underlying user
            # object
            user=current_user._get_current_object(),
            message=form.message.data,
            control_list_title=control_list.name,
            url=control_list_link)
        flash(_('The email has been sent to the control list administrators.'), 'success')
        return redirect(url_for('control_lists_bp.contact', control_list_id=control_list_id))
    return render_template_with_nav_info('control_lists/contact.html', form=form, control_list=control_list)


@control_lists_bp.route('/controls/<int:control_list_id>/rename', methods=["GET", "POST"])
@login_required
@cl_editable("control_list_id")
def rename(control_list_id, control_list):
    """ This routes allows user to send email to list administrators
    """
    form = Rename(prefix="rename")
    control_list_link = url_for('control_lists_bp.get', control_list_id=control_list_id, _external=True)


    if request.method == "POST" and form.validate_on_submit():
        control_list.name = form.title.data
        db.session.add(control_list)
        try:
            db.session.commit()
            flash(_("The name of the list has been updated."), category="success")
        except:
            flash(_("There was an error when we tried to rename your control list."), category="error")
        return redirect(control_list_link)
    return render_template_with_nav_info('control_lists/rename.html', form=form, control_list=control_list)


@control_lists_bp.route('/controls/<int:control_list_id>/propose_as_public', methods=["GET", "POST"])
@login_required
def propose_as_public(control_list_id):
    """ This routes allows user to send email to application administrators
    to propose a list as public for everyone to use

    """
    control_list, is_owner = ControlLists.get_linked_or_404(control_list_id=control_list_id, user=current_user)

    if not is_owner:
        flash(_("You are not an owner of the list."), category="error")
        return redirect(url_for("control_lists_bp.get", control_list_id=control_list_id))
    elif control_list.public != PublicationStatus.private:
        flash(_("This list is already public or submitted."), category="warning")
        return redirect(url_for("control_lists_bp.get", control_list_id=control_list_id))

    form = SendMailToAdmin(prefix="mail")

    if form.validate_on_submit():
        admins = User.get_admins()
        control_list_link = url_for('control_lists_bp.get', control_list_id=control_list_id, _external=True)
        control_list.public = PublicationStatus.submitted
        db.session.add(control_list)
        try:
            email.send_email_async(
                app=current_app._get_current_object(),
                bcc=[u.email for u in admins] + [current_user.email],
                recipient=[],
                subject='[Pyrrha Control List] ' + form.title.data,
                template='control_lists/email/contact',
                # current_user is a LocalProxy, we want the underlying user
                # object
                user=current_user._get_current_object(),
                message=form.message.data,
                control_list_title=control_list.name,
                url=control_list_link)
            flash(_('The email has been sent to the administrators.'), 'success')
            db.session.commit()
        except Exception:
            db.session.rollback()
            flash(_("There was an error during the messaging step"))
    return render_template_with_nav_info('control_lists/propose_as_public.html', form=form, control_list=control_list)


@control_lists_bp.route('/controls/<int:control_list_id>/go_public', methods=["POST"])
@login_required
def go_public(control_list_id):
    """ This routes makes a list public

    """
    control_list, is_owner = ControlLists.get_linked_or_404(control_list_id=control_list_id, user=current_user)
    if not current_user.is_admin():
        flash(_("You do not have the rights for this action."), category="error")
    elif control_list.public == PublicationStatus.public:
        flash(_("This list is already public."), category="warning")
    else:
        control_list.public = PublicationStatus.public
        db.session.add(control_list)
        try:
            db.session.commit()
            flash(_('This list is now public.'), 'success')
        except Exception:
            db.session.rollback()
            flash(_("There was an error during the update."), category="error")

    return redirect(url_for("control_lists_bp.get", control_list_id=control_list_id))


@control_lists_bp.route('/controls/<int:control_list_id>/go_private', methods=["POST"])
@login_required
def go_private(control_list_id):
    """ Takes a public (or submitted) list back to private. Users already linked to it keep their access.
    """
    control_list, is_owner = ControlLists.get_linked_or_404(control_list_id=control_list_id, user=current_user)
    if not current_user.is_admin():
        flash(_("You do not have the rights for this action."), category="error")
    else:
        control_list.public = PublicationStatus.private
        db.session.commit()
        flash(_('This list is now private.'), 'success')
    return redirect(url_for("control_lists_bp.get", control_list_id=control_list_id))


@control_lists_bp.route("/controls/<int:control_list_id>/informations/edit", methods=["GET", "POST"])
@login_required
@cl_editable("control_list_id")
def information_edit(control_list_id, control_list):
    if request.method == "POST":
        control_list.description = request.form.get("cl_description")
        control_list.language = request.form.get("cl_language")
        control_list.notes = request.form.get("cl_notes")
        control_list.bibliography = request.form.get("cl_bibliography")
        db.session.add(control_list)
        db.session.commit()
    return render_template_with_nav_info('control_lists/information_edit.html', control_list=control_list)


@control_lists_bp.route("/controls/<int:control_list_id>/informations", methods=["GET"])
@login_required
def information_read(control_list_id):
    control_list, is_owner = ControlLists.get_linked_or_404(control_list_id=control_list_id, user=current_user)
    return render_template_with_nav_info('control_lists/information_read.html', control_list=control_list)


@control_lists_bp.route("/controls/<int:control_list_id>/ignore_terms", methods=["POST", "GET"])
@login_required
@cl_editable("control_list_id")
def ignore_terms_filter(control_list_id, control_list):
    list_filter = []
    if request.method == "POST":
        list_filter.append(request.form.get("punct"))
        list_filter.append(request.form.get("numeral"))
        list_filter.append(request.form.get('ignore'))
        list_filter.append(request.form.get('metadata'))
        filtered_filter = []
        for el in list_filter:
            if el is not None:
                filtered_filter.append(el)

        control_list.filter_punct = 'punct' in filtered_filter
        control_list.filter_metadata = 'metadata' in filtered_filter
        control_list.filter_numeral = 'numeral' in filtered_filter
        control_list.filter_ignore = 'ignore' in filtered_filter
        for field in ("sub_separator_lemma", "sub_separator_pos", "sub_separator_morph"):
            setattr(control_list, field, (request.form.get(field) or "").strip()[:8] or None)
        db.session.add(control_list)
        db.session.commit()


        flash(_('The filters have been updated.'), 'success')
        db.session.refresh(control_list)
        return render_template_with_nav_info(
            'control_lists/ignore_filter.html',
            control_list_id=control_list_id,
            control_list=control_list
        )

    return render_template_with_nav_info(
        'control_lists/ignore_filter.html',
        control_list_id=control_list_id,
        control_list=control_list
    )