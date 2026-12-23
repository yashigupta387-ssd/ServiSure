"""Template helpers shared by all ServiSure templates.  {% load servisure %}"""
from django import template
from django.utils.html import format_html

register = template.Library()

STATUS_CLASS = {
    "pending": "status-pending",
    "accepted": "status-accepted",
    "in_progress": "status-progress",
    "completed": "status-completed",
    "rejected": "status-rejected",
    "cancelled": "status-cancelled",
    "open": "status-pending",
    "under_review": "status-progress",
    "upheld": "status-rejected",
    "dismissed": "status-cancelled",
}
STATUS_ICON = {
    "pending": "hourglass-split",
    "accepted": "check2-circle",
    "in_progress": "tools",
    "completed": "patch-check",
    "rejected": "x-circle",
    "cancelled": "slash-circle",
    "open": "envelope-open",
    "under_review": "search",
    "upheld": "exclamation-octagon",
    "dismissed": "dash-circle",
}


@register.simple_tag
def status_badge(value, label):
    """<span class="ss-status status-…"><i …></i> Label</span> – text plus colour, never colour alone."""
    return format_html('<span class="ss-status {}"><i class="bi bi-{}" aria-hidden="true"></i> {}</span>',
                       STATUS_CLASS.get(value, "status-cancelled"), STATUS_ICON.get(value, "circle"), label)


@register.filter
def score_band(score):
    """CSS band name for a Trust Score value (None = not enough data)."""
    if score is None or score == "":
        return "none"
    s = float(score)
    if s >= 85:
        return "excellent"
    if s >= 70:
        return "good"
    if s >= 50:
        return "fair"
    return "low"


@register.filter
def score_word(score):
    return {"excellent": "Excellent", "good": "Good", "fair": "Fair", "low": "Needs improvement",
            "none": "Not Enough Data Yet"}[score_band(score)]


@register.simple_tag
def stars(rating, size=""):
    """Five star icons for a numeric rating, with a screen-reader label."""
    try:
        r = float(rating or 0)
    except (TypeError, ValueError):
        r = 0
    icons = []
    for i in range(1, 6):
        if r >= i - 0.25:
            icons.append('<i class="bi bi-star-fill" aria-hidden="true"></i>')
        elif r >= i - 0.75:
            icons.append('<i class="bi bi-star-half" aria-hidden="true"></i>')
        else:
            icons.append('<i class="bi bi-star" aria-hidden="true"></i>')
    return format_html('<span class="ss-stars {}" role="img" aria-label="{} out of 5 stars">{}</span>',
                       size, f"{r:.1f}", format_html("".join(icons)))


@register.filter
def confidence_label(value):
    return {"low": "Low confidence", "medium": "Medium confidence", "high": "High confidence"}.get(value, "")


@register.simple_tag(takes_context=True)
def query_replace(context, **kwargs):
    """Current GET query with some keys replaced, for pagination/sort links."""
    q = context["request"].GET.copy()
    for k, v in kwargs.items():
        if v in (None, ""):
            q.pop(k, None)
        else:
            q[k] = v
    return q.urlencode()


@register.filter
def get_item(mapping, key):
    try:
        return mapping.get(key)
    except AttributeError:
        return None
