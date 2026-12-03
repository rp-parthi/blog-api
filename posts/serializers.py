from rest_framework import serializers
from .models import Post, Tag

class PostSerializer(serializers.ModelSerializer):
    author = serializers.ReadOnlyField(source="author.username")
    tags = serializers.SlugRelatedField(
        many=True,
        slug_field="slug",
        queryset=Tag.objects.all(),
        required=False,
    )

    class Meta:
        model = Post
        fields = ["id", "title", "author", "body", "created_at", "language", "is_published", "slug", "tags", "excerpt"]

    def validate_slug(self, value):
        if self.instance is not None and value != self.instance.slug:
            raise serializers.ValidationError("The slug cannot be changed after creation.")
        return value