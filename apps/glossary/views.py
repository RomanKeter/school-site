from django.shortcuts import get_object_or_404, render
from django.utils.http import url_has_allowed_host_and_scheme

from apps.accounts.utils import child_required

from .linking import link_terms
from .models import Term


def _back(request):
    back = request.GET.get("back", "")
    if back and url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}) and back.startswith("/"):
        return back
    return ""


@child_required
def term_list(request):
    q = (request.GET.get("q") or "").strip().lower()
    terms = list(Term.objects.all())
    if q:
        terms = [t for t in terms if q in t.title.lower() or any(q in f.lower() for f in t.forms)]
    groups = {}
    for t in sorted(terms, key=lambda t: t.title.lower()):
        groups.setdefault(t.title[0].upper(), []).append(t)
    return render(request, "glossary/list.html", {"groups": sorted(groups.items()), "q": q, "back": _back(request)})


@child_required
def term_detail(request, slug):
    term = get_object_or_404(Term, slug=slug)
    related = list(Term.objects.filter(slug__in=term.related or []))
    return render(request, "glossary/detail.html", {
        "term": term, "related": related, "back": _back(request),
        "detail_html": link_terms(term.detail, exclude=term.slug),
    })
