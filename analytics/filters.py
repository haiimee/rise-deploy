"""Validation helpers for query-string filters used by analytics views."""

from django.contrib import messages
from django.db.models import Q


def clean_search(value, max_length=100):
    """Strip surrounding whitespace and bound the length of a search term."""
    return (value or "").strip()[:max_length]


def clean_filter_value(value, allowed, request=None, label="Filter"):
    """Return a valid filter value, or an empty string when invalid.

    ``allowed`` may be a Django choices iterable of ``(key, label)`` pairs or
    a plain iterable of strings. Non-empty invalid values are ignored and a
    user-facing warning is added when a request is supplied.
    """
    cleaned = (value or "").strip()
    if not cleaned:
        return ""
    items = list(allowed)
    if items and isinstance(items[0], (tuple, list)):
        valid = {str(key) for key, _label in items}
    else:
        valid = {str(item) for item in items}
    if cleaned in valid:
        return cleaned
    if request is not None:
        messages.warning(
            request,
            f"Invalid {label.lower()} value was ignored. Showing all records.",
        )
    return ""


def clean_sort(sort, order, allowed_sorts, request=None):
    """Validate sort/order parameters, falling back to safe defaults."""
    sort = clean_filter_value(sort, allowed_sorts, request, "Sort") or "name"
    order = clean_filter_value(order, ("asc", "desc"), request, "Order") or "asc"
    return sort, order


def apply_student_filters(students, filters, skip=None, extra=None):
    """Apply student filters; ``skip`` omits one dimension for facet counts.

    Omitting the dimension being counted keeps its own current selection from
    hiding other valid options (faceted filtering).
    """
    queryset = students
    query = filters.get("q", "")
    if query and skip != "q":
        queryset = queryset.filter(
            Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
            | Q(lrn__icontains=query)
        )
    if filters.get("strand") and skip != "strand":
        queryset = queryset.filter(strand=filters["strand"])
    if filters.get("section") and skip != "section":
        queryset = queryset.filter(section=filters["section"])
    if filters.get("grade_level") and skip != "grade_level":
        queryset = queryset.filter(grade_level=filters["grade_level"])
    if filters.get("subject") and skip != "subject":
        queryset = queryset.filter(
            academic_records__subject=filters["subject"]
        ).distinct()
    for lookup, value in (extra or {}).items():
        queryset = queryset.filter(**{lookup: value})
    return queryset


def distinct_values(students, field):
    """Ordered distinct values of a student field for a facet dropdown."""
    return list(students.order_by(field).values_list(field, flat=True).distinct())


def distinct_subjects(students):
    """Ordered subjects present in the grade records of the given students."""
    from .models import AcademicRecord

    return list(
        AcademicRecord.objects.filter(student__in=students)
        .exclude(subject="")
        .order_by("subject")
        .values_list("subject", flat=True)
        .distinct()
    )


def dimension_values(students, field):
    """Available facet values for one student filter dimension."""
    if field == "subject":
        return distinct_subjects(students)
    return distinct_values(students, field)


def filtered_choices(choices, values):
    """Reduce Django choices to the given values, preserving labels."""
    labels = {str(key): label for key, label in choices}
    return [(value, labels[value]) for value in values if value in labels]


DIMENSIONS = ("strand", "section", "grade_level", "subject")


def resolve_student_filters(students, filters, extra=None):
    """Return ``(filters, facets)`` with cascading student filters.

    Dimension filters are accepted in ``strand -> section -> grade_level ->
    subject`` order, each checked only against values available under the
    filters that were already accepted. This means dependent selections can be made in any
    order, and a stale value (e.g. a section from another strand) is silently
    cleared instead of producing an empty table. ``facets`` holds the values
    available for each dimension given the *other* accepted filters, which is
    what the dropdowns render.
    """
    cleaned = dict(filters)
    active = {key: cleaned[key] for key in ("q", "risk") if cleaned.get(key)}

    for field in DIMENSIONS:
        value = cleaned.get(field)
        if not value:
            continue
        available = dimension_values(
            apply_student_filters(students, active, extra=extra), field
        )
        if value in available:
            active[field] = value
        else:
            cleaned[field] = ""

    facets = {}
    for field in DIMENSIONS:
        if field not in cleaned:
            continue
        facets[field] = dimension_values(
            apply_student_filters(students, active, skip=field, extra=extra), field
        )
    return cleaned, facets


ACTIVITY_DIMENSIONS = ("strand", "section", "grade_level", "subject")


def apply_activity_filters(activities, filters, skip=None, extra=None):
    """Apply activity filters; ``skip`` omits one dimension for facet counts."""
    queryset = activities
    query = filters.get("q", "")
    if query and skip != "q":
        queryset = queryset.filter(
            Q(title__icontains=query)
            | Q(subject__icontains=query)
            | Q(description__icontains=query)
        )
    if filters.get("term") and skip != "term":
        queryset = queryset.filter(term=filters["term"])
    if filters.get("kind") and skip != "kind":
        queryset = queryset.filter(kind=filters["kind"])
    for field in ACTIVITY_DIMENSIONS:
        if filters.get(field) and skip != field:
            queryset = queryset.filter(**{field: filters[field]})
    for lookup, value in (extra or {}).items():
        queryset = queryset.filter(**{lookup: value})
    return queryset


def resolve_activity_filters(activities, filters, extra=None):
    """Cascading filters for ClassActivity using the same rules as students."""
    cleaned = dict(filters)
    active = {
        key: value
        for key, value in cleaned.items()
        if value and key not in ACTIVITY_DIMENSIONS
    }

    for field in ACTIVITY_DIMENSIONS:
        value = cleaned.get(field)
        if not value:
            continue
        available = distinct_values(
            apply_activity_filters(activities, active, extra=extra), field
        )
        if value in available:
            active[field] = value
        else:
            cleaned[field] = ""

    facets = {}
    for field in ACTIVITY_DIMENSIONS:
        facets[field] = distinct_values(
            apply_activity_filters(activities, active, skip=field, extra=extra), field
        )
    return cleaned, facets
