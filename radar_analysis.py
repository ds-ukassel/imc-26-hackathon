import matplotlib.pyplot as plt
import pandas as pd


def join_and_compare(
    outage_frame: pd.DataFrame, traffic_frame: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    if outage_frame.empty or traffic_frame.empty:
        return pd.DataFrame(), pd.DataFrame()

    events = outage_frame.reset_index(names="event_key")
    joined = traffic_frame.merge(events, on="asn", how="inner")
    joined = joined.dropna(subset=["timestamp", "start_time"])
    latest_sample = traffic_frame["timestamp"].max()
    joined["event_end"] = joined["end_time"].fillna(latest_sample)
    joined["hours_from_start"] = (
        joined["timestamp"] - joined["start_time"]
    ).dt.total_seconds() / 3600
    joined["during_outage"] = joined["timestamp"].between(
        joined["start_time"], joined["event_end"], inclusive="both"
    )
    joined = joined[
        (joined["timestamp"] >= joined["start_time"] - pd.Timedelta(hours=24))
        & (joined["timestamp"] <= joined["event_end"] + pd.Timedelta(hours=24))
    ].copy()

    comparisons = []
    for _, event in outage_frame.iterrows():
        event_asn = str(event["asn"])
        start_time = event["start_time"]
        end_time = event["end_time"]
        asn_traffic = traffic_frame[traffic_frame["asn"] == event_asn]
        pre = asn_traffic[
            (asn_traffic["timestamp"] >= start_time - pd.Timedelta(hours=24))
            & (asn_traffic["timestamp"] < start_time)
        ]["value"]
        post = pd.Series(dtype="float64")
        if pd.notna(end_time):
            post = asn_traffic[
                (asn_traffic["timestamp"] >= end_time)
                & (asn_traffic["timestamp"] < end_time + pd.Timedelta(hours=24))
            ]["value"]
        pre_mean = pre.mean()
        post_mean = post.mean()
        comparisons.append(
            {
                "outage_id": event["outage_id"],
                "asn": event_asn,
                "start_time": start_time,
                "pre_mean": pre_mean,
                "post_mean": post_mean,
                "traffic_delta": post_mean - pre_mean,
                "traffic_delta_pct": (
                    (post_mean / pre_mean - 1) * 100
                    if pd.notna(pre_mean) and pre_mean != 0 and pd.notna(post_mean)
                    else None
                ),
            }
        )
    return joined, pd.DataFrame(comparisons)


def plot_signals(
    outage_frame: pd.DataFrame,
    traffic_frame: pd.DataFrame,
    comparisons: pd.DataFrame,
) -> None:
    if traffic_frame.empty:
        print("No bot traffic time-series data was returned.")
        return

    signal_asns = set(traffic_frame.loc[traffic_frame["value"].ne(0), "asn"])
    no_signal_asns = sorted(set(traffic_frame["asn"]) - signal_asns)
    if no_signal_asns:
        print(
            "No bot traffic signal returned for ASNs: "
            + ", ".join(f"AS{asn}" for asn in no_signal_asns)
        )

    padding = pd.Timedelta(days=7)
    for asn in sorted(signal_asns):
        asn_series = traffic_frame[traffic_frame["asn"] == asn].sort_values("timestamp")
        asn_events = outage_frame[outage_frame["asn"] == asn].sort_values("start_time")
        if asn_events.empty:
            continue

        plot_windows = []
        for event in asn_events.itertuples(index=False):
            event_end = (
                asn_series["timestamp"].max()
                if pd.isna(event.end_time)
                else event.end_time
            )
            window_start = event.start_time - padding
            window_end = event_end + padding
            if plot_windows and window_start <= plot_windows[-1][1]:
                plot_windows[-1][1] = max(plot_windows[-1][1], window_end)
                plot_windows[-1][2].append((event.start_time, event_end))
            else:
                plot_windows.append(
                    [window_start, window_end, [(event.start_time, event_end)]]
                )

        for window_start, window_end, event_intervals in plot_windows:
            series = asn_series[
                asn_series["timestamp"].between(window_start, window_end)
            ]
            if series.empty:
                continue
            fig, ax = plt.subplots(figsize=(10, 3))
            ax.plot(series["timestamp"], series["value"], marker=".", linewidth=1)
            for index, (start_time, end_time) in enumerate(event_intervals):
                ax.axvspan(
                    start_time,
                    end_time,
                    color="tomato",
                    alpha=0.2,
                    label="Outage" if index == 0 else "_nolegend_",
                )
            normalization = series["normalization"].dropna()
            unit = series["unit"].dropna()
            y_label = normalization.iloc[0] if not normalization.empty else "API value"
            unit_label = unit.iloc[0] if not unit.empty else "requests"
            ax.set(
                title=f"AS{asn}: bot traffic around outage",
                ylabel=f"{y_label} ({unit_label})",
            )
            ax.set_xlabel("UTC time")
            ax.legend()
            fig.autofmt_xdate()
            plt.show()

    measured = comparisons[comparisons["asn"].isin(signal_asns)]
    complete = measured.dropna(subset=["pre_mean", "post_mean"])
    by_asn = complete.groupby("asn")[["pre_mean", "post_mean"]].mean().head(15)
    if not by_asn.empty:
        by_asn.plot(kind="bar", figsize=(12, 4), ylabel="Mean bot traffic (API units)")
        plt.title("Mean bot traffic before vs. after outage")
        plt.xticks(rotation=45, ha="right")
        plt.tight_layout()
        plt.show()
    else:
        print("No ASNs have bot traffic measurements for both comparison windows.")

    outage_counts = outage_frame.groupby("asn").size().to_frame("outage_count")
    traffic_change = (
        measured.groupby("asn")["traffic_delta_pct"].mean().to_frame("mean_delta_pct")
    )
    ranking = pd.concat([outage_counts, traffic_change], axis=1).dropna(
        subset=["mean_delta_pct"]
    )
    ranking = ranking.sort_values("outage_count", ascending=False)
    if not ranking.empty:
        ax = ranking.plot.scatter(x="outage_count", y="mean_delta_pct", figsize=(8, 5))
        for asn, row in ranking.head(15).iterrows():
            ax.annotate(asn, (row["outage_count"], row["mean_delta_pct"]))
        ax.set(
            title="Affected ASNs: outage count vs. bot traffic change",
            xlabel="Recent outage events",
            ylabel="Mean post-outage change (%)",
        )
        plt.tight_layout()
        plt.show()
    else:
        print("No outage events have measurable pre/post bot traffic changes.")
