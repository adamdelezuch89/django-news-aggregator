from django import forms
from django.forms import formset_factory

class SourceFromFeedForm(forms.Form):
    """Formularz do tworzenia obiektu Source na podstawie zweryfikowanego SuggestedFeed."""
    should_create = forms.BooleanField(
        required=False, 
        initial=True,
        label="Utwórz to źródło"
    )
    name = forms.CharField(
        max_length=255,
        label="Nazwa źródła",
        widget=forms.TextInput(attrs={'class': 'vTextField', 'size': '40'})
    )
    # NOWE POLE: Dodajemy pole języka, aby było widoczne i edytowalne
    language = forms.CharField(
        max_length=10,
        label="Język (kod ISO)",
        widget=forms.TextInput(attrs={'class': 'vTextField', 'size': '5'})
    )
    field_mappings_str = forms.CharField(
        label="Mapowanie pól (JSON)",
        widget=forms.Textarea(attrs={'rows': 15})
    )
    suggested_feed_id = forms.IntegerField(widget=forms.HiddenInput())

# FormSet do obsługi wielu formularzy tworzenia źródeł na jednej stronie
SourceFromFeedFormSet = formset_factory(SourceFromFeedForm, extra=0, can_delete=False)