from django import forms
from django.utils.translation import gettext_lazy as _

from apps.accounts.forms import MultilineCharField
from apps.tickets.models import Ticket

DESCRIPTION_ROWS = 5


class TicketForm(forms.ModelForm):
    class Meta:
        model = Ticket
        fields = ("kind", "hardcore", "emulator", "description")
        field_classes = {"description": MultilineCharField}
        labels = {"hardcore": _("I was playing in hardcore mode")}
        help_texts = {
            "emulator": _("The emulator and its version, e.g. DuckStation 0.1-9226."),
            "description": _(
                "What you did, what you expected and what happened. Mention where in the game, "
                "so the author can reproduce it."
            ),
        }
        widgets = {"description": forms.Textarea(attrs={"rows": DESCRIPTION_ROWS})}


class TicketStateForm(forms.Form):
    state = forms.ChoiceField(choices=Ticket.State.choices)
