from django import forms
from django.utils.translation import gettext_lazy as _

from apps.accounts.forms import MultilineCharField
from apps.developers.models import DeveloperApplication

MESSAGE_ROWS = 6


class DeveloperApplicationForm(forms.ModelForm):
    class Meta:
        model = DeveloperApplication
        fields = ("message",)
        field_classes = {"message": MultilineCharField}
        labels = {"message": _("About you")}
        help_texts = {
            "message": _(
                "Which games you want to build sets for, and what you have done so far: "
                "achievements written here or elsewhere, memory hunting, code notes."
            )
        }
        widgets = {"message": forms.Textarea(attrs={"rows": MESSAGE_ROWS})}
