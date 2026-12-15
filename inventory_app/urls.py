"""
URL configuration for inventory_app project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path

from debug_toolbar.toolbar import debug_toolbar_urls

import inventory.views as v

rp = settings.ROUTE_PREFIXES

urlpatterns = [
    path("", v.index, name="home"),
    path(
        f"{rp['owner']}/<int:owner_id>/",
        v.owner_page,
        name="owner-page"
    ),
    path(
        f"{rp['owner']}/item/<int:owner_id>/<int:group_id>/<int:item_id>/",
        v.edit_table_item,
        name="edit-table-item"
    ),
    path(
        f"{rp['owner']}/modal/<int:owner_id>/<int:item_id>/<str:action>",
        v.edit_modal_item,
        name="edit-modal-item"
    ),
    path(
        f"{rp['owner']}/<int:owner_id>/<int:group_id>/<int:item_id>/",
        v.item_modal,
        name="item-modal"
    ),
    path(
        f"{rp['accounts']}/login/",
        auth_views.LoginView.as_view(redirect_authenticated_user=True),
        name="login"
    ),
    path(f"{rp['accounts']}/logout/",
         auth_views.LogoutView.as_view(), name="logout"),
    path(
        f"{rp['accounts']}/password_change/",
        auth_views.PasswordChangeView.as_view(),
        name="password_change"
    ),
    path(
        f"{rp['accounts']}/password_change/done/",
        auth_views.PasswordChangeDoneView.as_view(),
        name="password_change_done"
    ),
    path(f'{rp['admin']}/', admin.site.urls),
]

if settings.DEBUG:
    urlpatterns += [
        *debug_toolbar_urls(prefix=rp['debug']),
        *static(rp['media'], document_root=settings.MEDIA_ROOT)
    ]
