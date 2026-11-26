from django.contrib.auth.decorators import login_required
from django.shortcuts import render,get_object_or_404
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET,require_http_methods
from django.views.decorators.debug import sensitive_post_parameters
from rest_framework.decorators import api_view,permission_classes,throttle_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .embeddings import KnowledgeError
from .forms import SearchForm,AskForm
from .models import Article,Service
from .search import METHODS,compare_search
from .serializers import SearchInput,AskInput
from .service import ask_for_user,AskLimit
from .throttling import AskThrottle,SearchThrottle

@never_cache
@login_required
@require_GET
def search_page(request):
    form=SearchForm(request.GET if "q" in request.GET else None)
    ctx={"form":form,"services":Service.objects.filter(active=True).defer("embedding")[:40]}
    if form.is_valid():
        try: ctx["columns"],ctx["embedding_ms"]=compare_search(form.cleaned_data["q"])
        except Exception: ctx["error"]="Іздеу уақытша қолжетімсіз. Әкімшіге хабарласыңыз."
    return render(request,"knowledge/search.html",ctx)

@never_cache
@login_required
@require_http_methods(["GET","POST"])
@sensitive_post_parameters("question")
def ask_page(request):
    form=AskForm(request.POST if request.method=="POST" else None)
    ctx={"form":form,"articles":Article.objects.filter(published=True).only("title","slug")}
    status=200
    if form.is_valid():
        try: ctx["result"]=ask_for_user(request.user,form.cleaned_data["question"])
        except AskLimit as error: ctx["error"]=str(error); status=429
        except KnowledgeError as error: ctx["error"]=str(error); status=503
    return render(request,"knowledge/ask.html",ctx,status=status)

@login_required
@require_GET
def article_page(request,slug):
    return render(request,"knowledge/article.html",{"article":get_object_or_404(Article,slug=slug,published=True)})

def serialize_service(item):
    return {"id":item.pk,"slug":item.slug,"name":item.name,"category":item.category,"price":str(item.price),
            "dist":round(float(item.dist),6) if hasattr(item,"dist") else None,
            "rank":round(float(item.rank),6) if hasattr(item,"rank") else None,
            "rrf":round(float(item.rrf),8) if hasattr(item,"rrf") else None}

@api_view(["GET"])
@permission_classes([IsAuthenticated])
@throttle_classes([SearchThrottle])
def api_search(request):
    serializer=SearchInput(data=request.query_params); serializer.is_valid(raise_exception=True)
    data=serializer.validated_data
    from time import perf_counter
    start=perf_counter()
    try: results=METHODS[data["method"]](data["q"],data["k"])
    except Exception: return Response({"detail":"Іздеу уақытша қолжетімсіз."},status=503)
    response=Response({"method":data["method"],"ms":round((perf_counter()-start)*1000,3),"results":[serialize_service(x) for x in results]})
    response["Cache-Control"]="private, no-store"
    return response

@api_view(["POST"])
@permission_classes([IsAuthenticated])
@throttle_classes([AskThrottle])
def api_ask(request):
    serializer=AskInput(data=request.data); serializer.is_valid(raise_exception=True)
    try: result=ask_for_user(request.user,serializer.validated_data["question"])
    except AskLimit as error: return Response({"detail":str(error)},status=429)
    except KnowledgeError as error: return Response({"detail":str(error)},status=503)
    response=Response(result); response["Cache-Control"]="private, no-store"
    return response
