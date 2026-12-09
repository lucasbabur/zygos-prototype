"""`zygos <step>`: download, preprocess, train, evaluate, simulate, export, report, or all."""
import argparse
import sys
import time


def _download():
    from zygos.data.download import download_all
    download_all()


def _preprocess():
    from zygos.data.preprocess import preprocess
    preprocess()


def _train():
    from zygos.train.train import train_all
    train_all()


def _evaluate():
    from zygos.eval.evaluate import evaluate_all
    evaluate_all()


def _simulate():
    from zygos.eval.simulate import simulate
    simulate()


def _export():
    from zygos.export.bundle import export_bundle
    export_bundle()


def _report():
    from zygos.eval.report import write_report
    write_report()


STEPS = {"download": _download, "preprocess": _preprocess, "train": _train, "evaluate": _evaluate,
         "simulate": _simulate, "export": _export, "report": _report}


def main() -> None:
    parser = argparse.ArgumentParser(prog="zygos", description=__doc__)
    parser.add_argument("step", choices=[*STEPS, "all"])
    step = parser.parse_args().step
    sys.stdout.reconfigure(line_buffering=True)  # live progress when piped to a log
    for name in STEPS if step == "all" else [step]:
        t0 = time.time()
        print(f"== {name}")
        STEPS[name]()
        print(f"== {name} done in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
