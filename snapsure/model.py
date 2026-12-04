TOOLS = ("extruder", "extruder1", "extruder2", "extruder3")

MAINTENANCE_THRESHOLD = 25100

HEALTHY = 85
SERVICE = 65


def label(name):
    return f"T{TOOLS.index(name) + 1}" if name in TOOLS else "—"


def pins(status):
    return (
        bool(status.get("park_pin")),
        bool(status.get("active_pin")),
        bool(status.get("grab_valid_pin")),
    )


def grip(status):
    park, active, grab = pins(status)
    if not park and not active:
        return "pogo" if grab else "detached"
    if park and active:
        return "seating"
    return "docked" if park else "attached"


def grade(score):
    if score >= HEALTHY:
        return "healthy"
    if score >= SERVICE:
        return "watch"
    return "service"


def sticky(score, previous, margin=3):
    current = grade(score)
    rank = ("healthy", "watch", "service")
    if rank.index(current) < rank.index(previous) and grade(score - margin) == previous:
        return previous
    if rank.index(current) > rank.index(previous) and grade(score + 1) == previous:
        return previous
    return current
