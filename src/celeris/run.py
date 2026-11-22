"""Pipeline entry point: python -m celeris.run [clean|anomalies|drivers|backtest|forecast|all]"""
import sys
import time
import warnings

# NaN-slice warnings from series without enough history are expected and handled downstream
warnings.filterwarnings("ignore", category=RuntimeWarning)
warnings.filterwarnings("ignore", category=FutureWarning)


def main(argv):
    step = argv[1] if len(argv) > 1 else "all"
    steps = ["clean", "anomalies", "drivers", "level", "backtest", "ablation", "forecast", "ev_switch", "sanity", "dashboard", "insights", "review", "report"] if step == "all" else [step]
    for s in steps:
        t = time.time()
        if s == "clean":
            from . import clean
            print("clean:", clean.run())
        elif s == "anomalies":
            from . import anomalies
            print("anomalies:", anomalies.run())
        elif s == "drivers":
            from . import drivers, price_effects
            print("drivers:", drivers.run())
            print("price effects:", {k: v for k, v in price_effects.run().items() if k != "conclusion"})
        elif s == "backtest":
            from . import backtest
            print("backtest:", backtest.run())
        elif s == "level":
            from . import level_test
            print("level:", level_test.run())
        elif s == "ablation":
            from . import ablation
            print("ablation:", ablation.run())
        elif s == "sanity":
            from . import sanity
            print("sanity:", sanity.run())
        elif s == "dashboard":
            from . import dashboard
            print("dashboard:", dashboard.run())
        elif s == "insights":
            from . import insights
            print("insights:", insights.run())
        elif s == "report":
            from . import report
            print("report:", report.run())
        elif s == "review":
            from . import review_data, review_planning, review_validation
            for name, m in [("data", review_data), ("validation", review_validation), ("planning", review_planning)]:
                m.run()
                print("review", name, "written")
        elif s == "ev_switch":
            from . import ev_switch
            print("ev switch:", ev_switch.run())
        elif s == "forecast":
            from . import forecast
            print("forecast:", forecast.run())
        print(f"  {s} took {time.time() - t:.0f}s")


if __name__ == "__main__":
    main(sys.argv)
