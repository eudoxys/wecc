"""Command line interface

See `wecc` for the command syntax.

Examples
--------

    wecc weather NV 2023

adds any missing 2023 weather files for the Nevada counties, reporting each
county as it goes, then a summary such as

    NV 2023: 17 added

See `wecc.weather` for details.

    wecc loads NV 2018

adds any missing 2018 reference load files and load estimates for the Nevada
counties, then a summary such as

    NV 2018: 17 added

See `wecc.loads` for details.

    wecc build -o peak

builds the transmission network model at the hour of the highest load, prints
its summary, and writes the PYPOWER case and tables to the folder `peak`. See
`wecc.model` for details.

    wecc opf --year 2025 --month 8

runs an AC optimal power flow at the hour of highest load of the month, and prints
the flow of the DC lines. See `wecc.model.optimize` for details.

    wecc arras --year 2025 --month 8

saves August 2025 as an Arras Energy project and prints its path. See `wecc.arras`
for details.
"""

import sys
import argparse
import logging
import warnings

_logger = logging.getLogger(__file__)

def _common() -> argparse.ArgumentParser:
    """@private Options accepted both before and after the command"""
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("-d","--debug",action="store_true",default=argparse.SUPPRESS,
        help="enable debug logging and traceback on exceptions")
    common.add_argument("-w","--warning",action="store_true",default=argparse.SUPPRESS,
        help="enable warning messages from python")
    return common

def main(argv:list[str]|None=None) -> int:
    """Command line entry point

    Arguments
    ---------

      - `argv`: command line arguments (default `sys.argv[1:]`)

    Returns
    -------

      - `int`: exit code (0 on success, 1 on failure, including any county
        that failed to update)
    """
    common = _common()
    parser = argparse.ArgumentParser(prog="wecc",parents=[common],
        epilog="See https://www.eudoxys.com/wecc for full documentation.")
    parser.add_argument("--version",action="version",version=f"%(prog)s {sys.modules[__package__].__version__}")
    commands = parser.add_subparsers(dest="command",required=True,metavar="COMMAND")

    weather = commands.add_parser("weather",parents=[common],
        help="add or refresh county weather data for a WECC state and year",
        description="Add or refresh the county weather files wecc/weather/STATE/COUNTY/W_YEAR.csv.gz")
    weather.add_argument("state",type=str.upper,help="WECC state abbreviation, e.g., CA")
    weather.add_argument("year",type=int,help="weather year, e.g., 2023")
    weather.add_argument("-r","--refresh",action="store_true",
        help="download and rewrite files that already exist")
    weather.add_argument("-q","--quiet",action="store_true",
        help="do not report progress per county")

    loads = commands.add_parser("loads",parents=[common],
        help="add or refresh county load data for a WECC state and year",
        description="Add or refresh the county load files in wecc/loads/STATE/COUNTY/ "
            "(2018 reference data and Estimate_YEAR.csv.gz)")
    loads.add_argument("state",type=str.upper,help="WECC state abbreviation, e.g., CA")
    loads.add_argument("year",type=int,help="load year, e.g., 2018 (reference data) or 2023 (estimate only)")
    loads.add_argument("-r","--refresh",action="store_true",
        help="rebuild and rewrite files that already exist")
    loads.add_argument("-q","--quiet",action="store_true",
        help="do not report progress per county")

    build = commands.add_parser("build",parents=[common],
        help="build the transmission network model and write its files",
        description="Build the WECC network model for an hour, print its summary, and write its files")
    build.add_argument("-t","--time",help="UTC hour, e.g., '2025-08-22 00:00' (default is the peak hour of August 2025)")
    build.add_argument("-o","--output",default="wecc_model",help="output folder (default %(default)s)")

    arras = commands.add_parser("arras",parents=[common],
        help="save a month of the network model as an Arras Energy project",
        description="Save a month as an Arras Energy project for CVXOPF and QSTS, and print its path")
    optimum = commands.add_parser("opf",parents=[common],
        help="find the flow of the DC lines at the peak of a month",
        description="Run an AC optimal power flow of the full network at the hour of highest load of a month")
    for command in (arras,optimum):
        command.add_argument("-y","--year",type=int,default=2025,help="year, 2019 or later (default %(default)s)")
        command.add_argument("-m","--month",type=int,default=8,help="month, 1 to 12 (default %(default)s)")
    arras.add_argument("-r","--root",default="~/arras-projects",help="folder of the projects (default %(default)s)")
    arras.add_argument("-n","--name",help="name of the project (default 'wecc_YYYY_MM')")
    arras.add_argument("-k","--kv",type=float,default=230,help="lowest voltage of the network in kV (default %(default)s)")
    arras.add_argument("--share",type=float,default=1/3,
        help="least share of an equivalent of lower-voltage lines: 0 for all, 2 for only those that join parts (default 1/3)")
    arras.add_argument("--storage",action="store_true",help="put storage in service in the CVXOPF model")
    arras.add_argument("--overwrite",action="store_true",help="replace the models and data of an existing project")

    args = parser.parse_args(argv)
    debug = getattr(args,"debug",False)

    logging.basicConfig(level=logging.DEBUG if debug else logging.WARNING,format="%(message)s")
    if not getattr(args,"warning",False):
        warnings.simplefilter("ignore")

    try:

        match args.command:

            case "weather" | "loads":

                # pylint: disable=import-outside-toplevel
                if args.command == "weather":
                    from wecc import weather as module
                else:
                    from wecc import loads as module
                if not args.quiet and not debug:
                    logging.getLogger(module.__file__).setLevel(logging.INFO)
                summary = module.update(args.state,args.year,refresh=args.refresh)
                counts = summary.status.value_counts()
                print(f"{args.state} {args.year}: "
                    + ", ".join(f"{counts[x]} {x}" for x in module.STATUS if x in counts))
                failed = summary[summary.status=="failed"]
                for county,row in failed.iterrows():
                    print(f"ERROR [wecc]: {args.state} {county} {args.year}: {row.message}",file=sys.stderr)
                return 1 if len(failed) else 0

            case "build":

                from wecc.model import Model # pylint: disable=import-outside-toplevel
                model = Model(args.time)
                print(model.summary().to_string())
                model.write(args.output)
                return 0

            case "opf":

                from wecc.model import assemble,optimize # pylint: disable=import-outside-toplevel
                result = optimize(assemble(args.year,args.month))
                print(f"time {result['time']}")
                for name,flow in result["dc_MW"].items():
                    print(f"{name} {flow:.0f} MW")
                print(f"cost {result['cost']:.0f} $/h")
                print(f"losses {result['losses_MW']:.0f} MW")
                return 0

            case "arras":

                from wecc.arras import save # pylint: disable=import-outside-toplevel
                print(save(args.year,args.month,args.root,args.name,kv=args.kv,share=args.share,
                    storage=args.storage,overwrite=args.overwrite))
                return 0

        raise ValueError(f"command {args.command} not implemented")

    except Exception as err: # pylint: disable=broad-exception-caught
        if debug:
            raise
        print(f"ERROR [wecc]: {err}",file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())
