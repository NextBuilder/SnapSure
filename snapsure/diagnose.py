from .model import MAINTENANCE_THRESHOLD, label

WIKI = "https://wiki.snapmaker.com/en/snapmaker_u1/troubleshooting/"

GUIDES = {
    "pogo": {
        "title": "Pogo-pin contact is unreliable",
        "cause": "The toolhead keeps losing its electrical contact with the carriage while it is latched.",
        "steps": [
            "Pause or finish the print and power off the U1.",
            "Remove the toolhead and wipe the pogo pins and the carriage contact pads with isopropyl alcohol.",
            "Let the alcohol evaporate for 10–20 seconds, then check the extruder cover is fully clipped in.",
            "Reinstall the toolhead and run a short multi-colour test print.",
        ],
        "link": "https://wiki.snapmaker.com/i/928",
    },
    "detached": {
        "title": "Toolhead is not seated on its dock",
        "cause": "Neither dock nor carriage can see the toolhead, so it was dropped or knocked off its dock.",
        "steps": [
            "Check the dock area for filament, support material or print debris.",
            "Slide the toolhead back onto its dock: T1 slides right, T2–T4 slide left.",
            "Confirm the dock indicator turns green in SnapSure before resuming.",
        ],
        "link": WIKI + "toolhead_detached",
    },
    "latch": {
        "title": "Latch is getting weaker",
        "cause": "This toolhead takes longer and longer to lock onto the carriage. The kinematic coupling is likely dry, dirty or worn.",
        "steps": [
            "Clean the three steel balls and their seats on this toolhead.",
            "Apply a thin, even layer of the white lithium grease from the U1 tool kit to the steel balls.",
            "Run Multi-toolhead Offset Calibration from Settings > Device Calibration.",
            "Watch the latch time in SnapSure return to its baseline over the next prints.",
        ],
        "link": WIKI + "multi-color_misalignment",
    },
    "collision": {
        "title": "Carriage is touching another toolhead",
        "cause": "During a swap more than one toolhead reported as attached, which points to drifted pick and park coordinates.",
        "steps": [
            "Check belt tension using the startup guide.",
            "Adjust the pick and park coordinates for the affected toolheads (shifts are usually under 1 mm).",
            "Run a full swap test across all four toolheads.",
        ],
        "link": WIKI + "u1_how_to_adjust_the_pick_and_park_coordinates",
    },
    "machine": {
        "title": "Swaps are struggling on most toolheads",
        "cause": "Retries are spread across the machine, which points to motion or homing rather than a single toolhead.",
        "steps": [
            "Check XY belt tension and look for layer shifts on recent prints.",
            "Re-run home calibration and check that homing is stable.",
            "Re-check pick and park coordinates.",
        ],
        "link": WIKI + "xy_axis_layer_shifting",
    },
    "retries": {
        "title": "Swaps need retries",
        "cause": "The firmware is retrying swaps on this toolhead more than a healthy U1 should.",
        "steps": [
            "Clean and re-grease the steel balls on this toolhead.",
            "Check the dock for debris and the toolhead for a loose cover.",
            "Adjust pick and park coordinates if retries continue.",
        ],
        "link": WIKI + "u1_toolhead_parking_failure",
    },
    "seating": {
        "title": "Toolhead sits shallow on its dock",
        "cause": (
            "DockSense measures a weaker magnetic field than this toolhead's own baseline when it parks, "
            "so it is no longer sitting fully on its dock."
        ),
        "steps": [
            "Check the dock and the back of the toolhead for filament, support material or print debris.",
            "Clean the three steel balls and their seats, then apply a thin layer of the white lithium grease from the U1 tool kit.",
            "Slide the toolhead fully onto its dock by hand and check it sits flat.",
            "Watch the seating depth in SnapSure return to 95% or more over the next parks.",
        ],
        "link": WIKI + "u1_toolhead_parking_failure",
    },
    "parking": {
        "title": "Toolhead parks slowly",
        "cause": "DockSense times each park at the dock, and this toolhead now takes much longer to settle than it did at first.",
        "steps": [
            "Check the dock for debris and make sure nothing drags on the toolhead as it slides in.",
            "Clean and re-grease the steel balls on this toolhead.",
            "Adjust the pick and park coordinates if parking stays slow.",
        ],
        "link": WIKI + "u1_how_to_adjust_the_pick_and_park_coordinates",
    },
    "maintenance": {
        "title": "Routine maintenance is due soon",
        "cause": "This toolhead is close to Snapmaker's maintenance interval for tool changes.",
        "steps": [
            "Clean the pogo pins and steel balls, then re-grease the steel balls.",
            "Inspect the nozzle wiper and parking pads.",
            "Reset the maintenance counter from SnapSure when done.",
        ],
        "link": WIKI.rstrip("/"),
    },
}

ORDER = {"critical": 0, "warning": 1, "info": 2}


def finding(kind, tools, severity, evidence):
    guide = GUIDES[kind]
    return {
        "id": f"{kind}:{','.join(tools)}",
        "kind": kind,
        "tools": [label(t) for t in tools],
        "severity": severity,
        "title": guide["title"],
        "cause": guide["cause"],
        "evidence": evidence,
        "steps": guide["steps"],
        "link": guide["link"],
    }


def diagnose(health, signals):
    out = []
    retrying = [t for t, h in health.items() if h.retry_rate() >= 2]
    if len(retrying) >= 3:
        out.append(finding("machine", retrying, "warning", f"{len(retrying)} toolheads above 2 retries per 1,000 swaps"))
        retrying = []
    for name, h in health.items():
        s = signals.get(name, {})
        if s.get("detached"):
            out.append(finding("detached", [name], "critical", "Toolhead lost by both dock and carriage"))
        if s.get("pogo", 0) or h.glitch_rate() >= 0.5:
            sev = "critical" if h.glitch_rate() >= 3 or s.get("pogo", 0) >= 3 else "warning"
            out.append(finding("pogo", [name], sev, f"{h.glitch_total} contact drops, {h.glitch_rate():.1f} per printing hour"))
        if h.drift() >= 0.35:
            sev = "critical" if h.drift() >= 1 else "warning"
            out.append(finding("latch", [name], sev, f"Latch time {h.drift() * 100:.0f}% above this toolhead's baseline"))
        elif name in retrying:
            out.append(finding("retries", [name], "warning", f"{h.retry_rate():.1f} retries per 1,000 swaps"))
        if h.wear() >= 0.85:
            evidence = f"{h.since_maintenance():,} of {MAINTENANCE_THRESHOLD:,} swaps since maintenance"
            out.append(finding("maintenance", [name], "info", evidence))
    collided = [t for t, s in signals.items() if s.get("collision")]
    if collided:
        out.append(finding("collision", collided, "warning", "Two toolheads reported attached during one swap"))
    out.sort(key=lambda f: ORDER[f["severity"]])
    return out
