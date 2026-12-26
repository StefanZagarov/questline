from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views import generic as views

from questlines.constants import QUEST_LIMIT
from questlines.forms import (
    CreateQuestlineForm,
    MoveQuestForm,
    QuestForm,
    QuestlineStatusForm,
)
from questlines.mixins import ObjectiveSaveMixin
from questlines.models import Quest, Questline
from questlines.services import duplicate_questline
from questlines.validation import validate_questline

# The quest views are AJAX-only: the map's drawer POSTs to them and they answer
# with JSON, never a page. LoginRequiredMixin proves WHO you are; the get_queryset
# / get_object_or_404 filters decide WHICH rows you may touch.


# LoginRequiredMiddleware could guard every view automatically, but then login and
# register would each need an opt-out mixin.
class CreateQuestlineView(LoginRequiredMixin, views.CreateView):
    model = Questline
    form_class = CreateQuestlineForm
    template_name = "questlines/questline-create.html"
    success_url = reverse_lazy("home")

    def form_valid(self, form):
        form.instance.author = self.request.user  # the one field the form can't ask for
        return super().form_valid(form)


class DuplicateQuestlineView(LoginRequiredMixin, views.View):
    def post(self, request, pk):
        # 0. Get the user's questlines only
        eligible_questlines = Questline.objects.filter(author=request.user)
        # 1. Get the source questline
        questline = get_object_or_404(eligible_questlines, pk=pk)
        # 2. Call the duplicate function - we make sure the new title does not exceed the allowed max length for a title
        max_length = Questline._meta.get_field("title").max_length
        questline_title = questline.title
        append_text = " (Copy)"
        trim_title = questline_title[: max_length - len(append_text)].rstrip()
        new_title = f"{trim_title}{append_text}"
        duplicate_questline(questline, new_title, request.user, Questline.Status.DRAFT)
        # 3. Redirect to home
        return redirect("home")


# Deep copy a questline
class AcceptQuestlineView(LoginRequiredMixin, views.View):
    # 0. Rollback boundary - making the copy atomic
    @transaction.atomic
    # 1. Request must be a post
    def post(self, request, pk):
        # 2. Get all questlines that are public and not the user's
        eligible_questlines = Questline.objects.filter(
            status=Questline.Status.PUBLIC
        ).exclude(author=request.user)

        # 3. Get the specific questline. `pk` comes from the route url `<int:pk>/accept/`
        questline = get_object_or_404(eligible_questlines, pk=pk)
        duplicate_questline(
            questline, questline.title, request.user, Questline.Status.PRIVATE
        )

        # Build the redirect url, preserve the page and the search input
        redirect_url = reverse("map-public", kwargs={"pk": questline.pk})
        # Adding temporary success state to the redirect
        query_parameters = request.GET.copy()
        query_parameters["accepted"] = "1"
        query_string = query_parameters.urlencode()

        if query_string:
            redirect_url = f"{redirect_url}?{query_string}"

        return redirect(redirect_url)


class EditQuestlineView(LoginRequiredMixin, views.UpdateView):
    model = Questline
    form_class = CreateQuestlineForm
    template_name = "questlines/questline-create.html"

    def get_queryset(self):
        return Questline.objects.filter(author=self.request.user)

    def get_success_url(self):
        return reverse("map-edit", kwargs={"pk": self.object.pk})

    # Deny curl and other ways to attempt editing a questline that is not in Draft status
    def get_object(self, queryset=None):
        questline = super().get_object(queryset)
        if questline.status != Questline.Status.DRAFT:
            raise PermissionDenied
        return questline


class UpdateQuestlineStatusView(LoginRequiredMixin, views.UpdateView):
    model = Questline
    form_class = QuestlineStatusForm
    success_url = reverse_lazy("home")
    # Accept only POST requests, all others will make it return 405 (Method Not Allowed)
    http_method_names = ["post"]

    def get_queryset(self):
        return Questline.objects.filter(author=self.request.user)

    # We need the form as parameter so under the hood Django can wire it: self.form_invalid(form)
    def form_invalid(self, form):
        list_of_errors = form.errors.as_data()
        for error in list_of_errors.get("__all__", []):
            messages.error(
                # the `or ""` is there just to stop the linter from complaining, we never send None
                self.request,
                error.message or "",
                extra_tags=error.code or "",
            )
        return redirect("home")

    # By this point, the questline is validated and what is left is to remove the progress (enrollment) because going to draft resests progress by the app's design
    @transaction.atomic
    def form_valid(self, form):
        if self.object.status == Questline.Status.DRAFT:
            self.object.enrollment_set.all().delete()

        return super().form_valid(form)


