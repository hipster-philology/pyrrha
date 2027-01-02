from datetime import datetime, timedelta

from flask import request, url_for, redirect, abort, flash, current_app
from flask_babel import gettext as _
from flask_login import login_required, current_user
from typing import List, Set

from app import db
from app.decorators import admin_required
from app.main.views.utils import render_template_with_nav_info, revoke_unused_access
from app.utils.statistics import usage_statistics
from app.models import Corpus, User, Role, ControlLists, CorpusUser, ControlListsUser, WordToken
from .. import main
from app.utils.dates import utcnow


@main.route('/dashboard', methods=['GET'])
@login_required
@admin_required
def dashboard():
    """Admin dashboard."""
    return render_template_with_nav_info('main/dashboard.html', statistics=usage_statistics())


@main.route('/control-lists', methods=['GET'])
@login_required
def user_control_lists():
    """User's control lists management page."""
    return render_template_with_nav_info('main/user_control_lists.html')


@main.route('/dashboard/manage-control-lists-users/<int:cl_id>', methods=['GET', 'POST'])
@login_required
def manage_control_lists_user(cl_id):
    """ Save or display corpus accesses

    :param cl_id: ID of the control list
     """
    control_list = ControlLists.query.filter(ControlLists.id == cl_id).first()

    can_read = current_user.is_admin() or control_list.has_access(current_user)
    can_edit = current_user.is_admin() or control_list.is_owned_by(current_user)

    if can_read:
        # only owners can give/remove access & promote a user to owner
        if request.method == "POST" and can_edit:
            users = [
                User.query.filter(User.id == user_id).first()
                for user_id in [int(u) for u in request.form.getlist("user_id")]
            ]
            ownerships = [int(u) for u in request.form.getlist("ownership") if u.isdigit()]

            # previous rights
            prev_cu = ControlListsUser.query.filter(ControlListsUser.control_lists_id == cl_id).all()

            # should not be able to delete the last owner
            if len(prev_cu) > 0 and True not in set([user.id in ownerships for user in users]):
                abort(403)

            # update corpus users
            try:
                for cu in prev_cu:
                    db.session.delete(cu)
                for cu in [
                    ControlListsUser(control_lists_id=control_list.id, user_id=user.id, is_owner=user.id in ownerships)
                    for user in users
                ]:
                    db.session.add(cu)
                db.session.commit()
                flash(_('Modifications have been saved.'), 'success')
            except Exception as e:
                db.session.rollback()
                raise e
            return redirect(url_for('main.manage_control_lists_user', cl_id=cl_id))

        else:
            # GET method
            users = User.query.all()
            roles = Role.query.all()
            return render_template_with_nav_info(
                'main/dashboard_manage_control_lists_users.html',
                control_list=control_list, current_user=current_user, users=users, roles=roles,
                can_read=can_read, can_edit=can_edit
            )
    else:
        return abort(403)


def update_control_list_user(corpus: Corpus, previous_ids: Set[int], users: List[User]):
    """ Give the users of a corpus access to its control list, and take it back from removed ones

    Other users of the list are left alone, and only an owner of the list (or an administrator)
    takes access away. Does not commit.
    """
    control_list = ControlLists.get_or_404(corpus.control_lists_id)
    may_revoke = current_user.is_admin() or control_list.is_owned_by(current_user)
    for user in users:
        ControlLists.link(control_list.id, user.id)
    if may_revoke:
        for user_id in previous_ids - {user.id for user in users}:
            revoke_unused_access(control_list.id, user_id, corpus.id)


@main.route('/dashboard/corpora', methods=['GET'])
@login_required
@admin_required
def admin_list_corpora():
    return render_template_with_nav_info("main/dashboard_corpus_table.html")


# Backward-compat endpoint — Playwright tests navigate via url_for('main.list_corpora')
@main.route('/dashboard/corpora/compat', methods=['GET'], endpoint='list_corpora')
@login_required
@admin_required
def _admin_list_corpora_compat():
    return redirect(url_for('main.admin_list_corpora'))


@main.route('/dashboard/corpora/pending', methods=['GET'])
@login_required
@admin_required
def admin_pending_corpora():
    """List all pending (incomplete) corpora for admin review."""
    max_age_hours = current_app.config.get("PENDING_CORPUS_MAX_AGE_HOURS", 24)
    threshold = utcnow() - timedelta(hours=max_age_hours)

    rows = (
        db.session.query(Corpus, db.func.count(WordToken.id).label('token_count'))
        .outerjoin(WordToken, WordToken.corpus == Corpus.id)
        .filter(Corpus.status == 'pending')
        .group_by(Corpus.id)
        .order_by(Corpus.created_at.asc())
        .all()
    )
    return render_template_with_nav_info(
        'main/dashboard_pending_corpora.html',
        rows=rows,
        threshold=threshold,
        max_age_hours=max_age_hours,
    )


@main.route('/dashboard/corpora/pending/<int:corpus_id>/delete', methods=['POST'])
@login_required
@admin_required
def admin_delete_pending_corpus(corpus_id):
    """Delete a pending corpus (admin only)."""
    corpus = Corpus.query.filter_by(id=corpus_id, status='pending').first_or_404()
    db.session.delete(corpus)
    db.session.commit()
    flash(_("Pending corpus '%(name)s' deleted.", name=corpus.name), category="success")
    return redirect(url_for('main.admin_pending_corpora'))


@main.route('/dashboard/control-lists', methods=['GET'])
@login_required
@admin_required
def admin_list_control_lists():
    return render_template_with_nav_info("main/dashboard_control_lists_table.html")


@main.route('/dashboard/manage-corpus-users/<int:corpus_id>', methods=['GET', 'POST'])
@login_required
def manage_corpus_users(corpus_id):
    """
         Save or display corpus accesses
     """
    corpus = Corpus.query.filter(Corpus.id == corpus_id).first()

    can_read = corpus.has_access(current_user)
    can_edit = current_user.is_admin() or corpus.is_owned_by(current_user)

    if can_read is True:
        # only owners can give/remove access & promote a user to owner
        if request.method == "POST" and can_edit:
            users = [
                User.query.filter(User.id == user_id).first()
                for user_id in [int(u) for u in request.form.getlist("user_id")]
            ]
            ownerships = [int(u) for u in request.form.getlist("ownership") if u.isdigit()]

            # previous rights
            prev_cu = CorpusUser.query.filter(CorpusUser.corpus_id == corpus_id).all()
            previous_ids = {cu.user_id for cu in prev_cu}

            # should not be able to delete the last owner
            if len(prev_cu) > 0 and True not in set([user.id in ownerships for user in users]):
                abort(403)

            # update corpus users
            try:
                for cu in prev_cu:
                    db.session.delete(cu)
                for cu in [CorpusUser(corpus=corpus, user=user, is_owner=user.id in ownerships)
                           for user in users]:
                    db.session.add(cu)
                update_control_list_user(corpus, previous_ids, users)
                db.session.commit()
                flash(_('Modifications have been saved.'), 'success')
            except Exception as e:
                db.session.rollback()
            return redirect(url_for('main.manage_corpus_users', corpus_id=corpus_id))

        else:
            # GET method
            users = User.query.all()
            roles = Role.query.all()
            return render_template_with_nav_info(
                'main/dashboard_manage_corpus_users.html',
                corpus=corpus, current_user=current_user, users=users, roles=roles,
                can_read=can_read, can_edit=can_edit
            )
    else:
        return abort(403)
