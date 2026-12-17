from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from django.urls import reverse
from app01 import models
from app01.utils.form import ArticleForm
from app01.utils.permission import get_current_account
from app01.utils.project_access import visible_projects_for


def _active_account(req):
    account = get_current_account(req)
    if not account or not account.is_active:
        req.session.flush()
        return None
    return account


@require_http_methods(["GET", "POST"])
def article_add(req):
    account = _active_account(req)
    if not account:
        return redirect("/login/")
    if not account.has_perm("app01.add_article"):
        return HttpResponseForbidden("无发布权限")

    form = ArticleForm(data=req.POST or None, account=account)
    if req.method == "POST" and form.is_valid():
        article = form.save(commit=False)
        article.author = account
        intent = req.POST.get("intent")
        if intent not in {"publish","draft"}:
            form.add_error(None,"无效保存操作")
        else:
            if intent == "publish":
                article.status = models.Article.STATUS_PUBLISHED
                article.published_at = timezone.now()
            else:
                article.status = models.Article.STATUS_DRAFT
            article.save()
            return redirect("/profile/?tab=articles&view=mine")
    return render(
        req,
        "form.html",
        {
            "form": form,
            "page_title": "新建文章",
            "cancel_url": "/profile/?tab=articles&view=mine",
            "cancel_label": "返回我的文章",
            "form_max_width": "65rem",
            "submit_actions": [
                {
                    "value": "draft",
                    "label": "保存草稿",
                    "css_class": "btn btn-outline-secondary",
                },
                {
                    "value": "publish",
                    "label": "发布文章",
                    "css_class": "btn btn-primary",
                },
            ],
        },
    )


@require_http_methods(["GET", "POST"])
def article_edit(request, article_id):
    account = _active_account(request)
    if not account:
        return redirect("/login/")
    if not account.has_perm("app01.change_article"):
        return HttpResponseForbidden("无权编辑文章")

    # queryset 同时限制作者，不能通过改 URL 编辑他人的文章。
    article = get_object_or_404(
        models.Article,
        pk=article_id,
        author=account,
    )
    form = ArticleForm(
        data=request.POST or None,
        instance=article,
        account=account,
    )

    if request.method == "POST" and form.is_valid():
        article = form.save(commit=False)
        intent = request.POST.get("intent")

        if intent not in {"publish","draft"}:
            form.add_error(None, "无效的保存操作")
        else:
            if intent == "publish":
                article.status = models.Article.STATUS_PUBLISHED
                if not article.published_at:
                    article.published_at = timezone.now()
            else:
                article.status = models.Article.STATUS_DRAFT
            article.save()
            return redirect("/profile/?tab=articles&view=mine")

    return render(
        request,
        "form.html",
        {
            "form": form,
            "article":article,
            "page_title": "编辑文章",
            "cancel_url": "/profile/?tab=articles&view=mine",
            "cancel_label": "返回我的文章",
            "form_max_width": "65rem",
            "submit_actions": [
                {
                    "value": "draft",
                    "label": "保存草稿",
                    "css_class": "btn btn-outline-secondary",
                },
                {
                    "value": "publish",
                    "label": "更新文章",
                    "css_class": "btn btn-primary",
                },
            ],
        },
    )


def article_detail(request, article_id):
    account = _active_account(request)
    if not account:
        return redirect("/login/")
    if not account.has_perm("app01.view_article"):
        return HttpResponseForbidden("无权查看文章")

    article = get_object_or_404(
        models.Article.objects.select_related("author", "project"),
        pk=article_id,
    )

    # 公司主页仅展示已发布文章；草稿不能通过猜 ID 访问。
    if (
        article.status != models.Article.STATUS_PUBLISHED
        and article.author_id != account.pk
    ):
        return HttpResponseForbidden("无权查看该文章")

    can_view_project = (
        article.project_id is not None
        and visible_projects_for(account).filter(pk=article.project_id).exists()
    )

    return render(
        request,
        "article_detail.html",
        {
            "article": article,
            "can_edit_article": article.author_id == account.pk,
            # 文章可能关联了用户无权查看的项目，模板只在允许时展示项目链接。
            "can_view_project": can_view_project,
            "back_url":(
                f"{reverse('profile')}?tab=articles&view="
                f"{'mine' if article.author_id == account.pk else 'home'}"
            ),
        },
    )
