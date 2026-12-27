# Developed with LLM assistance from Claude Opus 5.5 (Anthropic) -- 23 Oct 2026
"""Registration of the Import Findings gramplet and tool, and the Make SSNs
Private tool."""

register(
    GRAMPLET,
    id="Import Findings",
    name=_("Import Findings"),
    description=_("Imports records.txt and fixes.txt from a findings folder"),
    version="1.0.0",
    gramps_target_version="6.0",
    status=STABLE,
    fname="importfindingsgramplet.py",
    authors=["Seymour J. Metz"],
    authors_email=["smetz3@gmu.edu"],
    gramplet="ImportFindingsGramplet",
    gramplet_title=_("Import Findings"),
    height=300,
    expand=True,
)

register(
    TOOL,
    id="importfindings",
    name=_("Import Findings"),
    description=_("Imports records.txt and fixes.txt from a findings folder"),
    version="1.0.0",
    gramps_target_version="6.0",
    status=STABLE,
    fname="importfindingstool.py",
    authors=["Seymour J. Metz"],
    authors_email=["smetz3@gmu.edu"],
    category=TOOL_DBPROC,
    toolclass="ImportFindingsTool",
    optionclass="ImportFindingsOptions",
    tool_modes=[TOOL_MODE_CLI],
)

register(
    TOOL,
    id="ssnprivacy",
    name=_("Make SSNs Private"),
    description=_("Marks SSN attributes and SSN-only notes private and moves"
                  " SSN lines out of mixed notes into new private notes, so"
                  " that reports and exports leave them out unless asked"),
    version="1.1.0",
    gramps_target_version="6.0",
    status=STABLE,
    fname="ssnprivacy.py",
    authors=["Seymour J. Metz"],
    authors_email=["smetz3@gmu.edu"],
    category=TOOL_DBPROC,
    toolclass="SsnPrivacyTool",
    optionclass="SsnPrivacyOptions",
    tool_modes=[TOOL_MODE_GUI, TOOL_MODE_CLI],
)

register(
    TOOL,
    id="familypackage",
    name=_("Family Package"),
    description=_("Builds a package of the tree or a branch for a relative:"
                  " data (private records left out) and resized media, zipped"),
    version="1.1.0",
    gramps_target_version="6.0",
    status=STABLE,
    fname="familypackage.py",
    authors=["Seymour J. Metz"],
    authors_email=["smetz3@gmu.edu"],
    category=TOOL_UTILS,
    toolclass="FamilyPackageTool",
    optionclass="FamilyPackageOptions",
    tool_modes=[TOOL_MODE_CLI],
)
