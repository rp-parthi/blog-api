from django.contrib import admin
from .models import Post, Tag

@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    filter_horizontal = ("tags",)
    list_display = ("title", "author", "language", "is_published", "created_at")
    list_filter = ("is_published", "language", "tags")
    search_fields = ("title", "body")

@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    prepopulated_fields = {"slug": ("name",)}