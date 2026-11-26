from django.urls import path
from . import views
app_name="knowledge"
urlpatterns=[path("search/",views.search_page,name="search"),path("ask/",views.ask_page,name="ask"),
             path("help/<slug:slug>/",views.article_page,name="article"),
             path("api/search/",views.api_search,name="api_search"),path("api/ask/",views.api_ask,name="api_ask")]
