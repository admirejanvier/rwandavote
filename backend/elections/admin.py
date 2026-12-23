from django.contrib import admin

from .models import Ballot, Candidate, Election, Position, VoteRecord


class PositionInline(admin.TabularInline):
    model = Position
    extra = 1


@admin.register(Election)
class ElectionAdmin(admin.ModelAdmin):
    list_display = ('title', 'status', 'start_time', 'end_time', 'created_by')
    list_filter = ('status',)
    search_fields = ('title', 'description')
    readonly_fields = ('created_at', 'updated_at')
    inlines = [PositionInline]


@admin.register(Position)
class PositionAdmin(admin.ModelAdmin):
    list_display = ('title', 'election', 'max_votes', 'order')
    list_filter = ('election',)
    search_fields = ('title',)


@admin.register(Candidate)
class CandidateAdmin(admin.ModelAdmin):
    list_display = ('user', 'position', 'is_approved', 'created_at')
    list_filter = ('is_approved', 'position__election')
    search_fields = ('user__username', 'user__email', 'user__first_name', 'user__last_name')
    readonly_fields = ('created_at',)


class ReadOnlyAdmin(admin.ModelAdmin):
    """Votes must never be edited or deleted by hand."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(VoteRecord)
class VoteRecordAdmin(ReadOnlyAdmin):
    list_display = ('voter', 'position', 'voted_at')
    list_filter = ('position__election',)


@admin.register(Ballot)
class BallotAdmin(ReadOnlyAdmin):
    list_display = ('id', 'position', 'candidate')
    list_filter = ('position__election',)