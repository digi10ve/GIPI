#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from gipi_models import GPParseError
from gp_parser_universal import parse_gp_universal as parse_gp5_metadata
from gipi_midi_skeleton import build_midi_type1_skeleton


@dataclass
class FileResult:
    file: str
    success: bool
    error: str | None
    note_count: int
    tempo_events: int
    time_signature_events: int


def _collect_input_files(input_path: Path) -> list[Path]:
    if input_path.is_file():
        return [input_path]
    patterns = ("*.gp5", "*.GP5", "*.gp", "*.gpx", "*.gp4", "*.gp3")
    files: list[Path] = []
    for pattern in patterns:
        files.extend(input_path.rglob(pattern))
    files = sorted({file.resolve() for file in files})
    return [Path(file) for file in files]


def run_batch_validation(
    input_path: Path,
    output_dir: Path,
    encoding: str = "latin-1",
) -> dict:
    files = _collect_input_files(input_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    results: list[FileResult] = []
    for file_path in files:
        try:
            metadata = parse_gp5_metadata(file_path, encoding=encoding)
            midi_path = output_dir / f"{file_path.stem}.mid"
            build_midi_type1_skeleton(metadata, midi_path)
            note_count = sum(len(track.notes) for track in metadata.tracks)
            results.append(
                FileResult(
                    file=str(file_path),
                    success=True,
                    error=None,
                    note_count=note_count,
                    tempo_events=len(metadata.tempo_events),
                    time_signature_events=len(metadata.time_signature_events),
                )
            )
        except (GPParseError, ValueError, OSError) as exc:
            results.append(
                FileResult(
                    file=str(file_path),
                    success=False,
                    error=str(exc),
                    note_count=0,
                    tempo_events=0,
                    time_signature_events=0,
                )
            )

    total = len(results)
    success_count = sum(1 for item in results if item.success)
    success_rate = (success_count / total * 100.0) if total else 0.0
    return {
        "input": str(input_path),
        "output_dir": str(output_dir),
        "total_files": total,
        "success_count": success_count,
        "failed_count": total - success_count,
        "success_rate_percent": round(success_rate, 2),
        "results": [asdict(item) for item in results],
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Batch-validate GP -> MIDI conversion and report success rate."
    )
    parser.add_argument("input_path", help="GP file or directory of GP files")
    parser.add_argument(
        "-o",
        "--output-dir",
        default="validation_out",
        help="Directory where generated MIDI files are written",
    )
    parser.add_argument(
        "--report-json",
        default="validation_report.json",
        help="Output report path (JSON)",
    )
    parser.add_argument(
        "--min-success-rate",
        type=float,
        default=0.0,
        help="Exit with code 2 if success rate is below this percentage",
    )
    parser.add_argument(
        "--encoding",
        default="latin-1",
        help="String decoding for GP text fields (default: latin-1)",
    )
    args = parser.parse_args()

    report = run_batch_validation(
        input_path=Path(args.input_path),
        output_dir=Path(args.output_dir),
        encoding=args.encoding,
    )

    report_path = Path(args.report_json)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Total: {report['total_files']}")
    print(f"Success: {report['success_count']}")
    print(f"Failed: {report['failed_count']}")
    print(f"Success Rate: {report['success_rate_percent']}%")
    print(f"Report: {report_path.resolve()}")

    if report["success_rate_percent"] < args.min_success_rate:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
