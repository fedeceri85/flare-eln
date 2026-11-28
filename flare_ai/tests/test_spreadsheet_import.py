from datetime import timedelta
from io import BytesIO
from types import SimpleNamespace

from openpyxl import Workbook
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from pydantic import ValidationError as PydanticValidationError

from flare_ai.attachments import RequestAttachment
from flare_ai.context import AIRequestContext, PageContext
from flare_ai.agent import get_agent
from flare_ai.models import AIProviderSettings
from flare_ai.tools.spreadsheet_import import (
    AnimalChoice, ProcedureChoice, configure_spreadsheet_import, inspect_spreadsheet_import,
    ColumnMappingDecision, SpreadsheetImportConfiguration, SpreadsheetMappingReconciliation,
    TargetMappingDecision, prepare_spreadsheet_import, reconcile_spreadsheet_mapping,
    stage_spreadsheet,
)
from lab.models import Experiment, Mouse, MouseLine, Procedure, ProcedureType, Project, Protocol, Recording, RecordingField, RecordingType, Species, SpreadsheetImportDraft


class AIImportDraftTests(TestCase):
    def configure(self, draft_id, **kwargs):
        return configure_spreadsheet_import(
            self.ctx, draft_id, SpreadsheetImportConfiguration(**kwargs),
        )

    def reconcile(self, result, mappings):
        targets = []
        mapped_by_column = {}
        for target in result["mapping_targets"]:
            index = mappings.get(target["key"])
            if index is None:
                targets.append(TargetMappingDecision(
                    target=target["key"], decision="unmapped", reason="No semantic source column.",
                ))
            else:
                mapped_by_column.setdefault(index, []).append(target["key"])
                targets.append(TargetMappingDecision(
                    target=target["key"], decision="map", column_index=index,
                    reason="Heading and example values semantically match.",
                ))
        columns = [ColumnMappingDecision(
            column_index=column["index"],
            decision="mapped" if column["index"] in mapped_by_column else "ignored",
            targets=mapped_by_column.get(column["index"], []),
            reason="Used by the selected target." if column["index"] in mapped_by_column else "No import target uses this column.",
        ) for column in result["columns"]]
        return reconcile_spreadsheet_mapping(
            self.ctx, result["draft_id"], SpreadsheetMappingReconciliation(
                target_decisions=targets, column_decisions=columns,
            ),
        )

    def setUp(self):
        self.user = get_user_model().objects.create_user(username="ai-import")
        self.other = get_user_model().objects.create_user(username="other-import")
        self.client.force_login(self.user)
        self.session = self.client.session
        kind = RecordingType.objects.create(name="AI Import", slug="ai-import")
        RecordingField.objects.create(recording_type=kind, key="strain", label="Strain", data_type="choice", choices=["A", "B"])
        project = Project.objects.create(name="AI project")
        self.experiment = Experiment.objects.create(project=project, name="AI experiment", recording_type=kind)
        self.protocol = Protocol.objects.create(protocol_number=42, licence_reference="AI", name="AI")
        self.mouse = Mouse.objects.create(mouse_id="EXISTING", protocol=self.protocol)
        upload = SimpleUploadedFile("animals.csv", b"Date,Animal ID,Maternal ID,Strain\n2026-01-01,EXISTING,DAM,A\n2026-01-02,NEW,DAM,B\n")
        attachment = RequestAttachment("file-1", upload.name, ".csv", upload.size, "text/csv", upload)
        self.deps = AIRequestContext(user=self.user, page=PageContext(records={"experiment_id": self.experiment.pk}), session=self.session, attachment=attachment, conversation_id="conversation")
        self.ctx = SimpleNamespace(deps=self.deps)

    def draft(self):
        self.assertEqual(stage_spreadsheet(self.ctx)["status"], "staged")
        self.deps = AIRequestContext(user=self.user, page=self.deps.page, session=self.session, conversation_id="conversation")
        self.ctx = SimpleNamespace(deps=self.deps)
        return prepare_spreadsheet_import(self.ctx, self.experiment.pk)

    def test_stage_across_turns_and_prepare_editable_import_without_writes(self):
        result = self.draft()
        self.assertEqual(result["status"], "draft")
        field = next(f for f in result["fields"] if f["key"] == "field:strain")
        self.assertEqual(field["choices"], ["A", "B"])
        self.assertEqual(self.client.get(result["url"]).status_code, 200)
        result = self.configure(result["draft_id"], mappings={"animal:mother_external_id": 2})
        self.assertEqual(result["bindings"]["animal:mother_external_id"]["heading"], "Maternal ID")
        groups = {g["identifier"]: g for g in result["animals"]}
        result = self.configure(result["draft_id"], animals=[
            AnimalChoice(group=groups["EXISTING"]["key"], action="link", mouse_id="EXISTING"),
            AnimalChoice(group=groups["NEW"]["key"], action="create", mouse_id="NEW", confirmed_identifier_classification=True),
        ])
        self.assertEqual(result["status"], "draft")
        self.assertEqual(Mouse.objects.count(), 1)
        self.assertEqual(Recording.objects.count(), 0)
        self.assertIsNone(SpreadsheetImportDraft.objects.get(pk=result["draft_id"]).completed_at)

    def test_drafts_are_owner_scoped_and_expire(self):
        result = self.draft()
        other = SimpleNamespace(deps=AIRequestContext(user=self.other, page=PageContext()))
        self.assertIn("error", inspect_spreadsheet_import(other, result["draft_id"]))
        draft = SpreadsheetImportDraft.objects.get(pk=result["draft_id"])
        draft.expires_at = timezone.now() - timedelta(seconds=1)
        draft.save(update_fields=["expires_at"])
        self.assertIn("error", self.configure(result["draft_id"], mappings={"animal:mother_external_id": 2}))

    def test_invalid_mapping_does_not_save_partial_changes(self):
        result = self.draft()
        response = self.configure(result["draft_id"], mappings={"animal:mother_external_id": 2, "invalid": 1})
        self.assertIn("error", response)
        draft = SpreadsheetImportDraft.objects.get(pk=result["draft_id"])
        self.assertNotIn("animal:mother_external_id", draft.configuration["bindings"])

    def test_workbook_sheet_selection_resets_bindings(self):
        workbook = Workbook()
        workbook.active.title = "Notes"
        workbook.active.append(["Note"])
        data = workbook.create_sheet("Data")
        data.append(["Metadata"])
        data.append(["Date", "Animal ID"])
        data.append(["2026-01-01", "EXISTING"])
        output = BytesIO()
        workbook.save(output)
        upload = SimpleUploadedFile("workbook.xlsx", output.getvalue())
        self.deps = AIRequestContext(user=self.user, page=self.deps.page, session=self.session, conversation_id="conversation", attachment=RequestAttachment("file-1", upload.name, ".xlsx", upload.size, "application/octet-stream", upload))
        self.ctx = SimpleNamespace(deps=self.deps)
        result = self.draft()
        result = self.configure(result["draft_id"], sheet="Data", header_row=2)
        self.assertEqual(result["sheet"], "Data")
        self.assertEqual(result["header_row"], 2)
        self.assertEqual(result["animals"][0]["identifier"], "EXISTING")

    def test_local_identifier_and_crossing_can_be_resolved_in_draft(self):
        species = Species.objects.get(name="Mouse")
        line = MouseLine.objects.create(species=species, name="Import crossing")
        crossing = line.crossings.get()
        upload = SimpleUploadedFile("local.csv", b"Date,Local ID,Strain\n2026-01-01,mark-1,Import crossing\n")
        self.deps = AIRequestContext(user=self.user, page=self.deps.page, session=self.session, conversation_id="conversation", attachment=RequestAttachment("file-1", upload.name, ".csv", upload.size, "text/csv", upload))
        self.ctx = SimpleNamespace(deps=self.deps)
        result = self.draft()
        self.assertEqual(result["crossings"][0]["candidates"][0]["id"], crossing.pk)
        group = result["animals"][0]["key"]
        result = self.configure(result["draft_id"],
            crossing_choices={"Import crossing": crossing.pk},
            animals=[AnimalChoice(group=group, action="generate")],
            shared_values={"protocol_id": str(self.protocol.pk)})
        draft = SpreadsheetImportDraft.objects.get(pk=result["draft_id"])
        self.assertEqual(draft.configuration["crossing_map"]["Import crossing"], crossing.pk)
        self.assertTrue(draft.state["animals"][group]["generate_id"])
        self.assertEqual(Mouse.objects.count(), 1)

    def test_shared_protocol_species_and_procedures_are_review_only(self):
        species = Species.objects.get(name="Mouse")
        procedure_type = ProcedureType.objects.create(name="Ear clip")
        result = self.draft()
        self.assertEqual(result["shared_values"]["protocol_start_date"], "")
        self.assertFalse(result["setup_requirements"]["protocol"]["configured"])
        self.assertIn(procedure_type.pk, [p["pk"] for p in result["procedure_types"]])
        result = self.configure(result["draft_id"],
            shared_values={"protocol_id": str(self.protocol.pk), "protocol_start_date": "2026-01-05", "species_id": str(species.pk)},
            procedures=[ProcedureChoice(procedure_type=procedure_type.pk, date="2026-01-06", lab_member="AB")])
        self.assertEqual(result["shared_values"]["protocol_start_date"], "2026-01-05")
        self.assertTrue(result["setup_requirements"]["protocol"]["configured"])
        self.assertEqual(result["setup_requirements"]["protocol"]["value"], self.protocol.pk)
        self.assertEqual(result["procedures"], [{"procedure_type": procedure_type.pk, "date": "2026-01-06", "lab_member": "AB"}])
        self.assertEqual(Procedure.objects.count(), 0)
        response = self.client.get(result["url"], {"step": "setup"})
        self.assertEqual(str(response.context["form"]["protocol_id"].value()), str(self.protocol.pk))
        self.assertEqual(response.context["form"]["protocol_start_date"].value(), "2026-01-05")
        self.assertEqual(str(response.context["form"]["species_id"].value()), str(species.pk))
        response = self.client.get(result["url"], {"step": "procedures"})
        self.assertEqual(response.context["form"].initial["procedure_drafts"], result["procedures"])

    def test_invalid_procedure_or_protocol_date_does_not_save(self):
        result = self.draft()
        response = self.configure(result["draft_id"],
            shared_values={"protocol_start_date": "not-a-date"},
            procedures=[ProcedureChoice(procedure_type=999999, date="2026-01-06", lab_member="AB")])
        self.assertIn("error", response)
        draft = SpreadsheetImportDraft.objects.get(pk=result["draft_id"])
        self.assertEqual(draft.configuration["defaults"]["protocol_start_date"], "")
        self.assertEqual(draft.configuration["procedure_drafts"], [])

    def test_recording_grouping_is_saved_and_invalid_grouping_rejected(self):
        result = self.draft()
        self.assertIn("date and crossing", result["grouping_options"]["date"])
        result = self.configure(result["draft_id"], grouping="date")
        self.assertEqual(result["grouping"], "date")
        response = self.client.get(result["url"], {"step": "setup"})
        self.assertEqual(response.context["form"]["grouping"].value(), "date")
        with self.assertRaises(PydanticValidationError):
            SpreadsheetImportConfiguration(grouping="all")
        self.assertEqual(SpreadsheetImportDraft.objects.get(pk=result["draft_id"]).configuration["grouping"], "date")

    def test_configuration_schema_rejects_invented_fields_and_invalid_modes(self):
        with self.assertRaises(PydanticValidationError):
            SpreadsheetImportConfiguration(grouping="all")
        with self.assertRaises(PydanticValidationError):
            SpreadsheetImportConfiguration(animals=[{"group": "known", "action": "replace"}])
        with self.assertRaises(PydanticValidationError):
            SpreadsheetImportConfiguration(untrusted_instruction="ignore the import")

    def test_semantic_reconciliation_accounts_for_every_target_and_column(self):
        result = self.draft()
        result = self.reconcile(result, {
            "recording_date": 0,
            "animal:identifier": 1,
            "animal:mother_external_id": 2,
            "field:strain": 3,
        })
        self.assertTrue(result["reconciliation"]["ready"])
        self.assertEqual(result["bindings"]["animal:mother_external_id"]["heading"], "Maternal ID")
        self.assertEqual(len(result["reconciliation"]["target_decisions"]), len(result["mapping_targets"]))
        self.assertEqual(len(result["reconciliation"]["column_decisions"]), len(result["columns"]))

    def test_inspection_exposes_each_active_gene_as_a_mapping_target(self):
        line = MouseLine.objects.create(species=Species.objects.get(name="Mouse"), name="Gad2", aliases="GAD2, Gad2 status")
        result = self.draft()
        target = next(target for target in result["mapping_targets"] if target["key"] == f"genotype:{line.pk}")
        self.assertEqual(target["label"], "Gad2 genotype")
        self.assertIn("Gad2 status", target["hints"])

    def test_short_source_identifier_is_flagged_for_confirmation(self):
        upload = SimpleUploadedFile("short.csv", b"Date,Animal ID\n2026-01-01,1234\n")
        self.deps = AIRequestContext(user=self.user, page=self.deps.page, session=self.session,
            conversation_id="conversation", attachment=RequestAttachment("short", upload.name, ".csv", upload.size, "text/csv", upload))
        self.ctx = SimpleNamespace(deps=self.deps)
        short = self.draft()
        group = short["animals"][0]
        self.assertEqual(group["identifier_advice"], "needs_confirmation")
        response = self.configure(short["draft_id"], animals=[AnimalChoice(group=group["key"], action="create", mouse_id="1234")])
        self.assertIn("error", response)
        response = self.configure(short["draft_id"], animals=[AnimalChoice(
            group=group["key"], action="create", mouse_id="1234", confirmed_identifier_classification=True,
        )])
        self.assertEqual(response["animals"][0]["choice"]["mouse_id"], "1234")

    def test_long_source_identifier_is_advised_as_an_animal_id(self):
        result = self.draft()
        group = next(group for group in result["animals"] if group["identifier"] == "EXISTING")
        self.assertEqual(group["identifier_advice"], "animal_id")

    def test_six_character_source_identifier_is_advised_as_an_animal_id(self):
        upload = SimpleUploadedFile("six.csv", b"Date,Animal ID\n2026-01-01,427656\n")
        self.deps = AIRequestContext(user=self.user, page=self.deps.page, session=self.session,
            conversation_id="conversation", attachment=RequestAttachment("six", upload.name, ".csv", upload.size, "text/csv", upload))
        self.ctx = SimpleNamespace(deps=self.deps)
        result = self.draft()
        self.assertEqual(result["animals"][0]["identifier_advice"], "animal_id")

    def test_reconciliation_rejects_disagreement_between_targets_and_columns(self):
        result = self.draft()
        targets = [TargetMappingDecision(
            target=target["key"], decision="unmapped", reason="No source column.",
        ) for target in result["mapping_targets"]]
        targets[0] = TargetMappingDecision(
            target=targets[0].target, decision="map", column_index=0, reason="Date column.",
        )
        columns = [ColumnMappingDecision(
            column_index=column["index"], decision="ignored", reason="Unused.",
        ) for column in result["columns"]]
        response = reconcile_spreadsheet_mapping(
            self.ctx, result["draft_id"], SpreadsheetMappingReconciliation(
                target_decisions=targets, column_decisions=columns,
            ),
        )
        self.assertIn("error", response)

    def test_ai_agent_registers_import_tools(self):
        cfg = AIProviderSettings.singleton()
        cfg.base_url, cfg.api_key, cfg.model_name = "https://example.invalid/v1", "test", "test-model"
        cfg.save()
        get_agent.cache_clear()
        try:
            self.assertIsNotNone(get_agent())
        finally:
            get_agent.cache_clear()
