from flask_login import current_user
from flask import request, session, redirect, url_for, abort, current_app


from .utils import render_template_with_nav_info
from .. import main

from ...models import Corpus
from ... import db
from ...utils.pagination import int_or
from ...utils.changelog import read_changelog


@main.route('/')
def index():
    """ Index
    """
    if current_user.is_authenticated and not current_user.is_anonymous:
        corpora = Corpus.for_user(current_user, _all=False).paginate(
            page=int_or(request.args.get("page"), 1),
            per_page=20  # ToDo: Should it be hardcoded ?
        )
        return render_template_with_nav_info("main/corpus_list.html", corpora=corpora)

    return render_template_with_nav_info('main/index.html', news=read_changelog()[:1])


@main.route('/news')
def news():
    """ What changed in the application, from CHANGELOG.md """
    entries = read_changelog()
    per_page = 10
    pages = max(1, -(-len(entries) // per_page))
    page = min(max(int_or(request.args.get("page"), 1), 1), pages)
    return render_template_with_nav_info(
        'main/news.html', entries=entries[(page - 1) * per_page:page * per_page], page=page, pages=pages)


@main.route("/locale/<language>")
def locale(language):
    if language not in current_app.config["LANGUAGES"]:
        abort(404)
    if current_user.is_authenticated and not current_user.is_anonymous:
        if current_user.locale != language:
            current_user.locale = language
            db.session.add(current_user)
            db.session.commit()
    session["locale"] = language
    return redirect(url_for(".index"))
