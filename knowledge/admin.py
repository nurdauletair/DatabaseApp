from django.contrib import admin,messages
from .models import Service,Article,Chunk,AskLog

@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display=("name","category","price","active","indexed")
    list_filter=("category","active")
    search_fields=("name","description")
    prepopulated_fields={"slug":("name",)}
    def indexed(self,obj): return obj.embedding_hash!=""
    indexed.boolean=True
    indexed.short_description="Іздеу дайын"
    def save_model(self,request,obj,form,change):
        super().save_model(request,obj,form,change)
        self.message_user(request,"Іздеу индексін жаңарту: python manage.py embed_all",messages.INFO)

@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display=("title","published")
    search_fields=("title","text")
    prepopulated_fields={"slug":("title",)}
    def save_model(self,request,obj,form,change):
        super().save_model(request,obj,form,change)
        self.message_user(request,"Мақала өзгерді. Іздеу үшін python manage.py embed_all орындаңыз.",messages.INFO)

@admin.register(AskLog)
class AskLogAdmin(admin.ModelAdmin):
    list_display=("created_at","user","status","grounded","input_tokens","output_tokens","duration_ms")
    list_filter=("status","grounded")
    readonly_fields=tuple(f.name for f in AskLog._meta.fields)
    def has_view_permission(self,request,obj=None): return request.user.is_superuser
    def has_module_permission(self,request): return request.user.is_superuser
    def has_add_permission(self,request): return False
    def has_change_permission(self,request,obj=None): return False
    def has_delete_permission(self,request,obj=None): return False
