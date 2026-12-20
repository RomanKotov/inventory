from .models import InventoryItem
from django import forms


class CommentForm(forms.Form):
    comment = forms.CharField(required=True, widget=forms.Textarea())


class ItemForm(forms.ModelForm):
    class Meta:
        model = InventoryItem
        fields = (
            "name",
            "location",
            "inventory_number",
            "serial_number",
            "quantity"
        )
        widgets = {
            "name": forms.Textarea,
        }
