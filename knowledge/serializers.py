from rest_framework import serializers
from .search import METHODS

class SearchInput(serializers.Serializer):
    q=serializers.CharField(max_length=300,trim_whitespace=True)
    method=serializers.ChoiceField(choices=list(METHODS),default="vector")
    k=serializers.IntegerField(min_value=1,max_value=20,default=5)

class AskInput(serializers.Serializer):
    question=serializers.CharField(max_length=500,trim_whitespace=True)
