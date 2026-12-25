"""Reproduce DR-018's source breakdown from the November noise campaign.

Pass the campaign's SKY130A sky130.lib.spice. The CSV is written to stdout.
With --device-split, write instead the TT / 27 C thermal split by device group
at the nine diagnostic spots (input pair, mirror, tail and bias, second stage).
With --in-band, write the source-separated spectrum at all 17 spots from
100 Hz to 1 MHz for each paired corner. With --pair-control, compare the TT
card with a pair-only RNOIA substitution at 100 kHz. Requires ngspice 47.
"""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile


EXP = Path(__file__).resolve().parents[1]
RUN = "20261119-030444-02cc663-b6d61e"
SNAPSHOT = EXP / "netlist-snapshots" / f"{RUN}-psrr-noise"
# ngspice BSIM4 channel and internal resistance thermal terms, and resistor
# thermal noise. Exclude device totals to avoid counting their terms twice.
THERMAL = (".id", ".rd", ".rs", ".rg", ".rbps", ".rbpd", ".rbpb", ".rbsb", ".rbdb", "_thermal")
FLICKER = (".1overf", "_1overf")


def replay(row, lib, directory, sweep="dec 4 100k 17.78279410038923Meg", controls=""):
    # One additional quarter-decade above 10 MHz brackets endpoint minima.
    deck = directory / "check.cir"
    deck.write_text(f"""DR-018 source breakdown
.lib "{lib}" {row["corner"]}
.include "{SNAPSHOT / 'noise.spice'}"
.temp {row["temp_c"]}
.control
alter vdd={row["vdd_v"]}
set sqrnoise
{controls}
noise v(out) Vinp {sweep} 1
setplot noise1
set wr_vecnames
set wr_singlescale
set numdgt=15
wrdata spectrum.txt all
quit
.endc
.end
""")
    output = directory / "spectrum.txt"
    output.unlink(missing_ok=True)
    result = subprocess.run(["ngspice", "-n", "-b", deck], cwd=directory, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    if result.returncode or "error:" in result.stdout.lower() or not output.exists():
        raise RuntimeError(f"{row['corner']} at {row['temp_c']} C: {result.stdout}")
    with output.open() as f:
        names = f.readline().split()
        return [dict(zip(names, map(float, line.split()), strict=True)) for line in f]


def check_total(row, point):
    hz = point["frequency"]
    fleet_nv = float(row[f"en_nv_rthz@{hz:.4g}Hz"])
    nv = 1e9 * math.sqrt(point["inoise_spectrum"])
    if not math.isclose(nv, fleet_nv, rel_tol=5e-6):  # CSV prints six digits
        raise ValueError(f"{row['corner']} at {row['temp_c']} C, {hz:g} Hz: {nv} vs {fleet_nv}")


def source_powers(point):
    total = point["onoise_spectrum"]
    thermal = sum(v for name, v in point.items() if name.endswith(THERMAL))
    flicker = sum(v for name, v in point.items() if name.endswith(FLICKER))
    if not math.isclose(thermal + flicker, total, rel_tol=1e-6):
        raise ValueError("unaccounted source power in output noise spectrum")
    return total, thermal, flicker


def in_band_rows(row, points):
    for i, point in zip(range(17), points, strict=True):
        hz = point["frequency"]
        if not math.isclose(hz, 100 * 10 ** (i / 4), rel_tol=1e-9):
            raise ValueError(f"unexpected in-band frequency {hz:g} Hz at spot {i}")
        check_total(row, point)
        total, thermal, flicker = source_powers(point)
        density = 1e9 * math.sqrt(point["inoise_spectrum"])
        yield (row["corner"], row["temp_c"], row["vdd_v"], f"{hz:.8g}", f"{density:.6f}",
               f"{density * math.sqrt(thermal / total):.6f}", f"{100 * flicker / total:.4f}",
               *(f"{nv:.6f}" for nv in group_densities(point)))


def compare(row, points):
    if len(points) != 10:
        raise ValueError(f"expected 9 search spots and 1 upper neighbor, got {len(points)}")
    for point in points:
        check_total(row, point)
    index = min(range(9), key=lambda i: points[i]["inoise_spectrum"])
    if index == 0:
        raise ValueError("lower-edge minimum needs a lower neighbor")
    point = points[index]
    total, thermal, flicker = source_powers(point)
    density = 1e9 * math.sqrt(point["inoise_spectrum"])
    thermal_nv = density * math.sqrt(thermal / total)
    neighbor_db = max(abs(10 * math.log10(p["inoise_spectrum"] / point["inoise_spectrum"]))
                      for p in (points[index - 1], points[index + 1]))
    return (row["corner"], row["temp_c"], row["vdd_v"], f'{point["frequency"]:.8g}',
            f"{density:.6f}", f"{thermal_nv:.6f}", f"{100 * flicker / total:.4f}",
            f"{20 * math.log10(density / thermal_nv):.5f}", f"{neighbor_db:.5f}")


GROUPS = (("pair", ("xm1", "xm2")), ("mirror", ("xm3", "xm4")), ("tail_bias", ("xmb1", "xm5")),
          ("stage2", ("xm6", "xm7")))


GROUP_COLUMNS = tuple(f"{g}_thermal_nv_rthz" for g, _ in GROUPS) + ("other_thermal_nv_rthz",)


def group_densities(point):
    """Input-referred nV/rtHz, in GROUPS order followed by ungrouped sources."""
    thermal = {k: v for k, v in point.items() if k.endswith(THERMAL)}
    powers = []
    for _, names in GROUPS:
        prefixes = tuple(f"onoise.m.{name}." for name in names)
        powers.append(sum(v for k, v in thermal.items() if k.startswith(prefixes)))
    powers.append(sum(thermal.values()) - sum(powers))
    return [1e9 * math.sqrt(point["inoise_spectrum"] * max(power, 0) / point["onoise_spectrum"])
            for power in powers]


def device_split(points):
    rows = []
    for point in points[:9]:
        total, thermal, _ = source_powers(point)
        rows.append((f'{point["frequency"]:.8g}', f'{1e9 * math.sqrt(point["inoise_spectrum"]):.6f}',
                     f'{1e9 * math.sqrt(point["inoise_spectrum"] * thermal / total):.6f}',
                     *(f"{nv:.6f}" for nv in group_densities(point))))
    return rows


def pair_control(row, lib, directory):
    """Change only RNOIA of XM1/XM2 and read back their selected TT model bins."""
    pair = ("xm1", "xm2")
    devices = [f"m.{name}.msky130_fd_pr__nfet_01v8" for name in pair]
    models = [f"{name}:sky130_fd_pr__nfet_01v8__model.13" for name in pair]
    params = [f"@{model}[{param}]" for param in ("tnoimod", "rnoia") for model in models]
    params.extend(f"@{dev}[gm]" for dev in devices)
    for case, rnoia in (("campaign", 0.94), ("bsim4v5_default_rnoia", 0.577)):
        commands = []
        if case != "campaign":
            commands.extend(f"altermod {dev} rnoia={rnoia}" for dev in devices)
        # Recompute the operating point and record both devices after the substitution.
        bias = directory / "bias.txt"
        bias.unlink(missing_ok=True)
        commands.extend(("op", "set wr_singlescale", "set numdgt=15", "wrdata bias.txt " + " ".join(params)))
        point, = replay(row, lib, directory, sweep="lin 1 100k 100k", controls="\n".join(commands))
        _, mode1, mode2, r1, r2, gm1, gm2 = map(float, bias.read_text().split())
        if (mode1, mode2) != (1, 1) or not all(math.isclose(r, rnoia) for r in (r1, r2)):
            raise ValueError(f"unexpected pair model parameters for {case}")
        if case == "campaign":
            check_total(row, point)
        output, thermal, _ = source_powers(point)
        gain = math.sqrt(output / point["inoise_spectrum"])
        channel = sum(point[f"onoise.{dev}.id"] for dev in devices)
        pair_nv = group_densities(point)[0]
        yield (case, f"{r1:g}", f"{gm1 * 1e6:.6f}", f"{gm2 * 1e6:.6f}", f"{gain:.8f}",
               f"{1e9 * math.sqrt(channel) / gain:.6f}", f"{pair_nv:.6f}", f"{1e9 * math.sqrt(thermal) / gain:.6f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model_library", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--device-split", action="store_true")
    mode.add_argument("--in-band", action="store_true")
    mode.add_argument("--pair-control", action="store_true")
    args = parser.parse_args()
    lib = args.model_library.resolve()
    record = json.loads((EXP / "records" / f"{RUN}-psrr-noise.json").read_text())
    model_sha = record["benches"]["noise"]["backend_remote"]["runner_models_lib_sha256"]
    if hashlib.sha256(lib.read_bytes()).hexdigest() != model_sha:
        parser.error("model library hash differs from the November fleet run")
    writer = csv.writer(sys.stdout, lineterminator="\n")
    if args.device_split or args.pair_control:
        with (EXP / "records" / f"{RUN}-noise.csv").open() as f, tempfile.TemporaryDirectory() as tmp:
            row = next(r for r in csv.DictReader(f) if (r["corner"], r["temp_c"]) == ("tt", "27"))
            if args.pair_control:
                writer.writerow(("case", "pair_rnoia", "gm1_uS", "gm2_uS", "signal_gain",
                                 "pair_id_nv_rthz", "pair_thermal_nv_rthz", "thermal_nv_rthz"))
                writer.writerows(pair_control(row, lib, Path(tmp)))
                return
            points = replay(row, lib, Path(tmp))
        compare(row, points)  # verify the replayed spots against the fleet
        writer.writerow(("selected_hz", "total_nv_rthz", "thermal_nv_rthz",
                         *GROUP_COLUMNS))
        writer.writerows(device_split(points))
        return
    columns = ("corner", "temp_c", "vdd_v", "frequency_hz" if args.in_band else "selected_hz",
               "total_nv_rthz", "thermal_nv_rthz", "flicker_pct_power")
    extra = GROUP_COLUMNS if args.in_band else ("total_over_thermal_db", "max_neighbor_delta_db")
    writer.writerow((*columns, *extra))
    with (EXP / "records" / f"{RUN}-noise.csv").open() as f, tempfile.TemporaryDirectory() as tmp:
        for row in csv.DictReader(f):
            if args.in_band:
                points = replay(row, lib, Path(tmp), sweep="dec 4 100 1Meg")
                writer.writerows(in_band_rows(row, points))
            else:
                writer.writerow(compare(row, replay(row, lib, Path(tmp))))


if __name__ == "__main__":
    main()
