"""Nine fast replicas and a slow one that serves a tenth as much: what is the p95 of the service?"""

from __future__ import annotations

import json

from velopt.measurement.mergeable_histogram import Histogram, baseline
from velopt.measurement.mergeable_histogram.benchmark import replicas


def main() -> None:
    data = replicas(9_100)
    sent = []
    for values in data:
        own = Histogram()
        for value in values:
            own.add(value)
        sent.append(json.dumps(own.as_dict()))
    service = Histogram()
    service.merge(*(Histogram.from_dict(json.loads(text)) for text in sent))
    print(f"{service.count:,} latencies from {len(data)} replicas")
    print(f"  mean of the ten p95:   {baseline.mean_of_percentiles(data, 0.95) * 1000:7.1f} ms")
    print(f"  p95 of all the values: {baseline.pooled_percentile(data, 0.95) * 1000:7.1f} ms")
    print(f"  p95 of the merged histogram: {(service.quantile(0.95) or 0) * 1000:.1f} ms")
    values_text = sum(len(json.dumps(values)) for values in data)
    print(f"  sent as histograms: {sum(map(len, sent)):,} bytes, as values: {values_text:,} bytes")


if __name__ == "__main__":
    main()