class DeleteQuestlineView(LoginRequiredMixin, views.DeleteView):
    model = Questline
    success_url = reverse_lazy("home")
    http_method_names = ["post"]

    def get_queryset(self):
        return Questline.objects.filter(author=self.request.user)

    # A deleted Questline leaves no updated_at behind, so stamp the user instead (for multiple open tabs)
    def form_valid(self, form):
        response = super().form_valid(form)
        self.request.user.questline_deleted_at = timezone.now()
        self.request.user.save(update_fields=["questline_deleted_at"])
        return response


class PublicQuestlineDetailView(views.DetailView):
    model = Questline
    template_name = "questlines/map-public.html"

    # DetailView automatically gets the questline's pk from the url and returns that specific instance
    def get_queryset(self):
        is_public = Q(status=Questline.Status.PUBLIC)
        if not self.request.user.is_authenticated:
            return Questline.objects.filter(is_public)

        is_own_private = Q(author=self.request.user, status=Questline.Status.PRIVATE)
        return Questline.objects.filter(is_public | is_own_private)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["quest_count"] = self.object.quests.count()
        return context


class EditMapView(LoginRequiredMixin, views.DetailView):
    model = Questline
    template_name = "questlines/map-edit.html"

    # A DetailView supplies the questline but knows nothing about forms, and the map
    # carries the add-quest drawer — so we add a blank one ourselves.
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["quest_count"] = self.object.quests.count()
        context["quest_count_limit"] = QUEST_LIMIT
        # Unbound (no data) — it only renders here; CreateQuestView validates it.
        # questline_pk scopes the prerequisite dropdown to this questline's quests.
        context["form"] = QuestForm(questline_pk=self.object.pk)
        # Validate the map on page load, and on change, and paint the invalid quests
        context["map_errors"] = validate_questline(self.object)
        return context

    # get_object() searches whatever this returns, so narrowing it means someone
    # else's pk simply isn't found → 404 (which leaks less than a 403).
    def get_queryset(self):
        return Questline.objects.filter(author=self.request.user)

    def get(self, request, *args, **kwargs):
        questline = self.get_object()
        if questline.status != Questline.Status.DRAFT:
            return redirect("map-public", pk=questline.pk)
        return super().get(request, *args, **kwargs)


class CreateQuestView(LoginRequiredMixin, ObjectiveSaveMixin, views.CreateView):
    model = Quest
    form_class = QuestForm
    template_name = "questlines/quest-create.html"

    @transaction.atomic
    def form_valid(self, form):
        # author=... is the authorisation check: exists AND belongs to this user.
        questline = get_object_or_404(
            Questline, pk=self.kwargs["pk"], author=self.request.user
        )
        if questline.status != Questline.Status.DRAFT:
            raise PermissionDenied
        form.instance.questline = questline  # FK wants an instance, not a pk

        quests_count = questline.quests.count()
        if quests_count >= QUEST_LIMIT:
            return JsonResponse(
                {
                    "errors": {
                        "__all__": [
                            {"message": f"Can't have more than {QUEST_LIMIT} quests"}
                        ]
                    }
                },
                status=400,
            )

        # We first validate the objectives, we return either an error if a field is invalid, and stop the saving, or continue with saving the quest and objectives if there are no errors
        objectives, errors = self.validate_objectives()
        if errors:
            return JsonResponse({"objective_errors": errors}, status=400)

        # Not super().form_valid() — that saves AND redirects; we only want the save.
        self.object = form.save()  # ModelForm.save() writes the M2M rows too
        self.object.questline.update_modified_date()  # For multiple open tabs to get newest data
        self.save_objectives(self.object, objectives)

        # The reply the view sends back to a JS fetch() call when a quest is created — because this endpoint is hit by AJAX, not a normal form POST. (currently the returned body is thrown away from JS since the page reloads when the 201 is received)
        return JsonResponse(
            {
                "id": self.object.pk,
                "title": self.object.title,
                "coord_x": self.object.coord_x,
                "coord_y": self.object.coord_y,
                "is_optional": self.object.is_optional,
            },
            status=201,  # Created
        )

    def form_invalid(self, form):
        # 400 lets the JS branch on response.ok instead of inspecting the body.
        # get_json_data(): {"title": [{"message": "...", "code": "required"}]}
        return JsonResponse({"errors": form.errors.get_json_data()}, status=400)

    # Adds one entry to the dict CreateView splats into QuestForm(**kwargs).
    # A form can't reach the request or the URL, so the view has to hand it over.
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["questline_pk"] = self.kwargs["pk"]  # keyword-only: name must match
        return kwargs


