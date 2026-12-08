from django.urls import include, path

urlpatterns = [
    path("fun/", include("flare_fun.urls")),
    path("", include("lab.urls")),
]
