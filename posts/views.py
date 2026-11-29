from django.db.models import Q
from rest_framework import generics, permissions

from .models import Post
from .permissions import IsAuthorOrReadOnly
from .serializers import PostSerializer


def visible_posts(user):
    if user.is_authenticated:
        return Post.objects.filter(Q(is_published=True) | Q(author=user))
    return Post.objects.filter(is_published=True)

class PostListView(generics.ListCreateAPIView):
    serializer_class = PostSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def get_queryset(self):
        queryset = visible_posts(self.request.user)
        language = self.request.query_params.get("language")
        if language:
            queryset = queryset.filter(language=language)
        return queryset

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)


class PostDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = PostSerializer
    lookup_field = "slug"
    permission_classes = [permissions.IsAuthenticatedOrReadOnly, IsAuthorOrReadOnly]

    def get_queryset(self):
        return visible_posts(self.request.user)