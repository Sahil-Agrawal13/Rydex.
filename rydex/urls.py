"""Project-level URLs. Each app keeps its own urls.py, and we include it here."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),   # Django's built-in admin portal
    path("", include("marketplace.urls")),
]

# While developing, let Django serve uploaded photos.
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
