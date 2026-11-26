from django import forms

class SearchForm(forms.Form):
    q=forms.CharField(label="Қызметті іздеу",max_length=300,strip=True,widget=forms.TextInput(attrs={"placeholder":"Мысалы: жүректің жұмысын тексеру","autocomplete":"off"}))

class AskForm(forms.Form):
    question=forms.CharField(label="Сұрағыңыз",max_length=500,strip=True,widget=forms.Textarea(attrs={"rows":3,"placeholder":"Мысалы: қабылдауға қандай құжат керек?","maxlength":500}))
