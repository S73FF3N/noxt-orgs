from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .current import switch_org
from .models import Organization


@login_required
@require_POST
def switch(request):
    org = get_object_or_404(Organization, slug=request.POST.get("organization", ""), active=True)
    if switch_org(request, org):
        messages.success(request, f"Du bist jetzt in „{org.name}“ unterwegs.")
    else:
        messages.error(request, "Du bist kein Mitglied dieser Organisation.")
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()},
                                           require_https=request.is_secure()):
        target = getattr(settings, "ORGANIZATIONS_SWITCH_REDIRECT", "/")
    return redirect(target)
