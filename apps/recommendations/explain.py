"""Turns the largest weighted contributions of a recommendation into a plain sentence."""

WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MIN_FACTOR_VALUE = 0.5   # a factor is only used as a reason when it is actually favourable


def _join(parts):
    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def _phrase(key, rec, ctx):
    w = rec.worker
    f = rec.factors[key]
    if key == "category":
        if ctx.category is not None:
            return f"offers {ctx.category.name.lower()} services"
        if f >= 1:
            return "offers a service you have booked before"
        return None
    if key == "area":
        if ctx.area is None:
            return None
        if f >= 1:
            return f"works in {ctx.area.name}"
        return f"works nearby in the {ctx.area.zone} zone"
    if key == "availability":
        return f"is available on {WEEKDAY_NAMES[ctx.date.weekday()]}" if f >= 1 else None
    if key == "trust":
        if w.trust_score is None:
            return None
        return f"has a Trust Score of {w.trust_score} from {w.completed_jobs} completed jobs"
    if key == "rating":
        if not w.review_count:
            return None
        quality = "excellent" if w.avg_rating >= 4.5 else "good" if w.avg_rating >= 3.8 else "mixed"
        return f"has {quality} customer feedback ({w.avg_rating:.1f} from {w.review_count} reviews)"
    if key == "price":
        if ctx.budget:
            return "is within your budget" if f >= 1 else None
        return "is reasonably priced" if f >= 1 else None
    return None


def explain(rec, ctx):
    if rec.fair_discovery:
        where = f" in {ctx.area.name}" if ctx.area is not None and rec.factors["area"] >= 1 else ""
        what = f"{ctx.category.name.lower()} services" if ctx.category is not None else "services"
        return (f"New on ServiSure: this provider offers {what}{where} and is still building a track record. "
                "We include one new provider so that newcomers get a fair chance.")

    order = sorted(rec.contributions, key=lambda k: rec.contributions[k], reverse=True)
    chosen = []
    for key in order:
        if rec.factors[key] < MIN_FACTOR_VALUE:
            continue
        phrase = _phrase(key, rec, ctx)
        if phrase:
            chosen.append((key, phrase))
        if len(chosen) == 3:
            break
    keys = [k for k, _ in chosen]
    phrases = [p for _, p in chosen]
    # Merge "offers plumbing services" + "works in Alpha 1" into one natural phrase.
    if "category" in keys and "area" in keys and ctx.category is not None and ctx.area is not None:
        area_phrase = phrases[keys.index("area")]
        merged = phrases[keys.index("category")] + (
            f" in {ctx.area.name}" if area_phrase.startswith("works in") else f" near {ctx.area.name}"
        )
        phrases = [merged] + [p for k, p in chosen if k not in ("category", "area")]
    if not phrases:
        return "Shown because this provider matches your search."
    if rec.worker.trust_score is None:
        phrases = phrases[:2] + ["is new and still building a track record"]
    return "Recommended because this provider " + _join(phrases[:3]) + "."
