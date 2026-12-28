"""Write results/budget-ledger.csv (#45) from the saved development counts. Offline."""

import csv
from pathlib import Path

CAP = 3_000_000
# stage: (calls, input, output, sentences, evaluation outcomes, source)
PAST = {
    "A": (30, 9_193, 15_316, 30, 300, "dev-v1 table 800b05c"),
    "B": (31, 11_863, 31_746, 30, 300, "dev-v1 table 800b05c; one attempt unknown"),
    "C verification": (30, 10_504, 20_643, 30, 300, "dev-v1 table 800b05c; A not included"),
    "D KGGen": (83, 33_437, 24_922, 5, 100, "kggen-audit d462966"),
}
# Reported total only (docs/extraction-interface.md at 51a692b); kept out of the forecast.
PROBES = 371
UNKNOWN = [
    "failed B attempt (connection error)",
    "first one-sentence smoke test",
    "gateway totals and unmatched probes (overlap with #17 and #37 unchecked)",
]
FIELDS = ["category", "stage", "calls", "input_tokens", "output_tokens", "total_tokens", "source"]


def rows() -> list[dict[str, object]]:
    out: list[dict[str, object]] = []

    def add(
        category: str,
        stage: str,
        calls: object,
        tin: object,
        tout: object,
        total: object,
        source: str,
    ) -> None:
        out.append(
            dict(zip(FIELDS, (category, stage, calls, tin, tout, total, source), strict=True))
        )

    for stage, (calls, tin, tout, _, _, source) in PAST.items():
        add("known_past", stage, calls, tin, tout, tin + tout, source)
    add("known_past", "November probes", "", "", "", PROBES, "extraction-interface.md 51a692b")
    for name in UNKNOWN:
        add("unknown_past", name, "", "", "", "", "not counted as zero")
    forecast = 0
    for stage, (calls, tin, tout, n, planned, _) in PAST.items():
        scale = [round(x * planned / n) for x in (calls, tin, tout)]
        total = round((tin + tout) * planned / n)
        forecast += total
        add("forecast", stage, *scale, total, f"mean of {n} sentences x {planned}")
    reserve = round(forecast * 0.2)
    past = PROBES + sum(tin + tout for _, tin, tout, *_ in PAST.values())
    add("reserve", "20% of forecast", "", "", "", reserve, "")
    add(
        "headroom",
        "cap minus known past, forecast, reserve",
        "",
        "",
        "",
        CAP - past - forecast - reserve,
        "unknown past usage comes out of this",
    )
    return out


def main() -> None:
    path = Path("results/budget-ledger.csv")
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows())
    for row in rows():
        print(row["category"], row["stage"], row["total_tokens"], sep=" | ")


if __name__ == "__main__":
    main()
