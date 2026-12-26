from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Max


class AppUser(AbstractUser):
    email = models.EmailField(unique=True)
    questline_deleted_at = models.DateTimeField(null=True, blank=True)

    # Check and update tab with newest data (for deleted questlines)
    def get_questlines_changed_at(self):
        newest_questline_updated_at = self.questline_set.aggregate(
            newest=Max("updated_at")
        )["newest"]

        changed_dates = [
            date
            for date in (newest_questline_updated_at, self.questline_deleted_at)
            if date is not None
        ]
        return max(changed_dates, default=None)

    def __str__(self):
        return self.email
