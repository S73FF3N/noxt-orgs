from django import forms

from .access import enabled_apps, members_of
from .models import APP_CHOICES, KICKER, Competition, Organization


class ParticipantField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, user):
        full = user.get_full_name()
        return f"{full} ({user.username})" if full else user.username


class CompetitionForm(forms.ModelForm):
    """A competition of ``org`` with its participants (members of the organisation)."""

    participants = ParticipantField(queryset=None, required=False, widget=forms.CheckboxSelectMultiple,
                                    label="Teilnehmer")
    leads = ParticipantField(queryset=None, required=False, widget=forms.CheckboxSelectMultiple,
                             label="Wettbewerbsleitung",
                             help_text="Teilnehmer, die Teilnehmer, Anfragen und Saisons dieses Wettbewerbs verwalten.")

    class Meta:
        model = Competition
        fields = ["name", "app", "kind", "description", "join_policy", "archived"]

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
        for name in ("app", "kind", "join_policy"):
            self.fields[name].widget.attrs.setdefault("class", "form-select")
        if self.instance.pk:
            self.fields["kind"].disabled = True  # results already depend on it
        self.fields["leads"].queryset = self.fields["participants"].queryset
        if self.instance.pk and "participants" not in self.initial:
            from .access import participants_of
            from .joining import leads_of

            self.initial["participants"] = list(participants_of(self.instance).values_list("pk", flat=True))
            self.initial["leads"] = list(leads_of(self.instance).values_list("pk", flat=True))

    def clean(self):
        cleaned = super().clean()
        name, app = cleaned.get("name"), cleaned.get("app") or self.instance.app
        if name and app and (Competition.objects.filter(organization=self.org, app=app, name__iexact=name)
                             .exclude(pk=self.instance.pk).exists()):
            self.add_error("name", "Einen Wettbewerb mit diesem Namen gibt es schon.")
        kind = cleaned.get("kind") or self.instance.kind
        if kind == Competition.TOURNAMENT and app != KICKER:
            self.add_error("kind", "Turniere gibt es nur in der Kickerliga.")
        participants = set(cleaned.get("participants") or [])
        if any(lead not in participants for lead in cleaned.get("leads") or []):
            self.add_error("leads", "Die Leitung muss auch teilnehmen.")
        return cleaned

    def save(self, commit=True):
        from .access import set_participants

        competition = super().save(commit=False)
        competition.organization = self.org
        competition.save()
        set_participants(competition, self.cleaned_data["participants"])
        from .joining import set_leads

        set_leads(competition, self.cleaned_data["leads"])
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


class ParticipantsForm(forms.Form):
    """For competition leads: who takes part (the leads stay)."""

    participants = ParticipantField(queryset=None, required=False, widget=forms.CheckboxSelectMultiple,
                                    label="Teilnehmer")

    def __init__(self, *args, competition, **kwargs):
        from .access import participants_of

        super().__init__(*args, **kwargs)
        self.competition = competition
        self.fields["participants"].queryset = members_of(competition.organization).order_by("username")
        if not self.is_bound:
            self.initial["participants"] = list(participants_of(competition).values_list("pk", flat=True))

    def clean_participants(self):
        from .joining import leads_of

        chosen = set(self.cleaned_data["participants"])
        missing = [u for u in leads_of(self.competition) if u not in chosen]
        if missing:
            raise forms.ValidationError("Die Leitung bleibt Teilnehmer; sie ändert der Admin der Organisation.")
        return chosen


class LinkForm(forms.Form):
    days = forms.IntegerField(label="Gültig (Tage)", min_value=1, max_value=90, initial=14,
                              widget=forms.NumberInput(attrs={"class": "form-control"}))
    max_uses = forms.IntegerField(label="Höchstens (Personen)", min_value=1, max_value=500, required=False,
                                  help_text="Leer: unbegrenzt.", widget=forms.NumberInput(attrs={"class": "form-control"}))
    competitions = forms.ModelMultipleChoiceField(queryset=Competition.objects.none(), required=False,
                                                  widget=forms.CheckboxSelectMultiple, label="Gleich teilnehmen an")

    def __init__(self, *args, org, **kwargs):
        super().__init__(*args, **kwargs)
        apps = dict(APP_CHOICES)
        field = self.fields["competitions"]
        field.queryset = Competition.objects.filter(organization=org, archived=False).order_by("app", "name")
        field.label_from_instance = lambda c: f"{c.name} ({apps.get(c.app, c.app)})"


class BrandingForm(forms.ModelForm):
    class Meta:
        model = Organization
        fields = ["short_name", "logo", "primary_color", "accent_color"]
        widgets = {"primary_color": forms.TextInput(attrs={"placeholder": "#22c55e"}),
                   "accent_color": forms.TextInput(attrs={"placeholder": "#facc15"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["short_name"].widget.attrs.setdefault("class", "form-control")
        self.fields["logo"].widget.attrs.setdefault("class", "form-control")
        for name in ("primary_color", "accent_color"):
            self.fields[name].widget.attrs.setdefault("class", "form-control")

    def clean_logo(self):
        logo = self.cleaned_data.get("logo")
        if logo and getattr(logo, "size", 0) > 1024 * 1024:
            raise forms.ValidationError("Das Logo darf höchstens 1 MB groß sein.")
        return logo
