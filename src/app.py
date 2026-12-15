import glob, os, shutil, subprocess, sys

SRC = os.path.dirname(os.path.abspath(__file__))


def ask_yes(question, default=True):
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        a = input(f"{question} {hint} ").strip().lower()
        if a == "":
            return default
        if a in ("y", "yes", "j", "ja"):
            return True
        if a in ("n", "no", "nei"):
            return False
        print("  Please answer y or n.")


def ask_number(question, default):
    a = input(f"{question} [{default}] ").strip().replace(",", ".")
    try:
        return float(a) if a else default
    except ValueError:
        print("  Not a number, using default.")
        return default


def pick_file():
    files = sorted(glob.glob("data/*.gpx"))
    if not files:
        sys.exit("No .gpx files found in data/. Put one there and try again.")
    print("\nWhich race?")
    for i, f in enumerate(files, 1):
        print(f"  {i}) {os.path.basename(f)}")
    while True:
        a = input("Number: ").strip()
        if a.isdigit() and 1 <= int(a) <= len(files):
            return files[int(a) - 1]
        print("  Pick a number from the list.")


def run(script, *args):
    cmd = [sys.executable, os.path.join(SRC, script), *map(str, args)]
    if subprocess.run(cmd).returncode != 0:
        sys.exit(f"{script} failed, see the error above.")


if __name__ == "__main__":
    gpx = pick_file()
    name = os.path.splitext(os.path.basename(gpx))[0]

    print()
    size = ask_number("Size in mm?", 140)
    flags = ["--size", size]
    if ask_yes("Add buildings?"):
        flags.append("--buildings")
    if ask_yes("Add roads?"):
        flags.append("--roads")
    if ask_yes("Add terrain (hills)?", default=False):
        flags += ["--exag", ask_number("  How much exaggeration?", 2)]
    if ask_yes("Add a frame with text?"):
        flags.append("--frame")
        title = input("  Title (e.g. race name): ").strip()
        if title:
            flags += ["--title", title]
    if ask_yes("Hide start and finish (privacy)?"):
        flags += ["--privacy", ask_number("  How many metres at each end?", 200)]
    if ask_yes("Holes for magnets on the back?", default=False):
        flags += ["--magnets",
                "--magnet-d", ask_number("  Magnet diameter (mm)?", 8),
                "--magnet-h", ask_number("  Magnet thickness (mm)?", 2)]

    print("\nFetching terrain...")
    run("terrain.py", gpx)
    print("Building model...")
    run("build.py", gpx, *flags)

    out = f"output/{name}.3mf"
    shutil.move("output/race.3mf", out)
    print(f"\nDone! {out} is ready.")