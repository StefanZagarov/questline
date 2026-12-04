from django.db import transaction

from questlines.models import ChecklistObjective, Quest, Questline, SliderObjective


# Writes a copy of the questline to the database, returns the questline copy of step 1. Steps 2 and 3 write the rows that hang off it: its Quests and Objectives, then the prerequisite links between those Quests
# Writes many rows
@transaction.atomic
def duplicate_questline(questline, title, user, status):
    # 1. Copy the questline - create constructs and saves the new database row immediately
    copy = Questline.objects.create(
        title=title,
        description=questline.description,
        category=questline.category,
        difficulty=questline.difficulty,
        author=user,
        status=status,
    )
    # 2. Clone the Quest rows without prerequisites yet
    quest_map = {}
    for source_quest in questline.quests.all():
        copied_quest = Quest.objects.create(
            # Copy the Quest fields from the questline
            title=source_quest.title,
            description=source_quest.description,
            is_optional=source_quest.is_optional,
            coord_x=source_quest.coord_x,
            coord_y=source_quest.coord_y,
            questline=copy,
        )
        # 2.1 Copy the objectives
        for source_objective in source_quest.objectives.all():
            if source_objective.objective_type == "checklistobjective":
                ChecklistObjective.objects.create(
                    quest=copied_quest,
                    order=source_objective.order,
                    title=source_objective.title,
                    description=source_objective.description,
                )
            elif source_objective.objective_type == "sliderobjective":
                source_slider = source_objective.sliderobjective
                SliderObjective.objects.create(
                    quest=copied_quest,
                    order=source_objective.order,
                    title=source_objective.title,
                    description=source_objective.description,
                    min_value=source_slider.min_value,
                    goal_value=source_slider.goal_value,
                )

        quest_map[source_quest.pk] = copied_quest
    # 3. Now iterate the prerequisites
    # 3.1 Loop through every Quest belonging to the original Questline
    for source_quest in questline.quests.all():
        # 3.2 Uses the original Quest’s primary key to retrieve its corresponding copied Quest
        copied_quest = quest_map[source_quest.pk]
        # 3.3 Fresh list for this copied Quest's prerequisite relationship
        copied_prerequisites = []

        # 3.4 Loops through every Quest required by the original Quest
        for source_prerequisite in source_quest.prerequisite_quests.all():
            # 3.5 Finds the copied version of each original prerequisite and adds it to the list. This prevents the new Quest from linking back to the original Questline
            copied_prerequisites.append(quest_map[source_prerequisite.pk])

        # 3.6 Replaces the copied Quest’s many-to-many prerequisite relationships with that translated list. An empty list correctly means it has no prerequisites.
        copied_quest.prerequisite_quests.set(copied_prerequisites)

    return copy