class EditQuestView(LoginRequiredMixin, ObjectiveSaveMixin, views.UpdateView):
    model = Quest
    form_class = QuestForm

    def get_queryset(self):
        return Quest.objects.filter(questline__author=self.request.user)

    def get_object(self, queryset=None):
        quest = super().get_object(queryset)
        if quest.questline.status != Questline.Status.DRAFT:
            raise PermissionDenied
        return quest

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        # This URL carries the QUEST's pk, so the questline comes off the quest.
        kwargs["questline_pk"] = self.object.questline_id
        return kwargs

    @transaction.atomic()
    def form_valid(self, form):
        # We first validate the objectives, we return either an error if a field is invalid, and stop the saving, or continue with saving the quest and objectives if there are no errors
        objectives, errors = self.validate_objectives()
        if errors:
            return JsonResponse({"objective_errors": errors}, status=400)

        # Not super().form_valid() — that saves AND redirects; we only want the save.
        self.object = form.save()  # UpdateView already attached the instance
        self.object.questline.update_modified_date()  # For multiple open tabs to get newest data
        self.save_objectives(self.object, objectives)

        return JsonResponse(
            {
                "id": self.object.pk,
                "title": self.object.title,
                "coord_x": self.object.coord_x,
                "coord_y": self.object.coord_y,
                "is_optional": self.object.is_optional,
            },
        )

    def form_invalid(self, form):
        return JsonResponse({"errors": form.errors.get_json_data()}, status=400)


# Coords only — the drag POSTs here on drop. Same shape as EditQuestView with a
# two-field form, so the model's FloatFields reject anything that isn't a number.
class MoveQuestView(LoginRequiredMixin, views.UpdateView):
    model = Quest
    form_class = MoveQuestForm

    def get_queryset(self):
        return Quest.objects.filter(questline__author=self.request.user)

    def get_object(self, queryset=None):
        quest = super().get_object(queryset)
        if quest.questline.status != Questline.Status.DRAFT:
            raise PermissionDenied
        return quest

    def form_valid(self, form):
        self.object = form.save()
        self.object.questline.update_modified_date()  # For multiple open tabs to get newest data

        return JsonResponse(
            {
                "coord_x": self.object.coord_x,
                "coord_y": self.object.coord_y,
                "questline_updated_at": self.object.questline.updated_at.timestamp(),
            },
        )

    def form_invalid(self, form):
        return JsonResponse({"errors": form.errors.get_json_data()}, status=400)


# Plain View, not DeleteView: DeleteView is page-shaped (GET renders a confirm
# template, POST redirects to success_url) and we'd override all of it.
# No get() defined → GET returns 405, which is what we want for a delete URL.
class DeleteQuestView(LoginRequiredMixin, views.View):
    def post(self, request, *args, **kwargs):
        quest = get_object_or_404(
            Quest, pk=kwargs["pk"], questline__author=request.user
        )
        if quest.questline.status != Questline.Status.DRAFT:
            raise PermissionDenied
        quest_id = quest.pk  # read it first — delete() sets .pk to None
        quest.delete()
        quest.questline.update_modified_date()  # For multiple open tabs to get newest data

        return JsonResponse({"id": quest_id})


class GetQuestlineUpdatedAtView(LoginRequiredMixin, views.View):
    def get(self, request, pk):
        questline = get_object_or_404(Questline, pk=pk, author=request.user)
        return JsonResponse(
            {"updated_at": questline.updated_at.timestamp()}, status=200
        )
