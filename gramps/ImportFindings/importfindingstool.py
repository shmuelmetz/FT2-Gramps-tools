# Developed with LLM assistance from Claude Opus 5.5 (Anthropic) -- 23 Oct 2026
"""
Import Findings tool, for the command line:

  grampsd -O "<tree>" -a tool -p "name=importfindings,folder=<path>,dryrun=1"

dryrun=1 only reports what would be done; dryrun=0 imports.
"""

from gramps.gui.plug import tool

from findings import Findings


class ImportFindingsTool(tool.Tool):
    """
    The Import Findings command-line tool.

    Attributes: only tool.Tool's own (db, options).

    Methods:
      __init__  runs the import
    """

    def __init__(self, dbstate, user, options_class, name, callback=None):
        """Imports the folder given by the folder option into the open tree
        (or only reports, with dryrun=1), printing the log and the counts.
        Gramps constructs the tool to run it, so the work is done here;
        user and callback are part of the tool interface and unused."""
        tool.Tool.__init__(self, dbstate, options_class, name)
        # Option name -> value, from the command line's -p string where
        # given, else the defaults in ImportFindingsOptions; values arrive
        # as strings, hence int() on dryrun.
        options = self.options.handler.options_dict
        counts = Findings(
            self.db, options["folder"], print, bool(int(options["dryrun"]))
        ).run()
        print(
            "{added} added, {skipped} already there, {fixed} fixed, {removed} removed,"
            " {problems} problems".format(**counts)
        )


class ImportFindingsOptions(tool.ToolOptions):
    """
    The Import Findings tool's options.

    Attributes:
      options_dict  the options' defaults
      options_help  the options' help

    Methods:
      __init__      declares the options
    """

    def __init__(self, name, person_id=None):
        """Declares the options folder and dryrun, with their defaults."""
        tool.ToolOptions.__init__(self, name, person_id)
        # Option -> default. folder: the findings folder (no default; the
        # tool needs one). dryrun: 1 (the default, so that a bare run is
        # harmless) reports only; 0 imports.
        self.options_dict = {"folder": "", "dryrun": 1}
        # Option -> (syntax, help text, allowed values): Gramps's help text
        # for the options on the command line.
        self.options_help = {
            "folder": ("=path", "Folder holding records.txt and fixes.txt", "path"),
            "dryrun": ("=0/1", "1: only report what would be done", ["0", "1"]),
        }
