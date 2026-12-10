from datetime import date, timedelta
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinLengthValidator, RegexValidator
from django.db import models
from django.db.models.functions import Lower, Trim
from django.utils import timezone
from django.utils.text import slugify

from .user_display import random_user_colour, user_display_name


ANIMAL_ID_MIN_LENGTH = 3
ANIMAL_ID_MIN_LENGTH_MESSAGE = "Animal IDs must contain at least 3 characters."


def import_draft_expiry():
    return timezone.now() + timedelta(hours=24)


class SpreadsheetImportDraft(models.Model):
    """Reusable mapping rules and file-specific state deliberately live apart."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    experiment = models.ForeignKey("Experiment", on_delete=models.CASCADE)
    filename = models.CharField(max_length=255)
    source = models.JSONField(default=list)
    configuration = models.JSONField(default=dict)
    state = models.JSONField(default=dict)
    expires_at = models.DateTimeField(default=import_draft_expiry, db_index=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class SpreadsheetImportTemplate(models.Model):
    """Shared column associations, independent of any uploaded file or draft."""

    recording_type = models.ForeignKey("RecordingType", on_delete=models.CASCADE, related_name="import_templates")
    name = models.CharField(max_length=200)
    mapping = models.JSONField(default=dict)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["recording_type__name", "name", "pk"]
        constraints = [
            models.UniqueConstraint(
                models.F("recording_type"), Lower(Trim("name")),
                name="unique_import_template_type_name",
            ),
        ]

    def save(self, *args, **kwargs):
        self.name = self.name.strip()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

MAX_SEVERITY_CHOICES = [
    ("Non-recovery", "Non-recovery"),
    ("Mild", "Mild"),
    ("Moderate", "Moderate"),
    ("Severe", "Severe"),
    ]
SEVERITY_RANK = {
            "Non-recovery": 0,
            "Mild": 1,
            "Moderate": 2,
            "Severe": 3,
        }


def format_postnatal_age(age_days):
    """Format a validated age without making the stored data mouse-specific."""
    return f"P{age_days}" if age_days is not None and age_days >= 0 else None


class ProjectLicence(models.Model):
    """A regulatory project licence (PPL). Protocols belong to one licence,
    or to none when they apply to every licence."""

    reference = models.CharField(max_length=100, unique=True)
    title = models.CharField(max_length=200, blank=True)
    manager = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="managed_licences",
        help_text="The lab manager responsible for this licence.",
    )
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="project_licences",
        help_text="People who work under this licence and can add or change its animals.",
    )
    expiry_date = models.DateField(null=True, blank=True)
    active = models.BooleanField(
        default=True,
        help_text="Inactive licences keep their animals and history but are read-only.",
    )

    class Meta:
        ordering = ["reference"]
        verbose_name = "Project licence"
        verbose_name_plural = "Project licences"

    def __str__(self):
        return self.reference

    def clean(self):
        super().clean()
        self.reference = (self.reference or "").strip()

    @property
    def is_current(self):
        return self.active and (
            self.expiry_date is None or self.expiry_date >= timezone.localdate()
        )


class ProtocolManager(models.Manager):
    def create(self, **kwargs):
        # Convenience for code and tests that name the licence by reference.
        if "licence_reference" in kwargs:
            reference = (kwargs.pop("licence_reference") or "").strip()
            kwargs["licence"] = (
                ProjectLicence.objects.get_or_create(reference=reference)[0]
                if reference else None
            )
        return super().create(**kwargs)


class Protocol(models.Model):
    protocol_id = models.AutoField(primary_key=True)
    protocol_number = models.IntegerField()
    # No licence means the protocol is listed under every licence. Only
    # protocols without regulated procedures may have no licence.
    licence = models.ForeignKey(
        ProjectLicence,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="protocols",
        help_text="Leave empty for a protocol without regulated procedures that applies to every licence.",
    )
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    allows_regulated_procedures = models.BooleanField(
        default=True,
        verbose_name="Allows regulated procedures",
    )

    max_severity = models.CharField(
        max_length=15,
        choices=MAX_SEVERITY_CHOICES,
        blank=True,
    )

    objects = ProtocolManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["licence", "protocol_number"],
                name="unique_protocol_number_per_licence",
            ),
        ]

    def __str__(self):
        return f"{self.name}"

    @property
    def licence_reference(self):
        return self.licence.reference if self.licence_id else ""

    @property
    def is_licence_independent(self):
        return self.licence_id is None

    @property
    def licence_label(self):
        return self.licence_reference or "Any licence"

    def clean(self):
        super().clean()
        if self.is_licence_independent and self.allows_regulated_procedures:
            raise ValidationError({
                "licence": (
                    "Choose a licence. Only protocols that do not allow "
                    "regulated procedures can apply to every licence."
                ),
            })
        if self.protocol_number is None:
            return
        # Licence-independent protocols share each licence's protocol number
        # space on the procedure page, so the numbers must not collide.
        others = type(self).objects.filter(protocol_number=self.protocol_number).exclude(pk=self.pk)
        if not self.is_licence_independent:
            others = others.filter(licence__isnull=True)
        if others.exists():
            raise ValidationError({
                "protocol_number": (
                    "Another protocol already uses this number. Protocols that apply "
                    "to every licence need a number no licence uses."
                    if self.is_licence_independent else
                    "A protocol that applies to every licence already uses this number."
                ),
            })


DEFAULT_SPECIES_NAME = "Mouse"
MAX_CROSSING_LINES = 5


class GenotypeCategory(models.Model):
    code = models.SlugField(max_length=20, unique=True)
    label = models.CharField(max_length=50, unique=True)
    position = models.PositiveIntegerField(default=0)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["position", "label"]
        verbose_name_plural = "Genotype categories"

    def __str__(self):
        return self.label

    def clean(self):
        super().clean()
        if self.pk:
            original = type(self).objects.get(pk=self.pk)
            if self.code != original.code:
                raise ValidationError({"code": "Stored category codes cannot be changed."})
        if self.code == "unknown" and not self.active:
            raise ValidationError({"active": "Unknown must remain available as the default."})


def genotype_category_choices(include_codes=()):
    return list(
        GenotypeCategory.objects.filter(
            models.Q(active=True) | models.Q(code__in=include_codes)
        ).values_list("code", "label")
    )


def genotype_category_labels():
    return dict(GenotypeCategory.objects.values_list("code", "label"))


class Species(models.Model):
    species_id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=100, unique=True)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Species"
        verbose_name_plural = "Species"

    def __str__(self):
        return self.name


class MouseLine(models.Model):
    mouse_line_id = models.AutoField(primary_key=True)
    species = models.ForeignKey(
        Species,
        on_delete=models.PROTECT,
        related_name="lines",
    )
    name = models.CharField(max_length=200)
    aliases = models.TextField(blank=True, default="")
    is_wild_type = models.BooleanField(default=False)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["species__name", "name"]
        constraints = [
            models.UniqueConstraint(
                "species",
                Lower("name"),
                name="unique_mouse_line_name_per_species",
            ),
        ]

    def __str__(self):
        return f"{self.species} - {self.name}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        ensure_single_line_crossing(self)


class Crossing(models.Model):
    WT = "WT"
    SINGLE = "Single"
    MULTIPLE = "Multiple"

    crossing_id = models.AutoField(primary_key=True)
    species = models.ForeignKey(
        Species,
        on_delete=models.PROTECT,
        related_name="crossings",
    )
    display_name = models.CharField(max_length=500)
    canonical_key = models.CharField(max_length=300)
    active = models.BooleanField(default=True)
    lines = models.ManyToManyField(
        MouseLine,
        through="CrossingLine",
        related_name="crossings",
        blank=True,
    )

    class Meta:
        ordering = ["species__name", "display_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["species", "canonical_key"],
                name="unique_crossing_canonical_key_per_species",
            ),
        ]

    def __str__(self):
        return f"{self.species} - {self.display_name}"

    def ordered_lines(self):
        cache = getattr(self, "_prefetched_objects_cache", None)
        if cache is not None and "crossing_lines" in cache:
            memberships = sorted(
                cache["crossing_lines"],
                key=lambda membership: (membership.position, membership.crossing_line_id),
            )
            return [membership.line for membership in memberships]
        return [
            membership.line
            for membership in self.crossing_lines.select_related("line").order_by(
                "position", "crossing_line_id"
            )
        ]

    @property
    def inferred_crossing_type(self):
        lines = list(self.lines.all())

        if not lines or all(line.is_wild_type for line in lines):
            return self.WT

        mutant_line_count = sum(not line.is_wild_type for line in lines)

        if mutant_line_count == 1:
            return self.SINGLE

        return self.MULTIPLE


class MouseQuerySet(models.QuerySet):
    def active(self):
        return self.filter(archived_at__isnull=True)

    def archived(self):
        return self.filter(archived_at__isnull=False)


class ActiveMouseManager(models.Manager.from_queryset(MouseQuerySet)):
    def get_queryset(self):
        return super().get_queryset().active()


class Mouse(models.Model):
    date_added = models.DateField(
        default=timezone.localdate,
        null=True,
        blank=True,
        editable=False,
        verbose_name="Date added",
    )
    added_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        editable=False,
        related_name="added_mice",
        verbose_name="Added by",
    )
    archived_at = models.DateTimeField(null=True, blank=True, editable=False, db_index=True)
    mouse_id = models.CharField(
        max_length=100,
        primary_key=True,
        validators=[
            MinLengthValidator(
                ANIMAL_ID_MIN_LENGTH,
                message=ANIMAL_ID_MIN_LENGTH_MESSAGE,
            ),
        ],
    )
    mother_external_id = models.CharField(max_length=255, blank=True, default="", db_index=True)
    mother = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="maternal_offspring")
    father_external_id = models.CharField(max_length=255, blank=True, default="", db_index=True)
    father = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="paternal_offspring")
    ID_TEMPORARY = "temporary"
    ID_ASSIGNED = "assigned"
    ID_UNKNOWN = "unknown"
    ID_STATUS_CHOICES = [
        (ID_TEMPORARY, "Temporary"), (ID_ASSIGNED, "Assigned"), (ID_UNKNOWN, "Unknown"),
    ]
    id_status = models.CharField(
        max_length=10, choices=ID_STATUS_CHOICES, default=ID_UNKNOWN,
        editable=False, verbose_name="Mouse ID status",
    )
    date_of_birth = models.DateField(null=True, blank=True)
    MARKING_CHOICES = [
        ("other", "Other"), ("tattoo", "Tattoo"), ("ear_clip", "Ear clip"),
    ]
    marking_type = models.CharField(max_length=10, choices=MARKING_CHOICES, default="other", verbose_name="Local ID type")
    tattoo = models.CharField(max_length=100, blank=True, verbose_name="Local identifier")
    colour = models.CharField(max_length=100, blank=True, verbose_name="Colour")
    genotype = models.CharField(max_length=100, blank=True)
    crossing = models.CharField(max_length=100, blank=True)
    breeding_pair = models.CharField(max_length=100, blank=True)

    CROSSING_CHOICES = [
        ("WT", "Wild Type"),
        ("Single", "Single Mutation"),
        ("Multiple", "Multiple"),
    ]
    crossing_type = models.CharField(
        max_length=20,
        choices=CROSSING_CHOICES,
        blank=True,
    )
    crossing_definition = models.ForeignKey(
        Crossing,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="mice",
    )

    SEX_CHOICES = [
        ("M", "Male"),
        ("F", "Female"),
    ]

    STATUS_CHOICES = [
        ("Alive", "Alive"),
        ("Deceased", "Deceased"),
    ]
    sex = models.CharField(
        max_length=1,
        choices=SEX_CHOICES,
        blank=True,
    )
    severity = models.CharField(
        max_length=15,
        choices=MAX_SEVERITY_CHOICES,
        blank=True,
    )

    @property
    def severity_exceeded(self):
        if not self.protocol or not self.severity or not self.protocol.max_severity:
            return False

        return (
            SEVERITY_RANK.get(self.severity, 0)
            > SEVERITY_RANK.get(self.protocol.max_severity, 0)
        )
    
    notes = models.TextField(blank=True)

    objects = ActiveMouseManager()
    all_objects = MouseQuerySet.as_manager()
    status = models.CharField(
        max_length=50,
        choices=STATUS_CHOICES,
        blank=False,
        default="Alive",
    )
    protocol_start_date = models.DateField(null=True, blank=True)
    cull_date = models.DateField(null=True, blank=True)
    custom_metadata = models.JSONField(default=dict, blank=True)
    protocol = models.ForeignKey(Protocol,on_delete=models.PROTECT,null=False,blank=False,related_name="mice")

    class Meta:
        base_manager_name = "all_objects"
        default_manager_name = "objects"
        verbose_name = "Mouse"
        verbose_name_plural = "Mice"
        indexes = [
            models.Index(fields=["date_of_birth", "crossing_definition"], name="mouse_birth_crossing_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "date_of_birth",
                    "breeding_pair",
                    "crossing_definition",
                    "tattoo",
                    "marking_type",
                ],
                condition=~models.Q(tattoo="") & models.Q(id_status__in=["temporary", "unknown"]),
                name="unique_mouse_birth_pair_crossing_marking",
            ),
        ]

    def __str__(self):
            return self.mouse_id

    def age_on(self, reference_date):
        """Return completed postnatal days on a date, or None when unknown."""
        if (
            self.date_of_birth is None
            or reference_date is None
            or reference_date < self.date_of_birth
        ):
            return None

        return (reference_date - self.date_of_birth).days

    def clean(self):
        super().clean()
        if self.mother_id or self.father_id:
            from .parentage import validate_mouse_parentage
            validate_mouse_parentage(self)

    @property
    def genetics_crossing_display(self):
        if self.crossing_definition_id:
            return self.crossing_definition.display_name

        return self.crossing

    @property
    def genetics_crossing_type_display(self):
        if self.crossing_definition_id:
            labels = dict(self.CROSSING_CHOICES)
            return labels.get(
                self.crossing_definition.inferred_crossing_type,
                "",
            )

        if self.crossing_type == "Double_triple":
            return "Multiple"

        return self.get_crossing_type_display()

    def genetics_genotype_display_with_labels(self, labels):
        if not self.crossing_definition_id:
            return self.genotype

        calls_by_line = {call.mouse_line_id: call for call in self._genotype_calls()}
        genotype_calls = [
            calls_by_line[line.pk]
            for line in self.crossing_definition.ordered_lines()
            if line.pk in calls_by_line
        ]

        return "; ".join(
            f"{call.mouse_line.name}: {labels.get(call.zygosity, call.zygosity)}"
            + (" (uncertain)" if call.is_uncertain else "")
            for call in genotype_calls
        )

    def genetics_genotype_zygosity_display_with_labels(self, labels):
        """Compact zygosity-only string in crossing-line order.

        Used in the recordings table and its exports, where the crossing
        column sits alongside and the reader maps zygosity to line by
        position. Returns e.g. ``"Het; Het; Hom"`` instead of the full
        ``"Gria2: Het; GCaMP: Het; Neuro: Hom"`` form.
        """
        if not self.crossing_definition_id:
            return self.genotype

        calls_by_line = {call.mouse_line_id: call for call in self._genotype_calls()}
        values = []

        for line in self.crossing_definition.ordered_lines():
            call = calls_by_line.get(line.pk)
            if call is None:
                values.append("—")
                continue

            values.append(
                labels.get(call.zygosity, call.zygosity)
                + (" (uncertain)" if call.is_uncertain else "")
            )

        return "; ".join(values)

    def _genotype_calls(self):
        """Return this mouse's genotype calls, using the prefetch cache when
        available so rendering does not trigger a per-mouse query.

        ``select_related`` on a related manager creates a new queryset that
        bypasses ``prefetch_related`` results, so we only fall back to it when
        the calls were not prefetched.
        """
        cache = getattr(self, "_prefetched_objects_cache", None)
        if cache is not None and "genotype_calls" in cache:
            return list(cache["genotype_calls"])
        return list(self.genotype_calls.select_related("mouse_line"))

    @property
    def genetics_genotype_display(self):
        return self.genetics_genotype_display_with_labels(genotype_category_labels())

    @property
    def genetics_genotype_zygosity_display(self):
        return self.genetics_genotype_zygosity_display_with_labels(genotype_category_labels())


class CrossingLine(models.Model):
    crossing_line_id = models.AutoField(primary_key=True)
    crossing = models.ForeignKey(
        Crossing,
        on_delete=models.CASCADE,
        related_name="crossing_lines",
    )
    line = models.ForeignKey(
        MouseLine,
        on_delete=models.PROTECT,
        related_name="crossing_lines",
    )

    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["crossing", "position", "crossing_line_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["crossing", "line"],
                name="unique_line_per_crossing",
            ),
        ]

    def clean(self):
        super().clean()

        if (
            self.crossing_id
            and self.line_id
            and self.crossing.species_id != self.line.species_id
        ):
            raise ValidationError(
                "All lines in a crossing must belong to the crossing species."
            )

        if self.crossing_id:
            line_count = (
                type(self).objects
                .filter(crossing=self.crossing)
                .exclude(pk=self.pk)
                .count()
            )

            if line_count >= MAX_CROSSING_LINES:
                raise ValidationError(
                    f"A crossing can include at most {MAX_CROSSING_LINES} lines."
                )

    def __str__(self):
        return f"{self.crossing} - {self.line.name}"


class LoginEvent(models.Model):
    LOGIN = "login"
    LOGOUT = "logout"
    FAILED = "failed"

    EVENT_CHOICES = [
        (LOGIN, "Login"),
        (LOGOUT, "Logout"),
        (FAILED, "Failed login"),
    ]

    login_event_id = models.AutoField(primary_key=True)
    event_type = models.CharField(max_length=20, choices=EVENT_CHOICES)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="login_events",
    )
    username = models.CharField(max_length=150, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["-created_at"],
                name="login_event_created_at_idx",
            ),
            models.Index(
                fields=["event_type", "-created_at"],
                name="login_event_type_created_idx",
            ),
            models.Index(
                fields=["username"],
                name="login_event_username_idx",
            ),
        ]

    def __str__(self):
        return f"{self.get_event_type_display()} - {self.username or 'unknown'}"


class MouseGenotype(models.Model):
    mouse_genotype_id = models.AutoField(primary_key=True)
    mouse = models.ForeignKey(
        Mouse,
        on_delete=models.CASCADE,
        related_name="genotype_calls",
    )
    mouse_line = models.ForeignKey(
        MouseLine,
        on_delete=models.PROTECT,
        related_name="genotype_calls",
    )
    zygosity = models.CharField(
        max_length=20,
        default="unknown",
    )

    is_uncertain = models.BooleanField(default=False)

    def get_zygosity_display(self):
        label = genotype_category_labels().get(self.zygosity, self.zygosity)
        return f"{label} (uncertain)" if self.is_uncertain else label

    def clean(self):
        super().clean()
        if not GenotypeCategory.objects.filter(code=self.zygosity).exists():
            raise ValidationError({"zygosity": "Select a valid genotype category."})

    class Meta:
        ordering = ["mouse", "mouse_line__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["mouse", "mouse_line"],
                name="unique_genotype_call_per_mouse_line",
            ),
        ]

    def __str__(self):
        return (
            f"{self.mouse_id} - {self.mouse_line.name}: "
            f"{self.get_zygosity_display()}"
        )


def crossing_canonical_key(lines):
    return "|".join(
        str(line.pk)
        for line in sorted(lines, key=lambda line: line.pk)
    )


def crossing_display_name(lines):
    return " x ".join(
        line.name
        for line in lines
    )


def resolve_crossing(species, lines):
    normalized_lines = []
    seen_line_ids = set()

    for line in lines:
        if line.pk in seen_line_ids:
            continue

        seen_line_ids.add(line.pk)
        normalized_lines.append(line)

    if not normalized_lines:
        raise ValidationError("Select at least one line for the crossing.")

    if len(normalized_lines) > MAX_CROSSING_LINES:
        raise ValidationError(
            f"A crossing can include at most {MAX_CROSSING_LINES} lines."
        )

    mismatched_lines = [
        line.name
        for line in normalized_lines
        if line.species_id != species.pk
    ]

    if mismatched_lines:
        raise ValidationError(
            "All selected lines must belong to the selected species."
        )

    canonical_key = crossing_canonical_key(normalized_lines)
    crossing, created = Crossing.objects.get_or_create(
        species=species,
        canonical_key=canonical_key,
        defaults={
            "display_name": crossing_display_name(normalized_lines),
            "active": True,
        },
    )

    if created:
        CrossingLine.objects.bulk_create(
            [
                CrossingLine(crossing=crossing, line=line, position=position)
                for position, line in enumerate(normalized_lines)
            ]
        )

    return crossing, created


def ensure_single_line_crossing(line):
    crossing, created = resolve_crossing(line.species, [line])
    display_name = crossing_display_name([line])

    if crossing.display_name != display_name:
        crossing.display_name = display_name
        crossing.save(update_fields=["display_name"])

    return crossing, created


class ProcedureType(models.Model):
    procedure_type_id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=200, unique=True)
    description = models.TextField(blank=True)

    class Meta:
        verbose_name = "Procedure type"
        verbose_name_plural = "Procedure types"

    def __str__(self):
        return self.name


class ProcedureQuerySet(models.QuerySet):
    def active(self):
        return self.filter(cancelled_at__isnull=True)

    def cancelled(self):
        return self.filter(cancelled_at__isnull=False)


class ActiveProcedureManager(models.Manager.from_queryset(ProcedureQuerySet)):
    def get_queryset(self):
        return super().get_queryset().active()


class Procedure(models.Model):
    procedure_id = models.AutoField(primary_key=True)

    date = models.DateField(null=True, blank=True)
    lab_member = models.CharField(max_length=100, blank=True)
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="performed_procedures",
        verbose_name="Performed by",
    )

    mouse = models.ForeignKey(
        Mouse,
        on_delete=models.CASCADE,
        related_name="procedures",
    )

    procedure_type = models.ForeignKey(
        ProcedureType,
        on_delete=models.PROTECT,
        related_name="procedures",
    )

    notes = models.TextField(blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True, editable=False)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        editable=False,
        on_delete=models.SET_NULL,
        related_name="cancelled_procedures",
    )
    cancellation_reason = models.TextField(blank=True, editable=False)

    objects = ActiveProcedureManager()
    all_objects = ProcedureQuerySet.as_manager()

    class Meta:
        base_manager_name = "all_objects"
        default_manager_name = "objects"

    def __str__(self):
        return f"{self.mouse} - {self.procedure_type}"


SERVICES_PROJECT_NAME = "Services"
SERVICES_PROJECT_DESCRIPTION = "Lab-wide service experiments and shared records."


class Project(models.Model):
    project_id = models.AutoField(primary_key=True)

    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    lab_member = models.CharField(max_length=100, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        editable=False,
        on_delete=models.SET_NULL,
        related_name="created_projects",
    )
    # Who manages membership. Starts as the creator but can be handed over,
    # so "created_by" stays an accurate record of who made the project.
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        editable=False,
        on_delete=models.SET_NULL,
        related_name="owned_projects",
    )
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="projects",
    )

    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)

    active = models.BooleanField(default=True)
    is_service = models.BooleanField(default=False)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if self._state.adding and self.owner_id is None and self.created_by_id:
            self.owner_id = self.created_by_id
        super().save(*args, **kwargs)

    @property
    def member_names(self):
        names = [user_display_name(member) for member in self.members.all()]
        return ", ".join(sorted(names, key=str.casefold))

    @property
    def member_users(self):
        return self.members.all()


class Experiment(models.Model):
    experiment_id = models.AutoField(primary_key=True)

    project = models.ForeignKey(
        Project,
        on_delete=models.PROTECT,
        related_name="experiments",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        editable=False,
        on_delete=models.SET_NULL,
        related_name="created_experiments",
    )
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="experiments",
    )

    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    recording_type = models.ForeignKey(
        "RecordingType",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="experiments",
    )

    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    archived = models.BooleanField(default=False)

    class Meta:
        ordering = ["project", "name"]

    def __str__(self):
        return f"{self.project} - {self.name}"

    @property
    def effective_member_users(self):
        """Users with membership-derived access, excluding role-based overrides."""
        users = {}
        for user in self.project.members.all():
            users[user.pk] = user
        for user in self.members.all():
            users[user.pk] = user
        for user in (self.project.owner, self.created_by):
            if user is not None:
                users[user.pk] = user
        return sorted(users.values(), key=lambda user: user_display_name(user).casefold())

    def clean(self):
        super().clean()

        if not self.pk:
            return

        existing_recording_type_id = (
            type(self).objects
            .filter(pk=self.pk)
            .values_list("recording_type_id", flat=True)
            .first()
        )

        if existing_recording_type_id == self.recording_type_id:
            return

        if self.recordings.exists():
            raise ValidationError(
                {
                    "recording_type": (
                        "Experiment type cannot be changed after recordings "
                        "have been added."
                    ),
                }
            )


def validate_recording_field_value(
    data_type,
    value,
    choices=None,
    required=False,
    label="Value",
):
    if value is None or value == "":
        if required:
            raise ValidationError(f"{label} is required.")

        return

    if data_type == RecordingField.TEXT:
        if not isinstance(value, str):
            raise ValidationError(f"{label} must be text.")
    elif data_type == RecordingField.INTEGER:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValidationError(f"{label} must be an integer.")
    elif data_type == RecordingField.FLOAT:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValidationError(f"{label} must be a number.")
    elif data_type == RecordingField.DATE:
        if isinstance(value, date):
            return

        if not isinstance(value, str):
            raise ValidationError(f"{label} must be an ISO date string.")

        try:
            date.fromisoformat(value)
        except ValueError as exc:
            raise ValidationError(
                f"{label} must be an ISO date string."
            ) from exc
    elif data_type == RecordingField.BOOLEAN:
        if not isinstance(value, bool):
            raise ValidationError(f"{label} must be true or false.")
    elif data_type == RecordingField.CHOICE:
        if choices and value not in choices:
            raise ValidationError(f"{label} must be one of the allowed choices.")
    elif data_type in RecordingField.USER_TYPES:
        if isinstance(value, str):
            if not value.strip():
                raise ValidationError(f"{label} must contain text.")
            if len(value) > 200:
                raise ValidationError(f"{label} must be 200 characters or fewer.")
            return
        if not isinstance(value, dict):
            raise ValidationError(f"{label} must be a user or text value.")
        if set(value) - {"user_id", "text", "username"}:
            raise ValidationError(f"{label} contains unsupported user data.")
        user_id = value.get("user_id")
        text = value.get("text")
        username = value.get("username")
        if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
            raise ValidationError(f"{label} must contain a valid user ID.")
        if not isinstance(text, str) or not text.strip() or len(text) > 200:
            raise ValidationError(f"{label} must contain a text snapshot of 200 characters or fewer.")
        if not isinstance(username, str) or not username.strip() or len(username) > 150:
            raise ValidationError(f"{label} must contain a valid username snapshot.")


class RecordingType(models.Model):
    recording_type_id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=200)
    plural_name = models.CharField(max_length=200, blank=True)
    # Internal identifier, generated from the name when the type is created and
    # never changed afterwards: saved spreadsheet-import mappings refer to it.
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    active = models.BooleanField(default=True)

    hide_data_paths_in_table = models.BooleanField(default=False)
    hide_notes_in_table = models.BooleanField(default=False)
    hide_crossing_in_table = models.BooleanField(default=False)
    hide_genotype_in_table = models.BooleanField(default=False)
    show_animal_age = models.BooleanField(
        default=True,
        verbose_name="Show animal age",
        help_text=(
            "Show postnatal age in recording tables and experiment exports."
        ),
    )

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = self.unique_slug_for(self.name)
        super().save(*args, **kwargs)

    @classmethod
    def unique_slug_for(cls, name):
        """A free slug based on name: "ABR recording" -> "abr-recording", then "-2", "-3"..."""
        max_length = cls._meta.get_field("slug").max_length
        base = slugify(name)[: max_length - 4].strip("-") or "recording-type"
        slug, number = base, 2
        while cls.objects.filter(slug=slug).exists():
            slug, number = f"{base}-{number}", number + 1
        return slug

    @property
    def display_plural_name(self):
        return self.plural_name or f"{self.name}s"


class RecordingField(models.Model):
    TEXT = "text"
    INTEGER = "integer"
    FLOAT = "float"
    DATE = "date"
    BOOLEAN = "boolean"
    CHOICE = "choice"
    USER_OR_TEXT = "user_or_text"
    USER_FULLNAME_OR_TEXT = "user_fullname_or_text"
    # Field types that store either a linked user or free text. They differ only
    # in how a linked user is displayed: initials or full name.
    USER_TYPES = frozenset({USER_OR_TEXT, USER_FULLNAME_OR_TEXT})

    DATA_TYPE_CHOICES = [
        (TEXT, "Text"),
        (INTEGER, "Integer"),
        (FLOAT, "Float"),
        (DATE, "Date"),
        (BOOLEAN, "Boolean"),
        (CHOICE, "Choice"),
        (USER_OR_TEXT, "User or text"),
        (USER_FULLNAME_OR_TEXT, "User (full name) or text"),
    ]

    recording_field_id = models.AutoField(primary_key=True)
    recording_type = models.ForeignKey(
        RecordingType,
        on_delete=models.CASCADE,
        related_name="fields",
    )
    key = models.SlugField()
    label = models.CharField(max_length=200)
    data_type = models.CharField(max_length=30, choices=DATA_TYPE_CHOICES)
    required = models.BooleanField(default=False)
    choices = models.JSONField(default=list, blank=True)
    units = models.CharField(max_length=50, blank=True)
    default_value = models.JSONField(null=True, blank=True)
    active = models.BooleanField(default=True)
    display_in_table = models.BooleanField(default=True)
    filterable = models.BooleanField(default=False)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["recording_type", "order", "label"]
        constraints = [
            models.UniqueConstraint(
                fields=["recording_type", "key"],
                name="unique_recording_field_key_per_type",
            ),
        ]

    def __str__(self):
        return f"{self.recording_type} - {self.label}"

    def clean(self):
        super().clean()

        if self.default_value is not None and self.default_value != "":
            validate_recording_field_value(
                self.data_type,
                self.default_value,
                choices=self.choices,
                label="Default value",
            )

        if not self.pk:
            return

        existing_field = type(self).objects.get(pk=self.pk)
        if existing_field.key == self.key:
            return

        has_existing_values = Recording.objects.filter(
            recording_type=existing_field.recording_type,
            values__has_key=existing_field.key,
        ).exists()

        if has_existing_values:
            raise ValidationError(
                {
                    "key": (
                        "Field keys cannot be changed after recordings "
                        "contain values for that key."
                    ),
                }
            )


class Recording(models.Model):
    recording_id = models.AutoField(primary_key=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recordings",
    )
    experiment = models.ForeignKey(
        Experiment,
        on_delete=models.PROTECT,
        related_name="recordings",
    )
    mice = models.ManyToManyField(
        Mouse,
        blank=True,
        related_name="recordings",
    )
    recording_type = models.ForeignKey(
        RecordingType,
        on_delete=models.PROTECT,
        related_name="recordings",
    )
    recording_date = models.DateField()
    data_paths = models.JSONField(default=list, blank=True)
    notes = models.TextField(blank=True)
    values = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-recording_date", "recording_id"]

    def __str__(self):
        return (
            f"{self.mice_label} | "
            f"{self.recording_date} | "
            f"{self.experiment.name}"
        )

    @property
    def mice_label(self):
        if not self.pk:
            return "No mice"

        mouse_ids = [
            mouse.mouse_id
            for mouse in sorted(
                self.mice.all(),
                key=lambda mouse: mouse.mouse_id.lower(),
            )
        ]

        if not mouse_ids:
            return "No mice"

        return ", ".join(mouse_ids)

    def can_be_modified_by(self, user):
        from .access import can_modify_experiment

        return can_modify_experiment(user, self.experiment)

    def clean(self):
        super().clean()

        if not isinstance(self.data_paths, list):
            raise ValidationError(
                {"data_paths": "Recording paths must be a list."}
            )

        if any(
            not isinstance(path, str) or not path.strip()
            for path in self.data_paths
        ):
            raise ValidationError(
                {
                    "data_paths": (
                        "Recording paths must contain only non-empty strings."
                    ),
                }
            )

        if not isinstance(self.values, dict):
            raise ValidationError({"values": "Recording values must be an object."})

        if (
            self.experiment_id
            and self.recording_type_id
            and self.experiment.recording_type_id
            and self.experiment.recording_type_id != self.recording_type_id
        ):
            raise ValidationError(
                {
                    "recording_type": (
                        "Recording type must match the experiment type."
                    ),
                }
            )

        if not self.recording_type_id:
            return

        fields = list(self.recording_type.fields.all())
        field_by_key = {
            field.key: field
            for field in fields
        }
        unknown_keys = sorted(set(self.values) - set(field_by_key))

        if unknown_keys:
            raise ValidationError(
                {
                    "values": (
                        "Unknown recording field"
                        f"{'s' if len(unknown_keys) != 1 else ''}: "
                        f"{', '.join(unknown_keys)}."
                    ),
                }
            )

        errors = []
        for field in fields:
            value = self.values.get(field.key)

            try:
                validate_recording_field_value(
                    field.data_type,
                    value,
                    choices=field.choices,
                    required=field.required,
                    label=field.label,
                )
            except ValidationError as exc:
                errors.extend(exc.messages)

        if errors:
            raise ValidationError({"values": errors})


class ImageStorageLocation(models.Model):
    directory = models.CharField(max_length=1024, unique=True)

    def __str__(self):
        return self.directory


class RecordingImage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recording = models.ForeignKey(Recording, on_delete=models.CASCADE, related_name="images")
    storage_location = models.ForeignKey(ImageStorageLocation, on_delete=models.PROTECT)
    filename = models.CharField(max_length=255)
    original_name = models.CharField(max_length=255)
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    size_bytes = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["storage_location", "filename"], name="recording_image_file_idx")]


class RecordingDocument(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recording = models.ForeignKey(Recording, on_delete=models.CASCADE, related_name="documents")
    storage_location = models.ForeignKey(ImageStorageLocation, on_delete=models.PROTECT)
    filename = models.CharField(max_length=255)
    original_name = models.CharField(max_length=255)
    size_bytes = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["storage_location", "filename"], name="recording_document_file_idx")]


class SpreadsheetImportImage(models.Model):
    """Compressed shared images awaiting a reviewed spreadsheet import."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    draft = models.ForeignKey(SpreadsheetImportDraft, on_delete=models.CASCADE, related_name="shared_images")
    storage_location = models.ForeignKey(ImageStorageLocation, on_delete=models.PROTECT)
    filename = models.CharField(max_length=255)
    original_name = models.CharField(max_length=255)
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    size_bytes = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["storage_location", "filename"], name="import_image_file_idx")]


