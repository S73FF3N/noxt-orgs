from django import forms

from .access import enabled_apps, members_of
from .models import APP_CHOICES, Competition


class ParticipantField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, user):
        full = user.get_full_name()
        return f"{full} ({user.username})" if full else user.username


class CompetitionForm(forms.ModelForm):
    """A competition of ``org`` with its participants (members of the organisation)."""

    participants = ParticipantField(queryset=None, required=False, widget=forms.CheckboxSelectMultiple,
                                    label="Teilnehmer")

    class Meta:
        model = Competition
        fields = ["name", "app", "description", "archived"]

    def __init__(self, *args, org, **kwargs):
        super().__init__(*args, **kwargs)
        self.org = org
        apps = enabled_apps(org)
        self.fields["app"].choices = [(key, label) for key, label in APP_CHOICES if key in apps]
        if self.instance.pk:
            self.fields["app"].disabled = True  # its results and seasons belong to that app
        self.fields["participants"].queryset = members_of(org).order_by("username")
        for name in ("name", "description"):
            self.fields[name].widget.attrs.setdefault("class", "form-control")
        self.fields["app"].widget.attrs.setdefault("class", "form-select")
        if self.instance.pk and "participants" not in self.initial:
            from .access import participants_of

            self.initial["participants"] = list(participants_of(self.instance).values_list("pk", flat=True))

    def clean(self):
        cleaned = super().clean()
        name, app = cleaned.get("name"), cleaned.get("app") or self.instance.app
        if name and app and (Competition.objects.filter(organization=self.org, app=app, name__iexact=name)
                             .exclude(pk=self.instance.pk).exists()):
            self.add_error("name", "Einen Wettbewerb mit diesem Namen gibt es schon.")
        return cleaned

    def save(self, commit=True):
        from .access import set_participants

        competition = super().save(commit=False)
        competition.organization = self.org
        competition.save()
        set_participants(competition, self.cleaned_data["participants"])
        return competition


class InviteForm(forms.Form):
    """E-mail addresses (one or more) and the competitions the invited people join."""

    MAX = 20

    emails = forms.CharField(label="E-Mail-Adressen", widget=forms.Textarea(attrs={"rows": 3, "class": "form-control"}),
                             help_text="Eine oder mehrere, getrennt durch Zeilenumbruch, Komma oder Leerzeichen.")
    competitions = forms.ModelMultipleChoiceField(queryset=Competition.objects.none(), required=False,
                                                  widget=forms.CheckboxSelectMultiple, label="Wettbewerbe")

    def __init__(self, *args, org, **kwargs):
        super().__init__(*args, **kwargs)
        self.org = org
        apps = dict(APP_CHOICES)
        field = self.fields["competitions"]
        field.queryset = Competition.objects.filter(organization=org, archived=False).order_by("app", "name")
        field.label_from_instance = lambda c: f"{c.name} ({apps.get(c.app, c.app)})"

    def clean_emails(self):
        import re

        from django.core.validators import validate_email

        found = []
        for part in re.split(r"[\s,;]+", self.cleaned_data["emails"]):
            part = part.strip().lower()
            if not part:
                continue
            try:
                validate_email(part)
            except forms.ValidationError:
                raise forms.ValidationError(f"„{part}“ ist keine gültige E-Mail-Adresse.")
            if part not in found:
                found.append(part)
        if not found:
            raise forms.ValidationError("Bitte mindestens eine Adresse angeben.")
        if len(found) > self.MAX:
            raise forms.ValidationError(f"Höchstens {self.MAX} Adressen auf einmal.")
        return found
