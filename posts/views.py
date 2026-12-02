from django.db.models import Q
from rest_framework import filters, generics, permissions

from .models import Post
from .permissions import IsAuthorOrReadOnly
from .serializers import PostSerializer


def visible_posts(user):
    queryset = Post.objects.select_related("author").prefetch_related("tags")
    if user.is_authenticated:
        return queryset.filter(Q(is_published=True) | Q(author=user))
    return queryset.filter(is_published=True)


class PostListView(generics.ListCreateAPIView):
    serializer_class = PostSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    filter_backends = [filters.SearchFilter]
    search_fields = ["title", "body"]
    def get_queryset(self):
        queryset = visible_posts(self.request.user)
        language = self.request.query_params.get("language")
        tag = self.request.query_params.get("tag")
        if language:
            queryset = queryset.filter(language=language)
        if tag:
            queryset = queryset.filter(tags__slug=tag)
        return queryset

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)


class PostDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = PostSerializer
    lookup_field = "slug"
    permission_classes = [permissions.IsAuthenticatedOrReadOnly, IsAuthorOrReadOnly]

    def get_queryset(self):
        return visible_posts(self.request.user)