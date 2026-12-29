# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Accesso al portale con la verifica in due passaggi (ADR-0025).

Dopo la password giusta, chi ha la verifica attiva non entra subito: la sessione ricorda solo
chi sta accedendo (per 5 minuti) finché non arriva il codice dell'app di autenticazione o un
codice di recupero. Vale anche per l'amministrazione di Django, che passa da qui.
"""

import time

from django.contrib.auth import get_user_model, login
from django.contrib.auth import views as auth_views
from django.shortcuts import redirect, render
from django.utils.translation import gettext
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from eduwisp_users import due_passaggi

CHIAVE = "eduwisp_accesso_in_corso"
VALIDITA = 300


class Accedi(auth_views.LoginView):
    template_name = "eduwisp_portal/accedi.html"

    def form_valid(self, form):
        user = form.get_user()
        if not due_passaggi.attiva(user):
            return super().form_valid(form)
        self.request.session.cycle_key()
        self.request.session[CHIAVE] = {
            "utente": user.pk,
            "backend": user.backend,
            "dopo": self.get_success_url(),
            "il": time.time(),
        }
        return redirect("eduwisp_portal:accedi_codice")


@sensitive_post_parameters("codice")
@csrf_protect
@never_cache
def accedi_codice(request):
    in_corso = request.session.get(CHIAVE)
    if not in_corso or time.time() - in_corso["il"] > VALIDITA:
        request.session.pop(CHIAVE, None)
        return redirect("eduwisp_portal:accedi")
    errore = None
    if request.method == "POST":
        user = get_user_model().objects.filter(pk=in_corso["utente"], is_active=True).first()
        try:
            ok = user is not None and due_passaggi.verifica(
                user, request.POST.get("codice", "")[:20]
            )
        except due_passaggi.Bloccata:
            request.session.pop(CHIAVE, None)
            return render(
                request,
                "eduwisp_portal/accedi_codice.html",
                {
                    "errore": gettext("Troppi codici sbagliati: riprova tra 15 minuti."),
                    "bloccata": True,
                },
            )
        if ok:
            request.session.pop(CHIAVE, None)
            login(request, user, backend=in_corso["backend"])
            return redirect(in_corso["dopo"])
        errore = gettext("Codice non corretto.")
    return render(request, "eduwisp_portal/accedi_codice.html", {"errore": errore})
