"""Command line: `flybrain download`, `flybrain build`, `flybrain info`, `flybrain export --web DIR`
(or `python -m flybrain ...`)."""
from __future__ import annotations

import argparse
from pathlib import Path

from . import __version__
from .data import DATA, FILES, RELEASE_URL, download, has_data


class _SingleValueAction(argparse.Action):
    """Store a scalar option, rejecting a repeated occurrence.

    Plain ``argparse`` silently keeps the last value when a scalar
    option is given twice, so a duplicated flag (for example from a
    copied command line) would quietly discard the first value
    instead of failing closed like the rest of this CLI.
    """

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: object,
        option_string: str | None = None,
    ) -> None:
        seen = getattr(namespace, "_single_value_options_seen", None)
        if seen is None:
            seen = set()
            namespace._single_value_options_seen = seen
        if self.dest in seen:
            parser.error(f"argument {option_string}: may only be given once")
        seen.add(self.dest)
        setattr(namespace, self.dest, values)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="flybrain", description="The MaleCNS fruit fly connectome as a spiking network.")
    parser.add_argument("--version", action="version", version=f"flybrain {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    fetch = sub.add_parser("download", help="fetch the prebuilt brain files (~260 MB)")
    fetch.add_argument(
        "--data", type=Path, default=DATA, help=f"where to put them (default {DATA}, or $FLY_DATA)", action=_SingleValueAction,
    )
    fetch.add_argument(
        "--url", default=RELEASE_URL, help="base URL of the files (or $FLYBRAIN_DATA_URL)", action=_SingleValueAction,
    )
    fetch.add_argument("--force", action="store_true", help="download again even if the files are there")

    build = sub.add_parser("build", help="download MaleCNS v1.0 (~1.1 GB) and build the brain files from it")
    build.add_argument(
        "--data", type=Path, default=DATA, help=f"data folder (default {DATA}, or $FLY_DATA)", action=_SingleValueAction,
    )

    info = sub.add_parser("info", help="show the data folder and whether a GPU is usable")
    info.add_argument("--data", type=Path, default=DATA, action=_SingleValueAction)

    export = sub.add_parser("export", help="write compact brain files a web page can run (see flybrain/web.py)")
    export.add_argument(
        "--web", type=Path, required=True, help="folder to write weights.bin and meta.bin (gzipped) to", action=_SingleValueAction,
    )
    export.add_argument("--data", type=Path, default=DATA, action=_SingleValueAction)
    export.add_argument("--sensory-input", action="store_true",
                        help="keep synapses onto sensory neurons (default: drop them, as FlyBrain(sensory_input=False))")

    args = parser.parse_args(argv)
    if args.command == "export":
        from .web import export_web
        print(export_web(args.web, args.data, sensory_input=args.sensory_input))
    elif args.command == "download":
        download(args.data, args.url, force=args.force)
        print(f"brain files in {args.data}")
    elif args.command == "build":
        try:
            from .build import build as build_brain
        except ImportError as e:
            raise SystemExit(f"building needs pandas and pyarrow ({e}): pip install \"flybrain[build]\"")
        build_brain(args.data)
    else:
        from .brain import cuda_available
        print(f"flybrain {__version__}")
        print(f"data folder: {args.data}")
        for name in FILES:
            path = args.data / name
            print(f"  {name}: {f'{path.stat().st_size / 1e6:,.0f} MB' if path.exists() else 'missing'}")
        if not has_data(args.data):
            print("  run `flybrain download` (or just create a FlyBrain) to fetch them")
        gpu = "available" if cuda_available() else 'not available (pip install "flybrain[gpu]")'
        print(f"cuda: {gpu}")


if __name__ == "__main__":
    main()
