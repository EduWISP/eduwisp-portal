# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
from django.urls import include, path
from eduwisp_users.admin_sites import school_admin

urlpatterns = [
    path("school/", school_admin.urls),
    path("", include("eduwisp_users.urls")),
    path("", include("eduwisp_portal.urls")),
]
