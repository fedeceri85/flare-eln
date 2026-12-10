from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from .views import parentage as parentage_views
from .views.maintenance import maintenance
from .views import project_licence as licence_views
from .views import sharing as sharing_views
from .views import tasks as task_views
from .views.animal_reports import animal_report
from .views.recording_reports import recording_report
from django.urls import path, register_converter, reverse_lazy

from . import converters, views


app_name = "lab"

register_converter(converters.MousePkConverter, "mousepk")


def protected(view):
    return login_required(view, login_url="lab:login")


urlpatterns = [
    path("projects/<int:project_pk>/experiments/<int:experiment_pk>/recordings/report/", protected(recording_report), name="recording_report"),
    path("mice/report/", protected(animal_report), name="animal_report"),
    path("s/<str:code>/", protected(sharing_views.shared_view), name="shared_view"),
    path("share/open/", protected(sharing_views.open_share_code), name="open_share_code"),
    path("share/animals/", protected(sharing_views.create_animal_share), name="create_animal_share"),
    path("share/recordings/<int:recording_pk>/", protected(sharing_views.create_recording_share), name="create_recording_share"),
    path("import-images/<uuid:image_id>/", protected(views.import_image_file), name="import_image_file"),
    path("projects/<int:project_pk>/experiments/<int:experiment_pk>/recordings/import/<uuid:draft_id>/images/", protected(views.import_shared_images), name="import_shared_images"),
    path("recording-images/<uuid:image_id>/", protected(views.recording_image_file), name="recording_image_file"),
    path("recording-documents/<uuid:document_id>/", protected(views.recording_document_file), name="recording_document_file"),
    path("projects/<int:project_pk>/experiments/<int:experiment_pk>/recordings/<int:recording_pk>/images/", protected(views.recording_images), name="recording_images"),
    path("settings/maintenance/", protected(maintenance), name="maintenance"),
    path("settings/", protected(views.settings_page), name="settings_page"),
    path("settings/user/", protected(views.user_settings), name="user_settings"),
    path("settings/project-licence/", protected(licence_views.project_licence_admin), name="project_licence_admin"),
    path("settings/project-licence/<slug:kind>/", protected(licence_views.licence_table), name="licence_table"),
    path("settings/project-licence/<slug:kind>/new/", protected(licence_views.edit_licence_item), name="add_licence_item"),
    path("settings/project-licence/<slug:kind>/<int:pk>/edit/", protected(licence_views.edit_licence_item), name="edit_licence_item"),
    path("settings/project-licence/<slug:kind>/<int:pk>/delete/", protected(licence_views.delete_licence_item), name="delete_licence_item"),
    path("settings/genotype-categories/", protected(views.genotype_categories), name="genotype_categories"),
    path("settings/genotype-categories/new/", protected(views.edit_genotype_category), name="add_genotype_category"),
    path("settings/genotype-categories/<int:pk>/edit/", protected(views.edit_genotype_category), name="edit_genotype_category"),
    path("settings/recording-types/", protected(views.recording_types), name="recording_types"),
    path("settings/recording-types/new/", protected(views.edit_recording_type), name="add_recording_type"),
    path("settings/recording-types/<int:pk>/edit/", protected(views.edit_recording_type), name="edit_recording_type"),
    path("settings/recording-types/<int:pk>/delete/", protected(views.delete_recording_type), name="delete_recording_type"),
    path("settings/recording-types/<int:pk>/fields/new/", protected(views.edit_recording_field), name="add_recording_field"),
    path("settings/recording-types/<int:pk>/fields/<int:field_pk>/edit/", protected(views.edit_recording_field), name="edit_recording_field"),
    path("settings/import-templates/", protected(views.import_templates), name="import_templates"),
    path("settings/import-templates/<int:pk>/rename/", protected(views.rename_import_template), name="rename_import_template"),
    path("settings/import-templates/<int:pk>/delete/", protected(views.delete_import_template), name="delete_import_template"),
    path("settings/visualisation/", protected(views.visualisation_settings), name="visualisation_settings"),
    path("settings/users/", protected(views.users_page), name="users_page"),
    path("settings/users/add/", protected(views.edit_user_access), name="add_user_access"),
    path("settings/users/<int:user_pk>/edit/", protected(views.edit_user_access), name="edit_user_access"),
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="lab/login.html",
            redirect_authenticated_user=True,
        ),
        name="login",
    ),
    path(
        "logout/",
        auth_views.LogoutView.as_view(),
        name="logout",
    ),
    path(
        "password/change/",
        protected(auth_views.PasswordChangeView.as_view(
            template_name="lab/password_change.html",
            success_url=reverse_lazy("lab:password_change_done"),
        )),
        name="password_change",
    ),
    path(
        "password/change/done/",
        protected(auth_views.PasswordChangeDoneView.as_view(
            template_name="lab/password_change_done.html",
        )),
        name="password_change_done",
    ),
    path(
        "",
        protected(views.home),
        name="home",
    ),
    path(
        "needs-attention/",
        protected(views.lab_checks),
        name="lab_checks",
    ),
    path("needs-attention/tasks/new/", protected(task_views.create_task), name="create_task"),
    path("needs-attention/tasks/<int:task_pk>/dismiss/", protected(task_views.dismiss_task), name="dismiss_task"),
    path(
        "reports/",
        protected(views.reports_page),
        name="reports_page",
    ),
    path(
        "procedures/",
        protected(views.procedure_page),
        name="procedure_page",
    ),
    path(
        (
            "procedures/licence/<path:licence_reference>/"
            "protocol/<int:protocol_number>/add-mouse/"
        ),
        protected(views.add_mouse),
        name="add_mouse_licence_protocol",
    ),
    path(
        (
            "procedures/licence/<path:licence_reference>/"
            "protocol/<int:protocol_number>/add-litter/"
        ),
        protected(views.add_litter),
        name="add_litter_licence_protocol",
    ),
    path(
        (
            "procedures/licence/<path:licence_reference>/"
            "protocol/<int:protocol_number>/edit-selected/"
        ),
        protected(views.edit_selected_mice),
        name="edit_selected_mice_licence_protocol",
    ),
    path(
        "procedures/licence/<path:licence_reference>/protocol/<int:protocol_number>/view-selected/",
        protected(views.view_selected_mice),
        name="view_selected_mice_licence_protocol",
    ),
    path(
        (
            "procedures/licence/<path:licence_reference>/"
            "protocol/<int:protocol_number>/delete-selected/"
        ),
        protected(views.delete_selected_mice),
        name="delete_selected_mice_licence_protocol",
    ),
    path(
        (
            "procedures/licence/<path:licence_reference>/"
            "protocol/<int:protocol_number>/"
        ),
        protected(views.procedure_page),
        name="procedure_page_licence_protocol",
    ),
    path(
        "procedures/licence/<path:licence_reference>/",
        protected(views.procedure_page),
        name="procedure_page_licence",
    ),
    path(
        "procedures/protocol/<int:protocol_number>/",
        protected(views.procedure_page),
        name="procedure_page_protocol",
    ),
    path(
        "procedures/protocol/<int:protocol_number>/add-mouse/",
        protected(views.add_mouse),
        name="add_mouse",
    ),
    path(
        "procedures/protocol/<int:protocol_number>/add-litter/",
        protected(views.add_litter),
        name="add_litter",
    ),
    path(
        "procedures/protocol/<int:protocol_number>/edit-selected/",
        protected(views.edit_selected_mice),
        name="edit_selected_mice",
    ),
    path(
        "procedures/protocol/<int:protocol_number>/delete-selected/",
        protected(views.delete_selected_mice),
        name="delete_selected_mice",
    ),
    path(
        "procedures/mouse-id-preview/",
        protected(views.mouse_id_preview),
        name="mouse_id_preview",
    ),
    path(
        "lines-crossings/",
        protected(views.lines_crossings_page),
        name="lines_crossings_page",
    ),
    path(
        "lines-crossings/add-lines/",
        protected(views.catalogue_form_page),
        {"action": "add_lines"},
        name="catalogue_add_lines",
    ),
    path(
        "lines-crossings/create-crossing/",
        protected(views.catalogue_form_page),
        {"action": "create_crossing"},
        name="catalogue_create_crossing",
    ),
    path(
        "lines-crossings/lines/<int:pk>/edit/",
        protected(views.catalogue_form_page),
        {"action": "rename_line"},
        name="catalogue_edit_line",
    ),
    path(
        "lines-crossings/crossings/<int:pk>/edit/",
        protected(views.catalogue_form_page),
        {"action": "reorder_crossing"},
        name="catalogue_edit_crossing",
    ),
    path(
        "lines-crossings/line-lookup/",
        protected(views.line_lookup),
        name="line_lookup",
    ),
    path(
        "lines-crossings/crossing-lookup/",
        protected(views.crossing_lookup),
        name="crossing_lookup",
    ),
    path(
        "lines-crossings/crossing-genotype-fields/",
        protected(views.crossing_genotype_fields),
        name="crossing_genotype_fields",
    ),
    path(
        "projects/",
        protected(views.projects_page),
        name="projects_page",
    ),
    path(
        "projects/add/",
        protected(views.add_project),
        name="add_project",
    ),
    path(
        "projects/<int:project_pk>/edit/",
        protected(views.edit_project),
        name="edit_project",
    ),
    path(
        "projects/<int:project_pk>/members/",
        protected(views.edit_project_members),
        name="edit_project_members",
    ),
    path(
        "projects/<int:project_pk>/experiments/",
        protected(views.experiments_page),
        name="experiments_page",
    ),
    path(
        "projects/<int:project_pk>/experiments/add/",
        protected(views.add_experiment),
        name="add_experiment",
    ),
    path(
        "projects/<int:project_pk>/experiments/<int:experiment_pk>/edit/",
        protected(views.edit_experiment),
        name="edit_experiment",
    ),
    path(
        "projects/<int:project_pk>/experiments/<int:experiment_pk>/recordings/",
        protected(views.recordings_page),
        name="recordings_page",
    ),
    path(
        "services/",
        protected(views.services_page),
        name="services_page",
    ),
    path(
        "projects/<int:project_pk>/experiments/<int:experiment_pk>/recordings/import/",
        protected(views.import_recordings),
        name="import_recordings",
    ),
    path(
        "projects/<int:project_pk>/experiments/<int:experiment_pk>/recordings/import/<uuid:draft_id>/",
        protected(views.import_recordings),
        name="import_recordings_draft",
    ),
    path(
        (
            "projects/<int:project_pk>/experiments/<int:experiment_pk>/"
            "recordings/add/"
        ),
        protected(views.add_recording),
        name="add_recording",
    ),
    path(
        (
            "projects/<int:project_pk>/experiments/<int:experiment_pk>/"
            "recordings/select-mouse/"
        ),
        protected(views.select_recording_mouse),
        name="select_recording_mouse",
    ),
    path(
        "projects/<int:project_pk>/experiments/<int:experiment_pk>/recordings/delete-selected/",
        protected(views.delete_selected_recordings),
        name="delete_selected_recordings",
    ),
    path(
        (
            "projects/<int:project_pk>/experiments/<int:experiment_pk>/"
            "recordings/<int:recording_pk>/edit/"
        ),
        protected(views.edit_recording),
        name="edit_recording",
    ),
    path(
        "projects/<int:project_pk>/experiments/<int:experiment_pk>/recordings/<int:recording_pk>/animals/",
        protected(views.recording_animals),
        name="recording_animals",
    ),
    path(
        (
            "projects/<int:project_pk>/experiments/<int:experiment_pk>/"
            "recordings/<int:recording_pk>/delete/"
        ),
        protected(views.delete_recording),
        name="delete_recording",
    ),
    path(
        "mice/",
        protected(views.mice_page),
        name="mice_page",
    ),
    path(
        "mice/archived/",
        protected(views.archived_mice),
        name="archived_mice",
    ),
    path(
        "mice/add-mouse/",
        protected(views.add_mouse),
        name="add_mouse_all",
    ),
    path(
        "mice/add-litter/",
        protected(views.add_litter),
        name="add_litter_all",
    ),
    path(
        "mice/edit-selected/",
        protected(views.edit_selected_mice_all),
        name="edit_selected_mice_all",
    ),
    path(
        "mice/delete-selected/",
        protected(views.delete_selected_mice_all),
        name="delete_selected_mice_all",
    ),
    path("animal-families/selected/", protected(parentage_views.family_fragment), name="family_fragment"),
    path("mice/<mousepk:mouse_pk>/parent-candidates/", protected(parentage_views.retired_parentage_review), name="parentage_candidates"),
    path("mice/view-selected/", protected(parentage_views.view_selected_mice_all), name="view_selected_mice_all"),
    path("mice/review-parent-matches/", protected(parentage_views.retired_parentage_review), name="creation_parentage_review"),
    path("mice/<mousepk:mouse_pk>/family/", protected(parentage_views.animal_relatives), name="animal_relatives"),
    path("mice/<mousepk:mouse_pk>/link-offspring/", protected(parentage_views.retired_parentage_review), name="reconcile_parentage"),
    path(
        "mice/lookup/",
        protected(views.mouse_lookup),
        name="mouse_lookup",
    ),
    path(
        "mice/<mousepk:mouse_pk>/",
        protected(views.animal_summary),
        name="animal_summary",
    ),
    path(
        "mice/<mousepk:mouse_pk>/restore/",
        protected(views.restore_mouse),
        name="restore_mouse",
    ),
    path(
        "mice/<mousepk:mouse_pk>/edit/",
        protected(views.edit_mouse),
        name="edit_mouse",
    ),
    path(
        "mice/<mousepk:mouse_pk>/rename/",
        protected(views.rename_mouse),
        name="rename_mouse",
    ),
    path(
        "mice/<mousepk:mouse_pk>/delete/",
        protected(views.delete_mouse),
        name="delete_mouse",
    ),
    path(
        "mice/<mousepk:mouse_pk>/procedures/<int:procedure_pk>/edit/",
        protected(views.edit_mouse_procedure),
        name="edit_mouse_procedure",
    ),
    path(
        "mice/<mousepk:mouse_pk>/procedures/<int:procedure_pk>/cancel/",
        protected(views.cancel_mouse_procedure),
        name="cancel_mouse_procedure",
    ),
    path(
        "mice/<mousepk:mouse_pk>/procedures/<int:procedure_pk>/delete/",
        protected(views.delete_mouse_procedure),
        name="delete_mouse_procedure",
    ),
]
