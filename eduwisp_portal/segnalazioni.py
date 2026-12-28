# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Segnalazioni dei genitori dal portale (ADR-0043), solo se il modulo eduwisp-wellbeing c'è.

Il genitore segnala bullismo o il comportamento di un docente della classe del proprio figlio
e vede lo stato delle sue segnalazioni. Le regole su chi riceve e chi vede stanno nel modulo.
"""

from django.apps import apps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.shortcuts import redirect, render
from eduwisp_school.queries import students_for_guardian
from eduwisp_users.models import Role

from .views import _vista_con_ruolo


def attivo():
    return apps.is_installed("eduwisp_wellbeing")


def segnalazioni_del_genitore(vista):
    """Le segnalazioni che il genitore può vedere, per la pagina della famiglia."""
    if not attivo() or vista.vedi_come:
        return []
    from eduwisp_wellbeing import regole

    return list(regole.visibili_a(vista.user, vista.organization).select_related("student")[:50])


@login_required
def segnala(request, pk):
    if not attivo():
        raise Http404
    from eduwisp_wellbeing import regole
    from eduwisp_wellbeing.api import docenti_della_classe
    from eduwisp_wellbeing.models import ReportKind, ReportPlace

    vista = _vista_con_ruolo(request, Role.GUARDIAN)
    figlio = (
        students_for_guardian(vista.user).filter(organization=vista.organization, pk=pk).first()
    )
    if figlio is None:
        raise Http404
    docenti = docenti_della_classe(figlio)
    errore = None
    dati = request.POST if request.method == "POST" else {}
    if request.method == "POST":
        if vista.vedi_come:
            raise PermissionDenied
        tipo = dati.get("tipo", "")
        pk_docente = dati.get("docente") or None
        try:
            if tipo not in ReportKind.values:
                raise ValidationError("Scegli il tipo di segnalazione.")
            if tipo == ReportKind.DOCENTE and not pk_docente:
                raise ValidationError("Scegli il docente.")
            if not dati.get("testo", "").strip():
                raise ValidationError("Scrivi cosa è successo.")
            from eduwisp_wellbeing.api import _docente

            regole.crea_da_genitore(
                vista.user,
                figlio,
                tipo,
                testo=dati.get("testo", "")[:4000],
                dove="" if tipo == ReportKind.DOCENTE else dati.get("dove", ""),
                da_quando="" if tipo == ReportKind.DOCENTE else dati.get("da_quando", "")[:100],
                docente=_docente(figlio, int(pk_docente)) if tipo == ReportKind.DOCENTE else None,
            )
        except (ValidationError, ValueError) as e:
            errore = e.messages[0] if isinstance(e, ValidationError) else "Dati non validi."
        else:
            messages.success(request, "Segnalazione inviata alla scuola.")
            return redirect("eduwisp_portal:famiglia")
    return render(
        request,
        "eduwisp_portal/segnala.html",
        {
            "figlio": figlio,
            "docenti": docenti,
            "luoghi": [c for c in ReportPlace.choices if c[0]],
            "errore": errore,
            "dati": dati,
        },
    )