class SharedAnimalIdentity(models.Model):
    """Permanent sharing identity; a deleted Animal ID can never adopt its links."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    mouse = models.OneToOneField(
        Mouse, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="sharing_identity",
    )


class ImmutableHistoryQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise TypeError("History events are append-only.")

    def delete(self):
        raise TypeError("History events are append-only.")

    def bulk_update(self, objs, fields, batch_size=None):
        raise TypeError("History events are append-only.")


class HistoryEvent(models.Model):
    """Immutable record history; capture and presentation are separate concerns."""

    record_type = models.SlugField(max_length=50)
    record_id = models.CharField(max_length=255)
    record_label = models.CharField(max_length=255, blank=True)
    action = models.SlugField(max_length=50)
    source = models.SlugField(max_length=50)
    occurred_at = models.DateTimeField(auto_now_add=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="history_events",
    )
    actor_name = models.CharField(max_length=150, blank=True)
    before = models.JSONField(null=True, blank=True)
    after = models.JSONField(null=True, blank=True)
    changes = models.JSONField(default=dict, blank=True)
    reason = models.TextField(blank=True)
    batch_id = models.UUIDField(null=True, blank=True, db_index=True)
    animal_identities = models.ManyToManyField(
        SharedAnimalIdentity,
        blank=True,
        related_name="history_events",
    )

    objects = ImmutableHistoryQuerySet.as_manager()
    all_objects = models.Manager()

    class Meta:
        base_manager_name = "all_objects"
        default_manager_name = "objects"
        ordering = ["-occurred_at", "-pk"]
        indexes = [
            models.Index(
                fields=["record_type", "record_id", "-occurred_at"],
                name="history_record_time_idx",
            ),
            models.Index(
                fields=["actor", "-occurred_at"],
                name="history_actor_time_idx",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise TypeError("History events are append-only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise TypeError("History events are append-only.")

    def __str__(self):
        return f"{self.record_type} {self.record_id}: {self.action}"


class SharedLink(models.Model):
    ANIMALS = "m"
    RECORDING = "r"
    kind = models.CharField(max_length=1, choices=[(ANIMALS, "Animals"), (RECORDING, "Recording")])
    code = models.CharField(max_length=64, unique=True)
    lookup_key = models.CharField(max_length=64, unique=True)
    selection_key = models.CharField(max_length=64, null=True, blank=True, unique=True)
    animals = models.ManyToManyField(SharedAnimalIdentity, blank=True)
    recording = models.OneToOneField(
        Recording, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="shared_link",
    )
    animal_tab = models.CharField(max_length=24, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)


class ShareCodeCounter(models.Model):
    """Allocation totals include retired codes, which must never be recycled."""
    kind = models.CharField(max_length=1, primary_key=True)
    allocated = models.PositiveBigIntegerField(default=0)
    use_three_words = models.BooleanField(default=False)


class UsageEvent(models.Model):
    CODE_CREATED = "code_created"
    CODE_REUSED = "code_reused"
    CODE_ENTERED = "code_entered"
    REPORT_EXPORTED = "report_exported"
    AI_PROMPT = "ai_prompt"
    EVENT_CHOICES = [
        (CODE_CREATED, "Code generated"),
        (CODE_REUSED, "Code reused"),
        (CODE_ENTERED, "Code entered"),
        (REPORT_EXPORTED, "Report exported"),
        (AI_PROMPT, "AI assistant used"),
    ]
    event_type = models.CharField(max_length=24, choices=EVENT_CHOICES)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    username = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    usage_date = models.DateField(null=True, blank=True, editable=False)
    target_type = models.CharField(max_length=16, choices=[("animals", "Animals"), ("recording", "Recording"), ("experiment", "Experiment"), ("assistant", "AI assistant")])
    reference = models.CharField(max_length=64, blank=True, help_text="Share code or experiment ID.")
    object_count = models.PositiveIntegerField(default=0, help_text="Number of animals or recordings.")
    format = models.CharField(max_length=4, blank=True, choices=[("pdf", "PDF"), ("xlsx", "Excel")])
    source = models.CharField(max_length=16, choices=[("sharing", "Sharing"), ("report", "Report export"), ("ai", "AI assistant")])

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [
            models.Index(fields=["event_type", "-created_at"], name="usage_type_created_idx"),
            models.Index(fields=["user", "-created_at"], name="usage_user_created_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["event_type", "user", "usage_date"],
                condition=models.Q(event_type="ai_prompt"),
                name="usage_ai_user_day_uniq",
            ),
        ]

    def __str__(self):
        return f"{self.get_event_type_display()} - {self.username}"


class WorkspaceSettings(models.Model):
    """Singleton row (id=1) holding shared workspace preferences.

    Values are configured through the admin Settings page and apply to
    every signed-in user (mirrors the ``AIProviderSettings`` singleton).
    """

    separate_animals_by_dob = models.BooleanField(
        default=False,
        verbose_name="Visually separate animals in Procedure tables by DOB",
    )

    class Meta:
        verbose_name = "Workspace Settings"
        verbose_name_plural = "Workspace Settings"
        permissions = [
            ("role_read_only", "Has the Read-only role"),
            ("role_researcher", "Has the Researcher role"),
            ("role_lab_manager", "Has the Lab Manager role"),
            ("role_administrator", "Has the Administrator role"),
            ("manage_user_access", "Can manage FLARE user access"),
            ("manage_lines_crossings", "Can manage lines and crossings"),
            ("use_services", "Can use Services"),
            ("assign_tasks", "Can assign tasks"),
        ]

    def __str__(self):
        return "Workspace Settings"

    def save(self, *args, **kwargs):
        """Force singleton: always use id=1."""
        self.id = 1
        super().save(*args, **kwargs)

    @classmethod
    def singleton(cls):
        instance, _ = cls.objects.get_or_create(id=1)
        return instance


class UserAppearance(models.Model):
    """Small presentation-only extension of Django's built-in user model."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="appearance",
    )
    colour = models.CharField(
        max_length=7,
        default=random_user_colour,
        validators=[RegexValidator(r"^#[0-9a-fA-F]{6}$", "Choose a valid colour.")],
        verbose_name="User tag colour",
    )

    def __str__(self):
        return f"{self.user.get_username()} appearance"


class Task(models.Model):
    """Work on the Needs attention page for one or more people.

    A task assigned from a problem group keeps the check and its animals, and
    closes by itself once none of them breaks that rule (see lab/tasks.py). A
    free-text task has no check and stays open until dismissed. Only someone
    who can assign tasks (lab/access.py) creates or dismisses tasks.
    """

    FIXED = "fixed"
    DISMISSED = "dismissed"
    CLOSE_REASONS = [(FIXED, "Fixed"), (DISMISSED, "Dismissed")]

    title = models.CharField(max_length=200)
    note = models.TextField(blank=True)
    check_key = models.CharField(
        max_length=40, blank=True,
        help_text="Needs attention check the task came from; blank for a free-text task.",
    )
    mice = models.ManyToManyField(Mouse, blank=True, related_name="tasks")
    people = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="tasks")
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
    )
    created_at = models.DateTimeField(default=timezone.now)
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
    )
    close_reason = models.CharField(max_length=20, choices=CLOSE_REASONS, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["closed_at"], name="lab_task_closed_idx")]

    def __str__(self):
        return self.title

    @property
    def is_open(self):
        return self.closed_at is None
