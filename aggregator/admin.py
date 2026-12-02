from django.contrib import admin

from django.contrib.auth.admin import UserAdmin

from .models import Office, User, Feedback
# Register your models here.

admin.site.register(User, UserAdmin)
admin.site.register(Office)


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = (
        "feedback",
        "user",
        "submitted_at",
    )

    list_filter = ("submitted_at",)
    search_fields = ("feedback", "user__username")
    ordering = ("-submitted_at",)