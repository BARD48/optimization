# What was measured here

CPython 3.12.16, Linux 6.6.114.1, x86_64, 20 logical processors, with the compiled extension.

Before anything was timed, the answer of every variant was compared with its reference's, by the
rule that its suite states. Times are medians of 5 mirrored rounds (A B B A) on synthetic
data. "Python peak" is what Python itself allocated during one separate run; "process peak" is what
a fresh process needed on top of the same process without the run. "vs ref" is wall time divided by
the reference's, so below 1 is faster. A dash means not measured, never zero. These are small,
isolated operations: they say nothing about how much faster a whole program becomes, and
percentages of different rows must not be added up. Where a row says "see facts", the point of the
technique is not its speed but the observed facts.


| Technique | Data | Variant | Wall | vs ref | CPU | Python peak | Process peak | Observed facts |
|---|---|---|---:|---:|---:|---:|---:|---|
| `caching.absent_module` | small | search each time | 649 us | reference | 665 us | 5.4 KiB | 0 B | - |
| `caching.absent_module` | small | absence remembered | 74.1 us | 0.11 | 75.2 us | 5.0 KiB | 224.0 KiB | - |
| `caching.absent_module` | medium | search each time | 6.35 ms | reference | 6.52 ms | 23.6 KiB | 176.0 KiB | - |
| `caching.absent_module` | medium | absence remembered | 458 us | 0.07 | 460 us | 23.3 KiB | 0 B | - |
| `caching.absent_module` | large | search each time | 33.2 ms | reference | 32.9 ms | 105.7 KiB | 160.0 KiB | - |
| `caching.absent_module` | large | absence remembered | 2.21 ms | 0.07 | 2.21 ms | 105.3 KiB | 76.0 KiB | - |
| `caching.batch_reuse` | small | whole batch | 1.22 ms | reference | 1.22 ms | 15.2 KiB | 168.0 KiB | items_computed 120 |
| `caching.batch_reuse` | small | missing items | 370 us | 0.30 | 371 us | 10.6 KiB | 212.0 KiB | items_computed 24 |
| `caching.batch_reuse` | medium | whole batch | 11.1 ms | reference | 11.1 ms | 124.9 KiB | 236.0 KiB | items_computed 1100 |
| `caching.batch_reuse` | medium | missing items | 2.24 ms | 0.20 | 2.24 ms | 45.8 KiB | 0 B | items_computed 101 |
| `caching.batch_reuse` | large | whole batch | 85.7 ms | reference | 85.9 ms | 936.2 KiB | 1.0 MiB | items_computed 8400 |
| `caching.batch_reuse` | large | missing items | 13.9 ms | 0.16 | 14 ms | 201.4 KiB | 244.0 KiB | items_computed 381 |
| `caching.boundary_expiry` | small | lifetime of 2 hours | 4.46 ms | reference | 4.5 ms | 42.5 KiB | 0 B | wrong_answers 117, computed 401 |
| `caching.boundary_expiry` | small | lifetime of 5 minutes | 10.8 ms | 2.43 (see facts) | 11 ms | 43.0 KiB | 0 B | wrong_answers 2, computed 1695 |
| `caching.boundary_expiry` | small | 2 hours or the next boundary | 6.8 ms | 1.53 (see facts) | 6.82 ms | 47.2 KiB | 0 B | wrong_answers 0, computed 420 |
| `caching.boundary_expiry` | medium | lifetime of 2 hours | 26.5 ms | reference | 26.8 ms | 348.1 KiB | 320.0 KiB | wrong_answers 1737, computed 480 |
| `caching.boundary_expiry` | medium | lifetime of 5 minutes | 61.3 ms | 2.32 (see facts) | 61.7 ms | 348.7 KiB | 300.0 KiB | wrong_answers 48, computed 7320 |
| `caching.boundary_expiry` | medium | 2 hours or the next boundary | 35.9 ms | 1.35 (see facts) | 35.9 ms | 351.5 KiB | 248.0 KiB | wrong_answers 0, computed 530 |
| `caching.boundary_expiry` | large | lifetime of 2 hours | 136 ms | reference | 136 ms | 1.5 MiB | 2.1 MiB | wrong_answers 8678, computed 480 |
| `caching.boundary_expiry` | large | lifetime of 5 minutes | 193 ms | 1.41 (see facts) | 193 ms | 1.5 MiB | 1.9 MiB | wrong_answers 313, computed 10364 |
| `caching.boundary_expiry` | large | 2 hours or the next boundary | 178 ms | 1.30 (see facts) | 178 ms | 1.5 MiB | 1.5 MiB | wrong_answers 0, computed 533 |
| `caching.cache_prewarm` | small | filled by misses | 3.92 ms | reference | 3.98 ms | 22.1 KiB | 148.0 KiB | requests_that_waited 71, loads 71 |
| `caching.cache_prewarm` | small | most used keys first | 12.3 ms | 3.14 (see facts) | 7.44 ms | 66.9 KiB | 132.0 KiB | requests_that_waited 23, loads 91 |
| `caching.cache_prewarm` | medium | filled by misses | 21.6 ms | reference | 23.9 ms | 89.4 KiB | 92.0 KiB | requests_that_waited 356, loads 356 |
| `caching.cache_prewarm` | medium | most used keys first | 28.3 ms | 1.31 (see facts) | 25.2 ms | 135.9 KiB | 284.0 KiB | requests_that_waited 263, loads 360 |
| `caching.cache_prewarm` | large | filled by misses | 96.3 ms | reference | 96.2 ms | 395.2 KiB | 88.0 KiB | requests_that_waited 1468, loads 1468 |
| `caching.cache_prewarm` | large | most used keys first | 104 ms | 1.08 (see facts) | 98.5 ms | 420.1 KiB | 148.0 KiB | requests_that_waited 1369, loads 1468 |
| `caching.capability_probe` | small | try each time | 7.02 ms | reference | 7.02 ms | 48.7 KiB | 160.0 KiB | requests_sent 90 |
| `caching.capability_probe` | small | refusal remembered | 4.93 ms | 0.70 | 4.96 ms | 47.5 KiB | 0 B | requests_sent 63 |
| `caching.capability_probe` | medium | try each time | 70 ms | reference | 70.5 ms | 70.3 KiB | 80.0 KiB | requests_sent 900 |
| `caching.capability_probe` | medium | refusal remembered | 47.1 ms | 0.67 | 47.1 ms | 71.1 KiB | 20.0 KiB | requests_sent 603 |
| `caching.capability_probe` | large | try each time | 235 ms | reference | 234 ms | 124.6 KiB | 12.0 KiB | requests_sent 3000 |
| `caching.capability_probe` | large | refusal remembered | 157 ms | 0.67 | 157 ms | 125.4 KiB | 60.0 KiB | requests_sent 2003 |
| `caching.change_stamp` | small | load each time | 2.65 ms | reference | 2.64 ms | 389.6 KiB | 316.0 KiB | loads 10 |
| `caching.change_stamp` | small | stamp of whole rows | 11.4 ms | 4.29 | 11.3 ms | 568.2 KiB | 936.0 KiB | loads 2 |
| `caching.change_stamp` | small | stamp of two columns | 1.31 ms | 0.49 | 1.31 ms | 375.7 KiB | 460.0 KiB | loads 2 |
| `caching.change_stamp` | medium | load each time | 25.6 ms | reference | 25.6 ms | 3.6 MiB | 4.0 MiB | loads 10 |
| `caching.change_stamp` | medium | stamp of whole rows | 99.3 ms | 3.88 | 100 ms | 5.4 MiB | 5.8 MiB | loads 2 |
| `caching.change_stamp` | medium | stamp of two columns | 12.3 ms | 0.48 | 12.4 ms | 3.6 MiB | 4.1 MiB | loads 2 |
| `caching.change_stamp` | large | load each time | 79.7 ms | reference | 79.8 ms | 11.0 MiB | 11.6 MiB | loads 10 |
| `caching.change_stamp` | large | stamp of whole rows | 379 ms | 4.75 | 380 ms | 16.3 MiB | 21.9 MiB | loads 2 |
| `caching.change_stamp` | large | stamp of two columns | 38.1 ms | 0.48 | 38.7 ms | 11.0 MiB | 11.7 MiB | loads 2 |
| `caching.changed_step_replay` | small | run all | 5.64 ms | reference | 5.65 ms | 866.8 KiB | 1.1 MiB | steps_executed 25 |
| `caching.changed_step_replay` | small | changed steps | 4.14 ms | 0.73 | 4.15 ms | 409.4 KiB | 536.0 KiB | steps_executed 15 |
| `caching.changed_step_replay` | medium | run all | 55.5 ms | reference | 55.5 ms | 7.7 MiB | 8.6 MiB | steps_executed 25 |
| `caching.changed_step_replay` | medium | changed steps | 36.5 ms | 0.66 | 36.6 ms | 3.5 MiB | 3.8 MiB | steps_executed 15 |
| `caching.changed_step_replay` | large | run all | 247 ms | reference | 253 ms | 34.3 MiB | 38.3 MiB | steps_executed 25 |
| `caching.changed_step_replay` | large | changed steps | 156 ms | 0.63 | 157 ms | 15.3 MiB | 17.3 MiB | steps_executed 15 |
| `caching.compiled_cache` | small | compile each time | 14.9 ms | reference | 15.1 ms | 598.7 KiB | 124.0 KiB | compiled 50 |
| `caching.compiled_cache` | small | compiled once | 6.78 ms | 0.46 | 6.75 ms | 381.5 KiB | 168.0 KiB | compiled 20 |
| `caching.compiled_cache` | medium | compile each time | 60.1 ms | reference | 60.8 ms | 1.1 MiB | 512.0 KiB | compiled 200 |
| `caching.compiled_cache` | medium | compiled once | 8.35 ms | 0.14 | 8.43 ms | 381.5 KiB | 156.0 KiB | compiled 20 |
| `caching.compiled_cache` | large | compile each time | 176 ms | reference | 178 ms | 1.3 MiB | 624.0 KiB | compiled 600 |
| `caching.compiled_cache` | large | compiled once | 12.8 ms | 0.07 | 13 ms | 381.5 KiB | 264.0 KiB | compiled 20 |
| `caching.content_store` | small | start over | 11.8 ms | reference | 11.8 ms | 324.9 KiB | 0 B | computed 10 |
| `caching.content_store` | small | plain files | 189 us | 0.02 | 188 us | 30.6 KiB | 0 B | computed 0 |
| `caching.content_store` | small | content store | 294 us | 0.02 | 291 us | 31.9 KiB | 0 B | computed 0 |
| `caching.content_store` | medium | start over | 66.3 ms | reference | 66.5 ms | 396.5 KiB | 8.0 KiB | computed 20 |
| `caching.content_store` | medium | plain files | 481 us | 0.01 | 477 us | 95.3 KiB | 52.0 KiB | computed 0 |
| `caching.content_store` | medium | content store | 739 us | 0.01 | 739 us | 96.9 KiB | 0 B | computed 0 |
| `caching.content_store` | large | start over | 191 ms | reference | 191 ms | 525.5 KiB | 36.0 KiB | computed 40 |
| `caching.content_store` | large | plain files | 1.05 ms | 0.01 | 1.05 ms | 220.4 KiB | 28.0 KiB | computed 0 |
| `caching.content_store` | large | content store | 1.58 ms | 0.01 | 1.58 ms | 223.0 KiB | 4.0 KiB | computed 0 |
| `caching.cost_aware_eviction` | small | least recently used | 7.01 ms | reference | 7.08 ms | 39.3 KiB | 12.0 KiB | cost_of_misses 19664, misses 394 |
| `caching.cost_aware_eviction` | small | least worthy | 5.79 ms | 0.83 | 5.87 ms | 60.1 KiB | 0 B | cost_of_misses 14483, misses 317 |
| `caching.cost_aware_eviction` | medium | least recently used | 121 ms | reference | 119 ms | 329.7 KiB | 300.0 KiB | cost_of_misses 343534, misses 3520 |
| `caching.cost_aware_eviction` | medium | least worthy | 51 ms | 0.42 | 51.5 ms | 370.6 KiB | 308.0 KiB | cost_of_misses 119148, misses 2868 |
| `caching.cost_aware_eviction` | large | least recently used | 348 ms | reference | 349 ms | 1.0 MiB | 712.0 KiB | cost_of_misses 962640, misses 11028 |
| `caching.cost_aware_eviction` | large | least worthy | 151 ms | 0.43 | 149 ms | 1.1 MiB | 756.0 KiB | cost_of_misses 317348, misses 8794 |
| `caching.count_fingerprint` | small | load each time | 2.21 ms | reference | 2.21 ms | 184.7 KiB | 176.0 KiB | loads 10 |
| `caching.count_fingerprint` | small | count and latest | 547 us | 0.25 | 549 us | 364.4 KiB | 384.0 KiB | loads 2 |
| `caching.count_fingerprint` | small | change_stamp, for comparison | 1.23 ms | 0.56 | 1.24 ms | 364.6 KiB | 396.0 KiB | loads 2 |
| `caching.count_fingerprint` | medium | load each time | 26.8 ms | reference | 26.4 ms | 1.8 MiB | 1.9 MiB | loads 10 |
| `caching.count_fingerprint` | medium | count and latest | 6.4 ms | 0.24 | 6.36 ms | 3.6 MiB | 3.6 MiB | loads 2 |
| `caching.count_fingerprint` | medium | change_stamp, for comparison | 13.1 ms | 0.49 | 13.1 ms | 3.6 MiB | 3.6 MiB | loads 2 |
| `caching.count_fingerprint` | large | load each time | 69.6 ms | reference | 69.4 ms | 5.4 MiB | 5.4 MiB | loads 10 |
| `caching.count_fingerprint` | large | count and latest | 19.3 ms | 0.28 | 19.3 ms | 10.8 MiB | 10.6 MiB | loads 2 |
| `caching.count_fingerprint` | large | change_stamp, for comparison | 38.6 ms | 0.56 | 38.8 ms | 10.8 MiB | 11.2 MiB | loads 2 |
| `caching.dependency_validation` | small | cleared at any change | 3.22 ms | reference | 3.21 ms | 19.9 KiB | 0 B | computed 229 |
| `caching.dependency_validation` | small | dependencies checked | 1.2 ms | 0.37 | 1.21 ms | 39.1 KiB | 0 B | computed 42 |
| `caching.dependency_validation` | medium | cleared at any change | 23.8 ms | reference | 23.7 ms | 53.2 KiB | 120.0 KiB | computed 593 |
| `caching.dependency_validation` | medium | dependencies checked | 5.48 ms | 0.23 | 5.46 ms | 78.7 KiB | 28.0 KiB | computed 92 |
| `caching.dependency_validation` | large | cleared at any change | 115 ms | reference | 115 ms | 117.7 KiB | 84.0 KiB | computed 1120 |
| `caching.dependency_validation` | large | dependencies checked | 19.4 ms | 0.17 | 19.6 ms | 150.5 KiB | 148.0 KiB | computed 153 |
| `caching.distinct_requesters` | small | store at once | 3.94 ms | reference | 3.97 ms | 103.1 KiB | 68.0 KiB | stored 286, stored_for_one_caller 274, computed 286 |
| `caching.distinct_requesters` | small | after three callers | 5.35 ms | 1.36 (see facts) | 5.34 ms | 202.6 KiB | 196.0 KiB | stored 12, stored_for_one_caller 0, computed 320 |
| `caching.distinct_requesters` | medium | store at once | 40.1 ms | reference | 40.1 ms | 809.6 KiB | 740.0 KiB | stored 2896, stored_for_one_caller 2611, computed 2896 |
| `caching.distinct_requesters` | medium | after three callers | 45.5 ms | 1.14 (see facts) | 45.6 ms | 1.6 MiB | 1.7 MiB | stored 35, stored_for_one_caller 0, computed 2722 |
| `caching.distinct_requesters` | large | store at once | 156 ms | reference | 157 ms | 2.9 MiB | 2.8 MiB | stored 11230, stored_for_one_caller 9969, computed 11230 |
| `caching.distinct_requesters` | large | after three callers | 175 ms | 1.12 (see facts) | 175 ms | 6.1 MiB | 6.6 MiB | stored 90, stored_for_one_caller 0, computed 10190 |
| `caching.due_transitions` | small | look at all dates | 3.48 ms | reference | 3.51 ms | 68.1 KiB | 0 B | dates_reached 27, events 26 |
| `caching.due_transitions` | small | wait for the next date | 567 us | 0.16 | 568 us | 100.5 KiB | 160.0 KiB | dates_reached 27, events 26 |
| `caching.due_transitions` | medium | look at all dates | 82.7 ms | reference | 83 ms | 587.5 KiB | 444.0 KiB | dates_reached 211, events 163 |
| `caching.due_transitions` | medium | wait for the next date | 5.22 ms | 0.06 | 5.23 ms | 982.4 KiB | 852.0 KiB | dates_reached 211, events 163 |
| `caching.due_transitions` | large | look at all dates | 287 ms | reference | 287 ms | 940.0 KiB | 972.0 KiB | dates_reached 326, events 294 |
| `caching.due_transitions` | large | wait for the next date | 8.71 ms | 0.03 | 8.94 ms | 1.5 MiB | 1.4 MiB | dates_reached 326, events 294 |
| `caching.expiring_credential` | small | fetch each time | 3.09 ms | reference | 3.09 ms | 89.6 KiB | 216.0 KiB | fetches 300, refused_calls 0 |
| `caching.expiring_credential` | small | until refused | 1.89 ms | 0.61 (see facts) | 1.89 ms | 64.0 KiB | 340.0 KiB | fetches 20, refused_calls 10 |
| `caching.expiring_credential` | small | until shortly before the end | 2.14 ms | 0.69 (see facts) | 2.13 ms | 66.2 KiB | 424.0 KiB | fetches 4, refused_calls 0 |
| `caching.expiring_credential` | medium | fetch each time | 19.9 ms | reference | 20.3 ms | 475.9 KiB | 728.0 KiB | fetches 2000, refused_calls 0 |
| `caching.expiring_credential` | medium | until refused | 12 ms | 0.60 (see facts) | 12 ms | 295.3 KiB | 620.0 KiB | fetches 100, refused_calls 90 |
| `caching.expiring_credential` | medium | until shortly before the end | 13.6 ms | 0.68 (see facts) | 13.7 ms | 290.7 KiB | 484.0 KiB | fetches 28, refused_calls 0 |
| `caching.expiring_credential` | large | fetch each time | 70 ms | reference | 70.6 ms | 1.7 MiB | 1.9 MiB | fetches 7000, refused_calls 0 |
| `caching.expiring_credential` | large | until refused | 42 ms | 0.60 (see facts) | 42.2 ms | 1.0 MiB | 1.2 MiB | fetches 350, refused_calls 340 |
| `caching.expiring_credential` | large | until shortly before the end | 47.7 ms | 0.68 (see facts) | 47.8 ms | 1017.5 KiB | 1.3 MiB | fetches 94, refused_calls 0 |
| `caching.file_identity` | small | parse each time | 4.16 ms | reference | 4.2 ms | 157.8 KiB | 152.0 KiB | parsed 20 |
| `caching.file_identity` | small | parse when changed | 1.07 ms | 0.26 | 1.07 ms | 157.2 KiB | 208.0 KiB | parsed 2 |
| `caching.file_identity` | medium | parse each time | 42.7 ms | reference | 42.9 ms | 1.5 MiB | 1.9 MiB | parsed 20 |
| `caching.file_identity` | medium | parse when changed | 8.03 ms | 0.19 | 8.03 ms | 1.5 MiB | 1.6 MiB | parsed 2 |
| `caching.file_identity` | large | parse each time | 171 ms | reference | 171 ms | 5.9 MiB | 7.4 MiB | parsed 20 |
| `caching.file_identity` | large | parse when changed | 30.1 ms | 0.18 | 30.2 ms | 5.9 MiB | 7.0 MiB | parsed 2 |
| `caching.frequency_admission` | small | take everything | 6.79 ms | reference | 6.79 ms | 46.1 KiB | 0 B | hits 211, share_of_hits 0.234 |
| `caching.frequency_admission` | small | only if wanted more | 11.1 ms | 1.63 (see facts) | 11.1 ms | 44.7 KiB | 0 B | hits 300, share_of_hits 0.333 |
| `caching.frequency_admission` | medium | take everything | 98.2 ms | reference | 98.5 ms | 642.6 KiB | 228.0 KiB | hits 5012, share_of_hits 0.334 |
| `caching.frequency_admission` | medium | only if wanted more | 178 ms | 1.82 (see facts) | 178 ms | 609.3 KiB | 332.0 KiB | hits 5833, share_of_hits 0.389 |
| `caching.frequency_admission` | large | take everything | 159 ms | reference | 159 ms | 1.0 MiB | 568.0 KiB | hits 8949, share_of_hits 0.358 |
| `caching.frequency_admission` | large | only if wanted more | 282 ms | 1.78 (see facts) | 283 ms | 1003.0 KiB | 584.0 KiB | hits 10252, share_of_hits 0.41 |
| `caching.gated_similarity` | small | same question only | 3.28 ms | reference | 3.28 ms | 17.6 KiB | 204.0 KiB | computed 65, judged 0 |
| `caching.gated_similarity` | small | similar, rules, judge | 4.38 ms | 1.33 | 4.4 ms | 261.2 KiB | 92.0 KiB | computed 46, judged 26 |
| `caching.gated_similarity` | medium | same question only | 13.9 ms | reference | 14 ms | 70.9 KiB | 244.0 KiB | computed 275, judged 0 |
| `caching.gated_similarity` | medium | similar, rules, judge | 22.2 ms | 1.60 | 22.2 ms | 985.8 KiB | 732.0 KiB | computed 172, judged 157 |
| `caching.gated_similarity` | large | same question only | 24.7 ms | reference | 24.7 ms | 128.4 KiB | 256.0 KiB | computed 488, judged 0 |
| `caching.gated_similarity` | large | similar, rules, judge | 47 ms | 1.91 | 46.8 ms | 1.6 MiB | 1.5 MiB | computed 291, judged 348 |
| `caching.idle_refresh` | small | on request | 1.07 ms | reference | 1.07 ms | 30.5 KiB | 204.0 KiB | callers_waited 160, loads 160 |
| `caching.idle_refresh` | small | ahead, when idle | 6.32 ms | 5.90 (see facts) | 6.34 ms | 42.4 KiB | 312.0 KiB | callers_waited 90, loads 269 |
| `caching.idle_refresh` | medium | on request | 4.19 ms | reference | 4.22 ms | 119.3 KiB | 240.0 KiB | callers_waited 506, loads 506 |
| `caching.idle_refresh` | medium | ahead, when idle | 20.4 ms | 4.87 (see facts) | 20.4 ms | 151.7 KiB | 440.0 KiB | callers_waited 284, loads 854 |
| `caching.idle_refresh` | large | on request | 17 ms | reference | 17.5 ms | 477.4 KiB | 376.0 KiB | callers_waited 1228, loads 1228 |
| `caching.idle_refresh` | large | ahead, when idle | 60.2 ms | 3.55 (see facts) | 60.3 ms | 532.1 KiB | 532.0 KiB | callers_waited 700, loads 1984 |
| `caching.immutable_versions` | small | expand each time | 6.61 ms | reference | 6.76 ms | 86.0 KiB | 40.0 KiB | expanded 100 |
| `caching.immutable_versions` | small | published once | 4.93 ms | 0.75 | 4.96 ms | 294.2 KiB | 316.0 KiB | expanded 20 |
| `caching.immutable_versions` | medium | expand each time | 75.8 ms | reference | 75.3 ms | 316.6 KiB | 196.0 KiB | expanded 500 |
| `caching.immutable_versions` | medium | published once | 38.7 ms | 0.51 | 39.2 ms | 926.3 KiB | 904.0 KiB | expanded 45 |
| `caching.immutable_versions` | large | expand each time | 206 ms | reference | 205 ms | 532.7 KiB | 412.0 KiB | expanded 1000 |
| `caching.immutable_versions` | large | published once | 130 ms | 0.63 | 131 ms | 1.4 MiB | 1.3 MiB | expanded 105 |
| `caching.key_affinity_routing` | small | round robin | 1.05 ms | reference | 1.03 ms | 71.1 KiB | 0 B | hit_share 0.356, most_open_on_one 3 |
| `caching.key_affinity_routing` | small | by key, bounded | 5.79 ms | 5.52 (see facts) | 5.83 ms | 62.5 KiB | 0 B | hit_share 0.536, most_open_on_one 3 |
| `caching.key_affinity_routing` | medium | round robin | 6.28 ms | reference | 6.18 ms | 234.8 KiB | 284.0 KiB | hit_share 0.528333, most_open_on_one 3 |
| `caching.key_affinity_routing` | medium | by key, bounded | 36.4 ms | 5.80 (see facts) | 36.3 ms | 165.7 KiB | 236.0 KiB | hit_share 0.751, most_open_on_one 3 |
| `caching.key_affinity_routing` | large | round robin | 31.5 ms | reference | 31 ms | 862.2 KiB | 812.0 KiB | hit_share 0.558267, most_open_on_one 3 |
| `caching.key_affinity_routing` | large | by key, bounded | 183 ms | 5.81 (see facts) | 182 ms | 513.0 KiB | 276.0 KiB | hit_share 0.790333, most_open_on_one 3 |
| `caching.late_result_kept` | small | cancel on timeout | 4.27 ms | reference | 4.27 ms | 42.6 KiB | 448.0 KiB | answered_share 0.2, works_started 84, works_finished 4 |
| `caching.late_result_kept` | small | finish and keep | 1.87 ms | 0.44 (see facts) | 1.86 ms | 59.5 KiB | 420.0 KiB | answered_share 0.84, works_started 10, works_finished 10 |
| `caching.late_result_kept` | medium | cancel on timeout | 20.6 ms | reference | 20.6 ms | 48.6 KiB | 284.0 KiB | answered_share 0.2, works_started 420, works_finished 20 |
| `caching.late_result_kept` | medium | finish and keep | 8.95 ms | 0.44 (see facts) | 8.85 ms | 79.2 KiB | 432.0 KiB | answered_share 0.84, works_started 50, works_finished 50 |
| `caching.late_result_kept` | large | cancel on timeout | 79.5 ms | reference | 80.5 ms | 72.3 KiB | 272.0 KiB | answered_share 0.2, works_started 1680, works_finished 80 |
| `caching.late_result_kept` | large | finish and keep | 33.8 ms | 0.42 (see facts) | 33.9 ms | 152.4 KiB | 508.0 KiB | answered_share 0.84, works_started 200, works_finished 200 |
| `caching.match_new_items` | small | drop everything | 8.08 ms | reference | 8.37 ms | 128.8 KiB | 84.0 KiB | searches 81 |
| `caching.match_new_items` | small | drop what it can enter | 4.79 ms | 0.59 | 4.73 ms | 118.0 KiB | 0 B | searches 44 |
| `caching.match_new_items` | medium | drop everything | 267 ms | reference | 266 ms | 728.3 KiB | 908.0 KiB | searches 277 |
| `caching.match_new_items` | medium | drop what it can enter | 49.1 ms | 0.18 | 50.8 ms | 522.3 KiB | 528.0 KiB | searches 49 |
| `caching.match_new_items` | large | drop everything | 433 ms | reference | 436 ms | 938.2 KiB | 1.0 MiB | searches 349 |
| `caching.match_new_items` | large | drop what it can enter | 79.5 ms | 0.18 | 79 ms | 663.4 KiB | 628.0 KiB | searches 57 |
| `caching.negative_cache` | small | found values only | 3.08 ms | reference | 3.1 ms | 74.8 KiB | 980.0 KiB | queries 295 |
| `caching.negative_cache` | small | absence too | 1.83 ms | 0.59 | 1.83 ms | 75.3 KiB | 848.0 KiB | queries 126 |
| `caching.negative_cache` | medium | found values only | 21.5 ms | reference | 21.4 ms | 115.6 KiB | 860.0 KiB | queries 2097 |
| `caching.negative_cache` | medium | absence too | 5.07 ms | 0.24 | 5.05 ms | 112.7 KiB | 988.0 KiB | queries 130 |
| `caching.negative_cache` | large | found values only | 201 ms | reference | 201 ms | 508.7 KiB | 1.1 MiB | queries 20099 |
| `caching.negative_cache` | large | absence too | 36.1 ms | 0.18 | 36.3 ms | 505.8 KiB | 1.2 MiB | queries 130 |
| `caching.old_layout_read_through` | small | empty start | 3.76 ms | reference | 3.75 ms | 31.6 KiB | 0 B | computed 34 |
| `caching.old_layout_read_through` | small | read through | 1.12 ms | 0.30 | 1.13 ms | 33.5 KiB | 168.0 KiB | computed 7 |
| `caching.old_layout_read_through` | medium | empty start | 23.5 ms | reference | 23.3 ms | 192.4 KiB | 96.0 KiB | computed 214 |
| `caching.old_layout_read_through` | medium | read through | 8.85 ms | 0.38 | 8.9 ms | 237.6 KiB | 204.0 KiB | computed 59 |
| `caching.old_layout_read_through` | large | empty start | 85 ms | reference | 85.7 ms | 693.8 KiB | 644.0 KiB | computed 728 |
| `caching.old_layout_read_through` | large | read through | 32.8 ms | 0.39 | 32.8 ms | 883.5 KiB | 840.0 KiB | computed 201 |
| `caching.parameter_snapping` | small | exact width | 6.32 ms | reference | 6.5 ms | 43.8 KiB | 0 B | rendered 47 |
| `caching.parameter_snapping` | small | next of four widths | 575 us | 0.09 | 574 us | 14.9 KiB | 0 B | rendered 4 |
| `caching.parameter_snapping` | medium | exact width | 41.2 ms | reference | 41.8 ms | 207.9 KiB | 148.0 KiB | rendered 265 |
| `caching.parameter_snapping` | medium | next of four widths | 771 us | 0.02 | 767 us | 16.9 KiB | 168.0 KiB | rendered 4 |
| `caching.parameter_snapping` | large | exact width | 136 ms | reference | 135 ms | 719.4 KiB | 112.0 KiB | rendered 881 |
| `caching.parameter_snapping` | large | next of four widths | 2.59 ms | 0.02 | 2.59 ms | 100.8 KiB | 104.0 KiB | rendered 4 |
| `caching.process_on_first_need` | small | process all | 16 ms | reference | 16.5 ms | 27.7 KiB | 96.0 KiB | items_processed 100 |
| `caching.process_on_first_need` | small | on first need | 1.47 ms | 0.09 | 1.47 ms | 35.5 KiB | 340.0 KiB | items_processed 5 |
| `caching.process_on_first_need` | medium | process all | 62.4 ms | reference | 62.6 ms | 111.1 KiB | 80.0 KiB | items_processed 400 |
| `caching.process_on_first_need` | medium | on first need | 5.3 ms | 0.08 | 5.32 ms | 118.3 KiB | 296.0 KiB | items_processed 20 |
| `caching.process_on_first_need` | large | process all | 157 ms | reference | 157 ms | 276.1 KiB | 252.0 KiB | items_processed 1000 |
| `caching.process_on_first_need` | large | on first need | 13.3 ms | 0.08 | 13.2 ms | 282.7 KiB | 676.0 KiB | items_processed 50 |
| `caching.progressive_catalogue` | small | everything each time | 1.94 ms | reference | 1.95 ms | 200.0 KiB | 176.0 KiB | sent_bytes 347380, lookups 0 |
| `caching.progressive_catalogue` | small | names, details on demand | 1.18 ms | 0.61 | 1.23 ms | 128.2 KiB | 196.0 KiB | sent_bytes 27390, lookups 3 |
| `caching.progressive_catalogue` | medium | everything each time | 36.3 ms | reference | 36.1 ms | 1.2 MiB | 1.2 MiB | sent_bytes 5.22492e+06, lookups 0 |
| `caching.progressive_catalogue` | medium | names, details on demand | 6.61 ms | 0.18 | 6.57 ms | 948.4 KiB | 236.0 KiB | sent_bytes 236672, lookups 5 |
| `caching.progressive_catalogue` | large | everything each time | 124 ms | reference | 124 ms | 3.9 MiB | 4.1 MiB | sent_bytes 1.73778e+07, lookups 0 |
| `caching.progressive_catalogue` | large | names, details on demand | 19 ms | 0.15 | 19.2 ms | 3.1 MiB | 2.2 MiB | sent_bytes 715110, lookups 5 |
| `caching.proven_fresh_snapshot` | small | read each time | 4.4 ms | reference | 4.34 ms | 120.5 KiB | 264.0 KiB | reads 600, markers 0 |
| `caching.proven_fresh_snapshot` | small | proven snapshot | 378 us | 0.09 | 379 us | 15.0 KiB | 336.0 KiB | reads 2, markers 30 |
| `caching.proven_fresh_snapshot` | medium | read each time | 21.7 ms | reference | 21.5 ms | 571.9 KiB | 936.0 KiB | reads 3000, markers 0 |
| `caching.proven_fresh_snapshot` | medium | proven snapshot | 1.43 ms | 0.07 | 1.4 ms | 37.3 KiB | 396.0 KiB | reads 7, markers 150 |
| `caching.proven_fresh_snapshot` | large | read each time | 87.8 ms | reference | 87.8 ms | 2.2 MiB | 2.5 MiB | reads 12000, markers 0 |
| `caching.proven_fresh_snapshot` | large | proven snapshot | 5.29 ms | 0.06 | 5.27 ms | 121.0 KiB | 152.0 KiB | reads 25, markers 600 |
| `caching.redo_within_budget` | small | drop and remake | 874 us | reference | 877 us | 14.4 KiB | 0 B | most_decisions_in_a_tick 81, answers_under_old_rules 0 |
| `caching.redo_within_budget` | small | redo by budget | 1.61 ms | 1.84 (see facts) | 1.63 ms | 43.5 KiB | 156.0 KiB | most_decisions_in_a_tick 20, answers_under_old_rules 537 |
| `caching.redo_within_budget` | medium | drop and remake | 4.52 ms | reference | 4.52 ms | 68.1 KiB | 140.0 KiB | most_decisions_in_a_tick 96, answers_under_old_rules 0 |
| `caching.redo_within_budget` | medium | redo by budget | 11.5 ms | 2.54 (see facts) | 11.5 ms | 250.4 KiB | 172.0 KiB | most_decisions_in_a_tick 20, answers_under_old_rules 2551 |
| `caching.redo_within_budget` | large | drop and remake | 13.6 ms | reference | 13.6 ms | 294.1 KiB | 432.0 KiB | most_decisions_in_a_tick 98, answers_under_old_rules 0 |
| `caching.redo_within_budget` | large | redo by budget | 59 ms | 4.35 (see facts) | 59.3 ms | 735.4 KiB | 712.0 KiB | most_decisions_in_a_tick 20, answers_under_old_rules 7506 |
| `caching.release_before_rebuild` | small | build, then swap | 2.56 ms | reference | 2.59 ms | 1.0 MiB | 632.0 KiB | most_alive_at_once 2 |
| `caching.release_before_rebuild` | small | release, then build | 2.52 ms | 0.98 (see facts) | 2.54 ms | 533.0 KiB | 64.0 KiB | most_alive_at_once 1 |
| `caching.release_before_rebuild` | medium | build, then swap | 33.1 ms | reference | 33.2 ms | 13.5 MiB | 15.8 MiB | most_alive_at_once 2 |
| `caching.release_before_rebuild` | medium | release, then build | 28 ms | 0.85 (see facts) | 28.7 ms | 7.2 MiB | 8.8 MiB | most_alive_at_once 1 |
| `caching.release_before_rebuild` | large | build, then swap | 210 ms | reference | 209 ms | 67.3 MiB | 84.2 MiB | most_alive_at_once 2 |
| `caching.release_before_rebuild` | large | release, then build | 195 ms | 0.93 (see facts) | 194 ms | 33.6 MiB | 46.9 MiB | most_alive_at_once 1 |
| `caching.request_memo` | small | each part computes | 4.03 ms | reference | 4.07 ms | 140.6 KiB | 580.0 KiB | computed 360 |
| `caching.request_memo` | small | once per request | 3.2 ms | 0.79 | 3.25 ms | 273.8 KiB | 792.0 KiB | computed 40 |
| `caching.request_memo` | medium | each part computes | 19.5 ms | reference | 19.8 ms | 158.6 KiB | 592.0 KiB | computed 1800 |
| `caching.request_memo` | medium | once per request | 15.1 ms | 0.78 | 15.3 ms | 340.6 KiB | 824.0 KiB | computed 200 |
| `caching.request_memo` | large | each part computes | 115 ms | reference | 115 ms | 260.7 KiB | 688.0 KiB | computed 10800 |
| `caching.request_memo` | large | once per request | 89.6 ms | 0.78 | 89.2 ms | 473.3 KiB | 848.0 KiB | computed 1200 |
| `caching.reuse_streak_cap` | small | reuse while the check passes | 217 us | reference | 215 us | 12.0 KiB | 120.0 KiB | mean_missing 5.01, full_runs 1 |
| `caching.reuse_streak_cap` | small | full after 8 reuses | 809 us | 3.72 (see facts) | 786 us | 19.6 KiB | 152.0 KiB | mean_missing 0.59, full_runs 12 |
| `caching.reuse_streak_cap` | medium | reuse while the check passes | 1.14 ms | reference | 1.14 ms | 38.5 KiB | 44.0 KiB | mean_missing 24.855, full_runs 1 |
| `caching.reuse_streak_cap` | medium | full after 8 reuses | 8.98 ms | 7.90 (see facts) | 8.93 ms | 64.0 KiB | 0 B | mean_missing 0.5275, full_runs 45 |
| `caching.reuse_streak_cap` | large | reuse while the check passes | 8.13 ms | reference | 8.31 ms | 130.0 KiB | 172.0 KiB | mean_missing 118.651, full_runs 1 |
| `caching.reuse_streak_cap` | large | full after 8 reuses | 115 ms | 14.09 (see facts) | 116 ms | 226.4 KiB | 88.0 KiB | mean_missing 0.602667, full_runs 167 |
| `caching.reverse_dependencies` | small | check at each hit | 6.7 ms | reference | 6.69 ms | 82.9 KiB | 0 B | computed 98, versions_compared 74000 |
| `caching.reverse_dependencies` | small | drop at each change | 2.48 ms | 0.37 | 2.48 ms | 194.3 KiB | 32.0 KiB | computed 98, versions_compared 0 |
| `caching.reverse_dependencies` | medium | check at each hit | 92.4 ms | reference | 92.3 ms | 912.8 KiB | 684.0 KiB | computed 747, versions_compared 989875 |
| `caching.reverse_dependencies` | medium | drop at each change | 31.8 ms | 0.34 | 32.5 ms | 1.8 MiB | 1.6 MiB | computed 747, versions_compared 0 |
| `caching.reverse_dependencies` | large | check at each hit | 268 ms | reference | 268 ms | 2.5 MiB | 2.0 MiB | computed 1702, versions_compared 2.97162e+06 |
| `caching.reverse_dependencies` | large | drop at each change | 90.7 ms | 0.34 | 90.2 ms | 5.2 MiB | 5.1 MiB | computed 1702, versions_compared 0 |
| `caching.rolling_prefix` | small | whole history | 2.7 ms | reference | 2.73 ms | 151.1 KiB | 196.0 KiB | messages_processed 120 |
| `caching.rolling_prefix` | small | new end only | 807 us | 0.30 | 815 us | 220.2 KiB | 424.0 KiB | messages_processed 15 |
| `caching.rolling_prefix` | medium | whole history | 42.5 ms | reference | 42.5 ms | 401.2 KiB | 312.0 KiB | messages_processed 1830 |
| `caching.rolling_prefix` | medium | new end only | 7.57 ms | 0.18 | 7.56 ms | 2.2 MiB | 1.8 MiB | messages_processed 60 |
| `caching.rolling_prefix` | large | whole history | 121 ms | reference | 122 ms | 669.3 KiB | 696.0 KiB | messages_processed 5050 |
| `caching.rolling_prefix` | large | new end only | 18.5 ms | 0.15 | 18.6 ms | 5.9 MiB | 5.5 MiB | messages_processed 100 |
| `caching.scoped_keys` | small | joined text | 1.03 ms | reference | 1.05 ms | 79.0 KiB | 0 B | pairs_mixed_up 7 |
| `caching.scoped_keys` | small | scoped, typed key | 5.12 ms | 4.95 (see facts) | 5.12 ms | 103.9 KiB | 36.0 KiB | pairs_mixed_up 0 |
| `caching.scoped_keys` | medium | joined text | 7.08 ms | reference | 7.19 ms | 381.2 KiB | 224.0 KiB | pairs_mixed_up 7 |
| `caching.scoped_keys` | medium | scoped, typed key | 36.9 ms | 5.21 (see facts) | 37 ms | 495.4 KiB | 540.0 KiB | pairs_mixed_up 0 |
| `caching.scoped_keys` | large | joined text | 21.1 ms | reference | 21 ms | 555.0 KiB | 380.0 KiB | pairs_mixed_up 7 |
| `caching.scoped_keys` | large | scoped, typed key | 115 ms | 5.43 (see facts) | 115 ms | 684.0 KiB | 656.0 KiB | pairs_mixed_up 0 |
| `caching.seasonal_retention` | small | decay | 2.4 ms | reference | 2.4 ms | 76.5 KiB | 88.0 KiB | hits 570, share_of_hits 0.396 |
| `caching.seasonal_retention` | small | decay and season | 15.8 ms | 6.56 (see facts) | 15.8 ms | 177.8 KiB | 112.0 KiB | hits 607, share_of_hits 0.422 |
| `caching.seasonal_retention` | medium | decay | 10 ms | reference | 10 ms | 282.0 KiB | 376.0 KiB | hits 2388, share_of_hits 0.398 |
| `caching.seasonal_retention` | medium | decay and season | 68.8 ms | 6.88 (see facts) | 68.5 ms | 558.0 KiB | 584.0 KiB | hits 2720, share_of_hits 0.453 |
| `caching.seasonal_retention` | large | decay | 29.9 ms | reference | 30.4 ms | 789.7 KiB | 912.0 KiB | hits 7183, share_of_hits 0.404 |
| `caching.seasonal_retention` | large | decay and season | 201 ms | 6.74 (see facts) | 202 ms | 1.5 MiB | 1.5 MiB | hits 8446, share_of_hits 0.476 |
| `caching.selective_invalidation` | small | hash of all rules | 6.83 ms | reference | 6.85 ms | 21.8 KiB | 84.0 KiB | evaluated 1100 |
| `caching.selective_invalidation` | small | only what can turn | 1.71 ms | 0.25 | 1.71 ms | 32.6 KiB | 0 B | evaluated 121 |
| `caching.selective_invalidation` | medium | hash of all rules | 44.9 ms | reference | 45.5 ms | 65.2 KiB | 0 B | evaluated 4400 |
| `caching.selective_invalidation` | medium | only what can turn | 7.83 ms | 0.17 | 7.99 ms | 107.2 KiB | 56.0 KiB | evaluated 454 |
| `caching.selective_invalidation` | large | hash of all rules | 196 ms | reference | 199 ms | 152.4 KiB | 4.0 KiB | evaluated 11000 |
| `caching.selective_invalidation` | large | only what can turn | 29.1 ms | 0.15 | 29.4 ms | 253.8 KiB | 216.0 KiB | evaluated 1131 |
| `caching.single_flight` | small | everyone computes | 2.82 ms | reference | 2.88 ms | 104.2 KiB | 652.0 KiB | computed 50 |
| `caching.single_flight` | small | single flight | 839 us | 0.30 | 858 us | 158.6 KiB | 688.0 KiB | computed 5 |
| `caching.single_flight` | medium | everyone computes | 51.5 ms | reference | 52.3 ms | 978.8 KiB | 1.4 MiB | computed 500 |
| `caching.single_flight` | medium | single flight | 6.28 ms | 0.12 | 6.38 ms | 1.4 MiB | 1.9 MiB | computed 10 |
| `caching.single_flight` | large | everyone computes | 86.1 ms | reference | 88.3 ms | 1.9 MiB | 2.5 MiB | computed 1000 |
| `caching.single_flight` | large | single flight | 12.7 ms | 0.15 | 12.9 ms | 2.9 MiB | 3.4 MiB | computed 10 |
| `caching.source_checked_hits` | small | one cache for each caller | 3.57 ms | reference | 4.9 ms | 144.9 KiB | 108.0 KiB | computed 231 |
| `caching.source_checked_hits` | small | shared, checked | 3.27 ms | 0.92 | 4.53 ms | 136.4 KiB | 88.0 KiB | computed 60 |
| `caching.source_checked_hits` | medium | one cache for each caller | 41.7 ms | reference | 47.1 ms | 1.3 MiB | 1.1 MiB | computed 2312 |
| `caching.source_checked_hits` | medium | shared, checked | 32.1 ms | 0.77 | 36.6 ms | 447.7 KiB | 412.0 KiB | computed 122 |
| `caching.source_checked_hits` | large | one cache for each caller | 314 ms | reference | 334 ms | 9.3 MiB | 9.8 MiB | computed 18491 |
| `caching.source_checked_hits` | large | shared, checked | 155 ms | 0.49 | 155 ms | 747.4 KiB | 732.0 KiB | computed 139 |
| `caching.stable_fingerprint` | small | digest of all settings | 544 us | reference | 546 us | 31.9 KiB | 60.0 KiB | computed 140, reused 0 |
| `caching.stable_fingerprint` | small | stable fingerprint | 349 us | 0.64 (see facts) | 355 us | 16.1 KiB | 0 B | computed 60, reused 80 |
| `caching.stable_fingerprint` | medium | digest of all settings | 5.24 ms | reference | 5.32 ms | 336.7 KiB | 80.0 KiB | computed 1400, reused 0 |
| `caching.stable_fingerprint` | medium | stable fingerprint | 2.43 ms | 0.46 (see facts) | 2.47 ms | 136.5 KiB | 168.0 KiB | computed 600, reused 800 |
| `caching.stable_fingerprint` | large | digest of all settings | 53.2 ms | reference | 53.6 ms | 3.3 MiB | 3.0 MiB | computed 14000, reused 0 |
| `caching.stable_fingerprint` | large | stable fingerprint | 23.4 ms | 0.44 (see facts) | 24 ms | 1.6 MiB | 952.0 KiB | computed 6000, reused 8000 |
| `caching.stable_fingerprint` | new-options-used | digest of all settings | 4.53 ms | reference | 4.65 ms | 249.6 KiB | 136.0 KiB | computed 1200, reused 200 |
| `caching.stable_fingerprint` | new-options-used | stable fingerprint | 3.91 ms | 0.86 (see facts) | 4.01 ms | 217.8 KiB | 188.0 KiB | computed 1000, reused 400 |
| `caching.stable_part_cache` | small | whole result, 30 s | 2.73 ms | reference | 2.75 ms | 31.4 KiB | 68.0 KiB | old_answers 0.22, decisions 79 |
| `caching.stable_part_cache` | small | decision only | 973 us | 0.36 (see facts) | 977 us | 37.6 KiB | 196.0 KiB | old_answers 0, decisions 20 |
| `caching.stable_part_cache` | medium | whole result, 30 s | 21.7 ms | reference | 21.8 ms | 327.4 KiB | 388.0 KiB | old_answers 0.164667, decisions 623 |
| `caching.stable_part_cache` | medium | decision only | 4.37 ms | 0.20 (see facts) | 4.37 ms | 402.5 KiB | 392.0 KiB | old_answers 0, decisions 60 |
| `caching.stable_part_cache` | large | whole result, 30 s | 86.6 ms | reference | 87.1 ms | 1.4 MiB | 1.6 MiB | old_answers 0.184333, decisions 2441 |
| `caching.stable_part_cache` | large | decision only | 18.4 ms | 0.21 (see facts) | 18.4 ms | 1.8 MiB | 2.0 MiB | old_answers 0, decisions 200 |
| `caching.stable_prefix` | small | as written | 611 us | reference | 615 us | 133.9 KiB | 0 B | repeated_share 0.003 |
| `caching.stable_prefix` | small | stable first | 686 us | 1.12 (see facts) | 701 us | 123.7 KiB | 88.0 KiB | repeated_share 0.89 |
| `caching.stable_prefix` | medium | as written | 11.6 ms | reference | 11.6 ms | 2.4 MiB | 2.2 MiB | repeated_share 0.001 |
| `caching.stable_prefix` | medium | stable first | 13.7 ms | 1.18 (see facts) | 13.8 ms | 2.3 MiB | 2.1 MiB | repeated_share 0.976 |
| `caching.stable_prefix` | large | as written | 135 ms | reference | 134 ms | 22.4 MiB | 22.6 MiB | repeated_share 0 |
| `caching.stable_prefix` | large | stable first | 159 ms | 1.18 (see facts) | 159 ms | 22.0 MiB | 22.3 MiB | repeated_share 0.992 |
| `caching.stale_while_refresh` | small | load on expiry | 4.02 ms | reference | 4.05 ms | 60.0 KiB | 352.0 KiB | callers_that_waited 100, loads 5 |
| `caching.stale_while_refresh` | small | refresh in background | 3.81 ms | 0.95 (see facts) | 3.84 ms | 64.5 KiB | 396.0 KiB | callers_that_waited 20, loads 7 |
| `caching.stale_while_refresh` | medium | load on expiry | 42.4 ms | reference | 43.8 ms | 232.4 KiB | 468.0 KiB | callers_that_waited 1000, loads 50 |
| `caching.stale_while_refresh` | medium | refresh in background | 39.3 ms | 0.93 (see facts) | 40 ms | 236.2 KiB | 616.0 KiB | callers_that_waited 20, loads 63 |
| `caching.stale_while_refresh` | large | load on expiry | 195 ms | reference | 196 ms | 913.6 KiB | 1.4 MiB | callers_that_waited 5000, loads 250 |
| `caching.stale_while_refresh` | large | refresh in background | 177 ms | 0.91 (see facts) | 178 ms | 926.0 KiB | 1.5 MiB | callers_that_waited 20, loads 313 |
| `caching.streamed_key` | small | copy, dump, hash | 816 us | reference | 821 us | 72.0 KiB | 184.0 KiB | different_keys 3 |
| `caching.streamed_key` | small | stream fields | 505 us | 0.62 | 509 us | 178.1 KiB | 132.0 KiB | different_keys 3 |
| `caching.streamed_key` | medium | copy, dump, hash | 16.6 ms | reference | 17.2 ms | 1.4 MiB | 1.6 MiB | different_keys 3 |
| `caching.streamed_key` | medium | stream fields | 6.92 ms | 0.42 | 6.93 ms | 423.8 KiB | 292.0 KiB | different_keys 3 |
| `caching.streamed_key` | large | copy, dump, hash | 68.2 ms | reference | 68.6 ms | 5.6 MiB | 7.1 MiB | different_keys 3 |
| `caching.streamed_key` | large | stream fields | 27.1 ms | 0.40 | 27.5 ms | 424.8 KiB | 204.0 KiB | different_keys 3 |
| `caching.ttl_cache` | small | dictionary with expiry | 871 us | reference | 1.26 ms | 107.0 KiB | 0 B | most_entries 524, computed 621 |
| `caching.ttl_cache` | small | bounded, 128 entries | 3.17 ms | 3.64 (see facts) | 3.61 ms | 105.2 KiB | 0 B | most_entries 128, computed 624 |
| `caching.ttl_cache` | medium | dictionary with expiry | 7.83 ms | reference | 7.96 ms | 1.2 MiB | 880.0 KiB | most_entries 5126, computed 6655 |
| `caching.ttl_cache` | medium | bounded, 128 entries | 23.6 ms | 3.02 (see facts) | 23.4 ms | 565.4 KiB | 264.0 KiB | most_entries 128, computed 6664 |
| `caching.ttl_cache` | large | dictionary with expiry | 78 ms | reference | 77.3 ms | 11.4 MiB | 12.4 MiB | most_entries 52014, computed 67715 |
| `caching.ttl_cache` | large | bounded, 128 entries | 227 ms | 2.91 (see facts) | 227 ms | 5.0 MiB | 5.3 MiB | most_entries 128, computed 67724 |
| `caching.unknown_id_refresh` | small | reload for each unknown id | 4.45 ms | reference | 4.44 ms | 35.5 KiB | 312.0 KiB | loads 168, accepted_share 0.8 |
| `caching.unknown_id_refresh` | small | reload with a pause | 3.74 ms | 0.84 (see facts) | 3.76 ms | 35.6 KiB | 268.0 KiB | loads 6, accepted_share 0.8 |
| `caching.unknown_id_refresh` | medium | reload for each unknown id | 22 ms | reference | 22.1 ms | 82.0 KiB | 328.0 KiB | loads 808, accepted_share 0.8 |
| `caching.unknown_id_refresh` | medium | reload with a pause | 18.3 ms | 0.83 (see facts) | 18.3 ms | 68.2 KiB | 360.0 KiB | loads 27, accepted_share 0.8 |
| `caching.unknown_id_refresh` | large | reload for each unknown id | 81.5 ms | reference | 81.6 ms | 237.8 KiB | 380.0 KiB | loads 3008, accepted_share 0.8 |
| `caching.unknown_id_refresh` | large | reload with a pause | 66.6 ms | 0.82 (see facts) | 66.7 ms | 177.5 KiB | 496.0 KiB | loads 100, accepted_share 0.8 |
| `caching.validated_entries` | small | store anything | 1.4 ms | reference | 1.4 ms | 47.4 KiB | 100.0 KiB | empty_answers 95, computed 100 |
| `caching.validated_entries` | small | check before and after | 1.85 ms | 1.32 (see facts) | 1.89 ms | 48.3 KiB | 0 B | empty_answers 10, computed 110 |
| `caching.validated_entries` | medium | store anything | 4.38 ms | reference | 4.4 ms | 90.6 KiB | 0 B | empty_answers 975, computed 100 |
| `caching.validated_entries` | medium | check before and after | 7.89 ms | 1.80 (see facts) | 7.9 ms | 91.4 KiB | 76.0 KiB | empty_answers 10, computed 110 |
| `caching.validated_entries` | large | store anything | 33.5 ms | reference | 33.5 ms | 798.9 KiB | 520.0 KiB | empty_answers 10079, computed 100 |
| `caching.validated_entries` | large | check before and after | 67.2 ms | 2.01 (see facts) | 67.1 ms | 799.7 KiB | 484.0 KiB | empty_answers 10, computed 110 |
| `caching.weighted_cache` | small | last 64 values | 1.13 ms | reference | 1.14 ms | 1.1 MiB | 484.0 KiB | most_bytes_held 845300, unpacked 48 |
| `caching.weighted_cache` | small | budget of 512 KiB | 1.34 ms | 1.19 (see facts) | 1.34 ms | 1.1 MiB | 476.0 KiB | most_bytes_held 523950, unpacked 61 |
| `caching.weighted_cache` | medium | last 64 values | 7.18 ms | reference | 7.21 ms | 2.6 MiB | 2.1 MiB | most_bytes_held 2.1734e+06, unpacked 274 |
| `caching.weighted_cache` | medium | budget of 512 KiB | 12.7 ms | 1.76 (see facts) | 12.7 ms | 1.2 MiB | 984.0 KiB | most_bytes_held 524250, unpacked 579 |
| `caching.weighted_cache` | large | last 64 values | 56.2 ms | reference | 56.3 ms | 3.5 MiB | 3.5 MiB | most_bytes_held 2.86965e+06, unpacked 2038 |
| `caching.weighted_cache` | large | budget of 512 KiB | 91 ms | 1.62 (see facts) | 91.9 ms | 1.9 MiB | 1.9 MiB | most_bytes_held 524250, unpacked 4376 |
| `concurrency.adaptive_limit` | small | fixed, 32 | 10.4 ms | reference | 10.3 ms | 334.1 KiB | 808.0 KiB | refused 800, simulated_s 5.5 |
| `concurrency.adaptive_limit` | small | fixed, 8 | 2.24 ms | 0.22 (see facts) | 2.23 ms | 331.4 KiB | 640.0 KiB | refused 0, simulated_s 1.9 |
| `concurrency.adaptive_limit` | small | adaptive | 2.3 ms | 0.22 (see facts) | 2.31 ms | 301.3 KiB | 636.0 KiB | refused 11, simulated_s 2.1 |
| `concurrency.adaptive_limit` | medium | fixed, 32 | 29.4 ms | reference | 29.5 ms | 3.3 MiB | 3.8 MiB | refused 800, simulated_s 9.7 |
| `concurrency.adaptive_limit` | medium | fixed, 8 | 23.3 ms | 0.79 (see facts) | 23.2 ms | 3.3 MiB | 3.8 MiB | refused 0, simulated_s 18.8 |
| `concurrency.adaptive_limit` | medium | adaptive | 21.9 ms | 0.75 (see facts) | 21.9 ms | 3.0 MiB | 3.6 MiB | refused 32, simulated_s 9.5 |
| `concurrency.adaptive_limit` | large | fixed, 32 | 81.6 ms | reference | 81.8 ms | 8.5 MiB | 9.4 MiB | refused 2400, simulated_s 27.5 |
| `concurrency.adaptive_limit` | large | fixed, 8 | 61.1 ms | 0.75 (see facts) | 61.7 ms | 8.5 MiB | 9.1 MiB | refused 0, simulated_s 50 |
| `concurrency.adaptive_limit` | large | adaptive | 60.5 ms | 0.74 (see facts) | 60.8 ms | 7.7 MiB | 8.1 MiB | refused 268, simulated_s 27.5 |
| `concurrency.awaited_pressure` | small | one counter | 6.62 ms | reference | 6.65 ms | 235.3 KiB | 472.0 KiB | bulk_done_after_s 68.2, request_wait_ms 550 |
| `concurrency.awaited_pressure` | small | awaited and unawaited apart | 6.31 ms | 0.95 (see facts) | 6.27 ms | 241.0 KiB | 472.0 KiB | bulk_done_after_s 44.2, request_wait_ms 1200 |
| `concurrency.awaited_pressure` | medium | one counter | 30.9 ms | reference | 30.8 ms | 1.1 MiB | 1.3 MiB | bulk_done_after_s 328.3, request_wait_ms 433 |
| `concurrency.awaited_pressure` | medium | awaited and unawaited apart | 30.5 ms | 0.99 (see facts) | 30.2 ms | 1.1 MiB | 1.2 MiB | bulk_done_after_s 214.7, request_wait_ms 1200 |
| `concurrency.awaited_pressure` | large | one counter | 155 ms | reference | 155 ms | 5.4 MiB | 5.8 MiB | bulk_done_after_s 1635.3, request_wait_ms 406 |
| `concurrency.awaited_pressure` | large | awaited and unawaited apart | 155 ms | 1.00 (see facts) | 156 ms | 5.4 MiB | 5.6 MiB | bulk_done_after_s 1067.2, request_wait_ms 1200 |
| `concurrency.backlog_cap` | small | no cap on waiting | 549 us | reference | 545 us | 19.0 KiB | 0 B | expired_share 0.577465, urgent_served 5, most_waiting 74 |
| `concurrency.backlog_cap` | small | capped at the door | 73.9 ms | 134.59 (see facts) | 16.2 ms | 29.2 KiB | 1.2 MiB | expired_share 0.166667, urgent_served 12, most_waiting 14 |
| `concurrency.backlog_cap` | medium | no cap on waiting | 3.51 ms | reference | 3.47 ms | 25.5 KiB | 0 B | expired_share 0.565217, urgent_served 8, most_waiting 82 |
| `concurrency.backlog_cap` | medium | capped at the door | 123 ms | 35.02 (see facts) | 38.6 ms | 45.2 KiB | 1.2 MiB | expired_share 0.0384615, urgent_served 72, most_waiting 14 |
| `concurrency.backlog_cap` | large | no cap on waiting | 11.4 ms | reference | 11.4 ms | 31.8 KiB | 56.0 KiB | expired_share 0.545248, urgent_served 23, most_waiting 81 |
| `concurrency.backlog_cap` | large | capped at the door | 301 ms | 26.27 (see facts) | 116 ms | 91.9 KiB | 1.2 MiB | expired_share 0.0118577, urgent_served 247, most_waiting 14 |
| `concurrency.batch_collector` | small | a call per item | 8.73 ms | reference | 8.89 ms | 478.6 KiB | 848.0 KiB | calls 300, simulated_s 0.380636 |
| `concurrency.batch_collector` | small | collected | 5.71 ms | 0.65 (see facts) | 5.73 ms | 444.6 KiB | 764.0 KiB | calls 28, simulated_s 0.157657 |
| `concurrency.batch_collector` | medium | a call per item | 90.1 ms | reference | 90.6 ms | 4.4 MiB | 6.2 MiB | calls 3000, simulated_s 3.78871 |
| `concurrency.batch_collector` | medium | collected | 58.3 ms | 0.65 (see facts) | 58.6 ms | 4.3 MiB | 5.1 MiB | calls 271, simulated_s 1.50968 |
| `concurrency.batch_collector` | large | a call per item | 184 ms | reference | 185 ms | 8.7 MiB | 12.2 MiB | calls 6000, simulated_s 7.57691 |
| `concurrency.batch_collector` | large | collected | 117 ms | 0.64 (see facts) | 118 ms | 8.5 MiB | 10.2 MiB | calls 546, simulated_s 3.0073 |
| `concurrency.best_first_budget` | small | breadth first | 932 us | reference | 939 us | 60.9 KiB | 180.0 KiB | relevant_found 15, of_relevant 173 |
| `concurrency.best_first_budget` | small | best first | 1.73 ms | 1.85 (see facts) | 1.72 ms | 101.0 KiB | 408.0 KiB | relevant_found 99, of_relevant 173 |
| `concurrency.best_first_budget` | medium | breadth first | 9.32 ms | reference | 9.44 ms | 773.1 KiB | 600.0 KiB | relevant_found 172, of_relevant 1635 |
| `concurrency.best_first_budget` | medium | best first | 19.9 ms | 2.13 (see facts) | 20.1 ms | 1.1 MiB | 768.0 KiB | relevant_found 995, of_relevant 1635 |
| `concurrency.best_first_budget` | large | breadth first | 36 ms | reference | 37.2 ms | 2.7 MiB | 1.6 MiB | relevant_found 401, of_relevant 4896 |
| `concurrency.best_first_budget` | large | best first | 82 ms | 2.28 (see facts) | 83.8 ms | 4.1 MiB | 2.2 MiB | relevant_found 2988, of_relevant 4896 |
| `concurrency.bounded_executor` | small | plain pool | 7.9 ms | reference | 13 ms | 5.9 MiB | 5.2 MiB | peak_waiting 92 |
| `concurrency.bounded_executor` | small | bounded, 4 waiting | 18 ms | 2.28 (see facts) | 23.7 ms | 542.3 KiB | 380.0 KiB | peak_waiting 4 |
| `concurrency.bounded_executor` | small | bounded, 32 waiting | 19.2 ms | 2.43 (see facts) | 24.4 ms | 2.3 MiB | 392.0 KiB | peak_waiting 4 |
| `concurrency.bounded_executor` | medium | plain pool | 33.1 ms | reference | 82.7 ms | 59.8 MiB | 57.7 MiB | peak_waiting 457 |
| `concurrency.bounded_executor` | medium | bounded, 4 waiting | 48.8 ms | 1.47 (see facts) | 98.2 ms | 1.1 MiB | 416.0 KiB | peak_waiting 4 |
| `concurrency.bounded_executor` | medium | bounded, 32 waiting | 39.9 ms | 1.20 (see facts) | 87.4 ms | 4.5 MiB | 4.1 MiB | peak_waiting 32 |
| `concurrency.bounded_executor` | large | plain pool | 236 ms | reference | 489 ms | 307.9 MiB | 326.2 MiB | peak_waiting 1324 |
| `concurrency.bounded_executor` | large | bounded, 4 waiting | 116 ms | 0.49 (see facts) | 414 ms | 2.2 MiB | 2.0 MiB | peak_waiting 4 |
| `concurrency.bounded_executor` | large | bounded, 32 waiting | 115 ms | 0.49 (see facts) | 415 ms | 9.0 MiB | 8.9 MiB | peak_waiting 32 |
| `concurrency.bounded_pipeline` | small | endless queue | 3.25 ms | reference | 3.23 ms | 859.7 KiB | 788.0 KiB | peak_queued 49, peak_open 100 |
| `concurrency.bounded_pipeline` | small | limited, ordered | 3.37 ms | 1.04 (see facts) | 3.41 ms | 221.5 KiB | 308.0 KiB | peak_queued 8, peak_open 12 |
| `concurrency.bounded_pipeline` | small | limited, any order | 3.37 ms | 1.04 (see facts) | 3.37 ms | 221.3 KiB | 372.0 KiB | peak_queued 8, peak_open 12 |
| `concurrency.bounded_pipeline` | medium | endless queue | 37.5 ms | reference | 37.8 ms | 15.5 MiB | 15.6 MiB | peak_queued 249, peak_open 500 |
| `concurrency.bounded_pipeline` | medium | limited, ordered | 33.3 ms | 0.89 (see facts) | 33.3 ms | 828.9 KiB | 916.0 KiB | peak_queued 8, peak_open 12 |
| `concurrency.bounded_pipeline` | medium | limited, any order | 33.2 ms | 0.88 (see facts) | 33.3 ms | 828.7 KiB | 936.0 KiB | peak_queued 8, peak_open 12 |
| `concurrency.bounded_pipeline` | large | endless queue | 226 ms | reference | 225 ms | 92.3 MiB | 92.4 MiB | peak_queued 1500, peak_open 3000 |
| `concurrency.bounded_pipeline` | large | limited, ordered | 195 ms | 0.86 (see facts) | 197 ms | 1.1 MiB | 1.0 MiB | peak_queued 8, peak_open 12 |
| `concurrency.bounded_pipeline` | large | limited, any order | 194 ms | 0.86 (see facts) | 195 ms | 1.1 MiB | 952.0 KiB | peak_queued 8, peak_open 12 |
| `concurrency.bulk_windows` | small | whenever there is work | 50.7 us | reference | 50.5 us | 12.0 KiB | 0 B | pieces_in_busy_hours 132, done_after_hours 50 |
| `concurrency.bulk_windows` | small | nights and weekends | 914 us | 18.04 (see facts) | 923 us | 15.1 KiB | 80.0 KiB | pieces_in_busy_hours 0, done_after_hours 118 |
| `concurrency.bulk_windows` | medium | whenever there is work | 484 us | reference | 483 us | 119.4 KiB | 96.0 KiB | pieces_in_busy_hours 900, done_after_hours 500 |
| `concurrency.bulk_windows` | medium | nights and weekends | 6.84 ms | 14.14 (see facts) | 6.85 ms | 123.2 KiB | 44.0 KiB | pieces_in_busy_hours 0, done_after_hours 862 |
| `concurrency.bulk_windows` | large | whenever there is work | 4.84 ms | reference | 4.86 ms | 1.2 MiB | 1.1 MiB | pieces_in_busy_hours 9000, done_after_hours 5000 |
| `concurrency.bulk_windows` | large | nights and weekends | 67.7 ms | 13.98 (see facts) | 67.8 ms | 1.2 MiB | 1.1 MiB | pieces_in_busy_hours 0, done_after_hours 8582 |
| `concurrency.bulkheads` | small | one pool of 20 slots | 12.6 ms | reference | 12.8 ms | 593.5 KiB | 992.0 KiB | healthy_wait_ms 1173, healthy_waits_over_2_s 90, all_done_after_s 39 |
| `concurrency.bulkheads` | small | 20 slots, 8 for each dependency | 12.8 ms | 1.02 (see facts) | 13.1 ms | 595.1 KiB | 984.0 KiB | healthy_wait_ms 0, healthy_waits_over_2_s 0, all_done_after_s 64 |
| `concurrency.bulkheads` | medium | one pool of 20 slots | 63.9 ms | reference | 64.2 ms | 2.9 MiB | 3.6 MiB | healthy_wait_ms 862, healthy_waits_over_2_s 282, all_done_after_s 115 |
| `concurrency.bulkheads` | medium | 20 slots, 8 for each dependency | 64 ms | 1.00 (see facts) | 64.6 ms | 2.9 MiB | 3.5 MiB | healthy_wait_ms 0, healthy_waits_over_2_s 0, all_done_after_s 225 |
| `concurrency.bulkheads` | large | one pool of 20 slots | 289 ms | reference | 293 ms | 11.6 MiB | 13.3 MiB | healthy_wait_ms 34097, healthy_waits_over_2_s 6863, all_done_after_s 481 |
| `concurrency.bulkheads` | large | 20 slots, 8 for each dependency | 279 ms | 0.97 (see facts) | 284 ms | 11.6 MiB | 13.2 MiB | healthy_wait_ms 0, healthy_waits_over_2_s 0, all_done_after_s 1026 |
| `concurrency.bundled_followup` | small | step, then checks | 970 us | reference | 974 us | 24.8 KiB | 276.0 KiB | round_trips 90, virtual_s 4.5 |
| `concurrency.bundled_followup` | small | checks bundled | 1.55 ms | 1.60 (see facts) | 1.55 ms | 28.0 KiB | 280.0 KiB | round_trips 30, virtual_s 1.5 |
| `concurrency.bundled_followup` | medium | step, then checks | 6.03 ms | reference | 6.15 ms | 82.7 KiB | 420.0 KiB | round_trips 600, virtual_s 30 |
| `concurrency.bundled_followup` | medium | checks bundled | 9.56 ms | 1.59 (see facts) | 9.61 ms | 85.9 KiB | 256.0 KiB | round_trips 200, virtual_s 10 |
| `concurrency.bundled_followup` | large | step, then checks | 28.8 ms | reference | 28.8 ms | 355.2 KiB | 640.0 KiB | round_trips 3000, virtual_s 150 |
| `concurrency.bundled_followup` | large | checks bundled | 47.5 ms | 1.65 (see facts) | 47.7 ms | 358.4 KiB | 736.0 KiB | round_trips 1000, virtual_s 50 |
| `concurrency.byte_bounded_queue` | small | 64 items | 3.16 ms | reference | 3.18 ms | 3.2 MiB | 2.9 MiB | most_bytes 3.30806e+06 |
| `concurrency.byte_bounded_queue` | small | 64 items and 1 MiB | 3.17 ms | 1.00 (see facts) | 3.17 ms | 2.9 MiB | 2.8 MiB | most_bytes 1.24845e+06 |
| `concurrency.byte_bounded_queue` | medium | 64 items | 11.5 ms | reference | 11.5 ms | 4.2 MiB | 4.5 MiB | most_bytes 4.30365e+06 |
| `concurrency.byte_bounded_queue` | medium | 64 items and 1 MiB | 9.38 ms | 0.82 (see facts) | 9.39 ms | 2.5 MiB | 3.1 MiB | most_bytes 1.13312e+06 |
| `concurrency.byte_bounded_queue` | large | 64 items | 46.7 ms | reference | 47.4 ms | 5.0 MiB | 5.6 MiB | most_bytes 5.14682e+06 |
| `concurrency.byte_bounded_queue` | large | 64 items and 1 MiB | 34.4 ms | 0.74 (see facts) | 34.5 ms | 3.1 MiB | 4.5 MiB | most_bytes 1.28284e+06 |
| `concurrency.cancel_on_disconnect` | small | run to the end | 3.92 ms | reference | 3.95 ms | 95.8 KiB | 384.0 KiB | steps 800, wasted_steps 132, simulated_s 8 |
| `concurrency.cancel_on_disconnect` | small | ask every second | 5.6 ms | 1.43 (see facts) | 5.6 ms | 125.7 KiB | 428.0 KiB | steps 740, wasted_steps 72, simulated_s 8 |
| `concurrency.cancel_on_disconnect` | small | wait for the goodbye | 7.06 ms | 1.80 (see facts) | 7.03 ms | 135.3 KiB | 560.0 KiB | steps 668, wasted_steps 0, simulated_s 7.49789 |
| `concurrency.cancel_on_disconnect` | medium | run to the end | 39.3 ms | reference | 39.4 ms | 660.9 KiB | 1.1 MiB | steps 8000, wasted_steps 1051, simulated_s 80 |
| `concurrency.cancel_on_disconnect` | medium | ask every second | 52 ms | 1.32 (see facts) | 52.3 ms | 692.7 KiB | 1.0 MiB | steps 7483, wasted_steps 534, simulated_s 75 |
| `concurrency.cancel_on_disconnect` | medium | wait for the goodbye | 84.1 ms | 2.14 (see facts) | 84.7 ms | 704.5 KiB | 1.0 MiB | steps 6949, wasted_steps 0, simulated_s 69.9734 |
| `concurrency.cancel_on_disconnect` | large | run to the end | 48.7 ms | reference | 48.9 ms | 823.3 KiB | 1.0 MiB | steps 10000, wasted_steps 1476, simulated_s 100 |
| `concurrency.cancel_on_disconnect` | large | ask every second | 64.9 ms | 1.33 (see facts) | 64.9 ms | 855.6 KiB | 1.1 MiB | steps 9272, wasted_steps 748, simulated_s 93 |
| `concurrency.cancel_on_disconnect` | large | wait for the goodbye | 103 ms | 2.12 (see facts) | 103 ms | 865.6 KiB | 1.2 MiB | steps 8524, wasted_steps 0, simulated_s 85.5404 |
| `concurrency.cancel_once` | small | cancel in a loop | 1.32 ms | reference | 1.32 ms | 234.4 KiB | 448.0 KiB | cleaned_up 13, cancels 87 |
| `concurrency.cancel_once` | small | cancel once | 1.63 ms | 1.23 (see facts) | 1.62 ms | 285.9 KiB | 660.0 KiB | cleaned_up 50, cancels 50 |
| `concurrency.cancel_once` | medium | cancel in a loop | 13.6 ms | reference | 13.7 ms | 2.2 MiB | 2.8 MiB | cleaned_up 125, cancels 875 |
| `concurrency.cancel_once` | medium | cancel once | 15.9 ms | 1.17 (see facts) | 16 ms | 2.7 MiB | 3.1 MiB | cleaned_up 500, cancels 500 |
| `concurrency.cancel_once` | large | cancel in a loop | 99.8 ms | reference | 102 ms | 13.4 MiB | 15.6 MiB | cleaned_up 750, cancels 5250 |
| `concurrency.cancel_once` | large | cancel once | 112 ms | 1.12 (see facts) | 115 ms | 16.4 MiB | 18.3 MiB | cleaned_up 3000, cancels 3000 |
| `concurrency.claim_gate` | small | always claim | 2.82 ms | reference | 2.82 ms | 30.7 KiB | 328.0 KiB | prepared 135, most_waiting 95, longest_wait_s 30.5 |
| `concurrency.claim_gate` | small | look first | 2.95 ms | 1.05 (see facts) | 2.97 ms | 27.4 KiB | 404.0 KiB | prepared 100, most_waiting 11, longest_wait_s 5.4 |
| `concurrency.claim_gate` | medium | always claim | 15.4 ms | reference | 15.4 ms | 61.7 KiB | 380.0 KiB | prepared 1395, most_waiting 380, longest_wait_s 30.5 |
| `concurrency.claim_gate` | medium | look first | 11.2 ms | 0.73 (see facts) | 11.3 ms | 39.1 KiB | 136.0 KiB | prepared 400, most_waiting 11, longest_wait_s 5.4 |
| `concurrency.claim_gate` | large | always claim | 59.1 ms | reference | 60.1 ms | 133.1 KiB | 368.0 KiB | prepared 7859, most_waiting 950, longest_wait_s 30.5 |
| `concurrency.claim_gate` | large | look first | 27.7 ms | 0.47 (see facts) | 27.7 ms | 72.7 KiB | 448.0 KiB | prepared 1000, most_waiting 11, longest_wait_s 5.4 |
| `concurrency.coalesced_updates` | small | draw every event | 9.25 ms | reference | 9.24 ms | 21.0 KiB | 188.0 KiB | drawn 300 |
| `concurrency.coalesced_updates` | small | ten times a second | 3.83 ms | 0.41 | 3.85 ms | 21.7 KiB | 408.0 KiB | drawn 32 |
| `concurrency.coalesced_updates` | medium | draw every event | 37 ms | reference | 37 ms | 21.0 KiB | 292.0 KiB | drawn 1200 |
| `concurrency.coalesced_updates` | medium | ten times a second | 14.9 ms | 0.40 | 14.9 ms | 21.8 KiB | 196.0 KiB | drawn 121 |
| `concurrency.coalesced_updates` | large | draw every event | 93 ms | reference | 93 ms | 21.0 KiB | 244.0 KiB | drawn 3000 |
| `concurrency.coalesced_updates` | large | ten times a second | 36.7 ms | 0.39 | 37.1 ms | 20.8 KiB | 284.0 KiB | drawn 295 |
| `concurrency.continuations_first` | small | one bounded queue | 6.63 ms | reference | 6.63 ms | 113.8 KiB | 504.0 KiB | finished 50, refused_at_the_door 7, steps_thrown_away 9 |
| `concurrency.continuations_first` | small | bound on new jobs | 6.82 ms | 1.03 (see facts) | 6.88 ms | 112.3 KiB | 560.0 KiB | finished 55, refused_at_the_door 5, steps_thrown_away 0 |
| `concurrency.continuations_first` | medium | one bounded queue | 32.1 ms | reference | 32.1 ms | 488.4 KiB | 796.0 KiB | finished 224, refused_at_the_door 41, steps_thrown_away 72 |
| `concurrency.continuations_first` | medium | bound on new jobs | 31.9 ms | 0.99 (see facts) | 32 ms | 486.9 KiB | 824.0 KiB | finished 245, refused_at_the_door 55, steps_thrown_away 0 |
| `concurrency.continuations_first` | large | one bounded queue | 126 ms | reference | 127 ms | 1.9 MiB | 2.3 MiB | finished 839, refused_at_the_door 206, steps_thrown_away 290 |
| `concurrency.continuations_first` | large | bound on new jobs | 124 ms | 0.98 (see facts) | 124 ms | 1.9 MiB | 2.3 MiB | finished 910, refused_at_the_door 290, steps_thrown_away 0 |
| `concurrency.cooperative_slices` | small | plain loop | 2.55 ms | reference | 2.62 ms | 608.2 KiB | 948.0 KiB | longest_gap_ms 2.772 |
| `concurrency.cooperative_slices` | small | slices of 5 ms | 2.92 ms | 1.15 (see facts) | 2.92 ms | 608.9 KiB | 924.0 KiB | longest_gap_ms 3.052 |
| `concurrency.cooperative_slices` | small | slices of 1 ms | 2.9 ms | 1.14 (see facts) | 2.93 ms | 608.9 KiB | 952.0 KiB | longest_gap_ms 1.013 |
| `concurrency.cooperative_slices` | small | a pause each item | 8.71 ms | 3.41 (see facts) | 8.74 ms | 609.4 KiB | 908.0 KiB | longest_gap_ms 0.024 |
| `concurrency.cooperative_slices` | medium | plain loop | 17.6 ms | reference | 17.6 ms | 3.9 MiB | 4.2 MiB | longest_gap_ms 17.362 |
| `concurrency.cooperative_slices` | medium | slices of 5 ms | 19.9 ms | 1.14 (see facts) | 20 ms | 3.9 MiB | 4.1 MiB | longest_gap_ms 5.023 |
| `concurrency.cooperative_slices` | medium | slices of 1 ms | 20 ms | 1.14 (see facts) | 20.2 ms | 3.9 MiB | 4.1 MiB | longest_gap_ms 1.016 |
| `concurrency.cooperative_slices` | medium | a pause each item | 59.6 ms | 3.40 (see facts) | 59.6 ms | 3.9 MiB | 4.1 MiB | longest_gap_ms 0.094 |
| `concurrency.cooperative_slices` | large | plain loop | 36.2 ms | reference | 36.3 ms | 7.9 MiB | 8.0 MiB | longest_gap_ms 35.532 |
| `concurrency.cooperative_slices` | large | slices of 5 ms | 41.2 ms | 1.14 (see facts) | 41.3 ms | 7.9 MiB | 8.2 MiB | longest_gap_ms 5.095 |
| `concurrency.cooperative_slices` | large | slices of 1 ms | 41.4 ms | 1.14 (see facts) | 41.5 ms | 7.9 MiB | 8.4 MiB | longest_gap_ms 1.014 |
| `concurrency.cooperative_slices` | large | a pause each item | 120 ms | 3.32 (see facts) | 120 ms | 7.9 MiB | 8.2 MiB | longest_gap_ms 0.115 |
| `concurrency.cost_estimate` | small | by size in bytes | 5.29 ms | reference | 5.41 ms | 2.9 MiB | 624.0 KiB | misjudged 1, correction 1 |
| `concurrency.cost_estimate` | small | by unpacked size | 5.85 ms | 1.11 (see facts) | 5.78 ms | 2.9 MiB | 480.0 KiB | misjudged 0, correction 1 |
| `concurrency.cost_estimate` | small | weight wrong, learning | 5.71 ms | 1.08 (see facts) | 5.84 ms | 2.9 MiB | 596.0 KiB | misjudged 1, correction 2.07 |
| `concurrency.cost_estimate` | medium | by size in bytes | 43.1 ms | reference | 42.8 ms | 3.2 MiB | 704.0 KiB | misjudged 9, correction 1 |
| `concurrency.cost_estimate` | medium | by unpacked size | 43.7 ms | 1.01 (see facts) | 44.3 ms | 3.2 MiB | 708.0 KiB | misjudged 0, correction 1 |
| `concurrency.cost_estimate` | medium | weight wrong, learning | 43.3 ms | 1.00 (see facts) | 45.3 ms | 3.2 MiB | 856.0 KiB | misjudged 1, correction 2.5 |
| `concurrency.cost_estimate` | large | by size in bytes | 119 ms | reference | 119 ms | 3.1 MiB | 992.0 KiB | misjudged 42, correction 1 |
| `concurrency.cost_estimate` | large | by unpacked size | 123 ms | 1.03 (see facts) | 124 ms | 3.1 MiB | 1.1 MiB | misjudged 0, correction 1 |
| `concurrency.cost_estimate` | large | weight wrong, learning | 123 ms | 1.03 (see facts) | 123 ms | 3.1 MiB | 1.3 MiB | misjudged 0, correction 2.5 |
| `concurrency.cost_weighted_limit` | small | one per request | 785 us | reference | 788 us | 8.7 KiB | 4.0 KiB | reads_refused 0.911667, work_admitted 173 |
| `concurrency.cost_weighted_limit` | small | units by cost | 1.44 ms | 1.83 (see facts) | 1.44 ms | 9.8 KiB | 0 B | reads_refused 0.065, work_admitted 651 |
| `concurrency.cost_weighted_limit` | medium | one per request | 8.06 ms | reference | 8.04 ms | 79.4 KiB | 0 B | reads_refused 0.922333, work_admitted 1856 |
| `concurrency.cost_weighted_limit` | medium | units by cost | 14.9 ms | 1.85 (see facts) | 14.9 ms | 80.4 KiB | 72.0 KiB | reads_refused 0.0821667, work_admitted 6057 |
| `concurrency.cost_weighted_limit` | large | one per request | 91.6 ms | reference | 91.7 ms | 737.9 KiB | 396.0 KiB | reads_refused 0.920133, work_admitted 16922 |
| `concurrency.cost_weighted_limit` | large | units by cost | 161 ms | 1.76 (see facts) | 162 ms | 738.9 KiB | 472.0 KiB | reads_refused 0.0812333, work_admitted 60056 |
| `concurrency.debounced_job` | small | a run per commit | 2.58 ms | reference | 2.6 ms | 54.6 KiB | 316.0 KiB | runs 60 |
| `concurrency.debounced_job` | small | a run per window | 1.97 ms | 0.76 | 1.99 ms | 46.3 KiB | 380.0 KiB | runs 28 |
| `concurrency.debounced_job` | medium | a run per commit | 34.9 ms | reference | 35.2 ms | 147.1 KiB | 384.0 KiB | runs 400 |
| `concurrency.debounced_job` | medium | a run per window | 25.3 ms | 0.73 | 25.5 ms | 144.1 KiB | 476.0 KiB | runs 234 |
| `concurrency.debounced_job` | large | a run per commit | 81 ms | reference | 81.6 ms | 217.2 KiB | 452.0 KiB | runs 700 |
| `concurrency.debounced_job` | large | a run per window | 56.1 ms | 0.69 | 56.6 ms | 211.5 KiB | 492.0 KiB | runs 406 |
| `concurrency.dedicated_thread` | small | lock around each call | 7.1 ms | reference | 7.93 ms | 44.9 KiB | 1.4 MiB | threads_seen 8 |
| `concurrency.dedicated_thread` | small | owner thread | 20.9 ms | 2.94 (see facts) | 24.3 ms | 80.3 KiB | 1.4 MiB | threads_seen 1 |
| `concurrency.dedicated_thread` | medium | lock around each call | 29.5 ms | reference | 32.8 ms | 175.1 KiB | 1.6 MiB | threads_seen 9 |
| `concurrency.dedicated_thread` | medium | owner thread | 91.1 ms | 3.09 (see facts) | 110 ms | 190.6 KiB | 1.5 MiB | threads_seen 1 |
| `concurrency.dedicated_thread` | large | lock around each call | 72.9 ms | reference | 81 ms | 384.1 KiB | 1.7 MiB | threads_seen 9 |
| `concurrency.dedicated_thread` | large | owner thread | 223 ms | 3.06 (see facts) | 271 ms | 393.8 KiB | 1.9 MiB | threads_seen 1 |
| `concurrency.dependency_graph` | small | in series | 1.4 ms | reference | 1.41 ms | 35.8 KiB | 352.0 KiB | simulated_s 55.4844 |
| `concurrency.dependency_graph` | small | when ready, 4 at a time | 3.09 ms | 2.21 (see facts) | 3.14 ms | 43.2 KiB | 156.0 KiB | simulated_s 16.2002 |
| `concurrency.dependency_graph` | small | when ready | 3 ms | 2.15 (see facts) | 3.03 ms | 75.5 KiB | 264.0 KiB | simulated_s 10.2267 |
| `concurrency.dependency_graph` | medium | in series | 7.91 ms | reference | 7.96 ms | 226.1 KiB | 568.0 KiB | simulated_s 261.94 |
| `concurrency.dependency_graph` | medium | when ready, 4 at a time | 16.1 ms | 2.03 (see facts) | 15.9 ms | 254.3 KiB | 516.0 KiB | simulated_s 66.0458 |
| `concurrency.dependency_graph` | medium | when ready | 15.8 ms | 2.00 (see facts) | 15.8 ms | 577.6 KiB | 852.0 KiB | simulated_s 11.7729 |
| `concurrency.dependency_graph` | large | in series | 23.7 ms | reference | 24 ms | 707.2 KiB | 1.0 MiB | simulated_s 793.99 |
| `concurrency.dependency_graph` | large | when ready, 4 at a time | 49.7 ms | 2.10 (see facts) | 50.7 ms | 822.7 KiB | 1.1 MiB | simulated_s 203.513 |
| `concurrency.dependency_graph` | large | when ready | 50 ms | 2.11 (see facts) | 50.6 ms | 1.7 MiB | 2.3 MiB | simulated_s 27.526 |
| `concurrency.detached_scope` | small | inherits the request's context | 1.46 ms | reference | 1.47 ms | 154.7 KiB | 396.0 KiB | background_work_done 0, seconds_booked_per_request 1.1 |
| `concurrency.detached_scope` | small | detached, with an owner | 2.28 ms | 1.56 (see facts) | 2.29 ms | 210.2 KiB | 492.0 KiB | background_work_done 50, seconds_booked_per_request 0.2 |
| `concurrency.detached_scope` | medium | inherits the request's context | 13.9 ms | reference | 14 ms | 1.4 MiB | 1.6 MiB | background_work_done 0, seconds_booked_per_request 1.1 |
| `concurrency.detached_scope` | medium | detached, with an owner | 22.3 ms | 1.60 (see facts) | 22.5 ms | 2.0 MiB | 2.4 MiB | background_work_done 500, seconds_booked_per_request 0.2 |
| `concurrency.detached_scope` | large | inherits the request's context | 90.6 ms | reference | 90.8 ms | 8.6 MiB | 9.9 MiB | background_work_done 0, seconds_booked_per_request 1.1 |
| `concurrency.detached_scope` | large | detached, with an owner | 166 ms | 1.83 (see facts) | 167 ms | 11.7 MiB | 13.0 MiB | background_work_done 3000, seconds_booked_per_request 0.2 |
| `concurrency.direct_handoff` | small | counter and wake-up | 1.4 ms | reference | 1.4 ms | 66.7 KiB | 480.0 KiB | worst_overtaken 175 |
| `concurrency.direct_handoff` | small | direct hand-over | 1.58 ms | 1.13 (see facts) | 1.59 ms | 51.0 KiB | 352.0 KiB | worst_overtaken 0 |
| `concurrency.direct_handoff` | small | asyncio.Semaphore | 1.66 ms | 1.19 (see facts) | 1.66 ms | 51.7 KiB | 444.0 KiB | worst_overtaken 0 |
| `concurrency.direct_handoff` | medium | counter and wake-up | 8.17 ms | reference | 8.17 ms | 195.6 KiB | 408.0 KiB | worst_overtaken 1075 |
| `concurrency.direct_handoff` | medium | direct hand-over | 9.33 ms | 1.14 (see facts) | 9.38 ms | 182.1 KiB | 308.0 KiB | worst_overtaken 0 |
| `concurrency.direct_handoff` | medium | asyncio.Semaphore | 9.63 ms | 1.18 (see facts) | 9.7 ms | 182.8 KiB | 460.0 KiB | worst_overtaken 0 |
| `concurrency.direct_handoff` | large | counter and wake-up | 39.1 ms | reference | 39.2 ms | 595.0 KiB | 888.0 KiB | worst_overtaken 3398 |
| `concurrency.direct_handoff` | large | direct hand-over | 42.7 ms | 1.09 (see facts) | 42.8 ms | 562.9 KiB | 780.0 KiB | worst_overtaken 0 |
| `concurrency.direct_handoff` | large | asyncio.Semaphore | 43.8 ms | 1.12 (see facts) | 43.8 ms | 563.6 KiB | 748.0 KiB | worst_overtaken 0 |
| `concurrency.distinct_yield` | small | a fixed quota per shape | 10.1 ms | reference | 12.3 ms | 122.1 KiB | 0 B | fetched 800, distinct_contents 403 |
| `concurrency.distinct_yield` | small | closed when nothing new comes | 11.8 ms | 1.17 (see facts) | 12.8 ms | 176.7 KiB | 4.0 KiB | fetched 503, distinct_contents 403 |
| `concurrency.distinct_yield` | medium | a fixed quota per shape | 68.2 ms | reference | 67.4 ms | 126.7 KiB | 92.0 KiB | fetched 1000, distinct_contents 503 |
| `concurrency.distinct_yield` | medium | closed when nothing new comes | 79.7 ms | 1.17 (see facts) | 82.4 ms | 673.7 KiB | 0 B | fetched 3129, distinct_contents 3003 |
| `concurrency.distinct_yield` | large | a fixed quota per shape | 460 ms | reference | 469 ms | 127.0 KiB | 92.0 KiB | fetched 1000, distinct_contents 503 |
| `concurrency.distinct_yield` | large | closed when nothing new comes | 529 ms | 1.15 (see facts) | 532 ms | 4.2 MiB | 3.5 MiB | fetched 20299, distinct_contents 20003 |
| `concurrency.distinct_yield` | no_repeats | a fixed quota per shape | 9.86 ms | reference | 9.97 ms | 154.9 KiB | 88.0 KiB | fetched 800, distinct_contents 800 |
| `concurrency.distinct_yield` | no_repeats | closed when nothing new comes | 11.9 ms | 1.21 (see facts) | 12.1 ms | 260.5 KiB | 52.0 KiB | fetched 800, distinct_contents 800 |
| `concurrency.drop_abandoned` | small | run all | 9.31 ms | reference | 9.38 ms | 82.6 KiB | 64.0 KiB | jobs_run 200, abandoned 0, kept 0 |
| `concurrency.drop_abandoned` | small | drop abandoned | 4.56 ms | 0.49 | 4.57 ms | 101.7 KiB | 184.0 KiB | jobs_run 90, abandoned 110, kept 8 |
| `concurrency.drop_abandoned` | medium | run all | 93.1 ms | reference | 93.5 ms | 266.4 KiB | 208.0 KiB | jobs_run 2000, abandoned 0, kept 0 |
| `concurrency.drop_abandoned` | medium | drop abandoned | 43.3 ms | 0.47 | 43.4 ms | 412.1 KiB | 488.0 KiB | jobs_run 850, abandoned 1150, kept 47 |
| `concurrency.drop_abandoned` | large | run all | 234 ms | reference | 238 ms | 548.2 KiB | 732.0 KiB | jobs_run 5000, abandoned 0, kept 0 |
| `concurrency.drop_abandoned` | large | drop abandoned | 109 ms | 0.47 | 110 ms | 986.2 KiB | 1.2 MiB | jobs_run 2163, abandoned 2837, kept 137 |
| `concurrency.early_start` | small | one after another | 1.08 ms | reference | 1.08 ms | 15.9 KiB | 400.0 KiB | simulated_s 30 |
| `concurrency.early_start` | small | started early | 1.63 ms | 1.50 (see facts) | 1.63 ms | 19.8 KiB | 304.0 KiB | simulated_s 12 |
| `concurrency.early_start` | medium | one after another | 9.99 ms | reference | 10 ms | 50.1 KiB | 324.0 KiB | simulated_s 300 |
| `concurrency.early_start` | medium | started early | 15.8 ms | 1.58 (see facts) | 16.1 ms | 54.1 KiB | 412.0 KiB | simulated_s 120 |
| `concurrency.early_start` | large | one after another | 29.7 ms | reference | 30.2 ms | 127.3 KiB | 368.0 KiB | simulated_s 900 |
| `concurrency.early_start` | large | started early | 47.2 ms | 1.59 (see facts) | 47 ms | 131.2 KiB | 392.0 KiB | simulated_s 360 |
| `concurrency.effect_reason` | small | a counter here and there | 8.26 ms | reference | 8.19 ms | 541.0 KiB | 1008.0 KiB | jobs 150, ends_counted 166, off_by 44 |
| `concurrency.effect_reason` | small | one count at the exit | 7.9 ms | 0.96 (see facts) | 7.98 ms | 539.6 KiB | 924.0 KiB | jobs 150, ends_counted 150, off_by 0 |
| `concurrency.effect_reason` | medium | a counter here and there | 85.2 ms | reference | 85.2 ms | 5.2 MiB | 6.4 MiB | jobs 1500, ends_counted 1586, off_by 482 |
| `concurrency.effect_reason` | medium | one count at the exit | 81.8 ms | 0.96 (see facts) | 81.9 ms | 5.2 MiB | 6.2 MiB | jobs 1500, ends_counted 1500, off_by 0 |
| `concurrency.effect_reason` | large | a counter here and there | 418 ms | reference | 421 ms | 20.7 MiB | 23.8 MiB | jobs 6000, ends_counted 6338, off_by 1932 |
| `concurrency.effect_reason` | large | one count at the exit | 396 ms | 0.95 (see facts) | 398 ms | 20.6 MiB | 23.7 MiB | jobs 6000, ends_counted 6000, off_by 0 |
| `concurrency.effort_router` | small | always the thorough way | 6.07 ms | reference | 6.08 ms | 8.6 KiB | 400.0 KiB | none 0, light 0, deep 40, unsure 0 |
| `concurrency.effort_router` | small | routed by a cheap decision | 1.9 ms | 0.31 | 1.91 ms | 17.0 KiB | 320.0 KiB | none 7, light 24, deep 3, unsure 6 |
| `concurrency.effort_router` | medium | always the thorough way | 88 ms | reference | 88.3 ms | 9.4 KiB | 380.0 KiB | none 0, light 0, deep 60, unsure 0 |
| `concurrency.effort_router` | medium | routed by a cheap decision | 35.7 ms | 0.41 | 35.9 ms | 21.6 KiB | 368.0 KiB | none 10, light 30, deep 11, unsure 9 |
| `concurrency.effort_router` | large | always the thorough way | 788 ms | reference | 779 ms | 10.7 KiB | 440.0 KiB | none 0, light 0, deep 100, unsure 0 |
| `concurrency.effort_router` | large | routed by a cheap decision | 255 ms | 0.32 | 253 ms | 31.2 KiB | 268.0 KiB | none 16, light 57, deep 15, unsure 12 |
| `concurrency.escalate_in_place` | small | restart stronger | 874 us | reference | 877 us | 13.4 KiB | 32.0 KiB | steps 179, cost 579 |
| `concurrency.escalate_in_place` | small | switch in place | 518 us | 0.59 (see facts) | 520 us | 12.8 KiB | 0 B | steps 103, cost 199 |
| `concurrency.escalate_in_place` | medium | restart stronger | 9.59 ms | reference | 9.59 ms | 90.1 KiB | 0 B | steps 1756, cost 5756 |
| `concurrency.escalate_in_place` | medium | switch in place | 5.63 ms | 0.59 (see facts) | 5.64 ms | 78.9 KiB | 0 B | steps 1003, cost 1991 |
| `concurrency.escalate_in_place` | large | restart stronger | 106 ms | reference | 109 ms | 1.1 MiB | 500.0 KiB | steps 17511, cost 57511 |
| `concurrency.escalate_in_place` | large | switch in place | 62 ms | 0.58 (see facts) | 62.2 ms | 1.0 MiB | 212.0 KiB | steps 10003, cost 19971 |
| `concurrency.fair_turns` | small | first in, first out | 712 us | reference | 712 us | 67.2 KiB | 0 B | worst_quiet 2855 |
| `concurrency.fair_turns` | small | fair turns | 2.89 ms | 4.06 (see facts) | 2.9 ms | 74.8 KiB | 160.0 KiB | worst_quiet 107 |
| `concurrency.fair_turns` | medium | first in, first out | 8.15 ms | reference | 8.18 ms | 678.3 KiB | 140.0 KiB | worst_quiet 32451 |
| `concurrency.fair_turns` | medium | fair turns | 30.5 ms | 3.74 (see facts) | 30.5 ms | 703.0 KiB | 332.0 KiB | worst_quiet 4952 |
| `concurrency.fair_turns` | large | first in, first out | 28.4 ms | reference | 29.2 ms | 2.0 MiB | 156.0 KiB | worst_quiet 93496 |
| `concurrency.fair_turns` | large | fair turns | 103 ms | 3.62 (see facts) | 105 ms | 2.0 MiB | 848.0 KiB | worst_quiet 10997 |
| `concurrency.fan_out_limit` | small | gather | 3.59 ms | reference | 3.61 ms | 1.1 MiB | 1.4 MiB | most_open 500 |
| `concurrency.fan_out_limit` | small | gather + semaphore | 5.1 ms | 1.42 | 5.16 ms | 1.2 MiB | 1.3 MiB | most_open 20 |
| `concurrency.fan_out_limit` | small | gather_limited | 2.11 ms | 0.59 | 2.11 ms | 80.0 KiB | 352.0 KiB | most_open 20 |
| `concurrency.fan_out_limit` | medium | gather | 37.5 ms | reference | 38.3 ms | 11.1 MiB | 12.0 MiB | most_open 5000 |
| `concurrency.fan_out_limit` | medium | gather + semaphore | 54.4 ms | 1.45 | 55 ms | 11.7 MiB | 12.8 MiB | most_open 20 |
| `concurrency.fan_out_limit` | medium | gather_limited | 19.7 ms | 0.52 | 19.9 ms | 257.4 KiB | 532.0 KiB | most_open 20 |
| `concurrency.fan_out_limit` | large | gather | 101 ms | reference | 101 ms | 26.6 MiB | 28.1 MiB | most_open 12000 |
| `concurrency.fan_out_limit` | large | gather + semaphore | 137 ms | 1.35 | 137 ms | 28.0 MiB | 29.3 MiB | most_open 20 |
| `concurrency.fan_out_limit` | large | gather_limited | 46.6 ms | 0.46 | 46.6 ms | 540.6 KiB | 748.0 KiB | most_open 20 |
| `concurrency.final_delegation` | small | written again | 20.9 ms | reference | 21.1 ms | 59.1 KiB | 568.0 KiB | units_produced 1974, mean_first_item_s 4.97 |
| `concurrency.final_delegation` | small | passed on | 10.7 ms | 0.51 (see facts) | 10.6 ms | 38.0 KiB | 416.0 KiB | units_produced 987, mean_first_item_s 0.52 |
| `concurrency.final_delegation` | medium | written again | 215 ms | reference | 215 ms | 122.3 KiB | 768.0 KiB | units_produced 21774, mean_first_item_s 5.58 |
| `concurrency.final_delegation` | medium | passed on | 143 ms | 0.66 (see facts) | 142 ms | 118.4 KiB | 796.0 KiB | units_produced 14581, mean_first_item_s 1.58 |
| `concurrency.final_delegation` | large | written again | 1.08 s | reference | 1.08 s | 286.8 KiB | 1.0 MiB | units_produced 107528, mean_first_item_s 5.41 |
| `concurrency.final_delegation` | large | passed on | 737 ms | 0.68 (see facts) | 741 ms | 277.3 KiB | 896.0 KiB | units_produced 74254, mean_first_item_s 1.69 |
| `concurrency.final_delegation` | all_combined | written again | 333 ms | reference | 335 ms | 165.8 KiB | 780.0 KiB | units_produced 36160, mean_first_item_s 5.54 |
| `concurrency.final_delegation` | all_combined | passed on | 333 ms | 1.00 (see facts) | 335 ms | 156.6 KiB | 700.0 KiB | units_produced 36160, mean_first_item_s 5.54 |
| `concurrency.follower_recompute` | small | shared await | 1.99 ms | reference | 2.03 ms | 427.8 KiB | 688.0 KiB | computations 40, let_down 70 |
| `concurrency.follower_recompute` | small | everybody computes | 2.54 ms | 1.27 (see facts) | 2.54 ms | 525.8 KiB | 868.0 KiB | computations 320, let_down 0 |
| `concurrency.follower_recompute` | small | guarded | 3.43 ms | 1.72 (see facts) | 3.44 ms | 745.8 KiB | 1.0 MiB | computations 50, let_down 0 |
| `concurrency.follower_recompute` | medium | shared await | 20 ms | reference | 20 ms | 3.9 MiB | 4.8 MiB | computations 400, let_down 700 |
| `concurrency.follower_recompute` | medium | everybody computes | 26.3 ms | 1.31 (see facts) | 26.5 ms | 4.9 MiB | 5.6 MiB | computations 3200, let_down 0 |
| `concurrency.follower_recompute` | medium | guarded | 36.2 ms | 1.81 (see facts) | 36.3 ms | 7.1 MiB | 8.2 MiB | computations 500, let_down 0 |
| `concurrency.follower_recompute` | large | shared await | 53.6 ms | reference | 54.4 ms | 10.0 MiB | 12.2 MiB | computations 1000, let_down 1750 |
| `concurrency.follower_recompute` | large | everybody computes | 76.5 ms | 1.43 (see facts) | 76.3 ms | 12.6 MiB | 14.3 MiB | computations 8000, let_down 0 |
| `concurrency.follower_recompute` | large | guarded | 102 ms | 1.91 (see facts) | 104 ms | 17.9 MiB | 20.5 MiB | computations 1250, let_down 0 |
| `concurrency.gate_before_pool` | small | wait in the pool | 5.94 ms | reference | 5.85 ms | 308.9 KiB | 624.0 KiB | gate_wait_s 0, pool_wait_s 79.5633, total_wait_s 79.5633, simulated_s 10.3966 |
| `concurrency.gate_before_pool` | small | gate, then pool | 6.05 ms | 1.02 (see facts) | 6.15 ms | 314.3 KiB | 672.0 KiB | gate_wait_s 79.5633, pool_wait_s 0, total_wait_s 79.5633, simulated_s 10.3966 |
| `concurrency.gate_before_pool` | medium | wait in the pool | 29 ms | reference | 28.8 ms | 1.5 MiB | 2.0 MiB | gate_wait_s 0, pool_wait_s 941.176, total_wait_s 941.176, simulated_s 50.972 |
| `concurrency.gate_before_pool` | medium | gate, then pool | 30.1 ms | 1.04 (see facts) | 30.4 ms | 1.5 MiB | 1.9 MiB | gate_wait_s 941.176, pool_wait_s 0, total_wait_s 941.176, simulated_s 50.972 |
| `concurrency.gate_before_pool` | large | wait in the pool | 125 ms | reference | 128 ms | 5.8 MiB | 6.2 MiB | gate_wait_s 0, pool_wait_s 3407.78, total_wait_s 3407.78, simulated_s 200.552 |
| `concurrency.gate_before_pool` | large | gate, then pool | 128 ms | 1.03 (see facts) | 126 ms | 5.8 MiB | 6.2 MiB | gate_wait_s 3407.78, pool_wait_s 0, total_wait_s 3407.78, simulated_s 200.552 |
| `concurrency.group_verdict` | small | judge all | 8.31 ms | reference | 8.32 ms | 21.1 KiB | 180.0 KiB | judge_calls 600, wrong_elsewhere 0 |
| `concurrency.group_verdict` | small | judge a sample | 7.08 ms | 0.85 | 7.08 ms | 24.0 KiB | 116.0 KiB | judge_calls 411, wrong_elsewhere 0 |
| `concurrency.group_verdict` | medium | judge all | 24.6 ms | reference | 24.6 ms | 44.8 KiB | 100.0 KiB | judge_calls 1800, wrong_elsewhere 0 |
| `concurrency.group_verdict` | medium | judge a sample | 15.9 ms | 0.65 | 16 ms | 51.2 KiB | 164.0 KiB | judge_calls 868, wrong_elsewhere 0 |
| `concurrency.group_verdict` | large | judge all | 82.2 ms | reference | 83.2 ms | 166.7 KiB | 196.0 KiB | judge_calls 6000, wrong_elsewhere 0 |
| `concurrency.group_verdict` | large | judge a sample | 45.7 ms | 0.56 | 45.9 ms | 166.5 KiB | 200.0 KiB | judge_calls 2352, wrong_elsewhere 14 |
| `concurrency.hedged_request` | small | one request | 2.55 ms | reference | 2.56 ms | 185.3 KiB | 520.0 KiB | median_s 0.1, p99_s 1.4, sent 120 |
| `concurrency.hedged_request` | small | a second after 0.3 s | 5.27 ms | 2.07 (see facts) | 5.28 ms | 198.5 KiB | 380.0 KiB | median_s 0.1, p99_s 1.4, sent 133 |
| `concurrency.hedged_request` | medium | one request | 26.5 ms | reference | 26.5 ms | 1.8 MiB | 2.1 MiB | median_s 0.1, p99_s 1.5, sent 1200 |
| `concurrency.hedged_request` | medium | a second after 0.3 s | 53.5 ms | 2.02 (see facts) | 53.5 ms | 1.8 MiB | 2.3 MiB | median_s 0.1, p99_s 1.5, sent 1356 |
| `concurrency.hedged_request` | large | one request | 67.1 ms | reference | 67.2 ms | 4.4 MiB | 5.2 MiB | median_s 0.1, p99_s 1.5, sent 3000 |
| `concurrency.hedged_request` | large | a second after 0.3 s | 136 ms | 2.03 (see facts) | 138 ms | 4.4 MiB | 5.4 MiB | median_s 0.1, p99_s 1.5, sent 3390 |
| `concurrency.host_spacing` | small | one global pause | 5.92 ms | reference | 5.94 ms | 327.4 KiB | 660.0 KiB | simulated_s 199.2, shortest_gap_s 1 |
| `concurrency.host_spacing` | small | a pause per host | 2.92 ms | 0.49 (see facts) | 2.93 ms | 341.1 KiB | 476.0 KiB | simulated_s 18.2, shortest_gap_s 1 |
| `concurrency.host_spacing` | medium | one global pause | 29.1 ms | reference | 29 ms | 1.6 MiB | 2.0 MiB | simulated_s 999.2, shortest_gap_s 1 |
| `concurrency.host_spacing` | medium | a pause per host | 13.5 ms | 0.46 (see facts) | 13.5 ms | 1.7 MiB | 2.0 MiB | simulated_s 18.2, shortest_gap_s 1 |
| `concurrency.host_spacing` | large | one global pause | 72 ms | reference | 75.5 ms | 4.0 MiB | 4.6 MiB | simulated_s 2499.2, shortest_gap_s 1 |
| `concurrency.host_spacing` | large | a pause per host | 34.3 ms | 0.48 (see facts) | 34.9 ms | 4.2 MiB | 4.8 MiB | simulated_s 20.2, shortest_gap_s 1 |
| `concurrency.hot_swap_limit` | small | fixed until a restart | 7 ms | reference | 6.99 ms | 580.7 KiB | 928.0 KiB | simulated_s 103.914, most_running 4 |
| `concurrency.hot_swap_limit` | small | changed while running | 6.85 ms | 0.98 (see facts) | 6.86 ms | 586.8 KiB | 988.0 KiB | simulated_s 22.69, most_running 32 |
| `concurrency.hot_swap_limit` | medium | fixed until a restart | 34.5 ms | reference | 34.6 ms | 2.8 MiB | 3.1 MiB | simulated_s 498.325, most_running 4 |
| `concurrency.hot_swap_limit` | medium | changed while running | 34.4 ms | 1.00 (see facts) | 34.6 ms | 2.9 MiB | 3.3 MiB | simulated_s 109.15, most_running 32 |
| `concurrency.hot_swap_limit` | large | fixed until a restart | 70 ms | reference | 70.4 ms | 5.7 MiB | 6.2 MiB | simulated_s 1000.41, most_running 4 |
| `concurrency.hot_swap_limit` | large | changed while running | 69.5 ms | 0.99 (see facts) | 71.8 ms | 5.7 MiB | 6.2 MiB | simulated_s 218.08, most_running 32 |
| `concurrency.in_flight_per_key` | small | only a limit for all | 3.51 ms | reference | 3.54 ms | 109.8 KiB | 288.0 KiB | quiet_median 131, quiet_worst 140, refused 0 |
| `concurrency.in_flight_per_key` | small | and 4 for each key | 4.38 ms | 1.25 (see facts) | 4.39 ms | 47.0 KiB | 200.0 KiB | quiet_median 30, quiet_worst 30, refused 14 |
| `concurrency.in_flight_per_key` | medium | only a limit for all | 16.9 ms | reference | 17 ms | 413.0 KiB | 828.0 KiB | quiet_median 386, quiet_worst 634, refused 0 |
| `concurrency.in_flight_per_key` | medium | and 4 for each key | 20.8 ms | 1.23 (see facts) | 21.5 ms | 120.5 KiB | 412.0 KiB | quiet_median 30, quiet_worst 30, refused 74 |
| `concurrency.in_flight_per_key` | large | only a limit for all | 54.6 ms | reference | 54.7 ms | 1.3 MiB | 1.6 MiB | quiet_median 776, quiet_worst 1429, refused 0 |
| `concurrency.in_flight_per_key` | large | and 4 for each key | 66.6 ms | 1.22 (see facts) | 66.9 ms | 268.7 KiB | 492.0 KiB | quiet_median 30, quiet_worst 30, refused 249 |
| `concurrency.inherited_priority` | small | class named per call | 3.86 ms | reference | 3.86 ms | 101.8 KiB | 0 B | urgent_mean_wait 3.78723, jobs 934 |
| `concurrency.inherited_priority` | small | class inherited | 3.71 ms | 0.96 (see facts) | 3.71 ms | 116.4 KiB | 4.0 KiB | urgent_mean_wait 2.11702, jobs 934 |
| `concurrency.inherited_priority` | medium | class named per call | 38.7 ms | reference | 38.7 ms | 1.2 MiB | 716.0 KiB | urgent_mean_wait 3.68415, jobs 9006 |
| `concurrency.inherited_priority` | medium | class inherited | 37.3 ms | 0.96 (see facts) | 37.4 ms | 1.2 MiB | 1.0 MiB | urgent_mean_wait 2.17104, jobs 9006 |
| `concurrency.inherited_priority` | large | class named per call | 266 ms | reference | 266 ms | 5.3 MiB | 7.0 MiB | urgent_mean_wait 3.47642, jobs 60362 |
| `concurrency.inherited_priority` | large | class inherited | 260 ms | 0.98 (see facts) | 261 ms | 6.3 MiB | 9.8 MiB | urgent_mean_wait 2.08555, jobs 60362 |
| `concurrency.interim_notice` | small | silent | 697 us | reference | 705 us | 14.7 KiB | 280.0 KiB | longest_silence_s 16.1959, mean_longest_silence_s 3.90808, notices 0, writer_calls 0, virtual_s 78.1616 |
| `concurrency.interim_notice` | small | notices | 7.29 ms | 10.46 (see facts) | 7.55 ms | 26.2 KiB | 304.0 KiB | longest_silence_s 6, mean_longest_silence_s 2.31489, notices 13, writer_calls 31, virtual_s 78.1616 |
| `concurrency.interim_notice` | medium | silent | 5.98 ms | reference | 5.86 ms | 30.5 KiB | 344.0 KiB | longest_silence_s 16.0412, mean_longest_silence_s 3.98825, notices 0, writer_calls 0, virtual_s 797.65 |
| `concurrency.interim_notice` | medium | notices | 73.2 ms | 12.23 (see facts) | 77.5 ms | 42.0 KiB | 324.0 KiB | longest_silence_s 6, mean_longest_silence_s 2.45057, notices 126, writer_calls 357, virtual_s 797.65 |
| `concurrency.interim_notice` | large | silent | 25.4 ms | reference | 25.7 ms | 103.5 KiB | 252.0 KiB | longest_silence_s 16.9857, mean_longest_silence_s 4.05867, notices 0, writer_calls 0, virtual_s 4058.67 |
| `concurrency.interim_notice` | large | notices | 354 ms | 13.96 (see facts) | 360 ms | 114.6 KiB | 384.0 KiB | longest_silence_s 6, mean_longest_silence_s 2.4876, notices 633, writer_calls 1789, virtual_s 4058.67 |
| `concurrency.interim_notice` | quick answers only | silent | 5.05 ms | reference | 5.17 ms | 30.5 KiB | 340.0 KiB | longest_silence_s 0.995851, mean_longest_silence_s 0.596227, notices 0, writer_calls 0, virtual_s 119.245 |
| `concurrency.interim_notice` | quick answers only | notices | 54.1 ms | 10.72 (see facts) | 55.4 ms | 41.2 KiB | 348.0 KiB | longest_silence_s 0.995851, mean_longest_silence_s 0.596227, notices 0, writer_calls 131, virtual_s 119.245 |
| `concurrency.judge_cascade` | small | always expensive | 4.2 ms | reference | 4.23 ms | 17.8 KiB | 452.0 KiB | agreement 1, expensive_calls 500, cheap_verdicts 0, simulated_s 1000 |
| `concurrency.judge_cascade` | small | cascade | 4 ms | 0.95 (see facts) | 4.01 ms | 40.8 KiB | 316.0 KiB | agreement 1, expensive_calls 119, cheap_verdicts 209, simulated_s 254.4 |
| `concurrency.judge_cascade` | medium | always expensive | 24.7 ms | reference | 24.8 ms | 60.4 KiB | 264.0 KiB | agreement 1, expensive_calls 3000, cheap_verdicts 0, simulated_s 6000 |
| `concurrency.judge_cascade` | medium | cascade | 24.6 ms | 1.00 (see facts) | 24.7 ms | 228.0 KiB | 452.0 KiB | agreement 0.999667, expensive_calls 795, cheap_verdicts 1244, simulated_s 1691.95 |
| `concurrency.judge_cascade` | large | always expensive | 82.9 ms | reference | 82.9 ms | 175.9 KiB | 420.0 KiB | agreement 1, expensive_calls 10000, cheap_verdicts 0, simulated_s 20000 |
| `concurrency.judge_cascade` | large | cascade | 82.8 ms | 1.00 (see facts) | 83 ms | 800.9 KiB | 996.0 KiB | agreement 0.9986, expensive_calls 2674, cheap_verdicts 4016, simulated_s 5682.5 |
| `concurrency.judged_end_of_input` | small | long silence limit | 130 us | reference | 130 us | 7.3 KiB | 0 B | mean_wait_s 3, cut_off 0, questions 0 |
| `concurrency.judged_end_of_input` | small | short silence limit | 158 us | 1.21 (see facts) | 159 us | 7.2 KiB | 0 B | mean_wait_s 0.5, cut_off 15, questions 0 |
| `concurrency.judged_end_of_input` | small | judged | 603 us | 4.63 (see facts) | 602 us | 8.3 KiB | 20.0 KiB | mean_wait_s 0.675, cut_off 2, questions 92 |
| `concurrency.judged_end_of_input` | small | judge never answers | 324 us | 2.49 (see facts) | 327 us | 7.9 KiB | 12.0 KiB | mean_wait_s 3, cut_off 0, questions 6 |
| `concurrency.judged_end_of_input` | medium | long silence limit | 1.13 ms | reference | 1.15 ms | 27.8 KiB | 0 B | mean_wait_s 3, cut_off 0, questions 0 |
| `concurrency.judged_end_of_input` | medium | short silence limit | 1.39 ms | 1.23 (see facts) | 1.38 ms | 27.8 KiB | 68.0 KiB | mean_wait_s 0.5, cut_off 121, questions 0 |
| `concurrency.judged_end_of_input` | medium | judged | 5.71 ms | 5.03 (see facts) | 5.59 ms | 28.9 KiB | 0 B | mean_wait_s 0.6175, cut_off 12, questions 862 |
| `concurrency.judged_end_of_input` | medium | judge never answers | 2.93 ms | 2.58 (see facts) | 2.87 ms | 28.5 KiB | 0 B | mean_wait_s 3, cut_off 0, questions 58 |
| `concurrency.judged_end_of_input` | large | long silence limit | 8.67 ms | reference | 8.54 ms | 172.8 KiB | 164.0 KiB | mean_wait_s 3, cut_off 0, questions 0 |
| `concurrency.judged_end_of_input` | large | short silence limit | 9.93 ms | 1.15 (see facts) | 9.86 ms | 180.2 KiB | 44.0 KiB | mean_wait_s 0.5, cut_off 914, questions 0 |
| `concurrency.judged_end_of_input` | large | judged | 40.9 ms | 4.71 (see facts) | 41 ms | 173.9 KiB | 112.0 KiB | mean_wait_s 0.582233, cut_off 103, questions 6407 |
| `concurrency.judged_end_of_input` | large | judge never answers | 22.1 ms | 2.55 (see facts) | 21.9 ms | 173.7 KiB | 36.0 KiB | mean_wait_s 3, cut_off 0, questions 436 |
| `concurrency.judged_end_of_input` | no hesitation | long silence limit | 1.11 ms | reference | 1.1 ms | 27.9 KiB | 0 B | mean_wait_s 3, cut_off 0, questions 0 |
| `concurrency.judged_end_of_input` | no hesitation | short silence limit | 1.11 ms | 1.00 (see facts) | 1.12 ms | 27.9 KiB | 0 B | mean_wait_s 0.5, cut_off 0, questions 0 |
| `concurrency.judged_end_of_input` | no hesitation | judged | 4.84 ms | 4.36 (see facts) | 4.84 ms | 29.0 KiB | 0 B | mean_wait_s 0.6005, cut_off 0, questions 687 |
| `concurrency.judged_end_of_input` | no hesitation | judge never answers | 2.89 ms | 2.60 (see facts) | 2.91 ms | 28.8 KiB | 0 B | mean_wait_s 3, cut_off 0, questions 57 |
| `concurrency.keyed_lock` | small | threads, one lock | 39.6 ms | reference | 7.89 ms | 87.7 KiB | 324.0 KiB | - |
| `concurrency.keyed_lock` | small | threads, keyed | 8.66 ms | 0.22 | 5.72 ms | 86.1 KiB | 276.0 KiB | - |
| `concurrency.keyed_lock` | small | tasks, one lock | 46.1 ms | 1.16 | 11.7 ms | 86.0 KiB | 668.0 KiB | - |
| `concurrency.keyed_lock` | small | tasks, keyed | 9.32 ms | 0.24 | 8.51 ms | 148.1 KiB | 864.0 KiB | - |
| `concurrency.keyed_lock` | medium | threads, one lock | 201 ms | reference | 29.1 ms | 299.4 KiB | 540.0 KiB | - |
| `concurrency.keyed_lock` | medium | threads, keyed | 30.6 ms | 0.15 | 20.4 ms | 298.5 KiB | 464.0 KiB | - |
| `concurrency.keyed_lock` | medium | tasks, one lock | 236 ms | 1.18 | 58.7 ms | 342.2 KiB | 892.0 KiB | - |
| `concurrency.keyed_lock` | medium | tasks, keyed | 33 ms | 0.16 | 31.4 ms | 504.4 KiB | 1.1 MiB | - |
| `concurrency.keyed_lock` | large | threads, one lock | 460 ms | reference | 61.8 ms | 654.0 KiB | 816.0 KiB | - |
| `concurrency.keyed_lock` | large | threads, keyed | 59.6 ms | 0.13 | 37.1 ms | 652.2 KiB | 864.0 KiB | - |
| `concurrency.keyed_lock` | large | tasks, one lock | 559 ms | 1.21 | 145 ms | 789.7 KiB | 1.2 MiB | - |
| `concurrency.keyed_lock` | large | tasks, keyed | 53.7 ms | 0.12 | 56.7 ms | 1.2 MiB | 1.8 MiB | - |
| `concurrency.latest_only` | small | run all | 4.08 ms | reference | 4.08 ms | 29.1 KiB | 248.0 KiB | right_at_the_end 0.25, work_steps 320, published 64 |
| `concurrency.latest_only` | small | latest only | 2.39 ms | 0.59 | 2.4 ms | 18.4 KiB | 372.0 KiB | right_at_the_end 1, work_steps 142, published 8 |
| `concurrency.latest_only` | medium | run all | 20.1 ms | reference | 20.3 ms | 31.4 KiB | 464.0 KiB | right_at_the_end 0.45, work_steps 1600, published 320 |
| `concurrency.latest_only` | medium | latest only | 11.2 ms | 0.56 | 11.2 ms | 18.5 KiB | 256.0 KiB | right_at_the_end 1, work_steps 682, published 44 |
| `concurrency.latest_only` | large | run all | 74.6 ms | reference | 75.4 ms | 31.4 KiB | 476.0 KiB | right_at_the_end 0.313333, work_steps 6000, published 1200 |
| `concurrency.latest_only` | large | latest only | 40.3 ms | 0.54 | 40.4 ms | 18.6 KiB | 428.0 KiB | right_at_the_end 1, work_steps 2420, published 165 |
| `concurrency.layered_limits` | small | widest first | 7.54 ms | reference | 7.59 ms | 114.7 KiB | 88.0 KiB | ordinary_allowed 0.285, flood_allowed 0.00725 |
| `concurrency.layered_limits` | small | narrowest first | 10.3 ms | 1.36 (see facts) | 10.4 ms | 112.4 KiB | 104.0 KiB | ordinary_allowed 1, flood_allowed 0.00725 |
| `concurrency.layered_limits` | medium | widest first | 20.4 ms | reference | 20.6 ms | 257.3 KiB | 100.0 KiB | ordinary_allowed 0.18375, flood_allowed 0.00408333 |
| `concurrency.layered_limits` | medium | narrowest first | 30.3 ms | 1.48 (see facts) | 30.6 ms | 268.0 KiB | 108.0 KiB | ordinary_allowed 1, flood_allowed 0.00408333 |
| `concurrency.layered_limits` | large | widest first | 54.9 ms | reference | 56.3 ms | 596.9 KiB | 40.0 KiB | ordinary_allowed 0.13875, flood_allowed 0.00278125 |
| `concurrency.layered_limits` | large | narrowest first | 78.6 ms | 1.43 (see facts) | 78.4 ms | 613.7 KiB | 408.0 KiB | ordinary_allowed 1, flood_allowed 0.00278125 |
| `concurrency.learned_judge` | small | always expensive | 651 us | reference | 667 us | 15.3 KiB | 188.0 KiB | expensive_calls 500, saved_share 0, errors 0 |
| `concurrency.learned_judge` | small | learned on the log | 29.5 ms | 45.36 (see facts) | 29.2 ms | 619.9 KiB | 348.0 KiB | expensive_calls 500, saved_share 0, errors 0 |
| `concurrency.learned_judge` | medium | always expensive | 3.07 ms | reference | 3.1 ms | 57.7 KiB | 184.0 KiB | expensive_calls 3000, saved_share 0, errors 0 |
| `concurrency.learned_judge` | medium | learned on the log | 148 ms | 48.24 (see facts) | 147 ms | 2.0 MiB | 2.2 MiB | expensive_calls 193, saved_share 0.936, errors 37 |
| `concurrency.learned_judge` | large | always expensive | 8.86 ms | reference | 9 ms | 138.3 KiB | 0 B | expensive_calls 8000, saved_share 0, errors 0 |
| `concurrency.learned_judge` | large | learned on the log | 409 ms | 46.22 (see facts) | 410 ms | 5.0 MiB | 4.8 MiB | expensive_calls 448, saved_share 0.944, errors 67 |
| `concurrency.learned_judge` | no_rule | always expensive | 3.24 ms | reference | 3.25 ms | 57.9 KiB | 192.0 KiB | expensive_calls 3000, saved_share 0, errors 0 |
| `concurrency.learned_judge` | no_rule | learned on the log | 176 ms | 54.35 (see facts) | 174 ms | 3.4 MiB | 3.7 MiB | expensive_calls 3000, saved_share 0, errors 0 |
| `concurrency.learned_level_gate` | small | fixed, low | 323 us | reference | 325 us | 75.8 KiB | 56.0 KiB | lost_first_frames 0, lost_frames 0, background_starts 10, delay_frames 0 |
| `concurrency.learned_level_gate` | small | fixed, high | 287 us | 0.89 (see facts) | 288 us | 74.8 KiB | 68.0 KiB | lost_first_frames 0, lost_frames 0, background_starts 0, delay_frames 0 |
| `concurrency.learned_level_gate` | small | learned level | 1.62 ms | 5.01 (see facts) | 1.65 ms | 75.5 KiB | 28.0 KiB | lost_first_frames 0, lost_frames 0, background_starts 0, delay_frames 3 |
| `concurrency.learned_level_gate` | medium | fixed, low | 1.81 ms | reference | 1.83 ms | 623.5 KiB | 88.0 KiB | lost_first_frames 0, lost_frames 0, background_starts 65, delay_frames 0 |
| `concurrency.learned_level_gate` | medium | fixed, high | 1.56 ms | 0.86 (see facts) | 1.56 ms | 309.4 KiB | 196.0 KiB | lost_first_frames 9, lost_frames 9, background_starts 0, delay_frames 0 |
| `concurrency.learned_level_gate` | medium | learned level | 9.12 ms | 5.05 (see facts) | 9.17 ms | 310.5 KiB | 144.0 KiB | lost_first_frames 0, lost_frames 0, background_starts 0, delay_frames 3 |
| `concurrency.learned_level_gate` | large | fixed, low | 9.52 ms | reference | 9.72 ms | 2.6 MiB | 2.3 MiB | lost_first_frames 0, lost_frames 0, background_starts 337, delay_frames 0 |
| `concurrency.learned_level_gate` | large | fixed, high | 8.32 ms | 0.87 (see facts) | 8.33 ms | 2.6 MiB | 1.8 MiB | lost_first_frames 41, lost_frames 41, background_starts 0, delay_frames 0 |
| `concurrency.learned_level_gate` | large | learned level | 47.5 ms | 4.99 (see facts) | 48.3 ms | 2.6 MiB | 1.9 MiB | lost_first_frames 0, lost_frames 0, background_starts 0, delay_frames 3 |
| `concurrency.learned_level_gate` | the source gets weaker | fixed, low | 1.87 ms | reference | 1.88 ms | 623.5 KiB | 240.0 KiB | lost_first_frames 0, lost_frames 0, background_starts 65, delay_frames 0 |
| `concurrency.learned_level_gate` | the source gets weaker | fixed, high | 1.35 ms | 0.72 (see facts) | 1.34 ms | 152.5 KiB | 12.0 KiB | lost_first_frames 1513, lost_frames 1513, background_starts 0, delay_frames 0 |
| `concurrency.learned_level_gate` | the source gets weaker | learned level | 9.65 ms | 5.15 (see facts) | 9.85 ms | 624.9 KiB | 244.0 KiB | lost_first_frames 89, lost_frames 89, background_starts 35, delay_frames 7 |
| `concurrency.learned_level_gate` | one source, no background | fixed, low | 1.24 ms | reference | 1.26 ms | 309.4 KiB | 100.0 KiB | lost_first_frames 0, lost_frames 0, background_starts 0, delay_frames 0 |
| `concurrency.learned_level_gate` | one source, no background | fixed, high | 1.25 ms | 1.00 (see facts) | 1.26 ms | 309.4 KiB | 108.0 KiB | lost_first_frames 5, lost_frames 5, background_starts 0, delay_frames 0 |
| `concurrency.learned_level_gate` | one source, no background | learned level | 6.47 ms | 5.20 (see facts) | 6.49 ms | 310.4 KiB | 152.0 KiB | lost_first_frames 0, lost_frames 0, background_starts 0, delay_frames 3 |
| `concurrency.learned_quota` | small | guess 30 | 4.53 ms | reference | 4.55 ms | 48.9 KiB | 392.0 KiB | sent 401, refused 2, simulated_min 11.3485 |
| `concurrency.learned_quota` | small | learn | 4.54 ms | 1.00 (see facts) | 4.55 ms | 49.3 KiB | 464.0 KiB | sent 406, refused 7, simulated_min 3.40444 |
| `concurrency.learned_quota` | medium | guess 30 | 22 ms | reference | 22.2 ms | 123.0 KiB | 412.0 KiB | sent 2018, refused 19, simulated_min 60.3487 |
| `concurrency.learned_quota` | medium | learn | 21.9 ms | 0.99 (see facts) | 21.9 ms | 122.2 KiB | 372.0 KiB | sent 2016, refused 17, simulated_min 15.4522 |
| `concurrency.learned_quota` | large | guess 30 | 87.4 ms | reference | 87.5 ms | 400.3 KiB | 584.0 KiB | sent 8080, refused 81, simulated_min 243.361 |
| `concurrency.learned_quota` | large | learn | 86.3 ms | 0.99 (see facts) | 86.4 ms | 398.3 KiB | 492.0 KiB | sent 8059, refused 60, simulated_min 61.4063 |
| `concurrency.length_sorted_batches` | small | as they come | 3.17 ms | reference | 3.19 ms | 40.7 KiB | 4.0 KiB | padded_cells 679441, batches 45 |
| `concurrency.length_sorted_batches` | small | sorted, window 256 | 1.66 ms | 0.53 | 1.67 ms | 92.8 KiB | 164.0 KiB | padded_cells 248590, batches 18 |
| `concurrency.length_sorted_batches` | small | sorted, window 4096 | 1.45 ms | 0.46 | 1.46 ms | 174.7 KiB | 4.0 KiB | padded_cells 189492, batches 12 |
| `concurrency.length_sorted_batches` | medium | as they come | 29.7 ms | reference | 29.8 ms | 355.4 KiB | 476.0 KiB | padded_cells 6.29833e+06, batches 416 |
| `concurrency.length_sorted_batches` | medium | sorted, window 256 | 16.8 ms | 0.56 | 16.9 ms | 414.3 KiB | 492.0 KiB | padded_cells 2.42763e+06, batches 179 |
| `concurrency.length_sorted_batches` | medium | sorted, window 4096 | 14.3 ms | 0.48 | 14.3 ms | 1.1 MiB | 1.2 MiB | padded_cells 1.61887e+06, batches 101 |
| `concurrency.length_sorted_batches` | large | as they come | 149 ms | reference | 149 ms | 1.7 MiB | 1.9 MiB | padded_cells 3.17103e+07, batches 2091 |
| `concurrency.length_sorted_batches` | large | sorted, window 256 | 85.9 ms | 0.58 | 86 ms | 1.8 MiB | 2.2 MiB | padded_cells 1.20834e+07, batches 877 |
| `concurrency.length_sorted_batches` | large | sorted, window 4096 | 73.9 ms | 0.50 | 74.8 ms | 2.5 MiB | 3.0 MiB | padded_cells 8.02333e+06, batches 503 |
| `concurrency.library_thread_caps` | small | environment as it is | 9.73 ms | reference | 12.5 ms | 116.9 KiB | 616.0 KiB | library_threads 40 |
| `concurrency.library_thread_caps` | small | share of the cores | 5.51 ms | 0.57 (see facts) | 8.55 ms | 43.0 KiB | 440.0 KiB | library_threads 8 |
| `concurrency.library_thread_caps` | medium | environment as it is | 34 ms | reference | 60.4 ms | 182.5 KiB | 720.0 KiB | library_threads 40 |
| `concurrency.library_thread_caps` | medium | share of the cores | 29.6 ms | 0.87 (see facts) | 58 ms | 106.5 KiB | 444.0 KiB | library_threads 8 |
| `concurrency.library_thread_caps` | large | environment as it is | 166 ms | reference | 330 ms | 535.4 KiB | 1.0 MiB | library_threads 40 |
| `concurrency.library_thread_caps` | large | share of the cores | 164 ms | 0.99 (see facts) | 332 ms | 458.3 KiB | 840.0 KiB | library_threads 8 |
| `concurrency.load_dependent_effort` | small | fixed effort | 3.3 ms | reference | 3.3 ms | 39.5 KiB | 348.0 KiB | refused 32, full_effort 1, p95_wait_s 4.76732 |
| `concurrency.load_dependent_effort` | small | by load | 4.09 ms | 1.24 (see facts) | 4.09 ms | 30.1 KiB | 452.0 KiB | refused 0, full_effort 0.18, p95_wait_s 1.2 |
| `concurrency.load_dependent_effort` | medium | fixed effort | 19.6 ms | reference | 19.9 ms | 56.0 KiB | 412.0 KiB | refused 352, full_effort 1, p95_wait_s 4.77798 |
| `concurrency.load_dependent_effort` | medium | by load | 28.8 ms | 1.47 (see facts) | 28.4 ms | 60.8 KiB | 400.0 KiB | refused 0, full_effort 0.19375, p95_wait_s 1.2 |
| `concurrency.load_dependent_effort` | large | fixed effort | 95.3 ms | reference | 94.7 ms | 125.9 KiB | 388.0 KiB | refused 1784, full_effort 1, p95_wait_s 4.78489 |
| `concurrency.load_dependent_effort` | large | by load | 138 ms | 1.44 (see facts) | 139 ms | 194.2 KiB | 588.0 KiB | refused 3, full_effort 0.195647, p95_wait_s 1.2 |
| `concurrency.loops_apart` | small | loops in every replica | 667 us | reference | 672 us | 39.7 KiB | 396.0 KiB | rounds_run 48 |
| `concurrency.loops_apart` | small | one owner by lease | 40.4 ms | 60.64 (see facts) | 9.32 ms | 101.7 KiB | 1.6 MiB | rounds_run 12 |
| `concurrency.loops_apart` | medium | loops in every replica | 1.25 ms | reference | 1.24 ms | 46.8 KiB | 284.0 KiB | rounds_run 160 |
| `concurrency.loops_apart` | medium | one owner by lease | 47 ms | 37.68 (see facts) | 17.5 ms | 137.2 KiB | 1.9 MiB | rounds_run 40 |
| `concurrency.loops_apart` | large | loops in every replica | 2.74 ms | reference | 2.84 ms | 67.0 KiB | 572.0 KiB | rounds_run 480 |
| `concurrency.loops_apart` | large | one owner by lease | 56.5 ms | 20.59 (see facts) | 30.2 ms | 146.0 KiB | 1.6 MiB | rounds_run 120 |
| `concurrency.narrow_lock` | small | lock around the work | 40.1 ms | reference | 20.9 ms | 50.6 KiB | 244.0 KiB | computed 20, most_computing 1 |
| `concurrency.narrow_lock` | small | lock around the table | 7.98 ms | 0.20 | 3.9 ms | 49.6 KiB | 72.0 KiB | computed 37, most_computing 8 |
| `concurrency.narrow_lock` | medium | lock around the work | 303 ms | reference | 97.4 ms | 74.5 KiB | 40.0 KiB | computed 100, most_computing 1 |
| `concurrency.narrow_lock` | medium | lock around the table | 39.7 ms | 0.13 | 9.46 ms | 75.5 KiB | 104.0 KiB | computed 131, most_computing 8 |
| `concurrency.narrow_lock` | large | lock around the work | 1.05 s | reference | 286 ms | 133.5 KiB | 292.0 KiB | computed 250, most_computing 1 |
| `concurrency.narrow_lock` | large | lock around the table | 119 ms | 0.11 | 18.9 ms | 131.1 KiB | 436.0 KiB | computed 289, most_computing 8 |
| `concurrency.no_progress_stop` | small | 12 rounds | 2.42 ms | reference | 2.42 ms | 8.7 KiB | 0 B | rounds 144 |
| `concurrency.no_progress_stop` | small | until nothing is new | 1.88 ms | 0.78 | 1.89 ms | 11.1 KiB | 0 B | rounds 52 |
| `concurrency.no_progress_stop` | medium | 12 rounds | 14.6 ms | reference | 14.7 ms | 6.1 KiB | 0 B | rounds 144 |
| `concurrency.no_progress_stop` | medium | until nothing is new | 4.74 ms | 0.33 | 4.76 ms | 7.5 KiB | 24.0 KiB | rounds 44 |
| `concurrency.no_progress_stop` | large | 12 rounds | 67.4 ms | reference | 68 ms | 7.7 KiB | 16.0 KiB | rounds 144 |
| `concurrency.no_progress_stop` | large | until nothing is new | 23.6 ms | 0.35 | 23.7 ms | 10.2 KiB | 20.0 KiB | rounds 50 |
| `concurrency.off_loop` | small | on the loop | 4.49 ms | reference | 4.49 ms | 11.6 KiB | 52.0 KiB | longest_gap_ms 4.67 |
| `concurrency.off_loop` | small | all in threads | 4.58 ms | 1.02 (see facts) | 7.44 ms | 32.1 KiB | 432.0 KiB | longest_gap_ms 0.964 |
| `concurrency.off_loop` | small | threads + processes | 3.39 ms | 0.75 (see facts) | 6.7 ms | 41.8 KiB | 12.0 KiB | longest_gap_ms 0.593 |
| `concurrency.off_loop` | medium | on the loop | 40.8 ms | reference | 41.1 ms | 15.6 KiB | 52.0 KiB | longest_gap_ms 40.202 |
| `concurrency.off_loop` | medium | all in threads | 32.8 ms | 0.80 (see facts) | 55 ms | 39.8 KiB | 512.0 KiB | longest_gap_ms 5.207 |
| `concurrency.off_loop` | medium | threads + processes | 13.1 ms | 0.32 (see facts) | 35.1 ms | 49.8 KiB | 20.0 KiB | longest_gap_ms 1.477 |
| `concurrency.off_loop` | large | on the loop | 132 ms | reference | 133 ms | 15.6 KiB | 144.0 KiB | longest_gap_ms 130.674 |
| `concurrency.off_loop` | large | all in threads | 110 ms | 0.83 (see facts) | 165 ms | 39.4 KiB | 420.0 KiB | longest_gap_ms 40.098 |
| `concurrency.off_loop` | large | threads + processes | 44.2 ms | 0.33 (see facts) | 98.4 ms | 50.8 KiB | 176.0 KiB | longest_gap_ms 1.468 |
| `concurrency.overflow_route` | small | wait for the preferred | 5.43 ms | reference | 5.44 ms | 511.6 KiB | 804.0 KiB | longest_call_s 38.5, simulated_s 52.5, failed 40, by_preferred 300 |
| `concurrency.overflow_route` | small | overflow | 4.12 ms | 0.76 (see facts) | 4.11 ms | 452.4 KiB | 640.0 KiB | longest_call_s 5.2, simulated_s 15.2, failed 7, by_preferred 8 |
| `concurrency.overflow_route` | medium | wait for the preferred | 37.3 ms | reference | 37.4 ms | 3.0 MiB | 3.7 MiB | longest_call_s 242.2, simulated_s 341.2, failed 240, by_preferred 2000 |
| `concurrency.overflow_route` | medium | overflow | 29.3 ms | 0.79 (see facts) | 29.3 ms | 2.9 MiB | 3.4 MiB | longest_call_s 5.2, simulated_s 100.2, failed 28, by_preferred 370 |
| `concurrency.overflow_route` | large | wait for the preferred | 94.2 ms | reference | 94.5 ms | 7.3 MiB | 8.8 MiB | longest_call_s 586, simulated_s 835, failed 560, by_preferred 5000 |
| `concurrency.overflow_route` | large | overflow | 75.5 ms | 0.80 (see facts) | 75.6 ms | 7.1 MiB | 8.3 MiB | longest_call_s 5.2, simulated_s 250.2, failed 63, by_preferred 946 |
| `concurrency.own_echo` | small | judge every time | 2.99 us | reference | 3.06 us | 896 B | 0 B | judge_calls 24, real_inputs_dropped 0 |
| `concurrency.own_echo` | small | echo check first | 14 ms | 4699.33 (see facts) | 14.2 ms | 29.2 KiB | 16.0 KiB | judge_calls 12, real_inputs_dropped 0 |
| `concurrency.own_echo` | medium | judge every time | 10 us | reference | 10 us | 2.2 KiB | 60.0 KiB | judge_calls 96, real_inputs_dropped 0 |
| `concurrency.own_echo` | medium | echo check first | 56.1 ms | 5589.39 (see facts) | 58.2 ms | 29.9 KiB | 0 B | judge_calls 47, real_inputs_dropped 1 |
| `concurrency.own_echo` | large | judge every time | 38.7 us | reference | 39.2 us | 6.8 KiB | 52.0 KiB | judge_calls 384, real_inputs_dropped 0 |
| `concurrency.own_echo` | large | echo check first | 221 ms | 5704.03 (see facts) | 222 ms | 32.7 KiB | 0 B | judge_calls 186, real_inputs_dropped 6 |
| `concurrency.own_echo` | no echo at all | judge every time | 9.54 us | reference | 9.67 us | 2.2 KiB | 32.0 KiB | judge_calls 96, real_inputs_dropped 0 |
| `concurrency.own_echo` | no echo at all | echo check first | 57.2 ms | 5989.27 (see facts) | 57.4 ms | 29.9 KiB | 0 B | judge_calls 96, real_inputs_dropped 0 |
| `concurrency.owned_tasks` | small | create and forget | 1.92 ms | reference | 1.91 ms | 266.9 KiB | 528.0 KiB | finished 160, errors_reported 0, left_behind 20 |
| `concurrency.owned_tasks` | small | task owner | 1.86 ms | 0.97 (see facts) | 1.83 ms | 300.2 KiB | 640.0 KiB | finished 160, errors_reported 20, left_behind 0 |
| `concurrency.owned_tasks` | medium | create and forget | 19.3 ms | reference | 19.5 ms | 2.6 MiB | 3.2 MiB | finished 1600, errors_reported 0, left_behind 200 |
| `concurrency.owned_tasks` | medium | task owner | 19.6 ms | 1.01 (see facts) | 19.8 ms | 3.0 MiB | 3.6 MiB | finished 1600, errors_reported 200, left_behind 0 |
| `concurrency.owned_tasks` | large | create and forget | 106 ms | reference | 107 ms | 13.1 MiB | 15.6 MiB | finished 8000, errors_reported 0, left_behind 1000 |
| `concurrency.owned_tasks` | large | task owner | 111 ms | 1.05 (see facts) | 111 ms | 14.8 MiB | 17.3 MiB | finished 8000, errors_reported 1000, left_behind 0 |
| `concurrency.pipelined_pieces` | small | the whole first | 2.8 ms | reference | 2.84 ms | 24.8 KiB | 332.0 KiB | first_piece_after_s 9.14, done_after_s 12.62, stage_calls 21 |
| `concurrency.pipelined_pieces` | small | piece by piece | 3.81 ms | 1.36 (see facts) | 3.81 ms | 26.8 KiB | 308.0 KiB | first_piece_after_s 0.62, done_after_s 9.252, stage_calls 30 |
| `concurrency.pipelined_pieces` | medium | the whole first | 12.6 ms | reference | 12.9 ms | 78.3 KiB | 332.0 KiB | first_piece_after_s 42.58, done_after_s 60.644, stage_calls 98 |
| `concurrency.pipelined_pieces` | medium | piece by piece | 16.7 ms | 1.33 (see facts) | 16.7 ms | 78.5 KiB | 304.0 KiB | first_piece_after_s 0.62, done_after_s 42.52, stage_calls 124 |
| `concurrency.pipelined_pieces` | large | the whole first | 52.8 ms | reference | 52.8 ms | 286.0 KiB | 392.0 KiB | first_piece_after_s 170.26, done_after_s 246.72, stage_calls 420 |
| `concurrency.pipelined_pieces` | large | piece by piece | 68.8 ms | 1.30 (see facts) | 69.6 ms | 286.3 KiB | 328.0 KiB | first_piece_after_s 0.62, done_after_s 170.252, stage_calls 543 |
| `concurrency.plateau_stop` | small | 40 rounds | 443 us | reference | 443 us | 5.2 KiB | 32.0 KiB | rounds 40, failures_left 105 |
| `concurrency.plateau_stop` | small | stop on a plateau | 206 us | 0.47 | 209 us | 9.2 KiB | 4.0 KiB | rounds 7, failures_left 19 |
| `concurrency.plateau_stop` | medium | 40 rounds | 4.8 ms | reference | 4.84 ms | 19.3 KiB | 0 B | rounds 40, failures_left 1029 |
| `concurrency.plateau_stop` | medium | stop on a plateau | 2.33 ms | 0.49 | 2.34 ms | 51.7 KiB | 0 B | rounds 8, failures_left 207 |
| `concurrency.plateau_stop` | large | 40 rounds | 47.9 ms | reference | 47.9 ms | 160.0 KiB | 0 B | rounds 40, failures_left 9990 |
| `concurrency.plateau_stop` | large | stop on a plateau | 23.1 ms | 0.48 | 23.2 ms | 498.6 KiB | 0 B | rounds 8, failures_left 1991 |
| `concurrency.predicted_input_start` | small | wait, then start | 1.02 ms | reference | 1.03 ms | 17.4 KiB | 316.0 KiB | mean_wait_s 1, runs 50 |
| `concurrency.predicted_input_start` | small | start on the guess | 2.09 ms | 2.06 (see facts) | 2.12 ms | 22.3 KiB | 436.0 KiB | mean_wait_s 0.436, runs 53 |
| `concurrency.predicted_input_start` | medium | wait, then start | 9.06 ms | reference | 9.15 ms | 81.4 KiB | 440.0 KiB | mean_wait_s 1, runs 500 |
| `concurrency.predicted_input_start` | medium | start on the guess | 20.8 ms | 2.30 (see facts) | 20.8 ms | 88.4 KiB | 484.0 KiB | mean_wait_s 0.472, runs 560 |
| `concurrency.predicted_input_start` | large | wait, then start | 54.8 ms | reference | 55.2 ms | 439.0 KiB | 656.0 KiB | mean_wait_s 1, runs 3000 |
| `concurrency.predicted_input_start` | large | start on the guess | 122 ms | 2.23 (see facts) | 123 ms | 444.9 KiB | 772.0 KiB | mean_wait_s 0.471, runs 3355 |
| `concurrency.prefetch_one` | small | one by one | 1.14 ms | reference | 1.14 ms | 24.9 KiB | 300.0 KiB | simulated_s 120.215, loaded 60, most_waiting 1 |
| `concurrency.prefetch_one` | small | all ahead | 1.42 ms | 1.25 (see facts) | 1.45 ms | 27.3 KiB | 488.0 KiB | simulated_s 152.887, loaded 90, most_waiting 90 |
| `concurrency.prefetch_one` | small | one ahead | 2.13 ms | 1.87 (see facts) | 2.15 ms | 27.9 KiB | 304.0 KiB | simulated_s 70.4587, loaded 60, most_waiting 2 |
| `concurrency.prefetch_one` | medium | one by one | 10.3 ms | reference | 10.3 ms | 135.7 KiB | 388.0 KiB | simulated_s 1180.74, loaded 600, most_waiting 1 |
| `concurrency.prefetch_one` | medium | all ahead | 13.1 ms | 1.27 (see facts) | 13.2 ms | 153.4 KiB | 508.0 KiB | simulated_s 1480.62, loaded 900, most_waiting 900 |
| `concurrency.prefetch_one` | medium | one ahead | 20 ms | 1.95 (see facts) | 20 ms | 137.5 KiB | 420.0 KiB | simulated_s 688.702, loaded 601, most_waiting 2 |
| `concurrency.prefetch_one` | large | one by one | 51.3 ms | reference | 51.8 ms | 625.2 KiB | 908.0 KiB | simulated_s 5993.05, loaded 3000, most_waiting 1 |
| `concurrency.prefetch_one` | large | all ahead | 65.1 ms | 1.27 (see facts) | 65.4 ms | 709.0 KiB | 1.0 MiB | simulated_s 7483.43, loaded 4500, most_waiting 4500 |
| `concurrency.prefetch_one` | large | one ahead | 99 ms | 1.93 (see facts) | 99.1 ms | 628.2 KiB | 912.0 KiB | simulated_s 3499.02, loaded 3000, most_waiting 2 |
| `concurrency.pressure_signal` | small | use above 85 % | 376 us | reference | 375 us | 2.3 KiB | 0 B | false_alarms 60, missed 60, reactions 240 |
| `concurrency.pressure_signal` | small | time spent waiting | 3.98 ms | 10.58 (see facts) | 3.98 ms | 11.8 KiB | 0 B | false_alarms 0, missed 0, reactions 55 |
| `concurrency.pressure_signal` | medium | use above 85 % | 2.42 ms | reference | 2.41 ms | 7.3 KiB | 112.0 KiB | false_alarms 375, missed 375, reactions 1500 |
| `concurrency.pressure_signal` | medium | time spent waiting | 24.9 ms | 10.30 (see facts) | 24.9 ms | 16.8 KiB | 32.0 KiB | false_alarms 0, missed 0, reactions 349 |
| `concurrency.pressure_signal` | large | use above 85 % | 14.3 ms | reference | 14.3 ms | 37.6 KiB | 32.0 KiB | false_alarms 2250, missed 2250, reactions 9000 |
| `concurrency.pressure_signal` | large | time spent waiting | 150 ms | 10.55 (see facts) | 151 ms | 47.2 KiB | 224.0 KiB | false_alarms 0, missed 0, reactions 2099 |
| `concurrency.promote_awaited` | small | second request ignored | 2.68 ms | reference | 2.68 ms | 801.7 KiB | 216.0 KiB | worst_wait 3788, average_wait 728.9, runs 5000 |
| `concurrency.promote_awaited` | small | second request promotes | 3.16 ms | 1.18 (see facts) | 3.16 ms | 800.4 KiB | 56.0 KiB | worst_wait 1, average_wait 0.6, runs 5000 |
| `concurrency.promote_awaited` | medium | second request ignored | 32 ms | reference | 32.3 ms | 10.5 MiB | 12.7 MiB | worst_wait 49230, average_wait 8930.4, runs 50000 |
| `concurrency.promote_awaited` | medium | second request promotes | 36.9 ms | 1.16 (see facts) | 37.6 ms | 10.5 MiB | 12.4 MiB | worst_wait 2, average_wait 0.5, runs 50000 |
| `concurrency.promote_awaited` | large | second request ignored | 92 ms | reference | 92.5 ms | 25.7 MiB | 31.0 MiB | worst_wait 147810, average_wait 24778.8, runs 150000 |
| `concurrency.promote_awaited` | large | second request promotes | 107 ms | 1.16 (see facts) | 107 ms | 25.6 MiB | 31.0 MiB | worst_wait 2, average_wait 0.5, runs 150000 |
| `concurrency.race_cheap_path` | small | shortcut, then full | 719 us | reference | 721 us | 10.9 KiB | 276.0 KiB | simulated_s 38.5304, full_started 21 |
| `concurrency.race_cheap_path` | small | full only | 537 us | 0.75 (see facts) | 540 us | 10.7 KiB | 332.0 KiB | simulated_s 51.1559, full_started 50 |
| `concurrency.race_cheap_path` | small | race | 2.59 ms | 3.61 (see facts) | 2.63 ms | 15.9 KiB | 248.0 KiB | simulated_s 31.889, full_started 50 |
| `concurrency.race_cheap_path` | medium | shortcut, then full | 3.79 ms | reference | 3.8 ms | 12.9 KiB | 240.0 KiB | simulated_s 229.191, full_started 130 |
| `concurrency.race_cheap_path` | medium | full only | 2.67 ms | 0.70 (see facts) | 2.69 ms | 12.7 KiB | 232.0 KiB | simulated_s 299.312, full_started 300 |
| `concurrency.race_cheap_path` | medium | race | 14.6 ms | 3.85 (see facts) | 14.6 ms | 18.0 KiB | 344.0 KiB | simulated_s 184.014, full_started 300 |
| `concurrency.race_cheap_path` | large | shortcut, then full | 18.1 ms | reference | 18.1 ms | 22.9 KiB | 284.0 KiB | simulated_s 1088.13, full_started 601 |
| `concurrency.race_cheap_path` | large | full only | 12.8 ms | 0.71 (see facts) | 12.9 ms | 22.7 KiB | 384.0 KiB | simulated_s 1509.3, full_started 1500 |
| `concurrency.race_cheap_path` | large | race | 72.1 ms | 3.98 (see facts) | 72.8 ms | 27.9 KiB | 452.0 KiB | simulated_s 892.386, full_started 1500 |
| `concurrency.rate_window` | small | retry when refused | 2.19 ms | reference | 2.2 ms | 413.0 KiB | 616.0 KiB | sent 290, refused 140, simulated_min 3.01667 |
| `concurrency.rate_window` | small | wait in line | 2.18 ms | 1.00 (see facts) | 2.2 ms | 402.7 KiB | 612.0 KiB | sent 150, refused 0, simulated_min 3.01667 |
| `concurrency.rate_window` | medium | retry when refused | 22.4 ms | reference | 22.4 ms | 1.7 MiB | 2.0 MiB | sent 3640, refused 3040, simulated_min 13.0167 |
| `concurrency.rate_window` | medium | wait in line | 9.35 ms | 0.42 (see facts) | 9.35 ms | 1.6 MiB | 1.9 MiB | sent 600, refused 0, simulated_min 13.0167 |
| `concurrency.rate_window` | large | retry when refused | 136 ms | reference | 139 ms | 4.4 MiB | 5.1 MiB | sent 21590, refused 20090, simulated_min 33.0167 |
| `concurrency.rate_window` | large | wait in line | 24.6 ms | 0.18 (see facts) | 24.9 ms | 4.2 MiB | 4.5 MiB | sent 1500, refused 0, simulated_min 33.0167 |
| `concurrency.refusal_cause` | small | every refusal lowers the limit | 3.97 ms | reference | 3.99 ms | 276.9 KiB | 492.0 KiB | rate_done_after_s 26, rate_refusals 1, rate_mean_slots 25.6, parallel_done_after_s 28, parallel_refusals 2, parallel_mean_slots 20.9 |
| `concurrency.refusal_cause` | small | only refusals above the proven number | 4.57 ms | 1.15 (see facts) | 4.58 ms | 285.6 KiB | 532.0 KiB | rate_done_after_s 18, rate_refusals 1, rate_mean_slots 32.7, parallel_done_after_s 28, parallel_refusals 2, parallel_mean_slots 20.9 |
| `concurrency.refusal_cause` | medium | every refusal lowers the limit | 19.2 ms | reference | 19.3 ms | 1.2 MiB | 1.7 MiB | rate_done_after_s 128, rate_refusals 3, rate_mean_slots 20.5, parallel_done_after_s 144, parallel_refusals 4, parallel_mean_slots 17.7 |
| `concurrency.refusal_cause` | medium | only refusals above the proven number | 23.5 ms | 1.22 (see facts) | 23.6 ms | 1.2 MiB | 1.6 MiB | rate_done_after_s 98, rate_refusals 9, rate_mean_slots 39.1, parallel_done_after_s 144, parallel_refusals 4, parallel_mean_slots 17.7 |
| `concurrency.refusal_cause` | large | every refusal lowers the limit | 63.6 ms | reference | 63.7 ms | 4.1 MiB | 5.4 MiB | rate_done_after_s 428, rate_refusals 9, rate_mean_slots 19.7, parallel_done_after_s 484, parallel_refusals 12, parallel_mean_slots 17.4 |
| `concurrency.refusal_cause` | large | only refusals above the proven number | 78.3 ms | 1.23 (see facts) | 79 ms | 4.1 MiB | 4.7 MiB | rate_done_after_s 334, rate_refusals 33, rate_mean_slots 45.5, parallel_done_after_s 484, parallel_refusals 12, parallel_mean_slots 17.4 |
| `concurrency.reserve_final_step` | small | spend all | 3.17 ms | reference | 3.19 ms | 166.9 KiB | 456.0 KiB | lost_runs 18, partial_runs 0, notes_delivered 97 |
| `concurrency.reserve_final_step` | small | keep a reserve | 3.33 ms | 1.05 (see facts) | 3.33 ms | 171.3 KiB | 500.0 KiB | lost_runs 0, partial_runs 19, notes_delivered 190 |
| `concurrency.reserve_final_step` | medium | spend all | 35 ms | reference | 35.1 ms | 1.6 MiB | 2.0 MiB | lost_runs 215, partial_runs 0, notes_delivered 1014 |
| `concurrency.reserve_final_step` | medium | keep a reserve | 37 ms | 1.06 (see facts) | 36.9 ms | 1.6 MiB | 2.0 MiB | lost_runs 0, partial_runs 231, notes_delivered 2200 |
| `concurrency.reserve_final_step` | large | spend all | 231 ms | reference | 235 ms | 9.3 MiB | 10.5 MiB | lost_runs 1322, partial_runs 0, notes_delivered 5923 |
| `concurrency.reserve_final_step` | large | keep a reserve | 260 ms | 1.12 (see facts) | 265 ms | 9.6 MiB | 10.7 MiB | lost_runs 0, partial_runs 1378, notes_delivered 13348 |
| `concurrency.reserved_slots` | small | one semaphore | 4.77 ms | reference | 4.78 ms | 474.1 KiB | 772.0 KiB | urgent_median 228, urgent_worst 254, background_in_rush 20 |
| `concurrency.reserved_slots` | small | strict priority | 4.72 ms | 0.99 (see facts) | 4.82 ms | 226.3 KiB | 520.0 KiB | urgent_median 64, urgent_worst 90, background_in_rush 4 |
| `concurrency.reserved_slots` | small | a reserve for each | 5 ms | 1.05 (see facts) | 5.07 ms | 264.2 KiB | 488.0 KiB | urgent_median 92, urgent_worst 158, background_in_rush 10 |
| `concurrency.reserved_slots` | medium | one semaphore | 24.3 ms | reference | 24.5 ms | 2.3 MiB | 2.6 MiB | urgent_median 1148, urgent_worst 1274, background_in_rush 100 |
| `concurrency.reserved_slots` | medium | strict priority | 24.2 ms | 1.00 (see facts) | 24.4 ms | 804.0 KiB | 992.0 KiB | urgent_median 164, urgent_worst 290, background_in_rush 4 |
| `concurrency.reserved_slots` | medium | a reserve for each | 25.6 ms | 1.06 (see facts) | 25.7 ms | 1.1 MiB | 1.3 MiB | urgent_median 359, urgent_worst 692, background_in_rush 43 |
| `concurrency.reserved_slots` | large | one semaphore | 72.8 ms | reference | 73 ms | 6.9 MiB | 7.2 MiB | urgent_median 3448, urgent_worst 3824, background_in_rush 300 |
| `concurrency.reserved_slots` | large | strict priority | 74.5 ms | 1.02 (see facts) | 74.5 ms | 2.2 MiB | 2.5 MiB | urgent_median 414, urgent_worst 790, background_in_rush 4 |
| `concurrency.reserved_slots` | large | a reserve for each | 77.7 ms | 1.07 (see facts) | 77.9 ms | 3.4 MiB | 3.9 MiB | urgent_median 1026, urgent_worst 2026, background_in_rush 124 |
| `concurrency.respond_then_refine` | small | wait for all extras | 2.61 ms | reference | 2.63 ms | 300.0 KiB | 556.0 KiB | first_answer_ms 1276, slowest_first_answer_ms 4715, last_answer_ms 1276, results_offered 40 |
| `concurrency.respond_then_refine` | small | answer after 150 ms, refine once | 4.1 ms | 1.57 (see facts) | 4.12 ms | 438.6 KiB | 872.0 KiB | first_answer_ms 150, slowest_first_answer_ms 150, last_answer_ms 1276, results_offered 79 |
| `concurrency.respond_then_refine` | medium | wait for all extras | 27.6 ms | reference | 27.6 ms | 2.9 MiB | 3.4 MiB | first_answer_ms 1086, slowest_first_answer_ms 4798, last_answer_ms 1086, results_offered 400 |
| `concurrency.respond_then_refine` | medium | answer after 150 ms, refine once | 42 ms | 1.52 (see facts) | 42 ms | 4.3 MiB | 5.1 MiB | first_answer_ms 147, slowest_first_answer_ms 150, last_answer_ms 1086, results_offered 765 |
| `concurrency.respond_then_refine` | large | wait for all extras | 266 ms | reference | 270 ms | 21.5 MiB | 23.7 MiB | first_answer_ms 1245, slowest_first_answer_ms 4797, last_answer_ms 1245, results_offered 3000 |
| `concurrency.respond_then_refine` | large | answer after 150 ms, refine once | 440 ms | 1.66 (see facts) | 443 ms | 31.8 MiB | 35.3 MiB | first_answer_ms 148, slowest_first_answer_ms 150, last_answer_ms 1245, results_offered 5816 |
| `concurrency.self_disabling_extra` | small | always on | 4.9 ms | reference | 4.91 ms | 17.1 KiB | 312.0 KiB | previews 150, main_ms_fast_hours 200, main_ms_slow_hours 3300 |
| `concurrency.self_disabling_extra` | small | off when slow | 3.71 ms | 0.76 (see facts) | 3.73 ms | 15.6 KiB | 252.0 KiB | previews 47, main_ms_fast_hours 200, main_ms_slow_hours 2445 |
| `concurrency.self_disabling_extra` | medium | always on | 21.1 ms | reference | 21.2 ms | 27.7 KiB | 308.0 KiB | previews 650, main_ms_fast_hours 200, main_ms_slow_hours 3150 |
| `concurrency.self_disabling_extra` | medium | off when slow | 19.6 ms | 0.93 (see facts) | 19.7 ms | 26.2 KiB | 320.0 KiB | previews 417, main_ms_fast_hours 200, main_ms_slow_hours 2418.75 |
| `concurrency.self_disabling_extra` | large | always on | 65.4 ms | reference | 65.6 ms | 55.5 KiB | 252.0 KiB | previews 2050, main_ms_fast_hours 200, main_ms_slow_hours 2768.75 |
| `concurrency.self_disabling_extra` | large | off when slow | 64.2 ms | 0.98 (see facts) | 64.4 ms | 54.6 KiB | 248.0 KiB | previews 1492, main_ms_fast_hours 200, main_ms_slow_hours 2405 |
| `concurrency.shape_quota` | small | one total budget | 251 us | reference | 252 us | 28.0 KiB | 0 B | articles 6, filter_pages 115 |
| `concurrency.shape_quota` | small | a share per shape | 1.66 ms | 6.63 (see facts) | 1.66 ms | 55.3 KiB | 0 B | articles 60, filter_pages 61 |
| `concurrency.shape_quota` | medium | one total budget | 1.72 ms | reference | 1.72 ms | 263.8 KiB | 0 B | articles 9, filter_pages 792 |
| `concurrency.shape_quota` | medium | a share per shape | 11.2 ms | 6.55 (see facts) | 11.3 ms | 155.3 KiB | 8.0 KiB | articles 400, filter_pages 401 |
| `concurrency.shape_quota` | large | one total budget | 8.71 ms | reference | 8.75 ms | 1.1 MiB | 20.0 KiB | articles 11, filter_pages 3990 |
| `concurrency.shape_quota` | large | a share per shape | 55.5 ms | 6.37 (see facts) | 56 ms | 1.1 MiB | 112.0 KiB | articles 2000, filter_pages 2001 |
| `concurrency.shared_context_batch` | small | one by one | 3.85 ms | reference | 3.85 ms | 181.8 KiB | 580.0 KiB | calls 40, bytes_sent 667852, questions_sent 40, simulated_s 2.66983 |
| `concurrency.shared_context_batch` | small | groups of 5 | 1.81 ms | 0.47 (see facts) | 1.82 ms | 147.5 KiB | 248.0 KiB | calls 10, bytes_sent 168156, questions_sent 42, simulated_s 1.20376 |
| `concurrency.shared_context_batch` | small | groups of 20 | 1.04 ms | 0.27 (see facts) | 1.04 ms | 102.6 KiB | 508.0 KiB | calls 2, bytes_sent 34832, questions_sent 40, simulated_s 1.22431 |
| `concurrency.shared_context_batch` | medium | one by one | 27.2 ms | reference | 27.3 ms | 546.4 KiB | 868.0 KiB | calls 300, bytes_sent 5.00877e+06, questions_sent 300, simulated_s 20.0227 |
| `concurrency.shared_context_batch` | medium | groups of 5 | 12.8 ms | 0.47 (see facts) | 13 ms | 282.9 KiB | 584.0 KiB | calls 80, bytes_sent 1.34449e+06, questions_sent 320, simulated_s 8.36217 |
| `concurrency.shared_context_batch` | medium | groups of 20 | 7.08 ms | 0.26 (see facts) | 7.11 ms | 203.3 KiB | 384.0 KiB | calls 19, bytes_sent 327908, questions_sent 304, simulated_s 4.89651 |
| `concurrency.shared_context_batch` | large | one by one | 133 ms | reference | 134 ms | 2.2 MiB | 2.5 MiB | calls 1500, bytes_sent 2.50444e+07, questions_sent 1500, simulated_s 100.112 |
| `concurrency.shared_context_batch` | large | groups of 5 | 65.2 ms | 0.49 (see facts) | 65.3 ms | 967.1 KiB | 1.5 MiB | calls 436, bytes_sent 7.32426e+06, questions_sent 1636, simulated_s 44.2117 |
| `concurrency.shared_context_batch` | large | groups of 20 | 36.1 ms | 0.27 (see facts) | 36.3 ms | 521.1 KiB | 896.0 KiB | calls 114, bytes_sent 1.95726e+06, questions_sent 1539, simulated_s 25.6613 |
| `concurrency.shared_deadline` | small | a timeout for each step | 4.33 ms | reference | 4.36 ms | 126.3 KiB | 152.0 KiB | answered 142, wasted_s 297.2, late_steps 635 |
| `concurrency.shared_deadline` | small | one deadline for all | 7.01 ms | 1.62 (see facts) | 7.04 ms | 126.4 KiB | 260.0 KiB | answered 142, wasted_s 0, late_steps 0 |
| `concurrency.shared_deadline` | medium | a timeout for each step | 17.6 ms | reference | 17.6 ms | 234.2 KiB | 188.0 KiB | answered 580, wasted_s 1212.6, late_steps 2561 |
| `concurrency.shared_deadline` | medium | one deadline for all | 28.2 ms | 1.60 (see facts) | 28.3 ms | 228.0 KiB | 92.0 KiB | answered 580, wasted_s 0, late_steps 0 |
| `concurrency.shared_deadline` | large | a timeout for each step | 62.3 ms | reference | 62.5 ms | 599.2 KiB | 524.0 KiB | answered 2108, wasted_s 4519.2, late_steps 9521 |
| `concurrency.shared_deadline` | large | one deadline for all | 106 ms | 1.70 (see facts) | 106 ms | 582.6 KiB | 720.0 KiB | answered 2108, wasted_s 0, late_steps 0 |
| `concurrency.shared_poll` | small | a timer for each watcher | 8.34 ms | reference | 8.36 ms | 65.5 KiB | 384.0 KiB | polls 440, seen_late_s 2.1 |
| `concurrency.shared_poll` | small | one poll for all | 2.03 ms | 0.24 (see facts) | 2.03 ms | 68.2 KiB | 344.0 KiB | polls 29, seen_late_s 1.9 |
| `concurrency.shared_poll` | medium | a timer for each watcher | 87.6 ms | reference | 87.8 ms | 542.5 KiB | 868.0 KiB | polls 4414, seen_late_s 2.2 |
| `concurrency.shared_poll` | medium | one poll for all | 12.9 ms | 0.15 (see facts) | 12.9 ms | 544.6 KiB | 860.0 KiB | polls 29, seen_late_s 1.9 |
| `concurrency.shared_poll` | large | a timer for each watcher | 455 ms | reference | 457 ms | 2.6 MiB | 3.0 MiB | polls 21660, seen_late_s 2.2 |
| `concurrency.shared_poll` | large | one poll for all | 68.1 ms | 0.15 (see facts) | 68.7 ms | 2.6 MiB | 3.1 MiB | polls 29, seen_late_s 1.8 |
| `concurrency.shielded_acquire` | small | await acquire | 1.21 ms | reference | 1.21 ms | 288.4 KiB | 716.0 KiB | leaked 10 |
| `concurrency.shielded_acquire` | small | acquire safely | 3.33 ms | 2.76 (see facts) | 3.32 ms | 585.0 KiB | 928.0 KiB | leaked 0 |
| `concurrency.shielded_acquire` | medium | await acquire | 12.4 ms | reference | 12.5 ms | 2.7 MiB | 3.3 MiB | leaked 100 |
| `concurrency.shielded_acquire` | medium | acquire safely | 36.1 ms | 2.90 (see facts) | 36.1 ms | 5.5 MiB | 6.2 MiB | leaked 0 |
| `concurrency.shielded_acquire` | large | await acquire | 59.3 ms | reference | 59.4 ms | 10.6 MiB | 12.4 MiB | leaked 400 |
| `concurrency.shielded_acquire` | large | acquire safely | 180 ms | 3.04 (see facts) | 181 ms | 22.0 MiB | 23.8 MiB | leaked 0 |
| `concurrency.smallest_first` | small | first in, first out | 735 us | reference | 736 us | 80.1 KiB | 4.0 KiB | average_wait_s 7.4, worst_wait_s 48.7 |
| `concurrency.smallest_first` | small | strictly by size | 969 us | 1.32 (see facts) | 969 us | 81.8 KiB | 0 B | average_wait_s 5.7, worst_wait_s 101.1 |
| `concurrency.smallest_first` | small | by size, with patience | 2.59 ms | 3.53 (see facts) | 2.61 ms | 87.9 KiB | 4.0 KiB | average_wait_s 5.7, worst_wait_s 88.5 |
| `concurrency.smallest_first` | medium | first in, first out | 7.05 ms | reference | 7.04 ms | 797.9 KiB | 736.0 KiB | average_wait_s 54.3, worst_wait_s 330.6 |
| `concurrency.smallest_first` | medium | strictly by size | 10.8 ms | 1.53 (see facts) | 10.8 ms | 799.4 KiB | 832.0 KiB | average_wait_s 15.1, worst_wait_s 1277.4 |
| `concurrency.smallest_first` | medium | by size, with patience | 26.8 ms | 3.80 (see facts) | 26.9 ms | 841.1 KiB | 812.0 KiB | average_wait_s 19.9, worst_wait_s 459.6 |
| `concurrency.smallest_first` | large | first in, first out | 17.4 ms | reference | 17.5 ms | 2.0 MiB | 2.1 MiB | average_wait_s 59.9, worst_wait_s 365 |
| `concurrency.smallest_first` | large | strictly by size | 26.8 ms | 1.54 (see facts) | 26.8 ms | 2.0 MiB | 2.1 MiB | average_wait_s 14.4, worst_wait_s 1938.8 |
| `concurrency.smallest_first` | large | by size, with patience | 67.9 ms | 3.90 (see facts) | 68.6 ms | 2.0 MiB | 2.2 MiB | average_wait_s 21.3, worst_wait_s 421.1 |
| `concurrency.split_lanes_pool` | small | eight shared | 4.52 ms | reference | 4.51 ms | 241.7 KiB | 520.0 KiB | mean_wait_short_s 0.00299942, mean_wait_long_s 0, mean_wait_all_s 0.00237954, longest_wait_s 0.0999763 |
| `concurrency.split_lanes_pool` | small | six and two | 4.59 ms | 1.02 (see facts) | 4.59 ms | 242.0 KiB | 492.0 KiB | mean_wait_short_s 0.0191133, mean_wait_long_s 0.710958, mean_wait_all_s 0.162095, longest_wait_s 4.00867 |
| `concurrency.split_lanes_pool` | medium | eight shared | 46.4 ms | reference | 46.2 ms | 2.3 MiB | 2.7 MiB | mean_wait_short_s 0.0324984, mean_wait_long_s 0.0254847, mean_wait_all_s 0.0311564, longest_wait_s 1.69265 |
| `concurrency.split_lanes_pool` | medium | six and two | 46.4 ms | 1.00 (see facts) | 46.6 ms | 2.3 MiB | 2.8 MiB | mean_wait_short_s 0.0223572, mean_wait_long_s 1.15092, mean_wait_all_s 0.238289, longest_wait_s 7.67582 |
| `concurrency.split_lanes_pool` | large | eight shared | 91.6 ms | reference | 91.7 ms | 4.5 MiB | 5.3 MiB | mean_wait_short_s 0.0175815, mean_wait_long_s 0.0195305, mean_wait_all_s 0.0179869, longest_wait_s 0.959217 |
| `concurrency.split_lanes_pool` | large | six and two | 93.4 ms | 1.02 (see facts) | 93.7 ms | 4.5 MiB | 5.4 MiB | mean_wait_short_s 0.0168099, mean_wait_long_s 1.414, mean_wait_all_s 0.307424, longest_wait_s 9.77339 |
| `concurrency.stand_in_capture` | small | wait for loading | 1.19 ms | reference | 1.2 ms | 39.8 KiB | 144.0 KiB | first_result_s 8.1, mean_wait_s 4.3, light_results 0 |
| `concurrency.stand_in_capture` | small | light stand-in | 1.11 ms | 0.93 (see facts) | 1.11 ms | 20.2 KiB | 168.0 KiB | first_result_s 0.4, mean_wait_s 0.34, light_results 16 |
| `concurrency.stand_in_capture` | medium | wait for loading | 9.13 ms | reference | 9.01 ms | 213.3 KiB | 336.0 KiB | first_result_s 30.1, mean_wait_s 5.8, light_results 0 |
| `concurrency.stand_in_capture` | medium | light stand-in | 8.35 ms | 0.91 (see facts) | 8.45 ms | 84.0 KiB | 296.0 KiB | first_result_s 0.4, mean_wait_s 0.19, light_results 60 |
| `concurrency.stand_in_capture` | large | wait for loading | 82 ms | reference | 81.4 ms | 2.0 MiB | 916.0 KiB | first_result_s 60.1, mean_wait_s 2.365, light_results 0 |
| `concurrency.stand_in_capture` | large | light stand-in | 81.4 ms | 0.99 (see facts) | 81.3 ms | 744.8 KiB | 316.0 KiB | first_result_s 0.4, mean_wait_s 0.118, light_results 120 |
| `concurrency.stand_in_capture` | loads at once | wait for loading | 1.14 ms | reference | 1.18 ms | 34.2 KiB | 204.0 KiB | first_result_s 0.15, mean_wait_s 0.1025, light_results 0 |
| `concurrency.stand_in_capture` | loads at once | light stand-in | 1.16 ms | 1.02 (see facts) | 1.2 ms | 20.7 KiB | 364.0 KiB | first_result_s 0.4, mean_wait_s 0.115, light_results 1 |
| `concurrency.suspend_then_judge` | small | cancel when judged | 8.21 ms | reference | 8.42 ms | 16.9 KiB | 252.0 KiB | unwanted_items 65, wanted_items_lost 0, virtual_s 43.1 |
| `concurrency.suspend_then_judge` | small | cancel on the signal | 4.05 ms | 0.49 (see facts) | 4.11 ms | 17.0 KiB | 296.0 KiB | unwanted_items 0, wanted_items_lost 159, virtual_s 21.5 |
| `concurrency.suspend_then_judge` | small | suspend, then judge | 17.4 ms | 2.11 (see facts) | 18 ms | 22.3 KiB | 384.0 KiB | unwanted_items 0, wanted_items_lost 0, virtual_s 47.4 |
| `concurrency.suspend_then_judge` | medium | cancel when judged | 71.6 ms | reference | 71.2 ms | 21.6 KiB | 368.0 KiB | unwanted_items 618, wanted_items_lost 0, virtual_s 485.2 |
| `concurrency.suspend_then_judge` | medium | cancel on the signal | 36.6 ms | 0.51 (see facts) | 36.7 ms | 21.5 KiB | 340.0 KiB | unwanted_items 0, wanted_items_lost 1815, virtual_s 251.5 |
| `concurrency.suspend_then_judge` | medium | suspend, then judge | 176 ms | 2.46 (see facts) | 175 ms | 27.4 KiB | 352.0 KiB | unwanted_items 0, wanted_items_lost 0, virtual_s 533 |
| `concurrency.suspend_then_judge` | large | cancel when judged | 357 ms | reference | 365 ms | 28.7 KiB | 176.0 KiB | unwanted_items 2879, wanted_items_lost 0, virtual_s 2430.7 |
| `concurrency.suspend_then_judge` | large | cancel on the signal | 181 ms | 0.51 (see facts) | 179 ms | 28.5 KiB | 392.0 KiB | unwanted_items 0, wanted_items_lost 9433, virtual_s 1251.4 |
| `concurrency.suspend_then_judge` | large | suspend, then judge | 863 ms | 2.42 (see facts) | 871 ms | 34.2 KiB | 388.0 KiB | unwanted_items 0, wanted_items_lost 0, virtual_s 2694.7 |
| `concurrency.suspend_then_judge` | hardly ever meant | cancel when judged | 79.9 ms | reference | 79.8 ms | 20.2 KiB | 384.0 KiB | unwanted_items 12, wanted_items_lost 0, virtual_s 597.8 |
| `concurrency.suspend_then_judge` | hardly ever meant | cancel on the signal | 35.7 ms | 0.45 (see facts) | 35.9 ms | 21.5 KiB | 336.0 KiB | unwanted_items 0, wanted_items_lost 3649, virtual_s 251.5 |
| `concurrency.suspend_then_judge` | hardly ever meant | suspend, then judge | 234 ms | 2.93 (see facts) | 238 ms | 26.8 KiB | 224.0 KiB | unwanted_items 0, wanted_items_lost 0, virtual_s 716.4 |
| `concurrency.thread_offload_python` | small | loop | 6.33 ms | reference | 6.34 ms | 16.1 KiB | 8.0 KiB | cores_used 0.999806 |
| `concurrency.thread_offload_python` | small | 2 threads | 7.39 ms | 1.17 | 7.27 ms | 142.2 KiB | 428.0 KiB | cores_used 0.98265 |
| `concurrency.thread_offload_python` | small | 4 threads | 7.9 ms | 1.25 | 7.76 ms | 163.7 KiB | 268.0 KiB | cores_used 0.991233 |
| `concurrency.thread_offload_python` | medium | loop | 31.1 ms | reference | 31 ms | 66.0 KiB | 8.0 KiB | cores_used 0.999877 |
| `concurrency.thread_offload_python` | medium | 2 threads | 33 ms | 1.06 | 32.9 ms | 526.2 KiB | 616.0 KiB | cores_used 1.00546 |
| `concurrency.thread_offload_python` | medium | 4 threads | 33.7 ms | 1.08 | 33.7 ms | 543.9 KiB | 576.0 KiB | cores_used 1.00793 |
| `concurrency.thread_offload_python` | large | loop | 112 ms | reference | 112 ms | 215.3 KiB | 32.0 KiB | cores_used 0.999951 |
| `concurrency.thread_offload_python` | large | 2 threads | 115 ms | 1.03 | 115 ms | 1.6 MiB | 1.1 MiB | cores_used 1.00999 |
| `concurrency.thread_offload_python` | large | 4 threads | 116 ms | 1.04 | 117 ms | 1.6 MiB | 1.2 MiB | cores_used 1.00609 |
| `concurrency.two_lanes` | small | one lane of 4 | 2.84 ms | reference | 2.86 ms | 131.0 KiB | 400.0 KiB | light_median 236, light_worst 317, all_done 436, escalated 0 |
| `concurrency.two_lanes` | small | lanes of 2 + 2 | 3.25 ms | 1.14 (see facts) | 3.29 ms | 131.9 KiB | 472.0 KiB | light_median 85, light_worst 167, all_done 606, escalated 1 |
| `concurrency.two_lanes` | medium | one lane of 4 | 12.4 ms | reference | 12.5 ms | 574.9 KiB | 880.0 KiB | light_median 1016, light_worst 1699, all_done 1730, escalated 0 |
| `concurrency.two_lanes` | medium | lanes of 2 + 2 | 13.8 ms | 1.11 (see facts) | 13.8 ms | 575.6 KiB | 884.0 KiB | light_median 512, light_worst 1047, all_done 2410, escalated 8 |
| `concurrency.two_lanes` | large | one lane of 4 | 52.9 ms | reference | 53.2 ms | 2.7 MiB | 3.2 MiB | light_median 3560, light_worst 6800, all_done 7168, escalated 0 |
| `concurrency.two_lanes` | large | lanes of 2 + 2 | 57.6 ms | 1.09 (see facts) | 57.9 ms | 2.7 MiB | 3.3 MiB | light_median 2390, light_worst 4828, all_done 9521, escalated 27 |
| `concurrency.visible_cpu_override` | small | pool sized by the host | 23.8 ms | reference | 15.1 ms | 195.2 KiB | 480.0 KiB | threads 32, peak_waiting 8, longest_wait_ms 6.1 |
| `concurrency.visible_cpu_override` | small | pool sized by the container | 41.2 ms | 1.73 (see facts) | 10.1 ms | 99.0 KiB | 332.0 KiB | threads 6, peak_waiting 34, longest_wait_ms 31.7 |
| `concurrency.visible_cpu_override` | medium | pool sized by the host | 34.9 ms | reference | 22.5 ms | 296.1 KiB | 496.0 KiB | threads 32, peak_waiting 68, longest_wait_ms 16.2 |
| `concurrency.visible_cpu_override` | medium | pool sized by the container | 94.8 ms | 2.72 (see facts) | 19.4 ms | 206.5 KiB | 260.0 KiB | threads 6, peak_waiting 94, longest_wait_ms 85.3 |
| `concurrency.visible_cpu_override` | large | pool sized by the host | 71 ms | reference | 48 ms | 655.1 KiB | 640.0 KiB | threads 32, peak_waiting 268, longest_wait_ms 47.6 |
| `concurrency.visible_cpu_override` | large | pool sized by the container | 273 ms | 3.84 (see facts) | 53.3 ms | 565.7 KiB | 484.0 KiB | threads 6, peak_waiting 294, longest_wait_ms 258.1 |
| `concurrency.waiting_room` | small | let everybody in | 13.8 ms | reference | 14 ms | 160.3 KiB | 476.0 KiB | finished 28, refused_early 0, failed_midway 52, wasted_work_s 42.3809 |
| `concurrency.waiting_room` | small | waiting room | 3.87 ms | 0.28 (see facts) | 3.93 ms | 146.1 KiB | 516.0 KiB | finished 72, refused_early 8, failed_midway 0, wasted_work_s 0 |
| `concurrency.waiting_room` | medium | let everybody in | 36.2 ms | reference | 36.4 ms | 336.2 KiB | 640.0 KiB | finished 27, refused_early 0, failed_midway 173, wasted_work_s 102.578 |
| `concurrency.waiting_room` | medium | waiting room | 7.99 ms | 0.22 (see facts) | 8.04 ms | 318.5 KiB | 584.0 KiB | finished 132, refused_early 68, failed_midway 0, wasted_work_s 0 |
| `concurrency.waiting_room` | large | let everybody in | 92.7 ms | reference | 93.9 ms | 785.6 KiB | 1.0 MiB | finished 26, refused_early 0, failed_midway 474, wasted_work_s 249.877 |
| `concurrency.waiting_room` | large | waiting room | 18.7 ms | 0.20 (see facts) | 18.8 ms | 766.0 KiB | 1.3 MiB | finished 284, refused_early 216, failed_midway 0, wasted_work_s 0 |
| `concurrency.warm_child` | small | a process per job | 69.7 ms | reference | 993 us | 73.5 KiB | 0 B | - |
| `concurrency.warm_child` | small | a warm child | 41.5 ms | 0.60 | 951 us | 65.7 KiB | 208.0 KiB | - |
| `concurrency.warm_child` | medium | a process per job | 174 ms | reference | 2.61 ms | 83.7 KiB | 0 B | - |
| `concurrency.warm_child` | medium | a warm child | 42.2 ms | 0.24 | 1.2 ms | 65.7 KiB | 216.0 KiB | - |
| `concurrency.warm_child` | large | a process per job | 283 ms | reference | 4.28 ms | 94.0 KiB | 0 B | - |
| `concurrency.warm_child` | large | a warm child | 43.7 ms | 0.15 | 1.44 ms | 65.7 KiB | 200.0 KiB | - |
| `concurrency.yield_to_foreground` | small | always 1 | 11.3 ms | reference | 11.4 ms | 86.8 KiB | 348.0 KiB | bulk_done_after_s 30, live_call_ms 200 |
| `concurrency.yield_to_foreground` | small | always 8 | 3.59 ms | 0.32 (see facts) | 3.62 ms | 99.2 KiB | 436.0 KiB | bulk_done_after_s 4, live_call_ms 780 |
| `concurrency.yield_to_foreground` | small | follows the live calls | 12.7 ms | 1.12 (see facts) | 12.8 ms | 101.9 KiB | 532.0 KiB | bulk_done_after_s 20.5, live_call_ms 235.467 |
| `concurrency.yield_to_foreground` | medium | always 1 | 36.4 ms | reference | 35.8 ms | 338.7 KiB | 696.0 KiB | bulk_done_after_s 150, live_call_ms 200 |
| `concurrency.yield_to_foreground` | medium | always 8 | 13.9 ms | 0.38 (see facts) | 13.9 ms | 352.0 KiB | 768.0 KiB | bulk_done_after_s 19, live_call_ms 900 |
| `concurrency.yield_to_foreground` | medium | follows the live calls | 15.8 ms | 0.43 (see facts) | 15.8 ms | 356.6 KiB | 752.0 KiB | bulk_done_after_s 35.5, live_call_ms 231.41 |
| `concurrency.yield_to_foreground` | large | always 1 | 124 ms | reference | 124 ms | 1.3 MiB | 1.6 MiB | bulk_done_after_s 600, live_call_ms 200 |
| `concurrency.yield_to_foreground` | large | always 8 | 31.1 ms | 0.25 (see facts) | 31 ms | 1.3 MiB | 1.7 MiB | bulk_done_after_s 75, live_call_ms 890.103 |
| `concurrency.yield_to_foreground` | large | follows the live calls | 37.1 ms | 0.30 (see facts) | 37 ms | 1.3 MiB | 1.6 MiB | bulk_done_after_s 108.5, live_call_ms 219.244 |
| `database.batch_insert` | small | commit per row | 6.54 ms | reference | 3.05 ms | 75.9 KiB | 76.0 KiB | commits 200 |
| `database.batch_insert` | small | one transaction | 904 us | 0.14 | 739 us | 76.4 KiB | 124.0 KiB | commits 1 |
| `database.batch_insert` | medium | commit per row | 52.6 ms | reference | 23.8 ms | 597.9 KiB | 752.0 KiB | commits 1500 |
| `database.batch_insert` | medium | one transaction | 5.97 ms | 0.11 | 5.13 ms | 590.2 KiB | 712.0 KiB | commits 1 |
| `database.batch_insert` | large | commit per row | 672 ms | reference | 126 ms | 2.3 MiB | 3.0 MiB | commits 6000 |
| `database.batch_insert` | large | one transaction | 42.4 ms | 0.06 | 23.1 ms | 2.3 MiB | 3.0 MiB | commits 1 |
| `database.batched_cursor` | small | fetchall | 4.68 ms | reference | 4.69 ms | 1.3 MiB | 604.0 KiB | rows_held 2000 |
| `database.batched_cursor` | small | batches of 500 | 4.71 ms | 1.01 (see facts) | 4.71 ms | 692.4 KiB | 0 B | rows_held 500 |
| `database.batched_cursor` | medium | fetchall | 48.4 ms | reference | 48.3 ms | 13.5 MiB | 13.3 MiB | rows_held 20000 |
| `database.batched_cursor` | medium | batches of 500 | 47 ms | 0.97 (see facts) | 47.2 ms | 692.4 KiB | 160.0 KiB | rows_held 500 |
| `database.batched_cursor` | large | fetchall | 262 ms | reference | 262 ms | 67.3 MiB | 75.2 MiB | rows_held 100000 |
| `database.batched_cursor` | large | batches of 500 | 237 ms | 0.91 (see facts) | 238 ms | 692.4 KiB | 0 B | rows_held 500 |
| `database.binary_results` | small | text | 133 ms | reference | 49.4 ms | 1.1 MiB | 1.5 MiB | bytes_received 2.00044e+06 |
| `database.binary_results` | small | binary | 83.4 ms | 0.63 | 21.6 ms | 1.1 MiB | 364.0 KiB | bytes_received 1.00046e+06 |
| `database.binary_results` | medium | text | 902 ms | reference | 472 ms | 9.7 MiB | 27.5 MiB | bytes_received 2.00008e+07 |
| `database.binary_results` | medium | binary | 446 ms | 0.49 | 207 ms | 9.7 MiB | 18.0 MiB | bytes_received 1.00008e+07 |
| `database.binary_results` | large | text | 4.18 s | reference | 2.6 s | 38.3 MiB | 116.7 MiB | bytes_received 8.00008e+07 |
| `database.binary_results` | large | binary | 1.99 s | 0.48 | 1.23 s | 38.3 MiB | 77.6 MiB | bytes_received 4.00008e+07 |
| `database.binary_results` | tiny values | text | 46.9 ms | reference | 3.04 ms | 377.5 KiB | 328.0 KiB | bytes_received 56967 |
| `database.binary_results` | tiny values | binary | 45.9 ms | 0.98 | 2.18 ms | 383.6 KiB | 224.0 KiB | bytes_received 46084 |
| `database.bounded_lock_wait` | small | wait for the lock | 67.5 ms | reference | 3.1 ms | 19.9 KiB | 0 B | longest_read_ms 55.9198, reads 2 |
| `database.bounded_lock_wait` | small | short waits | 61.2 ms | 0.91 (see facts) | 11.7 ms | 22.1 KiB | 0 B | longest_read_ms 5.30609, reads 44 |
| `database.bounded_lock_wait` | medium | wait for the lock | 219 ms | reference | 3.46 ms | 20.0 KiB | 96.0 KiB | longest_read_ms 206.411, reads 2 |
| `database.bounded_lock_wait` | medium | short waits | 224 ms | 1.02 (see facts) | 36.1 ms | 22.0 KiB | 0 B | longest_read_ms 6.3111, reads 182 |
| `database.bounded_lock_wait` | large | wait for the lock | 616 ms | reference | 3.91 ms | 20.1 KiB | 176.0 KiB | longest_read_ms 605.83, reads 2 |
| `database.bounded_lock_wait` | large | short waits | 618 ms | 1.00 (see facts) | 98.4 ms | 22.2 KiB | 0 B | longest_read_ms 6.24038, reads 586 |
| `database.bulk_copy` | small | executemany | 8.86 ms | reference | 2.97 ms | 34.2 KiB | 52.0 KiB | - |
| `database.bulk_copy` | small | copy, text | 8.39 ms | 0.95 | 1.23 ms | 26.3 KiB | 184.0 KiB | - |
| `database.bulk_copy` | small | copy, binary | 9.58 ms | 1.08 | 1.3 ms | 26.1 KiB | 0 B | - |
| `database.bulk_copy` | medium | executemany | 33.6 ms | reference | 27.8 ms | 110.5 KiB | 0 B | - |
| `database.bulk_copy` | medium | copy, text | 14.4 ms | 0.43 | 3.63 ms | 44.4 KiB | 0 B | - |
| `database.bulk_copy` | medium | copy, binary | 14.3 ms | 0.43 | 1.68 ms | 45.6 KiB | 64.0 KiB | - |
| `database.bulk_copy` | large | executemany | 86.5 ms | reference | 74 ms | 114.6 KiB | 92.0 KiB | - |
| `database.bulk_copy` | large | copy, text | 26.1 ms | 0.30 | 10 ms | 45.0 KiB | 164.0 KiB | - |
| `database.bulk_copy` | large | copy, binary | 25.3 ms | 0.29 | 4.27 ms | 45.7 KiB | 128.0 KiB | - |
| `database.bulk_update` | small | one by one | 804 us | reference | 807 us | 18.6 KiB | 88.0 KiB | statements 500 |
| `database.bulk_update` | small | joined list | 1.03 ms | 1.28 (see facts) | 1.03 ms | 127.1 KiB | 380.0 KiB | statements 5 |
| `database.bulk_update` | medium | one by one | 8.21 ms | reference | 8.22 ms | 18.8 KiB | 392.0 KiB | statements 5000 |
| `database.bulk_update` | medium | joined list | 10.8 ms | 1.31 (see facts) | 10.8 ms | 1.3 MiB | 1.9 MiB | statements 39 |
| `database.bulk_update` | large | one by one | 55.2 ms | reference | 55.5 ms | 19.9 KiB | 2.4 MiB | statements 30000 |
| `database.bulk_update` | large | joined list | 78.2 ms | 1.42 (see facts) | 78.8 ms | 5.2 MiB | 7.4 MiB | statements 250 |
| `database.capture_statements` | small | pasted copies | 9.73 us | reference | 9.76 us | 4.0 KiB | 0 B | explained_as_sent 0 |
| `database.capture_statements` | small | captured | 251 us | 25.75 (see facts) | 250 us | 33.8 KiB | 16.0 KiB | explained_as_sent 3 |
| `database.capture_statements` | medium | pasted copies | 10.5 us | reference | 10.5 us | 4.0 KiB | 200.0 KiB | explained_as_sent 0 |
| `database.capture_statements` | medium | captured | 1.76 ms | 168.11 (see facts) | 1.77 ms | 320.4 KiB | 244.0 KiB | explained_as_sent 3 |
| `database.capture_statements` | large | pasted copies | 20.8 us | reference | 20.8 us | 4.0 KiB | 0 B | explained_as_sent 0 |
| `database.capture_statements` | large | captured | 19.4 ms | 932.36 (see facts) | 19.4 ms | 3.1 MiB | 3.1 MiB | explained_as_sent 3 |
| `database.checkout_check` | small | no check | 750 us | reference | 752 us | 38.6 KiB | 260.0 KiB | failed_calls 8, extra_statements 0 |
| `database.checkout_check` | small | check every time | 1.43 ms | 1.91 (see facts) | 1.43 ms | 46.2 KiB | 256.0 KiB | failed_calls 0, extra_statements 88 |
| `database.checkout_check` | small | check after 30 s idle | 932 us | 1.24 (see facts) | 932 us | 46.2 KiB | 416.0 KiB | failed_calls 0, extra_statements 8 |
| `database.checkout_check` | medium | no check | 5.18 ms | reference | 5.2 ms | 125.4 KiB | 468.0 KiB | failed_calls 30, extra_statements 0 |
| `database.checkout_check` | medium | check every time | 11.1 ms | 2.14 (see facts) | 11.1 ms | 151.5 KiB | 500.0 KiB | failed_calls 0, extra_statements 830 |
| `database.checkout_check` | medium | check after 30 s idle | 6.02 ms | 1.16 (see facts) | 6 ms | 151.5 KiB | 564.0 KiB | failed_calls 0, extra_statements 30 |
| `database.checkout_check` | large | no check | 23.7 ms | reference | 23.7 ms | 444.5 KiB | 832.0 KiB | failed_calls 100, extra_statements 0 |
| `database.checkout_check` | large | check every time | 50.7 ms | 2.14 (see facts) | 50.8 ms | 531.7 KiB | 676.0 KiB | failed_calls 0, extra_statements 4100 |
| `database.checkout_check` | large | check after 30 s idle | 27.3 ms | 1.15 (see facts) | 27.3 ms | 531.7 KiB | 836.0 KiB | failed_calls 0, extra_statements 100 |
| `database.choose_then_open` | small | join, then cut | 1.21 ms | reference | 1.23 ms | 39.0 KiB | 160.0 KiB | vm_steps 36000 |
| `database.choose_then_open` | small | cut, then join | 381 us | 0.31 | 379 us | 39.6 KiB | 156.0 KiB | vm_steps 24000 |
| `database.choose_then_open` | medium | join, then cut | 6 ms | reference | 5.92 ms | 39.4 KiB | 324.0 KiB | vm_steps 175000 |
| `database.choose_then_open` | medium | cut, then join | 1.64 ms | 0.27 | 1.62 ms | 40.0 KiB | 28.0 KiB | vm_steps 121000 |
| `database.choose_then_open` | large | join, then cut | 18.1 ms | reference | 18.3 ms | 39.0 KiB | 0 B | vm_steps 523000 |
| `database.choose_then_open` | large | cut, then join | 4.81 ms | 0.26 | 4.85 ms | 39.5 KiB | 0 B | vm_steps 360000 |
| `database.clean_return` | small | trust | 1.12 ms | reference | 1.15 ms | 20.9 KiB | 944.0 KiB | surprises 11, discarded 0 |
| `database.clean_return` | small | proven clean | 4.61 ms | 4.11 (see facts) | 4.7 ms | 32.4 KiB | 1.2 MiB | surprises 0, discarded 0 |
| `database.clean_return` | medium | trust | 8.56 ms | reference | 8.8 ms | 63.7 KiB | 1.1 MiB | surprises 11, discarded 0 |
| `database.clean_return` | medium | proven clean | 39 ms | 4.56 (see facts) | 38.9 ms | 71.1 KiB | 1.3 MiB | surprises 0, discarded 0 |
| `database.clean_return` | large | trust | 24.5 ms | reference | 24.6 ms | 143.7 KiB | 1.2 MiB | surprises 11, discarded 0 |
| `database.clean_return` | large | proven clean | 112 ms | 4.59 (see facts) | 113 ms | 147.7 KiB | 1.1 MiB | surprises 0, discarded 0 |
| `database.commit_visibility_mark` | small | highest number | 105 ms | reference | 14.5 ms | 154.0 KiB | 0 B | rows_missed 15 |
| `database.commit_visibility_mark` | small | snapshot mark | 119 ms | 1.14 (see facts) | 17.1 ms | 154.3 KiB | 0 B | rows_missed 0 |
| `database.commit_visibility_mark` | medium | highest number | 364 ms | reference | 46.9 ms | 154.0 KiB | 240.0 KiB | rows_missed 38 |
| `database.commit_visibility_mark` | medium | snapshot mark | 484 ms | 1.33 (see facts) | 62.6 ms | 154.2 KiB | 0 B | rows_missed 0 |
| `database.commit_visibility_mark` | large | highest number | 1.2 s | reference | 154 ms | 164.1 KiB | 192.0 KiB | rows_missed 135 |
| `database.commit_visibility_mark` | large | snapshot mark | 1.53 s | 1.28 (see facts) | 198 ms | 166.4 KiB | 12.0 KiB | rows_missed 0 |
| `database.condition_not_keys` | small | expanded keys | 2.76 ms | reference | 2.76 ms | 280.5 KiB | 360.0 KiB | values_moved 2979 |
| `database.condition_not_keys` | small | condition | 39 us | 0.01 | 39.2 us | 4.0 KiB | 176.0 KiB | values_moved 35 |
| `database.condition_not_keys` | medium | expanded keys | 32.2 ms | reference | 33.1 ms | 2.8 MiB | 2.1 MiB | values_moved 29979 |
| `database.condition_not_keys` | medium | condition | 38.8 us | 0.00 | 40 us | 3.9 KiB | 0 B | values_moved 35 |
| `database.condition_not_keys` | large | expanded keys | 85.3 ms | reference | 85.5 ms | 6.9 MiB | 6.9 MiB | values_moved 74979 |
| `database.condition_not_keys` | large | condition | 38.8 us | 0.00 | 39.1 us | 3.9 KiB | 200.0 KiB | values_moved 35 |
| `database.connection_budget` | small | each pool | 190 us | reference | 190 us | 46.6 KiB | 160.0 KiB | deployments 100, found_too_large 57 |
| `database.connection_budget` | small | the whole budget | 656 us | 3.46 (see facts) | 659 us | 81.5 KiB | 0 B | deployments 100, found_too_large 90 |
| `database.connection_budget` | medium | each pool | 4.71 ms | reference | 4.75 ms | 882.2 KiB | 1.0 MiB | deployments 2000, found_too_large 1040 |
| `database.connection_budget` | medium | the whole budget | 15 ms | 3.18 (see facts) | 15.2 ms | 1.5 MiB | 1.6 MiB | deployments 2000, found_too_large 1662 |
| `database.connection_budget` | large | each pool | 28.3 ms | reference | 28.5 ms | 4.3 MiB | 4.5 MiB | deployments 10000, found_too_large 5078 |
| `database.connection_budget` | large | the whole budget | 89.2 ms | 3.15 (see facts) | 89.7 ms | 7.5 MiB | 8.0 MiB | deployments 10000, found_too_large 8300 |
| `database.convert_without_exceptions` | small | catch the error | 4.93 ms | reference | 148 us | 3.7 KiB | 116.0 KiB | - |
| `database.convert_without_exceptions` | small | ask first | 2.19 ms | 0.44 | 139 us | 3.7 KiB | 0 B | - |
| `database.convert_without_exceptions` | medium | catch the error | 39 ms | reference | 261 us | 3.7 KiB | 44.0 KiB | - |
| `database.convert_without_exceptions` | medium | ask first | 12.2 ms | 0.31 | 174 us | 3.7 KiB | 32.0 KiB | - |
| `database.convert_without_exceptions` | large | catch the error | 187 ms | reference | 356 us | 3.7 KiB | 48.0 KiB | - |
| `database.convert_without_exceptions` | large | ask first | 56 ms | 0.30 | 269 us | 3.7 KiB | 0 B | - |
| `database.copy_pipe` | small | select, insert | 23.6 ms | reference | 7.67 ms | 135.2 KiB | 0 B | - |
| `database.copy_pipe` | small | binary pipe | 15.7 ms | 0.66 | 2.18 ms | 79.7 KiB | 0 B | - |
| `database.copy_pipe` | medium | select, insert | 102 ms | reference | 69.2 ms | 963.8 KiB | 0 B | - |
| `database.copy_pipe` | medium | binary pipe | 37.5 ms | 0.37 | 7.66 ms | 414.6 KiB | 0 B | - |
| `database.copy_pipe` | large | select, insert | 384 ms | reference | 280 ms | 972.9 KiB | 0 B | - |
| `database.copy_pipe` | large | binary pipe | 104 ms | 0.27 | 28.9 ms | 415.0 KiB | 380.0 KiB | - |
| `database.custom_plan` | small | automatic | 15.3 ms | reference | 1.02 ms | 10.2 KiB | 0 B | generic_plans 5 |
| `database.custom_plan` | small | custom plan | 7.55 ms | 0.49 | 1.56 ms | 15.9 KiB | 112.0 KiB | generic_plans 0 |
| `database.custom_plan` | medium | automatic | 42.9 ms | reference | 1.34 ms | 10.2 KiB | 156.0 KiB | generic_plans 5 |
| `database.custom_plan` | medium | custom plan | 7.3 ms | 0.17 | 1.54 ms | 15.9 KiB | 84.0 KiB | generic_plans 0 |
| `database.custom_plan` | large | automatic | 72.4 ms | reference | 1.39 ms | 10.2 KiB | 0 B | generic_plans 5 |
| `database.custom_plan` | large | custom plan | 7.7 ms | 0.11 | 1.56 ms | 15.9 KiB | 0 B | generic_plans 0 |
| `database.dead_sweep` | small | one at a time | 510 us | reference | 509 us | 31.5 KiB | 352.0 KiB | failed_calls 10, statements_before 10, statements_after 50 |
| `database.dead_sweep` | small | one sweep | 689 us | 1.35 (see facts) | 706 us | 36.2 KiB | 428.0 KiB | failed_calls 1, statements_before 10, statements_after 50 |
| `database.dead_sweep` | medium | one at a time | 3.11 ms | reference | 3.13 ms | 122.6 KiB | 412.0 KiB | failed_calls 50, statements_before 50, statements_after 450 |
| `database.dead_sweep` | medium | one sweep | 3.61 ms | 1.16 (see facts) | 3.62 ms | 124.6 KiB | 508.0 KiB | failed_calls 1, statements_before 50, statements_after 450 |
| `database.dead_sweep` | large | one at a time | 14.3 ms | reference | 14.3 ms | 466.4 KiB | 800.0 KiB | failed_calls 200, statements_before 200, statements_after 2200 |
| `database.dead_sweep` | large | one sweep | 15.7 ms | 1.10 (see facts) | 16.2 ms | 474.0 KiB | 980.0 KiB | failed_calls 1, statements_before 200, statements_after 2200 |
| `database.decide_before_read` | small | read, decide | 3.47 ms | reference | 3.47 ms | 448.2 KiB | 216.0 KiB | queries 120 |
| `database.decide_before_read` | small | decide, read | 1 ms | 0.29 | 1 ms | 417.9 KiB | 128.0 KiB | queries 30 |
| `database.decide_before_read` | medium | read, decide | 37.3 ms | reference | 37.7 ms | 4.2 MiB | 3.7 MiB | queries 1200 |
| `database.decide_before_read` | medium | decide, read | 11.7 ms | 0.31 | 11.8 ms | 4.1 MiB | 3.6 MiB | queries 300 |
| `database.decide_before_read` | large | read, decide | 201 ms | reference | 204 ms | 21.0 MiB | 20.3 MiB | queries 6000 |
| `database.decide_before_read` | large | decide, read | 71.4 ms | 0.35 | 71.7 ms | 20.5 MiB | 19.7 MiB | queries 1500 |
| `database.delta_counter` | small | recount | 1.93 ms | reference | 1.93 ms | 23.3 KiB | 72.0 KiB | vm_steps 130300 |
| `database.delta_counter` | small | one row per key | 591 us | 0.31 | 592 us | 23.3 KiB | 0 B | vm_steps 8400 |
| `database.delta_counter` | small | total and deltas | 710 us | 0.37 | 711 us | 23.8 KiB | 0 B | vm_steps 12800 |
| `database.delta_counter` | medium | recount | 12.4 ms | reference | 12.4 ms | 23.5 KiB | 368.0 KiB | vm_steps 1.2103e+06 |
| `database.delta_counter` | medium | one row per key | 585 us | 0.05 | 586 us | 23.5 KiB | 4.0 KiB | vm_steps 8400 |
| `database.delta_counter` | medium | total and deltas | 718 us | 0.06 | 736 us | 24.0 KiB | 84.0 KiB | vm_steps 12800 |
| `database.delta_counter` | large | recount | 46.5 ms | reference | 46.8 ms | 22.4 KiB | 0 B | vm_steps 4.8103e+06 |
| `database.delta_counter` | large | one row per key | 592 us | 0.01 | 594 us | 22.5 KiB | 96.0 KiB | vm_steps 8400 |
| `database.delta_counter` | large | total and deltas | 707 us | 0.02 | 713 us | 22.8 KiB | 0 B | vm_steps 12800 |
| `database.diff_write` | small | replace all | 4.2 ms | reference | 2.91 ms | 143.3 KiB | 148.0 KiB | rows_written 1200 |
| `database.diff_write` | small | write changes | 2.86 ms | 0.68 (see facts) | 2.42 ms | 294.8 KiB | 232.0 KiB | rows_written 16 |
| `database.diff_write` | medium | replace all | 27.6 ms | reference | 21.3 ms | 1.0 MiB | 960.0 KiB | rows_written 8000 |
| `database.diff_write` | medium | write changes | 19.2 ms | 0.70 (see facts) | 16.2 ms | 2.0 MiB | 2.6 MiB | rows_written 84 |
| `database.diff_write` | large | replace all | 118 ms | reference | 98.1 ms | 3.6 MiB | 2.5 MiB | rows_written 32000 |
| `database.diff_write` | large | write changes | 75.8 ms | 0.64 (see facts) | 66.8 ms | 8.2 MiB | 7.6 MiB | rows_written 324 |
| `database.dirty_refresh` | small | every time | 5.65 ms | reference | 5.66 ms | 14.5 KiB | 40.0 KiB | refreshes 80 |
| `database.dirty_refresh` | small | after a change | 455 us | 0.08 | 462 us | 22.5 KiB | 60.0 KiB | refreshes 2 |
| `database.dirty_refresh` | medium | every time | 41.7 ms | reference | 42 ms | 14.5 KiB | 16.0 KiB | refreshes 80 |
| `database.dirty_refresh` | medium | after a change | 1.49 ms | 0.04 | 1.49 ms | 22.5 KiB | 128.0 KiB | refreshes 2 |
| `database.dirty_refresh` | large | every time | 214 ms | reference | 214 ms | 14.5 KiB | 284.0 KiB | refreshes 80 |
| `database.dirty_refresh` | large | after a change | 6.17 ms | 0.03 | 6.18 ms | 22.5 KiB | 272.0 KiB | refreshes 2 |
| `database.disposable_staging` | small | row by row | 14.2 ms | reference | 7.36 ms | 58.2 KiB | 0 B | - |
| `database.disposable_staging` | small | staging | 23.9 ms | 1.68 | 2.27 ms | 30.5 KiB | 0 B | - |
| `database.disposable_staging` | medium | row by row | 87.6 ms | reference | 55.4 ms | 117.3 KiB | 276.0 KiB | - |
| `database.disposable_staging` | medium | staging | 67.6 ms | 0.77 | 4.3 ms | 43.2 KiB | 224.0 KiB | - |
| `database.disposable_staging` | large | row by row | 238 ms | reference | 182 ms | 118.3 KiB | 408.0 KiB | - |
| `database.disposable_staging` | large | staging | 150 ms | 0.63 | 7.37 ms | 43.5 KiB | 52.0 KiB | - |
| `database.eligible_claim` | small | claim, look, return | 2.81 ms | reference | 2.82 ms | 20.6 KiB | 84.0 KiB | burned_attempts 200, row_writes 440 |
| `database.eligible_claim` | small | claim if free | 299 us | 0.11 | 302 us | 9.5 KiB | 136.0 KiB | burned_attempts 0, row_writes 40 |
| `database.eligible_claim` | medium | claim, look, return | 25.1 ms | reference | 25.2 ms | 20.6 KiB | 44.0 KiB | burned_attempts 2000, row_writes 4040 |
| `database.eligible_claim` | medium | claim if free | 307 us | 0.01 | 310 us | 9.5 KiB | 0 B | burned_attempts 0, row_writes 40 |
| `database.eligible_claim` | large | claim, look, return | 77.1 ms | reference | 78 ms | 21.2 KiB | 8.0 KiB | burned_attempts 6000, row_writes 12040 |
| `database.eligible_claim` | large | claim if free | 340 us | 0.00 | 339 us | 10.2 KiB | 0 B | burned_attempts 0, row_writes 40 |
| `database.exists_not_join` | small | join, distinct | 845 us | reference | 854 us | 67.2 KiB | 116.0 KiB | vm_steps 57000 |
| `database.exists_not_join` | small | exists | 134 us | 0.16 | 135 us | 67.4 KiB | 0 B | vm_steps 2000 |
| `database.exists_not_join` | medium | join, distinct | 6.49 ms | reference | 6.51 ms | 556.3 KiB | 0 B | vm_steps 436000 |
| `database.exists_not_join` | medium | exists | 1.14 ms | 0.18 | 1.15 ms | 556.4 KiB | 4.0 KiB | vm_steps 16000 |
| `database.exists_not_join` | large | join, distinct | 26.5 ms | reference | 26.6 ms | 2.3 MiB | 3.7 MiB | vm_steps 1.743e+06 |
| `database.exists_not_join` | large | exists | 4.89 ms | 0.18 | 4.92 ms | 2.3 MiB | 88.0 KiB | vm_steps 66000 |
| `database.fenced_write` | small | lock assumed | 10.9 ms | reference | 2.14 ms | 12.8 KiB | 0 B | late_writes 1 |
| `database.fenced_write` | small | lock checked | 18 ms | 1.64 (see facts) | 3.36 ms | 16.6 KiB | 240.0 KiB | late_writes 0 |
| `database.fenced_write` | medium | lock assumed | 44.1 ms | reference | 9.14 ms | 14.5 KiB | 64.0 KiB | late_writes 1 |
| `database.fenced_write` | medium | lock checked | 84.1 ms | 1.91 (see facts) | 16.4 ms | 17.8 KiB | 0 B | late_writes 0 |
| `database.fenced_write` | large | lock assumed | 183 ms | reference | 34.3 ms | 19.3 KiB | 300.0 KiB | late_writes 1 |
| `database.fenced_write` | large | lock checked | 320 ms | 1.75 (see facts) | 60.8 ms | 22.6 KiB | 244.0 KiB | late_writes 0 |
| `database.force_keyed_probe` | small | planner's choice | 5.2 ms | reference | 212 us | 6.3 KiB | 0 B | - |
| `database.force_keyed_probe` | small | probe by key | 4.09 ms | 0.79 | 507 us | 8.7 KiB | 0 B | - |
| `database.force_keyed_probe` | medium | planner's choice | 14.7 ms | reference | 314 us | 6.3 KiB | 0 B | - |
| `database.force_keyed_probe` | medium | probe by key | 4.06 ms | 0.28 | 536 us | 8.7 KiB | 0 B | - |
| `database.force_keyed_probe` | large | planner's choice | 37.6 ms | reference | 335 us | 6.3 KiB | 0 B | - |
| `database.force_keyed_probe` | large | probe by key | 4.11 ms | 0.11 | 493 us | 8.7 KiB | 0 B | - |
| `database.foreign_key_index` | small | no index | 1.28 ms | reference | 1.28 ms | 1.8 KiB | 0 B | vm_steps 120200 |
| `database.foreign_key_index` | small | index on reference | 25.6 us | 0.02 | 25.7 us | 1.6 KiB | 0 B | vm_steps 300 |
| `database.foreign_key_index` | medium | no index | 12.9 ms | reference | 12.8 ms | 1.8 KiB | 0 B | vm_steps 1.2002e+06 |
| `database.foreign_key_index` | medium | index on reference | 27.2 us | 0.00 | 27.7 us | 1.6 KiB | 0 B | vm_steps 300 |
| `database.foreign_key_index` | large | no index | 66.2 ms | reference | 66.2 ms | 1.8 KiB | 0 B | vm_steps 6.0002e+06 |
| `database.foreign_key_index` | large | index on reference | 30.8 us | 0.00 | 30.9 us | 1.6 KiB | 4.0 KiB | vm_steps 300 |
| `database.full_cost_plan` | small | EXPLAIN ANALYZE | 2.96 ms | reference | 404 us | 13.1 KiB | 208.0 KiB | output_bytes 0 |
| `database.full_cost_plan` | small | with output | 9.33 ms | 3.15 (see facts) | 468 us | 14.5 KiB | 88.0 KiB | output_bytes 3.20205e+06 |
| `database.full_cost_plan` | medium | EXPLAIN ANALYZE | 2.92 ms | reference | 374 us | 10.9 KiB | 52.0 KiB | output_bytes 0 |
| `database.full_cost_plan` | medium | with output | 34 ms | 11.64 (see facts) | 601 us | 12.3 KiB | 12.0 KiB | output_bytes 1.60072e+07 |
| `database.full_cost_plan` | large | EXPLAIN ANALYZE | 3.34 ms | reference | 383 us | 10.9 KiB | 176.0 KiB | output_bytes 0 |
| `database.full_cost_plan` | large | with output | 129 ms | 38.73 (see facts) | 705 us | 12.3 KiB | 0 B | output_bytes 6.40276e+07 |
| `database.group_by_key` | small | group by everything | 109 ms | reference | 25.1 ms | 1.6 MiB | 1.8 MiB | grouping_key_columns 3 |
| `database.group_by_key` | small | children first | 66.5 ms | 0.61 | 23.4 ms | 1.6 MiB | 1.7 MiB | grouping_key_columns 1 |
| `database.group_by_key` | medium | group by everything | 399 ms | reference | 107 ms | 6.5 MiB | 11.4 MiB | grouping_key_columns 3 |
| `database.group_by_key` | medium | children first | 293 ms | 0.74 | 117 ms | 6.6 MiB | 11.4 MiB | grouping_key_columns 1 |
| `database.group_by_key` | large | group by everything | 1.72 s | reference | 448 ms | 26.2 MiB | 49.8 MiB | grouping_key_columns 3 |
| `database.group_by_key` | large | children first | 1.23 s | 0.71 | 457 ms | 26.2 MiB | 50.1 MiB | grouping_key_columns 1 |
| `database.group_by_key` | declared key | group by everything | 310 ms | reference | 110 ms | 6.6 MiB | 11.0 MiB | grouping_key_columns 1 |
| `database.group_by_key` | declared key | children first | 286 ms | 0.92 | 100 ms | 6.6 MiB | 11.1 MiB | grouping_key_columns 1 |
| `database.idle_shrink` | small | keep all | 1.03 ms | reference | 1.04 ms | 55.8 KiB | 252.0 KiB | connection_periods 200, opened 10 |
| `database.idle_shrink` | small | close the unneeded | 1.22 ms | 1.18 (see facts) | 1.23 ms | 56.3 KiB | 336.0 KiB | connection_periods 20, opened 19 |
| `database.idle_shrink` | medium | keep all | 7.39 ms | reference | 7.42 ms | 191.0 KiB | 424.0 KiB | connection_periods 8000, opened 40 |
| `database.idle_shrink` | medium | close the unneeded | 8.27 ms | 1.12 (see facts) | 8.27 ms | 191.3 KiB | 548.0 KiB | connection_periods 200, opened 79 |
| `database.idle_shrink` | large | keep all | 37.8 ms | reference | 38.2 ms | 908.3 KiB | 1.2 MiB | connection_periods 200000, opened 200 |
| `database.idle_shrink` | large | close the unneeded | 41.4 ms | 1.09 (see facts) | 41.5 ms | 908.7 KiB | 1.3 MiB | connection_periods 1000, opened 399 |
| `database.idle_transaction_limit` | small | no limit | 181 ms | reference | 6.56 ms | 17.8 KiB | 0 B | gave_up 1, mean_wait_ms 157.861 |
| `database.idle_transaction_limit` | small | limit | 79 ms | 0.44 (see facts) | 6.29 ms | 17.8 KiB | 0 B | gave_up 0, mean_wait_ms 54.0655 |
| `database.idle_transaction_limit` | medium | no limit | 565 ms | reference | 14.3 ms | 23.9 KiB | 0 B | gave_up 2, mean_wait_ms 256.68 |
| `database.idle_transaction_limit` | medium | limit | 160 ms | 0.28 (see facts) | 14.3 ms | 22.5 KiB | 272.0 KiB | gave_up 0, mean_wait_ms 51.9609 |
| `database.idle_transaction_limit` | large | no limit | 999 ms | reference | 22.7 ms | 24.0 KiB | 0 B | gave_up 3, mean_wait_ms 307.31 |
| `database.idle_transaction_limit` | large | limit | 252 ms | 0.25 (see facts) | 23.5 ms | 22.6 KiB | 0 B | gave_up 0, mean_wait_ms 51.4194 |
| `database.implied_condition` | small | function alone | 4.63 ms | reference | 4.61 ms | 34.3 KiB | 120.0 KiB | function_calls 4000 |
| `database.implied_condition` | small | with a band | 236 us | 0.05 | 241 us | 3.5 KiB | 4.0 KiB | function_calls 164 |
| `database.implied_condition` | medium | function alone | 48.2 ms | reference | 47.9 ms | 350.9 KiB | 4.0 KiB | function_calls 40000 |
| `database.implied_condition` | medium | with a band | 2.81 ms | 0.06 | 2.86 ms | 22.1 KiB | 0 B | function_calls 1777 |
| `database.implied_condition` | large | function alone | 218 ms | reference | 223 ms | 1.6 MiB | 16.0 KiB | function_calls 200000 |
| `database.implied_condition` | large | with a band | 15.4 ms | 0.07 | 15.4 ms | 120.0 KiB | 108.0 KiB | function_calls 9148 |
| `database.index_after_load` | small | indexes in place | 5.17 ms | reference | 5.19 ms | 3.4 KiB | 0 B | - |
| `database.index_after_load` | small | load, then index | 3.82 ms | 0.74 | 3.82 ms | 6.8 KiB | 0 B | - |
| `database.index_after_load` | medium | indexes in place | 30.9 ms | reference | 30.9 ms | 3.4 KiB | 1.3 MiB | - |
| `database.index_after_load` | medium | load, then index | 20 ms | 0.65 | 19.9 ms | 6.8 KiB | 1.2 MiB | - |
| `database.index_after_load` | large | indexes in place | 101 ms | reference | 101 ms | 3.4 KiB | 4.6 MiB | - |
| `database.index_after_load` | large | load, then index | 62 ms | 0.61 | 62 ms | 6.8 KiB | 4.7 MiB | - |
| `database.inverse_marker` | small | index on flag | 864 us | reference | 865 us | 19.9 KiB | 0 B | index_pages 28 |
| `database.inverse_marker` | small | minority marked | 1.03 ms | 1.20 (see facts) | 1.04 ms | 19.7 KiB | 0 B | index_pages 1 |
| `database.inverse_marker` | medium | index on flag | 1.53 ms | reference | 1.54 ms | 152.3 KiB | 4.0 KiB | index_pages 305 |
| `database.inverse_marker` | medium | minority marked | 1.58 ms | 1.03 (see facts) | 1.58 ms | 152.1 KiB | 16.0 KiB | index_pages 4 |
| `database.inverse_marker` | large | index on flag | 3.67 ms | reference | 3.69 ms | 594.8 KiB | 0 B | index_pages 1261 |
| `database.inverse_marker` | large | minority marked | 3.47 ms | 0.95 (see facts) | 3.51 ms | 594.7 KiB | 448.0 KiB | index_pages 13 |
| `database.keyset_pages` | small | offset | 2.22 ms | reference | 2.23 ms | 96.3 KiB | 0 B | vm_steps 295000 |
| `database.keyset_pages` | small | keyset | 589 us | 0.27 | 593 us | 106.0 KiB | 0 B | vm_steps 7000 |
| `database.keyset_pages` | medium | offset | 14 ms | reference | 14.1 ms | 97.2 KiB | 4.0 KiB | vm_steps 1.495e+06 |
| `database.keyset_pages` | medium | keyset | 639 us | 0.05 | 640 us | 107.0 KiB | 0 B | vm_steps 7000 |
| `database.keyset_pages` | large | offset | 48.1 ms | reference | 48.4 ms | 97.7 KiB | 0 B | vm_steps 5.995e+06 |
| `database.keyset_pages` | large | keyset | 701 us | 0.01 | 704 us | 107.5 KiB | 0 B | vm_steps 7000 |
| `database.larger_pool` | small | n connections | 12.5 ms | reference | 12.6 ms | 161.3 KiB | 240.0 KiB | simulated_s 2.11, queries_per_s 38, waited_in_pool_s 39.3, server_work_s 8.08, statements_at_a_time 4, opened 4 |
| `database.larger_pool` | small | up to 2n | 16.8 ms | 1.34 (see facts) | 16.8 ms | 163.6 KiB | 256.0 KiB | simulated_s 2.11, queries_per_s 37.9, waited_in_pool_s 34.6, server_work_s 8.24, statements_at_a_time 8, opened 12 |
| `database.larger_pool` | medium | n connections | 39.2 ms | reference | 39.2 ms | 393.2 KiB | 428.0 KiB | simulated_s 6.25, queries_per_s 38.4, waited_in_pool_s 130.2, server_work_s 24.76, statements_at_a_time 4, opened 4 |
| `database.larger_pool` | medium | up to 2n | 51.9 ms | 1.33 (see facts) | 51.8 ms | 395.1 KiB | 448.0 KiB | simulated_s 6.37, queries_per_s 37.7, waited_in_pool_s 130.1, server_work_s 25.27, statements_at_a_time 8, opened 14 |
| `database.larger_pool` | large | n connections | 131 ms | reference | 133 ms | 1.2 MiB | 1.4 MiB | simulated_s 20.29, queries_per_s 39.4, waited_in_pool_s 419.4, server_work_s 80.19, statements_at_a_time 4, opened 4 |
| `database.larger_pool` | large | up to 2n | 174 ms | 1.33 (see facts) | 175 ms | 1.2 MiB | 1.2 MiB | simulated_s 20.6, queries_per_s 38.8, waited_in_pool_s 462.3, server_work_s 81.85, statements_at_a_time 8, opened 26 |
| `database.late_bound_groups` | small | expanded records | 1.24 ms | reference | 1.25 ms | 265.4 KiB | 72.0 KiB | records_rewritten_per_change 14.375 |
| `database.late_bound_groups` | small | group names | 244 us | 0.20 (see facts) | 247 us | 6.4 KiB | 4.0 KiB | records_rewritten_per_change 0 |
| `database.late_bound_groups` | medium | expanded records | 14.9 ms | reference | 15 ms | 2.6 MiB | 1.6 MiB | records_rewritten_per_change 173.875 |
| `database.late_bound_groups` | medium | group names | 1.95 ms | 0.13 (see facts) | 1.95 ms | 22.2 KiB | 0 B | records_rewritten_per_change 0 |
| `database.late_bound_groups` | large | expanded records | 81.2 ms | reference | 81.7 ms | 13.0 MiB | 7.9 MiB | records_rewritten_per_change 857.625 |
| `database.late_bound_groups` | large | group names | 9.97 ms | 0.12 (see facts) | 9.97 ms | 99.0 KiB | 0 B | records_rewritten_per_change 0 |
| `database.lazy_pools` | small | all at the start | 2.12 ms | reference | 2.12 ms | 184.3 KiB | 416.0 KiB | connections_at_once 88, pools_opened 40 |
| `database.lazy_pools` | small | on first use | 1.53 ms | 0.72 (see facts) | 1.53 ms | 60.3 KiB | 356.0 KiB | connections_at_once 16, pools_opened 4 |
| `database.lazy_pools` | medium | all at the start | 18 ms | reference | 18 ms | 1.3 MiB | 1.6 MiB | connections_at_once 610, pools_opened 300 |
| `database.lazy_pools` | medium | on first use | 13.2 ms | 0.74 (see facts) | 13.2 ms | 224.8 KiB | 584.0 KiB | connections_at_once 70, pools_opened 30 |
| `database.lazy_pools` | large | all at the start | 111 ms | reference | 110 ms | 8.7 MiB | 10.0 MiB | connections_at_once 4000, pools_opened 2000 |
| `database.lazy_pools` | large | on first use | 66.2 ms | 0.60 (see facts) | 66.1 ms | 1.4 MiB | 1.7 MiB | connections_at_once 400, pools_opened 200 |
| `database.limit_plus_one` | small | count, then fetch | 918 us | reference | 918 us | 13.4 KiB | 0 B | vm_steps 121000 |
| `database.limit_plus_one` | small | one row more | 38.6 us | 0.04 | 38.7 us | 13.7 KiB | 88.0 KiB | vm_steps 1000 |
| `database.limit_plus_one` | medium | count, then fetch | 6.56 ms | reference | 6.59 ms | 13.4 KiB | 0 B | vm_steps 901000 |
| `database.limit_plus_one` | medium | one row more | 38 us | 0.01 | 38.1 us | 13.7 KiB | 4.0 KiB | vm_steps 1000 |
| `database.limit_plus_one` | large | count, then fetch | 26.8 ms | reference | 26.9 ms | 13.4 KiB | 164.0 KiB | vm_steps 3.601e+06 |
| `database.limit_plus_one` | large | one row more | 37.7 us | 0.00 | 37.7 us | 13.7 KiB | 0 B | vm_steps 1000 |
| `database.lock_session` | small | lock per connection | 3.88 ms | reference | 2.21 ms | 62.0 KiB | 0 B | connections 6 |
| `database.lock_session` | small | one lock session | 11.1 ms | 2.86 (see facts) | 3.2 ms | 38.3 KiB | 0 B | connections 1 |
| `database.lock_session` | medium | lock per connection | 7.03 ms | reference | 6.18 ms | 202.1 KiB | 216.0 KiB | connections 20 |
| `database.lock_session` | medium | one lock session | 38.7 ms | 5.52 (see facts) | 10.6 ms | 101.8 KiB | 0 B | connections 1 |
| `database.lock_session` | large | lock per connection | 17.1 ms | reference | 16.5 ms | 609.9 KiB | 92.0 KiB | connections 60 |
| `database.lock_session` | large | one lock session | 116 ms | 6.79 (see facts) | 32.2 ms | 274.1 KiB | 280.0 KiB | connections 1 |
| `database.membership_probe` | small | load all rights | 1.3 ms | reference | 1.3 ms | 241.9 KiB | 64.0 KiB | vm_steps 15010 |
| `database.membership_probe` | small | ask per candidate | 19.8 us | 0.02 | 19.4 us | 1.3 KiB | 0 B | vm_steps 160 |
| `database.membership_probe` | medium | load all rights | 13 ms | reference | 12.8 ms | 3.1 MiB | 3.1 MiB | vm_steps 150190 |
| `database.membership_probe` | medium | ask per candidate | 25.9 us | 0.00 | 25.9 us | 1.3 KiB | 44.0 KiB | vm_steps 210 |
| `database.membership_probe` | large | load all rights | 109 ms | reference | 108 ms | 17.2 MiB | 17.4 MiB | vm_steps 1.20091e+06 |
| `database.membership_probe` | large | ask per candidate | 28.5 us | 0.00 | 28.1 us | 1.3 KiB | 8.0 KiB | vm_steps 220 |
| `database.merged_feed` | small | offset | 1.13 ms | reference | 1.12 ms | 99.9 KiB | 160.0 KiB | rows_read 900 |
| `database.merged_feed` | small | a place per source | 1.01 ms | 0.90 | 1.01 ms | 46.7 KiB | 156.0 KiB | rows_read 315 |
| `database.merged_feed` | medium | offset | 93.3 ms | reference | 91.9 ms | 1005.9 KiB | 1.2 MiB | rows_read 76500 |
| `database.merged_feed` | medium | a place per source | 10.3 ms | 0.11 | 10.1 ms | 234.9 KiB | 0 B | rows_read 3150 |
| `database.merged_feed` | large | offset | 1.48 s | reference | 1.47 s | 3.9 MiB | 4.3 MiB | rows_read 1.206e+06 |
| `database.merged_feed` | large | a place per source | 40.3 ms | 0.03 | 39.4 ms | 801.9 KiB | 1.1 MiB | rows_read 12600 |
| `database.merged_feed` | first_page | offset | 70.5 us | reference | 70.3 us | 19.7 KiB | 0 B | rows_read 60 |
| `database.merged_feed` | first_page | a place per source | 164 us | 2.32 | 164 us | 24.7 KiB | 164.0 KiB | rows_read 63 |
| `database.once_per_group` | small | once per row | 2.74 ms | reference | 2.77 ms | 65.1 KiB | 48.0 KiB | function_calls 480 |
| `database.once_per_group` | small | once per parent | 305 us | 0.11 | 306 us | 61.6 KiB | 140.0 KiB | function_calls 12 |
| `database.once_per_group` | medium | once per row | 20.8 ms | reference | 20.7 ms | 482.3 KiB | 508.0 KiB | function_calls 3200 |
| `database.once_per_group` | medium | once per parent | 2.25 ms | 0.11 | 2.26 ms | 458.1 KiB | 344.0 KiB | function_calls 80 |
| `database.once_per_group` | large | once per row | 74.6 ms | reference | 74.6 ms | 1.8 MiB | 2.0 MiB | function_calls 12000 |
| `database.once_per_group` | large | once per parent | 9.33 ms | 0.13 | 9.31 ms | 1.7 MiB | 2.1 MiB | function_calls 300 |
| `database.one_connection_job` | small | borrow per step | 2.48 ms | reference | 2.51 ms | 109.0 KiB | 280.0 KiB | simulated_s 0.87, jobs_at_a_time 18, short_query_wait_s 0.003, overlaps 0 |
| `database.one_connection_job` | small | hold for the job | 2.11 ms | 0.85 (see facts) | 2.1 ms | 94.3 KiB | 208.0 KiB | simulated_s 2.54, jobs_at_a_time 4, short_query_wait_s 0.206, overlaps 0 |
| `database.one_connection_job` | medium | borrow per step | 10.6 ms | reference | 10.6 ms | 490.3 KiB | 320.0 KiB | simulated_s 0.99, jobs_at_a_time 90, short_query_wait_s 0.015, overlaps 0 |
| `database.one_connection_job` | medium | hold for the job | 9.26 ms | 0.87 (see facts) | 9.32 ms | 394.2 KiB | 496.0 KiB | simulated_s 11.78, jobs_at_a_time 4, short_query_wait_s 1.089, overlaps 0 |
| `database.one_connection_job` | large | borrow per step | 41.6 ms | reference | 41.5 ms | 1.9 MiB | 2.0 MiB | simulated_s 2.33, jobs_at_a_time 360, short_query_wait_s 0.162, overlaps 0 |
| `database.one_connection_job` | large | hold for the job | 34.9 ms | 0.84 (see facts) | 35 ms | 1.5 MiB | 1.6 MiB | simulated_s 45.38, jobs_at_a_time 4, short_query_wait_s 4.449, overlaps 0 |
| `database.online_index` | small | create if not exists | 11.5 ms | reference | 1.4 ms | 14.7 KiB | 140.0 KiB | longest_write_ms 4.21825, writes 3 |
| `database.online_index` | small | ensure_index | 18.8 ms | 1.63 (see facts) | 3.58 ms | 18.8 KiB | 0 B | longest_write_ms 2.14817, writes 18 |
| `database.online_index` | medium | create if not exists | 42 ms | reference | 1.68 ms | 14.7 KiB | 0 B | longest_write_ms 32.5724, writes 3 |
| `database.online_index` | medium | ensure_index | 51.8 ms | 1.23 (see facts) | 7.84 ms | 18.8 KiB | 84.0 KiB | longest_write_ms 2.46932, writes 49 |
| `database.online_index` | large | create if not exists | 110 ms | reference | 1.79 ms | 14.7 KiB | 76.0 KiB | longest_write_ms 95.7117, writes 3 |
| `database.online_index` | large | ensure_index | 130 ms | 1.18 (see facts) | 17.1 ms | 19.2 KiB | 232.0 KiB | longest_write_ms 2.281, writes 122 |
| `database.ordered_writes` | small | order of the input | 225 ms | reference | 40.9 ms | 51.7 KiB | 164.0 KiB | deadlocks 1, batches_sent 17 |
| `database.ordered_writes` | small | one order for all | 50 ms | 0.22 | 22.8 ms | 50.4 KiB | 364.0 KiB | deadlocks 0, batches_sent 16 |
| `database.ordered_writes` | medium | order of the input | 561 ms | reference | 361 ms | 108.8 KiB | 56.0 KiB | deadlocks 7, batches_sent 23 |
| `database.ordered_writes` | medium | one order for all | 224 ms | 0.40 | 189 ms | 105.8 KiB | 12.0 KiB | deadlocks 0, batches_sent 16 |
| `database.ordered_writes` | large | order of the input | 1.44 s | reference | 1.35 s | 661.2 KiB | 3.9 MiB | deadlocks 9, batches_sent 25 |
| `database.ordered_writes` | large | one order for all | 902 ms | 0.62 | 792 ms | 371.7 KiB | 772.0 KiB | deadlocks 0, batches_sent 16 |
| `database.ordered_writes` | apart | order of the input | 190 ms | reference | 200 ms | 125.0 KiB | 272.0 KiB | deadlocks 0, batches_sent 16 |
| `database.ordered_writes` | apart | one order for all | 189 ms | 0.99 | 206 ms | 123.9 KiB | 0 B | deadlocks 0, batches_sent 16 |
| `database.out_of_line_values` | small | server decides | 9.15 ms | reference | 636 us | 17.4 KiB | 56.0 KiB | narrow_pages 9, wide_pages 131 |
| `database.out_of_line_values` | small | apart | 7.38 ms | 0.81 (see facts) | 626 us | 17.3 KiB | 0 B | narrow_pages 4, wide_pages 235 |
| `database.out_of_line_values` | small | apart, compressed | 10.1 ms | 1.11 (see facts) | 642 us | 17.3 KiB | 64.0 KiB | narrow_pages 4, wide_pages 186 |
| `database.out_of_line_values` | medium | server decides | 59 ms | reference | 942 us | 17.5 KiB | 0 B | narrow_pages 81, wide_pages 1926 |
| `database.out_of_line_values` | medium | apart | 41.6 ms | 0.71 (see facts) | 906 us | 17.4 KiB | 0 B | narrow_pages 26, wide_pages 3319 |
| `database.out_of_line_values` | medium | apart, compressed | 67.5 ms | 1.14 (see facts) | 1.1 ms | 17.4 KiB | 136.0 KiB | narrow_pages 26, wide_pages 2817 |
| `database.out_of_line_values` | large | server decides | 224 ms | reference | 1.2 ms | 17.6 KiB | 0 B | narrow_pages 324, wide_pages 7703 |
| `database.out_of_line_values` | large | apart | 156 ms | 0.70 (see facts) | 1.07 ms | 17.4 KiB | 240.0 KiB | narrow_pages 104, wide_pages 13247 |
| `database.out_of_line_values` | large | apart, compressed | 257 ms | 1.15 (see facts) | 1.14 ms | 17.4 KiB | 0 B | narrow_pages 104, wide_pages 11268 |
| `database.owner_labels` | small | anonymous | 40.7 ms | reference | 11.7 ms | 23.1 KiB | 152.0 KiB | owners_told_apart 0 |
| `database.owner_labels` | small | labelled | 41.9 ms | 1.03 (see facts) | 11.9 ms | 24.4 KiB | 344.0 KiB | owners_told_apart 3 |
| `database.owner_labels` | medium | anonymous | 82.2 ms | reference | 28.1 ms | 31.5 KiB | 144.0 KiB | owners_told_apart 0 |
| `database.owner_labels` | medium | labelled | 100 ms | 1.22 (see facts) | 30.7 ms | 34.2 KiB | 0 B | owners_told_apart 6 |
| `database.owner_labels` | large | anonymous | 175 ms | reference | 53.2 ms | 54.7 KiB | 0 B | owners_told_apart 0 |
| `database.owner_labels` | large | labelled | 180 ms | 1.03 (see facts) | 49.6 ms | 63.0 KiB | 16.0 KiB | owners_told_apart 12 |
| `database.parallel_snapshot` | small | one reader | 106 ms | reference | 30.4 ms | 18.2 KiB | 144.0 KiB | - |
| `database.parallel_snapshot` | small | 4 readers | 90.7 ms | 0.85 | 69.9 ms | 63.7 KiB | 204.0 KiB | - |
| `database.parallel_snapshot` | medium | one reader | 1.1 s | reference | 366 ms | 18.2 KiB | 156.0 KiB | - |
| `database.parallel_snapshot` | medium | 4 readers | 815 ms | 0.74 | 846 ms | 65.1 KiB | 480.0 KiB | - |
| `database.parallel_snapshot` | large | one reader | 3.91 s | reference | 1.38 s | 18.2 KiB | 0 B | - |
| `database.parallel_snapshot` | large | 4 readers | 3.12 s | 0.80 | 3.25 s | 64.5 KiB | 288.0 KiB | - |
| `database.parent_once` | small | flat join | 10 ms | reference | 10.1 ms | 11.5 MiB | 11.1 MiB | parent_characters 5.8053e+06 |
| `database.parent_once` | small | parents once | 901 us | 0.09 | 903 us | 672.9 KiB | 664.0 KiB | parent_characters 193510 |
| `database.parent_once` | medium | flat join | 72.4 ms | reference | 72.8 ms | 86.1 MiB | 86.6 MiB | parent_characters 4.35477e+07 |
| `database.parent_once` | medium | parents once | 7.85 ms | 0.11 | 7.89 ms | 5.1 MiB | 5.0 MiB | parent_characters 1.45159e+06 |
| `database.parent_once` | large | flat join | 271 ms | reference | 274 ms | 430.5 MiB | 432.5 MiB | parent_characters 2.17767e+08 |
| `database.parent_once` | large | parents once | 45.3 ms | 0.17 | 45.7 ms | 26.4 MiB | 27.3 MiB | parent_characters 7.25889e+06 |
| `database.partial_index` | small | no index | 292 us | reference | 288 us | 3.2 KiB | 0 B | index_pages 0, rows 18 |
| `database.partial_index` | small | full index | 11.9 us | 0.04 | 11.7 us | 3.2 KiB | 0 B | index_pages 19, rows 18 |
| `database.partial_index` | small | partial index | 11.3 us | 0.04 | 11.4 us | 3.3 KiB | 160.0 KiB | index_pages 1, rows 18 |
| `database.partial_index` | medium | no index | 1.47 ms | reference | 1.54 ms | 10.6 KiB | 0 B | index_pages 0, rows 77 |
| `database.partial_index` | medium | full index | 38.4 us | 0.03 | 37.7 us | 10.6 KiB | 4.0 KiB | index_pages 89, rows 77 |
| `database.partial_index` | medium | partial index | 36.4 us | 0.02 | 35.7 us | 10.8 KiB | 164.0 KiB | index_pages 1, rows 77 |
| `database.partial_index` | large | no index | 5.51 ms | reference | 5.56 ms | 30.5 KiB | 0 B | index_pages 0, rows 235 |
| `database.partial_index` | large | full index | 112 us | 0.02 | 110 us | 30.5 KiB | 120.0 KiB | index_pages 287, rows 235 |
| `database.partial_index` | large | partial index | 104 us | 0.02 | 104 us | 30.7 KiB | 152.0 KiB | index_pages 1, rows 235 |
| `database.peek_before_claim` | small | claim every tick | 16.7 ms | reference | 5.79 ms | 6.9 KiB | 44.0 KiB | connections 20, claiming_statements 20, claimed 1 |
| `database.peek_before_claim` | small | ask first | 10.9 ms | 0.65 | 1.32 ms | 8.4 KiB | 0 B | connections 1, claiming_statements 1, claimed 1 |
| `database.peek_before_claim` | medium | claim every tick | 31.1 ms | reference | 12.6 ms | 7.0 KiB | 0 B | connections 60, claiming_statements 60, claimed 3 |
| `database.peek_before_claim` | medium | ask first | 21.5 ms | 0.69 | 2.34 ms | 12.2 KiB | 0 B | connections 1, claiming_statements 3, claimed 3 |
| `database.peek_before_claim` | large | claim every tick | 84.3 ms | reference | 38.4 ms | 412.7 KiB | 76.0 KiB | connections 140, claiming_statements 140, claimed 7 |
| `database.peek_before_claim` | large | ask first | 44.6 ms | 0.53 | 4.2 ms | 19.8 KiB | 0 B | connections 1, claiming_statements 7, claimed 7 |
| `database.per_table_maintenance` | small | a fifth | 88.2 ms | reference | 7.2 ms | 8.4 KiB | 28.0 KiB | cleanings 4, bloat 0.127 |
| `database.per_table_maintenance` | small | a fiftieth | 114 ms | 1.29 (see facts) | 9.32 ms | 8.5 KiB | 40.0 KiB | cleanings 20, bloat 0.035 |
| `database.per_table_maintenance` | medium | a fifth | 166 ms | reference | 7.92 ms | 8.4 KiB | 76.0 KiB | cleanings 4, bloat 0.128 |
| `database.per_table_maintenance` | medium | a fiftieth | 182 ms | 1.10 (see facts) | 10.3 ms | 8.5 KiB | 0 B | cleanings 20, bloat 0.026 |
| `database.per_table_maintenance` | large | a fifth | 388 ms | reference | 9.42 ms | 8.4 KiB | 0 B | cleanings 4, bloat 0.132 |
| `database.per_table_maintenance` | large | a fiftieth | 650 ms | 1.68 (see facts) | 17.5 ms | 8.5 KiB | 16.0 KiB | cleanings 40, bloat 0.019 |
| `database.pipelined_writes` | small | row by row | 25.2 ms | reference | 3.2 ms | 10.4 KiB | 216.0 KiB | - |
| `database.pipelined_writes` | small | pipeline | 7.57 ms | 0.30 | 1.66 ms | 65.5 KiB | 124.0 KiB | - |
| `database.pipelined_writes` | medium | row by row | 88.5 ms | reference | 12.4 ms | 10.4 KiB | 220.0 KiB | - |
| `database.pipelined_writes` | medium | pipeline | 11.2 ms | 0.13 | 5.06 ms | 289.4 KiB | 348.0 KiB | - |
| `database.pipelined_writes` | large | row by row | 276 ms | reference | 36.2 ms | 10.4 KiB | 116.0 KiB | - |
| `database.pipelined_writes` | large | pipeline | 19.4 ms | 0.07 | 12.2 ms | 830.5 KiB | 808.0 KiB | - |
| `database.policy_after_index` | small | policy scan | 5.61 ms | reference | 593 us | 7.0 KiB | 0 B | rows 3 |
| `database.policy_after_index` | small | index, then policy | 3.69 ms | 0.66 | 464 us | 5.2 KiB | 0 B | rows 3 |
| `database.policy_after_index` | medium | policy scan | 31.1 ms | reference | 891 us | 7.8 KiB | 0 B | rows 7 |
| `database.policy_after_index` | medium | index, then policy | 3.76 ms | 0.12 | 469 us | 6.0 KiB | 0 B | rows 7 |
| `database.policy_after_index` | large | policy scan | 92 ms | reference | 1.07 ms | 10.3 KiB | 0 B | rows 19 |
| `database.policy_after_index` | large | index, then policy | 4.02 ms | 0.04 | 495 us | 8.4 KiB | 56.0 KiB | rows 19 |
| `database.pool_busy` | small | one error for all | 12.9 ms | reference | 2.97 ms | 112.1 KiB | 368.0 KiB | refused 40, said_busy 0, said_down 0 |
| `database.pool_busy` | small | busy or down | 14.3 ms | 1.11 (see facts) | 3.55 ms | 112.8 KiB | 520.0 KiB | refused 40, said_busy 20, said_down 20 |
| `database.pool_busy` | medium | one error for all | 42 ms | reference | 40.6 ms | 2.3 MiB | 2.4 MiB | refused 1000, said_busy 0, said_down 0 |
| `database.pool_busy` | medium | busy or down | 41.7 ms | 0.99 (see facts) | 41.3 ms | 2.3 MiB | 2.5 MiB | refused 1000, said_busy 500, said_down 500 |
| `database.pool_busy` | large | one error for all | 125 ms | reference | 125 ms | 6.7 MiB | 6.9 MiB | refused 3000, said_busy 0, said_down 0 |
| `database.pool_busy` | large | busy or down | 131 ms | 1.05 (see facts) | 131 ms | 6.8 MiB | 7.8 MiB | refused 3000, said_busy 1500, said_down 1500 |
| `database.precompute_on_write` | small | join per query | 2.32 ms | reference | 2.33 ms | 44.4 KiB | 0 B | vm_steps 136000 |
| `database.precompute_on_write` | small | links by triggers | 305 us | 0.13 | 308 us | 43.8 KiB | 48.0 KiB | vm_steps 3600 |
| `database.precompute_on_write` | medium | join per query | 23.8 ms | reference | 24 ms | 323.2 KiB | 4.0 KiB | vm_steps 1.3186e+06 |
| `database.precompute_on_write` | medium | links by triggers | 1.1 ms | 0.05 | 1.1 ms | 322.6 KiB | 0 B | vm_steps 16200 |
| `database.precompute_on_write` | large | join per query | 99.6 ms | reference | 102 ms | 1.2 MiB | 168.0 KiB | vm_steps 5.2606e+06 |
| `database.precompute_on_write` | large | links by triggers | 4.16 ms | 0.04 | 4.18 ms | 1.2 MiB | 1.1 MiB | vm_steps 58200 |
| `database.project_keys` | small | whole document | 6.71 ms | reference | 6.73 ms | 103.3 KiB | 0 B | characters_fetched 770364 |
| `database.project_keys` | small | two keys | 2.17 ms | 0.32 | 2.18 ms | 78.4 KiB | 0 B | characters_fetched 4364 |
| `database.project_keys` | medium | whole document | 50.5 ms | reference | 51.5 ms | 564.8 KiB | 316.0 KiB | characters_fetched 5.85185e+06 |
| `database.project_keys` | medium | two keys | 16.5 ms | 0.33 | 16.5 ms | 600.7 KiB | 164.0 KiB | characters_fetched 33946 |
| `database.project_keys` | large | whole document | 199 ms | reference | 200 ms | 2.1 MiB | 2.0 MiB | characters_fetched 2.36105e+07 |
| `database.project_keys` | large | two keys | 66.4 ms | 0.33 | 66.4 ms | 2.4 MiB | 2.2 MiB | characters_fetched 139118 |
| `database.purpose_locks` | small | lock the parent | 78.2 ms | reference | 14.1 ms | 92.5 KiB | 0 B | side_by_side 1 |
| `database.purpose_locks` | small | lock the purpose | 32.3 ms | 0.41 | 23.5 ms | 101.4 KiB | 172.0 KiB | side_by_side 4 |
| `database.purpose_locks` | medium | lock the parent | 416 ms | reference | 51.4 ms | 100.3 KiB | 260.0 KiB | side_by_side 1 |
| `database.purpose_locks` | medium | lock the purpose | 138 ms | 0.33 | 96.1 ms | 109.8 KiB | 128.0 KiB | side_by_side 4 |
| `database.purpose_locks` | large | lock the parent | 1.31 s | reference | 152 ms | 99.6 KiB | 144.0 KiB | side_by_side 1 |
| `database.purpose_locks` | large | lock the purpose | 427 ms | 0.33 | 315 ms | 109.8 KiB | 84.0 KiB | side_by_side 4 |
| `database.rank_in_database` | small | rank in Python | 6.18 ms | reference | 6.24 ms | 4.1 MiB | 4.1 MiB | - |
| `database.rank_in_database` | small | rank in SQL | 1.15 ms | 0.19 | 1.16 ms | 251.2 KiB | 728.0 KiB | - |
| `database.rank_in_database` | medium | rank in Python | 48.5 ms | reference | 48.6 ms | 30.7 MiB | 30.6 MiB | - |
| `database.rank_in_database` | medium | rank in SQL | 8.74 ms | 0.18 | 8.83 ms | 1.8 MiB | 2.3 MiB | - |
| `database.rank_in_database` | large | rank in Python | 269 ms | reference | 282 ms | 153.4 MiB | 153.7 MiB | - |
| `database.rank_in_database` | large | rank in SQL | 57.1 ms | 0.21 | 57.5 ms | 9.2 MiB | 9.4 MiB | - |
| `database.relation_reads` | small | one ratio | 24.4 ms | reference | 3.28 ms | 5.0 KiB | 256.0 KiB | relations_named 0 |
| `database.relation_reads` | small | per relation | 32.8 ms | 1.35 (see facts) | 4.18 ms | 10.0 KiB | 124.0 KiB | relations_named 1 |
| `database.relation_reads` | medium | one ratio | 29.9 ms | reference | 3.74 ms | 5.0 KiB | 0 B | relations_named 0 |
| `database.relation_reads` | medium | per relation | 33.3 ms | 1.11 (see facts) | 4.05 ms | 10.1 KiB | 0 B | relations_named 1 |
| `database.relation_reads` | large | one ratio | 31.2 ms | reference | 3.35 ms | 5.0 KiB | 0 B | relations_named 0 |
| `database.relation_reads` | large | per relation | 39.8 ms | 1.27 (see facts) | 4.24 ms | 10.1 KiB | 0 B | relations_named 1 |
| `database.reproducible_cap` | small | limit alone | 191 us | reference | 191 us | 15.9 KiB | 24.0 KiB | different_answers 2 |
| `database.reproducible_cap` | small | unique last key | 314 us | 1.64 (see facts) | 315 us | 17.9 KiB | 0 B | different_answers 1 |
| `database.reproducible_cap` | medium | limit alone | 1.04 ms | reference | 1.06 ms | 16.3 KiB | 0 B | different_answers 3 |
| `database.reproducible_cap` | medium | unique last key | 2.03 ms | 1.96 (see facts) | 2.04 ms | 18.3 KiB | 0 B | different_answers 1 |
| `database.reproducible_cap` | large | limit alone | 4.63 ms | reference | 4.63 ms | 16.4 KiB | 256.0 KiB | different_answers 3 |
| `database.reproducible_cap` | large | unique last key | 9.5 ms | 2.05 (see facts) | 9.5 ms | 18.4 KiB | 140.0 KiB | different_answers 1 |
| `database.rewrite_without_index` | small | one pass | 392 us | reference | 398 us | 1.9 KiB | 0 B | rows_opened 3000 |
| `database.rewrite_without_index` | small | a count each | 571 us | 1.46 | 572 us | 2.3 KiB | 324.0 KiB | rows_opened 12000 |
| `database.rewrite_without_index` | small | one pass, indexes | 394 us | 1.00 | 395 us | 2.0 KiB | 0 B | rows_opened 3000 |
| `database.rewrite_without_index` | small | a count each, indexes | 25.4 us | 0.06 | 25.5 us | 2.6 KiB | 76.0 KiB | rows_opened 0 |
| `database.rewrite_without_index` | medium | one pass | 2.18 ms | reference | 2.16 ms | 1.9 KiB | 4.0 KiB | rows_opened 15000 |
| `database.rewrite_without_index` | medium | a count each | 3.52 ms | 1.62 | 3.45 ms | 2.3 KiB | 0 B | rows_opened 60000 |
| `database.rewrite_without_index` | medium | one pass, indexes | 2.1 ms | 0.97 | 2.11 ms | 2.1 KiB | 4.0 KiB | rows_opened 15000 |
| `database.rewrite_without_index` | medium | a count each, indexes | 75 us | 0.03 | 75.4 us | 2.6 KiB | 96.0 KiB | rows_opened 0 |
| `database.rewrite_without_index` | large | one pass | 10.2 ms | reference | 10.6 ms | 1.9 KiB | 0 B | rows_opened 60000 |
| `database.rewrite_without_index` | large | a count each | 17.7 ms | 1.74 | 17.9 ms | 2.3 KiB | 160.0 KiB | rows_opened 240000 |
| `database.rewrite_without_index` | large | one pass, indexes | 10.2 ms | 1.01 | 10.1 ms | 2.1 KiB | 56.0 KiB | rows_opened 60000 |
| `database.rewrite_without_index` | large | a count each, indexes | 257 us | 0.03 | 259 us | 2.6 KiB | 0 B | rows_opened 0 |
| `database.role_time_limits` | small | no limit | 108 ms | reference | 1.01 ms | 5.4 KiB | 216.0 KiB | - |
| `database.role_time_limits` | small | limit of the role | 26.6 ms | 0.25 | 856 us | 7.1 KiB | 0 B | - |
| `database.role_time_limits` | medium | no limit | 307 ms | reference | 1.13 ms | 5.4 KiB | 0 B | - |
| `database.role_time_limits` | medium | limit of the role | 26.2 ms | 0.09 | 831 us | 7.1 KiB | 148.0 KiB | - |
| `database.role_time_limits` | large | no limit | 808 ms | reference | 1.57 ms | 5.4 KiB | 28.0 KiB | - |
| `database.role_time_limits` | large | limit of the role | 26.9 ms | 0.03 | 857 us | 7.1 KiB | 60.0 KiB | - |
| `database.rollup_levels` | small | full recount | 1.96 ms | reference | 1.99 ms | 6.2 KiB | 0 B | vm_steps 200300 |
| `database.rollup_levels` | small | touched parents | 379 us | 0.19 | 383 us | 9.0 KiB | 52.0 KiB | vm_steps 23900 |
| `database.rollup_levels` | medium | full recount | 18.4 ms | reference | 18.5 ms | 6.2 KiB | 0 B | vm_steps 2.0003e+06 |
| `database.rollup_levels` | medium | touched parents | 601 us | 0.03 | 602 us | 9.1 KiB | 4.0 KiB | vm_steps 50600 |
| `database.rollup_levels` | large | full recount | 110 ms | reference | 110 ms | 6.2 KiB | 0 B | vm_steps 1.20003e+07 |
| `database.rollup_levels` | large | touched parents | 1.23 ms | 0.01 | 1.24 ms | 9.1 KiB | 0 B | vm_steps 113000 |
| `database.row_local_aggregation` | small | join and group | 963 us | reference | 966 us | 113.3 KiB | 248.0 KiB | - |
| `database.row_local_aggregation` | small | fold in the row | 520 us | 0.54 | 519 us | 113.4 KiB | 156.0 KiB | - |
| `database.row_local_aggregation` | medium | join and group | 6.67 ms | reference | 6.67 ms | 746.1 KiB | 592.0 KiB | - |
| `database.row_local_aggregation` | medium | fold in the row | 3.44 ms | 0.52 | 3.44 ms | 746.2 KiB | 808.0 KiB | - |
| `database.row_local_aggregation` | large | join and group | 27.8 ms | reference | 27.9 ms | 2.9 MiB | 3.1 MiB | - |
| `database.row_local_aggregation` | large | fold in the row | 14.5 ms | 0.52 | 14.6 ms | 2.9 MiB | 3.1 MiB | - |
| `database.rows_digest` | small | fetch all rows | 15.3 ms | reference | 15.5 ms | 3.8 MiB | 2.9 MiB | rows_sent 4000 |
| `database.rows_digest` | small | digest per range | 19.5 ms | 1.28 (see facts) | 19.6 ms | 290.1 KiB | 0 B | rows_sent 1229 |
| `database.rows_digest` | medium | fetch all rows | 130 ms | reference | 131 ms | 29.0 MiB | 19.7 MiB | rows_sent 30000 |
| `database.rows_digest` | medium | digest per range | 107 ms | 0.82 (see facts) | 108 ms | 326.4 KiB | 0 B | rows_sent 1424 |
| `database.rows_digest` | large | fetch all rows | 274 ms | reference | 274 ms | 58.2 MiB | 40.4 MiB | rows_sent 60000 |
| `database.rows_digest` | large | digest per range | 211 ms | 0.77 (see facts) | 211 ms | 368.6 KiB | 160.0 KiB | rows_sent 1649 |
| `database.savepoint_fallback` | small | repeat everything | 2.69 ms | reference | 2.7 ms | 301.4 KiB | 392.0 KiB | rows_written 4180 |
| `database.savepoint_fallback` | small | savepoint | 1.77 ms | 0.66 | 1.78 ms | 301.6 KiB | 380.0 KiB | rows_written 2180 |
| `database.savepoint_fallback` | medium | repeat everything | 27.3 ms | reference | 27.3 ms | 2.8 MiB | 3.2 MiB | rows_written 40180 |
| `database.savepoint_fallback` | medium | savepoint | 17.7 ms | 0.65 | 17.6 ms | 2.8 MiB | 3.1 MiB | rows_written 20180 |
| `database.savepoint_fallback` | large | repeat everything | 144 ms | reference | 144 ms | 14.1 MiB | 17.3 MiB | rows_written 200180 |
| `database.savepoint_fallback` | large | savepoint | 94 ms | 0.65 | 94.1 ms | 14.1 MiB | 17.5 MiB | rows_written 100180 |
| `database.session_samples` | small | totals | 253 ms | reference | 16 ms | 30.2 KiB | 200.0 KiB | lock_waits_named 0, open_transactions_named 0 |
| `database.session_samples` | small | samples | 261 ms | 1.03 (see facts) | 31.1 ms | 46.7 KiB | 0 B | lock_waits_named 1, open_transactions_named 2 |
| `database.session_samples` | medium | totals | 554 ms | reference | 15.5 ms | 30.7 KiB | 368.0 KiB | lock_waits_named 0, open_transactions_named 0 |
| `database.session_samples` | medium | samples | 555 ms | 1.00 (see facts) | 41.5 ms | 46.4 KiB | 36.0 KiB | lock_waits_named 1, open_transactions_named 1 |
| `database.session_samples` | large | totals | 1.06 s | reference | 17.8 ms | 31.0 KiB | 0 B | lock_waits_named 0, open_transactions_named 0 |
| `database.session_samples` | large | samples | 1.06 s | 1.00 (see facts) | 59.2 ms | 46.4 KiB | 116.0 KiB | lock_waits_named 1, open_transactions_named 1 |
| `database.session_samples` | brief | totals | 59 ms | reference | 15.4 ms | 30.8 KiB | 0 B | lock_waits_named 0, open_transactions_named 0 |
| `database.session_samples` | brief | samples | 63.3 ms | 1.07 (see facts) | 24.5 ms | 40.7 KiB | 0 B | lock_waits_named 0, open_transactions_named 0 |
| `database.shared_listener` | small | listener each | 42.8 ms | reference | 19.4 ms | 35.1 KiB | 0 B | connections 4, wake_ups 39 |
| `database.shared_listener` | small | one hub | 42.7 ms | 1.00 (see facts) | 17.1 ms | 43.9 KiB | 92.0 KiB | connections 1, wake_ups 41 |
| `database.shared_listener` | medium | listener each | 53.8 ms | reference | 20.9 ms | 62.0 KiB | 144.0 KiB | connections 12, wake_ups 41 |
| `database.shared_listener` | medium | one hub | 54.4 ms | 1.01 (see facts) | 19.6 ms | 73.1 KiB | 48.0 KiB | connections 1, wake_ups 40 |
| `database.shared_listener` | large | listener each | 80.8 ms | reference | 26.7 ms | 125.0 KiB | 0 B | connections 30, wake_ups 40 |
| `database.shared_listener` | large | one hub | 78.2 ms | 0.97 (see facts) | 25 ms | 139.5 KiB | 0 B | connections 1, wake_ups 42 |
| `database.shared_spacing` | small | timer per process | 53.6 us | reference | 53.1 us | 5.2 KiB | 12.0 KiB | too_close 38 |
| `database.shared_spacing` | small | one row for all | 742 us | 13.84 (see facts) | 744 us | 11.9 KiB | 148.0 KiB | too_close 0 |
| `database.shared_spacing` | medium | timer per process | 474 us | reference | 476 us | 17.8 KiB | 0 B | too_close 398 |
| `database.shared_spacing` | medium | one row for all | 7.28 ms | 15.35 (see facts) | 7.28 ms | 83.2 KiB | 236.0 KiB | too_close 0 |
| `database.shared_spacing` | large | timer per process | 2.39 ms | reference | 2.4 ms | 75.7 KiB | 44.0 KiB | too_close 1998 |
| `database.shared_spacing` | large | one row for all | 36.8 ms | 15.40 (see facts) | 37.7 ms | 143.9 KiB | 288.0 KiB | too_close 0 |
| `database.short_hold` | small | held for the job | 8.21 ms | reference | 1.42 ms | 26.3 KiB | 404.0 KiB | idle_but_held 2, checkouts 6 |
| `database.short_hold` | small | held per step | 3.33 ms | 0.41 | 1.08 ms | 32.3 KiB | 420.0 KiB | idle_but_held 0, checkouts 12 |
| `database.short_hold` | medium | held for the job | 26.6 ms | reference | 4.3 ms | 115.9 KiB | 380.0 KiB | idle_but_held 4, checkouts 40 |
| `database.short_hold` | medium | held per step | 4.91 ms | 0.18 | 2.64 ms | 152.7 KiB | 412.0 KiB | idle_but_held 0, checkouts 80 |
| `database.short_hold` | large | held for the job | 52.6 ms | reference | 9.31 ms | 430.7 KiB | 684.0 KiB | idle_but_held 8, checkouts 160 |
| `database.short_hold` | large | held per step | 6.19 ms | 0.12 | 5.15 ms | 579.2 KiB | 768.0 KiB | idle_but_held 0, checkouts 320 |
| `database.side_table` | small | in the wide row | 16.3 ms | reference | 2.61 ms | 15.3 KiB | 0 B | log_bytes 774592 |
| `database.side_table` | small | side table | 16.1 ms | 0.98 | 1.99 ms | 17.4 KiB | 0 B | log_bytes 41232 |
| `database.side_table` | medium | in the wide row | 63.7 ms | reference | 35.7 ms | 445.2 KiB | 476.0 KiB | log_bytes 1.64388e+07 |
| `database.side_table` | medium | side table | 44.2 ms | 0.69 | 27.7 ms | 446.0 KiB | 412.0 KiB | log_bytes 3.65447e+06 |
| `database.side_table` | large | in the wide row | 515 ms | reference | 154 ms | 1.7 MiB | 1.9 MiB | log_bytes 6.17588e+07 |
| `database.side_table` | large | side table | 374 ms | 0.73 | 133 ms | 1.7 MiB | 1.7 MiB | log_bytes 3.289e+07 |
| `database.single_roundtrip_setup` | small | one by one | 42.2 ms | reference | 10.1 ms | 30.4 KiB | 108.0 KiB | setup_statements 14 |
| `database.single_roundtrip_setup` | small | together | 29.4 ms | 0.70 | 8.37 ms | 30.1 KiB | 0 B | setup_statements 2 |
| `database.single_roundtrip_setup` | medium | one by one | 133 ms | reference | 31.2 ms | 33.4 KiB | 200.0 KiB | setup_statements 42 |
| `database.single_roundtrip_setup` | medium | together | 90 ms | 0.67 | 25.8 ms | 33.3 KiB | 4.0 KiB | setup_statements 6 |
| `database.single_roundtrip_setup` | large | one by one | 353 ms | reference | 80 ms | 36.8 KiB | 0 B | setup_statements 105 |
| `database.single_roundtrip_setup` | large | together | 229 ms | 0.65 | 63.5 ms | 36.6 KiB | 0 B | setup_statements 15 |
| `database.single_snapshot_reads` | small | one connection each | 1.77 ms | reference | 1.82 ms | 12.4 KiB | 68.0 KiB | connections 12, disagreeing_pages 3 |
| `database.single_snapshot_reads` | small | one transaction | 1.1 ms | 0.62 (see facts) | 1.09 ms | 12.4 KiB | 56.0 KiB | connections 3, disagreeing_pages 0 |
| `database.single_snapshot_reads` | medium | one connection each | 5.12 ms | reference | 5.19 ms | 12.4 KiB | 116.0 KiB | connections 12, disagreeing_pages 3 |
| `database.single_snapshot_reads` | medium | one transaction | 4.44 ms | 0.87 (see facts) | 4.46 ms | 12.4 KiB | 80.0 KiB | connections 3, disagreeing_pages 0 |
| `database.single_snapshot_reads` | large | one connection each | 20 ms | reference | 19.8 ms | 12.4 KiB | 156.0 KiB | connections 12, disagreeing_pages 3 |
| `database.single_snapshot_reads` | large | one transaction | 18.6 ms | 0.93 (see facts) | 18.4 ms | 12.4 KiB | 128.0 KiB | connections 3, disagreeing_pages 0 |
| `database.skip_applied_setup` | small | run all again | 129 us | reference | 129 us | 12.8 KiB | 136.0 KiB | write_locks 5, statements 100 |
| `database.skip_applied_setup` | small | compare first | 183 us | 1.42 (see facts) | 186 us | 14.6 KiB | 20.0 KiB | write_locks 0, statements 0 |
| `database.skip_applied_setup` | medium | run all again | 531 us | reference | 534 us | 18.5 KiB | 4.0 KiB | write_locks 5, statements 500 |
| `database.skip_applied_setup` | medium | compare first | 641 us | 1.21 (see facts) | 639 us | 54.8 KiB | 200.0 KiB | write_locks 0, statements 0 |
| `database.skip_applied_setup` | large | run all again | 7.67 ms | reference | 7.68 ms | 59.3 KiB | 88.0 KiB | write_locks 5, statements 2000 |
| `database.skip_applied_setup` | large | compare first | 2.32 ms | 0.30 (see facts) | 2.33 ms | 207.7 KiB | 8.0 KiB | write_locks 0, statements 0 |
| `database.skip_locked_queue` | small | for update | 39.8 ms | reference | 14.8 ms | 40.4 KiB | 108.0 KiB | done 12, empty_answers 0 |
| `database.skip_locked_queue` | small | skip locked | 11.6 ms | 0.29 | 7.33 ms | 37.5 KiB | 104.0 KiB | done 12, empty_answers 0 |
| `database.skip_locked_queue` | medium | for update | 207 ms | reference | 98.6 ms | 84.5 KiB | 324.0 KiB | done 80, empty_answers 1 |
| `database.skip_locked_queue` | medium | skip locked | 64.5 ms | 0.31 | 96.6 ms | 80.7 KiB | 240.0 KiB | done 80, empty_answers 0 |
| `database.skip_locked_queue` | large | for update | 540 ms | reference | 314 ms | 164.7 KiB | 348.0 KiB | done 200, empty_answers 19 |
| `database.skip_locked_queue` | large | skip locked | 169 ms | 0.31 | 268 ms | 164.8 KiB | 324.0 KiB | done 200, empty_answers 1 |
| `database.skip_noop_update` | small | write all | 1.67 ms | reference | 1.67 ms | 99.7 KiB | 44.0 KiB | rows_written 500 |
| `database.skip_noop_update` | small | write changes | 918 us | 0.55 | 919 us | 100.6 KiB | 136.0 KiB | rows_written 33 |
| `database.skip_noop_update` | medium | write all | 15.1 ms | reference | 15.1 ms | 845.7 KiB | 1.0 MiB | rows_written 4000 |
| `database.skip_noop_update` | medium | write changes | 7.53 ms | 0.50 | 7.56 ms | 846.5 KiB | 900.0 KiB | rows_written 192 |
| `database.skip_noop_update` | large | write all | 65.8 ms | reference | 66.3 ms | 3.3 MiB | 5.1 MiB | rows_written 16000 |
| `database.skip_noop_update` | large | write changes | 33.1 ms | 0.50 | 33.7 ms | 3.3 MiB | 5.2 MiB | rows_written 813 |
| `database.skip_paused_groups` | small | walk by age | 756 us | reference | 757 us | 4.9 KiB | 96.0 KiB | vm_steps 62400 |
| `database.skip_paused_groups` | small | groups first | 222 us | 0.29 | 223 us | 4.9 KiB | 0 B | vm_steps 7200 |
| `database.skip_paused_groups` | medium | walk by age | 6.44 ms | reference | 6.46 ms | 4.9 KiB | 172.0 KiB | vm_steps 602300 |
| `database.skip_paused_groups` | medium | groups first | 521 us | 0.08 | 522 us | 4.9 KiB | 156.0 KiB | vm_steps 7200 |
| `database.skip_paused_groups` | large | walk by age | 38.2 ms | reference | 38.9 ms | 4.9 KiB | 0 B | vm_steps 3.6025e+06 |
| `database.skip_paused_groups` | large | groups first | 2.2 ms | 0.06 | 2.2 ms | 4.9 KiB | 0 B | vm_steps 7200 |
| `database.small_deletes` | small | one delete | 973 us | reference | 977 us | 2.3 KiB | 628.0 KiB | rows_in_largest_transaction 2500 |
| `database.small_deletes` | small | batches | 1.42 ms | 1.46 (see facts) | 1.42 ms | 5.5 KiB | 444.0 KiB | rows_in_largest_transaction 1000 |
| `database.small_deletes` | medium | one delete | 11.2 ms | reference | 11.4 ms | 2.3 KiB | 5.2 MiB | rows_in_largest_transaction 20000 |
| `database.small_deletes` | medium | batches | 13 ms | 1.16 (see facts) | 13.1 ms | 16.5 KiB | 2.8 MiB | rows_in_largest_transaction 1000 |
| `database.small_deletes` | large | one delete | 65.2 ms | reference | 65.7 ms | 2.3 KiB | 31.0 MiB | rows_in_largest_transaction 100000 |
| `database.small_deletes` | large | batches | 72 ms | 1.10 (see facts) | 73.5 ms | 34.7 KiB | 16.0 MiB | rows_in_largest_transaction 1000 |
| `database.small_side_first` | small | ask every parent | 272 us | reference | 271 us | 25.0 KiB | 84.0 KiB | vm_steps 12300 |
| `database.small_side_first` | small | start from children | 45.7 us | 0.17 | 45.7 us | 25.2 KiB | 0 B | vm_steps 1200 |
| `database.small_side_first` | medium | ask every parent | 1.92 ms | reference | 1.91 ms | 25.1 KiB | 4.0 KiB | vm_steps 90300 |
| `database.small_side_first` | medium | start from children | 47.6 us | 0.02 | 47.8 us | 25.2 KiB | 0 B | vm_steps 1200 |
| `database.small_side_first` | large | ask every parent | 10.3 ms | reference | 10.5 ms | 25.2 KiB | 160.0 KiB | vm_steps 450300 |
| `database.small_side_first` | large | start from children | 48.5 us | 0.00 | 48.7 us | 25.3 KiB | 160.0 KiB | vm_steps 1200 |
| `database.split_counts` | small | one pass | 388 us | reference | 387 us | 2.4 KiB | 0 B | vm_steps 52000 |
| `database.split_counts` | small | a count each | 45.3 us | 0.12 | 45.6 us | 2.5 KiB | 112.0 KiB | vm_steps 7000 |
| `database.split_counts` | medium | one pass | 2.01 ms | reference | 2.02 ms | 2.5 KiB | 8.0 KiB | vm_steps 260000 |
| `database.split_counts` | medium | a count each | 200 us | 0.10 | 205 us | 2.6 KiB | 0 B | vm_steps 38000 |
| `database.split_counts` | large | one pass | 9.54 ms | reference | 9.76 ms | 2.5 KiB | 72.0 KiB | vm_steps 1.042e+06 |
| `database.split_counts` | large | a count each | 777 us | 0.08 | 777 us | 2.6 KiB | 0 B | vm_steps 152000 |
| `database.split_or` | small | or | 244 us | reference | 246 us | 11.7 KiB | 64.0 KiB | vm_steps 8200 |
| `database.split_or` | small | two lookups merged | 21.6 us | 0.09 | 22 us | 12.2 KiB | 0 B | vm_steps 400 |
| `database.split_or` | medium | or | 1.63 ms | reference | 1.64 ms | 11.8 KiB | 216.0 KiB | vm_steps 42700 |
| `database.split_or` | medium | two lookups merged | 21.4 us | 0.01 | 21.7 us | 12.2 KiB | 4.0 KiB | vm_steps 400 |
| `database.split_or` | large | or | 6.84 ms | reference | 7.06 ms | 11.7 KiB | 0 B | vm_steps 158100 |
| `database.split_or` | large | two lookups merged | 22.1 us | 0.00 | 22.3 us | 12.2 KiB | 48.0 KiB | vm_steps 400 |
| `database.statement_setting` | small | set and reset | 16.4 ms | reference | 2.67 ms | 8.8 KiB | 0 B | changed_outside 4 |
| `database.statement_setting` | small | for the block | 19.6 ms | 1.20 (see facts) | 2.71 ms | 8.5 KiB | 0 B | changed_outside 0 |
| `database.statement_setting` | medium | set and reset | 84.6 ms | reference | 12.9 ms | 15.1 KiB | 244.0 KiB | changed_outside 20 |
| `database.statement_setting` | medium | for the block | 99.4 ms | 1.17 (see facts) | 13.7 ms | 14.0 KiB | 232.0 KiB | changed_outside 0 |
| `database.statement_setting` | large | set and reset | 243 ms | reference | 37 ms | 28.4 KiB | 0 B | changed_outside 60 |
| `database.statement_setting` | large | for the block | 296 ms | 1.22 (see facts) | 41.3 ms | 26.9 KiB | 88.0 KiB | changed_outside 0 |
| `database.status_on_change` | small | every tick | 797 us | reference | 799 us | 20.1 KiB | 12.0 KiB | writes 300 |
| `database.status_on_change` | small | on change | 147 us | 0.18 (see facts) | 147 us | 7.5 KiB | 0 B | writes 12 |
| `database.status_on_change` | medium | every tick | 7.96 ms | reference | 7.98 ms | 34.7 KiB | 48.0 KiB | writes 3000 |
| `database.status_on_change` | medium | on change | 1.47 ms | 0.18 (see facts) | 1.47 ms | 34.8 KiB | 8.0 KiB | writes 120 |
| `database.status_on_change` | large | every tick | 51.8 ms | reference | 52.1 ms | 123.9 KiB | 0 B | writes 20000 |
| `database.status_on_change` | large | on change | 9.74 ms | 0.19 (see facts) | 9.77 ms | 123.6 KiB | 0 B | writes 800 |
| `database.trial_in_transaction` | small | change live, then undo | 20.2 ms | reference | 4.03 ms | 18.0 KiB | 0 B | change_seen_by_others 1 |
| `database.trial_in_transaction` | small | trial and rollback | 39.9 ms | 1.97 (see facts) | 8.56 ms | 22.6 KiB | 40.0 KiB | change_seen_by_others 0 |
| `database.trial_in_transaction` | medium | change live, then undo | 51.4 ms | reference | 4.25 ms | 18.0 KiB | 56.0 KiB | change_seen_by_others 1 |
| `database.trial_in_transaction` | medium | trial and rollback | 72.6 ms | 1.41 (see facts) | 9.01 ms | 22.6 KiB | 0 B | change_seen_by_others 0 |
| `database.trial_in_transaction` | large | change live, then undo | 144 ms | reference | 4.42 ms | 18.0 KiB | 60.0 KiB | change_seen_by_others 1 |
| `database.trial_in_transaction` | large | trial and rollback | 166 ms | 1.15 (see facts) | 9.97 ms | 23.7 KiB | 0 B | change_seen_by_others 0 |
| `database.unpack_once` | small | every term | 38.8 ms | reference | 1.45 ms | 15.3 KiB | 12.0 KiB | long_value_pages 912 |
| `database.unpack_once` | small | one copy | 13.4 ms | 0.35 | 1.13 ms | 15.3 KiB | 16.0 KiB | long_value_pages 114 |
| `database.unpack_once` | medium | every term | 131 ms | reference | 1.71 ms | 38.7 KiB | 312.0 KiB | long_value_pages 3016 |
| `database.unpack_once` | medium | one copy | 28.5 ms | 0.22 | 1.54 ms | 38.7 KiB | 28.0 KiB | long_value_pages 377 |
| `database.unpack_once` | large | every term | 332 ms | reference | 2.05 ms | 62.1 KiB | 0 B | long_value_pages 9584 |
| `database.unpack_once` | large | one copy | 66.5 ms | 0.20 | 1.79 ms | 62.1 KiB | 12.0 KiB | long_value_pages 1198 |
| `database.unpack_once` | short values | every term | 10.9 ms | reference | 1.57 ms | 62.1 KiB | 0 B | long_value_pages 0 |
| `database.unpack_once` | short values | one copy | 10.9 ms | 1.00 | 1.64 ms | 62.1 KiB | 0 B | long_value_pages 0 |
| `database.unused_index` | small | keep all | 10.6 ms | reference | 518 us | 4.3 KiB | 228.0 KiB | indexes 6 |
| `database.unused_index` | small | drop unused | 4.7 ms | 0.44 | 430 us | 4.7 KiB | 0 B | indexes 1 |
| `database.unused_index` | medium | keep all | 78.4 ms | reference | 823 us | 4.3 KiB | 436.0 KiB | indexes 6 |
| `database.unused_index` | medium | drop unused | 19 ms | 0.24 | 646 us | 4.7 KiB | 44.0 KiB | indexes 1 |
| `database.unused_index` | large | keep all | 497 ms | reference | 1.04 ms | 4.3 KiB | 100.0 KiB | indexes 6 |
| `database.unused_index` | large | drop unused | 100 ms | 0.20 | 841 us | 4.7 KiB | 0 B | indexes 1 |
| `database.warm_minimum` | small | on demand | 3.47 ms | reference | 3.48 ms | 28.3 KiB | 156.0 KiB | first_burst_s 0.43, later_bursts_s 0.4, idle_connection_s 300, opened 6 |
| `database.warm_minimum` | small | all warm | 3.83 ms | 1.11 (see facts) | 3.85 ms | 80.3 KiB | 80.0 KiB | first_burst_s 0.4, later_bursts_s 0.4, idle_connection_s 2068, opened 40 |
| `database.warm_minimum` | medium | on demand | 25.4 ms | reference | 25.4 ms | 37.0 KiB | 128.0 KiB | first_burst_s 0.43, later_bursts_s 0.4, idle_connection_s 2400, opened 6 |
| `database.warm_minimum` | medium | all warm | 25.7 ms | 1.01 (see facts) | 25.7 ms | 80.3 KiB | 180.0 KiB | first_burst_s 0.4, later_bursts_s 0.4, idle_connection_s 16544, opened 40 |
| `database.warm_minimum` | large | on demand | 94.9 ms | reference | 95.2 ms | 64.0 KiB | 0 B | first_burst_s 0.43, later_bursts_s 0.4, idle_connection_s 9000, opened 6 |
| `database.warm_minimum` | large | all warm | 94.4 ms | 1.00 (see facts) | 94.9 ms | 80.3 KiB | 160.0 KiB | first_burst_s 0.4, later_bursts_s 0.4, idle_connection_s 62040, opened 40 |
| `documents.archive_guard` | small | extractall | 6.86 ms | reference | 6.87 ms | 258.9 KiB | 144.0 KiB | hostile_bytes 2e+06 |
| `documents.archive_guard` | small | guarded | 1.51 ms | 0.22 (see facts) | 1.53 ms | 76.0 KiB | 272.0 KiB | hostile_bytes 0 |
| `documents.archive_guard` | medium | extractall | 54.8 ms | reference | 55.2 ms | 957.1 KiB | 112.0 KiB | hostile_bytes 2e+07 |
| `documents.archive_guard` | medium | guarded | 6.73 ms | 0.12 (see facts) | 6.71 ms | 687.3 KiB | 184.0 KiB | hostile_bytes 0 |
| `documents.archive_guard` | large | extractall | 158 ms | reference | 159 ms | 2.3 MiB | 156.0 KiB | hostile_bytes 6e+07 |
| `documents.archive_guard` | large | guarded | 14.5 ms | 0.09 (see facts) | 14.4 ms | 2.0 MiB | 172.0 KiB | hostile_bytes 0 |
| `documents.broken_unit_stop` | small | read to the end | 189 us | reference | 187 us | 46.4 KiB | 0 B | characters_read 6660, broken 0 |
| `documents.broken_unit_stop` | small | stop at the broken unit | 3.57 ms | 18.87 (see facts) | 3.53 ms | 32.5 KiB | 76.0 KiB | characters_read 4764, broken 1 |
| `documents.broken_unit_stop` | medium | read to the end | 1.03 ms | reference | 1.01 ms | 236.0 KiB | 228.0 KiB | characters_read 34186, broken 0 |
| `documents.broken_unit_stop` | medium | stop at the broken unit | 16 ms | 15.50 (see facts) | 16.5 ms | 151.5 KiB | 232.0 KiB | characters_read 22163, broken 1 |
| `documents.broken_unit_stop` | large | read to the end | 5.21 ms | reference | 5.29 ms | 1.2 MiB | 764.0 KiB | characters_read 173982, broken 0 |
| `documents.broken_unit_stop` | large | stop at the broken unit | 80.7 ms | 15.51 (see facts) | 80.3 ms | 775.1 KiB | 336.0 KiB | characters_read 110733, broken 1 |
| `documents.bulk_text` | small | one call per character | 3.58 ms | reference | 3.57 ms | 28.2 KiB | 160.0 KiB | characters 4686 |
| `documents.bulk_text` | small | one call per page | 1.23 ms | 0.34 | 1.23 ms | 21.4 KiB | 0 B | characters 4686 |
| `documents.bulk_text` | medium | one call per character | 35.4 ms | reference | 35.6 ms | 70.5 KiB | 732.0 KiB | characters 46862 |
| `documents.bulk_text` | medium | one call per page | 11.8 ms | 0.33 | 11.8 ms | 112.7 KiB | 1.0 MiB | characters 46862 |
| `documents.bulk_text` | large | one call per character | 107 ms | reference | 108 ms | 161.8 KiB | 1.1 MiB | characters 139936 |
| `documents.bulk_text` | large | one call per page | 35.7 ms | 0.33 | 35.8 ms | 298.0 KiB | 1.2 MiB | characters 139936 |
| `documents.carry_facts` | small | write, then read again | 1.91 ms | reference | 1.91 ms | 196.7 KiB | 244.0 KiB | rows 500, bytes 61624 |
| `documents.carry_facts` | small | facts from the writer | 1.4 ms | 0.73 | 1.41 ms | 408.9 KiB | 176.0 KiB | rows 500, bytes 61624 |
| `documents.carry_facts` | medium | write, then read again | 18 ms | reference | 18 ms | 742.5 KiB | 564.0 KiB | rows 5000, bytes 620524 |
| `documents.carry_facts` | medium | facts from the writer | 12.5 ms | 0.69 | 12.5 ms | 943.3 KiB | 864.0 KiB | rows 5000, bytes 620524 |
| `documents.carry_facts` | large | write, then read again | 89.6 ms | reference | 89.8 ms | 3.1 MiB | 3.0 MiB | rows 25000, bytes 3.11851e+06 |
| `documents.carry_facts` | large | facts from the writer | 59.2 ms | 0.66 | 59.4 ms | 952.6 KiB | 596.0 KiB | rows 25000, bytes 3.11851e+06 |
| `documents.close_handles` | small | left to the collector | 4.29 ms | reference | 4.31 ms | 380.0 KiB | 0 B | open_pages 4 |
| `documents.close_handles` | small | closed in scopes | 4.36 ms | 1.02 (see facts) | 4.38 ms | 377.7 KiB | 24.0 KiB | open_pages 1 |
| `documents.close_handles` | medium | left to the collector | 47.4 ms | reference | 47.5 ms | 393.1 KiB | 3.2 MiB | open_pages 16 |
| `documents.close_handles` | medium | closed in scopes | 45.7 ms | 0.96 (see facts) | 45.6 ms | 379.2 KiB | 0 B | open_pages 1 |
| `documents.close_handles` | large | left to the collector | 166 ms | reference | 167 ms | 441.6 KiB | 10.3 MiB | open_pages 60 |
| `documents.close_handles` | large | closed in scopes | 168 ms | 1.01 (see facts) | 168 ms | 384.7 KiB | 0 B | open_pages 1 |
| `documents.crop_region` | small | whole page, then cut | 4.27 ms | reference | 4.28 ms | 653.8 KiB | 0 B | region_bytes 73761 |
| `documents.crop_region` | small | region only | 2.52 ms | 0.59 | 2.52 ms | 158.8 KiB | 0 B | region_bytes 73761 |
| `documents.crop_region` | medium | whole page, then cut | 20.8 ms | reference | 20.9 ms | 7.0 MiB | 7.7 MiB | region_bytes 821256 |
| `documents.crop_region` | medium | region only | 7.92 ms | 0.38 | 7.91 ms | 1.4 MiB | 1.9 MiB | region_bytes 821256 |
| `documents.crop_region` | large | whole page, then cut | 56.3 ms | reference | 56.3 ms | 28.0 MiB | 28.6 MiB | region_bytes 3.28404e+06 |
| `documents.crop_region` | large | region only | 12.4 ms | 0.22 | 12.4 ms | 5.6 MiB | 5.9 MiB | region_bytes 3.28404e+06 |
| `documents.equal_first` | small | always the matcher | 3.17 ms | reference | 3.18 ms | 11.0 KiB | 56.0 KiB | pairs 10, equal 8 |
| `documents.equal_first` | small | equality first | 819 us | 0.26 | 834 us | 10.5 KiB | 4.0 KiB | pairs 10, equal 8 |
| `documents.equal_first` | medium | always the matcher | 25.3 ms | reference | 25.4 ms | 31.7 KiB | 0 B | pairs 10, equal 8 |
| `documents.equal_first` | medium | equality first | 5.79 ms | 0.23 | 5.81 ms | 31.2 KiB | 0 B | pairs 10, equal 8 |
| `documents.equal_first` | large | always the matcher | 131 ms | reference | 132 ms | 66.2 KiB | 60.0 KiB | pairs 10, equal 8 |
| `documents.equal_first` | large | equality first | 41.1 ms | 0.31 | 41.2 ms | 65.6 KiB | 64.0 KiB | pairs 10, equal 8 |
| `documents.incremental_blocks` | small | whole text each time | 1.83 ms | reference | 1.82 ms | 14.1 KiB | 0 B | steps 71, checked_characters 30451 |
| `documents.incremental_blocks` | small | open block only | 567 us | 0.31 | 562 us | 11.5 KiB | 0 B | steps 71, checked_characters 8623 |
| `documents.incremental_blocks` | medium | whole text each time | 20.7 ms | reference | 20.4 ms | 34.0 KiB | 32.0 KiB | steps 239, checked_characters 341372 |
| `documents.incremental_blocks` | medium | open block only | 2.11 ms | 0.10 | 2.12 ms | 28.2 KiB | 36.0 KiB | steps 239, checked_characters 32698 |
| `documents.incremental_blocks` | large | whole text each time | 110 ms | reference | 108 ms | 72.6 KiB | 132.0 KiB | steps 562, checked_characters 1.8826e+06 |
| `documents.incremental_blocks` | large | open block only | 4.64 ms | 0.04 | 4.71 ms | 63.3 KiB | 52.0 KiB | steps 562, checked_characters 75357 |
| `documents.joined_fragments` | small | layer as it is | 854 ns | reference | 869 ns | 376 B | 0 B | torn_places_left 394, word_borders_lost 0 |
| `documents.joined_fragments` | small | single letters | 424 us | 496.22 (see facts) | 424 us | 19.7 KiB | 104.0 KiB | torn_places_left 359, word_borders_lost 5 |
| `documents.joined_fragments` | small | with a witness | 9.21 ms | 10776.30 (see facts) | 9.24 ms | 153.2 KiB | 40.0 KiB | torn_places_left 33, word_borders_lost 0 |
| `documents.joined_fragments` | medium | layer as it is | 2.79 us | reference | 2.75 us | 632 B | 128.0 KiB | torn_places_left 3078, word_borders_lost 0 |
| `documents.joined_fragments` | medium | single letters | 3.22 ms | 1154.56 (see facts) | 3.21 ms | 131.9 KiB | 36.0 KiB | torn_places_left 2812, word_borders_lost 23 |
| `documents.joined_fragments` | medium | with a witness | 72.2 ms | 25896.27 (see facts) | 72.5 ms | 284.7 KiB | 216.0 KiB | torn_places_left 355, word_borders_lost 0 |
| `documents.joined_fragments` | large | layer as it is | 11.9 us | reference | 12 us | 1.9 KiB | 144.0 KiB | torn_places_left 14788, word_borders_lost 0 |
| `documents.joined_fragments` | large | single letters | 16 ms | 1343.19 (see facts) | 15.8 ms | 677.5 KiB | 0 B | torn_places_left 13444, word_borders_lost 85 |
| `documents.joined_fragments` | large | with a witness | 364 ms | 30616.32 (see facts) | 363 ms | 847.3 KiB | 184.0 KiB | torn_places_left 1782, word_borders_lost 4 |
| `documents.joined_fragments` | undamaged | layer as it is | 2.79 us | reference | 2.78 us | 632 B | 32.0 KiB | torn_places_left 0, word_borders_lost 0 |
| `documents.joined_fragments` | undamaged | single letters | 2.74 ms | 982.55 (see facts) | 2.76 ms | 1.8 KiB | 0 B | torn_places_left 0, word_borders_lost 0 |
| `documents.joined_fragments` | undamaged | with a witness | 47.9 ms | 17183.91 (see facts) | 47.9 ms | 251.3 KiB | 96.0 KiB | torn_places_left 0, word_borders_lost 0 |
| `documents.native_channel_order` | small | render BGR, convert | 7.97 ms | reference | 8.19 ms | 3.5 MiB | 3.8 MiB | pixel_bytes 2.17971e+06 |
| `documents.native_channel_order` | small | render RGB | 6.91 ms | 0.87 | 6.94 ms | 2.1 MiB | 2.8 MiB | pixel_bytes 2.17971e+06 |
| `documents.native_channel_order` | medium | render BGR, convert | 42.6 ms | reference | 42.6 ms | 31.2 MiB | 37.7 MiB | pixel_bytes 1.95858e+07 |
| `documents.native_channel_order` | medium | render RGB | 26.7 ms | 0.63 | 26.8 ms | 18.7 MiB | 21.1 MiB | pixel_bytes 1.95858e+07 |
| `documents.native_channel_order` | large | render BGR, convert | 124 ms | reference | 123 ms | 88.5 MiB | 101.9 MiB | pixel_bytes 6.95946e+07 |
| `documents.native_channel_order` | large | render RGB | 73.7 ms | 0.59 | 73.8 ms | 66.4 MiB | 69.2 MiB | pixel_bytes 6.95946e+07 |
| `documents.open_once` | small | open per attempt | 6.12 ms | reference | 6.18 ms | 907.9 KiB | 1.8 MiB | opens 6 |
| `documents.open_once` | small | open once | 5.13 ms | 0.84 | 5.13 ms | 610.9 KiB | 1.6 MiB | opens 2 |
| `documents.open_once` | medium | open per attempt | 16.5 ms | reference | 16.9 ms | 908.4 KiB | 2.5 MiB | opens 6 |
| `documents.open_once` | medium | open once | 9.7 ms | 0.59 | 9.7 ms | 610.7 KiB | 2.1 MiB | opens 2 |
| `documents.open_once` | large | open per attempt | 44.1 ms | reference | 44.1 ms | 907.9 KiB | 0 B | opens 6 |
| `documents.open_once` | large | open once | 21.9 ms | 0.50 | 21.9 ms | 610.9 KiB | 0 B | opens 2 |
| `documents.page_window` | small | all pages first | 5.23 ms | reference | 5.26 ms | 744.0 KiB | 0 B | peak_images 5 |
| `documents.page_window` | small | window of 1 | 6.12 ms | 1.17 (see facts) | 5.73 ms | 396.6 KiB | 156.0 KiB | peak_images 1 |
| `documents.page_window` | small | window of 3 | 4.11 ms | 0.79 (see facts) | 4.54 ms | 575.7 KiB | 0 B | peak_images 3 |
| `documents.page_window` | medium | all pages first | 133 ms | reference | 136 ms | 17.8 MiB | 17.3 MiB | peak_images 12 |
| `documents.page_window` | medium | window of 1 | 131 ms | 0.99 (see facts) | 130 ms | 3.3 MiB | 3.6 MiB | peak_images 1 |
| `documents.page_window` | medium | window of 3 | 104 ms | 0.78 (see facts) | 129 ms | 6.1 MiB | 6.4 MiB | peak_images 3 |
| `documents.page_window` | large | all pages first | 156 ms | reference | 157 ms | 20.7 MiB | 20.2 MiB | peak_images 14 |
| `documents.page_window` | large | window of 1 | 153 ms | 0.98 (see facts) | 151 ms | 3.3 MiB | 4.3 MiB | peak_images 1 |
| `documents.page_window` | large | window of 3 | 122 ms | 0.78 (see facts) | 152 ms | 6.1 MiB | 6.9 MiB | peak_images 3 |
| `documents.render_on_need` | small | render every page | 10.3 ms | reference | 10.2 ms | 767.3 KiB | 3.5 MiB | pages 5, rendered 5 |
| `documents.render_on_need` | small | render if needed | 6.48 ms | 0.63 | 6.4 ms | 397.8 KiB | 2.2 MiB | pages 5, rendered 2 |
| `documents.render_on_need` | medium | render every page | 28.7 ms | reference | 28.8 ms | 805.3 KiB | 8.7 MiB | pages 15, rendered 15 |
| `documents.render_on_need` | medium | render if needed | 20.1 ms | 0.70 | 19.9 ms | 434.2 KiB | 4.7 MiB | pages 15, rendered 6 |
| `documents.render_on_need` | large | render every page | 95.3 ms | reference | 95.2 ms | 925.0 KiB | 24.4 MiB | pages 50, rendered 50 |
| `documents.render_on_need` | large | render if needed | 63.2 ms | 0.66 | 63.2 ms | 547.8 KiB | 9.2 MiB | pages 50, rendered 20 |
| `documents.repetition_stop` | small | read to the end | 269 us | reference | 265 us | 73.5 KiB | 88.0 KiB | characters_read 12000, loops 0 |
| `documents.repetition_stop` | small | stop at the loop | 2.92 ms | 10.86 (see facts) | 2.89 ms | 75.3 KiB | 64.0 KiB | characters_read 9010, loops 1 |
| `documents.repetition_stop` | medium | read to the end | 1.47 ms | reference | 1.47 ms | 363.5 KiB | 40.0 KiB | characters_read 60000, loops 0 |
| `documents.repetition_stop` | medium | stop at the loop | 16.7 ms | 11.33 (see facts) | 16.7 ms | 340.8 KiB | 208.0 KiB | characters_read 43455, loops 1 |
| `documents.repetition_stop` | large | read to the end | 7.37 ms | reference | 7.29 ms | 1.8 MiB | 1.2 MiB | characters_read 300000, loops 0 |
| `documents.repetition_stop` | large | stop at the loop | 89.9 ms | 12.21 (see facts) | 90.2 ms | 1.6 MiB | 1.2 MiB | characters_read 215395, loops 1 |
| `documents.resume_on_remainder` | small | all again | 8.37 ms | reference | 8.39 ms | 31.9 KiB | 4.0 KiB | runs 16, pages_processed 320 |
| `documents.resume_on_remainder` | small | the rest only | 3.68 ms | 0.44 | 3.69 ms | 30.5 KiB | 0 B | runs 13, pages_processed 139 |
| `documents.resume_on_remainder` | medium | all again | 55.3 ms | reference | 55.4 ms | 97.7 KiB | 124.0 KiB | runs 35, pages_processed 2100 |
| `documents.resume_on_remainder` | medium | the rest only | 27.1 ms | 0.49 | 27.2 ms | 93.6 KiB | 24.0 KiB | runs 23, pages_processed 1019 |
| `documents.resume_on_remainder` | large | all again | 168 ms | reference | 168 ms | 284.8 KiB | 332.0 KiB | runs 40, pages_processed 6400 |
| `documents.resume_on_remainder` | large | the rest only | 108 ms | 0.64 | 110 ms | 284.5 KiB | 184.0 KiB | runs 35, pages_processed 4066 |
| `documents.substring_similarity` | small | the matcher | 3.54 ms | reference | 3.65 ms | 14.4 KiB | 0 B | pairs 3 |
| `documents.substring_similarity` | small | substring search | 85.7 us | 0.02 | 85.5 us | 1.8 KiB | 52.0 KiB | pairs 3 |
| `documents.substring_similarity` | medium | the matcher | 193 ms | reference | 193 ms | 74.4 KiB | 108.0 KiB | pairs 3 |
| `documents.substring_similarity` | medium | substring search | 1.73 ms | 0.01 | 1.73 ms | 5.1 KiB | 196.0 KiB | pairs 3 |
| `documents.substring_similarity` | large | the matcher | 1.27 s | reference | 1.28 s | 148.2 KiB | 84.0 KiB | pairs 3 |
| `documents.substring_similarity` | large | substring search | 6.35 ms | 0.00 | 6.29 ms | 9.1 KiB | 212.0 KiB | pairs 3 |
| `documents.substring_similarity` | unrelated | the matcher | 4.58 ms | reference | 4.47 ms | 711.1 KiB | 496.0 KiB | pairs 1 |
| `documents.substring_similarity` | unrelated | substring search | 10 ms | 2.19 | 9.88 ms | 1.1 KiB | 0 B | pairs 1 |
| `documents.text_once` | small | extract per check | 5.49 ms | reference | 5.49 ms | 37.6 KiB | 160.0 KiB | extractions 8 |
| `documents.text_once` | small | extract once | 1.89 ms | 0.35 | 1.9 ms | 38.6 KiB | 8.0 KiB | extractions 2 |
| `documents.text_once` | medium | extract per check | 19.6 ms | reference | 19.6 ms | 61.2 KiB | 0 B | extractions 40 |
| `documents.text_once` | medium | extract once | 6.24 ms | 0.32 | 6.25 ms | 75.2 KiB | 8.0 KiB | extractions 10 |
| `documents.text_once` | large | extract per check | 102 ms | reference | 102 ms | 138.6 KiB | 1.3 MiB | extractions 160 |
| `documents.text_once` | large | extract once | 30.2 ms | 0.30 | 30.2 ms | 229.2 KiB | 1.5 MiB | extractions 40 |
| `documents.unexplained_ink` | small | whole pages | 41.2 ms | reference | 41.7 ms | 11.9 MiB | 12.9 MiB | pages 3, pixels_sent 6.01188e+06 |
| `documents.unexplained_ink` | small | unexplained regions | 139 ms | 3.37 (see facts) | 141 ms | 6.3 MiB | 8.9 MiB | pages 3, pixels_sent 1.9468e+06 |
| `documents.unexplained_ink` | medium | whole pages | 136 ms | reference | 141 ms | 11.9 MiB | 12.7 MiB | pages 10, pixels_sent 2.00396e+07 |
| `documents.unexplained_ink` | medium | unexplained regions | 386 ms | 2.84 (see facts) | 409 ms | 6.4 MiB | 8.5 MiB | pages 10, pixels_sent 3.88745e+06 |
| `documents.unexplained_ink` | large | whole pages | 470 ms | reference | 472 ms | 11.9 MiB | 12.3 MiB | pages 30, pixels_sent 6.01188e+07 |
| `documents.unexplained_ink` | large | unexplained regions | 1.33 s | 2.83 (see facts) | 1.32 s | 6.5 MiB | 8.6 MiB | pages 30, pixels_sent 1.16847e+07 |
| `documents.unexplained_ink` | scans | whole pages | 87.9 ms | reference | 89.6 ms | 11.9 MiB | 12.0 MiB | pages 5, pixels_sent 1.00198e+07 |
| `documents.unexplained_ink` | scans | unexplained regions | 550 ms | 6.25 (see facts) | 548 ms | 2.3 MiB | 2.3 MiB | pages 5, pixels_sent 4.82861e+06 |
| `imaging.adaptive_filter` | small | always none | 4.22 ms | reference | 4.23 ms | 334.4 KiB | 132.0 KiB | text_bytes 2077, photo_bytes 37504, gradient_bytes 656, total_bytes 40237 |
| `imaging.adaptive_filter` | small | always up | 4.96 ms | 1.17 (see facts) | 4.98 ms | 331.8 KiB | 144.0 KiB | text_bytes 2935, photo_bytes 32838, gradient_bytes 444, total_bytes 36217 |
| `imaging.adaptive_filter` | small | chosen | 9.06 ms | 2.15 (see facts) | 9.25 ms | 599.3 KiB | 396.0 KiB | text_bytes 2077, photo_bytes 32838, gradient_bytes 444, total_bytes 35359 |
| `imaging.adaptive_filter` | medium | always none | 31.6 ms | reference | 31.6 ms | 759.1 KiB | 516.0 KiB | text_bytes 14331, photo_bytes 253541, gradient_bytes 2256, total_bytes 270128 |
| `imaging.adaptive_filter` | medium | always up | 40.5 ms | 1.28 (see facts) | 40.8 ms | 691.6 KiB | 316.0 KiB | text_bytes 20640, photo_bytes 228091, gradient_bytes 1629, total_bytes 250360 |
| `imaging.adaptive_filter` | medium | chosen | 46.5 ms | 1.47 (see facts) | 46.7 ms | 810.0 KiB | 500.0 KiB | text_bytes 14331, photo_bytes 228091, gradient_bytes 1629, total_bytes 244051 |
| `imaging.adaptive_filter` | large | always none | 113 ms | reference | 113 ms | 2.0 MiB | 1.3 MiB | text_bytes 52900, photo_bytes 952653, gradient_bytes 5851, total_bytes 1.0114e+06 |
| `imaging.adaptive_filter` | large | always up | 157 ms | 1.39 (see facts) | 157 ms | 1.8 MiB | 1.0 MiB | text_bytes 74613, photo_bytes 870726, gradient_bytes 8340, total_bytes 953679 |
| `imaging.adaptive_filter` | large | chosen | 162 ms | 1.44 (see facts) | 166 ms | 1.8 MiB | 1.3 MiB | text_bytes 52900, photo_bytes 870726, gradient_bytes 8340, total_bytes 931966 |
| `imaging.channel_order` | small | image object | 55.9 us | reference | 56 us | 207.9 KiB | 212.0 KiB | - |
| `imaging.channel_order` | small | loop | 2.68 ms | 47.88 | 2.7 ms | 133.3 KiB | 252.0 KiB | - |
| `imaging.channel_order` | small | slices | 66.6 us | 1.19 | 66.4 us | 134.5 KiB | 0 B | - |
| `imaging.channel_order` | medium | image object | 1.77 ms | reference | 1.77 ms | 3.2 MiB | 3.5 MiB | - |
| `imaging.channel_order` | medium | loop | 42.9 ms | 24.30 | 43.2 ms | 2.1 MiB | 2.1 MiB | - |
| `imaging.channel_order` | medium | slices | 842 us | 0.48 | 854 us | 2.1 MiB | 1.9 MiB | - |
| `imaging.channel_order` | large | image object | 6.83 ms | reference | 6.82 ms | 11.3 MiB | 11.6 MiB | - |
| `imaging.channel_order` | large | loop | 150 ms | 22.01 | 150 ms | 7.2 MiB | 6.9 MiB | - |
| `imaging.channel_order` | large | slices | 2.88 ms | 0.42 | 2.87 ms | 7.2 MiB | 7.0 MiB | - |
| `imaging.check_before_decode` | small | decode, then check | 4.01 ms | reference | 4.01 ms | 60.1 KiB | 0 B | refused 2 |
| `imaging.check_before_decode` | small | library's open only | 97.2 us | 0.02 | 97.3 us | 5.8 KiB | 180.0 KiB | refused 2 |
| `imaging.check_before_decode` | small | header only | 26.7 us | 0.01 | 26.8 us | 1.7 KiB | 0 B | refused 2 |
| `imaging.check_before_decode` | medium | decode, then check | 31.8 ms | reference | 32.4 ms | 133.3 KiB | 164.0 KiB | refused 2 |
| `imaging.check_before_decode` | medium | library's open only | 96.5 us | 0.00 | 97 us | 5.9 KiB | 0 B | refused 2 |
| `imaging.check_before_decode` | medium | header only | 104 us | 0.00 | 104 us | 1.9 KiB | 4.0 KiB | refused 2 |
| `imaging.check_before_decode` | large | decode, then check | 224 ms | reference | 225 ms | 134.1 KiB | 0 B | refused 2 |
| `imaging.check_before_decode` | large | library's open only | 95.4 us | 0.00 | 95.6 us | 6.0 KiB | 0 B | refused 2 |
| `imaging.check_before_decode` | large | header only | 560 us | 0.00 | 563 us | 1.9 KiB | 8.0 KiB | refused 2 |
| `imaging.compression_level` | small | level 9 | 7.78 ms | reference | 7.8 ms | 341.5 KiB | 84.0 KiB | text_level 9, text_bytes 514, scan_level 9, scan_bytes 6581, photo_level 9, photo_bytes 9101 |
| `imaging.compression_level` | small | chosen | 6.47 ms | 0.83 | 6.51 ms | 342.1 KiB | 204.0 KiB | text_level 6, text_bytes 557, scan_level 1, scan_bytes 6633, photo_level 3, photo_bytes 9026 |
| `imaging.compression_level` | small | chosen, thrifty | 7.42 ms | 0.95 | 7.44 ms | 342.1 KiB | 0 B | text_level 6, text_bytes 557, scan_level 9, scan_bytes 6581, photo_level 9, photo_bytes 9101 |
| `imaging.compression_level` | medium | level 9 | 83.9 ms | reference | 85.4 ms | 524.6 KiB | 276.0 KiB | text_level 9, text_bytes 2255, scan_level 9, scan_bytes 33765, photo_level 9, photo_bytes 43352 |
| `imaging.compression_level` | medium | chosen | 23.5 ms | 0.28 | 23.4 ms | 529.6 KiB | 64.0 KiB | text_level 6, text_bytes 2489, scan_level 1, scan_bytes 34621, photo_level 3, photo_bytes 42051 |
| `imaging.compression_level` | medium | chosen, thrifty | 23.8 ms | 0.28 | 23.9 ms | 529.6 KiB | 260.0 KiB | text_level 6, text_bytes 2489, scan_level 1, scan_bytes 34621, photo_level 3, photo_bytes 42051 |
| `imaging.compression_level` | large | level 9 | 193 ms | reference | 194 ms | 789.2 KiB | 372.0 KiB | text_level 9, text_bytes 4481, scan_level 9, scan_bytes 71104, photo_level 9, photo_bytes 89048 |
| `imaging.compression_level` | large | chosen | 38.9 ms | 0.20 | 38.8 ms | 800.8 KiB | 668.0 KiB | text_level 6, text_bytes 5004, scan_level 1, scan_bytes 73638, photo_level 1, photo_bytes 89343 |
| `imaging.compression_level` | large | chosen, thrifty | 44.9 ms | 0.23 | 45 ms | 775.8 KiB | 672.0 KiB | text_level 6, text_bytes 5004, scan_level 1, scan_bytes 73638, photo_level 3, photo_bytes 85926 |
| `imaging.direct_png` | small | pillow, level 1 | 17.4 ms | reference | 17.5 ms | 348.8 KiB | 8.4 MiB | text_bytes 14906, scan_bytes 129184, photo_bytes 129338 |
| `imaging.direct_png` | small | direct, level 1 | 7.56 ms | 0.43 | 7.57 ms | 551.8 KiB | 164.0 KiB | text_bytes 13068, scan_bytes 116635, photo_bytes 140246 |
| `imaging.direct_png` | small | direct up, level 1 | 9.18 ms | 0.53 | 9.2 ms | 567.1 KiB | 500.0 KiB | text_bytes 16899, scan_bytes 138731, photo_bytes 131055 |
| `imaging.direct_png` | small | pillow, level 6 | 51.4 ms | 2.95 | 52.1 ms | 325.2 KiB | 8.3 MiB | text_bytes 9901, scan_bytes 114434, photo_bytes 110067 |
| `imaging.direct_png` | small | direct, level 6 | 40 ms | 2.30 | 40 ms | 542.7 KiB | 376.0 KiB | text_bytes 7896, scan_bytes 113102, photo_bytes 139736 |
| `imaging.direct_png` | medium | pillow, level 1 | 492 ms | reference | 493 ms | 7.5 MiB | 18.1 MiB | text_bytes 403644, scan_bytes 3.61203e+06, photo_bytes 3.63229e+06 |
| `imaging.direct_png` | medium | direct, level 1 | 197 ms | 0.40 | 198 ms | 10.5 MiB | 5.9 MiB | text_bytes 347754, scan_bytes 3.25146e+06, photo_bytes 3.65759e+06 |
| `imaging.direct_png` | medium | direct up, level 1 | 232 ms | 0.47 | 233 ms | 11.2 MiB | 5.9 MiB | text_bytes 457492, scan_bytes 3.89032e+06, photo_bytes 3.63745e+06 |
| `imaging.direct_png` | medium | pillow, level 6 | 1.57 s | 3.18 | 1.57 s | 6.5 MiB | 17.2 MiB | text_bytes 252309, scan_bytes 3.20464e+06, photo_bytes 3.09077e+06 |
| `imaging.direct_png` | medium | direct, level 6 | 1.14 s | 2.32 | 1.16 s | 10.5 MiB | 5.8 MiB | text_bytes 206958, scan_bytes 3.16456e+06, photo_bytes 3.72834e+06 |
| `imaging.direct_png` | large | pillow, level 1 | 1.97 s | reference | 1.97 s | 29.3 MiB | 56.7 MiB | text_bytes 1.62222e+06, scan_bytes 1.44004e+07, photo_bytes 1.45077e+07 |
| `imaging.direct_png` | large | direct, level 1 | 757 ms | 0.38 | 755 ms | 40.9 MiB | 19.1 MiB | text_bytes 1.38384e+06, scan_bytes 1.29368e+07, photo_bytes 1.41995e+07 |
| `imaging.direct_png` | large | direct up, level 1 | 897 ms | 0.45 | 896 ms | 44.2 MiB | 21.3 MiB | text_bytes 1.80339e+06, scan_bytes 1.54497e+07, photo_bytes 1.4523e+07 |
| `imaging.direct_png` | large | pillow, level 6 | 6.49 s | 3.29 | 6.49 s | 25.5 MiB | 53.0 MiB | text_bytes 1.00433e+06, scan_bytes 1.27132e+07, photo_bytes 1.2342e+07 |
| `imaging.direct_png` | large | direct, level 6 | 4.69 s | 2.38 | 4.69 s | 40.9 MiB | 18.9 MiB | text_bytes 820656, scan_bytes 1.2397e+07, photo_bytes 1.4702e+07 |
| `imaging.encode_pool` | small | inline | 16.6 ms | reference | 16.6 ms | 186.0 KiB | 1.0 MiB | peak_raw_images 2 |
| `imaging.encode_pool` | small | pool without a limit | 6.6 ms | 0.40 | 18.6 ms | 555.6 KiB | 6.1 MiB | peak_raw_images 8 |
| `imaging.encode_pool` | small | bounded pool | 6.65 ms | 0.40 | 18.6 ms | 491.3 KiB | 6.2 MiB | peak_raw_images 5 |
| `imaging.encode_pool` | medium | inline | 418 ms | reference | 417 ms | 2.1 MiB | 1.4 MiB | peak_raw_images 2 |
| `imaging.encode_pool` | medium | pool without a limit | 113 ms | 0.27 | 423 ms | 5.6 MiB | 11.7 MiB | peak_raw_images 24 |
| `imaging.encode_pool` | medium | bounded pool | 112 ms | 0.27 | 422 ms | 3.0 MiB | 8.3 MiB | peak_raw_images 6 |
| `imaging.encode_pool` | large | inline | 726 ms | reference | 727 ms | 3.8 MiB | 4.6 MiB | peak_raw_images 2 |
| `imaging.encode_pool` | large | pool without a limit | 200 ms | 0.28 | 738 ms | 9.2 MiB | 16.5 MiB | peak_raw_images 18 |
| `imaging.encode_pool` | large | bounded pool | 198 ms | 0.27 | 736 ms | 5.2 MiB | 13.3 MiB | peak_raw_images 6 |
| `imaging.no_extra_optimize` | small | optimize=True | 9.68 ms | reference | 9.92 ms | 84.4 KiB | 408.0 KiB | text_bytes 1649, scan_bytes 16380, photo_bytes 15643 |
| `imaging.no_extra_optimize` | small | level 6 | 5.4 ms | 0.56 | 5.47 ms | 84.6 KiB | 420.0 KiB | text_bytes 1778, scan_bytes 16380, photo_bytes 15643 |
| `imaging.no_extra_optimize` | small | level 3 | 3.09 ms | 0.32 | 3.09 ms | 87.3 KiB | 332.0 KiB | text_bytes 2266, scan_bytes 18689, photo_bytes 18540 |
| `imaging.no_extra_optimize` | medium | optimize=True | 93.1 ms | reference | 93.5 ms | 323.5 KiB | 236.0 KiB | text_bytes 9078, scan_bytes 114434, photo_bytes 107754 |
| `imaging.no_extra_optimize` | medium | level 6 | 51.9 ms | 0.56 | 52.1 ms | 324.3 KiB | 244.0 KiB | text_bytes 9901, scan_bytes 114434, photo_bytes 110067 |
| `imaging.no_extra_optimize` | medium | level 3 | 24.4 ms | 0.26 | 24.5 ms | 340.0 KiB | 240.0 KiB | text_bytes 12525, scan_bytes 127933, photo_bytes 127083 |
| `imaging.no_extra_optimize` | large | optimize=True | 292 ms | reference | 295 ms | 769.3 KiB | 4.0 KiB | text_bytes 25305, scan_bytes 333448, photo_bytes 310475 |
| `imaging.no_extra_optimize` | large | level 6 | 159 ms | 0.54 | 159 ms | 772.0 KiB | 0 B | text_bytes 27707, scan_bytes 333840, photo_bytes 319197 |
| `imaging.no_extra_optimize` | large | level 3 | 73 ms | 0.25 | 73.6 ms | 887.5 KiB | 0 B | text_bytes 35438, scan_bytes 370705, photo_bytes 366363 |
| `imaging.pixel_key` | small | hash of the file | 379 us | reference | 387 us | 1.8 KiB | 0 B | files 12, repeats_found 0 |
| `imaging.pixel_key` | small | hash of the pixels | 5.57 ms | 14.68 | 5.58 ms | 181.6 KiB | 132.0 KiB | files 12, repeats_found 8 |
| `imaging.pixel_key` | medium | hash of the file | 6.63 ms | reference | 6.66 ms | 1.8 KiB | 76.0 KiB | files 12, repeats_found 0 |
| `imaging.pixel_key` | medium | hash of the pixels | 79.1 ms | 11.93 | 79.3 ms | 3.1 MiB | 16.0 KiB | files 12, repeats_found 8 |
| `imaging.pixel_key` | large | hash of the file | 16.2 ms | reference | 16.3 ms | 1.8 KiB | 88.0 KiB | files 12, repeats_found 0 |
| `imaging.pixel_key` | large | hash of the pixels | 184 ms | 11.35 | 187 ms | 7.5 MiB | 360.0 KiB | files 12, repeats_found 8 |
| `imaging.skip_conversion` | small | always convert | 4.87 ms | reference | 4.99 ms | 2.5 KiB | 5.7 MiB | new_images 12 |
| `imaging.skip_conversion` | small | only if needed | 380 us | 0.08 | 379 us | 924 B | 4.0 KiB | new_images 1 |
| `imaging.skip_conversion` | medium | always convert | 22.5 ms | reference | 22.5 ms | 2.5 KiB | 20.8 MiB | new_images 12 |
| `imaging.skip_conversion` | medium | only if needed | 1.5 ms | 0.07 | 1.48 ms | 924 B | 156.0 KiB | new_images 1 |
| `imaging.skip_conversion` | large | always convert | 94.6 ms | reference | 96.6 ms | 2.5 KiB | 83.2 MiB | new_images 12 |
| `imaging.skip_conversion` | large | only if needed | 6.08 ms | 0.06 | 6.08 ms | 924 B | 4.0 KiB | new_images 1 |
| `imaging.thumbnail_draft` | small | full decode | 6.52 ms | reference | 6.52 ms | 83.0 KiB | 0 B | preview_width 60 |
| `imaging.thumbnail_draft` | small | reduced decode | 2.84 ms | 0.44 | 2.85 ms | 83.3 KiB | 4.0 KiB | preview_width 60 |
| `imaging.thumbnail_draft` | medium | full decode | 77.6 ms | reference | 78.3 ms | 134.0 KiB | 316.0 KiB | preview_width 141 |
| `imaging.thumbnail_draft` | medium | reduced decode | 31.3 ms | 0.40 | 31.9 ms | 134.3 KiB | 0 B | preview_width 141 |
| `imaging.thumbnail_draft` | large | full decode | 108 ms | reference | 108 ms | 134.0 KiB | 0 B | preview_width 240 |
| `imaging.thumbnail_draft` | large | reduced decode | 42.7 ms | 0.40 | 42.9 ms | 134.3 KiB | 0 B | preview_width 240 |
| `indexing.affected_only` | small | all jobs | 3.53 ms | reference | 3.6 ms | 35.1 KiB | 4.0 KiB | jobs_run 220 |
| `indexing.affected_only` | small | affected jobs | 1.66 ms | 0.47 | 1.67 ms | 26.8 KiB | 156.0 KiB | jobs_run 49 |
| `indexing.affected_only` | medium | all jobs | 56.3 ms | reference | 53.1 ms | 193.6 KiB | 0 B | jobs_run 1600 |
| `indexing.affected_only` | medium | affected jobs | 10.1 ms | 0.18 | 11.3 ms | 131.4 KiB | 108.0 KiB | jobs_run 130 |
| `indexing.affected_only` | large | all jobs | 178 ms | reference | 179 ms | 571.8 KiB | 396.0 KiB | jobs_run 4800 |
| `indexing.affected_only` | large | affected jobs | 28.1 ms | 0.16 | 27.9 ms | 380.4 KiB | 500.0 KiB | jobs_run 343 |
| `indexing.block_max_topk` | small | score every match | 1.86 ms | reference | 1.94 ms | 217.8 KiB | 128.0 KiB | documents_scored 4402 |
| `indexing.block_max_topk` | small | blocks of 32 | 2.04 ms | 1.09 | 2.04 ms | 24.8 KiB | 0 B | documents_scored 3241 |
| `indexing.block_max_topk` | small | blocks of 128 | 1.42 ms | 0.76 | 1.42 ms | 21.0 KiB | 0 B | documents_scored 4188 |
| `indexing.block_max_topk` | medium | score every match | 25.5 ms | reference | 26 ms | 1.7 MiB | 1.7 MiB | documents_scored 36637 |
| `indexing.block_max_topk` | medium | blocks of 32 | 6.58 ms | 0.26 | 6.76 ms | 45.0 KiB | 0 B | documents_scored 14608 |
| `indexing.block_max_topk` | medium | blocks of 128 | 8.98 ms | 0.35 | 9.25 ms | 27.4 KiB | 0 B | documents_scored 33313 |
| `indexing.block_max_topk` | large | score every match | 26.6 ms | reference | 26.2 ms | 2.6 MiB | 3.2 MiB | documents_scored 33372 |
| `indexing.block_max_topk` | large | blocks of 32 | 11.3 ms | 0.42 | 11.5 ms | 75.4 KiB | 48.0 KiB | documents_scored 13664 |
| `indexing.block_max_topk` | large | blocks of 128 | 11.2 ms | 0.42 | 11.5 ms | 29.6 KiB | 104.0 KiB | documents_scored 31583 |
| `indexing.bound_cascade` | small | compare all | 9.2 ms | reference | 9.24 ms | 11.2 KiB | 0 B | exact_comparisons 375 |
| `indexing.bound_cascade` | small | bounds first | 1.46 ms | 0.16 | 1.45 ms | 93.9 KiB | 132.0 KiB | exact_comparisons 11 |
| `indexing.bound_cascade` | medium | compare all | 44.7 ms | reference | 43.8 ms | 11.5 KiB | 0 B | exact_comparisons 1950 |
| `indexing.bound_cascade` | medium | bounds first | 4.18 ms | 0.09 | 4.16 ms | 193.6 KiB | 0 B | exact_comparisons 10 |
| `indexing.bound_cascade` | large | compare all | 109 ms | reference | 111 ms | 12.6 KiB | 0 B | exact_comparisons 5250 |
| `indexing.bound_cascade` | large | bounds first | 6.45 ms | 0.06 | 6.4 ms | 292.2 KiB | 0 B | exact_comparisons 19 |
| `indexing.boundary_ties` | small | cut at k | 7.84 us | reference | 7.89 us | 3.8 KiB | 0 B | different_answers 8, rows_read 200 |
| `indexing.boundary_ties` | small | order everything | 3.34 ms | 425.84 (see facts) | 3.34 ms | 191.0 KiB | 240.0 KiB | different_answers 1, rows_read 16000 |
| `indexing.boundary_ties` | small | read on through the tie | 140 us | 17.91 (see facts) | 140 us | 12.1 KiB | 20.0 KiB | different_answers 1, rows_read 304 |
| `indexing.boundary_ties` | medium | cut at k | 7.8 us | reference | 7.81 us | 3.8 KiB | 44.0 KiB | different_answers 8, rows_read 200 |
| `indexing.boundary_ties` | medium | order everything | 42.4 ms | 5439.63 (see facts) | 42.9 ms | 1.4 MiB | 1.3 MiB | different_answers 1, rows_read 120000 |
| `indexing.boundary_ties` | medium | read on through the tie | 268 us | 34.41 (see facts) | 275 us | 18.8 KiB | 76.0 KiB | different_answers 1, rows_read 552 |
| `indexing.boundary_ties` | large | cut at k | 7.99 us | reference | 8.01 us | 3.8 KiB | 0 B | different_answers 8, rows_read 200 |
| `indexing.boundary_ties` | large | order everything | 250 ms | 31243.30 (see facts) | 250 ms | 5.5 MiB | 5.0 MiB | different_answers 1, rows_read 480000 |
| `indexing.boundary_ties` | large | read on through the tie | 1.5 ms | 187.37 (see facts) | 1.51 ms | 76.1 KiB | 160.0 KiB | different_answers 1, rows_read 2520 |
| `indexing.bounded_mismatch` | small | count all | 1.33 ms | reference | 1.32 ms | 1.9 KiB | 4.0 KiB | within_the_limit 17 |
| `indexing.bounded_mismatch` | small | stop when decided | 233 us | 0.18 | 232 us | 2.0 KiB | 0 B | within_the_limit 17 |
| `indexing.bounded_mismatch` | medium | count all | 32.8 ms | reference | 32.9 ms | 41.1 KiB | 0 B | within_the_limit 461 |
| `indexing.bounded_mismatch` | medium | stop when decided | 5.84 ms | 0.18 | 5.86 ms | 41.3 KiB | 60.0 KiB | within_the_limit 461 |
| `indexing.bounded_mismatch` | large | count all | 127 ms | reference | 126 ms | 169.2 KiB | 52.0 KiB | within_the_limit 1778 |
| `indexing.bounded_mismatch` | large | stop when decided | 22.3 ms | 0.18 | 22.4 ms | 169.4 KiB | 52.0 KiB | within_the_limit 1778 |
| `indexing.bounded_mismatch` | near_copies | count all | 32.7 ms | reference | 32.5 ms | 41.1 KiB | 80.0 KiB | within_the_limit 4499 |
| `indexing.bounded_mismatch` | near_copies | stop when decided | 30.4 ms | 0.93 | 30.4 ms | 41.3 KiB | 20.0 KiB | within_the_limit 4499 |
| `indexing.calibrated_gate` | small | always | 5.65 ms | reference | 5.66 ms | 3.8 KiB | 0 B | stage_runs 80, useful_missed 0 |
| `indexing.calibrated_gate` | small | calibrated gate | 3.02 ms | 0.53 | 3.02 ms | 4.2 KiB | 0 B | stage_runs 42, useful_missed 1 |
| `indexing.calibrated_gate` | medium | always | 141 ms | reference | 141 ms | 52.0 KiB | 48.0 KiB | stage_runs 2000, useful_missed 0 |
| `indexing.calibrated_gate` | medium | calibrated gate | 62.4 ms | 0.44 | 62.5 ms | 50.9 KiB | 52.0 KiB | stage_runs 863, useful_missed 28 |
| `indexing.calibrated_gate` | large | always | 356 ms | reference | 359 ms | 128.2 KiB | 0 B | stage_runs 5000, useful_missed 0 |
| `indexing.calibrated_gate` | large | calibrated gate | 156 ms | 0.44 | 157 ms | 123.4 KiB | 128.0 KiB | stage_runs 2150, useful_missed 93 |
| `indexing.cap_probe` | small | score, then count | 3.31 ms | reference | 3.31 ms | 30.0 KiB | 0 B | scored 386, overflowed 2 |
| `indexing.cap_probe` | small | one key too many | 51.4 us | 0.02 | 51.4 us | 10.4 KiB | 0 B | scored 5, overflowed 2 |
| `indexing.cap_probe` | medium | score, then count | 17.2 ms | reference | 17.3 ms | 133.6 KiB | 52.0 KiB | scored 2252, overflowed 2 |
| `indexing.cap_probe` | medium | one key too many | 107 us | 0.01 | 107 us | 11.4 KiB | 0 B | scored 12, overflowed 2 |
| `indexing.cap_probe` | large | score, then count | 51.1 ms | reference | 51.4 ms | 424.8 KiB | 400.0 KiB | scored 7570, overflowed 2 |
| `indexing.cap_probe` | large | one key too many | 260 us | 0.01 | 259 us | 14.0 KiB | 8.0 KiB | scored 31, overflowed 2 |
| `indexing.collapse_duplicates` | small | best k | 456 us | reference | 466 us | 65.5 KiB | 0 B | places_used 100, different_texts 60, sources_known 100 |
| `indexing.collapse_duplicates` | small | k different texts | 3.9 ms | 8.54 (see facts) | 3.91 ms | 82.7 KiB | 64.0 KiB | places_used 100, different_texts 100, sources_known 209 |
| `indexing.collapse_duplicates` | medium | best k | 4.46 ms | reference | 4.48 ms | 384.6 KiB | 308.0 KiB | places_used 1000, different_texts 483, sources_known 1000 |
| `indexing.collapse_duplicates` | medium | k different texts | 70.3 ms | 15.77 (see facts) | 70.4 ms | 748.5 KiB | 1012.0 KiB | places_used 1000, different_texts 1000, sources_known 2196 |
| `indexing.collapse_duplicates` | large | best k | 9.25 ms | reference | 9.32 ms | 753.7 KiB | 416.0 KiB | places_used 2000, different_texts 986, sources_known 2000 |
| `indexing.collapse_duplicates` | large | k different texts | 268 ms | 28.91 (see facts) | 269 ms | 1.4 MiB | 1.8 MiB | places_used 2000, different_texts 2000, sources_known 4339 |
| `indexing.corpus_spelling` | small | read the texts | 10.4 ms | reference | 10.2 ms | 10.9 KiB | 76.0 KiB | words_restored 2 |
| `indexing.corpus_spelling` | small | map of spellings | 22.2 ms | 2.14 | 22.5 ms | 1.8 MiB | 1.8 MiB | words_restored 2 |
| `indexing.corpus_spelling` | medium | read the texts | 268 ms | reference | 269 ms | 18.7 KiB | 0 B | words_restored 25 |
| `indexing.corpus_spelling` | medium | map of spellings | 56.5 ms | 0.21 | 56.4 ms | 3.8 MiB | 3.9 MiB | words_restored 25 |
| `indexing.corpus_spelling` | large | read the texts | 1.03 s | reference | 1.02 s | 28.4 KiB | 44.0 KiB | words_restored 51 |
| `indexing.corpus_spelling` | large | map of spellings | 114 ms | 0.11 | 112 ms | 7.0 MiB | 7.5 MiB | words_restored 51 |
| `indexing.decode_once` | small | decode for each term | 5.85 ms | reference | 5.86 ms | 27.6 KiB | 0 B | decodes 120 |
| `indexing.decode_once` | small | decode once | 917 us | 0.16 | 915 us | 43.4 KiB | 12.0 KiB | decodes 15 |
| `indexing.decode_once` | medium | decode for each term | 38.9 ms | reference | 39 ms | 34.2 KiB | 0 B | decodes 800 |
| `indexing.decode_once` | medium | decode once | 6.36 ms | 0.16 | 6.39 ms | 49.8 KiB | 12.0 KiB | decodes 100 |
| `indexing.decode_once` | large | decode for each term | 100 ms | reference | 101 ms | 45.6 KiB | 44.0 KiB | decodes 2000 |
| `indexing.decode_once` | large | decode once | 16 ms | 0.16 | 16 ms | 61.2 KiB | 8.0 KiB | decodes 250 |
| `indexing.deletion_index` | small | scan | 2.48 ms | reference | 2.48 ms | 2.2 KiB | 0 B | words_found 26 |
| `indexing.deletion_index` | small | index, built each time | 3.02 ms | 1.22 | 2.98 ms | 1.2 MiB | 716.0 KiB | words_found 26 |
| `indexing.deletion_index` | small | index, kept | 77.4 us | 0.03 | 75.9 us | 3.1 KiB | 0 B | words_found 26 |
| `indexing.deletion_index` | medium | scan | 26 ms | reference | 25.5 ms | 2.5 KiB | 4.0 KiB | words_found 60 |
| `indexing.deletion_index` | medium | index, built each time | 38.7 ms | 1.49 | 39.3 ms | 11.0 MiB | 11.6 MiB | words_found 60 |
| `indexing.deletion_index` | medium | index, kept | 105 us | 0.00 | 106 us | 3.6 KiB | 0 B | words_found 60 |
| `indexing.deletion_index` | large | scan | 75.4 ms | reference | 74.8 ms | 2.8 KiB | 0 B | words_found 94 |
| `indexing.deletion_index` | large | index, built each time | 192 ms | 2.55 | 192 ms | 33.6 MiB | 37.5 MiB | words_found 94 |
| `indexing.deletion_index` | large | index, kept | 169 us | 0.00 | 167 us | 5.9 KiB | 0 B | words_found 94 |
| `indexing.distinct_first` | small | every occurrence | 4.25 ms | reference | 4.24 ms | 115.5 KiB | 132.0 KiB | different_results 793 |
| `indexing.distinct_first` | small | different values only | 896 us | 0.21 | 895 us | 115.8 KiB | 120.0 KiB | different_results 793 |
| `indexing.distinct_first` | medium | every occurrence | 41.4 ms | reference | 41.4 ms | 208.7 KiB | 148.0 KiB | different_results 1384 |
| `indexing.distinct_first` | medium | different values only | 3.18 ms | 0.08 | 3.16 ms | 209.0 KiB | 0 B | different_results 1384 |
| `indexing.distinct_first` | large | every occurrence | 125 ms | reference | 125 ms | 211.3 KiB | 148.0 KiB | different_results 1392 |
| `indexing.distinct_first` | large | different values only | 6.58 ms | 0.05 | 6.61 ms | 211.5 KiB | 76.0 KiB | different_results 1392 |
| `indexing.distinct_first` | all_different | every occurrence | 23.8 ms | reference | 24 ms | 2.7 MiB | 3.1 MiB | different_results 20000 |
| `indexing.distinct_first` | all_different | different values only | 24.6 ms | 1.03 | 24.5 ms | 2.7 MiB | 3.1 MiB | different_results 20000 |
| `indexing.empty_match_pattern` | small | every part optional | 2.08 ms | reference | 2.09 ms | 133.0 KiB | 0 B | substitutions 6494, characters_left 6446 |
| `indexing.empty_match_pattern` | small | at least one part | 41.7 us | 0.02 | 42.1 us | 28.4 KiB | 16.0 KiB | substitutions 47, characters_left 6446 |
| `indexing.empty_match_pattern` | medium | every part optional | 17.8 ms | reference | 17.8 ms | 1.3 MiB | 1.0 MiB | substitutions 57337, characters_left 56871 |
| `indexing.empty_match_pattern` | medium | at least one part | 403 us | 0.02 | 403 us | 254.8 KiB | 4.0 KiB | substitutions 465, characters_left 56871 |
| `indexing.empty_match_pattern` | large | every part optional | 110 ms | reference | 110 ms | 8.4 MiB | 7.0 MiB | substitutions 336719, characters_left 334310 |
| `indexing.empty_match_pattern` | large | at least one part | 2.54 ms | 0.02 | 2.54 ms | 1.4 MiB | 620.0 KiB | substitutions 2408, characters_left 334310 |
| `indexing.exclusion_filter` | small | always include | 906 us | reference | 907 us | 438.6 KiB | 376.0 KiB | sent_bytes 48056 |
| `indexing.exclusion_filter` | small | the shorter list | 287 us | 0.32 | 286 us | 144.8 KiB | 92.0 KiB | sent_bytes 536 |
| `indexing.exclusion_filter` | medium | always include | 10.3 ms | reference | 10.4 ms | 5.9 MiB | 6.5 MiB | sent_bytes 480056 |
| `indexing.exclusion_filter` | medium | the shorter list | 1.89 ms | 0.18 | 1.83 ms | 2.0 MiB | 1.6 MiB | sent_bytes 536 |
| `indexing.exclusion_filter` | large | always include | 45.5 ms | reference | 45.5 ms | 16.9 MiB | 19.5 MiB | sent_bytes 2.40006e+06 |
| `indexing.exclusion_filter` | large | the shorter list | 9.86 ms | 0.22 | 9.82 ms | 8.0 MiB | 7.3 MiB | sent_bytes 536 |
| `indexing.extra_candidates` | small | two searches | 3.07 ms | reference | 3.12 ms | 42.4 KiB | 40.0 KiB | wanted_found 6, full_scans 12, candidates_scored 360 |
| `indexing.extra_candidates` | small | one extra list | 1.62 ms | 0.53 | 1.61 ms | 41.0 KiB | 76.0 KiB | wanted_found 6, full_scans 6, candidates_scored 180 |
| `indexing.extra_candidates` | medium | two searches | 51.1 ms | reference | 51 ms | 282.7 KiB | 164.0 KiB | wanted_found 20, full_scans 40, candidates_scored 1200 |
| `indexing.extra_candidates` | medium | one extra list | 25.4 ms | 0.50 | 25.4 ms | 280.7 KiB | 0 B | wanted_found 20, full_scans 20, candidates_scored 600 |
| `indexing.extra_candidates` | large | two searches | 314 ms | reference | 314 ms | 1.1 MiB | 0 B | wanted_found 30, full_scans 60, candidates_scored 1800 |
| `indexing.extra_candidates` | large | one extra list | 157 ms | 0.50 | 158 ms | 1.1 MiB | 40.0 KiB | wanted_found 30, full_scans 30, candidates_scored 900 |
| `indexing.forward_replace` | small | start over | 1.36 ms | reference | 1.37 ms | 25.7 KiB | 0 B | repairs 104 |
| `indexing.forward_replace` | small | go on behind | 75.8 us | 0.06 | 75.6 us | 23.8 KiB | 76.0 KiB | repairs 104 |
| `indexing.forward_replace` | medium | start over | 6.76 ms | reference | 6.8 ms | 56.6 KiB | 72.0 KiB | repairs 230 |
| `indexing.forward_replace` | medium | go on behind | 169 us | 0.03 | 170 us | 51.4 KiB | 0 B | repairs 230 |
| `indexing.forward_replace` | large | start over | 27.1 ms | reference | 27.5 ms | 109.9 KiB | 104.0 KiB | repairs 474 |
| `indexing.forward_replace` | large | go on behind | 348 us | 0.01 | 348 us | 99.5 KiB | 4.0 KiB | repairs 474 |
| `indexing.guaranteed_share_per_source` | small | weighted merge | 1.3 ms | reference | 1.3 ms | 25.3 KiB | 0 B | answers_in_pool 33, queries 50 |
| `indexing.guaranteed_share_per_source` | small | with a floor | 2.79 ms | 2.14 (see facts) | 2.81 ms | 31.9 KiB | 12.0 KiB | answers_in_pool 50, queries 50 |
| `indexing.guaranteed_share_per_source` | medium | weighted merge | 7.97 ms | reference | 7.98 ms | 27.3 KiB | 4.0 KiB | answers_in_pool 205, queries 300 |
| `indexing.guaranteed_share_per_source` | medium | with a floor | 16.8 ms | 2.11 (see facts) | 16.9 ms | 35.6 KiB | 40.0 KiB | answers_in_pool 300, queries 300 |
| `indexing.guaranteed_share_per_source` | large | weighted merge | 53.8 ms | reference | 54.2 ms | 40.7 KiB | 92.0 KiB | answers_in_pool 1307, queries 2000 |
| `indexing.guaranteed_share_per_source` | large | with a floor | 113 ms | 2.11 (see facts) | 113 ms | 48.9 KiB | 0 B | answers_in_pool 2000, queries 2000 |
| `indexing.hash_index` | small | scan | 1.2 ms | reference | 1.21 ms | 6.2 KiB | 120.0 KiB | records_found 225 |
| `indexing.hash_index` | small | index, built each time | 198 us | 0.17 | 199 us | 152.8 KiB | 0 B | records_found 225 |
| `indexing.hash_index` | small | index, kept | 13.2 us | 0.01 | 13.2 us | 6.2 KiB | 8.0 KiB | records_found 225 |
| `indexing.hash_index` | medium | scan | 14.6 ms | reference | 14.6 ms | 6.3 KiB | 24.0 KiB | records_found 235 |
| `indexing.hash_index` | medium | index, built each time | 3.35 ms | 0.23 | 3.33 ms | 1.4 MiB | 800.0 KiB | records_found 235 |
| `indexing.hash_index` | medium | index, kept | 16.6 us | 0.00 | 16.5 us | 6.3 KiB | 0 B | records_found 235 |
| `indexing.hash_index` | large | scan | 70.1 ms | reference | 73.3 ms | 6.2 KiB | 0 B | records_found 225 |
| `indexing.hash_index` | large | index, built each time | 22.2 ms | 0.32 | 22.7 ms | 8.6 MiB | 6.1 MiB | records_found 225 |
| `indexing.hash_index` | large | index, kept | 16.6 us | 0.00 | 16.5 us | 6.2 KiB | 0 B | records_found 225 |
| `indexing.incremental_pairing` | small | compare with all | 4.02 ms | reference | 4.03 ms | 15.6 KiB | 0 B | compared 19900, pairs 20 |
| `indexing.incremental_pairing` | small | key: a word | 999 us | 0.25 | 998 us | 228.1 KiB | 276.0 KiB | compared 839, pairs 20 |
| `indexing.incremental_pairing` | small | key: two words | 2.16 ms | 0.54 | 2.16 ms | 1.3 MiB | 972.0 KiB | compared 35, pairs 20 |
| `indexing.incremental_pairing` | medium | compare with all | 25.5 ms | reference | 25.6 ms | 33.9 KiB | 68.0 KiB | compared 124750, pairs 51 |
| `indexing.incremental_pairing` | medium | key: a word | 3.42 ms | 0.13 | 3.42 ms | 516.7 KiB | 448.0 KiB | compared 3873, pairs 51 |
| `indexing.incremental_pairing` | medium | key: two words | 5.97 ms | 0.23 | 5.98 ms | 3.3 MiB | 2.8 MiB | compared 97, pairs 51 |
| `indexing.incremental_pairing` | large | compare with all | 101 ms | reference | 102 ms | 74.7 KiB | 20.0 KiB | compared 499500, pairs 101 |
| `indexing.incremental_pairing` | large | key: a word | 9.33 ms | 0.09 | 9.37 ms | 1001.9 KiB | 924.0 KiB | compared 13523, pairs 101 |
| `indexing.incremental_pairing` | large | key: two words | 12.1 ms | 0.12 | 12.2 ms | 6.2 MiB | 5.7 MiB | compared 251, pairs 101 |
| `indexing.local_retokenize` | small | everything again | 5.73 ms | reference | 5.71 ms | 141.8 KiB | 64.0 KiB | tokens 581 |
| `indexing.local_retokenize` | small | around the edit | 427 us | 0.07 | 429 us | 119.5 KiB | 64.0 KiB | tokens 581 |
| `indexing.local_retokenize` | medium | everything again | 36.1 ms | reference | 36.1 ms | 820.3 KiB | 728.0 KiB | tokens 3335 |
| `indexing.local_retokenize` | medium | around the edit | 2.48 ms | 0.07 | 2.49 ms | 869.8 KiB | 824.0 KiB | tokens 3335 |
| `indexing.local_retokenize` | large | everything again | 120 ms | reference | 120 ms | 2.7 MiB | 3.9 MiB | tokens 11089 |
| `indexing.local_retokenize` | large | around the edit | 5.25 ms | 0.04 | 5.34 ms | 1.7 MiB | 1.5 MiB | tokens 11089 |
| `indexing.merge_then_final` | small | each part, then all | 2.24 ms | reference | 2.26 ms | 14.1 KiB | 0 B | final_items 783 |
| `indexing.merge_then_final` | small | merge, then once | 1.49 ms | 0.67 | 1.5 ms | 25.1 KiB | 8.0 KiB | final_items 490 |
| `indexing.merge_then_final` | medium | each part, then all | 30.5 ms | reference | 30.6 ms | 37.1 KiB | 0 B | final_items 5522 |
| `indexing.merge_then_final` | medium | merge, then once | 24.5 ms | 0.80 | 24.5 ms | 53.2 KiB | 0 B | final_items 4208 |
| `indexing.merge_then_final` | large | each part, then all | 182 ms | reference | 182 ms | 74.0 KiB | 4.0 KiB | final_items 16701 |
| `indexing.merge_then_final` | large | merge, then once | 153 ms | 0.84 | 154 ms | 92.8 KiB | 8.0 KiB | final_items 13713 |
| `indexing.new_items_only` | small | whole pool | 4.5 ms | reference | 4.63 ms | 16.9 KiB | 0 B | items_scored 70 |
| `indexing.new_items_only` | small | new items only | 1.63 ms | 0.36 | 1.65 ms | 12.4 KiB | 0 B | items_scored 25 |
| `indexing.new_items_only` | medium | whole pool | 23.1 ms | reference | 23.2 ms | 42.6 KiB | 76.0 KiB | items_scored 350 |
| `indexing.new_items_only` | medium | new items only | 8.37 ms | 0.36 | 8.38 ms | 38.2 KiB | 0 B | items_scored 125 |
| `indexing.new_items_only` | large | whole pool | 96.4 ms | reference | 96.2 ms | 156.5 KiB | 44.0 KiB | items_scored 1400 |
| `indexing.new_items_only` | large | new items only | 34.7 ms | 0.36 | 34.8 ms | 139.9 KiB | 32.0 KiB | items_scored 500 |
| `indexing.normalized_change_key` | small | digest of bytes | 10.8 ms | reference | 10.9 ms | 13.1 KiB | 92.0 KiB | reprocessed 20 |
| `indexing.normalized_change_key` | small | digest of content | 7.03 ms | 0.65 | 7.07 ms | 13.9 KiB | 40.0 KiB | reprocessed 3 |
| `indexing.normalized_change_key` | medium | digest of bytes | 54.1 ms | reference | 54.2 ms | 18.9 KiB | 156.0 KiB | reprocessed 100 |
| `indexing.normalized_change_key` | medium | digest of content | 35.4 ms | 0.65 | 35.5 ms | 19.8 KiB | 60.0 KiB | reprocessed 16 |
| `indexing.normalized_change_key` | large | digest of bytes | 164 ms | reference | 164 ms | 33.4 KiB | 212.0 KiB | reprocessed 300 |
| `indexing.normalized_change_key` | large | digest of content | 106 ms | 0.65 | 106 ms | 34.2 KiB | 288.0 KiB | reprocessed 40 |
| `indexing.partitioned_search` | small | rank all, then filter | 1.81 ms | reference | 1.82 ms | 217.4 KiB | 252.0 KiB | - |
| `indexing.partitioned_search` | small | common part and own items | 1.11 ms | 0.61 | 1.12 ms | 81.7 KiB | 224.0 KiB | - |
| `indexing.partitioned_search` | medium | rank all, then filter | 12.4 ms | reference | 12.3 ms | 1012.6 KiB | 1.1 MiB | - |
| `indexing.partitioned_search` | medium | common part and own items | 5.3 ms | 0.43 | 5.29 ms | 290.7 KiB | 536.0 KiB | - |
| `indexing.partitioned_search` | large | rank all, then filter | 65.5 ms | reference | 67 ms | 4.0 MiB | 4.8 MiB | - |
| `indexing.partitioned_search` | large | common part and own items | 26.4 ms | 0.40 | 26.5 ms | 1.1 MiB | 1.8 MiB | - |
| `indexing.positional_windows` | small | every window | 7.87 ms | reference | 7.87 ms | 1.6 KiB | 4.0 KiB | windows_found 7 |
| `indexing.positional_windows` | small | windows sharing a rare word | 187 us | 0.02 | 188 us | 48.4 KiB | 96.0 KiB | windows_found 7 |
| `indexing.positional_windows` | medium | every window | 37.7 ms | reference | 38.5 ms | 1.8 KiB | 0 B | windows_found 9 |
| `indexing.positional_windows` | medium | windows sharing a rare word | 855 us | 0.02 | 856 us | 171.1 KiB | 240.0 KiB | windows_found 9 |
| `indexing.positional_windows` | large | every window | 150 ms | reference | 151 ms | 3.7 KiB | 0 B | windows_found 26 |
| `indexing.positional_windows` | large | windows sharing a rare word | 2.79 ms | 0.02 | 2.79 ms | 503.6 KiB | 428.0 KiB | windows_found 26 |
| `indexing.predicate_order` | small | as written | 4.41 ms | reference | 4.41 ms | 2.7 KiB | 52.0 KiB | note_searches 500 |
| `indexing.predicate_order` | small | adaptive chain | 318 us | 0.07 | 318 us | 3.1 KiB | 72.0 KiB | note_searches 26 |
| `indexing.predicate_order` | small | order from a sample | 567 us | 0.13 | 569 us | 3.4 KiB | 60.0 KiB | note_searches 39 |
| `indexing.predicate_order` | medium | as written | 24.4 ms | reference | 24.5 ms | 2.9 KiB | 0 B | note_searches 3000 |
| `indexing.predicate_order` | medium | adaptive chain | 1.06 ms | 0.04 | 1.06 ms | 3.4 KiB | 0 B | note_searches 77 |
| `indexing.predicate_order` | medium | order from a sample | 1.69 ms | 0.07 | 1.69 ms | 3.6 KiB | 100.0 KiB | note_searches 71 |
| `indexing.predicate_order` | large | as written | 79.5 ms | reference | 79.9 ms | 3.6 KiB | 48.0 KiB | note_searches 10000 |
| `indexing.predicate_order` | large | adaptive chain | 3.29 ms | 0.04 | 3.3 ms | 4.0 KiB | 48.0 KiB | note_searches 226 |
| `indexing.predicate_order` | large | order from a sample | 5.13 ms | 0.06 | 5.15 ms | 4.3 KiB | 64.0 KiB | note_searches 165 |
| `indexing.prepared_query` | small | each pair from scratch | 8.18 ms | reference | 8.15 ms | 64.6 KiB | 80.0 KiB | - |
| `indexing.prepared_query` | small | query prepared | 3.54 ms | 0.43 | 3.55 ms | 64.9 KiB | 136.0 KiB | - |
| `indexing.prepared_query` | small | query and texts prepared | 827 us | 0.10 | 826 us | 62.8 KiB | 64.0 KiB | - |
| `indexing.prepared_query` | medium | each pair from scratch | 41.3 ms | reference | 41.4 ms | 310.6 KiB | 348.0 KiB | - |
| `indexing.prepared_query` | medium | query prepared | 18 ms | 0.44 | 18 ms | 310.9 KiB | 344.0 KiB | - |
| `indexing.prepared_query` | medium | query and texts prepared | 4.59 ms | 0.11 | 4.61 ms | 308.9 KiB | 296.0 KiB | - |
| `indexing.prepared_query` | large | each pair from scratch | 112 ms | reference | 112 ms | 923.6 KiB | 984.0 KiB | - |
| `indexing.prepared_query` | large | query prepared | 53.6 ms | 0.48 | 53.7 ms | 923.7 KiB | 1.1 MiB | - |
| `indexing.prepared_query` | large | query and texts prepared | 13 ms | 0.12 | 13 ms | 921.7 KiB | 916.0 KiB | - |
| `indexing.rare_terms_first` | small | all terms | 1.16 ms | reference | 1.16 ms | 124.4 KiB | 112.0 KiB | recall 1, documents_scored 3366 |
| `indexing.rare_terms_first` | small | until 20 candidates | 251 us | 0.22 | 248 us | 15.9 KiB | 0 B | recall 0.57, documents_scored 351 |
| `indexing.rare_terms_first` | small | until 500 candidates | 1.71 ms | 1.47 | 1.81 ms | 88.1 KiB | 32.0 KiB | recall 1, documents_scored 3366 |
| `indexing.rare_terms_first` | medium | all terms | 8.76 ms | reference | 8.77 ms | 647.6 KiB | 680.0 KiB | recall 1, documents_scored 18112 |
| `indexing.rare_terms_first` | medium | until 20 candidates | 1.04 ms | 0.12 | 1.04 ms | 43.9 KiB | 16.0 KiB | recall 0.8, documents_scored 1864 |
| `indexing.rare_terms_first` | medium | until 500 candidates | 3.51 ms | 0.40 | 3.57 ms | 151.9 KiB | 0 B | recall 1, documents_scored 6699 |
| `indexing.rare_terms_first` | large | all terms | 68.3 ms | reference | 69.5 ms | 3.1 MiB | 2.7 MiB | recall 1, documents_scored 83454 |
| `indexing.rare_terms_first` | large | until 20 candidates | 5 ms | 0.07 | 5.29 ms | 163.8 KiB | 0 B | recall 0.86, documents_scored 7296 |
| `indexing.rare_terms_first` | large | until 500 candidates | 5.08 ms | 0.07 | 5.45 ms | 163.8 KiB | 40.0 KiB | recall 0.86, documents_scored 7296 |
| `indexing.reduced_precision_scan` | small | exact scan of the store | 1.95 ms | reference | 1.95 ms | 287.1 KiB | 0 B | recall 1, vectors_read 1200, bytes_held 0 |
| `indexing.reduced_precision_scan` | small | narrow, pool of 20 | 1.89 ms | 0.97 | 1.89 ms | 28.2 KiB | 0 B | recall 1, vectors_read 80, bytes_held 28800 |
| `indexing.reduced_precision_scan` | small | narrow, pool of 40 | 2.32 ms | 1.19 | 2.33 ms | 50.0 KiB | 0 B | recall 1, vectors_read 160, bytes_held 28800 |
| `indexing.reduced_precision_scan` | medium | exact scan of the store | 30.4 ms | reference | 30.4 ms | 1.2 MiB | 0 B | recall 1, vectors_read 8000, bytes_held 0 |
| `indexing.reduced_precision_scan` | medium | narrow, pool of 20 | 22.6 ms | 0.74 | 22.8 ms | 79.4 KiB | 4.0 KiB | recall 1, vectors_read 80, bytes_held 512000 |
| `indexing.reduced_precision_scan` | medium | narrow, pool of 40 | 23.7 ms | 0.78 | 23.8 ms | 105.8 KiB | 0 B | recall 1, vectors_read 160, bytes_held 512000 |
| `indexing.reduced_precision_scan` | large | exact scan of the store | 90.6 ms | reference | 90.7 ms | 1.3 MiB | 0 B | recall 1, vectors_read 24000, bytes_held 0 |
| `indexing.reduced_precision_scan` | large | narrow, pool of 20 | 65.4 ms | 0.72 | 65.3 ms | 209.8 KiB | 104.0 KiB | recall 1, vectors_read 80, bytes_held 1.536e+06 |
| `indexing.reduced_precision_scan` | large | narrow, pool of 40 | 66.7 ms | 0.74 | 67.1 ms | 214.7 KiB | 160.0 KiB | recall 1, vectors_read 160, bytes_held 1.536e+06 |
| `indexing.repeated_block_filter` | small | all lines | 25.5 ms | reference | 25.2 ms | 159.7 KiB | 100.0 KiB | lines_stored 643, characters_stored 21580 |
| `indexing.repeated_block_filter` | small | without furniture | 21.5 ms | 0.84 | 21 ms | 125.9 KiB | 160.0 KiB | lines_stored 343, characters_stored 17788 |
| `indexing.repeated_block_filter` | medium | all lines | 130 ms | reference | 134 ms | 776.7 KiB | 652.0 KiB | lines_stored 3897, characters_stored 131767 |
| `indexing.repeated_block_filter` | medium | without furniture | 98.5 ms | 0.76 | 107 ms | 561.2 KiB | 424.0 KiB | lines_stored 2097, characters_stored 108961 |
| `indexing.repeated_block_filter` | large | all lines | 556 ms | reference | 553 ms | 3.1 MiB | 2.6 MiB | lines_stored 16597, characters_stored 569236 |
| `indexing.repeated_block_filter` | large | without furniture | 425 ms | 0.76 | 445 ms | 2.2 MiB | 1.9 MiB | lines_stored 9097, characters_stored 473871 |
| `indexing.selectivity_choice` | small | always probe | 285 us | reference | 287 us | 3.6 KiB | 0 B | scans 0, lookups 10 |
| `indexing.selectivity_choice` | small | always scan | 1.73 ms | 6.08 | 1.73 ms | 2.3 KiB | 72.0 KiB | scans 10, lookups 10 |
| `indexing.selectivity_choice` | small | chosen by share | 47.3 us | 0.17 | 48.2 us | 5.1 KiB | 136.0 KiB | scans 2, lookups 10 |
| `indexing.selectivity_choice` | medium | always probe | 1.77 ms | reference | 1.84 ms | 4.7 KiB | 32.0 KiB | scans 0, lookups 10 |
| `indexing.selectivity_choice` | medium | always scan | 6.36 ms | 3.60 | 6.42 ms | 2.8 KiB | 0 B | scans 10, lookups 10 |
| `indexing.selectivity_choice` | medium | chosen by share | 137 us | 0.08 | 136 us | 5.7 KiB | 128.0 KiB | scans 3, lookups 10 |
| `indexing.selectivity_choice` | large | always probe | 6.95 ms | reference | 7.4 ms | 5.1 KiB | 68.0 KiB | scans 0, lookups 10 |
| `indexing.selectivity_choice` | large | always scan | 8.36 ms | 1.20 | 8.87 ms | 2.9 KiB | 44.0 KiB | scans 10, lookups 10 |
| `indexing.selectivity_choice` | large | chosen by share | 327 us | 0.05 | 329 us | 6.1 KiB | 136.0 KiB | scans 3, lookups 10 |
| `indexing.skip_unchanged` | small | process everything | 11.1 ms | reference | 10.7 ms | 383.2 KiB | 16.0 KiB | processed 50 |
| `indexing.skip_unchanged` | small | manifest, a few changed | 11.5 ms | 1.03 | 1.98 ms | 308.8 KiB | 148.0 KiB | processed 2 |
| `indexing.skip_unchanged` | small | manifest, nothing changed | 375 us | 0.03 | 365 us | 17.2 KiB | 44.0 KiB | processed 0 |
| `indexing.skip_unchanged` | medium | process everything | 51.4 ms | reference | 54.5 ms | 816.4 KiB | 0 B | processed 300 |
| `indexing.skip_unchanged` | medium | manifest, a few changed | 14.5 ms | 0.28 | 4.59 ms | 356.7 KiB | 120.0 KiB | processed 7 |
| `indexing.skip_unchanged` | medium | manifest, nothing changed | 1.47 ms | 0.03 | 1.52 ms | 83.2 KiB | 0 B | processed 0 |
| `indexing.skip_unchanged` | large | process everything | 181 ms | reference | 185 ms | 2.0 MiB | 0 B | processed 1000 |
| `indexing.skip_unchanged` | large | manifest, a few changed | 20.5 ms | 0.11 | 10.6 ms | 502.3 KiB | 0 B | processed 21 |
| `indexing.skip_unchanged` | large | manifest, nothing changed | 4.87 ms | 0.03 | 4.91 ms | 284.4 KiB | 4.0 KiB | processed 0 |
| `indexing.sparse_model` | small | dict from JSON, load and score | 2.55 ms | reference | 2.56 ms | 833.9 KiB | 604.0 KiB | file_bytes 204461 |
| `indexing.sparse_model` | small | typed arrays, load and score | 319 us | 0.12 | 324 us | 85.2 KiB | 0 B | file_bytes 80028 |
| `indexing.sparse_model` | small | dict, score only | 29.3 us | 0.01 | 29.5 us | 960 B | 64.0 KiB | file_bytes 204461 |
| `indexing.sparse_model` | small | typed arrays, score only | 293 us | 0.11 | 294 us | 1.8 KiB | 0 B | file_bytes 80028 |
| `indexing.sparse_model` | medium | dict from JSON, load and score | 29.2 ms | reference | 29.5 ms | 10.6 MiB | 8.3 MiB | file_bytes 2.09181e+06 |
| `indexing.sparse_model` | medium | typed arrays, load and score | 523 us | 0.02 | 526 us | 734.6 KiB | 0 B | file_bytes 705852 |
| `indexing.sparse_model` | medium | dict, score only | 29.9 us | 0.00 | 30.1 us | 960 B | 0 B | file_bytes 2.09181e+06 |
| `indexing.sparse_model` | medium | typed arrays, score only | 323 us | 0.01 | 323 us | 1.8 KiB | 4.0 KiB | file_bytes 705852 |
| `indexing.sparse_model` | large | dict from JSON, load and score | 73.6 ms | reference | 75.4 ms | 22.2 MiB | 17.7 MiB | file_bytes 5.0569e+06 |
| `indexing.sparse_model` | large | typed arrays, load and score | 820 us | 0.01 | 820 us | 1.8 MiB | 0 B | file_bytes 1.78198e+06 |
| `indexing.sparse_model` | large | dict, score only | 31.4 us | 0.00 | 31.5 us | 960 B | 4.0 KiB | file_bytes 5.0569e+06 |
| `indexing.sparse_model` | large | typed arrays, score only | 332 us | 0.00 | 332 us | 1.8 KiB | 4.0 KiB | file_bytes 1.78198e+06 |
| `indexing.stable_scores` | small | add as they come | 834 us | reference | 835 us | 108.9 KiB | 0 B | different_rankings 6 |
| `indexing.stable_scores` | small | rounded once | 1.54 ms | 1.84 (see facts) | 1.54 ms | 113.2 KiB | 116.0 KiB | different_rankings 1 |
| `indexing.stable_scores` | small | rounded key | 1.6 ms | 1.92 (see facts) | 1.6 ms | 108.9 KiB | 56.0 KiB | different_rankings 1 |
| `indexing.stable_scores` | medium | add as they come | 15.3 ms | reference | 15.3 ms | 1.4 MiB | 1.4 MiB | different_rankings 6 |
| `indexing.stable_scores` | medium | rounded once | 25.1 ms | 1.64 (see facts) | 25.1 ms | 1.4 MiB | 1.7 MiB | different_rankings 1 |
| `indexing.stable_scores` | medium | rounded key | 25.9 ms | 1.69 (see facts) | 25.9 ms | 1.4 MiB | 1.5 MiB | different_rankings 1 |
| `indexing.stable_scores` | large | add as they come | 89.1 ms | reference | 89.6 ms | 7.0 MiB | 8.6 MiB | different_rankings 6 |
| `indexing.stable_scores` | large | rounded once | 137 ms | 1.54 (see facts) | 137 ms | 7.0 MiB | 8.5 MiB | different_rankings 1 |
| `indexing.stable_scores` | large | rounded key | 144 ms | 1.62 (see facts) | 143 ms | 7.0 MiB | 8.5 MiB | different_rankings 1 |
| `indexing.strict_first_tiers` | small | all documents | 1.72 ms | reference | 1.69 ms | 112.1 KiB | 0 B | recall 1, recall_no_rare_word 1, recall_one_rare_word 1, recall_two_rare_words 1, documents_scored 3293 |
| `indexing.strict_first_tiers` | small | exact pruning by blocks | 1.93 ms | 1.12 | 1.91 ms | 19.5 KiB | 28.0 KiB | recall 1, recall_no_rare_word 1, recall_one_rare_word 1, recall_two_rare_words 1, documents_scored 2670 |
| `indexing.strict_first_tiers` | small | rare words, 200 candidates | 2.27 ms | 1.32 | 2.36 ms | 87.3 KiB | 28.0 KiB | recall 1, recall_no_rare_word 1, recall_one_rare_word 1, recall_two_rare_words 1, documents_scored 2838 |
| `indexing.strict_first_tiers` | small | strict tiers, 50 candidates | 2.44 ms | 1.42 | 2.74 ms | 22.1 KiB | 0 B | recall 0.975, recall_no_rare_word 0.925, recall_one_rare_word 1, recall_two_rare_words 1, documents_scored 600 |
| `indexing.strict_first_tiers` | small | strict tiers, 200 candidates | 3.93 ms | 2.28 | 4.48 ms | 41.2 KiB | 4.0 KiB | recall 1, recall_no_rare_word 1, recall_one_rare_word 1, recall_two_rare_words 1, documents_scored 2006 |
| `indexing.strict_first_tiers` | medium | all documents | 13.9 ms | reference | 13.7 ms | 647.7 KiB | 148.0 KiB | recall 1, recall_no_rare_word 1, recall_one_rare_word 1, recall_two_rare_words 1, documents_scored 16463 |
| `indexing.strict_first_tiers` | medium | exact pruning by blocks | 9.45 ms | 0.68 | 9.45 ms | 30.2 KiB | 16.0 KiB | recall 1, recall_no_rare_word 1, recall_one_rare_word 1, recall_two_rare_words 1, documents_scored 11238 |
| `indexing.strict_first_tiers` | medium | rare words, 200 candidates | 3.44 ms | 0.25 | 3.45 ms | 124.2 KiB | 140.0 KiB | recall 0.966667, recall_no_rare_word 0.9, recall_one_rare_word 1, recall_two_rare_words 1, documents_scored 4275 |
| `indexing.strict_first_tiers` | medium | strict tiers, 50 candidates | 6.24 ms | 0.45 | 6.39 ms | 22.2 KiB | 0 B | recall 0.991667, recall_no_rare_word 0.975, recall_one_rare_word 1, recall_two_rare_words 1, documents_scored 600 |
| `indexing.strict_first_tiers` | medium | strict tiers, 200 candidates | 9.15 ms | 0.66 | 9.14 ms | 42.2 KiB | 0 B | recall 1, recall_no_rare_word 1, recall_one_rare_word 1, recall_two_rare_words 1, documents_scored 2400 |
| `indexing.strict_first_tiers` | large | all documents | 50.5 ms | reference | 52.2 ms | 3.1 MiB | 764.0 KiB | recall 1, recall_no_rare_word 1, recall_one_rare_word 1, recall_two_rare_words 1, documents_scored 64847 |
| `indexing.strict_first_tiers` | large | exact pruning by blocks | 30.3 ms | 0.60 | 29 ms | 77.2 KiB | 180.0 KiB | recall 1, recall_no_rare_word 1, recall_one_rare_word 1, recall_two_rare_words 1, documents_scored 33284 |
| `indexing.strict_first_tiers` | large | rare words, 200 candidates | 6.64 ms | 0.13 | 7 ms | 190.6 KiB | 64.0 KiB | recall 0.941667, recall_no_rare_word 0.9, recall_one_rare_word 0.95, recall_two_rare_words 0.975, documents_scored 8340 |
| `indexing.strict_first_tiers` | large | strict tiers, 50 candidates | 17.1 ms | 0.34 | 17.4 ms | 22.2 KiB | 0 B | recall 1, recall_no_rare_word 1, recall_one_rare_word 1, recall_two_rare_words 1, documents_scored 600 |
| `indexing.strict_first_tiers` | large | strict tiers, 200 candidates | 25.8 ms | 0.51 | 26.1 ms | 42.2 KiB | 164.0 KiB | recall 1, recall_no_rare_word 1, recall_one_rare_word 1, recall_two_rare_words 1, documents_scored 2400 |
| `indexing.threshold_prune` | small | full score | 5.49 ms | reference | 5.48 ms | 10.9 KiB | 0 B | slow_comparisons 200 |
| `indexing.threshold_prune` | small | stop below the threshold | 892 us | 0.16 | 895 us | 9.1 KiB | 48.0 KiB | slow_comparisons 28 |
| `indexing.threshold_prune` | medium | full score | 29.4 ms | reference | 29.6 ms | 26.0 KiB | 140.0 KiB | slow_comparisons 1000 |
| `indexing.threshold_prune` | medium | stop below the threshold | 17.3 ms | 0.59 | 17.4 ms | 26.1 KiB | 0 B | slow_comparisons 589 |
| `indexing.threshold_prune` | large | full score | 64.8 ms | reference | 65 ms | 16.0 KiB | 32.0 KiB | slow_comparisons 3000 |
| `indexing.threshold_prune` | large | stop below the threshold | 15.1 ms | 0.23 | 15.1 ms | 16.3 KiB | 20.0 KiB | slow_comparisons 649 |
| `indexing.tiered_index` | small | one sorted list each | 2.3 ms | reference | 2.31 ms | 262.3 KiB | 8.0 KiB | moves 0 |
| `indexing.tiered_index` | small | tiers | 3.9 ms | 1.70 | 3.9 ms | 282.9 KiB | 180.0 KiB | moves 6 |
| `indexing.tiered_index` | medium | one sorted list each | 36.1 ms | reference | 36.4 ms | 2.2 MiB | 2.1 MiB | moves 0 |
| `indexing.tiered_index` | medium | tiers | 47.3 ms | 1.31 | 47.3 ms | 2.4 MiB | 2.0 MiB | moves 7 |
| `indexing.tiered_index` | large | one sorted list each | 248 ms | reference | 249 ms | 7.9 MiB | 8.2 MiB | moves 0 |
| `indexing.tiered_index` | large | tiers | 227 ms | 0.92 | 229 ms | 8.4 MiB | 7.9 MiB | moves 7 |
| `indexing.top_k_heap` | small | sort all | 2.2 ms | reference | 2.2 ms | 1.0 MiB | 880.0 KiB | - |
| `indexing.top_k_heap` | small | heap of k | 666 us | 0.30 | 673 us | 4.2 KiB | 0 B | - |
| `indexing.top_k_heap` | medium | sort all | 32.8 ms | reference | 32.7 ms | 10.3 MiB | 11.0 MiB | - |
| `indexing.top_k_heap` | medium | heap of k | 6.04 ms | 0.18 | 6.04 ms | 4.2 KiB | 64.0 KiB | - |
| `indexing.top_k_heap` | large | sort all | 162 ms | reference | 166 ms | 41.3 MiB | 45.5 MiB | - |
| `indexing.top_k_heap` | large | heap of k | 23.9 ms | 0.15 | 23.9 ms | 4.2 KiB | 12.0 KiB | - |
| `indexing.variant_set` | small | pair by pair | 9.04 ms | reference | 9.09 ms | 26.6 KiB | 28.0 KiB | pairs_found 61 |
| `indexing.variant_set` | small | set of forms | 102 us | 0.01 | 102 us | 43.1 KiB | 92.0 KiB | pairs_found 61 |
| `indexing.variant_set` | medium | pair by pair | 44.9 ms | reference | 45 ms | 116.1 KiB | 124.0 KiB | pairs_found 111 |
| `indexing.variant_set` | medium | set of forms | 526 us | 0.01 | 525 us | 133.6 KiB | 304.0 KiB | pairs_found 111 |
| `indexing.variant_set` | large | pair by pair | 134 ms | reference | 135 ms | 336.1 KiB | 92.0 KiB | pairs_found 125 |
| `indexing.variant_set` | large | set of forms | 1.62 ms | 0.01 | 1.63 ms | 354.9 KiB | 232.0 KiB | pairs_found 125 |
| `indexing.widening_fetch` | small | filter everything | 3.73 ms | reference | 3.78 ms | 382.3 KiB | 432.0 KiB | rows_fetched 9000, fetches 9, items_missing 0 |
| `indexing.widening_fetch` | small | three times k | 34.6 us | 0.01 (see facts) | 34.7 us | 7.3 KiB | 68.0 KiB | rows_fetched 90, fetches 3, items_missing 17 |
| `indexing.widening_fetch` | small | widening | 1.1 ms | 0.30 (see facts) | 1.1 ms | 301.0 KiB | 316.0 KiB | rows_fetched 2730, fetches 14, items_missing 0 |
| `indexing.widening_fetch` | medium | filter everything | 20.9 ms | reference | 20.9 ms | 1.2 MiB | 1.2 MiB | rows_fetched 45000, fetches 45, items_missing 0 |
| `indexing.widening_fetch` | medium | three times k | 35.5 us | 0.00 (see facts) | 35.8 us | 7.5 KiB | 64.0 KiB | rows_fetched 90, fetches 3, items_missing 16 |
| `indexing.widening_fetch` | medium | widening | 1.23 ms | 0.06 (see facts) | 1.23 ms | 302.2 KiB | 232.0 KiB | rows_fetched 2890, fetches 15, items_missing 0 |
| `indexing.widening_fetch` | large | filter everything | 58.9 ms | reference | 59.3 ms | 3.0 MiB | 3.2 MiB | rows_fetched 120000, fetches 120, items_missing 0 |
| `indexing.widening_fetch` | large | three times k | 34.7 us | 0.00 (see facts) | 34.8 us | 7.2 KiB | 80.0 KiB | rows_fetched 90, fetches 3, items_missing 17 |
| `indexing.widening_fetch` | large | widening | 2.52 ms | 0.04 (see facts) | 2.5 ms | 602.2 KiB | 696.0 KiB | rows_fetched 5450, fetches 16, items_missing 0 |
| `io.adaptive_poll` | small | every 5 s | 1.16 ms | reference | 1.16 ms | 51.3 KiB | 0 B | polls 5679, mean_wait_s 2.5 |
| `io.adaptive_poll` | small | every 1 s | 5.21 ms | 4.48 (see facts) | 5.22 ms | 51.3 KiB | 48.0 KiB | polls 28389, mean_wait_s 0.5 |
| `io.adaptive_poll` | small | 1 to 30 s | 1.09 ms | 0.94 (see facts) | 1.1 ms | 54.5 KiB | 40.0 KiB | polls 2794, mean_wait_s 1.35 |
| `io.adaptive_poll` | medium | every 5 s | 3.65 ms | reference | 3.64 ms | 165.6 KiB | 116.0 KiB | polls 17198, mean_wait_s 2.48 |
| `io.adaptive_poll` | medium | every 1 s | 16 ms | 4.39 (see facts) | 16 ms | 165.6 KiB | 108.0 KiB | polls 85984, mean_wait_s 0.5 |
| `io.adaptive_poll` | medium | 1 to 30 s | 3.37 ms | 0.93 (see facts) | 3.38 ms | 168.9 KiB | 116.0 KiB | polls 8494, mean_wait_s 1.4 |
| `io.adaptive_poll` | large | every 5 s | 18.3 ms | reference | 18.3 ms | 839.9 KiB | 864.0 KiB | polls 86192, mean_wait_s 2.5 |
| `io.adaptive_poll` | large | every 1 s | 80 ms | 4.37 (see facts) | 80 ms | 839.9 KiB | 976.0 KiB | polls 430956, mean_wait_s 0.5 |
| `io.adaptive_poll` | large | 1 to 30 s | 16.8 ms | 0.92 (see facts) | 16.9 ms | 843.1 KiB | 1016.0 KiB | polls 42407, mean_wait_s 1.22 |
| `io.bounded_download` | small | read whole | 4.62 ms | reference | 5.04 ms | 4.0 MiB | 6.3 MiB | sent_by_server 2.22865e+06 |
| `io.bounded_download` | small | bounded | 3.33 ms | 0.72 | 3.71 ms | 243.4 KiB | 896.0 KiB | sent_by_server 786653 |
| `io.bounded_download` | medium | read whole | 12 ms | reference | 13.7 ms | 16.0 MiB | 18.6 MiB | sent_by_server 9.43847e+06 |
| `io.bounded_download` | medium | bounded | 6.9 ms | 0.58 | 8.11 ms | 541.2 KiB | 1.2 MiB | sent_by_server 5.50577e+06 |
| `io.bounded_download` | large | read whole | 20.7 ms | reference | 23.3 ms | 32.0 MiB | 34.7 MiB | sent_by_server 1.88768e+07 |
| `io.bounded_download` | large | bounded | 10.2 ms | 0.49 | 12 ms | 1.0 MiB | 1.1 MiB | sent_by_server 7.47198e+06 |
| `io.build_context` | small | the whole folder | 420 us | reference | 415 us | 16.6 KiB | 104.0 KiB | files_sent 111, bytes_sent 472639 |
| `io.build_context` | small | with patterns | 493 us | 1.17 (see facts) | 493 us | 22.3 KiB | 0 B | files_sent 18, bytes_sent 19540 |
| `io.build_context` | medium | the whole folder | 1.4 ms | reference | 1.39 ms | 70.8 KiB | 0 B | files_sent 566, bytes_sent 2.12854e+06 |
| `io.build_context` | medium | with patterns | 1.81 ms | 1.29 (see facts) | 1.82 ms | 84.3 KiB | 0 B | files_sent 83, bytes_sent 92453 |
| `io.build_context` | large | the whole folder | 4.04 ms | reference | 4.14 ms | 226.3 KiB | 16.0 KiB | files_sent 1756, bytes_sent 6.76525e+06 |
| `io.build_context` | large | with patterns | 5.19 ms | 1.29 (see facts) | 5.24 ms | 248.8 KiB | 268.0 KiB | files_sent 253, bytes_sent 286937 |
| `io.cheap_then_full` | small | always full | 6.66 ms | reference | 6.7 ms | 382.2 KiB | 288.0 KiB | pages 40, full_calls 40 |
| `io.cheap_then_full` | small | cheap first | 2.13 ms | 0.32 | 2.14 ms | 383.1 KiB | 360.0 KiB | pages 40, full_calls 10 |
| `io.cheap_then_full` | medium | always full | 66.1 ms | reference | 66.2 ms | 3.6 MiB | 3.4 MiB | pages 400, full_calls 400 |
| `io.cheap_then_full` | medium | cheap first | 24.4 ms | 0.37 | 24.5 ms | 3.7 MiB | 3.7 MiB | pages 400, full_calls 100 |
| `io.cheap_then_full` | large | always full | 251 ms | reference | 251 ms | 13.6 MiB | 13.5 MiB | pages 1500, full_calls 1500 |
| `io.cheap_then_full` | large | cheap first | 92.8 ms | 0.37 | 93.4 ms | 13.7 MiB | 13.6 MiB | pages 1500, full_calls 375 |
| `io.chunked_copy` | small | read whole | 11.4 ms | reference | 3.99 ms | 1.0 MiB | 0 B | stored_bytes 1.04858e+06 |
| `io.chunked_copy` | small | in blocks | 9.2 ms | 0.81 | 3.66 ms | 523.5 KiB | 4.0 KiB | stored_bytes 1.04858e+06 |
| `io.chunked_copy` | medium | read whole | 95.4 ms | reference | 38.1 ms | 16.0 MiB | 0 B | stored_bytes 1.67772e+07 |
| `io.chunked_copy` | medium | in blocks | 127 ms | 1.33 | 34.9 ms | 523.5 KiB | 64.0 KiB | stored_bytes 1.67772e+07 |
| `io.chunked_copy` | large | read whole | 273 ms | reference | 279 ms | 128.0 MiB | 0 B | stored_bytes 1.34218e+08 |
| `io.chunked_copy` | large | in blocks | 227 ms | 0.83 | 228 ms | 523.5 KiB | 0 B | stored_bytes 1.34218e+08 |
| `io.client_reuse` | small | connection per request | 7.59 ms | reference | 8.41 ms | 42.4 KiB | 0 B | connections 10 |
| `io.client_reuse` | small | pool | 3.21 ms | 0.42 | 3.37 ms | 43.6 KiB | 0 B | connections 1 |
| `io.client_reuse` | medium | connection per request | 69.9 ms | reference | 75.6 ms | 115.5 KiB | 4.0 KiB | connections 100 |
| `io.client_reuse` | medium | pool | 23 ms | 0.33 | 24.4 ms | 128.2 KiB | 0 B | connections 1 |
| `io.client_reuse` | large | connection per request | 212 ms | reference | 230 ms | 255.8 KiB | 160.0 KiB | connections 300 |
| `io.client_reuse` | large | pool | 66.2 ms | 0.31 | 72 ms | 258.1 KiB | 4.0 KiB | connections 1 |
| `io.close_cut_stream` | small | bare loop | 2.15 ms | reference | 2.15 ms | 324.3 KiB | 648.0 KiB | most_streams_open 200 |
| `io.close_cut_stream` | small | closed at once | 821 us | 0.38 (see facts) | 819 us | 27.6 KiB | 396.0 KiB | most_streams_open 1 |
| `io.close_cut_stream` | medium | bare loop | 20.4 ms | reference | 21 ms | 3.3 MiB | 4.2 MiB | most_streams_open 2000 |
| `io.close_cut_stream` | medium | closed at once | 7.43 ms | 0.36 (see facts) | 7.45 ms | 360.0 KiB | 796.0 KiB | most_streams_open 1 |
| `io.close_cut_stream` | large | bare loop | 95.3 ms | reference | 95.3 ms | 16.6 MiB | 19.0 MiB | most_streams_open 10000 |
| `io.close_cut_stream` | large | closed at once | 37.6 ms | 0.39 (see facts) | 38 ms | 1.8 MiB | 2.2 MiB | most_streams_open 1 |
| `io.coalesced_writes` | small | each at once | 1.72 ms | reference | 1.06 ms | 277.8 KiB | 400.0 KiB | sends 300, bytes 2152 |
| `io.coalesced_writes` | small | joined | 1.58 ms | 0.92 | 673 us | 277.9 KiB | 432.0 KiB | sends 1, bytes 2152 |
| `io.coalesced_writes` | medium | each at once | 6.22 ms | reference | 4.95 ms | 296.0 KiB | 404.0 KiB | sends 3000, bytes 20805 |
| `io.coalesced_writes` | medium | joined | 1.93 ms | 0.31 | 1.18 ms | 296.2 KiB | 352.0 KiB | sends 2, bytes 20805 |
| `io.coalesced_writes` | large | each at once | 27.6 ms | reference | 26.2 ms | 377.0 KiB | 460.0 KiB | sends 15000, bytes 103665 |
| `io.coalesced_writes` | large | joined | 5.59 ms | 0.20 | 4.15 ms | 377.8 KiB | 528.0 KiB | sends 7, bytes 103665 |
| `io.conditional_fetch` | small | always download | 14.2 ms | reference | 16.1 ms | 871.5 KiB | 0 B | sent_by_server 801084 |
| `io.conditional_fetch` | small | ask first | 14.1 ms | 0.99 | 15.6 ms | 573.8 KiB | 0 B | sent_by_server 450993 |
| `io.conditional_fetch` | medium | always download | 54 ms | reference | 57.5 ms | 4.8 MiB | 2.3 MiB | sent_by_server 4.80298e+06 |
| `io.conditional_fetch` | medium | ask first | 50.7 ms | 0.94 | 53.7 ms | 2.8 MiB | 0 B | sent_by_server 2.70268e+06 |
| `io.conditional_fetch` | large | always download | 119 ms | reference | 128 ms | 15.7 MiB | 13.8 MiB | sent_by_server 1.6005e+07 |
| `io.conditional_fetch` | large | ask first | 109 ms | 0.91 | 118 ms | 8.5 MiB | 6.3 MiB | sent_by_server 8.4045e+06 |
| `io.decide_before_download` | small | fetch, then filter | 7.59 ms | reference | 8.06 ms | 1.3 MiB | 1.5 MiB | sent_by_server 1.27027e+06, requests 10 |
| `io.decide_before_download` | small | decide, then fetch | 4.34 ms | 0.57 | 4.48 ms | 141.4 KiB | 720.0 KiB | sent_by_server 164757, requests 6 |
| `io.decide_before_download` | medium | fetch, then filter | 43.4 ms | reference | 45.5 ms | 1.2 MiB | 2.3 MiB | sent_by_server 5.40693e+06, requests 60 |
| `io.decide_before_download` | medium | decide, then fetch | 42.2 ms | 0.97 | 44 ms | 250.5 KiB | 988.0 KiB | sent_by_server 1.26249e+06, requests 59 |
| `io.decide_before_download` | large | fetch, then filter | 86.3 ms | reference | 91.4 ms | 1.3 MiB | 2.8 MiB | sent_by_server 1.27429e+07, requests 120 |
| `io.decide_before_download` | large | decide, then fetch | 85.3 ms | 0.99 | 88.4 ms | 304.3 KiB | 940.0 KiB | sent_by_server 2.29117e+06, requests 120 |
| `io.direct_transfer` | small | through the application | 8.59 ms | reference | 11.7 ms | 399.3 KiB | 284.0 KiB | bytes_through_application 200160 |
| `io.direct_transfer` | small | signed links | 8.63 ms | 1.01 (see facts) | 11.3 ms | 248.2 KiB | 0 B | bytes_through_application 728 |
| `io.direct_transfer` | medium | through the application | 85 ms | reference | 142 ms | 20.2 MiB | 25.3 MiB | bytes_through_application 2.00008e+07 |
| `io.direct_transfer` | medium | signed links | 53.6 ms | 0.63 (see facts) | 81.2 ms | 19.2 MiB | 21.9 MiB | bytes_through_application 3640 |
| `io.direct_transfer` | large | through the application | 175 ms | reference | 322 ms | 65.2 MiB | 94.2 MiB | bytes_through_application 6.40007e+07 |
| `io.direct_transfer` | large | signed links | 68.8 ms | 0.39 (see facts) | 108 ms | 61.1 MiB | 75.7 MiB | bytes_through_application 2912 |
| `io.duplicate_addresses` | small | every address | 24.3 ms | reference | 26.4 ms | 859.2 KiB | 0 B | fetches 101, different_contents 40 |
| `io.duplicate_addresses` | small | one per content | 16.3 ms | 0.67 | 16.8 ms | 451.1 KiB | 0 B | fetches 48, different_contents 40 |
| `io.duplicate_addresses` | medium | every address | 81 ms | reference | 86.7 ms | 2.7 MiB | 0 B | fetches 345, different_contents 120 |
| `io.duplicate_addresses` | medium | one per content | 49.1 ms | 0.61 | 53 ms | 1.1 MiB | 0 B | fetches 143, different_contents 120 |
| `io.duplicate_addresses` | large | every address | 258 ms | reference | 276 ms | 8.3 MiB | 4.2 MiB | fetches 1086, different_contents 400 |
| `io.duplicate_addresses` | large | one per content | 151 ms | 0.59 | 167 ms | 3.6 MiB | 0 B | fetches 446, different_contents 400 |
| `io.event_stream` | small | each chunk by itself | 1.82 ms | reference | 1.84 ms | 327.2 KiB | 0 B | events 300, broken_when_cut 38 |
| `io.event_stream` | small | state kept | 2.71 ms | 1.49 (see facts) | 2.71 ms | 329.4 KiB | 176.0 KiB | events 300, broken_when_cut 0 |
| `io.event_stream` | medium | each chunk by itself | 19 ms | reference | 19 ms | 3.3 MiB | 860.0 KiB | events 3000, broken_when_cut 394 |
| `io.event_stream` | medium | state kept | 27.8 ms | 1.47 (see facts) | 27.9 ms | 3.3 MiB | 1.2 MiB | events 3000, broken_when_cut 0 |
| `io.event_stream` | large | each chunk by itself | 135 ms | reference | 136 ms | 23.2 MiB | 11.2 MiB | events 20000, broken_when_cut 2646 |
| `io.event_stream` | large | state kept | 195 ms | 1.44 (see facts) | 195 ms | 23.3 MiB | 11.1 MiB | events 20000, broken_when_cut 0 |
| `io.flat_middleware` | small | task and queue per layer | 4.56 ms | reference | 4.49 ms | 562.4 KiB | 688.0 KiB | tasks_created 80 |
| `io.flat_middleware` | small | receive and send wrapped | 423 us | 0.09 | 426 us | 64.7 KiB | 276.0 KiB | tasks_created 0 |
| `io.flat_middleware` | medium | task and queue per layer | 35.2 ms | reference | 35.4 ms | 805.6 KiB | 1000.0 KiB | tasks_created 240 |
| `io.flat_middleware` | medium | receive and send wrapped | 1.66 ms | 0.05 | 1.68 ms | 305.7 KiB | 688.0 KiB | tasks_created 0 |
| `io.flat_middleware` | large | task and queue per layer | 155 ms | reference | 155 ms | 1.7 MiB | 2.0 MiB | tasks_created 400 |
| `io.flat_middleware` | large | receive and send wrapped | 6.14 ms | 0.04 | 6.22 ms | 1.2 MiB | 1.4 MiB | tasks_created 0 |
| `io.hold_back` | small | check at the end | 577 us | reference | 579 us | 52.7 KiB | 116.0 KiB | most_characters_held 5926 |
| `io.hold_back` | small | hold back the end | 1.85 ms | 3.21 (see facts) | 1.9 ms | 82.3 KiB | 44.0 KiB | most_characters_held 20 |
| `io.hold_back` | medium | check at the end | 6.08 ms | reference | 6.09 ms | 503.2 KiB | 352.0 KiB | most_characters_held 59154 |
| `io.hold_back` | medium | hold back the end | 18.8 ms | 3.09 (see facts) | 18.9 ms | 808.1 KiB | 812.0 KiB | most_characters_held 20 |
| `io.hold_back` | large | check at the end | 62 ms | reference | 62.1 ms | 4.8 MiB | 4.6 MiB | most_characters_held 587700 |
| `io.hold_back` | large | hold back the end | 194 ms | 3.13 (see facts) | 194 ms | 7.9 MiB | 8.4 MiB | most_characters_held 20 |
| `io.identity_before_body` | small | read, then check | 4.5 ms | reference | 4.54 ms | 2.1 MiB | 2.1 MiB | refused_body_bytes_read 5.24288e+06 |
| `io.identity_before_body` | small | check the head | 260 us | 0.06 | 266 us | 73.9 KiB | 320.0 KiB | refused_body_bytes_read 0 |
| `io.identity_before_body` | medium | read, then check | 34.3 ms | reference | 34.4 ms | 8.1 MiB | 8.2 MiB | refused_body_bytes_read 4.1943e+07 |
| `io.identity_before_body` | medium | check the head | 1.26 ms | 0.04 | 1.27 ms | 73.8 KiB | 364.0 KiB | refused_body_bytes_read 0 |
| `io.identity_before_body` | large | read, then check | 25 ms | reference | 25.7 ms | 16.6 MiB | 16.3 MiB | refused_body_bytes_read 1.25829e+08 |
| `io.identity_before_body` | large | check the head | 3.51 ms | 0.14 | 3.59 ms | 73.9 KiB | 288.0 KiB | refused_body_bytes_read 0 |
| `io.idle_before_peer` | small | client waits longer | 4.35 ms | reference | 4.35 ms | 35.6 KiB | 704.0 KiB | lost_requests 2, connections 3 |
| `io.idle_before_peer` | small | client waits less | 6.7 ms | 1.54 (see facts) | 6.87 ms | 34.8 KiB | 724.0 KiB | lost_requests 0, connections 8 |
| `io.idle_before_peer` | medium | client waits longer | 33.2 ms | reference | 33.1 ms | 59.0 KiB | 672.0 KiB | lost_requests 26, connections 27 |
| `io.idle_before_peer` | medium | client waits less | 39.2 ms | 1.18 (see facts) | 39.7 ms | 57.7 KiB | 540.0 KiB | lost_requests 0, connections 41 |
| `io.idle_before_peer` | large | client waits longer | 85.7 ms | reference | 84.6 ms | 73.3 KiB | 736.0 KiB | lost_requests 70, connections 71 |
| `io.idle_before_peer` | large | client waits less | 93.7 ms | 1.09 (see facts) | 93.6 ms | 71.9 KiB | 708.0 KiB | lost_requests 0, connections 94 |
| `io.immutable_assets` | small | ask about every file | 7.08 ms | reference | 7.28 ms | 97.1 KiB | 0 B | requests 28, sent_by_server 15956 |
| `io.immutable_assets` | small | digest in the name | 3.51 ms | 0.50 (see facts) | 3.62 ms | 90.4 KiB | 0 B | requests 12, sent_by_server 16520 |
| `io.immutable_assets` | medium | ask about every file | 30.2 ms | reference | 32.1 ms | 2.6 MiB | 0 B | requests 114, sent_by_server 375654 |
| `io.immutable_assets` | medium | digest in the name | 10.3 ms | 0.34 (see facts) | 10.4 ms | 2.6 MiB | 0 B | requests 26, sent_by_server 385955 |
| `io.immutable_assets` | large | ask about every file | 114 ms | reference | 124 ms | 10.1 MiB | 8.6 MiB | requests 460, sent_by_server 971502 |
| `io.immutable_assets` | large | digest in the name | 28.8 ms | 0.25 (see facts) | 30.5 ms | 10.1 MiB | 8.7 MiB | requests 57, sent_by_server 943636 |
| `io.inline_operations` | small | tool step | 287 us | reference | 287 us | 38.0 KiB | 440.0 KiB | producer_runs 10, tokens_read 2005, tokens_written 250 |
| `io.inline_operations` | small | values put in | 472 us | 1.64 (see facts) | 484 us | 39.4 KiB | 340.0 KiB | producer_runs 5, tokens_read 1000, tokens_written 125 |
| `io.inline_operations` | small | put in and continued | 487 us | 1.70 (see facts) | 501 us | 39.6 KiB | 372.0 KiB | producer_runs 10, tokens_read 2065, tokens_written 125 |
| `io.inline_operations` | medium | tool step | 1.26 ms | reference | 1.26 ms | 67.1 KiB | 360.0 KiB | producer_runs 40, tokens_read 8040, tokens_written 1520 |
| `io.inline_operations` | medium | values put in | 2.36 ms | 1.88 (see facts) | 2.4 ms | 69.8 KiB | 404.0 KiB | producer_runs 20, tokens_read 4000, tokens_written 760 |
| `io.inline_operations` | medium | put in and continued | 2.5 ms | 1.99 (see facts) | 2.53 ms | 70.4 KiB | 380.0 KiB | producer_runs 60, tokens_read 12780, tokens_written 760 |
| `io.inline_operations` | large | tool step | 5.13 ms | reference | 5.13 ms | 116.0 KiB | 460.0 KiB | producer_runs 100, tokens_read 20200, tokens_written 6400 |
| `io.inline_operations` | large | values put in | 9.59 ms | 1.87 (see facts) | 9.69 ms | 117.2 KiB | 364.0 KiB | producer_runs 50, tokens_read 10000, tokens_written 3200 |
| `io.inline_operations` | large | put in and continued | 10.7 ms | 2.08 (see facts) | 11 ms | 118.2 KiB | 348.0 KiB | producer_runs 250, tokens_read 56500, tokens_written 3200 |
| `io.inline_operations` | nothing to compute | tool step | 202 us | reference | 201 us | 11.4 KiB | 332.0 KiB | producer_runs 20, tokens_read 4000, tokens_written 240 |
| `io.inline_operations` | nothing to compute | values put in | 540 us | 2.68 (see facts) | 545 us | 13.0 KiB | 460.0 KiB | producer_runs 20, tokens_read 4000, tokens_written 240 |
| `io.inline_operations` | nothing to compute | put in and continued | 559 us | 2.77 (see facts) | 556 us | 13.1 KiB | 312.0 KiB | producer_runs 20, tokens_read 4000, tokens_written 240 |
| `io.layer_order` | small | one copy, then install | 949 us | reference | 962 us | 147.9 KiB | 264.0 KiB | rebuilt_steps 107, shipped_mb 3791.5 |
| `io.layer_order` | small | dependencies first | 1.03 ms | 1.08 (see facts) | 1.03 ms | 142.3 KiB | 376.0 KiB | rebuilt_steps 88, shipped_mb 191.5 |
| `io.layer_order` | medium | one copy, then install | 10.6 ms | reference | 10.6 ms | 1.7 MiB | 1.6 MiB | rebuilt_steps 507, shipped_mb 18270.6 |
| `io.layer_order` | medium | dependencies first | 11 ms | 1.04 (see facts) | 11 ms | 1.7 MiB | 1.6 MiB | rebuilt_steps 426, shipped_mb 1890.7 |
| `io.layer_order` | large | one copy, then install | 86.9 ms | reference | 87.5 ms | 13.6 MiB | 14.3 MiB | rebuilt_steps 1507, shipped_mb 54734.9 |
| `io.layer_order` | large | dependencies first | 88.1 ms | 1.01 (see facts) | 88.7 ms | 13.6 MiB | 14.4 MiB | rebuilt_steps 1256, shipped_mb 5054.9 |
| `io.link_unchanged` | small | copy everything | 3.47 ms | reference | 3.26 ms | 14.7 KiB | 0 B | bytes_written 4.19432e+06, bytes_shared 0 |
| `io.link_unchanged` | small | link what stays | 1.16 ms | 0.33 | 1 ms | 14.3 KiB | 44.0 KiB | bytes_written 14, bytes_shared 4.1943e+06 |
| `io.link_unchanged` | medium | copy everything | 19.1 ms | reference | 18.8 ms | 15.5 KiB | 4.0 KiB | bytes_written 3.35544e+07, bytes_shared 0 |
| `io.link_unchanged` | medium | link what stays | 1.27 ms | 0.07 | 1.09 ms | 14.5 KiB | 0 B | bytes_written 14, bytes_shared 3.35544e+07 |
| `io.link_unchanged` | large | copy everything | 64 ms | reference | 64.7 ms | 16.4 KiB | 0 B | bytes_written 1.25829e+08, bytes_shared 0 |
| `io.link_unchanged` | large | link what stays | 1.38 ms | 0.02 | 1.19 ms | 14.8 KiB | 0 B | bytes_written 14, bytes_shared 1.25829e+08 |
| `io.negotiate_compact` | small | take the default | 2.18 ms | reference | 2.36 ms | 402.4 KiB | 4.0 KiB | received 113083, requests 1 |
| `io.negotiate_compact` | small | ask for compact | 762 us | 0.35 | 797 us | 33.2 KiB | 0 B | received 5120, requests 1 |
| `io.negotiate_compact` | small | asked, not honoured | 2.2 ms | 1.01 | 2.45 ms | 403.4 KiB | 152.0 KiB | received 113083, requests 1 |
| `io.negotiate_compact` | medium | take the default | 31 ms | reference | 31.8 ms | 7.5 MiB | 6.8 MiB | received 2.26155e+06, requests 1 |
| `io.negotiate_compact` | medium | ask for compact | 874 us | 0.03 | 938 us | 226.4 KiB | 132.0 KiB | received 102400, requests 1 |
| `io.negotiate_compact` | medium | asked, not honoured | 32.6 ms | 1.05 | 33.3 ms | 7.5 MiB | 6.7 MiB | received 2.26155e+06, requests 1 |
| `io.negotiate_compact` | large | take the default | 123 ms | reference | 124 ms | 30.0 MiB | 25.0 MiB | received 9.04747e+06, requests 1 |
| `io.negotiate_compact` | large | ask for compact | 1.03 ms | 0.01 | 1.17 ms | 834.8 KiB | 4.0 KiB | received 409600, requests 1 |
| `io.negotiate_compact` | large | asked, not honoured | 121 ms | 0.99 | 124 ms | 30.0 MiB | 25.0 MiB | received 9.04747e+06, requests 1 |
| `io.opt_in_parts` | small | everything | 4.68 ms | reference | 4.7 ms | 416.3 KiB | 132.0 KiB | parts_built 50, bytes_sent 405210 |
| `io.opt_in_parts` | small | what is asked for | 1.5 ms | 0.32 | 1.51 ms | 264.0 KiB | 172.0 KiB | parts_built 29, bytes_sent 120380 |
| `io.opt_in_parts` | medium | everything | 71.5 ms | reference | 71.5 ms | 2.2 MiB | 2.5 MiB | parts_built 200, bytes_sent 6.03544e+06 |
| `io.opt_in_parts` | medium | what is asked for | 11.3 ms | 0.16 | 11.4 ms | 1.6 MiB | 1.2 MiB | parts_built 97, bytes_sent 935008 |
| `io.opt_in_parts` | large | everything | 396 ms | reference | 398 ms | 10.3 MiB | 11.3 MiB | parts_built 500, bytes_sent 3.3078e+07 |
| `io.opt_in_parts` | large | what is asked for | 75.6 ms | 0.19 | 76.5 ms | 9.0 MiB | 9.8 MiB | parts_built 252, bytes_sent 5.97622e+06 |
| `io.overlap_window` | small | since the last time | 109 us | reference | 111 us | 28.3 KiB | 0 B | missed 41, rows_read 384, ids_kept 0 |
| `io.overlap_window` | small | read all, keep all ids | 602 us | 5.50 (see facts) | 607 us | 111.6 KiB | 0 B | missed 0, rows_read 6502, ids_kept 400 |
| `io.overlap_window` | small | overlap window | 1.51 ms | 13.77 (see facts) | 1.51 ms | 47.6 KiB | 0 B | missed 0, rows_read 2621, ids_kept 101 |
| `io.overlap_window` | medium | since the last time | 1.99 ms | reference | 1.98 ms | 405.7 KiB | 324.0 KiB | missed 500, rows_read 5565, ids_kept 0 |
| `io.overlap_window` | medium | read all, keep all ids | 32.7 ms | 16.49 (see facts) | 32.3 ms | 1.7 MiB | 1.4 MiB | missed 0, rows_read 217857, ids_kept 6000 |
| `io.overlap_window` | medium | overlap window | 20.9 ms | 10.51 (see facts) | 20.9 ms | 510.0 KiB | 420.0 KiB | missed 0, rows_read 36416, ids_kept 501 |
| `io.overlap_window` | large | since the last time | 4.18 ms | reference | 4.21 ms | 804.3 KiB | 644.0 KiB | missed 1083, rows_read 11022, ids_kept 0 |
| `io.overlap_window` | large | read all, keep all ids | 98.6 ms | 23.56 (see facts) | 100 ms | 2.8 MiB | 2.7 MiB | missed 0, rows_read 675602, ids_kept 12000 |
| `io.overlap_window` | large | overlap window | 41.8 ms | 9.99 (see facts) | 42.2 ms | 970.1 KiB | 712.0 KiB | missed 0, rows_read 71507, ids_kept 601 |
| `io.paced_reveal` | small | show at once | 164 us | reference | 164 us | 17.7 KiB | 28.0 KiB | longest_standstill_s 0.783333, largest_jump 118, mean_added_delay_s 0.00834704 |
| `io.paced_reveal` | small | paced | 1.04 ms | 6.37 (see facts) | 1.02 ms | 36.1 KiB | 68.0 KiB | longest_standstill_s 0.55, largest_jump 5, mean_added_delay_s 0.278527 |
| `io.paced_reveal` | medium | show at once | 931 us | reference | 928 us | 89.3 KiB | 176.0 KiB | longest_standstill_s 0.783333, largest_jump 120, mean_added_delay_s 0.00807075 |
| `io.paced_reveal` | medium | paced | 6.13 ms | 6.58 (see facts) | 6.14 ms | 185.1 KiB | 36.0 KiB | longest_standstill_s 0.5, largest_jump 5, mean_added_delay_s 0.309507 |
| `io.paced_reveal` | large | show at once | 4.15 ms | reference | 4.14 ms | 337.4 KiB | 60.0 KiB | longest_standstill_s 0.8, largest_jump 120, mean_added_delay_s 0.00772803 |
| `io.paced_reveal` | large | paced | 25.1 ms | 6.04 (see facts) | 24.7 ms | 704.4 KiB | 296.0 KiB | longest_standstill_s 0.55, largest_jump 5, mean_added_delay_s 0.299935 |
| `io.paced_reveal` | already steady | show at once | 336 us | reference | 335 us | 22.2 KiB | 148.0 KiB | longest_standstill_s 0.0333333, largest_jump 2, mean_added_delay_s 0.00866667 |
| `io.paced_reveal` | already steady | paced | 1.42 ms | 4.22 (see facts) | 1.41 ms | 14.7 KiB | 80.0 KiB | longest_standstill_s 0.0366667, largest_jump 2, mean_added_delay_s 0.0346111 |
| `io.parallel_members` | small | one by one | 20 ms | reference | 20.3 ms | 304.3 KiB | 4.0 KiB | archive_bytes 103460 |
| `io.parallel_members` | small | 1 worker | 21.1 ms | 1.06 | 22 ms | 362.5 KiB | 0 B | archive_bytes 103460 |
| `io.parallel_members` | small | 4 workers | 7.63 ms | 0.38 | 21.5 ms | 1.2 MiB | 212.0 KiB | archive_bytes 103460 |
| `io.parallel_members` | medium | one by one | 150 ms | reference | 151 ms | 686.9 KiB | 156.0 KiB | archive_bytes 695771 |
| `io.parallel_members` | medium | 1 worker | 150 ms | 0.99 | 154 ms | 714.7 KiB | 888.0 KiB | archive_bytes 695771 |
| `io.parallel_members` | medium | 4 workers | 45.3 ms | 0.30 | 160 ms | 1.7 MiB | 2.2 MiB | archive_bytes 695771 |
| `io.parallel_members` | large | one by one | 467 ms | reference | 476 ms | 2.0 MiB | 856.0 KiB | archive_bytes 2.10359e+06 |
| `io.parallel_members` | large | 1 worker | 465 ms | 1.00 | 472 ms | 2.0 MiB | 1.9 MiB | archive_bytes 2.10359e+06 |
| `io.parallel_members` | large | 4 workers | 143 ms | 0.31 | 503 ms | 3.1 MiB | 4.6 MiB | archive_bytes 2.10359e+06 |
| `io.peer_gone` | small | work on all | 6.34 ms | reference | 6.34 ms | 602.4 KiB | 184.0 KiB | worked_on 10, useful 5 |
| `io.peer_gone` | small | look first | 3.07 ms | 0.49 | 3.09 ms | 579.2 KiB | 192.0 KiB | worked_on 5, useful 5 |
| `io.peer_gone` | medium | work on all | 27.9 ms | reference | 28.1 ms | 754.9 KiB | 284.0 KiB | worked_on 40, useful 20 |
| `io.peer_gone` | medium | look first | 13.7 ms | 0.49 | 13.8 ms | 652.9 KiB | 228.0 KiB | worked_on 20, useful 20 |
| `io.peer_gone` | large | work on all | 112 ms | reference | 112 ms | 1.3 MiB | 668.0 KiB | worked_on 150, useful 75 |
| `io.peer_gone` | large | look first | 55.5 ms | 0.50 | 55.8 ms | 944.7 KiB | 548.0 KiB | worked_on 75, useful 75 |
| `io.protocol_session` | small | a session per call | 6.5 ms | reference | 6.59 ms | 48.8 KiB | 476.0 KiB | handshakes 95, refused_then_repeated 0, most_sessions_open 3, mean_wait_ms 160 |
| `io.protocol_session` | small | kept sessions | 6.03 ms | 0.93 (see facts) | 6.04 ms | 55.1 KiB | 416.0 KiB | handshakes 16, refused_then_repeated 2, most_sessions_open 6, mean_wait_ms 71.6 |
| `io.protocol_session` | medium | a session per call | 70.3 ms | reference | 70.4 ms | 440.2 KiB | 616.0 KiB | handshakes 1608, refused_then_repeated 0, most_sessions_open 7, mean_wait_ms 160 |
| `io.protocol_session` | medium | kept sessions | 53.2 ms | 0.76 (see facts) | 53.5 ms | 394.6 KiB | 588.0 KiB | handshakes 127, refused_then_repeated 65, most_sessions_open 30, mean_wait_ms 57.8 |
| `io.protocol_session` | large | a session per call | 212 ms | reference | 211 ms | 1.1 MiB | 1.6 MiB | handshakes 4950, refused_then_repeated 0, most_sessions_open 10, mean_wait_ms 160 |
| `io.protocol_session` | large | kept sessions | 156 ms | 0.74 (see facts) | 159 ms | 984.6 KiB | 1.4 MiB | handshakes 319, refused_then_repeated 148, most_sessions_open 52, mean_wait_ms 54.8 |
| `io.replayable_body` | small | stream only | 9.23 ms | reference | 9.25 ms | 16.8 KiB | 0 B | uploads 40, sources_made 61 |
| `io.replayable_body` | small | hold small ones | 9.11 ms | 0.99 | 9.11 ms | 108.3 KiB | 0 B | uploads 40, sources_made 44 |
| `io.replayable_body` | medium | stream only | 77.6 ms | reference | 77.8 ms | 56.4 KiB | 120.0 KiB | uploads 400, sources_made 604 |
| `io.replayable_body` | medium | hold small ones | 76.3 ms | 0.98 | 76.3 ms | 170.6 KiB | 140.0 KiB | uploads 400, sources_made 433 |
| `io.replayable_body` | large | stream only | 238 ms | reference | 239 ms | 145.0 KiB | 176.0 KiB | uploads 1200, sources_made 1788 |
| `io.replayable_body` | large | hold small ones | 237 ms | 0.99 | 237 ms | 258.2 KiB | 180.0 KiB | uploads 1200, sources_made 1306 |
| `io.resumable_upload` | small | start over | 11.1 ms | reference | 5.5 ms | 393.3 KiB | 0 B | bytes_sent 3.21126e+06 |
| `io.resumable_upload` | small | resume | 10.8 ms | 0.97 (see facts) | 3.94 ms | 514.9 KiB | 4.0 KiB | bytes_sent 1.04858e+06 |
| `io.resumable_upload` | medium | start over | 29.1 ms | reference | 25.1 ms | 393.3 KiB | 168.0 KiB | bytes_sent 2.59523e+07 |
| `io.resumable_upload` | medium | resume | 18.3 ms | 0.63 (see facts) | 14.3 ms | 515.2 KiB | 0 B | bytes_sent 8.38861e+06 |
| `io.resumable_upload` | large | start over | 480 ms | reference | 196 ms | 393.1 KiB | 0 B | bytes_sent 2.07946e+08 |
| `io.resumable_upload` | large | resume | 149 ms | 0.31 (see facts) | 110 ms | 515.2 KiB | 0 B | bytes_sent 6.71089e+07 |
| `io.resume_position` | small | from the beginning | 5.32 ms | reference | 5.22 ms | 1.7 MiB | 0 B | lines_delivered 18000, lines_kept 4000 |
| `io.resume_position` | small | from the saved position | 57.6 ms | 10.82 | 9.71 ms | 1.7 MiB | 0 B | lines_delivered 4000, lines_kept 4000 |
| `io.resume_position` | medium | from the beginning | 57.3 ms | reference | 58.3 ms | 16.7 MiB | 4.0 KiB | lines_delivered 180000, lines_kept 40000 |
| `io.resume_position` | medium | from the saved position | 72.6 ms | 1.27 | 30.8 ms | 7.5 MiB | 4.0 KiB | lines_delivered 40000, lines_kept 40000 |
| `io.resume_position` | large | from the beginning | 196 ms | reference | 195 ms | 47.8 MiB | 4.0 KiB | lines_delivered 540000, lines_kept 120000 |
| `io.resume_position` | large | from the saved position | 182 ms | 0.93 | 95.8 ms | 22.0 MiB | 0 B | lines_delivered 120000, lines_kept 120000 |
| `io.revisit_interval` | small | every 24 h | 5.1 ms | reference | 5.13 ms | 26.2 KiB | 0 B | visits 3000, most_in_one_hour 50, stale_share 0.0715 |
| `io.revisit_interval` | small | 4 h to 14 days | 4.17 ms | 0.82 (see facts) | 4.21 ms | 93.1 KiB | 12.0 KiB | visits 1552, most_in_one_hour 14, stale_share 0.057 |
| `io.revisit_interval` | medium | every 24 h | 54.7 ms | reference | 54.7 ms | 131.2 KiB | 96.0 KiB | visits 30000, most_in_one_hour 500, stale_share 0.1145 |
| `io.revisit_interval` | medium | 4 h to 14 days | 60.8 ms | 1.11 (see facts) | 60.9 ms | 273.7 KiB | 104.0 KiB | visits 21519, most_in_one_hour 89, stale_share 0.09 |
| `io.revisit_interval` | large | every 24 h | 176 ms | reference | 176 ms | 387.4 KiB | 320.0 KiB | visits 90000, most_in_one_hour 1500, stale_share 0.1137 |
| `io.revisit_interval` | large | 4 h to 14 days | 190 ms | 1.08 (see facts) | 189 ms | 537.4 KiB | 512.0 KiB | visits 63781, most_in_one_hour 262, stale_share 0.0943 |
| `io.settled_content` | small | fixed pause | 316 us | reference | 313 us | 10.3 KiB | 188.0 KiB | waited_s 160, readings 20 |
| `io.settled_content` | small | settled text | 2.75 ms | 8.71 (see facts) | 2.77 ms | 11.6 KiB | 536.0 KiB | waited_s 39.2, readings 177 |
| `io.settled_content` | medium | fixed pause | 1.14 ms | reference | 1.15 ms | 11.0 KiB | 376.0 KiB | waited_s 800, readings 100 |
| `io.settled_content` | medium | settled text | 13.2 ms | 11.53 (see facts) | 13.3 ms | 12.3 KiB | 344.0 KiB | waited_s 197.8, readings 891 |
| `io.settled_content` | large | fixed pause | 4.08 ms | reference | 4.08 ms | 13.3 KiB | 292.0 KiB | waited_s 3200, readings 400 |
| `io.settled_content` | large | settled text | 49.8 ms | 12.19 (see facts) | 50.2 ms | 14.6 KiB | 516.0 KiB | waited_s 807.2, readings 3629 |
| `io.settled_content` | all_late | fixed pause | 1.11 ms | reference | 1.12 ms | 11.0 KiB | 236.0 KiB | waited_s 800, readings 100 |
| `io.settled_content` | all_late | settled text | 44.9 ms | 40.30 (see facts) | 45.5 ms | 12.3 KiB | 444.0 KiB | waited_s 837, readings 3448 |
| `io.skip_recompress` | small | unpack and pack | 10.7 ms | reference | 10.8 ms | 597.4 KiB | 24.0 KiB | times_unpacked 4, bytes_sent 187142 |
| `io.skip_recompress` | small | pass through | 310 us | 0.03 | 312 us | 241.3 KiB | 68.0 KiB | times_unpacked 1, bytes_sent 187142 |
| `io.skip_recompress` | medium | unpack and pack | 90.3 ms | reference | 90.5 ms | 3.1 MiB | 360.0 KiB | times_unpacked 4, bytes_sent 1.485e+06 |
| `io.skip_recompress` | medium | pass through | 3.16 ms | 0.03 | 3.17 ms | 2.4 MiB | 152.0 KiB | times_unpacked 1, bytes_sent 1.485e+06 |
| `io.skip_recompress` | large | unpack and pack | 363 ms | reference | 364 ms | 12.3 MiB | 4.0 KiB | times_unpacked 4, bytes_sent 5.94652e+06 |
| `io.skip_recompress` | large | pass through | 13.2 ms | 0.04 | 13.3 ms | 9.4 MiB | 240.0 KiB | times_unpacked 1, bytes_sent 5.94652e+06 |
| `io.staged_tree` | small | a request per file | 6.12 ms | reference | 6.5 ms | 43.9 KiB | 0 B | round_trips 20, bytes_sent 5850 |
| `io.staged_tree` | small | one stream | 5.76 ms | 0.94 (see facts) | 5.91 ms | 140.5 KiB | 0 B | round_trips 1, bytes_sent 19516 |
| `io.staged_tree` | medium | a request per file | 63.3 ms | reference | 66.5 ms | 192.7 KiB | 160.0 KiB | round_trips 212, bytes_sent 132688 |
| `io.staged_tree` | medium | one stream | 58 ms | 0.92 (see facts) | 64.3 ms | 408.6 KiB | 0 B | round_trips 1, bytes_sent 314976 |
| `io.staged_tree` | large | a request per file | 296 ms | reference | 309 ms | 784.8 KiB | 0 B | round_trips 1022, bytes_sent 661868 |
| `io.staged_tree` | large | one stream | 295 ms | 0.99 (see facts) | 330 ms | 1.2 MiB | 0 B | round_trips 1, bytes_sent 1.54907e+06 |
| `io.staged_tree` | few-large-files | a request per file | 5.43 ms | reference | 5.73 ms | 4.1 MiB | 0 B | round_trips 5, bytes_sent 2.80091e+06 |
| `io.staged_tree` | few-large-files | one stream | 10.6 ms | 1.95 (see facts) | 12.4 ms | 2.7 MiB | 4.0 KiB | round_trips 1, bytes_sent 2.80517e+06 |
| `io.staged_tree` | two-of-many | a request per file | 562 us | reference | 577 us | 32.3 KiB | 0 B | round_trips 2, bytes_sent 1282 |
| `io.staged_tree` | two-of-many | one stream | 48.4 ms | 86.10 (see facts) | 54.5 ms | 381.1 KiB | 0 B | round_trips 1, bytes_sent 314976 |
| `io.stream_heartbeat` | small | silent | 121 ms | reference | 991 us | 8.7 KiB | 336.0 KiB | longest_silence_ms 120.7, beats 0 |
| `io.stream_heartbeat` | small | heartbeat | 123 ms | 1.02 (see facts) | 2.92 ms | 11.2 KiB | 312.0 KiB | longest_silence_ms 21, beats 5 |
| `io.stream_heartbeat` | medium | silent | 242 ms | reference | 1.48 ms | 18.4 KiB | 348.0 KiB | longest_silence_ms 120.7, beats 0 |
| `io.stream_heartbeat` | medium | heartbeat | 252 ms | 1.04 (see facts) | 11.1 ms | 20.8 KiB | 212.0 KiB | longest_silence_ms 20.8, beats 10 |
| `io.stream_heartbeat` | large | silent | 611 ms | reference | 8.87 ms | 267.9 KiB | 624.0 KiB | longest_silence_ms 120.9, beats 0 |
| `io.stream_heartbeat` | large | heartbeat | 732 ms | 1.20 (see facts) | 132 ms | 270.3 KiB | 592.0 KiB | longest_silence_ms 20.8, beats 25 |
| `io.streamed_archive` | small | whole in memory | 15.9 ms | reference | 16 ms | 593.1 KiB | 128.0 KiB | archive_bytes 259046, largest_piece 259046 |
| `io.streamed_archive` | small | while sending | 12.2 ms | 0.77 | 12.3 ms | 583.0 KiB | 24.0 KiB | archive_bytes 259318, largest_piece 129424 |
| `io.streamed_archive` | small | while sending, compress all | 16.1 ms | 1.02 | 16.1 ms | 613.2 KiB | 88.0 KiB | archive_bytes 259398, largest_piece 128606 |
| `io.streamed_archive` | medium | whole in memory | 175 ms | reference | 177 ms | 4.4 MiB | 1.8 MiB | archive_bytes 2.54841e+06, largest_piece 2.54841e+06 |
| `io.streamed_archive` | medium | while sending | 130 ms | 0.74 | 130 ms | 1.7 MiB | 0 B | archive_bytes 2.54815e+06, largest_piece 101003 |
| `io.streamed_archive` | medium | while sending, compress all | 173 ms | 0.99 | 173 ms | 2.1 MiB | 0 B | archive_bytes 2.54877e+06, largest_piece 116145 |
| `io.streamed_archive` | large | whole in memory | 518 ms | reference | 521 ms | 10.3 MiB | 2.8 MiB | archive_bytes 7.63606e+06, largest_piece 7.63606e+06 |
| `io.streamed_archive` | large | while sending | 386 ms | 0.75 | 387 ms | 2.6 MiB | 4.0 KiB | archive_bytes 7.63457e+06, largest_piece 99822 |
| `io.streamed_archive` | large | while sending, compress all | 519 ms | 1.00 | 522 ms | 3.1 MiB | 4.0 KiB | archive_bytes 7.63641e+06, largest_piece 114993 |
| `io.streamed_member` | small | body built whole | 1.57 ms | reference | 1.62 ms | 1.0 MiB | 656.0 KiB | - |
| `io.streamed_member` | small | member streamed | 701 us | 0.45 (see facts) | 703 us | 583.1 KiB | 176.0 KiB | - |
| `io.streamed_member` | medium | body built whole | 33.5 ms | reference | 33.5 ms | 20.3 MiB | 15.3 MiB | - |
| `io.streamed_member` | medium | member streamed | 10.4 ms | 0.31 (see facts) | 10.7 ms | 839.2 KiB | 52.0 KiB | - |
| `io.streamed_member` | large | body built whole | 197 ms | reference | 203 ms | 122.1 MiB | 89.6 MiB | - |
| `io.streamed_member` | large | member streamed | 63.1 ms | 0.32 (see facts) | 65.6 ms | 839.2 KiB | 168.0 KiB | - |
| `io.streamed_member` | tiny | body built whole | 13.7 us | reference | 14 us | 5.6 KiB | 92.0 KiB | - |
| `io.streamed_member` | tiny | member streamed | 20.8 us | 1.52 (see facts) | 20.4 us | 7.4 KiB | 80.0 KiB | - |
| `io.trusted_change_list` | small | fetch everything | 4.03 ms | reference | 4.04 ms | 27.4 KiB | 0 B | fetches 1600 |
| `io.trusted_change_list` | small | trust proven dates | 10.6 ms | 2.63 (see facts) | 10.7 ms | 39.1 KiB | 68.0 KiB | fetches 1361 |
| `io.trusted_change_list` | medium | fetch everything | 42.5 ms | reference | 42.6 ms | 101.7 KiB | 20.0 KiB | fetches 16000 |
| `io.trusted_change_list` | medium | trust proven dates | 91 ms | 2.14 (see facts) | 92.4 ms | 143.0 KiB | 40.0 KiB | fetches 9056 |
| `io.trusted_change_list` | large | fetch everything | 129 ms | reference | 130 ms | 188.8 KiB | 100.0 KiB | fetches 48000 |
| `io.trusted_change_list` | large | trust proven dates | 295 ms | 2.29 (see facts) | 295 ms | 255.9 KiB | 92.0 KiB | fetches 25646 |
| `io.windowed_fetch` | small | one by one | 15.7 ms | reference | 2.06 ms | 9.6 KiB | 396.0 KiB | most_objects_held 1 |
| `io.windowed_fetch` | small | window of 8 | 3.4 ms | 0.22 | 1.15 ms | 18.5 KiB | 524.0 KiB | most_objects_held 6 |
| `io.windowed_fetch` | medium | one by one | 61.5 ms | reference | 7.72 ms | 12.6 KiB | 468.0 KiB | most_objects_held 1 |
| `io.windowed_fetch` | medium | window of 8 | 9.89 ms | 0.16 | 3.2 ms | 25.3 KiB | 336.0 KiB | most_objects_held 8 |
| `io.windowed_fetch` | large | one by one | 148 ms | reference | 15.3 ms | 18.2 KiB | 324.0 KiB | most_objects_held 1 |
| `io.windowed_fetch` | large | window of 8 | 25.1 ms | 0.17 | 7.09 ms | 30.7 KiB | 448.0 KiB | most_objects_held 8 |
| `measurement.abandoned_resources` | small | held too long | 5.52 ms | reference | 5.52 ms | 28.5 KiB | 160.0 KiB | lost 10, false_alarms 3, lines_to_read 13 |
| `measurement.abandoned_resources` | small | lease watch | 8.34 ms | 1.51 (see facts) | 8.17 ms | 80.5 KiB | 144.0 KiB | lost 10, false_alarms 0, lines_to_read 2 |
| `measurement.abandoned_resources` | medium | held too long | 50.1 ms | reference | 51 ms | 55.4 KiB | 252.0 KiB | lost 106, false_alarms 3, lines_to_read 109 |
| `measurement.abandoned_resources` | medium | lease watch | 77.1 ms | 1.54 (see facts) | 78.9 ms | 382.2 KiB | 320.0 KiB | lost 106, false_alarms 0, lines_to_read 2 |
| `measurement.abandoned_resources` | large | held too long | 247 ms | reference | 249 ms | 182.2 KiB | 256.0 KiB | lost 493, false_alarms 3, lines_to_read 496 |
| `measurement.abandoned_resources` | large | lease watch | 367 ms | 1.48 (see facts) | 368 ms | 1.5 MiB | 452.0 KiB | lost 493, false_alarms 0, lines_to_read 2 |
| `measurement.affected_tests` | small | all tests | 67.7 us | reference | 67.8 us | 3.4 KiB | 36.0 KiB | share_top_layer 1, share_middle 1, share_bottom 1, share_hub 1, share_unknown_file 1 |
| `measurement.affected_tests` | small | selected by imports | 3.13 ms | 46.14 (see facts) | 3.13 ms | 61.3 KiB | 164.0 KiB | share_top_layer 0.02, share_middle 0.12, share_bottom 0.59, share_hub 1, share_unknown_file 1 |
| `measurement.affected_tests` | medium | all tests | 334 us | reference | 333 us | 12.3 KiB | 16.0 KiB | share_top_layer 1, share_middle 1, share_bottom 1, share_hub 1, share_unknown_file 1 |
| `measurement.affected_tests` | medium | selected by imports | 15 ms | 45.04 (see facts) | 15.3 ms | 246.1 KiB | 0 B | share_top_layer 0, share_middle 0.03, share_bottom 0.07, share_hub 1, share_unknown_file 1 |
| `measurement.affected_tests` | large | all tests | 1.31 ms | reference | 1.36 ms | 47.2 KiB | 136.0 KiB | share_top_layer 1, share_middle 1, share_bottom 1, share_hub 1, share_unknown_file 1 |
| `measurement.affected_tests` | large | selected by imports | 59.6 ms | 45.55 (see facts) | 59.2 ms | 939.1 KiB | 0 B | share_top_layer 0, share_middle 0, share_bottom 0.01, share_hub 1, share_unknown_file 1 |
| `measurement.aged_session_check` | small | fresh sessions only | 327 us | reference | 327 us | 3.8 KiB | 0 B | slow_states_planted 13, found 0 |
| `measurement.aged_session_check` | small | fresh and aged | 1.8 ms | 5.50 (see facts) | 1.8 ms | 18.8 KiB | 0 B | slow_states_planted 13, found 13 |
| `measurement.aged_session_check` | medium | fresh sessions only | 2.66 ms | reference | 2.73 ms | 17.2 KiB | 0 B | slow_states_planted 107, found 0 |
| `measurement.aged_session_check` | medium | fresh and aged | 14.3 ms | 5.36 (see facts) | 14.3 ms | 99.5 KiB | 0 B | slow_states_planted 107, found 107 |
| `measurement.aged_session_check` | large | fresh sessions only | 20.1 ms | reference | 20.1 ms | 120.7 KiB | 160.0 KiB | slow_states_planted 856, found 0 |
| `measurement.aged_session_check` | large | fresh and aged | 105 ms | 5.25 (see facts) | 105 ms | 515.6 KiB | 356.0 KiB | slow_states_planted 856, found 856 |
| `measurement.allocation_failure_sweep` | small | two tests | 63.4 us | reference | 63.4 us | 14.0 KiB | 0 B | weak_found 0, of 3 |
| `measurement.allocation_failure_sweep` | small | sweep | 11.6 ms | 182.65 (see facts) | 11.7 ms | 22.0 KiB | 0 B | weak_found 3, of 3 |
| `measurement.allocation_failure_sweep` | medium | two tests | 166 us | reference | 166 us | 39.4 KiB | 0 B | weak_found 0, of 3 |
| `measurement.allocation_failure_sweep` | medium | sweep | 21.8 ms | 131.83 (see facts) | 21.9 ms | 66.5 KiB | 0 B | weak_found 3, of 3 |
| `measurement.allocation_failure_sweep` | large | two tests | 620 us | reference | 623 us | 147.0 KiB | 192.0 KiB | weak_found 0, of 3 |
| `measurement.allocation_failure_sweep` | large | sweep | 167 ms | 269.18 (see facts) | 167 ms | 263.1 KiB | 160.0 KiB | weak_found 3, of 3 |
| `measurement.allocation_profile` | small | getsizeof | 255 us | reference | 250 us | 1.0 MiB | 0 B | error_pct 99.2 |
| `measurement.allocation_profile` | small | traced | 11.2 ms | 43.77 (see facts) | 11.5 ms | 1.0 MiB | 496.0 KiB | error_pct 0 |
| `measurement.allocation_profile` | medium | getsizeof | 2.64 ms | reference | 2.69 ms | 10.2 MiB | 8.9 MiB | error_pct 99.2 |
| `measurement.allocation_profile` | medium | traced | 77.6 ms | 29.40 (see facts) | 78.8 ms | 10.3 MiB | 14.7 MiB | error_pct 0 |
| `measurement.allocation_profile` | large | getsizeof | 5.34 ms | reference | 5.34 ms | 20.3 MiB | 19.4 MiB | error_pct 99.2 |
| `measurement.allocation_profile` | large | traced | 150 ms | 28.20 (see facts) | 151 ms | 20.7 MiB | 31.8 MiB | error_pct 0 |
| `measurement.arm_state_reset` | small | back to back | 1.98 ms | reference | 1.97 ms | 7.3 KiB | 0 B | rows_read_first_arm 750, rows_read_last_arm 1250 |
| `measurement.arm_state_reset` | small | fresh state | 3.44 ms | 1.74 (see facts) | 3.38 ms | 266.9 KiB | 512.0 KiB | rows_read_first_arm 750, rows_read_last_arm 750 |
| `measurement.arm_state_reset` | medium | back to back | 33.3 ms | reference | 33.5 ms | 7.3 KiB | 228.0 KiB | rows_read_first_arm 15000, rows_read_last_arm 30000 |
| `measurement.arm_state_reset` | medium | fresh state | 30.3 ms | 0.91 (see facts) | 30.3 ms | 267.0 KiB | 392.0 KiB | rows_read_first_arm 15000, rows_read_last_arm 15000 |
| `measurement.arm_state_reset` | large | back to back | 134 ms | reference | 134 ms | 7.3 KiB | 1.8 MiB | rows_read_first_arm 60000, rows_read_last_arm 120000 |
| `measurement.arm_state_reset` | large | fresh state | 114 ms | 0.85 (see facts) | 116 ms | 266.8 KiB | 1.1 MiB | rows_read_first_arm 60000, rows_read_last_arm 60000 |
| `measurement.at_risk_slice` | small | average only | 138 us | reference | 138 us | 42.2 KiB | 0 B | losses_passed 2, harmless_refused 0, changes 4 |
| `measurement.at_risk_slice` | small | average and slice | 1.36 ms | 9.88 (see facts) | 1.33 ms | 73.8 KiB | 116.0 KiB | losses_passed 0, harmless_refused 0, changes 4 |
| `measurement.at_risk_slice` | medium | average only | 1.32 ms | reference | 1.34 ms | 201.4 KiB | 172.0 KiB | losses_passed 3, harmless_refused 0, changes 6 |
| `measurement.at_risk_slice` | medium | average and slice | 12.3 ms | 9.28 (see facts) | 12.3 ms | 497.0 KiB | 468.0 KiB | losses_passed 0, harmless_refused 0, changes 6 |
| `measurement.at_risk_slice` | large | average only | 9.42 ms | reference | 9.36 ms | 1.3 MiB | 1.4 MiB | losses_passed 3, harmless_refused 0, changes 6 |
| `measurement.at_risk_slice` | large | average and slice | 65.7 ms | 6.98 (see facts) | 64.6 ms | 2.2 MiB | 1.9 MiB | losses_passed 0, harmless_refused 0, changes 6 |
| `measurement.backlog_drain` | small | jobs over total time | 7.16 us | reference | 7.17 us | 3.0 KiB | 0 B | error_pct 60.5 |
| `measurement.backlog_drain` | small | window of the drain | 3.38 ms | 471.94 (see facts) | 3.39 ms | 112.2 KiB | 0 B | error_pct 1 |
| `measurement.backlog_drain` | medium | jobs over total time | 39.1 us | reference | 39.2 us | 16.0 KiB | 0 B | error_pct 37.3 |
| `measurement.backlog_drain` | medium | window of the drain | 5.85 ms | 149.33 (see facts) | 5.85 ms | 235.5 KiB | 12.0 KiB | error_pct 2.4 |
| `measurement.backlog_drain` | large | jobs over total time | 1.04 ms | reference | 1.07 ms | 343.0 KiB | 0 B | error_pct 0.3 |
| `measurement.backlog_drain` | large | window of the drain | 12.1 ms | 11.65 (see facts) | 12.2 ms | 3.0 MiB | 2.5 MiB | error_pct 0 |
| `measurement.balanced_order` | small | rotation | 469 us | reference | 469 us | 37.0 KiB | 4.0 KiB | false_difference_pct 39.33 |
| `measurement.balanced_order` | small | balanced | 503 us | 1.07 (see facts) | 504 us | 66.1 KiB | 160.0 KiB | false_difference_pct 0 |
| `measurement.balanced_order` | medium | rotation | 2.81 ms | reference | 2.8 ms | 196.9 KiB | 0 B | false_difference_pct 39.73 |
| `measurement.balanced_order` | medium | balanced | 3.01 ms | 1.07 (see facts) | 3.02 ms | 396.3 KiB | 164.0 KiB | false_difference_pct 0 |
| `measurement.balanced_order` | large | rotation | 36.1 ms | reference | 36.1 ms | 5.7 MiB | 5.1 MiB | false_difference_pct 39.92 |
| `measurement.balanced_order` | large | balanced | 41.8 ms | 1.16 (see facts) | 41.9 ms | 11.4 MiB | 10.7 MiB | false_difference_pct 0 |
| `measurement.cache_scope_inventory` | small | search by name | 50.8 us | reference | 51 us | 4.4 KiB | 52.0 KiB | shared_containers_found 15 |
| `measurement.cache_scope_inventory` | small | read the code | 2.88 ms | 56.75 (see facts) | 2.89 ms | 293.3 KiB | 28.0 KiB | shared_containers_found 80 |
| `measurement.cache_scope_inventory` | medium | search by name | 389 us | reference | 391 us | 10.5 KiB | 0 B | shared_containers_found 104 |
| `measurement.cache_scope_inventory` | medium | read the code | 23 ms | 59.12 (see facts) | 23.1 ms | 2.2 MiB | 2.0 MiB | shared_containers_found 600 |
| `measurement.cache_scope_inventory` | large | search by name | 1.54 ms | reference | 1.58 ms | 33.3 KiB | 136.0 KiB | shared_containers_found 388 |
| `measurement.cache_scope_inventory` | large | read the code | 94.6 ms | 61.28 (see facts) | 94.8 ms | 8.7 MiB | 9.2 MiB | shared_containers_found 2400 |
| `measurement.cache_value_bound` | small | one cache per size | 2.87 ms | reference | 2.91 ms | 22.7 KiB | 0 B | caches_built 16, ceiling_pct 81.1 |
| `measurement.cache_value_bound` | small | one pass | 1.17 ms | 0.41 (see facts) | 1.17 ms | 29.9 KiB | 4.0 KiB | caches_built 0, ceiling_pct 81.1 |
| `measurement.cache_value_bound` | medium | one cache per size | 57.6 ms | reference | 57.6 ms | 335.2 KiB | 80.0 KiB | caches_built 16, ceiling_pct 84 |
| `measurement.cache_value_bound` | medium | one pass | 28.3 ms | 0.49 (see facts) | 28.5 ms | 472.2 KiB | 240.0 KiB | caches_built 0, ceiling_pct 84 |
| `measurement.cache_value_bound` | large | one cache per size | 297 ms | reference | 297 ms | 1.3 MiB | 364.0 KiB | caches_built 16, ceiling_pct 85 |
| `measurement.cache_value_bound` | large | one pass | 165 ms | 0.56 (see facts) | 165 ms | 2.0 MiB | 1.3 MiB | caches_built 0, ceiling_pct 85 |
| `measurement.cancellation_sweep` | small | one cancellation | 3.17 ms | reference | 3.19 ms | 13.7 KiB | 40.0 KiB | places_found_faulty 0, places_found_sound 0 |
| `measurement.cancellation_sweep` | small | sweep | 4.74 ms | 1.49 (see facts) | 4.97 ms | 71.0 KiB | 136.0 KiB | places_found_faulty 2, places_found_sound 0 |
| `measurement.cancellation_sweep` | medium | one cancellation | 3.22 ms | reference | 3.49 ms | 13.7 KiB | 128.0 KiB | places_found_faulty 0, places_found_sound 0 |
| `measurement.cancellation_sweep` | medium | sweep | 17 ms | 5.27 (see facts) | 17.4 ms | 148.1 KiB | 212.0 KiB | places_found_faulty 2, places_found_sound 0 |
| `measurement.cancellation_sweep` | large | one cancellation | 3.32 ms | reference | 3.49 ms | 13.7 KiB | 204.0 KiB | places_found_faulty 0, places_found_sound 0 |
| `measurement.cancellation_sweep` | large | sweep | 309 ms | 93.11 (see facts) | 311 ms | 253.9 KiB | 356.0 KiB | places_found_faulty 2, places_found_sound 0 |
| `measurement.capped_presence` | small | set of names | 1.29 ms | reference | 1.3 ms | 76.9 KiB | 20.0 KiB | count 2000, exact 1, names_kept 2000 |
| `measurement.capped_presence` | small | capped digests | 5.95 ms | 4.62 (see facts) | 5.99 ms | 225.5 KiB | 112.0 KiB | count 2000, exact 1, names_kept 0 |
| `measurement.capped_presence` | medium | set of names | 5.31 ms | reference | 5.31 ms | 304.9 KiB | 460.0 KiB | count 8000, exact 1, names_kept 8000 |
| `measurement.capped_presence` | medium | capped digests | 24.4 ms | 4.60 (see facts) | 24.5 ms | 896.6 KiB | 956.0 KiB | count 8000, exact 1, names_kept 0 |
| `measurement.capped_presence` | large | set of names | 47.2 ms | reference | 47.5 ms | 2.8 MiB | 2.6 MiB | count 60000, exact 1, names_kept 60000 |
| `measurement.capped_presence` | large | capped digests | 189 ms | 4.01 (see facts) | 190 ms | 992.3 KiB | 640.0 KiB | count 10000, exact 0, names_kept 0 |
| `measurement.changed_only` | small | score all | 9.39 ms | reference | 9.39 ms | 26.5 KiB | 4.0 KiB | scorer_calls 2400, error_pct_of_effect 61.8 |
| `measurement.changed_only` | small | score changed | 1.37 ms | 0.15 (see facts) | 1.37 ms | 33.8 KiB | 80.0 KiB | scorer_calls 200, error_pct_of_effect 19.3 |
| `measurement.changed_only` | medium | score all | 46.1 ms | reference | 46.1 ms | 26.5 KiB | 140.0 KiB | scorer_calls 12000, error_pct_of_effect 23.2 |
| `measurement.changed_only` | medium | score changed | 6.61 ms | 0.14 (see facts) | 6.66 ms | 60.3 KiB | 0 B | scorer_calls 1000, error_pct_of_effect 9.7 |
| `measurement.changed_only` | large | score all | 231 ms | reference | 232 ms | 26.5 KiB | 128.0 KiB | scorer_calls 60000, error_pct_of_effect 13.4 |
| `measurement.changed_only` | large | score changed | 34.1 ms | 0.15 (see facts) | 34.3 ms | 165.3 KiB | 136.0 KiB | scorer_calls 5000, error_pct_of_effect 5.6 |
| `measurement.comparable_runs` | small | file names | 197 us | reference | 197 us | 2.8 KiB | 76.0 KiB | wrongly_compared 61, different_pairs 61 |
| `measurement.comparable_runs` | small | manifests | 1.35 ms | 6.84 (see facts) | 1.35 ms | 9.8 KiB | 0 B | wrongly_compared 0, different_pairs 61 |
| `measurement.comparable_runs` | medium | file names | 1.97 ms | reference | 1.98 ms | 16.4 KiB | 0 B | wrongly_compared 659, different_pairs 659 |
| `measurement.comparable_runs` | medium | manifests | 13.2 ms | 6.70 (see facts) | 13.2 ms | 48.9 KiB | 0 B | wrongly_compared 0, different_pairs 659 |
| `measurement.comparable_runs` | large | file names | 21.4 ms | reference | 21.3 ms | 175.8 KiB | 284.0 KiB | wrongly_compared 6659, different_pairs 6659 |
| `measurement.comparable_runs` | large | manifests | 134 ms | 6.25 (see facts) | 133 ms | 271.1 KiB | 172.0 KiB | wrongly_compared 0, different_pairs 6659 |
| `measurement.context_across_queue` | small | new root in the worker | 2.44 ms | reference | 2.47 ms | 248.0 KiB | 44.0 KiB | attempts_joined_to_request 0, queue_wait_spans 0 |
| `measurement.context_across_queue` | small | identity stored with the job | 3.82 ms | 1.56 (see facts) | 3.82 ms | 361.1 KiB | 284.0 KiB | attempts_joined_to_request 1, queue_wait_spans 305 |
| `measurement.context_across_queue` | medium | new root in the worker | 24.8 ms | reference | 24.8 ms | 2.3 MiB | 2.1 MiB | attempts_joined_to_request 0, queue_wait_spans 0 |
| `measurement.context_across_queue` | medium | identity stored with the job | 38.5 ms | 1.55 (see facts) | 38.7 ms | 3.4 MiB | 3.4 MiB | attempts_joined_to_request 1, queue_wait_spans 3042 |
| `measurement.context_across_queue` | large | new root in the worker | 98.3 ms | reference | 98.4 ms | 8.7 MiB | 9.3 MiB | attempts_joined_to_request 0, queue_wait_spans 0 |
| `measurement.context_across_queue` | large | identity stored with the job | 154 ms | 1.57 (see facts) | 155 ms | 13.0 MiB | 13.8 MiB | attempts_joined_to_request 1, queue_wait_spans 11920 |
| `measurement.cost_per_success` | small | total / requests | 6.77 us | reference | 6.73 us | 2.2 KiB | 0 B | worst_error_pct 84.78 |
| `measurement.cost_per_success` | small | per success | 876 us | 129.45 (see facts) | 893 us | 3.5 KiB | 52.0 KiB | worst_error_pct 0 |
| `measurement.cost_per_success` | medium | total / requests | 27.7 us | reference | 27.9 us | 7.8 KiB | 0 B | worst_error_pct 71.72 |
| `measurement.cost_per_success` | medium | per success | 19.6 ms | 707.79 (see facts) | 19.6 ms | 11.9 KiB | 0 B | worst_error_pct 0 |
| `measurement.cost_per_success` | large | total / requests | 29.1 us | reference | 28.9 us | 7.8 KiB | 104.0 KiB | worst_error_pct 65.07 |
| `measurement.cost_per_success` | large | per success | 202 ms | 6918.45 (see facts) | 199 ms | 48.7 KiB | 52.0 KiB | worst_error_pct 0 |
| `measurement.cpu_and_wall` | small | one look at the clock | 1.21 ms | reference | 1.21 ms | 1.1 KiB | 0 B | worst_error_pct 0.5, kinds_told 0 |
| `measurement.cpu_and_wall` | small | calibrated loops | 58.2 ms | 48.16 (see facts) | 58.2 ms | 1.7 KiB | 0 B | worst_error_pct 0.2, kinds_told 2 |
| `measurement.cpu_and_wall` | medium | one look at the clock | 5.21 ms | reference | 5.21 ms | 1.1 KiB | 0 B | worst_error_pct 0.6, kinds_told 0 |
| `measurement.cpu_and_wall` | medium | calibrated loops | 619 ms | 118.81 (see facts) | 619 ms | 1.7 KiB | 0 B | worst_error_pct 0.4, kinds_told 2 |
| `measurement.cpu_and_wall` | large | one look at the clock | 32.4 ms | reference | 2.17 ms | 1.1 KiB | 0 B | worst_error_pct 0.8, kinds_told 0 |
| `measurement.cpu_and_wall` | large | calibrated loops | 1.32 s | 40.86 (see facts) | 293 ms | 1.7 KiB | 4.0 KiB | worst_error_pct 1.3, kinds_told 2 |
| `measurement.deferred_work_window` | small | until it returns | 372 us | reference | 372 us | 20.1 KiB | 0 B | cost_found_pct 26.5 |
| `measurement.deferred_work_window` | small | until it settles | 7.06 ms | 19.00 (see facts) | 7.02 ms | 20.8 KiB | 16.0 KiB | cost_found_pct 100 |
| `measurement.deferred_work_window` | medium | until it returns | 3.72 ms | reference | 3.67 ms | 189.9 KiB | 264.0 KiB | cost_found_pct 26.9 |
| `measurement.deferred_work_window` | medium | until it settles | 69.2 ms | 18.59 (see facts) | 69.6 ms | 190.6 KiB | 324.0 KiB | cost_found_pct 100 |
| `measurement.deferred_work_window` | large | until it returns | 17.8 ms | reference | 17.5 ms | 970.2 KiB | 1.0 MiB | cost_found_pct 26.9 |
| `measurement.deferred_work_window` | large | until it settles | 343 ms | 19.22 (see facts) | 354 ms | 970.9 KiB | 1.0 MiB | cost_found_pct 100 |
| `measurement.differential_test` | small | examples by hand | 13.1 us | reference | 13.3 us | 2.8 KiB | 0 B | mistakes_found 0, of 5 |
| `measurement.differential_test` | small | generated inputs | 6.52 ms | 495.67 (see facts) | 6.66 ms | 15.2 KiB | 0 B | mistakes_found 5, of 5 |
| `measurement.differential_test` | medium | examples by hand | 13.1 us | reference | 13.2 us | 2.8 KiB | 96.0 KiB | mistakes_found 0, of 5 |
| `measurement.differential_test` | medium | generated inputs | 33.2 ms | 2522.06 (see facts) | 33.1 ms | 15.2 KiB | 0 B | mistakes_found 5, of 5 |
| `measurement.differential_test` | large | examples by hand | 13.1 us | reference | 13.1 us | 2.8 KiB | 0 B | mistakes_found 0, of 5 |
| `measurement.differential_test` | large | generated inputs | 199 ms | 15228.63 (see facts) | 199 ms | 15.2 KiB | 44.0 KiB | mistakes_found 5, of 5 |
| `measurement.direct_counters` | small | a question for each object | 1.66 ms | reference | 1.63 ms | 62.0 KiB | 0 B | files_read 40 |
| `measurement.direct_counters` | small | files in one pass | 147 us | 0.09 | 143 us | 71.5 KiB | 40.0 KiB | files_read 20 |
| `measurement.direct_counters` | medium | a question for each object | 11.2 ms | reference | 11.6 ms | 190.1 KiB | 164.0 KiB | files_read 320 |
| `measurement.direct_counters` | medium | files in one pass | 1.01 ms | 0.09 | 1.02 ms | 110.8 KiB | 104.0 KiB | files_read 160 |
| `measurement.direct_counters` | large | a question for each object | 57.5 ms | reference | 57.3 ms | 609.3 KiB | 428.0 KiB | files_read 1600 |
| `measurement.direct_counters` | large | files in one pass | 5.05 ms | 0.09 | 5.14 ms | 294.8 KiB | 140.0 KiB | files_read 800 |
| `measurement.durations_from_events` | small | timer in memory | 677 us | reference | 676 us | 179.2 KiB | 48.0 KiB | lost 379, unfinished 0, of 2000 |
| `measurement.durations_from_events` | small | stored events | 1.58 ms | 2.33 (see facts) | 1.58 ms | 149.8 KiB | 60.0 KiB | lost 0, unfinished 49, of 2000 |
| `measurement.durations_from_events` | medium | timer in memory | 7.29 ms | reference | 7.32 ms | 1.1 MiB | 1.2 MiB | lost 3982, unfinished 0, of 20000 |
| `measurement.durations_from_events` | medium | stored events | 16.6 ms | 2.28 (see facts) | 16.7 ms | 1.1 MiB | 1.3 MiB | lost 0, unfinished 407, of 20000 |
| `measurement.durations_from_events` | large | timer in memory | 75.9 ms | reference | 76.5 ms | 9.6 MiB | 11.5 MiB | lost 38189, unfinished 0, of 200000 |
| `measurement.durations_from_events` | large | stored events | 177 ms | 2.33 (see facts) | 177 ms | 19.5 MiB | 22.1 MiB | lost 0, unfinished 3948, of 200000 |
| `measurement.effect_counters` | small | time only | 345 us | reference | 348 us | 1.9 KiB | 0 B | broken_runs_accepted 10 |
| `measurement.effect_counters` | small | required work | 964 us | 2.79 (see facts) | 972 us | 18.1 KiB | 96.0 KiB | broken_runs_accepted 0 |
| `measurement.effect_counters` | medium | time only | 3.43 ms | reference | 3.44 ms | 14.6 KiB | 84.0 KiB | broken_runs_accepted 100 |
| `measurement.effect_counters` | medium | required work | 9.69 ms | 2.83 (see facts) | 9.77 ms | 29.6 KiB | 124.0 KiB | broken_runs_accepted 0 |
| `measurement.effect_counters` | large | time only | 34.5 ms | reference | 34.7 ms | 143.1 KiB | 132.0 KiB | broken_runs_accepted 1000 |
| `measurement.effect_counters` | large | required work | 97.2 ms | 2.81 (see facts) | 97.4 ms | 158.0 KiB | 172.0 KiB | broken_runs_accepted 0 |
| `measurement.fail_closed_gate` | small | 0 unless worse | 422 us | reference | 423 us | 12.9 KiB | 0 B | passed_without_proof 40, incomplete_comparisons 50 |
| `measurement.fail_closed_gate` | small | pass is earned | 1.34 ms | 3.18 (see facts) | 1.34 ms | 15.1 KiB | 0 B | passed_without_proof 0, incomplete_comparisons 50 |
| `measurement.fail_closed_gate` | medium | 0 unless worse | 4.19 ms | reference | 4.2 ms | 108.5 KiB | 204.0 KiB | passed_without_proof 435, incomplete_comparisons 500 |
| `measurement.fail_closed_gate` | medium | pass is earned | 12.9 ms | 3.09 (see facts) | 13 ms | 110.5 KiB | 60.0 KiB | passed_without_proof 0, incomplete_comparisons 500 |
| `measurement.fail_closed_gate` | large | 0 unless worse | 44.7 ms | reference | 44.6 ms | 1.1 MiB | 1.2 MiB | passed_without_proof 4263, incomplete_comparisons 5000 |
| `measurement.fail_closed_gate` | large | pass is earned | 133 ms | 2.96 (see facts) | 133 ms | 1.1 MiB | 1.1 MiB | passed_without_proof 0, incomplete_comparisons 5000 |
| `measurement.fault_injection` | small | failing by hand | 476 us | reference | 477 us | 82.0 KiB | 96.0 KiB | runs 100, accepted_without_effect 54 |
| `measurement.fault_injection` | small | fault plan | 2.03 ms | 4.27 (see facts) | 2.04 ms | 131.1 KiB | 176.0 KiB | runs 100, accepted_without_effect 0 |
| `measurement.fault_injection` | medium | failing by hand | 4.82 ms | reference | 4.81 ms | 283.0 KiB | 248.0 KiB | runs 1000, accepted_without_effect 495 |
| `measurement.fault_injection` | medium | fault plan | 20.2 ms | 4.18 (see facts) | 20.2 ms | 322.9 KiB | 404.0 KiB | runs 1000, accepted_without_effect 0 |
| `measurement.fault_injection` | large | failing by hand | 29 ms | reference | 29.3 ms | 1.3 MiB | 1.6 MiB | runs 6000, accepted_without_effect 3021 |
| `measurement.fault_injection` | large | fault plan | 121 ms | 4.18 (see facts) | 122 ms | 1.3 MiB | 1.6 MiB | runs 6000, accepted_without_effect 0 |
| `measurement.first_loss_stage` | small | end score | 124 us | reference | 124 us | 1.8 KiB | 4.0 KiB | found 79, stages_named 0 |
| `measurement.first_loss_stage` | small | first loss | 3.1 ms | 24.98 (see facts) | 3.1 ms | 38.3 KiB | 24.0 KiB | found 79, stages_named 3 |
| `measurement.first_loss_stage` | medium | end score | 782 us | reference | 783 us | 1.9 KiB | 128.0 KiB | found 362, stages_named 0 |
| `measurement.first_loss_stage` | medium | first loss | 15.5 ms | 19.85 (see facts) | 15.6 ms | 173.3 KiB | 60.0 KiB | found 362, stages_named 3 |
| `measurement.first_loss_stage` | large | end score | 4.12 ms | reference | 4.27 ms | 1.9 KiB | 0 B | found 1934, stages_named 0 |
| `measurement.first_loss_stage` | large | first loss | 79 ms | 19.17 (see facts) | 79.2 ms | 646.0 KiB | 548.0 KiB | found 1934, stages_named 3 |
| `measurement.free_when_off` | small | build, then drop | 2.5 ms | reference | 2.52 ms | 31.8 KiB | 160.0 KiB | records_built 1000, attributes_formatted 1000 |
| `measurement.free_when_off` | small | free when off | 561 us | 0.22 | 560 us | 17.4 KiB | 64.0 KiB | records_built 0, attributes_formatted 0 |
| `measurement.free_when_off` | small | no trace points | 190 us | 0.08 | 194 us | 16.6 KiB | 96.0 KiB | records_built 0, attributes_formatted 0 |
| `measurement.free_when_off` | medium | build, then drop | 25.5 ms | reference | 25.7 ms | 176.7 KiB | 76.0 KiB | records_built 10000, attributes_formatted 10000 |
| `measurement.free_when_off` | medium | free when off | 5.53 ms | 0.22 | 5.56 ms | 162.2 KiB | 68.0 KiB | records_built 0, attributes_formatted 0 |
| `measurement.free_when_off` | medium | no trace points | 1.9 ms | 0.07 | 1.91 ms | 161.4 KiB | 0 B | records_built 0, attributes_formatted 0 |
| `measurement.free_when_off` | large | build, then drop | 128 ms | reference | 128 ms | 839.9 KiB | 92.0 KiB | records_built 50000, attributes_formatted 50000 |
| `measurement.free_when_off` | large | free when off | 28.3 ms | 0.22 | 28.4 ms | 825.5 KiB | 88.0 KiB | records_built 0, attributes_formatted 0 |
| `measurement.free_when_off` | large | no trace points | 9.8 ms | 0.08 | 9.83 ms | 824.7 KiB | 88.0 KiB | records_built 0, attributes_formatted 0 |
| `measurement.fresh_process_run` | small | same process | 23.4 ms | reference | 23.6 ms | 48.0 MiB | 47.8 MiB | last_job_mib 0 |
| `measurement.fresh_process_run` | small | new process | 283 ms | 12.11 (see facts) | 3.56 ms | 62.5 KiB | 280.0 KiB | last_job_mib 7.8 |
| `measurement.fresh_process_run` | medium | same process | 73.2 ms | reference | 76.8 ms | 128.0 MiB | 127.8 MiB | last_job_mib 0 |
| `measurement.fresh_process_run` | medium | new process | 282 ms | 3.85 (see facts) | 2.8 ms | 62.5 KiB | 48.0 KiB | last_job_mib 31.8 |
| `measurement.fresh_process_run` | large | same process | 146 ms | reference | 158 ms | 256.0 MiB | 255.8 MiB | last_job_mib 0 |
| `measurement.fresh_process_run` | large | new process | 383 ms | 2.62 (see facts) | 3.41 ms | 62.3 KiB | 152.0 KiB | last_job_mib 63.7 |
| `measurement.guarded_relay` | small | direct | 347 us | reference | 343 us | 11.3 KiB | 412.0 KiB | calls_reached_service 8, unmarked_requests_left 0, calls_in_second_run 8 |
| `measurement.guarded_relay` | small | guarded relay | 86.4 ms | 249.09 (see facts) | 10.6 ms | 28.0 KiB | 424.0 KiB | calls_reached_service 8, unmarked_requests_left 0, calls_in_second_run 0 |
| `measurement.guarded_relay` | medium | direct | 777 us | reference | 785 us | 19.5 KiB | 208.0 KiB | calls_reached_service 220, unmarked_requests_left 10, calls_in_second_run 220 |
| `measurement.guarded_relay` | medium | guarded relay | 442 ms | 568.95 (see facts) | 58.8 ms | 74.1 KiB | 432.0 KiB | calls_reached_service 40, unmarked_requests_left 0, calls_in_second_run 0 |
| `measurement.guarded_relay` | large | direct | 4.34 ms | reference | 4.42 ms | 47.9 KiB | 324.0 KiB | calls_reached_service 2020, unmarked_requests_left 10, calls_in_second_run 2020 |
| `measurement.guarded_relay` | large | guarded relay | 505 ms | 116.32 (see facts) | 81.3 ms | 74.1 KiB | 392.0 KiB | calls_reached_service 40, unmarked_requests_left 0, calls_in_second_run 0 |
| `measurement.idle_attribution` | small | one total | 581 us | reference | 581 us | 13.7 KiB | 0 B | explained_pct 0, health_checks_priced 0 |
| `measurement.idle_attribution` | small | by owner | 3.07 ms | 5.27 (see facts) | 3.08 ms | 22.3 KiB | 60.0 KiB | explained_pct 97, health_checks_priced 200 |
| `measurement.idle_attribution` | medium | one total | 2.88 ms | reference | 2.89 ms | 64.4 KiB | 56.0 KiB | explained_pct 0, health_checks_priced 0 |
| `measurement.idle_attribution` | medium | by owner | 15.4 ms | 5.34 (see facts) | 15.6 ms | 98.8 KiB | 76.0 KiB | explained_pct 96.8, health_checks_priced 1000 |
| `measurement.idle_attribution` | large | one total | 28.7 ms | reference | 28.9 ms | 649.9 KiB | 932.0 KiB | explained_pct 0, health_checks_priced 0 |
| `measurement.idle_attribution` | large | by owner | 156 ms | 5.43 (see facts) | 156 ms | 969.7 KiB | 1.2 MiB | explained_pct 96.8, health_checks_priced 10000 |
| `measurement.idle_between_arms` | small | fixed pause | 500 us | reference | 501 us | 8.7 KiB | 0 B | work_in_wrong_arm_pct 29.9, made_up_seconds_waited 2 |
| `measurement.idle_between_arms` | small | wait until idle | 629 us | 1.26 (see facts) | 634 us | 7.1 KiB | 0 B | work_in_wrong_arm_pct 0, made_up_seconds_waited 5.1 |
| `measurement.idle_between_arms` | medium | fixed pause | 5.11 ms | reference | 5.12 ms | 58.6 KiB | 0 B | work_in_wrong_arm_pct 29.1, made_up_seconds_waited 20 |
| `measurement.idle_between_arms` | medium | wait until idle | 6.13 ms | 1.20 (see facts) | 6.15 ms | 34.6 KiB | 0 B | work_in_wrong_arm_pct 0, made_up_seconds_waited 49.9 |
| `measurement.idle_between_arms` | large | fixed pause | 52 ms | reference | 52.1 ms | 545.4 KiB | 572.0 KiB | work_in_wrong_arm_pct 29, made_up_seconds_waited 200 |
| `measurement.idle_between_arms` | large | wait until idle | 61.5 ms | 1.18 (see facts) | 61.6 ms | 290.6 KiB | 112.0 KiB | work_in_wrong_arm_pct 0, made_up_seconds_waited 497.4 |
| `measurement.import_cost` | small | in the running program | 1.25 us | reference | 1.25 us | 704 B | 0 B | modules_counted 0 |
| `measurement.import_cost` | small | fresh interpreter | 28.9 ms | 23202.74 (see facts) | 944 us | 63.4 KiB | 0 B | modules_counted 20 |
| `measurement.import_cost` | medium | in the running program | 32.7 us | reference | 33 us | 3.0 KiB | 0 B | modules_counted 0 |
| `measurement.import_cost` | medium | fresh interpreter | 39.3 ms | 1201.38 (see facts) | 1.18 ms | 63.9 KiB | 8.0 KiB | modules_counted 20 |
| `measurement.import_cost` | large | in the running program | 35.2 us | reference | 35.6 us | 3.1 KiB | 144.0 KiB | modules_counted 0 |
| `measurement.import_cost` | large | fresh interpreter | 174 ms | 4942.41 (see facts) | 3.14 ms | 65.3 KiB | 0 B | modules_counted 182 |
| `measurement.invariant_chaos` | small | known cases | 440 us | reference | 453 us | 8.7 KiB | 112.0 KiB | mistakes_found 0, of 3 |
| `measurement.invariant_chaos` | small | random steps | 14.9 ms | 33.84 (see facts) | 15 ms | 34.6 KiB | 0 B | mistakes_found 3, of 3 |
| `measurement.invariant_chaos` | medium | known cases | 440 us | reference | 442 us | 8.7 KiB | 64.0 KiB | mistakes_found 0, of 3 |
| `measurement.invariant_chaos` | medium | random steps | 93.8 ms | 213.41 (see facts) | 94.4 ms | 34.6 KiB | 0 B | mistakes_found 3, of 3 |
| `measurement.invariant_chaos` | large | known cases | 437 us | reference | 443 us | 8.7 KiB | 0 B | mistakes_found 0, of 3 |
| `measurement.invariant_chaos` | large | random steps | 446 ms | 1020.63 (see facts) | 446 ms | 35.0 KiB | 28.0 KiB | mistakes_found 3, of 3 |
| `measurement.job_peak` | small | process maximum | 500 us | reference | 500 us | 12.5 KiB | 0 B | wrong 195, unknown 0, of 200 |
| `measurement.job_peak` | small | mark per job | 603 us | 1.21 (see facts) | 606 us | 18.5 KiB | 4.0 KiB | wrong 0, unknown 0, of 200 |
| `measurement.job_peak` | small | no reset here | 577 us | 1.16 (see facts) | 578 us | 12.5 KiB | 0 B | wrong 0, unknown 195, of 200 |
| `measurement.job_peak` | medium | process maximum | 5.01 ms | reference | 5.02 ms | 111.3 KiB | 124.0 KiB | wrong 1989, unknown 0, of 2000 |
| `measurement.job_peak` | medium | mark per job | 6.11 ms | 1.22 (see facts) | 6.14 ms | 173.4 KiB | 64.0 KiB | wrong 0, unknown 0, of 2000 |
| `measurement.job_peak` | medium | no reset here | 5.8 ms | 1.16 (see facts) | 5.83 ms | 111.2 KiB | 0 B | wrong 0, unknown 1991, of 2000 |
| `measurement.job_peak` | large | process maximum | 50.5 ms | reference | 50.5 ms | 1.1 MiB | 960.0 KiB | wrong 19974, unknown 0, of 20000 |
| `measurement.job_peak` | large | mark per job | 61 ms | 1.21 (see facts) | 61.2 ms | 1.7 MiB | 1.5 MiB | wrong 0, unknown 0, of 20000 |
| `measurement.job_peak` | large | no reset here | 58.1 ms | 1.15 (see facts) | 58.3 ms | 1.1 MiB | 848.0 KiB | wrong 0, unknown 19993, of 20000 |
| `measurement.kill_evidence` | small | exit code | 1.16 us | reference | 1.17 us | 592 B | 20.0 KiB | wrong 3, unknown 0, of 6 |
| `measurement.kill_evidence` | small | kernel's counters | 2.49 ms | 2152.84 (see facts) | 2.45 ms | 8.8 KiB | 84.0 KiB | wrong 0, unknown 1, of 6 |
| `measurement.kill_evidence` | medium | exit code | 3.12 us | reference | 3.13 us | 856 B | 36.0 KiB | wrong 15, unknown 0, of 30 |
| `measurement.kill_evidence` | medium | kernel's counters | 12.4 ms | 3968.60 (see facts) | 12.2 ms | 8.9 KiB | 0 B | wrong 0, unknown 5, of 30 |
| `measurement.kill_evidence` | large | exit code | 12.6 us | reference | 12.9 us | 1.9 KiB | 112.0 KiB | wrong 75, unknown 0, of 150 |
| `measurement.kill_evidence` | large | kernel's counters | 62.8 ms | 4991.40 (see facts) | 63.5 ms | 9.9 KiB | 280.0 KiB | wrong 0, unknown 25, of 150 |
| `measurement.label_budget` | small | any label | 1.09 ms | reference | 1.09 ms | 152.8 KiB | 264.0 KiB | series 3330, counted 10000 |
| `measurement.label_budget` | small | label budget | 2.41 ms | 2.21 (see facts) | 2.42 ms | 5.2 KiB | 0 B | series 51, counted 10000 |
| `measurement.label_budget` | medium | any label | 12.3 ms | reference | 12.3 ms | 1.3 MiB | 492.0 KiB | series 33514, counted 100000 |
| `measurement.label_budget` | medium | label budget | 25.5 ms | 2.07 (see facts) | 25.5 ms | 5.3 KiB | 0 B | series 51, counted 100000 |
| `measurement.label_budget` | large | any label | 52.2 ms | reference | 52.6 ms | 5.5 MiB | 3.9 MiB | series 133090, counted 400000 |
| `measurement.label_budget` | large | label budget | 99.3 ms | 1.90 (see facts) | 101 ms | 5.3 KiB | 4.0 KiB | series 51, counted 400000 |
| `measurement.limit_knee` | small | nothing was killed | 208 us | reference | 213 us | 5.2 KiB | 104.0 KiB | limits_below_working_set 30, programs 60 |
| `measurement.limit_knee` | small | knee of the costs | 2.86 ms | 13.73 (see facts) | 2.91 ms | 13.3 KiB | 76.0 KiB | limits_below_working_set 0, programs 60 |
| `measurement.limit_knee` | medium | nothing was killed | 2.02 ms | reference | 2.03 ms | 41.3 KiB | 24.0 KiB | limits_below_working_set 300, programs 600 |
| `measurement.limit_knee` | medium | knee of the costs | 28.6 ms | 14.17 (see facts) | 28.8 ms | 47.6 KiB | 104.0 KiB | limits_below_working_set 0, programs 600 |
| `measurement.limit_knee` | large | nothing was killed | 22.3 ms | reference | 22.6 ms | 405.9 KiB | 388.0 KiB | limits_below_working_set 3000, programs 6000 |
| `measurement.limit_knee` | large | knee of the costs | 290 ms | 12.97 (see facts) | 291 ms | 411.8 KiB | 364.0 KiB | limits_below_working_set 0, programs 6000 |
| `measurement.limit_probe` | small | guess | 2.36 ms | reference | 2.36 ms | 68.8 KiB | 336.0 KiB | wrong 2, of 5, calls 163 |
| `measurement.limit_probe` | small | stepped probe | 10.4 ms | 4.40 (see facts) | 10.4 ms | 80.2 KiB | 380.0 KiB | wrong 0, of 5, calls 996 |
| `measurement.limit_probe` | medium | guess | 9.36 ms | reference | 9.43 ms | 81.8 KiB | 320.0 KiB | wrong 8, of 20, calls 652 |
| `measurement.limit_probe` | medium | stepped probe | 41.4 ms | 4.42 (see facts) | 41.3 ms | 91.1 KiB | 496.0 KiB | wrong 0, of 20, calls 3984 |
| `measurement.limit_probe` | large | guess | 37.2 ms | reference | 37.3 ms | 113.2 KiB | 344.0 KiB | wrong 32, of 80, calls 2608 |
| `measurement.limit_probe` | large | stepped probe | 163 ms | 4.37 (see facts) | 163 ms | 101.5 KiB | 304.0 KiB | wrong 0, of 80, calls 15936 |
| `measurement.live_objects` | small | up and down by hand | 2.05 ms | reference | 2.06 ms | 18.2 KiB | 0 B | counted 206, alive 192, drift 14 |
| `measurement.live_objects` | small | weak references | 2.32 ms | 1.13 (see facts) | 2.34 ms | 102.1 KiB | 80.0 KiB | counted 192, alive 192, drift 0 |
| `measurement.live_objects` | medium | up and down by hand | 21.1 ms | reference | 21.1 ms | 188.2 KiB | 204.0 KiB | counted 2178, alive 2002, drift 176 |
| `measurement.live_objects` | medium | weak references | 23.3 ms | 1.10 (see facts) | 23.5 ms | 1007.4 KiB | 1.3 MiB | counted 2002, alive 2002, drift 0 |
| `measurement.live_objects` | large | up and down by hand | 63 ms | reference | 63.3 ms | 577.0 KiB | 504.0 KiB | counted 6605, alive 6068, drift 537 |
| `measurement.live_objects` | large | weak references | 69.2 ms | 1.10 (see facts) | 69.4 ms | 3.0 MiB | 2.9 MiB | counted 6068, alive 6068, drift 0 |
| `measurement.live_reference_gate` | small | stored floor | 1.14 ms | reference | 1.14 ms | 11.3 KiB | 0 B | wrong_verdicts 18, sessions_after_a_change 50 |
| `measurement.live_reference_gate` | small | live reference | 2.15 ms | 1.89 (see facts) | 2.16 ms | 12.1 KiB | 0 B | wrong_verdicts 0, sessions_after_a_change 50 |
| `measurement.live_reference_gate` | medium | stored floor | 11.4 ms | reference | 11.4 ms | 99.6 KiB | 0 B | wrong_verdicts 244, sessions_after_a_change 500 |
| `measurement.live_reference_gate` | medium | live reference | 20.9 ms | 1.84 (see facts) | 20.7 ms | 100.7 KiB | 0 B | wrong_verdicts 1, sessions_after_a_change 500 |
| `measurement.live_reference_gate` | large | stored floor | 58.5 ms | reference | 58.9 ms | 492.0 KiB | 272.0 KiB | wrong_verdicts 1285, sessions_after_a_change 2500 |
| `measurement.live_reference_gate` | large | live reference | 108 ms | 1.85 (see facts) | 109 ms | 493.2 KiB | 260.0 KiB | wrong_verdicts 3, sessions_after_a_change 2500 |
| `measurement.lock_release_probe` | small | guess from the language | 1.34 us | reference | 1.35 us | 944 B | 128.0 KiB | wrong_answers 0, of 2 |
| `measurement.lock_release_probe` | small | try it out | 412 ms | 308821.15 (see facts) | 251 ms | 5.8 KiB | 0 B | wrong_answers 0, of 2 |
| `measurement.lock_release_probe` | medium | guess from the language | 1.63 us | reference | 1.64 us | 944 B | 160.0 KiB | wrong_answers 1, of 3 |
| `measurement.lock_release_probe` | medium | try it out | 647 ms | 397559.22 (see facts) | 398 ms | 591.3 KiB | 0 B | wrong_answers 0, of 3 |
| `measurement.lock_release_probe` | large | guess from the language | 2.08 us | reference | 2.08 us | 944 B | 0 B | wrong_answers 2, of 5 |
| `measurement.lock_release_probe` | large | try it out | 1.03 s | 496912.67 (see facts) | 540 ms | 591.5 KiB | 0 B | wrong_answers 0, of 5 |
| `measurement.loop_lag` | small | mean of request times | 21.5 ms | reference | 21.5 ms | 45.7 KiB | 272.0 KiB | shown_ms 0.042, stall_ms 20 |
| `measurement.loop_lag` | small | lag probe | 21.3 ms | 0.99 (see facts) | 21.3 ms | 31.7 KiB | 220.0 KiB | shown_ms 18.579, stall_ms 20 |
| `measurement.loop_lag` | medium | mean of request times | 53.1 ms | reference | 53.1 ms | 400.5 KiB | 556.0 KiB | shown_ms 0.01, stall_ms 40 |
| `measurement.loop_lag` | medium | lag probe | 51.2 ms | 0.96 (see facts) | 51.3 ms | 244.7 KiB | 412.0 KiB | shown_ms 39.262, stall_ms 40 |
| `measurement.loop_lag` | large | mean of request times | 205 ms | reference | 206 ms | 3.9 MiB | 4.6 MiB | shown_ms 0.004, stall_ms 80 |
| `measurement.loop_lag` | large | lag probe | 185 ms | 0.90 (see facts) | 185 ms | 2.3 MiB | 2.6 MiB | shown_ms 78.89, stall_ms 80 |
| `measurement.marked_requests` | small | totals | 83.3 us | reference | 82.3 us | 32.9 KiB | 0 B | requests_found_wrong 0, alarm 0 |
| `measurement.marked_requests` | small | marks | 871 us | 10.45 (see facts) | 872 us | 76.4 KiB | 0 B | requests_found_wrong 20, alarm 1 |
| `measurement.marked_requests` | medium | totals | 875 us | reference | 871 us | 272.7 KiB | 92.0 KiB | requests_found_wrong 0, alarm 0 |
| `measurement.marked_requests` | medium | marks | 8.46 ms | 9.67 (see facts) | 8.45 ms | 632.8 KiB | 308.0 KiB | requests_found_wrong 200, alarm 1 |
| `measurement.marked_requests` | large | totals | 8.99 ms | reference | 8.93 ms | 2.8 MiB | 2.5 MiB | requests_found_wrong 0, alarm 0 |
| `measurement.marked_requests` | large | marks | 87.8 ms | 9.76 (see facts) | 87.5 ms | 5.4 MiB | 5.2 MiB | requests_found_wrong 2000, alarm 1 |
| `measurement.memory_kinds` | small | one resident number | 195 us | reference | 200 us | 2.9 KiB | 4.0 KiB | false_alarms 40, missed 20 |
| `measurement.memory_kinds` | small | by kind | 1.04 ms | 5.34 (see facts) | 1.04 ms | 4.2 KiB | 0 B | false_alarms 0, missed 0 |
| `measurement.memory_kinds` | medium | one resident number | 1.88 ms | reference | 1.88 ms | 24.8 KiB | 68.0 KiB | false_alarms 400, missed 200 |
| `measurement.memory_kinds` | medium | by kind | 10.5 ms | 5.61 (see facts) | 10.5 ms | 25.8 KiB | 0 B | false_alarms 0, missed 0 |
| `measurement.memory_kinds` | large | one resident number | 18.8 ms | reference | 18.9 ms | 239.9 KiB | 340.0 KiB | false_alarms 4000, missed 2000 |
| `measurement.memory_kinds` | large | by kind | 106 ms | 5.60 (see facts) | 106 ms | 241.0 KiB | 320.0 KiB | false_alarms 0, missed 0 |
| `measurement.mergeable_histogram` | small | mean of p95 | 886 us | reference | 892 us | 13.3 KiB | 76.0 KiB | error_pct 527.56 |
| `measurement.mergeable_histogram` | small | merged histograms | 4.83 ms | 5.45 (see facts) | 4.84 ms | 147.6 KiB | 84.0 KiB | error_pct 0.48 |
| `measurement.mergeable_histogram` | small | all values in one place | 1.18 ms | 1.33 (see facts) | 1.2 ms | 180.1 KiB | 0 B | error_pct 0 |
| `measurement.mergeable_histogram` | medium | mean of p95 | 5.64 ms | reference | 5.63 ms | 60.0 KiB | 0 B | error_pct 501.8 |
| `measurement.mergeable_histogram` | medium | merged histograms | 21.8 ms | 3.86 (see facts) | 21.8 ms | 148.0 KiB | 0 B | error_pct 0.15 |
| `measurement.mergeable_histogram` | medium | all values in one place | 7.97 ms | 1.41 (see facts) | 8.01 ms | 915.1 KiB | 0 B | error_pct 0 |
| `measurement.mergeable_histogram` | large | mean of p95 | 26.3 ms | reference | 26.3 ms | 236.0 KiB | 156.0 KiB | error_pct 491.66 |
| `measurement.mergeable_histogram` | large | merged histograms | 85.9 ms | 3.27 (see facts) | 87.6 ms | 148.4 KiB | 0 B | error_pct 0.67 |
| `measurement.mergeable_histogram` | large | all values in one place | 36.6 ms | 1.40 (see facts) | 37.2 ms | 3.6 MiB | 232.0 KiB | error_pct 0 |
| `measurement.mirrored_order` | small | all A, then all B | 689 us | reference | 694 us | 3.1 KiB | 0 B | error_pct 23.2 |
| `measurement.mirrored_order` | small | mirrored pairs | 869 us | 1.26 (see facts) | 876 us | 104.7 KiB | 0 B | error_pct 0 |
| `measurement.mirrored_order` | medium | all A, then all B | 6.86 ms | reference | 6.94 ms | 3.1 KiB | 8.0 KiB | error_pct 23.19 |
| `measurement.mirrored_order` | medium | mirrored pairs | 8.93 ms | 1.30 (see facts) | 8.95 ms | 1023.0 KiB | 680.0 KiB | error_pct 0 |
| `measurement.mirrored_order` | large | all A, then all B | 69.4 ms | reference | 68.5 ms | 3.1 KiB | 0 B | error_pct 23.19 |
| `measurement.mirrored_order` | large | mirrored pairs | 93.8 ms | 1.35 (see facts) | 94.5 ms | 9.9 MiB | 12.4 MiB | error_pct 0 |
| `measurement.mutation_check` | small | the test passes | 2.03 us | reference | 2.03 us | 56.5 KiB | 12.0 KiB | weak_check_misses 0, thorough_check_misses 0 |
| `measurement.mutation_check` | small | planted faults | 346 ms | 170199.74 (see facts) | 12.8 ms | 191.9 KiB | 1.9 MiB | weak_check_misses 2, thorough_check_misses 0 |
| `measurement.mutation_check` | medium | the test passes | 2.29 us | reference | 2.29 us | 80.4 KiB | 8.0 KiB | weak_check_misses 0, thorough_check_misses 0 |
| `measurement.mutation_check` | medium | planted faults | 463 ms | 202425.27 (see facts) | 22.3 ms | 215.4 KiB | 2.0 MiB | weak_check_misses 4, thorough_check_misses 0 |
| `measurement.mutation_check` | large | the test passes | 2.57 us | reference | 2.57 us | 91.9 KiB | 0 B | weak_check_misses 0, thorough_check_misses 0 |
| `measurement.mutation_check` | large | planted faults | 692 ms | 268822.80 (see facts) | 34 ms | 238.0 KiB | 2.1 MiB | weak_check_misses 6, thorough_check_misses 0 |
| `measurement.native_hang_dump` | small | watcher thread | 243 ms | reference | 7.38 ms | 21.6 KiB | 292.0 KiB | named_while_hanging 1 |
| `measurement.native_hang_dump` | small | native dump | 248 ms | 1.02 (see facts) | 6.08 ms | 17.0 KiB | 912.0 KiB | named_while_hanging 1 |
| `measurement.native_hang_dump` | medium | watcher thread | 396 ms | reference | 357 ms | 15.6 KiB | 528.0 KiB | named_while_hanging 0 |
| `measurement.native_hang_dump` | medium | native dump | 405 ms | 1.02 (see facts) | 362 ms | 17.3 KiB | 764.0 KiB | named_while_hanging 1 |
| `measurement.native_hang_dump` | large | watcher thread | 760 ms | reference | 724 ms | 15.4 KiB | 600.0 KiB | named_while_hanging 0 |
| `measurement.native_hang_dump` | large | native dump | 759 ms | 1.00 (see facts) | 713 ms | 17.2 KiB | 764.0 KiB | named_while_hanging 1 |
| `measurement.nested_sample` | small | a random number each | 847 us | reference | 854 us | 95.5 KiB | 52.0 KiB | small_in_large_pct 28.6, same_next_day_pct 20.2 |
| `measurement.nested_sample` | small | the digest of the id | 6.03 ms | 7.13 (see facts) | 6.04 ms | 96.0 KiB | 68.0 KiB | small_in_large_pct 100, same_next_day_pct 100 |
| `measurement.nested_sample` | medium | a random number each | 4.09 ms | reference | 4.08 ms | 374.5 KiB | 396.0 KiB | small_in_large_pct 27.2, same_next_day_pct 19.9 |
| `measurement.nested_sample` | medium | the digest of the id | 29.6 ms | 7.24 (see facts) | 29.5 ms | 372.0 KiB | 100.0 KiB | small_in_large_pct 100, same_next_day_pct 100 |
| `measurement.nested_sample` | large | a random number each | 16.8 ms | reference | 17 ms | 1.4 MiB | 1.1 MiB | small_in_large_pct 21.7, same_next_day_pct 19.5 |
| `measurement.nested_sample` | large | the digest of the id | 118 ms | 7.04 (see facts) | 120 ms | 1.4 MiB | 1.3 MiB | small_in_large_pct 100, same_next_day_pct 100 |
| `measurement.no_foreign_wait` | small | text search | 855 us | reference | 859 us | 27.8 KiB | 0 B | missed 62, false_alarms 50 |
| `measurement.no_foreign_wait` | small | syntax tree | 13.4 ms | 15.72 (see facts) | 13.5 ms | 1.0 MiB | 396.0 KiB | missed 0, false_alarms 0 |
| `measurement.no_foreign_wait` | medium | text search | 11.1 ms | reference | 11.1 ms | 132.8 KiB | 76.0 KiB | missed 652, false_alarms 653 |
| `measurement.no_foreign_wait` | medium | syntax tree | 170 ms | 15.33 (see facts) | 171 ms | 2.7 MiB | 2.9 MiB | missed 0, false_alarms 0 |
| `measurement.no_foreign_wait` | large | text search | 27.8 ms | reference | 28 ms | 298.3 KiB | 380.0 KiB | missed 1633, false_alarms 1681 |
| `measurement.no_foreign_wait` | large | syntax tree | 418 ms | 15.05 (see facts) | 415 ms | 2.8 MiB | 2.5 MiB | missed 0, false_alarms 0 |
| `measurement.noise_floor` | small | compare means | 240 us | reference | 240 us | 8.7 KiB | 0 B | false_claims 2, missed 0, of 2 |
| `measurement.noise_floor` | small | against the noise | 7.01 ms | 29.15 (see facts) | 7.22 ms | 29.4 KiB | 0 B | false_claims 0, missed 0, of 2 |
| `measurement.noise_floor` | medium | compare means | 913 us | reference | 911 us | 8.8 KiB | 0 B | false_claims 6, missed 0, of 8 |
| `measurement.noise_floor` | medium | against the noise | 27.3 ms | 29.93 (see facts) | 27.3 ms | 33.0 KiB | 0 B | false_claims 0, missed 0, of 8 |
| `measurement.noise_floor` | large | compare means | 3.43 ms | reference | 3.45 ms | 9.4 KiB | 0 B | false_claims 23, missed 0, of 30 |
| `measurement.noise_floor` | large | against the noise | 101 ms | 29.58 (see facts) | 103 ms | 46.4 KiB | 164.0 KiB | false_claims 3, missed 0, of 30 |
| `measurement.observer_cost` | small | one timing | 116 us | reference | 116 us | 1.9 KiB | 0 B | instrument_error_pct 100 |
| `measurement.observer_cost` | small | with, without, empty | 1 ms | 8.63 (see facts) | 997 us | 6.8 KiB | 0 B | instrument_error_pct 0 |
| `measurement.observer_cost` | medium | one timing | 1.14 ms | reference | 1.14 ms | 11.9 KiB | 156.0 KiB | instrument_error_pct 100 |
| `measurement.observer_cost` | medium | with, without, empty | 9.78 ms | 8.56 (see facts) | 9.77 ms | 24.9 KiB | 160.0 KiB | instrument_error_pct 0 |
| `measurement.observer_cost` | large | one timing | 5.68 ms | reference | 5.65 ms | 56.4 KiB | 160.0 KiB | instrument_error_pct 100 |
| `measurement.observer_cost` | large | with, without, empty | 49.3 ms | 8.68 (see facts) | 49.3 ms | 95.1 KiB | 0 B | instrument_error_pct 0 |
| `measurement.oldest_waiting` | small | look at all | 3.64 ms | reference | 3.65 ms | 64.6 KiB | 0 B | - |
| `measurement.oldest_waiting` | small | kept in order | 613 us | 0.17 | 611 us | 71.6 KiB | 232.0 KiB | - |
| `measurement.oldest_waiting` | medium | look at all | 56.5 ms | reference | 56.3 ms | 231.5 KiB | 168.0 KiB | - |
| `measurement.oldest_waiting` | medium | kept in order | 1.5 ms | 0.03 | 1.47 ms | 294.6 KiB | 164.0 KiB | - |
| `measurement.oldest_waiting` | large | look at all | 351 ms | reference | 353 ms | 807.7 KiB | 644.0 KiB | - |
| `measurement.oldest_waiting` | large | kept in order | 3.85 ms | 0.01 | 3.82 ms | 1.2 MiB | 536.0 KiB | - |
| `measurement.open_loop` | small | next after the answer | 8.61 ms | reference | 8.72 ms | 23.5 KiB | 376.0 KiB | p99_s 1, worst_s 51 |
| `measurement.open_loop` | small | on schedule | 16.6 ms | 1.93 (see facts) | 16.9 ms | 71.9 KiB | 380.0 KiB | p99_s 49, worst_s 51 |
| `measurement.open_loop` | medium | next after the answer | 23.7 ms | reference | 24 ms | 74.3 KiB | 352.0 KiB | p99_s 1, worst_s 251 |
| `measurement.open_loop` | medium | on schedule | 64.9 ms | 2.74 (see facts) | 64.7 ms | 301.2 KiB | 584.0 KiB | p99_s 241, worst_s 251 |
| `measurement.open_loop` | large | next after the answer | 43.3 ms | reference | 43.7 ms | 143.4 KiB | 368.0 KiB | p99_s 1, worst_s 501 |
| `measurement.open_loop` | large | on schedule | 123 ms | 2.85 (see facts) | 125 ms | 579.3 KiB | 772.0 KiB | p99_s 481, worst_s 501 |
| `measurement.paired_interval` | small | ratio of means | 4.46 us | reference | 4.5 us | 904 B | 100.0 KiB | contains_truth 0, of 4 |
| `measurement.paired_interval` | small | paired bootstrap | 7.53 ms | 1689.01 (see facts) | 7.54 ms | 41.3 KiB | 4.0 KiB | contains_truth 4, of 4 |
| `measurement.paired_interval` | medium | ratio of means | 21.3 us | reference | 21.5 us | 2.9 KiB | 0 B | contains_truth 0, of 20 |
| `measurement.paired_interval` | medium | paired bootstrap | 37.5 ms | 1757.99 (see facts) | 37.7 ms | 44.2 KiB | 0 B | contains_truth 20, of 20 |
| `measurement.paired_interval` | large | ratio of means | 114 us | reference | 115 us | 13.0 KiB | 20.0 KiB | contains_truth 0, of 100 |
| `measurement.paired_interval` | large | paired bootstrap | 186 ms | 1628.29 (see facts) | 189 ms | 58.6 KiB | 0 B | contains_truth 95, of 100 |
| `measurement.people_from_rate` | small | clients as people | 13.2 ms | reference | 13.2 ms | 76.7 KiB | 388.0 KiB | people 8, capacity_used 0.19, answer_s 0.5 |
| `measurement.people_from_rate` | small | rate times cycle | 26.7 ms | 2.02 (see facts) | 26.7 ms | 188.1 KiB | 372.0 KiB | people 35, capacity_used 0.79, answer_s 0.5 |
| `measurement.people_from_rate` | medium | clients as people | 50.2 ms | reference | 50.3 ms | 209.4 KiB | 484.0 KiB | people 8, capacity_used 0.05, answer_s 0.5 |
| `measurement.people_from_rate` | medium | rate times cycle | 133 ms | 2.65 (see facts) | 133 ms | 698.2 KiB | 924.0 KiB | people 131, capacity_used 0.8, answer_s 0.54 |
| `measurement.people_from_rate` | large | clients as people | 141 ms | reference | 141 ms | 587.0 KiB | 956.0 KiB | people 8, capacity_used 0.02, answer_s 0.5 |
| `measurement.people_from_rate` | large | rate times cycle | 411 ms | 2.92 (see facts) | 411 ms | 2.0 MiB | 2.5 MiB | people 387, capacity_used 0.8, answer_s 0.56 |
| `measurement.positive_control` | small | no findings = pass | 604 us | reference | 605 us | 15.3 KiB | 0 B | leaks_reported_as_clean 20, searches_that_work 160 |
| `measurement.positive_control` | small | with a planted case | 952 us | 1.58 (see facts) | 956 us | 19.0 KiB | 0 B | leaks_reported_as_clean 0, searches_that_work 160 |
| `measurement.positive_control` | medium | no findings = pass | 11.9 ms | reference | 11.9 ms | 277.5 KiB | 312.0 KiB | leaks_reported_as_clean 400, searches_that_work 3200 |
| `measurement.positive_control` | medium | with a planted case | 18.8 ms | 1.59 (see facts) | 18.9 ms | 352.4 KiB | 304.0 KiB | leaks_reported_as_clean 0, searches_that_work 3200 |
| `measurement.positive_control` | large | no findings = pass | 122 ms | reference | 124 ms | 2.8 MiB | 2.9 MiB | leaks_reported_as_clean 4000, searches_that_work 32000 |
| `measurement.positive_control` | large | with a planted case | 193 ms | 1.58 (see facts) | 194 ms | 2.9 MiB | 3.0 MiB | leaks_reported_as_clean 0, searches_that_work 32000 |
| `measurement.probe_ladder` | small | one rung after the other | 10.9 ms | reference | 11 ms | 12.9 KiB | 244.0 KiB | worst_step_error_pct 0 |
| `measurement.probe_ladder` | small | interleaved ladder | 16.3 ms | 1.50 (see facts) | 16.3 ms | 34.1 KiB | 532.0 KiB | worst_step_error_pct 0 |
| `measurement.probe_ladder` | medium | one rung after the other | 10.8 ms | reference | 10.8 ms | 12.9 KiB | 280.0 KiB | worst_step_error_pct 10.8 |
| `measurement.probe_ladder` | medium | interleaved ladder | 17.1 ms | 1.58 (see facts) | 17.3 ms | 34.1 KiB | 340.0 KiB | worst_step_error_pct 1.6 |
| `measurement.probe_ladder` | large | one rung after the other | 10.7 ms | reference | 10.7 ms | 12.9 KiB | 372.0 KiB | worst_step_error_pct 54.7 |
| `measurement.probe_ladder` | large | interleaved ladder | 16.9 ms | 1.57 (see facts) | 17.3 ms | 34.1 KiB | 372.0 KiB | worst_step_error_pct 8.1 |
| `measurement.process_memory` | small | add up RSS | 128 us | reference | 129 us | 6.8 KiB | 0 B | error_pct 1650 |
| `measurement.process_memory` | small | add up PSS | 585 us | 4.57 (see facts) | 588 us | 26.5 KiB | 112.0 KiB | error_pct 0 |
| `measurement.process_memory` | medium | add up RSS | 1.19 ms | reference | 1.19 ms | 49.6 KiB | 72.0 KiB | error_pct 1958.82 |
| `measurement.process_memory` | medium | add up PSS | 5.76 ms | 4.84 (see facts) | 5.72 ms | 252.9 KiB | 64.0 KiB | error_pct 0 |
| `measurement.process_memory` | large | add up RSS | 9.81 ms | reference | 9.77 ms | 394.9 KiB | 200.0 KiB | error_pct 7919.8 |
| `measurement.process_memory` | large | add up PSS | 46.1 ms | 4.70 (see facts) | 46 ms | 2.0 MiB | 1.5 MiB | error_pct 0 |
| `measurement.purpose_ledger` | small | totals | 803 us | reference | 809 us | 1.5 KiB | 0 B | volume_with_purpose_pct 0, largest_purpose_named 0 |
| `measurement.purpose_ledger` | small | ledger by purpose | 5.78 ms | 7.20 (see facts) | 5.84 ms | 157.2 KiB | 260.0 KiB | volume_with_purpose_pct 100, largest_purpose_named 1 |
| `measurement.purpose_ledger` | medium | totals | 6.4 ms | reference | 6.41 ms | 1.5 KiB | 0 B | volume_with_purpose_pct 0, largest_purpose_named 0 |
| `measurement.purpose_ledger` | medium | ledger by purpose | 46.8 ms | 7.31 (see facts) | 46.9 ms | 207.5 KiB | 384.0 KiB | volume_with_purpose_pct 100, largest_purpose_named 1 |
| `measurement.purpose_ledger` | large | totals | 46.8 ms | reference | 46.3 ms | 1.5 KiB | 0 B | volume_with_purpose_pct 0, largest_purpose_named 0 |
| `measurement.purpose_ledger` | large | ledger by purpose | 350 ms | 7.49 (see facts) | 349 ms | 207.5 KiB | 372.0 KiB | volume_with_purpose_pct 100, largest_purpose_named 1 |
| `measurement.ratchet_gate` | small | a number in a script | 1.06 ms | reference | 1.06 ms | 7.9 KiB | 0 B | wrong_verdicts 2 |
| `measurement.ratchet_gate` | small | ratchet | 41 ms | 38.53 (see facts) | 7.6 ms | 20.6 KiB | 268.0 KiB | wrong_verdicts 0 |
| `measurement.ratchet_gate` | medium | a number in a script | 20.4 ms | reference | 20.5 ms | 78.5 KiB | 36.0 KiB | wrong_verdicts 2 |
| `measurement.ratchet_gate` | medium | ratchet | 65.9 ms | 3.22 (see facts) | 35.1 ms | 170.1 KiB | 184.0 KiB | wrong_verdicts 0 |
| `measurement.ratchet_gate` | large | a number in a script | 207 ms | reference | 206 ms | 704.2 KiB | 780.0 KiB | wrong_verdicts 2 |
| `measurement.ratchet_gate` | large | ratchet | 322 ms | 1.56 (see facts) | 289 ms | 1.4 MiB | 1.6 MiB | wrong_verdicts 0 |
| `measurement.rate_from_counters` | small | difference of the sum | 427 us | reference | 426 us | 32.5 KiB | 172.0 KiB | mean_error_percent 1924.9 |
| `measurement.rate_from_counters` | small | differences by replica | 3.16 ms | 7.40 (see facts) | 3.17 ms | 34.4 KiB | 20.0 KiB | mean_error_percent 2.7 |
| `measurement.rate_from_counters` | medium | difference of the sum | 2.49 ms | reference | 2.48 ms | 192.3 KiB | 144.0 KiB | mean_error_percent 3545.6 |
| `measurement.rate_from_counters` | medium | differences by replica | 15.5 ms | 6.24 (see facts) | 15.6 ms | 193.8 KiB | 248.0 KiB | mean_error_percent 2.8 |
| `measurement.rate_from_counters` | large | difference of the sum | 9.11 ms | reference | 9.06 ms | 635.9 KiB | 876.0 KiB | mean_error_percent 2109.2 |
| `measurement.rate_from_counters` | large | differences by replica | 73.9 ms | 8.12 (see facts) | 74.9 ms | 640.2 KiB | 900.0 KiB | mean_error_percent 2.5 |
| `measurement.reanchored_labels` | small | old identifiers | 5.36 us | reference | 5.4 us | 3.7 KiB | 44.0 KiB | hits 0, unresolved 0 |
| `measurement.reanchored_labels` | small | found again | 4.96 ms | 925.67 (see facts) | 4.93 ms | 579.7 KiB | 412.0 KiB | hits 36, unresolved 11 |
| `measurement.reanchored_labels` | medium | old identifiers | 49.8 us | reference | 49.5 us | 32.0 KiB | 0 B | hits 0, unresolved 0 |
| `measurement.reanchored_labels` | medium | found again | 53.5 ms | 1074.27 (see facts) | 53.8 ms | 6.0 MiB | 4.5 MiB | hits 362, unresolved 109 |
| `measurement.reanchored_labels` | large | old identifiers | 287 us | reference | 281 us | 157.3 KiB | 0 B | hits 0, unresolved 0 |
| `measurement.reanchored_labels` | large | found again | 318 ms | 1108.62 (see facts) | 324 ms | 30.5 MiB | 22.9 MiB | hits 1784, unresolved 519 |
| `measurement.reanchored_labels` | nothing_changed | old identifiers | 50.4 us | reference | 50 us | 32.0 KiB | 0 B | hits 444, unresolved 0 |
| `measurement.reanchored_labels` | nothing_changed | found again | 15.9 ms | 316.32 (see facts) | 16 ms | 507.2 KiB | 0 B | hits 444, unresolved 0 |
| `measurement.reclaimable_memory` | small | one figure | 327 us | reference | 326 us | 67.2 KiB | 92.0 KiB | false_alarms 400, missed 0 |
| `measurement.reclaimable_memory` | small | split | 3.71 ms | 11.36 (see facts) | 3.71 ms | 67.6 KiB | 0 B | false_alarms 0, missed 0 |
| `measurement.reclaimable_memory` | medium | one figure | 3.56 ms | reference | 3.55 ms | 664.5 KiB | 588.0 KiB | false_alarms 4000, missed 0 |
| `measurement.reclaimable_memory` | medium | split | 37 ms | 10.41 (see facts) | 37.2 ms | 664.9 KiB | 484.0 KiB | false_alarms 0, missed 0 |
| `measurement.reclaimable_memory` | large | one figure | 14.9 ms | reference | 15 ms | 2.6 MiB | 2.3 MiB | false_alarms 16000, missed 0 |
| `measurement.reclaimable_memory` | large | split | 148 ms | 9.90 (see facts) | 149 ms | 2.6 MiB | 2.4 MiB | false_alarms 0, missed 0 |
| `measurement.record_per_stream` | small | event per piece | 9.24 ms | reference | 9.25 ms | 425.2 KiB | 748.0 KiB | records 2000, trace_bytes 151372 |
| `measurement.record_per_stream` | small | record per stream | 890 us | 0.10 | 891 us | 44.1 KiB | 340.0 KiB | records 4, trace_bytes 784 |
| `measurement.record_per_stream` | small | no telemetry | 319 us | 0.03 | 323 us | 42.3 KiB | 388.0 KiB | records 0, trace_bytes 0 |
| `measurement.record_per_stream` | medium | event per piece | 90.8 ms | reference | 90.5 ms | 2.9 MiB | 3.4 MiB | records 20000, trace_bytes 1.5109e+06 |
| `measurement.record_per_stream` | medium | record per stream | 7.85 ms | 0.09 | 7.88 ms | 374.3 KiB | 476.0 KiB | records 20, trace_bytes 3920 |
| `measurement.record_per_stream` | medium | no telemetry | 2.67 ms | 0.03 | 2.68 ms | 367.2 KiB | 540.0 KiB | records 0, trace_bytes 0 |
| `measurement.record_per_stream` | large | event per piece | 549 ms | reference | 549 ms | 16.5 MiB | 19.4 MiB | records 120000, trace_bytes 9.09167e+06 |
| `measurement.record_per_stream` | large | record per stream | 45.9 ms | 0.08 | 45.9 ms | 2.1 MiB | 1.4 MiB | records 60, trace_bytes 11704 |
| `measurement.record_per_stream` | large | no telemetry | 15.9 ms | 0.03 | 15.9 ms | 2.1 MiB | 1.4 MiB | records 0, trace_bytes 0 |
| `measurement.reference_work` | small | trust every run | 435 us | reference | 441 us | 63.8 KiB | 0 B | accepted_runs 500, worst_error_pct 66.7, extra_work_pct 0 |
| `measurement.reference_work` | small | reference work around it | 1.69 ms | 3.88 (see facts) | 1.69 ms | 63.3 KiB | 0 B | accepted_runs 285, worst_error_pct 5.3, extra_work_pct 2 |
| `measurement.reference_work` | medium | trust every run | 4.67 ms | reference | 4.66 ms | 629.6 KiB | 340.0 KiB | accepted_runs 5000, worst_error_pct 66.7, extra_work_pct 0 |
| `measurement.reference_work` | medium | reference work around it | 16.9 ms | 3.61 (see facts) | 16.9 ms | 612.3 KiB | 520.0 KiB | accepted_runs 2771, worst_error_pct 5.3, extra_work_pct 2 |
| `measurement.reference_work` | large | trust every run | 18.7 ms | reference | 19 ms | 2.5 MiB | 2.6 MiB | accepted_runs 20000, worst_error_pct 66.7, extra_work_pct 0 |
| `measurement.reference_work` | large | reference work around it | 67.7 ms | 3.63 (see facts) | 67.5 ms | 2.4 MiB | 2.5 MiB | accepted_runs 11013, worst_error_pct 5.3, extra_work_pct 2 |
| `measurement.repeat_share_sweep` | small | one workload | 742 us | reference | 744 us | 15.6 KiB | 0 B | wrong_advice 2, users_unlike_the_workload 5 |
| `measurement.repeat_share_sweep` | small | sweep | 3.02 ms | 4.07 (see facts) | 3 ms | 20.3 KiB | 0 B | wrong_advice 0, users_unlike_the_workload 5 |
| `measurement.repeat_share_sweep` | medium | one workload | 2.95 ms | reference | 2.93 ms | 19.1 KiB | 4.0 KiB | wrong_advice 8, users_unlike_the_workload 20 |
| `measurement.repeat_share_sweep` | medium | sweep | 11.7 ms | 3.97 (see facts) | 11.9 ms | 23.8 KiB | 0 B | wrong_advice 0, users_unlike_the_workload 20 |
| `measurement.repeat_share_sweep` | large | one workload | 8.97 ms | reference | 9.02 ms | 26.3 KiB | 4.0 KiB | wrong_advice 16, users_unlike_the_workload 60 |
| `measurement.repeat_share_sweep` | large | sweep | 35.9 ms | 4.00 (see facts) | 35.6 ms | 28.9 KiB | 60.0 KiB | wrong_advice 0, users_unlike_the_workload 60 |
| `measurement.replay_stages` | small | whole pipeline | 9.13 ms | reference | 9.14 ms | 131.2 KiB | 88.0 KiB | searches 40, settings_compared 4 |
| `measurement.replay_stages` | small | recorded search | 3.92 ms | 0.43 | 3.91 ms | 160.0 KiB | 288.0 KiB | searches 10, settings_compared 4 |
| `measurement.replay_stages` | medium | whole pipeline | 76.8 ms | reference | 77.2 ms | 483.4 KiB | 516.0 KiB | searches 320, settings_compared 8 |
| `measurement.replay_stages` | medium | recorded search | 17.9 ms | 0.23 | 18 ms | 631.8 KiB | 712.0 KiB | searches 40, settings_compared 8 |
| `measurement.replay_stages` | large | whole pipeline | 232 ms | reference | 233 ms | 965.2 KiB | 868.0 KiB | searches 960, settings_compared 12 |
| `measurement.replay_stages` | large | recorded search | 41.3 ms | 0.18 | 41.8 ms | 1.2 MiB | 1.6 MiB | searches 80, settings_compared 12 |
| `measurement.request_switch` | small | two builds | 6.77 ms | reference | 6.76 ms | 2.1 MiB | 1.5 MiB | programs_built 2, documents_loaded_twice 173 |
| `measurement.request_switch` | small | one program | 5.99 ms | 0.88 (see facts) | 5.97 ms | 1.1 MiB | 772.0 KiB | programs_built 1, documents_loaded_twice 0 |
| `measurement.request_switch` | medium | two builds | 44.9 ms | reference | 44.7 ms | 3.0 MiB | 2.8 MiB | programs_built 2, documents_loaded_twice 200 |
| `measurement.request_switch` | medium | one program | 74.6 ms | 1.66 (see facts) | 74.4 ms | 1.9 MiB | 1.9 MiB | programs_built 1, documents_loaded_twice 0 |
| `measurement.request_switch` | large | two builds | 123 ms | reference | 124 ms | 4.7 MiB | 4.3 MiB | programs_built 2, documents_loaded_twice 200 |
| `measurement.request_switch` | large | one program | 214 ms | 1.74 (see facts) | 219 ms | 3.6 MiB | 3.3 MiB | programs_built 1, documents_loaded_twice 0 |
| `measurement.rerun_purity_check` | small | fresh process each | 224 ms | reference | 4.88 ms | 39.4 KiB | 524.0 KiB | leaks_found 0 |
| `measurement.rerun_purity_check` | small | twice in one process | 13.1 us | 0.00 (see facts) | 13.4 us | 4.6 KiB | 28.0 KiB | leaks_found 1 |
| `measurement.rerun_purity_check` | medium | fresh process each | 226 ms | reference | 4.93 ms | 64.3 KiB | 648.0 KiB | leaks_found 0 |
| `measurement.rerun_purity_check` | medium | twice in one process | 207 us | 0.00 (see facts) | 205 us | 135.7 KiB | 0 B | leaks_found 1 |
| `measurement.rerun_purity_check` | large | fresh process each | 237 ms | reference | 8.51 ms | 1.5 MiB | 2.4 MiB | leaks_found 0 |
| `measurement.rerun_purity_check` | large | twice in one process | 9.48 ms | 0.04 (see facts) | 9.97 ms | 6.2 MiB | 5.4 MiB | leaks_found 1 |
| `measurement.retained_memory` | small | resident memory grew | 169 us | reference | 168 us | 55.5 KiB | 56.0 KiB | leaks_missed 200, false_alarms 200 |
| `measurement.retained_memory` | small | compare the owners | 3.05 ms | 18.06 (see facts) | 3.06 ms | 143.3 KiB | 104.0 KiB | leaks_missed 0, false_alarms 0 |
| `measurement.retained_memory` | medium | resident memory grew | 1.91 ms | reference | 1.91 ms | 535.8 KiB | 364.0 KiB | leaks_missed 2000, false_alarms 2000 |
| `measurement.retained_memory` | medium | compare the owners | 29.7 ms | 15.54 (see facts) | 29.7 ms | 754.9 KiB | 728.0 KiB | leaks_missed 0, false_alarms 0 |
| `measurement.retained_memory` | large | resident memory grew | 15.4 ms | reference | 15.3 ms | 3.9 MiB | 4.2 MiB | leaks_missed 15000, false_alarms 15000 |
| `measurement.retained_memory` | large | compare the owners | 239 ms | 15.51 (see facts) | 237 ms | 4.1 MiB | 4.4 MiB | leaks_missed 0, false_alarms 0 |
| `measurement.ring_samples` | small | growing list | 710 us | reference | 714 us | 493.0 KiB | 292.0 KiB | rows_kept 5000 |
| `measurement.ring_samples` | small | folding rings | 5.42 ms | 7.62 (see facts) | 5.45 ms | 227.2 KiB | 120.0 KiB | rows_kept 763 |
| `measurement.ring_samples` | medium | growing list | 7.6 ms | reference | 7.59 ms | 4.9 MiB | 5.6 MiB | rows_kept 50000 |
| `measurement.ring_samples` | medium | folding rings | 47.8 ms | 6.29 (see facts) | 47.8 ms | 253.1 KiB | 120.0 KiB | rows_kept 1125 |
| `measurement.ring_samples` | large | growing list | 23.4 ms | reference | 23.6 ms | 14.5 MiB | 16.0 MiB | rows_kept 150000 |
| `measurement.ring_samples` | large | folding rings | 140 ms | 5.99 (see facts) | 141 ms | 310.9 KiB | 120.0 KiB | rows_kept 1375 |
| `measurement.rolled_back_write` | small | toy copy of 100 rows | 373 us | reference | 379 us | 16.1 KiB | 0 B | rows_changed 100 |
| `measurement.rolled_back_write` | small | real data, rolled back | 4.42 ms | 11.83 (see facts) | 4.46 ms | 1.5 KiB | 0 B | rows_changed 5000 |
| `measurement.rolled_back_write` | medium | toy copy of 100 rows | 358 us | reference | 354 us | 17.3 KiB | 0 B | rows_changed 100 |
| `measurement.rolled_back_write` | medium | real data, rolled back | 49.3 ms | 137.84 (see facts) | 49.6 ms | 1.5 KiB | 1.6 MiB | rows_changed 50000 |
| `measurement.rolled_back_write` | large | toy copy of 100 rows | 356 us | reference | 359 us | 16.1 KiB | 140.0 KiB | rows_changed 100 |
| `measurement.rolled_back_write` | large | real data, rolled back | 217 ms | 608.75 (see facts) | 219 ms | 2.8 KiB | 6.3 MiB | rows_changed 200000 |
| `measurement.run_gate` | small | accept every run | 65.2 us | reference | 64.9 us | 4.9 KiB | 0 B | disturbed_runs_accepted 100, good_runs 200 |
| `measurement.run_gate` | small | check conditions | 760 us | 11.67 (see facts) | 776 us | 5.4 KiB | 4.0 KiB | disturbed_runs_accepted 0, good_runs 200 |
| `measurement.run_gate` | medium | accept every run | 663 us | reference | 660 us | 42.0 KiB | 28.0 KiB | disturbed_runs_accepted 1000, good_runs 2000 |
| `measurement.run_gate` | medium | check conditions | 7.8 ms | 11.77 (see facts) | 7.79 ms | 33.7 KiB | 0 B | disturbed_runs_accepted 0, good_runs 2000 |
| `measurement.run_gate` | large | accept every run | 6.82 ms | reference | 7.06 ms | 431.2 KiB | 308.0 KiB | disturbed_runs_accepted 10000, good_runs 20000 |
| `measurement.run_gate` | large | check conditions | 76.8 ms | 11.26 (see facts) | 75.5 ms | 360.8 KiB | 180.0 KiB | disturbed_runs_accepted 0, good_runs 20000 |
| `measurement.sampled_phases` | small | time all phases | 10.1 ms | reference | 10 ms | 4.6 KiB | 20.0 KiB | detailed_calls 300, of 300 |
| `measurement.sampled_phases` | small | one call in 10 | 4.76 ms | 0.47 | 4.76 ms | 8.6 KiB | 0 B | detailed_calls 30, of 300 |
| `measurement.sampled_phases` | small | one call in 100 | 4.11 ms | 0.41 | 4.12 ms | 8.6 KiB | 0 B | detailed_calls 3, of 300 |
| `measurement.sampled_phases` | small | no timing at all | 3.45 ms | 0.34 | 3.45 ms | 1020 B | 36.0 KiB | detailed_calls 0, of 300 |
| `measurement.sampled_phases` | medium | time all phases | 102 ms | reference | 103 ms | 4.6 KiB | 76.0 KiB | detailed_calls 3000, of 3000 |
| `measurement.sampled_phases` | medium | one call in 10 | 47.9 ms | 0.47 | 47.6 ms | 9.3 KiB | 0 B | detailed_calls 300, of 3000 |
| `measurement.sampled_phases` | medium | one call in 100 | 41.2 ms | 0.40 | 41.4 ms | 8.6 KiB | 0 B | detailed_calls 30, of 3000 |
| `measurement.sampled_phases` | medium | no timing at all | 35 ms | 0.34 | 35 ms | 1020 B | 32.0 KiB | detailed_calls 0, of 3000 |
| `measurement.sampled_phases` | large | time all phases | 302 ms | reference | 303 ms | 4.6 KiB | 0 B | detailed_calls 9000, of 9000 |
| `measurement.sampled_phases` | large | one call in 10 | 141 ms | 0.47 | 140 ms | 9.3 KiB | 0 B | detailed_calls 900, of 9000 |
| `measurement.sampled_phases` | large | one call in 100 | 121 ms | 0.40 | 121 ms | 8.6 KiB | 0 B | detailed_calls 90, of 9000 |
| `measurement.sampled_phases` | large | no timing at all | 104 ms | 0.34 | 105 ms | 1020 B | 0 B | detailed_calls 0, of 9000 |
| `measurement.self_disagreement` | small | one run each, equal? | 30.5 us | reference | 30.5 us | 3.3 KiB | 0 B | harmless_refused 0, harmful_accepted 0, changes 4 |
| `measurement.self_disagreement` | small | against its own disagreement | 15.9 ms | 521.12 (see facts) | 16 ms | 217.3 KiB | 176.0 KiB | harmless_refused 0, harmful_accepted 0, changes 4 |
| `measurement.self_disagreement` | medium | one run each, equal? | 62.6 us | reference | 63.9 us | 5.5 KiB | 0 B | harmless_refused 3, harmful_accepted 0, changes 6 |
| `measurement.self_disagreement` | medium | against its own disagreement | 34.7 ms | 553.98 (see facts) | 34.2 ms | 315.5 KiB | 408.0 KiB | harmless_refused 0, harmful_accepted 0, changes 6 |
| `measurement.self_disagreement` | large | one run each, equal? | 257 us | reference | 259 us | 10.9 KiB | 0 B | harmless_refused 5, harmful_accepted 0, changes 10 |
| `measurement.self_disagreement` | large | against its own disagreement | 141 ms | 547.92 (see facts) | 140 ms | 755.5 KiB | 36.0 KiB | harmless_refused 0, harmful_accepted 0, changes 10 |
| `measurement.shadow_compare` | small | switch to the new one | 2.45 ms | reference | 2.53 ms | 64.0 KiB | 12.0 KiB | wrong_returned 2, mistakes_found 0 |
| `measurement.shadow_compare` | small | a quarter in shadow | 6.91 ms | 2.82 (see facts) | 6.36 ms | 87.1 KiB | 192.0 KiB | wrong_returned 0, mistakes_found 1 |
| `measurement.shadow_compare` | medium | switch to the new one | 9.77 ms | reference | 9.81 ms | 250.5 KiB | 180.0 KiB | wrong_returned 20, mistakes_found 0 |
| `measurement.shadow_compare` | medium | a quarter in shadow | 30.5 ms | 3.12 (see facts) | 29.8 ms | 273.7 KiB | 456.0 KiB | wrong_returned 0, mistakes_found 5 |
| `measurement.shadow_compare` | large | switch to the new one | 40 ms | reference | 40.1 ms | 1002.6 KiB | 1.1 MiB | wrong_returned 73, mistakes_found 0 |
| `measurement.shadow_compare` | large | a quarter in shadow | 118 ms | 2.96 (see facts) | 118 ms | 1.0 MiB | 1.3 MiB | wrong_returned 0, mistakes_found 22 |
| `measurement.share_within_target` | small | share of successes | 369 us | reference | 369 us | 80.6 KiB | 0 B | waited_for_pct 80.6, cut_off_pct 92.7 |
| `measurement.share_within_target` | small | share of all requests | 664 us | 1.80 (see facts) | 659 us | 960 B | 0 B | waited_for_pct 79.5, cut_off_pct 79.5 |
| `measurement.share_within_target` | medium | share of successes | 4.21 ms | reference | 4.27 ms | 825.2 KiB | 552.0 KiB | waited_for_pct 81.1, cut_off_pct 93.6 |
| `measurement.share_within_target` | medium | share of all requests | 6.56 ms | 1.56 (see facts) | 6.57 ms | 992 B | 56.0 KiB | waited_for_pct 80.3, cut_off_pct 80.3 |
| `measurement.share_within_target` | large | share of successes | 42.9 ms | reference | 42.9 ms | 7.8 MiB | 7.3 MiB | waited_for_pct 80.9, cut_off_pct 93.5 |
| `measurement.share_within_target` | large | share of all requests | 64.8 ms | 1.51 (see facts) | 65 ms | 992 B | 0 B | waited_for_pct 80.1, cut_off_pct 80.1 |
| `measurement.slot_time_capacity` | small | from latency | 53.8 us | reference | 54.2 us | 2.8 KiB | 28.0 KiB | mean_error_pct 90.3 |
| `measurement.slot_time_capacity` | small | from held slots | 1.89 ms | 35.05 (see facts) | 1.87 ms | 9.0 KiB | 0 B | mean_error_pct 0.3 |
| `measurement.slot_time_capacity` | medium | from latency | 168 us | reference | 171 us | 5.9 KiB | 0 B | mean_error_pct 87.2 |
| `measurement.slot_time_capacity` | medium | from held slots | 4.7 ms | 27.99 (see facts) | 4.73 ms | 13.2 KiB | 164.0 KiB | mean_error_pct 0.2 |
| `measurement.slot_time_capacity` | large | from latency | 430 us | reference | 430 us | 13.4 KiB | 0 B | mean_error_pct 87.7 |
| `measurement.slot_time_capacity` | large | from held slots | 11.3 ms | 26.23 (see facts) | 11.3 ms | 20.9 KiB | 0 B | mean_error_pct 0.2 |
| `measurement.soak_runner` | small | list, written last | 751 us | reference | 761 us | 58.8 KiB | 344.0 KiB | kept_after_break 0, of 90 |
| `measurement.soak_runner` | small | one line each | 2.2 ms | 2.93 (see facts) | 2.21 ms | 92.5 KiB | 188.0 KiB | kept_after_break 90, of 90 |
| `measurement.soak_runner` | medium | list, written last | 4.79 ms | reference | 4.94 ms | 511.2 KiB | 636.0 KiB | kept_after_break 0, of 900 |
| `measurement.soak_runner` | medium | one line each | 17.6 ms | 3.68 (see facts) | 17.7 ms | 888.0 KiB | 956.0 KiB | kept_after_break 900, of 900 |
| `measurement.soak_runner` | large | list, written last | 23.2 ms | reference | 23.1 ms | 2.5 MiB | 2.8 MiB | kept_after_break 0, of 4500 |
| `measurement.soak_runner` | large | one line each | 86 ms | 3.70 (see facts) | 86.4 ms | 4.3 MiB | 4.9 MiB | kept_after_break 4500, of 4500 |
| `measurement.soak_verdict` | small | last minus first | 9.87 us | reference | 10.2 us | 1.5 KiB | 32.0 KiB | wrong 14, of 30 |
| `measurement.soak_verdict` | small | robust slope | 3.46 ms | 350.98 (see facts) | 3.48 ms | 38.1 KiB | 40.0 KiB | wrong 0, of 30 |
| `measurement.soak_verdict` | medium | last minus first | 15.5 us | reference | 15.6 us | 1.7 KiB | 64.0 KiB | wrong 27, of 60 |
| `measurement.soak_verdict` | medium | robust slope | 41.6 ms | 2694.10 (see facts) | 41.3 ms | 207.0 KiB | 100.0 KiB | wrong 0, of 60 |
| `measurement.soak_verdict` | large | last minus first | 15.8 us | reference | 15.8 us | 1.7 KiB | 8.0 KiB | wrong 27, of 60 |
| `measurement.soak_verdict` | large | robust slope | 137 ms | 8649.08 (see facts) | 138 ms | 686.4 KiB | 816.0 KiB | wrong 0, of 60 |
| `measurement.speed_covariate` | small | drop drifted runs | 42.4 us | reference | 42.2 us | 4.4 KiB | 0 B | answered 5, of 5, mean_error_pct 1.86 |
| `measurement.speed_covariate` | small | speed as covariate | 7.17 ms | 169.12 (see facts) | 7.29 ms | 14.6 KiB | 0 B | answered 5, of 5, mean_error_pct 0.22 |
| `measurement.speed_covariate` | medium | drop drifted runs | 87.3 us | reference | 87.3 us | 5.1 KiB | 144.0 KiB | answered 9, of 10, mean_error_pct 2.08 |
| `measurement.speed_covariate` | medium | speed as covariate | 14.5 ms | 166.03 (see facts) | 14.9 ms | 16.8 KiB | 316.0 KiB | answered 10, of 10, mean_error_pct 0.59 |
| `measurement.speed_covariate` | large | drop drifted runs | 155 us | reference | 158 us | 6.0 KiB | 168.0 KiB | answered 2, of 20, mean_error_pct 4.23 |
| `measurement.speed_covariate` | large | speed as covariate | 27.9 ms | 179.54 (see facts) | 28.7 ms | 21.2 KiB | 0 B | answered 20, of 20, mean_error_pct 0.99 |
| `measurement.split_by_root` | small | random split | 3.72 ms | reference | 3.72 ms | 541.3 KiB | 524.0 KiB | questions_on_both_sides 448, cases_that_moved 745, test_pct 20 |
| `measurement.split_by_root` | small | by root | 12.4 ms | 3.32 (see facts) | 12.4 ms | 503.5 KiB | 284.0 KiB | questions_on_both_sides 0, cases_that_moved 0, test_pct 21.9 |
| `measurement.split_by_root` | medium | random split | 44.7 ms | reference | 44.9 ms | 5.3 MiB | 5.6 MiB | questions_on_both_sides 4660, cases_that_moved 8170, test_pct 20 |
| `measurement.split_by_root` | medium | by root | 123 ms | 2.74 (see facts) | 123 ms | 5.1 MiB | 5.3 MiB | questions_on_both_sides 0, cases_that_moved 0, test_pct 20.2 |
| `measurement.split_by_root` | large | random split | 97.8 ms | reference | 100 ms | 10.7 MiB | 11.2 MiB | questions_on_both_sides 9272, cases_that_moved 15806, test_pct 20 |
| `measurement.split_by_root` | large | by root | 245 ms | 2.51 (see facts) | 246 ms | 10.3 MiB | 10.5 MiB | questions_on_both_sides 0, cases_that_moved 0, test_pct 19.6 |
| `measurement.split_run_check` | small | patterns and exit codes | 47 us | reference | 47.2 us | 2.4 KiB | 160.0 KiB | not_run_although_green 6, longest_part_s 254.8 |
| `measurement.split_run_check` | small | checked split | 111 us | 2.37 (see facts) | 110 us | 18.1 KiB | 20.0 KiB | not_run_although_green 0, longest_part_s 111.9 |
| `measurement.split_run_check` | medium | patterns and exit codes | 442 us | reference | 434 us | 6.5 KiB | 28.0 KiB | not_run_although_green 60, longest_part_s 2289.6 |
| `measurement.split_run_check` | medium | checked split | 1.13 ms | 2.55 (see facts) | 1.13 ms | 166.7 KiB | 0 B | not_run_although_green 0, longest_part_s 1108.7 |
| `measurement.split_run_check` | large | patterns and exit codes | 4.27 ms | reference | 4.22 ms | 49.1 KiB | 24.0 KiB | not_run_although_green 600, longest_part_s 19412.4 |
| `measurement.split_run_check` | large | checked split | 12.7 ms | 2.97 (see facts) | 12.7 ms | 1.8 MiB | 1.9 MiB | not_run_although_green 0, longest_part_s 10353.8 |
| `measurement.stack_sampler` | small | timers on suspects | 22.9 ms | reference | 22.7 ms | 6.2 KiB | 0 B | expensive_function_named 0 |
| `measurement.stack_sampler` | small | stack sampler | 23.6 ms | 1.03 (see facts) | 23.4 ms | 17.0 KiB | 8.0 KiB | expensive_function_named 1 |
| `measurement.stack_sampler` | medium | timers on suspects | 154 ms | reference | 152 ms | 20.3 KiB | 0 B | expensive_function_named 0 |
| `measurement.stack_sampler` | medium | stack sampler | 151 ms | 0.98 (see facts) | 151 ms | 30.0 KiB | 208.0 KiB | expensive_function_named 1 |
| `measurement.stack_sampler` | large | timers on suspects | 346 ms | reference | 348 ms | 44.1 KiB | 0 B | expensive_function_named 0 |
| `measurement.stack_sampler` | large | stack sampler | 347 ms | 1.00 (see facts) | 348 ms | 51.0 KiB | 136.0 KiB | expensive_function_named 1 |
| `measurement.stage_times` | small | one timer | 722 us | reference | 723 us | 15.9 KiB | 0 B | accounted_pct 0, truth_pct 95.5 |
| `measurement.stage_times` | small | summed parts | 877 us | 1.21 (see facts) | 879 us | 16.6 KiB | 0 B | accounted_pct 234.5, truth_pct 95.5 |
| `measurement.stage_times` | small | stage clock | 1.51 ms | 2.09 (see facts) | 1.52 ms | 5.5 KiB | 0 B | accounted_pct 95.5, truth_pct 95.5 |
| `measurement.stage_times` | medium | one timer | 7.26 ms | reference | 7.2 ms | 15.9 KiB | 44.0 KiB | accounted_pct 0, truth_pct 95.9 |
| `measurement.stage_times` | medium | summed parts | 8.79 ms | 1.21 (see facts) | 8.76 ms | 16.6 KiB | 12.0 KiB | accounted_pct 237.3, truth_pct 95.9 |
| `measurement.stage_times` | medium | stage clock | 15.4 ms | 2.12 (see facts) | 15.4 ms | 5.6 KiB | 0 B | accounted_pct 95.9, truth_pct 95.9 |
| `measurement.stage_times` | large | one timer | 28.9 ms | reference | 28.6 ms | 15.9 KiB | 0 B | accounted_pct 0, truth_pct 95.9 |
| `measurement.stage_times` | large | summed parts | 34.5 ms | 1.19 (see facts) | 34 ms | 16.6 KiB | 0 B | accounted_pct 235.1, truth_pct 95.9 |
| `measurement.stage_times` | large | stage clock | 59.5 ms | 2.06 (see facts) | 58.9 ms | 5.6 KiB | 172.0 KiB | accounted_pct 95.9, truth_pct 95.9 |
| `measurement.stall_sampler` | small | late callback | 45.8 ms | reference | 45.9 ms | 16.1 KiB | 320.0 KiB | function_named 0, found_ms 40.3, stall_ms 45 |
| `measurement.stall_sampler` | small | stall sampler | 46.2 ms | 1.01 (see facts) | 46.3 ms | 25.4 KiB | 356.0 KiB | function_named 1, found_ms 36.8, stall_ms 45 |
| `measurement.stall_sampler` | medium | late callback | 161 ms | reference | 161 ms | 243.4 KiB | 384.0 KiB | function_named 0, found_ms 145.4, stall_ms 150 |
| `measurement.stall_sampler` | medium | stall sampler | 162 ms | 1.01 (see facts) | 162 ms | 252.8 KiB | 400.0 KiB | function_named 1, found_ms 140.9, stall_ms 150 |
| `measurement.stall_sampler` | large | late callback | 343 ms | reference | 343 ms | 957.5 KiB | 1.3 MiB | function_named 0, found_ms 295.4, stall_ms 300 |
| `measurement.stall_sampler` | large | stall sampler | 344 ms | 1.00 (see facts) | 347 ms | 966.8 KiB | 1.2 MiB | function_named 1, found_ms 289.3, stall_ms 300 |
| `measurement.stand_in_service` | small | fixed reply at once | 4.5 ms | reference | 4.54 ms | 45.4 KiB | 356.0 KiB | refusals_seen 0, requests 100 |
| `measurement.stand_in_service` | small | latency and limits | 9.08 ms | 2.02 (see facts) | 9.17 ms | 82.7 KiB | 220.0 KiB | refusals_seen 84, requests 100 |
| `measurement.stand_in_service` | medium | fixed reply at once | 10.1 ms | reference | 10.6 ms | 108.1 KiB | 336.0 KiB | refusals_seen 0, requests 500 |
| `measurement.stand_in_service` | medium | latency and limits | 32.6 ms | 3.24 (see facts) | 32.5 ms | 137.5 KiB | 304.0 KiB | refusals_seen 440, requests 500 |
| `measurement.stand_in_service` | large | fixed reply at once | 31.5 ms | reference | 31.5 ms | 349.8 KiB | 208.0 KiB | refusals_seen 0, requests 2000 |
| `measurement.stand_in_service` | large | latency and limits | 119 ms | 3.77 (see facts) | 120 ms | 380.9 KiB | 348.0 KiB | refusals_seen 1788, requests 2000 |
| `measurement.stratified_estimate` | small | uniform sample | 126 us | reference | 126 us | 31.6 KiB | 48.0 KiB | rare_cases_measured 9, rate_pct 2 |
| `measurement.stratified_estimate` | small | stratified | 108 us | 0.86 (see facts) | 109 us | 21.7 KiB | 52.0 KiB | rare_cases_measured 150, rate_pct 2.88 |
| `measurement.stratified_estimate` | medium | uniform sample | 116 us | reference | 116 us | 32.1 KiB | 4.0 KiB | rare_cases_measured 5, rate_pct 1 |
| `measurement.stratified_estimate` | medium | stratified | 113 us | 0.98 (see facts) | 113 us | 27.6 KiB | 120.0 KiB | rare_cases_measured 150, rate_pct 1.29 |
| `measurement.stratified_estimate` | large | uniform sample | 110 us | reference | 110 us | 32.2 KiB | 16.0 KiB | rare_cases_measured 3, rate_pct 2 |
| `measurement.stratified_estimate` | large | stratified | 116 us | 1.05 (see facts) | 116 us | 28.3 KiB | 0 B | rare_cases_measured 150, rate_pct 0.65 |
| `measurement.stream_timing` | small | one duration | 478 us | reference | 477 us | 3.0 KiB | 8.0 KiB | misjudged 20, of 30 |
| `measurement.stream_timing` | small | timeline | 2.8 ms | 5.86 (see facts) | 2.82 ms | 12.0 KiB | 76.0 KiB | misjudged 0, of 30 |
| `measurement.stream_timing` | medium | one duration | 4.74 ms | reference | 4.68 ms | 8.6 KiB | 0 B | misjudged 100, of 150 |
| `measurement.stream_timing` | medium | timeline | 28.4 ms | 5.99 (see facts) | 28.5 ms | 48.8 KiB | 104.0 KiB | misjudged 0, of 150 |
| `measurement.stream_timing` | large | one duration | 23.7 ms | reference | 23.6 ms | 15.3 KiB | 4.0 KiB | misjudged 200, of 300 |
| `measurement.stream_timing` | large | timeline | 142 ms | 6.00 (see facts) | 141 ms | 94.8 KiB | 144.0 KiB | misjudged 0, of 300 |
| `measurement.swapped_judgement` | small | judged once | 247 us | reference | 245 us | 13.5 KiB | 0 B | wrong_wins 232 |
| `measurement.swapped_judgement` | small | swapped | 1.12 ms | 4.52 (see facts) | 1.12 ms | 107.9 KiB | 132.0 KiB | wrong_wins 0 |
| `measurement.swapped_judgement` | medium | judged once | 2.48 ms | reference | 2.47 ms | 123.7 KiB | 180.0 KiB | wrong_wins 2169 |
| `measurement.swapped_judgement` | medium | swapped | 11.9 ms | 4.80 (see facts) | 11.8 ms | 1.0 MiB | 1.0 MiB | wrong_wins 0 |
| `measurement.swapped_judgement` | large | judged once | 24.4 ms | reference | 24.5 ms | 1.2 MiB | 1.1 MiB | wrong_wins 21940 |
| `measurement.swapped_judgement` | large | swapped | 136 ms | 5.58 (see facts) | 136 ms | 10.4 MiB | 10.7 MiB | wrong_wins 0 |
| `measurement.target_guard` | small | look for a local name | 28.7 us | reference | 28.6 us | 3.6 KiB | 0 B | real_hit 100, own_refused 20 |
| `measurement.target_guard` | small | guard | 1.72 ms | 59.76 (see facts) | 1.72 ms | 42.3 KiB | 152.0 KiB | real_hit 0, own_refused 0 |
| `measurement.target_guard` | medium | look for a local name | 269 us | reference | 269 us | 30.4 KiB | 72.0 KiB | real_hit 1000, own_refused 200 |
| `measurement.target_guard` | medium | guard | 17.1 ms | 63.51 (see facts) | 17.2 ms | 127.4 KiB | 16.0 KiB | real_hit 0, own_refused 0 |
| `measurement.target_guard` | large | look for a local name | 2.76 ms | reference | 2.77 ms | 291.3 KiB | 20.0 KiB | real_hit 10000, own_refused 2000 |
| `measurement.target_guard` | large | guard | 170 ms | 61.55 (see facts) | 169 ms | 403.4 KiB | 460.0 KiB | real_hit 0, own_refused 0 |
| `measurement.tie_aware_equality` | small | equal lists | 170 us | reference | 168 us | 26.3 KiB | 20.0 KiB | false_alarms 100, right_rankings_with_ties 100 |
| `measurement.tie_aware_equality` | small | groups | 9.97 ms | 58.75 (see facts) | 10.1 ms | 37.1 KiB | 0 B | false_alarms 0, right_rankings_with_ties 100 |
| `measurement.tie_aware_equality` | medium | equal lists | 1.87 ms | reference | 1.88 ms | 218.9 KiB | 236.0 KiB | false_alarms 1000, right_rankings_with_ties 1000 |
| `measurement.tie_aware_equality` | medium | groups | 101 ms | 53.94 (see facts) | 101 ms | 228.9 KiB | 200.0 KiB | false_alarms 0, right_rankings_with_ties 1000 |
| `measurement.tie_aware_equality` | large | equal lists | 7.54 ms | reference | 7.59 ms | 645.8 KiB | 568.0 KiB | false_alarms 3000, right_rankings_with_ties 3000 |
| `measurement.tie_aware_equality` | large | groups | 305 ms | 40.43 (see facts) | 305 ms | 655.8 KiB | 676.0 KiB | false_alarms 0, right_rankings_with_ties 3000 |
| `measurement.tightened_limit_probe` | small | sampling | 2.08 ms | reference | 2.08 ms | 29.0 KiB | 28.0 KiB | unsafe_limits_called_safe 13, safe_limits_called_safe 10 |
| `measurement.tightened_limit_probe` | small | tightened limit | 737 us | 0.36 (see facts) | 723 us | 29.2 KiB | 112.0 KiB | unsafe_limits_called_safe 0, safe_limits_called_safe 10 |
| `measurement.tightened_limit_probe` | medium | sampling | 21.3 ms | reference | 21.1 ms | 48.8 KiB | 44.0 KiB | unsafe_limits_called_safe 124, safe_limits_called_safe 100 |
| `measurement.tightened_limit_probe` | medium | tightened limit | 7.61 ms | 0.36 (see facts) | 7.5 ms | 48.9 KiB | 0 B | unsafe_limits_called_safe 0, safe_limits_called_safe 100 |
| `measurement.tightened_limit_probe` | large | sampling | 206 ms | reference | 207 ms | 219.4 KiB | 124.0 KiB | unsafe_limits_called_safe 1241, safe_limits_called_safe 1000 |
| `measurement.tightened_limit_probe` | large | tightened limit | 74 ms | 0.36 (see facts) | 74.1 ms | 219.5 KiB | 212.0 KiB | unsafe_limits_called_safe 0, safe_limits_called_safe 1000 |
| `measurement.trace_replay` | small | 50 requests, shuffled | 299 us | reference | 300 us | 15.7 KiB | 0 B | hit_percent_found 90.8, wrong_by_points 57.8 |
| `measurement.trace_replay` | small | all keys, shuffled | 4.26 ms | 14.26 (see facts) | 4.36 ms | 98.9 KiB | 96.0 KiB | hit_percent_found 23.6, wrong_by_points 9.4 |
| `measurement.trace_replay` | small | replayed trace | 3.64 ms | 12.17 (see facts) | 3.7 ms | 37.5 KiB | 0 B | hit_percent_found 33, wrong_by_points 0 |
| `measurement.trace_replay` | medium | 50 requests, shuffled | 1.45 ms | reference | 1.43 ms | 15.7 KiB | 152.0 KiB | hit_percent_found 98.3667, wrong_by_points 74.9667 |
| `measurement.trace_replay` | medium | all keys, shuffled | 26.3 ms | 18.13 (see facts) | 26.3 ms | 512.3 KiB | 404.0 KiB | hit_percent_found 6.8, wrong_by_points 16.6 |
| `measurement.trace_replay` | medium | replayed trace | 21.7 ms | 14.98 (see facts) | 21.8 ms | 185.5 KiB | 8.0 KiB | hit_percent_found 23.4, wrong_by_points 0 |
| `measurement.trace_replay` | large | 50 requests, shuffled | 5.43 ms | reference | 5.45 ms | 15.5 KiB | 4.0 KiB | hit_percent_found 99.5833, wrong_by_points 76.95 |
| `measurement.trace_replay` | large | all keys, shuffled | 104 ms | 19.12 (see facts) | 104 ms | 2.0 MiB | 1.8 MiB | hit_percent_found 3.06667, wrong_by_points 19.5667 |
| `measurement.trace_replay` | large | replayed trace | 86.1 ms | 15.85 (see facts) | 86.6 ms | 710.2 KiB | 312.0 KiB | hit_percent_found 22.6333, wrong_by_points 0 |
| `measurement.treatment_readback` | small | set and trust | 1.12 ms | reference | 1.1 ms | 44.6 KiB | 0 B | wrong_arms_accepted 100, sound_arms 300 |
| `measurement.treatment_readback` | small | read back | 1.66 ms | 1.48 (see facts) | 1.65 ms | 39.5 KiB | 144.0 KiB | wrong_arms_accepted 0, sound_arms 300 |
| `measurement.treatment_readback` | medium | set and trust | 11.4 ms | reference | 11.3 ms | 441.0 KiB | 320.0 KiB | wrong_arms_accepted 1000, sound_arms 3000 |
| `measurement.treatment_readback` | medium | read back | 16.8 ms | 1.48 (see facts) | 16.6 ms | 380.3 KiB | 212.0 KiB | wrong_arms_accepted 0, sound_arms 3000 |
| `measurement.treatment_readback` | large | set and trust | 116 ms | reference | 115 ms | 4.3 MiB | 4.4 MiB | wrong_arms_accepted 10000, sound_arms 30000 |
| `measurement.treatment_readback` | large | read back | 170 ms | 1.47 (see facts) | 170 ms | 3.7 MiB | 3.9 MiB | wrong_arms_accepted 0, sound_arms 30000 |
| `measurement.unchanged_control` | small | raw ratio | 131 us | reference | 131 us | 6.6 KiB | 0 B | wrong_verdicts 19, comparisons_with_drift 30 |
| `measurement.unchanged_control` | small | adjusted ratio | 969 us | 7.38 (see facts) | 982 us | 7.5 KiB | 0 B | wrong_verdicts 0, comparisons_with_drift 30 |
| `measurement.unchanged_control` | medium | raw ratio | 1.45 ms | reference | 1.44 ms | 59.9 KiB | 36.0 KiB | wrong_verdicts 188, comparisons_with_drift 300 |
| `measurement.unchanged_control` | medium | adjusted ratio | 10 ms | 6.92 (see facts) | 10 ms | 60.8 KiB | 72.0 KiB | wrong_verdicts 0, comparisons_with_drift 300 |
| `measurement.unchanged_control` | large | raw ratio | 15.4 ms | reference | 15.4 ms | 595.1 KiB | 436.0 KiB | wrong_verdicts 1969, comparisons_with_drift 3000 |
| `measurement.unchanged_control` | large | adjusted ratio | 98.9 ms | 6.43 (see facts) | 99.3 ms | 596.0 KiB | 548.0 KiB | wrong_verdicts 0, comparisons_with_drift 3000 |
| `measurement.underfill_counter` | small | alarm if empty | 5.35 ms | reference | 5.3 ms | 231.9 KiB | 4.0 KiB | underfilled 644, counted 213 |
| `measurement.underfill_counter` | small | one check in 10 | 6.29 ms | 1.18 (see facts) | 6.26 ms | 232.5 KiB | 0 B | underfilled 644, counted 688 |
| `measurement.underfill_counter` | small | every check | 14.4 ms | 2.70 (see facts) | 14.1 ms | 232.6 KiB | 0 B | underfilled 644, counted 644 |
| `measurement.underfill_counter` | medium | alarm if empty | 10.6 ms | reference | 10.6 ms | 464.5 KiB | 424.0 KiB | underfilled 1283, counted 440 |
| `measurement.underfill_counter` | medium | one check in 10 | 13.7 ms | 1.29 (see facts) | 13.6 ms | 465.0 KiB | 424.0 KiB | underfilled 1283, counted 1316 |
| `measurement.underfill_counter` | medium | every check | 32.8 ms | 3.09 (see facts) | 32.8 ms | 465.1 KiB | 368.0 KiB | underfilled 1283, counted 1283 |
| `measurement.underfill_counter` | large | alarm if empty | 16.2 ms | reference | 16 ms | 729.2 KiB | 660.0 KiB | underfilled 1912, counted 643 |
| `measurement.underfill_counter` | large | one check in 10 | 22.4 ms | 1.39 (see facts) | 22.2 ms | 729.7 KiB | 744.0 KiB | underfilled 1912, counted 1942 |
| `measurement.underfill_counter` | large | every check | 73.7 ms | 4.56 (see facts) | 73.5 ms | 729.8 KiB | 480.0 KiB | underfilled 1912, counted 1912 |
| `measurement.unread_series` | small | store everything | 10.2 us | reference | 10.3 us | 23.2 KiB | 0 B | names_kept 300, later_questions_lost 0 |
| `measurement.unread_series` | small | store what is read | 1.94 ms | 190.90 (see facts) | 1.94 ms | 49.5 KiB | 0 B | names_kept 106, later_questions_lost 55 |
| `measurement.unread_series` | medium | store everything | 148 us | reference | 149 us | 230.2 KiB | 120.0 KiB | names_kept 3000, later_questions_lost 0 |
| `measurement.unread_series` | medium | store what is read | 13.6 ms | 91.82 (see facts) | 13.7 ms | 475.5 KiB | 220.0 KiB | names_kept 1036, later_questions_lost 71 |
| `measurement.unread_series` | large | store everything | 1.34 ms | reference | 1.36 ms | 1.4 MiB | 1.4 MiB | names_kept 18000, later_questions_lost 0 |
| `measurement.unread_series` | large | store what is read | 80.1 ms | 59.57 (see facts) | 81.2 ms | 2.8 MiB | 1.8 MiB | names_kept 5981, later_questions_lost 63 |
| `measurement.wait_histogram` | small | plain pool | 13.7 ms | reference | 5.04 ms | 57.0 KiB | 172.0 KiB | acquisitions_seen 0, wait_seen_ms 0 |
| `measurement.wait_histogram` | small | instrumented pool | 14 ms | 1.02 (see facts) | 5.18 ms | 59.7 KiB | 288.0 KiB | acquisitions_seen 20, wait_seen_ms 20.3 |
| `measurement.wait_histogram` | medium | plain pool | 64.4 ms | reference | 18.5 ms | 197.9 KiB | 420.0 KiB | acquisitions_seen 0, wait_seen_ms 0 |
| `measurement.wait_histogram` | medium | instrumented pool | 63.6 ms | 0.99 (see facts) | 19.7 ms | 197.1 KiB | 512.0 KiB | acquisitions_seen 100, wait_seen_ms 119 |
| `measurement.wait_histogram` | large | plain pool | 144 ms | reference | 161 ms | 3.5 MiB | 4.0 MiB | acquisitions_seen 0, wait_seen_ms 0 |
| `measurement.wait_histogram` | large | instrumented pool | 150 ms | 1.04 (see facts) | 168 ms | 3.5 MiB | 4.0 MiB | acquisitions_seen 2000, wait_seen_ms 287.7 |
| `memory.allocator_setup` | small | adapting threshold | 13.5 ms | reference | 505 us | 65.6 KiB | 0 B | retained_bytes 4.27622e+06 |
| `memory.allocator_setup` | small | fixed threshold | 13.9 ms | 1.03 (see facts) | 548 us | 65.9 KiB | 0 B | retained_bytes 81920 |
| `memory.allocator_setup` | medium | adapting threshold | 55.5 ms | reference | 556 us | 65.6 KiB | 0 B | retained_bytes 6.72891e+07 |
| `memory.allocator_setup` | medium | fixed threshold | 58 ms | 1.05 (see facts) | 553 us | 65.9 KiB | 104.0 KiB | retained_bytes 180224 |
| `memory.allocator_setup` | large | adapting threshold | 143 ms | reference | 588 us | 65.6 KiB | 0 B | retained_bytes 2.10194e+08 |
| `memory.allocator_setup` | large | fixed threshold | 148 ms | 1.03 (see facts) | 568 us | 65.9 KiB | 0 B | retained_bytes 475136 |
| `memory.bounded_stream_stats` | small | list, statistics module | 3.24 ms | reference | 3.24 ms | 217.1 KiB | 60.0 KiB | - |
| `memory.bounded_stream_stats` | small | list, float sums | 1.23 ms | 0.38 | 1.23 ms | 216.9 KiB | 164.0 KiB | - |
| `memory.bounded_stream_stats` | small | one pass | 1.1 ms | 0.34 | 1.1 ms | 1.5 KiB | 4.0 KiB | - |
| `memory.bounded_stream_stats` | medium | list, statistics module | 33.4 ms | reference | 33.6 ms | 2.1 MiB | 2.1 MiB | - |
| `memory.bounded_stream_stats` | medium | list, float sums | 14.8 ms | 0.44 | 14.8 ms | 2.1 MiB | 2.2 MiB | - |
| `memory.bounded_stream_stats` | medium | one pass | 11.1 ms | 0.33 | 11.3 ms | 1.5 KiB | 56.0 KiB | - |
| `memory.bounded_stream_stats` | large | list, statistics module | 138 ms | reference | 140 ms | 8.4 MiB | 9.8 MiB | - |
| `memory.bounded_stream_stats` | large | list, float sums | 64.3 ms | 0.47 | 64.1 ms | 8.4 MiB | 9.5 MiB | - |
| `memory.bounded_stream_stats` | large | one pass | 43.1 ms | 0.31 | 43.6 ms | 1.5 KiB | 12.0 KiB | - |
| `memory.buffer_pool` | small | new buffer | 149 us | reference | 149 us | 118.6 KiB | 68.0 KiB | - |
| `memory.buffer_pool` | small | pool | 175 us | 1.17 | 178 us | 68.9 KiB | 0 B | - |
| `memory.buffer_pool` | small | pool, zeroed | 288 us | 1.93 | 288 us | 129.7 KiB | 8.0 KiB | - |
| `memory.buffer_pool` | medium | new buffer | 4.44 ms | reference | 4.54 ms | 1.9 MiB | 1.4 MiB | - |
| `memory.buffer_pool` | medium | pool | 2.29 ms | 0.52 | 2.32 ms | 1.0 MiB | 16.0 KiB | - |
| `memory.buffer_pool` | medium | pool, zeroed | 3.93 ms | 0.89 | 3.97 ms | 1.1 MiB | 116.0 KiB | - |
| `memory.buffer_pool` | large | new buffer | 33 ms | reference | 33.3 ms | 7.8 MiB | 5.6 MiB | - |
| `memory.buffer_pool` | large | pool | 18.3 ms | 0.56 | 18.3 ms | 4.0 MiB | 184.0 KiB | - |
| `memory.buffer_pool` | large | pool, zeroed | 32.1 ms | 0.97 | 32.1 ms | 4.1 MiB | 4.0 KiB | - |
| `memory.collector_tuning` | small | default settings | 3.77 ms | reference | 3.78 ms | 3.7 MiB | 3.2 MiB | collections 42 |
| `memory.collector_tuning` | small | threshold 100000 | 2.72 ms | 0.72 | 2.75 ms | 3.7 MiB | 3.3 MiB | collections 1 |
| `memory.collector_tuning` | small | threshold and freeze | 2.7 ms | 0.72 | 2.76 ms | 3.7 MiB | 3.4 MiB | collections 1 |
| `memory.collector_tuning` | small | threshold 0 | 2.75 ms | 0.73 | 2.73 ms | 3.7 MiB | 3.2 MiB | collections 1 |
| `memory.collector_tuning` | medium | default settings | 26.8 ms | reference | 27.4 ms | 18.3 MiB | 19.3 MiB | collections 210 |
| `memory.collector_tuning` | medium | threshold 100000 | 17.3 ms | 0.65 | 17.6 ms | 18.3 MiB | 19.3 MiB | collections 2 |
| `memory.collector_tuning` | medium | threshold and freeze | 16.3 ms | 0.61 | 16.7 ms | 18.3 MiB | 19.2 MiB | collections 2 |
| `memory.collector_tuning` | medium | threshold 0 | 17.5 ms | 0.65 | 17.5 ms | 18.3 MiB | 19.3 MiB | collections 1 |
| `memory.collector_tuning` | large | default settings | 195 ms | reference | 191 ms | 73.3 MiB | 77.8 MiB | collections 851 |
| `memory.collector_tuning` | large | threshold 100000 | 80.2 ms | 0.41 | 81.7 ms | 73.3 MiB | 78.1 MiB | collections 6 |
| `memory.collector_tuning` | large | threshold and freeze | 86.7 ms | 0.45 | 84.8 ms | 73.3 MiB | 78.1 MiB | collections 6 |
| `memory.collector_tuning` | large | threshold 0 | 101 ms | 0.52 | 98.7 ms | 73.3 MiB | 77.8 MiB | collections 1 |
| `memory.compact_records` | small | list of dicts | 2.66 ms | reference | 2.71 ms | 1.2 MiB | 616.0 KiB | held_bytes 863538 |
| `memory.compact_records` | small | encoded | 4.34 ms | 1.63 (see facts) | 4.4 ms | 186.7 KiB | 136.0 KiB | held_bytes 179789 |
| `memory.compact_records` | medium | list of dicts | 28.7 ms | reference | 28.8 ms | 11.7 MiB | 6.4 MiB | held_bytes 8.64278e+06 |
| `memory.compact_records` | medium | encoded | 42.5 ms | 1.48 (see facts) | 43.1 ms | 1.9 MiB | 0 B | held_bytes 1.89426e+06 |
| `memory.compact_records` | large | list of dicts | 142 ms | reference | 143 ms | 46.9 MiB | 24.9 MiB | held_bytes 3.45749e+07 |
| `memory.compact_records` | large | encoded | 169 ms | 1.19 (see facts) | 170 ms | 6.9 MiB | 4.0 KiB | held_bytes 6.95535e+06 |
| `memory.digest_not_payload` | small | set of payloads | 3.84 ms | reference | 3.88 ms | 1.6 MiB | 1.3 MiB | held_bytes 1.62176e+06 |
| `memory.digest_not_payload` | small | set of digests | 6.22 ms | 1.62 (see facts) | 6.29 ms | 48.5 KiB | 40.0 KiB | held_bytes 37672 |
| `memory.digest_not_payload` | medium | set of payloads | 26.9 ms | reference | 26.7 ms | 11.2 MiB | 11.0 MiB | held_bytes 1.16747e+07 |
| `memory.digest_not_payload` | medium | set of digests | 35 ms | 1.30 (see facts) | 35.3 ms | 190.6 KiB | 236.0 KiB | held_bytes 146231 |
| `memory.digest_not_payload` | large | set of payloads | 108 ms | reference | 108 ms | 41.3 MiB | 41.3 MiB | held_bytes 4.32166e+07 |
| `memory.digest_not_payload` | large | set of digests | 101 ms | 0.93 (see facts) | 101 ms | 383.6 KiB | 432.0 KiB | held_bytes 332128 |
| `memory.drop_input_early` | small | payload kept | 1.1 ms | reference | 1.1 ms | 1.4 MiB | 1.5 MiB | payloads_alive_during_wait 20 |
| `memory.drop_input_early` | small | payload handed over | 637 us | 0.58 (see facts) | 640 us | 169.3 KiB | 332.0 KiB | payloads_alive_during_wait 0 |
| `memory.drop_input_early` | medium | payload kept | 19.5 ms | reference | 19.5 ms | 25.4 MiB | 25.6 MiB | payloads_alive_during_wait 100 |
| `memory.drop_input_early` | medium | payload handed over | 20.6 ms | 1.06 (see facts) | 20.7 ms | 686.3 KiB | 824.0 KiB | payloads_alive_during_wait 0 |
| `memory.drop_input_early` | large | payload kept | 76.2 ms | reference | 76.2 ms | 100.9 MiB | 101.3 MiB | payloads_alive_during_wait 400 |
| `memory.drop_input_early` | large | payload handed over | 82.7 ms | 1.09 (see facts) | 82.9 ms | 1.2 MiB | 1.2 MiB | payloads_alive_during_wait 0 |
| `memory.fewer_arenas` | small | default | 24.3 ms | reference | 470 us | 65.6 KiB | 0 B | retained_bytes 9.82221e+06 |
| `memory.fewer_arenas` | small | 1 arena | 20.5 ms | 0.85 (see facts) | 445 us | 65.7 KiB | 0 B | retained_bytes 2.64192e+06 |
| `memory.fewer_arenas` | small | 2 arenas | 22 ms | 0.91 (see facts) | 468 us | 65.7 KiB | 0 B | retained_bytes 5.02989e+06 |
| `memory.fewer_arenas` | small | 4 arenas | 24.1 ms | 1.00 (see facts) | 489 us | 65.7 KiB | 100.0 KiB | retained_bytes 9.80582e+06 |
| `memory.fewer_arenas` | medium | default | 112 ms | reference | 528 us | 65.6 KiB | 0 B | retained_bytes 1.21258e+08 |
| `memory.fewer_arenas` | medium | 1 arena | 68.3 ms | 0.61 (see facts) | 541 us | 65.7 KiB | 0 B | retained_bytes 1.75145e+07 |
| `memory.fewer_arenas` | medium | 2 arenas | 77.7 ms | 0.69 (see facts) | 561 us | 65.7 KiB | 0 B | retained_bytes 3.24035e+07 |
| `memory.fewer_arenas` | medium | 4 arenas | 92.6 ms | 0.82 (see facts) | 585 us | 65.7 KiB | 0 B | retained_bytes 6.21896e+07 |
| `memory.fewer_arenas` | large | default | 600 ms | reference | 547 us | 65.6 KiB | 0 B | retained_bytes 6.47967e+08 |
| `memory.fewer_arenas` | large | 1 arena | 295 ms | 0.49 (see facts) | 536 us | 65.7 KiB | 120.0 KiB | retained_bytes 5.32972e+07 |
| `memory.fewer_arenas` | large | 2 arenas | 313 ms | 0.52 (see facts) | 555 us | 65.7 KiB | 196.0 KiB | retained_bytes 9.29997e+07 |
| `memory.fewer_arenas` | large | 4 arenas | 338 ms | 0.56 (see facts) | 567 us | 65.7 KiB | 72.0 KiB | retained_bytes 1.72524e+08 |
| `memory.heap_trim` | small | all at once | 2.78 ms | reference | 2.82 ms | 7.5 MiB | 6.3 MiB | retained_bytes 5.92282e+06 |
| `memory.heap_trim` | small | all at once, trimmed | 5.02 ms | 1.81 (see facts) | 5.14 ms | 7.5 MiB | 6.0 MiB | retained_bytes 139264 |
| `memory.heap_trim` | small | in chunks | 2.58 ms | 0.93 (see facts) | 2.57 ms | 1.9 MiB | 956.0 KiB | retained_bytes 28672 |
| `memory.heap_trim` | medium | all at once | 17 ms | reference | 17.4 ms | 37.5 MiB | 36.6 MiB | retained_bytes 3.77446e+07 |
| `memory.heap_trim` | medium | all at once, trimmed | 26.2 ms | 1.54 (see facts) | 26.5 ms | 37.5 MiB | 36.5 MiB | retained_bytes 1.06496e+06 |
| `memory.heap_trim` | medium | in chunks | 13 ms | 0.76 (see facts) | 13.1 ms | 2.0 MiB | 912.0 KiB | retained_bytes 122880 |
| `memory.heap_trim` | large | all at once | 100 ms | reference | 88.8 ms | 150.0 MiB | 150.3 MiB | retained_bytes 1.56717e+08 |
| `memory.heap_trim` | large | all at once, trimmed | 91.8 ms | 0.92 (see facts) | 92.7 ms | 150.0 MiB | 150.2 MiB | retained_bytes 4.46874e+06 |
| `memory.heap_trim` | large | in chunks | 53.1 ms | 0.53 (see facts) | 52.9 ms | 2.2 MiB | 1.2 MiB | retained_bytes 421888 |
| `memory.hide_optional_import` | small | load what is there | 1.83 ms | reference | 1.86 ms | 1.5 MiB | 1.6 MiB | modules_loaded 5 |
| `memory.hide_optional_import` | small | hide the package | 119 us | 0.06 | 118 us | 44.4 KiB | 124.0 KiB | modules_loaded 1 |
| `memory.hide_optional_import` | medium | load what is there | 19.4 ms | reference | 19.3 ms | 20.3 MiB | 21.1 MiB | modules_loaded 12 |
| `memory.hide_optional_import` | medium | hide the package | 115 us | 0.01 | 116 us | 44.3 KiB | 104.0 KiB | modules_loaded 1 |
| `memory.hide_optional_import` | large | load what is there | 88.2 ms | reference | 88.4 ms | 124.8 MiB | 128.9 MiB | modules_loaded 22 |
| `memory.hide_optional_import` | large | hide the package | 117 us | 0.00 | 116 us | 44.3 KiB | 0 B | modules_loaded 1 |
| `memory.in_place_edits` | small | copy for each step | 2.88 ms | reference | 2.92 ms | 1.4 MiB | 1.2 MiB | - |
| `memory.in_place_edits` | small | one copy | 1.53 ms | 0.53 | 1.56 ms | 1.3 MiB | 1.1 MiB | - |
| `memory.in_place_edits` | small | handed over | 1.29 ms | 0.45 | 1.3 ms | 777.1 KiB | 664.0 KiB | - |
| `memory.in_place_edits` | medium | copy for each step | 49.5 ms | reference | 52 ms | 14.4 MiB | 14.1 MiB | - |
| `memory.in_place_edits` | medium | one copy | 21.9 ms | 0.44 | 21.7 ms | 13.0 MiB | 12.5 MiB | - |
| `memory.in_place_edits` | medium | handed over | 16.9 ms | 0.34 | 17.2 ms | 7.8 MiB | 7.8 MiB | - |
| `memory.in_place_edits` | large | copy for each step | 236 ms | reference | 234 ms | 43.2 MiB | 44.0 MiB | - |
| `memory.in_place_edits` | large | one copy | 85.1 ms | 0.36 | 87.7 ms | 39.0 MiB | 39.5 MiB | - |
| `memory.in_place_edits` | large | handed over | 66.9 ms | 0.28 | 67.1 ms | 23.3 MiB | 24.1 MiB | - |
| `memory.lazy_bodies` | small | read all | 1.18 ms | reference | 1.19 ms | 1.3 MiB | 76.0 KiB | held_bytes 1.31639e+06 |
| `memory.lazy_bodies` | small | read on demand | 771 us | 0.65 | 783 us | 208.5 KiB | 28.0 KiB | held_bytes 201688 |
| `memory.lazy_bodies` | medium | read all | 18.3 ms | reference | 17.7 ms | 25.1 MiB | 24.0 MiB | held_bytes 2.62436e+07 |
| `memory.lazy_bodies` | medium | read on demand | 3.37 ms | 0.18 | 3.61 ms | 806.1 KiB | 0 B | held_bytes 807896 |
| `memory.lazy_bodies` | large | read all | 45.9 ms | reference | 46.5 ms | 62.7 MiB | 62.0 MiB | held_bytes 6.56071e+07 |
| `memory.lazy_bodies` | large | read on demand | 8.05 ms | 0.18 | 7.99 ms | 844.7 KiB | 160.0 KiB | held_bytes 836494 |
| `memory.lazy_import` | small | import at the top | 1.39 ms | reference | 1.41 ms | 363.8 KiB | 328.0 KiB | libraries_loaded 5 |
| `memory.lazy_import` | small | lazy import | 370 us | 0.27 | 375 us | 81.1 KiB | 148.0 KiB | libraries_loaded 1 |
| `memory.lazy_import` | medium | import at the top | 17.6 ms | reference | 17.6 ms | 7.4 MiB | 7.6 MiB | libraries_loaded 10 |
| `memory.lazy_import` | medium | lazy import | 1.9 ms | 0.11 | 1.91 ms | 774.9 KiB | 720.0 KiB | libraries_loaded 1 |
| `memory.lazy_import` | large | import at the top | 186 ms | reference | 186 ms | 60.2 MiB | 64.1 MiB | libraries_loaded 20 |
| `memory.lazy_import` | large | lazy import | 9.11 ms | 0.05 | 9.32 ms | 3.0 MiB | 3.2 MiB | libraries_loaded 1 |
| `memory.light_registry` | small | registry of classes | 1.3 ms | reference | 1.31 ms | 371.9 KiB | 396.0 KiB | plugins_loaded 5 |
| `memory.light_registry` | small | registry of references | 249 us | 0.19 | 255 us | 82.6 KiB | 108.0 KiB | plugins_loaded 1 |
| `memory.light_registry` | medium | registry of classes | 13.8 ms | reference | 14.3 ms | 7.5 MiB | 8.1 MiB | plugins_loaded 10 |
| `memory.light_registry` | medium | registry of references | 1.33 ms | 0.10 | 1.34 ms | 776.1 KiB | 948.0 KiB | plugins_loaded 1 |
| `memory.light_registry` | large | registry of classes | 182 ms | reference | 185 ms | 60.2 MiB | 64.5 MiB | plugins_loaded 20 |
| `memory.light_registry` | large | registry of references | 7.19 ms | 0.04 | 7.13 ms | 3.0 MiB | 3.2 MiB | plugins_loaded 1 |
| `memory.mapped_spool` | small | read the body | 327 us | reference | 324 us | 133.0 KiB | 60.0 KiB | markers 9 |
| `memory.mapped_spool` | small | map the file | 359 us | 1.10 (see facts) | 360 us | 134.1 KiB | 48.0 KiB | markers 9 |
| `memory.mapped_spool` | medium | read the body | 5.92 ms | reference | 6.04 ms | 4.1 MiB | 2.9 MiB | markers 316 |
| `memory.mapped_spool` | medium | map the file | 5.49 ms | 0.93 (see facts) | 5.54 ms | 168.9 KiB | 3.1 MiB | markers 316 |
| `memory.mapped_spool` | large | read the body | 33.3 ms | reference | 33.3 ms | 24.3 MiB | 23.2 MiB | markers 1908 |
| `memory.mapped_spool` | large | map the file | 30.1 ms | 0.90 (see facts) | 30.6 ms | 346.6 KiB | 23.4 MiB | markers 1908 |
| `memory.mapped_spool` | needs-bytes | read the body | 5.59 ms | reference | 5.67 ms | 4.1 MiB | 2.9 MiB | markers 316 |
| `memory.mapped_spool` | needs-bytes | map the file | 5.57 ms | 1.00 (see facts) | 5.75 ms | 4.1 MiB | 7.3 MiB | markers 316 |
| `memory.mapped_table` | small | load the table | 277 us | reference | 277 us | 1.4 MiB | 948.0 KiB | - |
| `memory.mapped_table` | small | map the file | 151 us | 0.54 | 152 us | 117.6 KiB | 1.0 MiB | - |
| `memory.mapped_table` | medium | load the table | 3.66 ms | reference | 3.72 ms | 13.2 MiB | 12.8 MiB | - |
| `memory.mapped_table` | medium | map the file | 870 us | 0.24 | 875 us | 538.6 KiB | 9.0 MiB | - |
| `memory.mapped_table` | large | load the table | 35.9 ms | reference | 35.9 ms | 52.8 MiB | 53.4 MiB | - |
| `memory.mapped_table` | large | map the file | 3.97 ms | 0.11 | 4 ms | 2.1 MiB | 38.0 MiB | - |
| `memory.mapped_table` | every row | load the table | 49.1 ms | reference | 49.5 ms | 44.9 MiB | 54.3 MiB | - |
| `memory.mapped_table` | every row | map the file | 51.4 ms | 1.05 | 51.9 ms | 40.7 MiB | 55.2 MiB | - |
| `memory.newest_n` | small | keep all | 2.09 ms | reference | 2.1 ms | 656.8 KiB | 668.0 KiB | items_held 10000 |
| `memory.newest_n` | small | newest only | 5.6 ms | 2.68 (see facts) | 5.65 ms | 130.1 KiB | 132.0 KiB | items_held 1000 |
| `memory.newest_n` | medium | keep all | 14.1 ms | reference | 14.1 ms | 3.1 MiB | 3.5 MiB | items_held 50000 |
| `memory.newest_n` | medium | newest only | 27.9 ms | 1.99 (see facts) | 28.1 ms | 150.1 KiB | 224.0 KiB | items_held 1000 |
| `memory.newest_n` | large | keep all | 66.3 ms | reference | 66.4 ms | 9.4 MiB | 10.5 MiB | items_held 150000 |
| `memory.newest_n` | large | newest only | 85.5 ms | 1.29 (see facts) | 85.5 ms | 200.1 KiB | 192.0 KiB | items_held 1000 |
| `memory.overlap_scan` | small | decompress all | 4.42 ms | reference | 4.41 ms | 1.9 MiB | 8.0 KiB | read_first 124371, read_last 124375, read_absent 124354 |
| `memory.overlap_scan` | small | block by block | 3.43 ms | 0.78 | 3.43 ms | 364.1 KiB | 0 B | read_first 65536, read_last 124375, read_absent 124354 |
| `memory.overlap_scan` | medium | decompress all | 38.6 ms | reference | 38.5 ms | 9.5 MiB | 0 B | read_first 1.14545e+06, read_last 1.14545e+06, read_absent 1.14543e+06 |
| `memory.overlap_scan` | medium | block by block | 27.8 ms | 0.72 | 27.9 ms | 356.0 KiB | 152.0 KiB | read_first 65536, read_last 1.14545e+06, read_absent 1.14543e+06 |
| `memory.overlap_scan` | large | decompress all | 118 ms | reference | 118 ms | 26.4 MiB | 0 B | read_first 3.4565e+06, read_last 3.45649e+06, read_absent 3.45647e+06 |
| `memory.overlap_scan` | large | block by block | 85.6 ms | 0.73 | 86 ms | 360.4 KiB | 0 B | read_first 65536, read_last 3.45649e+06, read_absent 3.45647e+06 |
| `memory.overlay_view` | small | copy and update | 944 us | reference | 944 us | 52.9 KiB | 0 B | - |
| `memory.overlay_view` | small | overlay view | 1.58 ms | 1.67 | 1.59 ms | 38.0 KiB | 108.0 KiB | - |
| `memory.overlay_view` | medium | copy and update | 12.4 ms | reference | 12.7 ms | 244.9 KiB | 192.0 KiB | - |
| `memory.overlay_view` | medium | overlay view | 8.89 ms | 0.72 | 9.08 ms | 188.8 KiB | 336.0 KiB | - |
| `memory.overlay_view` | large | copy and update | 112 ms | reference | 113 ms | 558.4 KiB | 480.0 KiB | - |
| `memory.overlay_view` | large | overlay view | 25.8 ms | 0.23 | 26.4 ms | 375.7 KiB | 272.0 KiB | - |
| `memory.packed_pairs` | small | list of tuples | 2.12 ms | reference | 2.17 ms | 609.5 KiB | 460.0 KiB | held_bytes 533880 |
| `memory.packed_pairs` | small | packed | 2.25 ms | 1.06 (see facts) | 2.23 ms | 260.4 KiB | 44.0 KiB | held_bytes 40192 |
| `memory.packed_pairs` | medium | list of tuples | 16.2 ms | reference | 16.2 ms | 3.6 MiB | 2.7 MiB | held_bytes 3.17764e+06 |
| `memory.packed_pairs` | medium | packed | 16.9 ms | 1.04 (see facts) | 17.1 ms | 1.6 MiB | 532.0 KiB | held_bytes 240192 |
| `memory.packed_pairs` | large | list of tuples | 96.1 ms | reference | 103 ms | 14.3 MiB | 12.0 MiB | held_bytes 1.26815e+07 |
| `memory.packed_pairs` | large | packed | 69.4 ms | 0.72 (see facts) | 69.7 ms | 6.4 MiB | 2.4 MiB | held_bytes 960192 |
| `memory.shared_strings` | small | separate strings | 1.34 ms | reference | 1.35 ms | 1.2 MiB | 1.3 MiB | held_bytes 1.26159e+06 |
| `memory.shared_strings` | small | pool | 2.13 ms | 1.59 (see facts) | 2.15 ms | 632.6 KiB | 660.0 KiB | held_bytes 640377 |
| `memory.shared_strings` | medium | separate strings | 17.5 ms | reference | 17.5 ms | 12.1 MiB | 13.0 MiB | held_bytes 1.26381e+07 |
| `memory.shared_strings` | medium | pool | 20.9 ms | 1.20 (see facts) | 21 ms | 6.0 MiB | 6.6 MiB | held_bytes 6.30787e+06 |
| `memory.shared_strings` | large | separate strings | 91.3 ms | reference | 91.8 ms | 60.1 MiB | 66.9 MiB | held_bytes 6.30123e+07 |
| `memory.shared_strings` | large | pool | 112 ms | 1.23 (see facts) | 112 ms | 29.9 MiB | 32.3 MiB | held_bytes 3.1319e+07 |
| `memory.single_or_many` | small | dict of lists | 845 us | reference | 845 us | 447.3 KiB | 304.0 KiB | held_bytes 494988 |
| `memory.single_or_many` | small | one or many | 802 us | 0.95 (see facts) | 810 us | 214.7 KiB | 20.0 KiB | held_bytes 256812 |
| `memory.single_or_many` | medium | dict of lists | 14.8 ms | reference | 15.9 ms | 4.3 MiB | 4.2 MiB | held_bytes 4.90922e+06 |
| `memory.single_or_many` | medium | one or many | 14.1 ms | 0.96 (see facts) | 15.4 ms | 2.1 MiB | 1.7 MiB | held_bytes 2.55538e+06 |
| `memory.single_or_many` | large | dict of lists | 139 ms | reference | 141 ms | 17.2 MiB | 17.7 MiB | held_bytes 1.95998e+07 |
| `memory.single_or_many` | large | one or many | 107 ms | 0.77 (see facts) | 107 ms | 8.2 MiB | 7.7 MiB | held_bytes 1.01553e+07 |
| `memory.sizing` | small | one worker measured | 544 us | reference | 544 us | 162.1 KiB | 156.0 KiB | services 1000, over_their_limit 935 |
| `memory.sizing` | small | peak workers | 939 us | 1.73 (see facts) | 940 us | 163.7 KiB | 20.0 KiB | services 1000, over_their_limit 0 |
| `memory.sizing` | medium | one worker measured | 5.93 ms | reference | 5.95 ms | 1.6 MiB | 1.6 MiB | services 10000, over_their_limit 9344 |
| `memory.sizing` | medium | peak workers | 10.3 ms | 1.74 (see facts) | 10.4 ms | 1.6 MiB | 1.7 MiB | services 10000, over_their_limit 0 |
| `memory.sizing` | large | one worker measured | 51.9 ms | reference | 52 ms | 9.5 MiB | 10.7 MiB | services 60000, over_their_limit 56000 |
| `memory.sizing` | large | peak workers | 76.9 ms | 1.48 (see facts) | 76.8 ms | 9.6 MiB | 11.0 MiB | services 60000, over_their_limit 0 |
| `memory.slotted_objects` | small | attribute dictionary | 1.39 ms | reference | 1.39 ms | 510.2 KiB | 364.0 KiB | bytes_each 104.856 |
| `memory.slotted_objects` | small | slots | 1.28 ms | 0.93 (see facts) | 1.28 ms | 353.9 KiB | 292.0 KiB | bytes_each 72.856 |
| `memory.slotted_objects` | medium | attribute dictionary | 18.9 ms | reference | 18.9 ms | 5.0 MiB | 4.6 MiB | bytes_each 104.856 |
| `memory.slotted_objects` | medium | slots | 16.5 ms | 0.88 (see facts) | 16.5 ms | 3.5 MiB | 3.3 MiB | bytes_each 72.856 |
| `memory.slotted_objects` | large | attribute dictionary | 106 ms | reference | 109 ms | 19.9 MiB | 19.6 MiB | bytes_each 104.856 |
| `memory.slotted_objects` | large | slots | 98.5 ms | 0.93 (see facts) | 98.5 ms | 13.8 MiB | 13.6 MiB | bytes_each 72.856 |
| `memory.spill_to_disk` | small | memory | 36 us | reference | 36.2 us | 256.4 KiB | 112.0 KiB | content_bytes 131072 |
| `memory.spill_to_disk` | small | spill at 256 KiB | 38.1 us | 1.06 (see facts) | 38.1 us | 256.7 KiB | 60.0 KiB | content_bytes 131072 |
| `memory.spill_to_disk` | medium | memory | 3.28 ms | reference | 3.29 ms | 11.0 MiB | 10.2 MiB | content_bytes 1.04858e+07 |
| `memory.spill_to_disk` | medium | spill at 256 KiB | 8.01 ms | 2.44 (see facts) | 8.08 ms | 263.2 KiB | 248.0 KiB | content_bytes 1.04858e+07 |
| `memory.spill_to_disk` | large | memory | 47.9 ms | reference | 48.5 ms | 65.0 MiB | 62.5 MiB | content_bytes 6.5536e+07 |
| `memory.spill_to_disk` | large | spill at 256 KiB | 54.2 ms | 1.13 (see facts) | 54.2 ms | 263.2 KiB | 312.0 KiB | content_bytes 6.5536e+07 |
| `memory.streamed_table` | small | whole table | 5.15 ms | reference | 5.22 ms | 1.6 MiB | 1.4 MiB | rows 1951, output_bytes 69320 |
| `memory.streamed_table` | small | row by row | 4.71 ms | 0.91 (see facts) | 4.78 ms | 182.0 KiB | 332.0 KiB | rows 1951, output_bytes 69320 |
| `memory.streamed_table` | medium | whole table | 27.4 ms | reference | 27.5 ms | 7.4 MiB | 7.1 MiB | rows 9792, output_bytes 334986 |
| `memory.streamed_table` | medium | row by row | 23.4 ms | 0.85 (see facts) | 23.4 ms | 182.3 KiB | 292.0 KiB | rows 9792, output_bytes 334986 |
| `memory.streamed_table` | large | whole table | 118 ms | reference | 118 ms | 30.2 MiB | 28.6 MiB | rows 39186, output_bytes 1.42835e+06 |
| `memory.streamed_table` | large | row by row | 96.6 ms | 0.82 (see facts) | 97.2 ms | 182.0 KiB | 160.0 KiB | rows 39186, output_bytes 1.42835e+06 |
| `memory.thin_work_items` | small | whole requests | 1.15 ms | reference | 1.15 ms | 2.3 MiB | 260.0 KiB | queue_bytes 2.28481e+06 |
| `memory.thin_work_items` | small | three fields | 869 us | 0.75 (see facts) | 880 us | 72.6 KiB | 0 B | queue_bytes 52132 |
| `memory.thin_work_items` | medium | whole requests | 10.9 ms | reference | 11 ms | 42.3 MiB | 40.7 MiB | queue_bytes 4.28735e+07 |
| `memory.thin_work_items` | medium | three fields | 9.97 ms | 0.91 (see facts) | 9.96 ms | 769.0 KiB | 412.0 KiB | queue_bytes 521054 |
| `memory.thin_work_items` | large | whole requests | 49.3 ms | reference | 50.2 ms | 169.3 MiB | 168.1 MiB | queue_bytes 1.7154e+08 |
| `memory.thin_work_items` | large | three fields | 38.9 ms | 0.79 (see facts) | 39.2 ms | 3.0 MiB | 2.8 MiB | queue_bytes 2.08941e+06 |
| `memory.zero_copy_slices` | small | bytes slices | 390 us | reference | 398 us | 2.4 MiB | 76.0 KiB | - |
| `memory.zero_copy_slices` | small | views | 225 us | 0.58 | 228 us | 1.2 MiB | 4.0 KiB | - |
| `memory.zero_copy_slices` | medium | bytes slices | 8.46 ms | reference | 8.42 ms | 40.9 MiB | 2.5 MiB | - |
| `memory.zero_copy_slices` | medium | views | 3.23 ms | 0.38 | 3.22 ms | 20.4 MiB | 0 B | - |
| `memory.zero_copy_slices` | large | bytes slices | 97.2 ms | reference | 99.6 ms | 184.8 MiB | 36.0 KiB | - |
| `memory.zero_copy_slices` | large | views | 44.8 ms | 0.46 | 45.5 ms | 92.5 MiB | 52.0 KiB | - |
| `native.buffer_input` | small | python, list | 934 us | reference | 933 us | 152 B | 0 B | - |
| `native.buffer_input` | small | python, buffer | 1.04 ms | 1.11 | 1.06 ms | 184 B | 104.0 KiB | - |
| `native.buffer_input` | small | native, list | 400 us | 0.43 | 404 us | 104 B | 360.0 KiB | - |
| `native.buffer_input` | small | native, buffer | 33.6 us | 0.04 | 34 us | 620 B | 84.0 KiB | - |
| `native.buffer_input` | small | native, list packed first | 844 us | 0.90 | 839 us | 391.3 KiB | 332.0 KiB | - |
| `native.buffer_input` | medium | python, list | 9.06 ms | reference | 9.07 ms | 152 B | 44.0 KiB | - |
| `native.buffer_input` | medium | python, buffer | 10.4 ms | 1.15 | 10.4 ms | 184 B | 0 B | - |
| `native.buffer_input` | medium | native, list | 3.98 ms | 0.44 | 4.03 ms | 104 B | 3.6 MiB | - |
| `native.buffer_input` | medium | native, buffer | 332 us | 0.04 | 335 us | 620 B | 56.0 KiB | - |
| `native.buffer_input` | medium | native, list packed first | 8.57 ms | 0.95 | 8.54 ms | 3.8 MiB | 3.8 MiB | - |
| `native.buffer_input` | large | python, list | 35.9 ms | reference | 36.4 ms | 152 B | 0 B | - |
| `native.buffer_input` | large | python, buffer | 41 ms | 1.14 | 41.4 ms | 184 B | 72.0 KiB | - |
| `native.buffer_input` | large | native, list | 15.7 ms | 0.44 | 15.9 ms | 104 B | 15.2 MiB | - |
| `native.buffer_input` | large | native, buffer | 1.4 ms | 0.04 | 1.39 ms | 620 B | 0 B | - |
| `native.buffer_input` | large | native, list packed first | 33.9 ms | 0.94 | 33.9 ms | 15.3 MiB | 15.2 MiB | - |
| `native.coarse_call` | small | python, a call per row | 1.31 ms | reference | 1.31 ms | 63.6 KiB | 60.0 KiB | - |
| `native.coarse_call` | small | python, one call | 1.28 ms | 0.98 | 1.28 ms | 563.8 KiB | 136.0 KiB | - |
| `native.coarse_call` | small | native, a call per row | 775 us | 0.59 | 784 us | 63.2 KiB | 0 B | - |
| `native.coarse_call` | small | native, one call | 26.8 us | 0.02 | 26.8 us | 63.1 KiB | 72.0 KiB | - |
| `native.coarse_call` | medium | python, a call per row | 13 ms | reference | 13.1 ms | 638.6 KiB | 0 B | - |
| `native.coarse_call` | medium | python, one call | 13.7 ms | 1.05 | 13.7 ms | 5.5 MiB | 0 B | - |
| `native.coarse_call` | medium | native, a call per row | 7.73 ms | 0.59 | 7.72 ms | 638.5 KiB | 0 B | - |
| `native.coarse_call` | medium | native, one call | 281 us | 0.02 | 279 us | 625.6 KiB | 0 B | - |
| `native.coarse_call` | large | python, a call per row | 38.6 ms | reference | 38.7 ms | 1.9 MiB | 4.0 KiB | - |
| `native.coarse_call` | large | python, one call | 42.6 ms | 1.10 | 42.5 ms | 16.5 MiB | 136.0 KiB | - |
| `native.coarse_call` | large | native, a call per row | 23 ms | 0.60 | 23 ms | 1.9 MiB | 0 B | - |
| `native.coarse_call` | large | native, one call | 843 us | 0.02 | 856 us | 1.8 MiB | 0 B | - |
| `native.coarse_call` | long_rows | python, a call per row | 20.1 ms | reference | 20.2 ms | 10.5 KiB | 160.0 KiB | - |
| `native.coarse_call` | long_rows | python, one call | 26.4 ms | 1.31 | 26.3 ms | 18.8 MiB | 4.0 KiB | - |
| `native.coarse_call` | long_rows | native, a call per row | 517 us | 0.03 | 517 us | 10.2 KiB | 152.0 KiB | - |
| `native.coarse_call` | long_rows | native, one call | 389 us | 0.02 | 391 us | 10.0 KiB | 228.0 KiB | - |
| `native.decline_to_python` | small | whole operation again | 1.37 ms | reference | 1.37 ms | 33.9 KiB | 40.0 KiB | reads_per_body 1.25 |
| `native.decline_to_python` | small | same bytes, counted | 1.73 ms | 1.27 (see facts) | 1.79 ms | 34.6 KiB | 0 B | reads_per_body 1 |
| `native.decline_to_python` | medium | whole operation again | 13.6 ms | reference | 13.7 ms | 354.6 KiB | 368.0 KiB | reads_per_body 1.25 |
| `native.decline_to_python` | medium | same bytes, counted | 17.2 ms | 1.26 (see facts) | 17.2 ms | 355.4 KiB | 400.0 KiB | reads_per_body 1 |
| `native.decline_to_python` | large | whole operation again | 85 ms | reference | 85.2 ms | 2.1 MiB | 2.2 MiB | reads_per_body 1.25 |
| `native.decline_to_python` | large | same bytes, counted | 105 ms | 1.24 (see facts) | 106 ms | 2.1 MiB | 2.0 MiB | reads_per_body 1 |
| `native.digit_runs` | small | split and regex | 298 us | reference | 314 us | 60.2 KiB | 0 B | numbers 1000 |
| `native.digit_runs` | small | one regex, no objects | 133 us | 0.45 | 136 us | 1.6 KiB | 160.0 KiB | numbers 1000 |
| `native.digit_runs` | small | compiled, byte by byte | 16.8 us | 0.06 | 16.9 us | 84 B | 0 B | numbers 1000 |
| `native.digit_runs` | small | compiled, only words | 15.9 us | 0.05 | 16.1 us | 84 B | 124.0 KiB | numbers 1000 |
| `native.digit_runs` | small | compiled, bytes then words | 12.2 us | 0.04 | 12.3 us | 294 B | 148.0 KiB | numbers 1000 |
| `native.digit_runs` | medium | split and regex | 9.07 ms | reference | 9.09 ms | 1.7 MiB | 0 B | numbers 30000 |
| `native.digit_runs` | medium | one regex, no objects | 3.98 ms | 0.44 | 4.12 ms | 1.6 KiB | 4.0 KiB | numbers 30000 |
| `native.digit_runs` | medium | compiled, byte by byte | 536 us | 0.06 | 564 us | 84 B | 0 B | numbers 30000 |
| `native.digit_runs` | medium | compiled, only words | 497 us | 0.05 | 498 us | 84 B | 4.0 KiB | numbers 30000 |
| `native.digit_runs` | medium | compiled, bytes then words | 370 us | 0.04 | 373 us | 294 B | 0 B | numbers 30000 |
| `native.digit_runs` | large | split and regex | 108 ms | reference | 109 ms | 17.2 MiB | 0 B | numbers 300000 |
| `native.digit_runs` | large | one regex, no objects | 39.9 ms | 0.37 | 40.1 ms | 1.6 KiB | 316.0 KiB | numbers 300000 |
| `native.digit_runs` | large | compiled, byte by byte | 5.45 ms | 0.05 | 5.53 ms | 84 B | 0 B | numbers 300000 |
| `native.digit_runs` | large | compiled, only words | 5.11 ms | 0.05 | 5.12 ms | 84 B | 0 B | numbers 300000 |
| `native.digit_runs` | large | compiled, bytes then words | 3.88 ms | 0.04 | 3.83 ms | 294 B | 164.0 KiB | numbers 300000 |
| `native.digit_runs` | identifiers | split and regex | 34.2 ms | reference | 34.3 ms | 7.0 MiB | 264.0 KiB | numbers 100000 |
| `native.digit_runs` | identifiers | one regex, no objects | 15.9 ms | 0.46 | 15.9 ms | 1.6 KiB | 0 B | numbers 100000 |
| `native.digit_runs` | identifiers | compiled, byte by byte | 1.47 ms | 0.04 | 1.48 ms | 84 B | 0 B | numbers 100000 |
| `native.digit_runs` | identifiers | compiled, only words | 1.13 ms | 0.03 | 1.13 ms | 84 B | 24.0 KiB | numbers 100000 |
| `native.digit_runs` | identifiers | compiled, bytes then words | 1.29 ms | 0.04 | 1.29 ms | 294 B | 0 B | numbers 100000 |
| `native.digit_runs` | six_decimals | split and regex | 86.7 ms | reference | 86.7 ms | 14.4 MiB | 160.0 KiB | numbers 300000 |
| `native.digit_runs` | six_decimals | one regex, no objects | 30.7 ms | 0.35 | 30.8 ms | 1.6 KiB | 0 B | numbers 300000 |
| `native.digit_runs` | six_decimals | compiled, byte by byte | 1.76 ms | 0.02 | 1.79 ms | 84 B | 4.0 KiB | numbers 300000 |
| `native.digit_runs` | six_decimals | compiled, only words | 4.6 ms | 0.05 | 4.77 ms | 84 B | 8.0 KiB | numbers 300000 |
| `native.digit_runs` | six_decimals | compiled, bytes then words | 1.72 ms | 0.02 | 1.74 ms | 294 B | 0 B | numbers 300000 |
| `native.digit_runs` | short_numbers | split and regex | 78.9 ms | reference | 82.9 ms | 11.5 MiB | 0 B | numbers 300000 |
| `native.digit_runs` | short_numbers | one regex, no objects | 24.8 ms | 0.31 | 25.2 ms | 1.6 KiB | 48.0 KiB | numbers 300000 |
| `native.digit_runs` | short_numbers | compiled, byte by byte | 1.71 ms | 0.02 | 1.73 ms | 84 B | 4.0 KiB | numbers 300000 |
| `native.digit_runs` | short_numbers | compiled, only words | 3.1 ms | 0.04 | 3.12 ms | 84 B | 0 B | numbers 300000 |
| `native.digit_runs` | short_numbers | compiled, bytes then words | 1.69 ms | 0.02 | 1.69 ms | 294 B | 168.0 KiB | numbers 300000 |
| `native.direct_png` | small | python and zlib, level 1 | 3.12 ms | reference | 3.12 ms | 399.4 KiB | 368.0 KiB | text_bytes 5613, scan_bytes 46457, photo_bytes 57159 |
| `native.direct_png` | small | pillow, level 1 | 6.98 ms | 2.23 | 6.98 ms | 165.5 KiB | 9.4 MiB | text_bytes 6433, scan_bytes 50927, photo_bytes 50913 |
| `native.direct_png` | small | native, level 1 | 1.45 ms | 0.46 | 1.45 ms | 157.3 KiB | 632.0 KiB | text_bytes 8635, scan_bytes 70809, photo_bytes 80298 |
| `native.direct_png` | small | native up, level 1 | 1.65 ms | 0.53 | 1.65 ms | 165.0 KiB | 620.0 KiB | text_bytes 10553, scan_bytes 80917, photo_bytes 76163 |
| `native.direct_png` | small | python and zlib, level 6 | 14.6 ms | 4.68 | 14.6 ms | 393.8 KiB | 256.0 KiB | text_bytes 3414, scan_bytes 45210, photo_bytes 57367 |
| `native.direct_png` | small | native, level 6 | 3.71 ms | 1.19 | 3.72 ms | 106.7 KiB | 436.0 KiB | text_bytes 3285, scan_bytes 44850, photo_bytes 59777 |
| `native.direct_png` | medium | python and zlib, level 1 | 198 ms | reference | 198 ms | 13.9 MiB | 12.8 MiB | text_bytes 347742, scan_bytes 3.25131e+06, photo_bytes 3.65744e+06 |
| `native.direct_png` | medium | pillow, level 1 | 494 ms | 2.49 | 494 ms | 7.5 MiB | 22.8 MiB | text_bytes 403644, scan_bytes 3.61203e+06, photo_bytes 3.63229e+06 |
| `native.direct_png` | medium | native, level 1 | 109 ms | 0.55 | 109 ms | 10.6 MiB | 14.0 MiB | text_bytes 550895, scan_bytes 4.97872e+06, photo_bytes 5.59519e+06 |
| `native.direct_png` | medium | native up, level 1 | 136 ms | 0.69 | 136 ms | 11.3 MiB | 14.2 MiB | text_bytes 682986, scan_bytes 5.74234e+06, photo_bytes 5.38367e+06 |
| `native.direct_png` | medium | python and zlib, level 6 | 1.14 s | 5.73 | 1.14 s | 13.9 MiB | 12.6 MiB | text_bytes 206958, scan_bytes 3.16444e+06, photo_bytes 3.72818e+06 |
| `native.direct_png` | medium | native, level 6 | 261 ms | 1.32 | 264 ms | 6.9 MiB | 8.8 MiB | text_bytes 198281, scan_bytes 3.14417e+06, photo_bytes 3.89005e+06 |
| `native.direct_png` | large | python and zlib, level 1 | 785 ms | reference | 786 ms | 54.3 MiB | 47.6 MiB | text_bytes 1.38379e+06, scan_bytes 1.29362e+07, photo_bytes 1.41989e+07 |
| `native.direct_png` | large | pillow, level 1 | 1.99 s | 2.54 | 2 s | 29.3 MiB | 74.8 MiB | text_bytes 1.62222e+06, scan_bytes 1.44004e+07, photo_bytes 1.45077e+07 |
| `native.direct_png` | large | native, level 1 | 435 ms | 0.55 | 437 ms | 42.1 MiB | 54.2 MiB | text_bytes 2.20386e+06, scan_bytes 1.9789e+07, photo_bytes 2.21434e+07 |
| `native.direct_png` | large | native up, level 1 | 550 ms | 0.70 | 547 ms | 44.9 MiB | 55.8 MiB | text_bytes 2.67809e+06, scan_bytes 2.28588e+07, photo_bytes 2.15139e+07 |
| `native.direct_png` | large | python and zlib, level 6 | 4.75 s | 6.05 | 4.74 s | 54.7 MiB | 47.9 MiB | text_bytes 820620, scan_bytes 1.23965e+07, photo_bytes 1.47014e+07 |
| `native.direct_png` | large | native, level 6 | 1.06 s | 1.34 | 1.06 s | 26.9 MiB | 33.2 MiB | text_bytes 783537, scan_bytes 1.23345e+07, photo_bytes 1.50669e+07 |
| `native.fixed_decimals` | small | python, one by one | 2.95 ms | reference | 2.96 ms | 659.5 KiB | 208.0 KiB | - |
| `native.fixed_decimals` | small | python, one template | 1.62 ms | 0.55 | 1.63 ms | 457.3 KiB | 0 B | - |
| `native.fixed_decimals` | small | native, one call | 338 us | 0.11 | 340 us | 92.8 KiB | 320.0 KiB | - |
| `native.fixed_decimals` | medium | python, one by one | 31 ms | reference | 31.2 ms | 6.4 MiB | 3.7 MiB | - |
| `native.fixed_decimals` | medium | python, one template | 17.5 ms | 0.56 | 17.5 ms | 4.5 MiB | 2.0 MiB | - |
| `native.fixed_decimals` | medium | native, one call | 4.24 ms | 0.14 | 4.3 ms | 927.7 KiB | 372.0 KiB | - |
| `native.fixed_decimals` | large | python, one by one | 259 ms | reference | 260 ms | 51.4 MiB | 31.5 MiB | - |
| `native.fixed_decimals` | large | python, one template | 145 ms | 0.56 | 145 ms | 35.7 MiB | 17.2 MiB | - |
| `native.fixed_decimals` | large | native, one call | 35.9 ms | 0.14 | 35.9 ms | 7.2 MiB | 0 B | - |
| `native.fused_vectors` | small | python, step by step | 1.41 ms | reference | 1.55 ms | 133.2 KiB | 0 B | - |
| `native.fused_vectors` | small | python, one pass | 961 us | 0.68 | 1.01 ms | 113.3 KiB | 0 B | - |
| `native.fused_vectors` | small | native, one call | 185 us | 0.13 | 204 us | 19.5 KiB | 32.0 KiB | - |
| `native.fused_vectors` | single | python, step by step | 677 us | reference | 691 us | 104.5 KiB | 0 B | - |
| `native.fused_vectors` | single | python, one pass | 455 us | 0.67 | 468 us | 84.8 KiB | 4.0 KiB | - |
| `native.fused_vectors` | single | native, one call | 80.3 us | 0.12 | 81.4 us | 9.7 KiB | 0 B | - |
| `native.fused_vectors` | medium | python, step by step | 32.6 ms | reference | 33.1 ms | 3.1 MiB | 1.4 MiB | - |
| `native.fused_vectors` | medium | python, one pass | 22.1 ms | 0.68 | 22.5 ms | 2.6 MiB | 0 B | - |
| `native.fused_vectors` | medium | native, one call | 4.81 ms | 0.15 | 4.84 ms | 459.2 KiB | 0 B | - |
| `native.fused_vectors` | cut | python, step by step | 25 ms | reference | 26 ms | 3.4 MiB | 64.0 KiB | - |
| `native.fused_vectors` | cut | python, one pass | 14.3 ms | 0.57 | 14.4 ms | 5.3 MiB | 1.9 MiB | - |
| `native.fused_vectors` | cut | native, one call | 3.01 ms | 0.12 | 3.02 ms | 155.3 KiB | 0 B | - |
| `native.fused_vectors` | large | python, step by step | 180 ms | reference | 180 ms | 16.3 MiB | 7.9 MiB | - |
| `native.fused_vectors` | large | python, one pass | 118 ms | 0.65 | 118 ms | 13.7 MiB | 160.0 KiB | - |
| `native.fused_vectors` | large | native, one call | 25.9 ms | 0.14 | 26.1 ms | 2.4 MiB | 48.0 KiB | - |
| `native.inner_threads` | small | one thread per request | 34.7 us | reference | 34.9 us | 16.3 KiB | 0 B | - |
| `native.inner_threads` | small | caller splits the rows | 681 us | 19.61 | 701 us | 32.0 KiB | 168.0 KiB | - |
| `native.inner_threads` | small | threads inside the call | 150 us | 4.33 | 131 us | 16.3 KiB | 32.0 KiB | - |
| `native.inner_threads` | medium | one thread per request | 732 us | reference | 746 us | 156.9 KiB | 28.0 KiB | - |
| `native.inner_threads` | medium | caller splits the rows | 1.13 ms | 1.55 | 1.78 ms | 187.0 KiB | 0 B | - |
| `native.inner_threads` | medium | threads inside the call | 428 us | 0.58 | 400 us | 156.9 KiB | 0 B | - |
| `native.inner_threads` | large | one thread per request | 3.71 ms | reference | 3.67 ms | 625.6 KiB | 0 B | - |
| `native.inner_threads` | large | caller splits the rows | 2.36 ms | 0.64 | 5.66 ms | 695.5 KiB | 0 B | - |
| `native.inner_threads` | large | threads inside the call | 1.71 ms | 0.46 | 2.06 ms | 625.6 KiB | 4.0 KiB | - |
| `native.inner_threads` | busy | one thread per request | 3.16 ms | reference | 8.81 ms | 1.2 MiB | 4.0 KiB | - |
| `native.inner_threads` | busy | caller splits the rows | 12.2 ms | 3.86 | 18.7 ms | 1.3 MiB | 32.0 KiB | - |
| `native.inner_threads` | busy | threads inside the call | 3.3 ms | 1.04 | 6.97 ms | 1.2 MiB | 0 B | - |
| `native.kept_lock` | small | lock released around each call | 534 us | reference | 540 us | 6.6 KiB | 0 B | other_thread_steps 0 |
| `native.kept_lock` | small | lock kept | 441 us | 0.83 | 442 us | 8.9 KiB | 0 B | other_thread_steps 0 |
| `native.kept_lock` | medium | lock released around each call | 25.8 ms | reference | 25.9 ms | 6.0 KiB | 0 B | other_thread_steps 0 |
| `native.kept_lock` | medium | lock kept | 21.2 ms | 0.82 | 21.5 ms | 9.4 KiB | 0 B | other_thread_steps 0 |
| `native.kept_lock` | large | lock released around each call | 20.7 ms | reference | 21.2 ms | 8.8 KiB | 196.0 KiB | other_thread_steps 553568 |
| `native.kept_lock` | large | lock kept | 5.57 ms | 0.27 | 5.59 ms | 12.0 KiB | 268.0 KiB | other_thread_steps 0 |
| `native.kept_lock` | blocking | lock released around each call | 41.3 ms | reference | 41.3 ms | 9.1 KiB | 184.0 KiB | other_thread_steps 430744 |
| `native.kept_lock` | blocking | lock kept | 41.9 ms | 1.01 | 11.7 ms | 12.1 KiB | 216.0 KiB | other_thread_steps 92145 |
| `native.parallel_batches` | small | threads over python | 2.77 ms | reference | 2.76 ms | 101.3 KiB | 284.0 KiB | - |
| `native.parallel_batches` | small | python, in a row | 2.23 ms | 0.81 | 2.2 ms | 89.9 KiB | 116.0 KiB | - |
| `native.parallel_batches` | small | native, in a row | 503 us | 0.18 | 502 us | 40.1 KiB | 0 B | - |
| `native.parallel_batches` | small | threads over native | 880 us | 0.32 | 1.26 ms | 56.9 KiB | 260.0 KiB | - |
| `native.parallel_batches` | medium | threads over python | 66 ms | reference | 66.7 ms | 3.4 MiB | 3.2 MiB | - |
| `native.parallel_batches` | medium | python, in a row | 65.5 ms | 0.99 | 64.8 ms | 1.9 MiB | 356.0 KiB | - |
| `native.parallel_batches` | medium | native, in a row | 16.1 ms | 0.24 | 16.2 ms | 1.2 MiB | 284.0 KiB | - |
| `native.parallel_batches` | medium | threads over native | 5.56 ms | 0.08 | 18 ms | 1.2 MiB | 1.2 MiB | - |
| `native.parallel_batches` | large | threads over python | 384 ms | reference | 386 ms | 13.2 MiB | 16.1 MiB | - |
| `native.parallel_batches` | large | python, in a row | 409 ms | 1.07 | 407 ms | 9.3 MiB | 6.0 MiB | - |
| `native.parallel_batches` | large | native, in a row | 96 ms | 0.25 | 97.5 ms | 7.2 MiB | 4.2 MiB | - |
| `native.parallel_batches` | large | threads over native | 28.9 ms | 0.08 | 108 ms | 7.2 MiB | 6.9 MiB | - |
| `native.per_step_calls` | small | fused | 183 us | reference | 185 us | 19.5 KiB | 100.0 KiB | - |
| `native.per_step_calls` | small | python, three steps | 1.21 ms | 6.61 | 1.22 ms | 133.4 KiB | 164.0 KiB | - |
| `native.per_step_calls` | small | native, three calls | 288 us | 1.57 | 297 us | 129.2 KiB | 0 B | - |
| `native.per_step_calls` | medium | fused | 4.79 ms | reference | 4.97 ms | 459.2 KiB | 0 B | - |
| `native.per_step_calls` | medium | python, three steps | 28.5 ms | 5.95 | 29.1 ms | 3.1 MiB | 1.2 MiB | - |
| `native.per_step_calls` | medium | native, three calls | 7.29 ms | 1.52 | 7.53 ms | 3.0 MiB | 468.0 KiB | - |
| `native.per_step_calls` | large | fused | 26 ms | reference | 26.2 ms | 2.4 MiB | 224.0 KiB | - |
| `native.per_step_calls` | large | python, three steps | 158 ms | 6.08 | 162 ms | 16.3 MiB | 7.8 MiB | - |
| `native.per_step_calls` | large | native, three calls | 41.3 ms | 1.59 | 41.8 ms | 16.0 MiB | 2.6 MiB | - |
| `native.reused_outputs` | small | new holders for each item | 3.9 us | reference | 3.91 us | 1.5 KiB | 12.0 KiB | items 4 |
| `native.reused_outputs` | small | one set of holders | 4.15 us | 1.07 | 4.21 us | 1.4 KiB | 80.0 KiB | items 4 |
| `native.reused_outputs` | medium | new holders for each item | 18.3 ms | reference | 18.4 ms | 1.7 MiB | 1.5 MiB | items 20000 |
| `native.reused_outputs` | medium | one set of holders | 15.3 ms | 0.84 | 15.4 ms | 1.7 MiB | 1.6 MiB | items 20000 |
| `native.reused_outputs` | large | new holders for each item | 5.67 ms | reference | 5.79 ms | 407.5 KiB | 0 B | items 2350 |
| `native.reused_outputs` | large | one set of holders | 3.85 ms | 0.68 | 3.94 ms | 407.6 KiB | 16.0 KiB | items 2350 |
| `native.selective_json` | small | json.loads | 949 us | reference | 988 us | 224.4 KiB | 0 B | - |
| `native.selective_json` | small | python, numbers skipped | 366 us | 0.39 | 366 us | 128.5 KiB | 88.0 KiB | - |
| `native.selective_json` | small | native scan | 147 us | 0.16 | 148 us | 1.9 KiB | 0 B | - |
| `native.selective_json` | medium | json.loads | 15.2 ms | reference | 15.4 ms | 3.4 MiB | 0 B | - |
| `native.selective_json` | medium | python, numbers skipped | 5.7 ms | 0.37 | 5.71 ms | 1.9 MiB | 0 B | - |
| `native.selective_json` | medium | native scan | 2.33 ms | 0.15 | 2.41 ms | 1.9 KiB | 176.0 KiB | - |
| `native.selective_json` | large | json.loads | 92.9 ms | reference | 96 ms | 20.4 MiB | 0 B | - |
| `native.selective_json` | large | python, numbers skipped | 33.7 ms | 0.36 | 33.6 ms | 11.4 MiB | 108.0 KiB | - |
| `native.selective_json` | large | native scan | 14 ms | 0.15 | 14.1 ms | 1.9 KiB | 24.0 KiB | - |
| `native.selective_json` | text | json.loads | 3.56 ms | reference | 3.6 ms | 1.7 MiB | 36.0 KiB | - |
| `native.selective_json` | text | python, numbers skipped | 3.5 ms | 0.98 | 3.56 ms | 1.6 MiB | 72.0 KiB | - |
| `native.selective_json` | text | native scan | 796 us | 0.22 | 802 us | 1.9 KiB | 44.0 KiB | - |
| `native.word_scan` | small | regex and dictionary | 3.26 ms | reference | 3.25 ms | 271.6 KiB | 132.0 KiB | finds 2154 |
| `native.word_scan` | small | scanner | 395 us | 0.12 | 399 us | 269.0 KiB | 140.0 KiB | finds 2154 |
| `native.word_scan` | medium | regex and dictionary | 31.9 ms | reference | 31.8 ms | 1.3 MiB | 100.0 KiB | finds 10942 |
| `native.word_scan` | medium | scanner | 3.92 ms | 0.12 | 3.92 ms | 1.3 MiB | 0 B | finds 10942 |
| `native.word_scan` | large | regex and dictionary | 180 ms | reference | 182 ms | 6.9 MiB | 24.0 KiB | finds 55990 |
| `native.word_scan` | large | scanner | 21.6 ms | 0.12 | 21.8 ms | 6.8 MiB | 0 B | finds 55990 |
| `native.word_scan` | many_finds | regex and dictionary | 42.8 ms | reference | 43.3 ms | 11.8 MiB | 10.4 MiB | finds 96724 |
| `native.word_scan` | many_finds | scanner | 14.9 ms | 0.35 | 15 ms | 14.3 MiB | 16.1 MiB | finds 96724 |
| `native.word_scan` | other_letters | regex and dictionary | 38.6 ms | reference | 38.6 ms | 1.3 MiB | 48.0 KiB | finds 10342 |
| `native.word_scan` | other_letters | scanner | 38.3 ms | 0.99 | 38.6 ms | 1.3 MiB | 0 B | finds 10342 |
| `reliability.accept_then_deliver` | small | hold open | 4.95 us | reference | 4.86 us | 963 B | 0 B | answered 1, works_run 4, longest_seconds_held 10 |
| `reliability.accept_then_deliver` | small | accept, then deliver | 97.9 ms | 19787.83 (see facts) | 8.1 ms | 14.3 KiB | 1.4 MiB | answered 2, works_run 2, longest_seconds_held 0 |
| `reliability.accept_then_deliver` | medium | hold open | 10 us | reference | 10.1 us | 963 B | 296.0 KiB | answered 1, works_run 10, longest_seconds_held 10 |
| `reliability.accept_then_deliver` | medium | accept, then deliver | 156 ms | 15532.71 (see facts) | 11.5 ms | 18.6 KiB | 1.5 MiB | answered 4, works_run 4, longest_seconds_held 0 |
| `reliability.accept_then_deliver` | large | hold open | 18.6 us | reference | 18.3 us | 1.1 KiB | 272.0 KiB | answered 3, works_run 18, longest_seconds_held 10 |
| `reliability.accept_then_deliver` | large | accept, then deliver | 255 ms | 13731.00 (see facts) | 23.6 ms | 27.4 KiB | 1.5 MiB | answered 8, works_run 8, longest_seconds_held 0 |
| `reliability.after_commit` | small | effect inside | 2.23 ms | reference | 2.24 ms | 32.9 KiB | 852.0 KiB | orders 450, mails_without_order 50 |
| `reliability.after_commit` | small | after the commit | 2.43 ms | 1.09 (see facts) | 2.43 ms | 31.9 KiB | 1020.0 KiB | orders 450, mails_without_order 0 |
| `reliability.after_commit` | medium | effect inside | 21.7 ms | reference | 21.9 ms | 355.1 KiB | 1.3 MiB | orders 4507, mails_without_order 493 |
| `reliability.after_commit` | medium | after the commit | 23.3 ms | 1.08 (see facts) | 23.4 ms | 337.9 KiB | 1.4 MiB | orders 4507, mails_without_order 0 |
| `reliability.after_commit` | large | effect inside | 128 ms | reference | 128 ms | 2.1 MiB | 3.4 MiB | orders 26911, mails_without_order 3089 |
| `reliability.after_commit` | large | after the commit | 138 ms | 1.08 (see facts) | 138 ms | 2.0 MiB | 2.9 MiB | orders 26911, mails_without_order 0 |
| `reliability.atomic_swap` | small | rebuild in place | 1.56 ms | reference | 1.52 ms | 21.4 KiB | 148.0 KiB | files 4, good_files_after_a_failed_rebuild 0 |
| `reliability.atomic_swap` | small | build and swap | 49.1 ms | 31.59 (see facts) | 5.78 ms | 26.6 KiB | 320.0 KiB | files 4, good_files_after_a_failed_rebuild 4 |
| `reliability.atomic_swap` | medium | rebuild in place | 3.07 ms | reference | 2.99 ms | 58.7 KiB | 188.0 KiB | files 15, good_files_after_a_failed_rebuild 0 |
| `reliability.atomic_swap` | medium | build and swap | 146 ms | 47.65 (see facts) | 13.2 ms | 79.4 KiB | 296.0 KiB | files 15, good_files_after_a_failed_rebuild 15 |
| `reliability.atomic_swap` | large | rebuild in place | 8.12 ms | reference | 8.03 ms | 179.3 KiB | 144.0 KiB | files 50, good_files_after_a_failed_rebuild 0 |
| `reliability.atomic_swap` | large | build and swap | 540 ms | 66.52 (see facts) | 38.8 ms | 247.7 KiB | 352.0 KiB | files 50, good_files_after_a_failed_rebuild 50 |
| `reliability.bounded_quarantine` | small | keep all | 1.42 ms | reference | 1.4 ms | 63.5 KiB | 348.0 KiB | files_left 12, bytes_left 154822 |
| `reliability.bounded_quarantine` | small | bounded | 1.91 ms | 1.34 (see facts) | 1.89 ms | 58.9 KiB | 220.0 KiB | files_left 7, bytes_left 87235 |
| `reliability.bounded_quarantine` | medium | keep all | 5.22 ms | reference | 5.14 ms | 63.4 KiB | 192.0 KiB | files_left 60, bytes_left 596761 |
| `reliability.bounded_quarantine` | medium | bounded | 7.67 ms | 1.47 (see facts) | 7.6 ms | 22.2 KiB | 256.0 KiB | files_left 8, bytes_left 47011 |
| `reliability.bounded_quarantine` | large | keep all | 21.7 ms | reference | 21.3 ms | 231.4 KiB | 516.0 KiB | files_left 250, bytes_left 2.59088e+06 |
| `reliability.bounded_quarantine` | large | bounded | 31.3 ms | 1.44 (see facts) | 31 ms | 41.5 KiB | 260.0 KiB | files_left 7, bytes_left 95693 |
| `reliability.bounded_replay` | small | load the backlog | 3.19 ms | reference | 3.2 ms | 1.7 MiB | 1.6 MiB | entries_in_memory 2000, checkpoints 1 |
| `reliability.bounded_replay` | small | blocks of 500 | 3.04 ms | 0.95 (see facts) | 3.08 ms | 879.7 KiB | 952.0 KiB | entries_in_memory 500, checkpoints 4 |
| `reliability.bounded_replay` | medium | load the backlog | 18.4 ms | reference | 18.4 ms | 8.6 MiB | 9.1 MiB | entries_in_memory 10000, checkpoints 1 |
| `reliability.bounded_replay` | medium | blocks of 500 | 15.6 ms | 0.85 (see facts) | 15.6 ms | 881.0 KiB | 1.2 MiB | entries_in_memory 500, checkpoints 20 |
| `reliability.bounded_replay` | large | load the backlog | 92.8 ms | reference | 93.5 ms | 43.4 MiB | 44.4 MiB | entries_in_memory 50000, checkpoints 1 |
| `reliability.bounded_replay` | large | blocks of 500 | 77.8 ms | 0.84 (see facts) | 78.2 ms | 889.9 KiB | 1020.0 KiB | entries_in_memory 500, checkpoints 100 |
| `reliability.bounded_telemetry` | small | list, caller sends | 11.8 ms | reference | 770 us | 11.9 KiB | 0 B | longest_add_us 2227.7, all_adds_ms 10.997 |
| `reliability.bounded_telemetry` | small | bounded buffer | 13.4 ms | 1.14 (see facts) | 2.21 ms | 25.2 KiB | 0 B | longest_add_us 17.7, all_adds_ms 0.523 |
| `reliability.bounded_telemetry` | medium | list, caller sends | 51.8 ms | reference | 6.55 ms | 92.5 KiB | 120.0 KiB | longest_add_us 2301.2, all_adds_ms 47.103 |
| `reliability.bounded_telemetry` | medium | bounded buffer | 55.5 ms | 1.07 (see facts) | 12.5 ms | 107.9 KiB | 528.0 KiB | longest_add_us 177.1, all_adds_ms 8.455 |
| `reliability.bounded_telemetry` | large | list, caller sends | 140 ms | reference | 26.6 ms | 448.1 KiB | 268.0 KiB | longest_add_us 2658.2, all_adds_ms 138.909 |
| `reliability.bounded_telemetry` | large | bounded buffer | 149 ms | 1.07 (see facts) | 47 ms | 463.8 KiB | 632.0 KiB | longest_add_us 258.9, all_adds_ms 41.016 |
| `reliability.budget_shares` | small | one pool | 1.61 ms | reference | 1.61 ms | 28.1 KiB | 1.2 MiB | failed_users 47, failed_bulk 75, failed_tests 3, failed_at_the_last_step 0, units_used 300 |
| `reliability.budget_shares` | small | shares and a reserve | 4.77 ms | 2.95 (see facts) | 4.77 ms | 35.7 KiB | 1.1 MiB | failed_users 0, failed_bulk 110, failed_tests 20, failed_at_the_last_step 0, units_used 285 |
| `reliability.budget_shares` | medium | one pool | 15.4 ms | reference | 15.4 ms | 87.8 KiB | 952.0 KiB | failed_users 426, failed_bulk 824, failed_tests 0, failed_at_the_last_step 0, units_used 3000 |
| `reliability.budget_shares` | medium | shares and a reserve | 46.7 ms | 3.04 (see facts) | 46.8 ms | 93.5 KiB | 1.1 MiB | failed_users 10, failed_bulk 1090, failed_tests 200, failed_at_the_last_step 0, units_used 2850 |
| `reliability.budget_shares` | large | one pool | 89.1 ms | reference | 89.9 ms | 606.3 KiB | 1.5 MiB | failed_users 2572, failed_bulk 4928, failed_tests 0, failed_at_the_last_step 0, units_used 18000 |
| `reliability.budget_shares` | large | shares and a reserve | 268 ms | 3.01 (see facts) | 268 ms | 618.3 KiB | 1.3 MiB | failed_users 73, failed_bulk 6527, failed_tests 1200, failed_at_the_last_step 0, units_used 17100 |
| `reliability.changed_retry` | small | the same again | 2.48 ms | reference | 2.48 ms | 17.2 KiB | 4.0 KiB | unsolved 42, runs 242 |
| `reliability.changed_retry` | small | one setting changed | 3.11 ms | 1.26 (see facts) | 3.12 ms | 62.5 KiB | 24.0 KiB | unsolved 0, runs 242 |
| `reliability.changed_retry` | medium | the same again | 37.4 ms | reference | 37.4 ms | 93.0 KiB | 76.0 KiB | unsolved 622, runs 3622 |
| `reliability.changed_retry` | medium | one setting changed | 46.8 ms | 1.25 (see facts) | 46.9 ms | 214.3 KiB | 156.0 KiB | unsolved 0, runs 3622 |
| `reliability.changed_retry` | large | the same again | 250 ms | reference | 254 ms | 554.3 KiB | 608.0 KiB | unsolved 4072, runs 24072 |
| `reliability.changed_retry` | large | one setting changed | 311 ms | 1.24 (see facts) | 312 ms | 753.9 KiB | 764.0 KiB | unsolved 0, runs 24072 |
| `reliability.closed_preparation` | small | start over | 2.06 ms | reference | 2.06 ms | 16.8 KiB | 396.0 KiB | words_produced 551, plan_words_kept 0, words_read_again 0 |
| `reliability.closed_preparation` | small | close and continue | 2.03 ms | 0.98 (see facts) | 2.01 ms | 15.6 KiB | 136.0 KiB | words_produced 551, plan_words_kept 236, words_read_again 244 |
| `reliability.closed_preparation` | medium | start over | 17.5 ms | reference | 17.3 ms | 42.2 KiB | 216.0 KiB | words_produced 5113, plan_words_kept 0, words_read_again 0 |
| `reliability.closed_preparation` | medium | close and continue | 17.1 ms | 0.98 (see facts) | 17.2 ms | 42.3 KiB | 152.0 KiB | words_produced 5113, plan_words_kept 1475, words_read_again 1525 |
| `reliability.closed_preparation` | large | start over | 86.3 ms | reference | 88.5 ms | 88.7 KiB | 212.0 KiB | words_produced 25470, plan_words_kept 0, words_read_again 0 |
| `reliability.closed_preparation` | large | close and continue | 87.5 ms | 1.01 (see facts) | 91.1 ms | 88.8 KiB | 152.0 KiB | words_produced 25470, plan_words_kept 5841, words_read_again 6039 |
| `reliability.closed_preparation` | never_too_long | start over | 14.6 ms | reference | 14.6 ms | 42.3 KiB | 284.0 KiB | words_produced 4190, plan_words_kept 0, words_read_again 0 |
| `reliability.closed_preparation` | never_too_long | close and continue | 14.3 ms | 0.98 (see facts) | 14.5 ms | 42.3 KiB | 160.0 KiB | words_produced 4190, plan_words_kept 0, words_read_again 0 |
| `reliability.compatible_rollout` | small | fail late | 3.82 ms | reference | 3.83 ms | 2.7 KiB | 0 B | served 915, half_done 85, version_reads 0 |
| `reliability.compatible_rollout` | small | ask every time while old | 3.85 ms | 1.01 (see facts) | 3.86 ms | 6.2 KiB | 68.0 KiB | served 915, half_done 0, version_reads 105 |
| `reliability.compatible_rollout` | small | ask again at an interval | 3.79 ms | 0.99 (see facts) | 3.8 ms | 6.1 KiB | 4.0 KiB | served 913, half_done 0, version_reads 51 |
| `reliability.compatible_rollout` | medium | fail late | 19.1 ms | reference | 19.1 ms | 6.0 KiB | 60.0 KiB | served 4309, half_done 691, version_reads 0 |
| `reliability.compatible_rollout` | medium | ask every time while old | 19.3 ms | 1.01 (see facts) | 19.3 ms | 19.7 KiB | 64.0 KiB | served 4309, half_done 0, version_reads 790 |
| `reliability.compatible_rollout` | medium | ask again at an interval | 19.1 ms | 1.00 (see facts) | 19.1 ms | 19.7 KiB | 0 B | served 4306, half_done 0, version_reads 555 |
| `reliability.compatible_rollout` | large | fail late | 96.5 ms | reference | 96.6 ms | 20.4 KiB | 4.0 KiB | served 21806, half_done 3194, version_reads 0 |
| `reliability.compatible_rollout` | large | ask every time while old | 96.6 ms | 1.00 (see facts) | 96.8 ms | 71.3 KiB | 0 B | served 21806, half_done 0, version_reads 3593 |
| `reliability.compatible_rollout` | large | ask again at an interval | 96.2 ms | 1.00 (see facts) | 96.1 ms | 71.3 KiB | 0 B | served 21806, half_done 0, version_reads 3256 |
| `reliability.continue_from_partial` | small | start over | 2.25 ms | reference | 2.28 ms | 10.2 KiB | 184.0 KiB | calls 10, words_produced 394 |
| `reliability.continue_from_partial` | small | continue | 1.73 ms | 0.77 | 1.72 ms | 7.9 KiB | 148.0 KiB | calls 10, words_produced 288 |
| `reliability.continue_from_partial` | medium | start over | 15.5 ms | reference | 15.4 ms | 32.4 KiB | 56.0 KiB | calls 30, words_produced 2687 |
| `reliability.continue_from_partial` | medium | continue | 9.37 ms | 0.61 | 9.34 ms | 29.6 KiB | 232.0 KiB | calls 30, words_produced 1584 |
| `reliability.continue_from_partial` | large | start over | 44 ms | reference | 43 ms | 71.6 KiB | 188.0 KiB | calls 40, words_produced 7485 |
| `reliability.continue_from_partial` | large | continue | 26.2 ms | 0.60 | 26.4 ms | 66.2 KiB | 244.0 KiB | calls 40, words_produced 4192 |
| `reliability.cooldown` | small | call every time | 275 us | reference | 275 us | 8.5 KiB | 0 B | waited_s 188.3, calls_sent 300, answered 265 |
| `reliability.cooldown` | small | breaker | 457 us | 1.66 (see facts) | 458 us | 8.9 KiB | 72.0 KiB | waited_s 42.6, calls_sent 259, answered 253 |
| `reliability.cooldown` | medium | call every time | 2.71 ms | reference | 2.73 ms | 106.8 KiB | 0 B | waited_s 1714.2, calls_sent 3000, answered 2684 |
| `reliability.cooldown` | medium | breaker | 4.35 ms | 1.61 (see facts) | 4.38 ms | 107.2 KiB | 0 B | waited_s 303.8, calls_sent 2709, answered 2675 |
| `reliability.cooldown` | large | call every time | 27.8 ms | reference | 27.9 ms | 1.0 MiB | 1.1 MiB | waited_s 18062.7, calls_sent 30000, answered 26654 |
| `reliability.cooldown` | large | breaker | 43.4 ms | 1.56 (see facts) | 43.5 ms | 1.0 MiB | 908.0 KiB | waited_s 2927.2, calls_sent 26962, answered 26643 |
| `reliability.dead_man_switch` | small | alert on errors | 176 us | reference | 177 us | 2.6 KiB | 0 B | dead_jobs 2, noticed 0 |
| `reliability.dead_man_switch` | small | plus expected signs | 973 us | 5.52 (see facts) | 974 us | 12.3 KiB | 0 B | dead_jobs 2, noticed 2 |
| `reliability.dead_man_switch` | medium | alert on errors | 2.9 ms | reference | 2.89 ms | 8.5 KiB | 160.0 KiB | dead_jobs 10, noticed 0 |
| `reliability.dead_man_switch` | medium | plus expected signs | 13.9 ms | 4.81 (see facts) | 14 ms | 36.0 KiB | 0 B | dead_jobs 10, noticed 10 |
| `reliability.dead_man_switch` | large | alert on errors | 30 ms | reference | 30.1 ms | 22.9 KiB | 4.0 KiB | dead_jobs 30, noticed 0 |
| `reliability.dead_man_switch` | large | plus expected signs | 139 ms | 4.63 (see facts) | 140 ms | 90.7 KiB | 0 B | dead_jobs 30, noticed 30 |
| `reliability.defer_until_quota` | small | try and retry | 11.1 ms | reference | 11.1 ms | 5.0 KiB | 96.0 KiB | prepared 36, failed 10, deferred 0 |
| `reliability.defer_until_quota` | small | ask first | 1.92 ms | 0.17 | 1.93 ms | 5.0 KiB | 144.0 KiB | prepared 6, failed 0, deferred 10 |
| `reliability.defer_until_quota` | medium | try and retry | 60.4 ms | reference | 60.4 ms | 15.7 KiB | 148.0 KiB | prepared 196, failed 48, deferred 0 |
| `reliability.defer_until_quota` | medium | ask first | 16.3 ms | 0.27 | 16.3 ms | 15.9 KiB | 276.0 KiB | prepared 52, failed 0, deferred 48 |
| `reliability.defer_until_quota` | large | try and retry | 150 ms | reference | 155 ms | 34.6 KiB | 108.0 KiB | prepared 486, failed 118, deferred 0 |
| `reliability.defer_until_quota` | large | ask first | 41.3 ms | 0.28 | 41.8 ms | 34.8 KiB | 92.0 KiB | prepared 132, failed 0, deferred 118 |
| `reliability.degrade_in_order` | small | cut the older half | 4.34 ms | reference | 4.36 ms | 10.6 KiB | 0 B | refusals 100, characters_sent 164917, results_gone_without_a_trace 279 |
| `reliability.degrade_in_order` | small | ordered steps | 2.13 ms | 0.49 (see facts) | 2.13 ms | 44.1 KiB | 140.0 KiB | refusals 1, characters_sent 262243, results_gone_without_a_trace 0 |
| `reliability.degrade_in_order` | medium | cut the older half | 33 ms | reference | 33.1 ms | 62.4 KiB | 60.0 KiB | refusals 806, characters_sent 1.70579e+06, results_gone_without_a_trace 2215 |
| `reliability.degrade_in_order` | medium | ordered steps | 18.4 ms | 0.56 (see facts) | 18.5 ms | 47.6 KiB | 120.0 KiB | refusals 1, characters_sent 2.65196e+06, results_gone_without_a_trace 0 |
| `reliability.degrade_in_order` | large | cut the older half | 201 ms | reference | 201 ms | 347.1 KiB | 480.0 KiB | refusals 4669, characters_sent 1.06827e+07, results_gone_without_a_trace 12890 |
| `reliability.degrade_in_order` | large | ordered steps | 111 ms | 0.55 (see facts) | 113 ms | 69.1 KiB | 0 B | refusals 1, characters_sent 1.63087e+07, results_gone_without_a_trace 0 |
| `reliability.delta_sync` | small | list everything | 3.96 ms | reference | 3.95 ms | 901.3 KiB | 0 B | rows_read 19679 |
| `reliability.delta_sync` | small | changes only | 1.69 ms | 0.43 (see facts) | 1.69 ms | 869.1 KiB | 156.0 KiB | rows_read 2360 |
| `reliability.delta_sync` | medium | list everything | 18.1 ms | reference | 18.2 ms | 3.4 MiB | 2.6 MiB | rows_read 79139 |
| `reliability.delta_sync` | medium | changes only | 7.32 ms | 0.40 (see facts) | 7.28 ms | 3.3 MiB | 2.6 MiB | rows_read 8897 |
| `reliability.delta_sync` | large | list everything | 79.6 ms | reference | 80 ms | 15.1 MiB | 15.3 MiB | rows_read 296595 |
| `reliability.delta_sync` | large | changes only | 32 ms | 0.40 (see facts) | 32.3 ms | 14.5 MiB | 14.3 MiB | rows_read 33595 |
| `reliability.deterministic_run_log` | small | direct stream | 15.7 us | reference | 15.6 us | 2.8 KiB | 48.0 KiB | pieces_produced 278, log_writes 0 |
| `reliability.deterministic_run_log` | small | log, every piece | 36.4 ms | 2315.99 (see facts) | 7.24 ms | 32.6 KiB | 1.2 MiB | pieces_produced 100, log_writes 100 |
| `reliability.deterministic_run_log` | small | log, 200 characters | 32.2 ms | 2053.61 (see facts) | 4.12 ms | 12.0 KiB | 1.2 MiB | pieces_produced 100, log_writes 3 |
| `reliability.deterministic_run_log` | medium | direct stream | 86 us | reference | 85 us | 10.7 KiB | 92.0 KiB | pieces_produced 1411, log_writes 0 |
| `reliability.deterministic_run_log` | medium | log, every piece | 64.8 ms | 754.03 (see facts) | 20.1 ms | 68.5 KiB | 1.2 MiB | pieces_produced 500, log_writes 500 |
| `reliability.deterministic_run_log` | medium | log, 200 characters | 37.3 ms | 433.81 (see facts) | 6.25 ms | 24.0 KiB | 1.0 MiB | pieces_produced 500, log_writes 15 |
| `reliability.deterministic_run_log` | large | direct stream | 261 us | reference | 261 us | 30.5 KiB | 60.0 KiB | pieces_produced 4245, log_writes 0 |
| `reliability.deterministic_run_log` | large | log, every piece | 119 ms | 456.40 (see facts) | 44.3 ms | 157.6 KiB | 1.2 MiB | pieces_produced 1500, log_writes 1500 |
| `reliability.deterministic_run_log` | large | log, 200 characters | 32.4 ms | 124.17 (see facts) | 5.94 ms | 57.6 KiB | 1.1 MiB | pieces_produced 1500, log_writes 44 |
| `reliability.drain_without_reuse` | small | stop and retry | 126 ms | reference | 134 ms | 298.7 KiB | 1.4 MiB | orders 200, ran_twice 3, unanswered 0 |
| `reliability.drain_without_reuse` | small | drain | 278 ms | 2.20 (see facts) | 230 ms | 412.5 KiB | 1.6 MiB | orders 200, ran_twice 0, unanswered 0 |
| `reliability.drain_without_reuse` | medium | stop and retry | 407 ms | reference | 481 ms | 431.4 KiB | 1.6 MiB | orders 800, ran_twice 4, unanswered 0 |
| `reliability.drain_without_reuse` | medium | drain | 690 ms | 1.70 (see facts) | 833 ms | 493.4 KiB | 1.7 MiB | orders 800, ran_twice 0, unanswered 0 |
| `reliability.drain_without_reuse` | large | stop and retry | 934 ms | reference | 1.22 s | 656.9 KiB | 1.9 MiB | orders 2000, ran_twice 4, unanswered 0 |
| `reliability.drain_without_reuse` | large | drain | 1.55 s | 1.66 (see facts) | 2.05 s | 688.4 KiB | 2.1 MiB | orders 2000, ran_twice 0, unanswered 0 |
| `reliability.edge_log` | small | log every report | 2.97 ms | reference | 2.97 ms | 36.7 KiB | 44.0 KiB | log_lines 412 |
| `reliability.edge_log` | small | log the edges | 297 us | 0.10 | 299 us | 5.6 KiB | 96.0 KiB | log_lines 4 |
| `reliability.edge_log` | medium | log every report | 14.1 ms | reference | 14.1 ms | 163.4 KiB | 0 B | log_lines 1970 |
| `reliability.edge_log` | medium | log the edges | 1.28 ms | 0.09 | 1.29 ms | 5.7 KiB | 4.0 KiB | log_lines 5 |
| `reliability.edge_log` | large | log every report | 57.1 ms | reference | 57.2 ms | 653.3 KiB | 0 B | log_lines 7996 |
| `reliability.edge_log` | large | log the edges | 5.15 ms | 0.09 | 5.14 ms | 6.2 KiB | 0 B | log_lines 11 |
| `reliability.fail_first_guard` | small | requests find out | 770 us | reference | 772 us | 1.3 KiB | 56.0 KiB | problems 2, failed_requests 237 |
| `reliability.fail_first_guard` | small | checks at start | 1 ms | 1.30 (see facts) | 560 us | 5.7 KiB | 132.0 KiB | problems 2, failed_requests 0 |
| `reliability.fail_first_guard` | medium | requests find out | 9.04 ms | reference | 9.03 ms | 1.5 KiB | 0 B | problems 3, failed_requests 1440 |
| `reliability.fail_first_guard` | medium | checks at start | 2.52 ms | 0.28 (see facts) | 1.45 ms | 7.1 KiB | 0 B | problems 3, failed_requests 0 |
| `reliability.fail_first_guard` | large | requests find out | 100 ms | reference | 100 ms | 1.9 KiB | 0 B | problems 4, failed_requests 9635 |
| `reliability.fail_first_guard` | large | checks at start | 5.01 ms | 0.05 (see facts) | 2.89 ms | 9.4 KiB | 0 B | problems 4, failed_requests 0 |
| `reliability.first_byte_fallback` | small | retry anywhere | 1.12 ms | reference | 1.12 ms | 771.2 KiB | 196.0 KiB | mixed_answers 12, marked_incomplete 0 |
| `reliability.first_byte_fallback` | small | before the first item only | 1.95 ms | 1.74 (see facts) | 1.96 ms | 707.3 KiB | 244.0 KiB | mixed_answers 0, marked_incomplete 12 |
| `reliability.first_byte_fallback` | medium | retry anywhere | 10.2 ms | reference | 10.2 ms | 6.3 MiB | 6.0 MiB | mixed_answers 30, marked_incomplete 0 |
| `reliability.first_byte_fallback` | medium | before the first item only | 16.5 ms | 1.62 (see facts) | 16.7 ms | 5.6 MiB | 5.5 MiB | mixed_answers 0, marked_incomplete 30 |
| `reliability.first_byte_fallback` | large | retry anywhere | 59 ms | reference | 58.9 ms | 31.4 MiB | 33.9 MiB | mixed_answers 64, marked_incomplete 0 |
| `reliability.first_byte_fallback` | large | before the first item only | 75.9 ms | 1.29 (see facts) | 76.2 ms | 28.7 MiB | 31.0 MiB | mixed_answers 0, marked_incomplete 64 |
| `reliability.first_output_budget` | small | one cap of 60 s | 9.94 ms | reference | 9.96 ms | 63.7 KiB | 472.0 KiB | first_output_s 7.5, slowest_first_output_s 60.1, items_produced 942 |
| `reliability.first_output_budget` | small | 5 s until the first output | 3.65 ms | 0.37 (see facts) | 3.7 ms | 69.1 KiB | 360.0 KiB | first_output_s 2, slowest_first_output_s 5.1, items_produced 392 |
| `reliability.first_output_budget` | medium | one cap of 60 s | 41.1 ms | reference | 41.4 ms | 264.3 KiB | 536.0 KiB | first_output_s 6.9, slowest_first_output_s 60.1, items_produced 5263 |
| `reliability.first_output_budget` | medium | 5 s until the first output | 20.2 ms | 0.49 (see facts) | 20.2 ms | 285.3 KiB | 556.0 KiB | first_output_s 2.3, slowest_first_output_s 5.1, items_produced 2513 |
| `reliability.first_output_budget` | large | one cap of 60 s | 169 ms | reference | 169 ms | 1.1 MiB | 1.4 MiB | first_output_s 7.6, slowest_first_output_s 60.1, items_produced 23845 |
| `reliability.first_output_budget` | large | 5 s until the first output | 82.9 ms | 0.49 (see facts) | 83 ms | 1.1 MiB | 1.6 MiB | first_output_s 2.1, slowest_first_output_s 5.1, items_produced 10095 |
| `reliability.fixed_limits` | small | everything can be set | 1.22 ms | reference | 1.22 ms | 74.9 KiB | 8.0 KiB | limits_widened 88, options_refused 0, harmless_accepted 412 |
| `reliability.fixed_limits` | small | rule for each field | 2.35 ms | 1.93 (see facts) | 2.35 ms | 75.5 KiB | 52.0 KiB | limits_widened 0, options_refused 88, harmless_accepted 412 |
| `reliability.fixed_limits` | medium | everything can be set | 12.3 ms | reference | 12.3 ms | 615.5 KiB | 408.0 KiB | limits_widened 1006, options_refused 0, harmless_accepted 3994 |
| `reliability.fixed_limits` | medium | rule for each field | 23.1 ms | 1.87 (see facts) | 23.1 ms | 616.7 KiB | 544.0 KiB | limits_widened 0, options_refused 1006, harmless_accepted 3994 |
| `reliability.fixed_limits` | large | everything can be set | 75.5 ms | reference | 75.7 ms | 3.5 MiB | 3.1 MiB | limits_widened 6061, options_refused 0, harmless_accepted 23939 |
| `reliability.fixed_limits` | large | rule for each field | 139 ms | 1.85 (see facts) | 140 ms | 3.5 MiB | 3.3 MiB | limits_widened 0, options_refused 6061, harmless_accepted 23939 |
| `reliability.graceful_shutdown` | small | one close after the other | 588 us | reference | 590 us | 14.6 KiB | 132.0 KiB | closed_in_time 35, steps 72 |
| `reliability.graceful_shutdown` | small | phases with a budget | 3 ms | 5.10 (see facts) | 3 ms | 25.5 KiB | 288.0 KiB | closed_in_time 66, steps 72 |
| `reliability.graceful_shutdown` | medium | one close after the other | 3.63 ms | reference | 3.62 ms | 20.0 KiB | 272.0 KiB | closed_in_time 257, steps 480 |
| `reliability.graceful_shutdown` | medium | phases with a budget | 19 ms | 5.23 (see facts) | 19 ms | 31.9 KiB | 380.0 KiB | closed_in_time 440, steps 480 |
| `reliability.graceful_shutdown` | large | one close after the other | 17.5 ms | reference | 17.5 ms | 45.2 KiB | 304.0 KiB | closed_in_time 1282, steps 2400 |
| `reliability.graceful_shutdown` | large | phases with a budget | 94 ms | 5.36 (see facts) | 94 ms | 62.0 KiB | 416.0 KiB | closed_in_time 2200, steps 2400 |
| `reliability.growing_reservations` | small | worst case up front | 654 us | reference | 674 us | 196.4 KiB | 224.0 KiB | most_jobs_at_once 4, turns 27, peak_share_of_memory 1 |
| `reliability.growing_reservations` | small | growing | 643 us | 0.98 (see facts) | 630 us | 406.6 KiB | 288.0 KiB | most_jobs_at_once 20, turns 6, peak_share_of_memory 0.357918 |
| `reliability.growing_reservations` | medium | worst case up front | 2.82 ms | reference | 2.83 ms | 356.2 KiB | 416.0 KiB | most_jobs_at_once 4, turns 121, peak_share_of_memory 1 |
| `reliability.growing_reservations` | medium | growing | 5.91 ms | 2.10 (see facts) | 5.99 ms | 1.1 MiB | 332.0 KiB | most_jobs_at_once 92, turns 190, peak_share_of_memory 0.782905 |
| `reliability.growing_reservations` | large | worst case up front | 3.18 ms | reference | 3.26 ms | 1.2 MiB | 320.0 KiB | most_jobs_at_once 4, turns 124, peak_share_of_memory 1 |
| `reliability.growing_reservations` | large | growing | 7.65 ms | 2.40 (see facts) | 7.76 ms | 1.2 MiB | 336.0 KiB | most_jobs_at_once 12, turns 481, peak_share_of_memory 0.9375 |
| `reliability.guarded_slots` | small | release on the last line | 837 us | reference | 841 us | 118.3 KiB | 156.0 KiB | slots_never_given_back 443 |
| `reliability.guarded_slots` | small | lease | 2.02 ms | 2.42 (see facts) | 2.02 ms | 119.4 KiB | 0 B | slots_never_given_back 0 |
| `reliability.guarded_slots` | medium | release on the last line | 9.07 ms | reference | 9.07 ms | 1.3 MiB | 1.2 MiB | slots_never_given_back 4243 |
| `reliability.guarded_slots` | medium | lease | 20.9 ms | 2.31 (see facts) | 20.9 ms | 1.3 MiB | 1.0 MiB | slots_never_given_back 0 |
| `reliability.guarded_slots` | large | release on the last line | 46.4 ms | reference | 46.7 ms | 6.8 MiB | 6.7 MiB | slots_never_given_back 21524 |
| `reliability.guarded_slots` | large | lease | 107 ms | 2.30 (see facts) | 106 ms | 6.8 MiB | 6.7 MiB | slots_never_given_back 0 |
| `reliability.hand_back_unread` | small | one replica per request | 4.38 ms | reference | 4.86 ms | 42.0 KiB | 0 B | errors_to_client 2, attempts 6 |
| `reliability.hand_back_unread` | small | hand back unread | 6.41 ms | 1.46 (see facts) | 6.4 ms | 40.8 KiB | 160.0 KiB | errors_to_client 0, attempts 8 |
| `reliability.hand_back_unread` | medium | one replica per request | 11.3 ms | reference | 11.9 ms | 74.3 KiB | 0 B | errors_to_client 5, attempts 15 |
| `reliability.hand_back_unread` | medium | hand back unread | 16.6 ms | 1.47 (see facts) | 16.7 ms | 72.0 KiB | 0 B | errors_to_client 0, attempts 20 |
| `reliability.hand_back_unread` | large | one replica per request | 24.3 ms | reference | 26.7 ms | 165.3 KiB | 2.1 MiB | errors_to_client 10, attempts 30 |
| `reliability.hand_back_unread` | large | hand back unread | 37.9 ms | 1.56 (see facts) | 38 ms | 165.0 KiB | 2.1 MiB | errors_to_client 0, attempts 40 |
| `reliability.heartbeat_file` | small | start the application | 115 ms | reference | 706 us | 50.8 KiB | 112.0 KiB | - |
| `reliability.heartbeat_file` | small | look at the file | 1.84 us | 0.00 | 1.84 us | 916 B | 28.0 KiB | - |
| `reliability.heartbeat_file` | small | line of shell | 2.55 ms | 0.02 | 258 us | 61.3 KiB | 120.0 KiB | - |
| `reliability.heartbeat_file` | medium | start the application | 231 ms | reference | 1.7 ms | 51.3 KiB | 0 B | - |
| `reliability.heartbeat_file` | medium | look at the file | 3.76 us | 0.00 | 3.75 us | 2.1 KiB | 0 B | - |
| `reliability.heartbeat_file` | medium | line of shell | 4.5 ms | 0.02 | 554 us | 62.0 KiB | 32.0 KiB | - |
| `reliability.heartbeat_file` | large | start the application | 461 ms | reference | 2.84 ms | 51.4 KiB | 128.0 KiB | - |
| `reliability.heartbeat_file` | large | look at the file | 7.1 us | 0.00 | 7.35 us | 2.1 KiB | 76.0 KiB | - |
| `reliability.heartbeat_file` | large | line of shell | 9.4 ms | 0.02 | 1.08 ms | 62.6 KiB | 0 B | - |
| `reliability.idempotent_effects` | small | run every time | 1.47 ms | reference | 1.45 ms | 70.6 KiB | 1.2 MiB | payments 200, booked 240 |
| `reliability.idempotent_effects` | small | effect log | 5.52 ms | 3.76 (see facts) | 5.65 ms | 97.0 KiB | 1.2 MiB | payments 200, booked 200 |
| `reliability.idempotent_effects` | medium | run every time | 6.6 ms | reference | 6.55 ms | 282.6 KiB | 1.3 MiB | payments 1000, booked 1200 |
| `reliability.idempotent_effects` | medium | effect log | 25.7 ms | 3.89 (see facts) | 25.7 ms | 426.2 KiB | 1.4 MiB | payments 1000, booked 1000 |
| `reliability.idempotent_effects` | large | run every time | 25.8 ms | reference | 26.2 ms | 1.0 MiB | 2.0 MiB | payments 4000, booked 4800 |
| `reliability.idempotent_effects` | large | effect log | 105 ms | 4.09 (see facts) | 103 ms | 1.6 MiB | 2.2 MiB | payments 4000, booked 4000 |
| `reliability.independent_fallback` | small | next in the list | 385 us | reference | 386 us | 97.2 KiB | 48.0 KiB | sends 1000, seconds_paused 450 |
| `reliability.independent_fallback` | small | independent | 523 us | 1.36 (see facts) | 524 us | 115.1 KiB | 0 B | sends 200, seconds_paused 0 |
| `reliability.independent_fallback` | medium | next in the list | 3.79 ms | reference | 3.79 ms | 275.3 KiB | 160.0 KiB | sends 10000, seconds_paused 4500 |
| `reliability.independent_fallback` | medium | independent | 5.14 ms | 1.36 (see facts) | 5.16 ms | 137.9 KiB | 0 B | sends 2000, seconds_paused 0 |
| `reliability.independent_fallback` | large | next in the list | 37.4 ms | reference | 37.4 ms | 2.0 MiB | 1.9 MiB | sends 100000, seconds_paused 45000 |
| `reliability.independent_fallback` | large | independent | 51.5 ms | 1.37 (see facts) | 51.6 ms | 218.8 KiB | 0 B | sends 20000, seconds_paused 0 |
| `reliability.item_isolation` | small | plain loop | 1.03 ms | reference | 1.03 ms | 34.9 KiB | 164.0 KiB | finished 397, untouched_or_failed 603 |
| `reliability.item_isolation` | small | guard each item | 2.71 ms | 2.64 (see facts) | 2.74 ms | 83.6 KiB | 12.0 KiB | finished 995, untouched_or_failed 5 |
| `reliability.item_isolation` | medium | plain loop | 8.72 ms | reference | 8.75 ms | 266.4 KiB | 0 B | finished 3355, untouched_or_failed 6645 |
| `reliability.item_isolation` | medium | guard each item | 27 ms | 3.09 (see facts) | 27 ms | 793.7 KiB | 0 B | finished 9950, untouched_or_failed 50 |
| `reliability.item_isolation` | large | plain loop | 35.7 ms | reference | 35.9 ms | 1.1 MiB | 0 B | finished 13700, untouched_or_failed 26300 |
| `reliability.item_isolation` | large | guard each item | 108 ms | 3.03 (see facts) | 111 ms | 3.1 MiB | 0 B | finished 39800, untouched_or_failed 200 |
| `reliability.leased_jobs` | small | queue in memory | 12.5 us | reference | 12.2 us | 6.4 KiB | 8.0 KiB | finished 3, jobs 8 |
| `reliability.leased_jobs` | small | leased rows | 200 ms | 15943.17 (see facts) | 15.1 ms | 16.5 KiB | 1.2 MiB | finished 8, jobs 8 |
| `reliability.leased_jobs` | medium | queue in memory | 18.7 us | reference | 18.6 us | 7.2 KiB | 12.0 KiB | finished 10, jobs 25 |
| `reliability.leased_jobs` | medium | leased rows | 482 ms | 25805.29 (see facts) | 32.9 ms | 29.2 KiB | 1.3 MiB | finished 25, jobs 25 |
| `reliability.leased_jobs` | large | queue in memory | 38.9 us | reference | 38.5 us | 11.3 KiB | 0 B | finished 34, jobs 80 |
| `reliability.leased_jobs` | large | leased rows | 1.46 s | 37581.74 (see facts) | 96.3 ms | 31.3 KiB | 1.4 MiB | finished 80, jobs 80 |
| `reliability.limited_child` | small | in the service | 384 us | reference | 394 us | 308.0 KiB | 40.0 KiB | - |
| `reliability.limited_child` | small | limited child | 17 ms | 44.36 | 1.24 ms | 144.8 KiB | 224.0 KiB | - |
| `reliability.limited_child` | medium | in the service | 13.6 ms | reference | 13.9 ms | 9.0 MiB | 7.6 MiB | - |
| `reliability.limited_child` | medium | limited child | 33.2 ms | 2.44 | 1.58 ms | 145.4 KiB | 0 B | - |
| `reliability.limited_child` | large | in the service | 71.9 ms | reference | 71.5 ms | 36.0 MiB | 30.4 MiB | - |
| `reliability.limited_child` | large | limited child | 117 ms | 1.62 | 3.39 ms | 145.1 KiB | 156.0 KiB | - |
| `reliability.local_share` | small | store only, all wait | 34.7 ms | reference | 4.8 ms | 24.6 KiB | 1.2 MiB | limit 10, at_once_with_store 10, at_once_without 0 |
| `reliability.local_share` | small | store only, no limit | 34 ms | 0.98 (see facts) | 4.79 ms | 25.5 KiB | 1.2 MiB | limit 10, at_once_with_store 10, at_once_without 16 |
| `reliability.local_share` | small | local share | 37.2 ms | 1.07 (see facts) | 5.49 ms | 29.8 KiB | 1.1 MiB | limit 10, at_once_with_store 10, at_once_without 10 |
| `reliability.local_share` | medium | store only, all wait | 41.9 ms | reference | 7.89 ms | 27.3 KiB | 1.3 MiB | limit 10, at_once_with_store 10, at_once_without 0 |
| `reliability.local_share` | medium | store only, no limit | 41.5 ms | 0.99 (see facts) | 8.1 ms | 28.0 KiB | 1.1 MiB | limit 10, at_once_with_store 10, at_once_without 16 |
| `reliability.local_share` | medium | local share | 41.4 ms | 0.99 (see facts) | 8.06 ms | 31.2 KiB | 1.3 MiB | limit 10, at_once_with_store 10, at_once_without 10 |
| `reliability.local_share` | large | store only, all wait | 53.8 ms | reference | 15.8 ms | 28.0 KiB | 1.3 MiB | limit 10, at_once_with_store 10, at_once_without 0 |
| `reliability.local_share` | large | store only, no limit | 53.9 ms | 1.00 (see facts) | 15.9 ms | 29.5 KiB | 1.1 MiB | limit 10, at_once_with_store 10, at_once_without 16 |
| `reliability.local_share` | large | local share | 47.4 ms | 0.88 (see facts) | 15.9 ms | 34.0 KiB | 1.1 MiB | limit 10, at_once_with_store 10, at_once_without 10 |
| `reliability.mass_change_guard` | small | apply the difference | 646 us | reference | 652 us | 114.7 KiB | 0 B | lost_by_accident 1500, held_back 0 |
| `reliability.mass_change_guard` | small | guard it | 1.34 ms | 2.07 (see facts) | 1.33 ms | 120.5 KiB | 80.0 KiB | lost_by_accident 0, held_back 2 |
| `reliability.mass_change_guard` | medium | apply the difference | 18.3 ms | reference | 18.3 ms | 2.8 MiB | 2.6 MiB | lost_by_accident 35000, held_back 0 |
| `reliability.mass_change_guard` | medium | guard it | 33.9 ms | 1.86 (see facts) | 34.6 ms | 2.9 MiB | 2.8 MiB | lost_by_accident 0, held_back 4 |
| `reliability.mass_change_guard` | large | apply the difference | 94.7 ms | reference | 94.7 ms | 11.0 MiB | 10.8 MiB | lost_by_accident 150000, held_back 0 |
| `reliability.mass_change_guard` | large | guard it | 180 ms | 1.90 (see facts) | 180 ms | 11.3 MiB | 10.3 MiB | lost_by_accident 0, held_back 4 |
| `reliability.memory_admission` | small | limit on jobs | 1.07 ms | reference | 1.09 ms | 1023.7 KiB | 740.0 KiB | peak_share_of_limit 1.87132 |
| `reliability.memory_admission` | small | budget in bytes | 1.01 ms | 0.94 (see facts) | 1.04 ms | 612.4 KiB | 700.0 KiB | peak_share_of_limit 0.988111 |
| `reliability.memory_admission` | medium | limit on jobs | 11.3 ms | reference | 11.2 ms | 4.6 MiB | 4.4 MiB | peak_share_of_limit 2.21341 |
| `reliability.memory_admission` | medium | budget in bytes | 5.25 ms | 0.46 (see facts) | 5.35 ms | 2.3 MiB | 2.4 MiB | peak_share_of_limit 0.995416 |
| `reliability.memory_admission` | large | limit on jobs | 67.6 ms | reference | 68.8 ms | 9.8 MiB | 9.9 MiB | peak_share_of_limit 2.25354 |
| `reliability.memory_admission` | large | budget in bytes | 16.9 ms | 0.25 (see facts) | 17.1 ms | 5.1 MiB | 5.5 MiB | peak_share_of_limit 0.999244 |
| `reliability.mode_acknowledged` | small | flag | 1.18 ms | reference | 1.16 ms | 9.0 KiB | 60.0 KiB | old_mode_writes_after_done 79, waited_s 0 |
| `reliability.mode_acknowledged` | small | flag and answers | 1.54 ms | 1.30 (see facts) | 1.53 ms | 28.4 KiB | 1.1 MiB | old_mode_writes_after_done 0, waited_s 3.3 |
| `reliability.mode_acknowledged` | medium | flag | 4.27 ms | reference | 4.1 ms | 12.7 KiB | 136.0 KiB | old_mode_writes_after_done 420, waited_s 0 |
| `reliability.mode_acknowledged` | medium | flag and answers | 5.68 ms | 1.33 (see facts) | 5.69 ms | 45.0 KiB | 1.1 MiB | old_mode_writes_after_done 0, waited_s 4.5 |
| `reliability.mode_acknowledged` | large | flag | 18.3 ms | reference | 17.7 ms | 25.8 KiB | 192.0 KiB | old_mode_writes_after_done 1941, waited_s 0 |
| `reliability.mode_acknowledged` | large | flag and answers | 24.1 ms | 1.32 (see facts) | 24 ms | 98.2 KiB | 1.0 MiB | old_mode_writes_after_done 0, waited_s 4.9 |
| `reliability.on_demand_service` | small | always on | 25.7 ms | reference | 2.22 ms | 285.9 KiB | 704.0 KiB | pauses 1, resident_pauses 1 |
| `reliability.on_demand_service` | small | on demand | 44 ms | 1.72 (see facts) | 4.6 ms | 323.6 KiB | 632.0 KiB | pauses 1, resident_pauses 0 |
| `reliability.on_demand_service` | medium | always on | 27.7 ms | reference | 3.43 ms | 293.7 KiB | 620.0 KiB | pauses 2, resident_pauses 2 |
| `reliability.on_demand_service` | medium | on demand | 94.2 ms | 3.40 (see facts) | 10.1 ms | 345.5 KiB | 580.0 KiB | pauses 2, resident_pauses 0 |
| `reliability.on_demand_service` | large | always on | 32.5 ms | reference | 5.64 ms | 301.9 KiB | 528.0 KiB | pauses 3, resident_pauses 3 |
| `reliability.on_demand_service` | large | on demand | 143 ms | 4.41 (see facts) | 16.6 ms | 367.6 KiB | 732.0 KiB | pauses 3, resident_pauses 0 |
| `reliability.oom_victim` | small | plain child | 12.8 ms | reference | 759 us | 66.9 KiB | 256.0 KiB | jobs 1, finished 0, first_in_line 0 |
| `reliability.oom_victim` | small | expendable child | 28.6 ms | 2.23 (see facts) | 1.4 ms | 70.3 KiB | 56.0 KiB | jobs 1, finished 1, first_in_line 1 |
| `reliability.oom_victim` | medium | plain child | 56.7 ms | reference | 2.12 ms | 67.8 KiB | 220.0 KiB | jobs 4, finished 2, first_in_line 0 |
| `reliability.oom_victim` | medium | expendable child | 88.8 ms | 1.57 (see facts) | 3.68 ms | 71.3 KiB | 240.0 KiB | jobs 4, finished 4, first_in_line 1 |
| `reliability.oom_victim` | large | plain child | 115 ms | reference | 4.18 ms | 68.8 KiB | 200.0 KiB | jobs 8, finished 4, first_in_line 0 |
| `reliability.oom_victim` | large | expendable child | 185 ms | 1.61 (see facts) | 6.95 ms | 73.3 KiB | 188.0 KiB | jobs 8, finished 8, first_in_line 1 |
| `reliability.outcome_ledger` | small | written at the end | 36.6 ms | reference | 5 ms | 11.6 KiB | 1.3 MiB | requests 100, in_the_books 78, cost 1395, cost_in_the_books 1127 |
| `reliability.outcome_ledger` | small | open and close | 67.1 ms | 1.83 (see facts) | 17.1 ms | 23.3 KiB | 1.5 MiB | requests 100, in_the_books 100, cost 1395, cost_in_the_books 1395 |
| `reliability.outcome_ledger` | medium | written at the end | 51.5 ms | reference | 16.5 ms | 21.8 KiB | 1.2 MiB | requests 1000, in_the_books 791, cost 14548, cost_in_the_books 11452 |
| `reliability.outcome_ledger` | medium | open and close | 259 ms | 5.03 (see facts) | 96 ms | 23.6 KiB | 1.4 MiB | requests 1000, in_the_books 1000, cost 14548, cost_in_the_books 14548 |
| `reliability.outcome_ledger` | large | written at the end | 168 ms | reference | 59.9 ms | 21.8 KiB | 1.4 MiB | requests 5000, in_the_books 4001, cost 75147, cost_in_the_books 60258 |
| `reliability.outcome_ledger` | large | open and close | 1.19 s | 7.10 (see facts) | 472 ms | 23.8 KiB | 1.6 MiB | requests 5000, in_the_books 5000, cost 75147, cost_in_the_books 75147 |
| `reliability.outcome_window` | small | totals since the start | 2.85 ms | reference | 2.86 ms | 780 B | 124.0 KiB | false_alarms 1, outcomes_until_noticed 1000 |
| `reliability.outcome_window` | small | last 50 outcomes | 4.51 ms | 1.58 (see facts) | 4.53 ms | 1011 B | 120.0 KiB | false_alarms 0, outcomes_until_noticed 27 |
| `reliability.outcome_window` | medium | totals since the start | 11.4 ms | reference | 11.4 ms | 780 B | 20.0 KiB | false_alarms 1, outcomes_until_noticed 4000 |
| `reliability.outcome_window` | medium | last 50 outcomes | 18 ms | 1.59 (see facts) | 18.4 ms | 1011 B | 0 B | false_alarms 0, outcomes_until_noticed 25 |
| `reliability.outcome_window` | large | totals since the start | 42.2 ms | reference | 42.4 ms | 780 B | 0 B | false_alarms 1, outcomes_until_noticed 15000 |
| `reliability.outcome_window` | large | last 50 outcomes | 66.3 ms | 1.57 (see facts) | 66.5 ms | 1011 B | 64.0 KiB | false_alarms 0, outcomes_until_noticed 23 |
| `reliability.own_lease_recovery` | small | wait for the lease | 1.86 ms | reference | 1.86 ms | 24.6 KiB | 1.2 MiB | stood_still_s 600 |
| `reliability.own_lease_recovery` | small | own identity | 3.65 ms | 1.97 (see facts) | 3.66 ms | 28.0 KiB | 940.0 KiB | stood_still_s 0 |
| `reliability.own_lease_recovery` | medium | wait for the lease | 21.7 ms | reference | 21.8 ms | 112.8 KiB | 1.0 MiB | stood_still_s 600 |
| `reliability.own_lease_recovery` | medium | own identity | 34.5 ms | 1.59 (see facts) | 34.8 ms | 117.2 KiB | 1.1 MiB | stood_still_s 0 |
| `reliability.own_lease_recovery` | large | wait for the lease | 101 ms | reference | 101 ms | 395.5 KiB | 1.2 MiB | stood_still_s 600 |
| `reliability.own_lease_recovery` | large | own identity | 104 ms | 1.04 (see facts) | 104 ms | 402.1 KiB | 1.7 MiB | stood_still_s 0 |
| `reliability.park_for_decision` | small | wait inside the request | 162 us | reference | 165 us | 207.4 KiB | 260.0 KiB | peak_contexts_held 3 |
| `reliability.park_for_decision` | small | park | 87.9 ms | 540.80 (see facts) | 6.28 ms | 134.1 KiB | 1.2 MiB | peak_contexts_held 1 |
| `reliability.park_for_decision` | medium | wait inside the request | 472 us | reference | 498 us | 671.9 KiB | 796.0 KiB | peak_contexts_held 10 |
| `reliability.park_for_decision` | medium | park | 225 ms | 475.91 (see facts) | 15.7 ms | 138.2 KiB | 1.5 MiB | peak_contexts_held 1 |
| `reliability.park_for_decision` | large | wait inside the request | 1.63 ms | reference | 1.66 ms | 2.6 MiB | 2.5 MiB | peak_contexts_held 40 |
| `reliability.park_for_decision` | large | park | 637 ms | 389.70 (see facts) | 45.7 ms | 155.4 KiB | 1.4 MiB | peak_contexts_held 1 |
| `reliability.persisted_limits` | small | in memory | 35.3 us | reference | 35.3 us | 2.7 KiB | 52.0 KiB | refused 20, delivered 300 |
| `reliability.persisted_limits` | small | persisted | 24 ms | 681.37 (see facts) | 3.47 ms | 277.6 KiB | 320.0 KiB | refused 4, delivered 300 |
| `reliability.persisted_limits` | medium | in memory | 520 us | reference | 535 us | 5.8 KiB | 0 B | refused 460, delivered 4000 |
| `reliability.persisted_limits` | medium | persisted | 130 ms | 250.24 (see facts) | 18.5 ms | 291.5 KiB | 148.0 KiB | refused 23, delivered 4000 |
| `reliability.persisted_limits` | large | in memory | 3.95 ms | reference | 3.97 ms | 10.9 KiB | 0 B | refused 3300, delivered 30000 |
| `reliability.persisted_limits` | large | persisted | 387 ms | 97.96 (see facts) | 65.4 ms | 337.3 KiB | 168.0 KiB | refused 66, delivered 30000 |
| `reliability.pinned_copies` | small | compare on examples | 2.16 ms | reference | 2.27 ms | 65.1 KiB | 80.0 KiB | hidden_changes_noticed 0, gross_changes_noticed 1, alarms_for_harmless_edits 0 |
| `reliability.pinned_copies` | small | pinned fingerprints | 3.32 ms | 1.54 (see facts) | 3.33 ms | 49.1 KiB | 76.0 KiB | hidden_changes_noticed 1, gross_changes_noticed 1, alarms_for_harmless_edits 0 |
| `reliability.pinned_copies` | medium | compare on examples | 17.1 ms | reference | 17 ms | 166.3 KiB | 124.0 KiB | hidden_changes_noticed 0, gross_changes_noticed 1, alarms_for_harmless_edits 0 |
| `reliability.pinned_copies` | medium | pinned fingerprints | 25.8 ms | 1.52 (see facts) | 25.5 ms | 58.9 KiB | 0 B | hidden_changes_noticed 1, gross_changes_noticed 1, alarms_for_harmless_edits 0 |
| `reliability.pinned_copies` | large | compare on examples | 55.7 ms | reference | 55.9 ms | 305.7 KiB | 484.0 KiB | hidden_changes_noticed 0, gross_changes_noticed 1, alarms_for_harmless_edits 0 |
| `reliability.pinned_copies` | large | pinned fingerprints | 83.5 ms | 1.50 (see facts) | 85.1 ms | 76.4 KiB | 196.0 KiB | hidden_changes_noticed 1, gross_changes_noticed 1, alarms_for_harmless_edits 0 |
| `reliability.precompiled_start` | small | compared by time | 15.5 ms | reference | 448 us | 62.3 KiB | 0 B | compiled_at_start 11 |
| `reliability.precompiled_start` | small | checked hash | 10.5 ms | 0.68 | 451 us | 62.3 KiB | 0 B | compiled_at_start 0 |
| `reliability.precompiled_start` | small | unchecked hash | 10.4 ms | 0.67 | 424 us | 62.3 KiB | 0 B | compiled_at_start 0 |
| `reliability.precompiled_start` | medium | compared by time | 85.7 ms | reference | 589 us | 62.3 KiB | 32.0 KiB | compiled_at_start 61 |
| `reliability.precompiled_start` | medium | checked hash | 16.7 ms | 0.19 | 537 us | 62.3 KiB | 4.0 KiB | compiled_at_start 0 |
| `reliability.precompiled_start` | medium | unchecked hash | 15.4 ms | 0.18 | 462 us | 62.3 KiB | 68.0 KiB | compiled_at_start 0 |
| `reliability.precompiled_start` | large | compared by time | 346 ms | reference | 624 us | 62.3 KiB | 8.0 KiB | compiled_at_start 201 |
| `reliability.precompiled_start` | large | checked hash | 34.8 ms | 0.10 | 541 us | 62.3 KiB | 0 B | compiled_at_start 0 |
| `reliability.precompiled_start` | large | unchecked hash | 31.8 ms | 0.09 | 505 us | 62.3 KiB | 0 B | compiled_at_start 0 |
| `reliability.progress_heartbeat` | small | fixed timeout, short | 82.1 us | reference | 82.1 us | 1.7 KiB | 0 B | living_stopped 2, hanging_noticed_after_s 143 |
| `reliability.progress_heartbeat` | small | fixed timeout, long | 243 us | 2.96 (see facts) | 244 us | 1.8 KiB | 0 B | living_stopped 0, hanging_noticed_after_s 1643 |
| `reliability.progress_heartbeat` | small | pulse of the work | 2.51 ms | 30.58 (see facts) | 2.54 ms | 23.0 KiB | 0 B | living_stopped 0, hanging_noticed_after_s 33 |
| `reliability.progress_heartbeat` | medium | fixed timeout, short | 859 us | reference | 860 us | 3.7 KiB | 4.0 KiB | living_stopped 20, hanging_noticed_after_s 231 |
| `reliability.progress_heartbeat` | medium | fixed timeout, long | 2.66 ms | 3.10 (see facts) | 2.66 ms | 11.5 KiB | 0 B | living_stopped 0, hanging_noticed_after_s 1731 |
| `reliability.progress_heartbeat` | medium | pulse of the work | 28.5 ms | 33.18 (see facts) | 28.5 ms | 37.8 KiB | 0 B | living_stopped 0, hanging_noticed_after_s 37 |
| `reliability.progress_heartbeat` | large | fixed timeout, short | 3.53 ms | reference | 3.54 ms | 11.3 KiB | 0 B | living_stopped 80, hanging_noticed_after_s 280 |
| `reliability.progress_heartbeat` | large | fixed timeout, long | 10.8 ms | 3.08 (see facts) | 10.9 ms | 42.5 KiB | 0 B | living_stopped 0, hanging_noticed_after_s 1780 |
| `reliability.progress_heartbeat` | large | pulse of the work | 117 ms | 33.17 (see facts) | 117 ms | 62.6 KiB | 0 B | living_stopped 0, hanging_noticed_after_s 38 |
| `reliability.readiness_evidence` | small | ask everything | 3.52 ms | reference | 3.53 ms | 20.9 KiB | 324.0 KiB | probes 150, checks 450 |
| `reliability.readiness_evidence` | small | evidence | 5.71 ms | 1.62 (see facts) | 5.76 ms | 38.0 KiB | 344.0 KiB | probes 150, checks 50 |
| `reliability.readiness_evidence` | medium | ask everything | 34.2 ms | reference | 34.2 ms | 60.9 KiB | 288.0 KiB | probes 1500, checks 4500 |
| `reliability.readiness_evidence` | medium | evidence | 55 ms | 1.61 (see facts) | 55 ms | 142.4 KiB | 552.0 KiB | probes 1500, checks 500 |
| `reliability.readiness_evidence` | large | ask everything | 68.5 ms | reference | 68.5 ms | 106.1 KiB | 320.0 KiB | probes 3000, checks 9000 |
| `reliability.readiness_evidence` | large | evidence | 112 ms | 1.64 (see facts) | 112 ms | 211.0 KiB | 424.0 KiB | probes 3000, checks 1000 |
| `reliability.regex_guard` | small | search directly | 694 us | reference | 694 us | 3.2 KiB | 8.0 KiB | refused 0 |
| `reliability.regex_guard` | small | check first | 669 us | 0.96 | 672 us | 13.1 KiB | 0 B | refused 3 |
| `reliability.regex_guard` | medium | search directly | 21.4 ms | reference | 21.4 ms | 4.8 KiB | 0 B | refused 0 |
| `reliability.regex_guard` | medium | check first | 677 us | 0.03 | 676 us | 13.1 KiB | 0 B | refused 3 |
| `reliability.regex_guard` | large | search directly | 169 ms | reference | 169 ms | 4.8 KiB | 0 B | refused 0 |
| `reliability.regex_guard` | large | check first | 665 us | 0.00 | 668 us | 13.1 KiB | 0 B | refused 3 |
| `reliability.remember_refused` | small | try everything | 4.33 ms | reference | 4.43 ms | 443.0 KiB | 468.0 KiB | fetched 500, fetched_bytes 2.47587e+07 |
| `reliability.remember_refused` | small | remember refusals | 11.8 ms | 2.72 (see facts) | 6.55 ms | 405.4 KiB | 536.0 KiB | fetched 460, fetched_bytes 8.75874e+06 |
| `reliability.remember_refused` | medium | try everything | 40.7 ms | reference | 40.9 ms | 891.0 KiB | 1.0 MiB | fetched 5000, fetched_bytes 2.47635e+08 |
| `reliability.remember_refused` | medium | remember refusals | 46.7 ms | 1.15 (see facts) | 41.6 ms | 557.3 KiB | 1012.0 KiB | fetched 4600, fetched_bytes 8.76346e+07 |
| `reliability.remember_refused` | large | try everything | 205 ms | reference | 208 ms | 2.8 MiB | 2.5 MiB | fetched 25000, fetched_bytes 1.23637e+09 |
| `reliability.remember_refused` | large | remember refusals | 203 ms | 0.99 (see facts) | 204 ms | 2.6 MiB | 3.2 MiB | fetched 23000, fetched_bytes 4.36368e+08 |
| `reliability.repeated_call_guard` | small | run each call | 1.87 ms | reference | 1.91 ms | 89.6 KiB | 0 B | calls_made 1692, steps 1692, runs_at_the_step_limit 32, facts_found 533 |
| `reliability.repeated_call_guard` | small | guard | 12.3 ms | 6.56 (see facts) | 12.6 ms | 100.5 KiB | 136.0 KiB | calls_made 612, steps 673, runs_at_the_step_limit 0, facts_found 589 |
| `reliability.repeated_call_guard` | medium | run each call | 18 ms | reference | 18.2 ms | 847.2 KiB | 860.0 KiB | calls_made 15886, steps 15886, runs_at_the_step_limit 291, facts_found 5311 |
| `reliability.repeated_call_guard` | medium | guard | 125 ms | 6.95 (see facts) | 125 ms | 938.1 KiB | 1.0 MiB | calls_made 6225, steps 6748, runs_at_the_step_limit 0, facts_found 6008 |
| `reliability.repeated_call_guard` | large | run each call | 94.1 ms | reference | 94.6 ms | 4.1 MiB | 4.4 MiB | calls_made 81839, steps 81839, runs_at_the_step_limit 1513, facts_found 26711 |
| `reliability.repeated_call_guard` | large | guard | 630 ms | 6.69 (see facts) | 631 ms | 4.5 MiB | 4.9 MiB | calls_made 31208, steps 34000, runs_at_the_step_limit 0, facts_found 30086 |
| `reliability.replace_despite_close_error` | small | close, then open | 23.2 us | reference | 23.3 us | 9.0 KiB | 0 B | jobs_answered 15, helpers_opened 3 |
| `reliability.replace_despite_close_error` | small | detach first | 1.49 ms | 64.35 (see facts) | 899 us | 12.7 KiB | 0 B | jobs_answered 60, helpers_opened 12 |
| `reliability.replace_despite_close_error` | medium | close, then open | 177 us | reference | 178 us | 9.8 KiB | 4.0 KiB | jobs_answered 15, helpers_opened 3 |
| `reliability.replace_despite_close_error` | medium | detach first | 12.8 ms | 72.18 (see facts) | 7.68 ms | 29.5 KiB | 0 B | jobs_answered 500, helpers_opened 100 |
| `reliability.replace_despite_close_error` | large | close, then open | 696 us | reference | 700 us | 21.5 KiB | 0 B | jobs_answered 15, helpers_opened 3 |
| `reliability.replace_despite_close_error` | large | detach first | 51.1 ms | 73.40 (see facts) | 30.5 ms | 76.2 KiB | 0 B | jobs_answered 2000, helpers_opened 400 |
| `reliability.restore_keeps_deletions` | small | restore all | 77.4 ms | reference | 10.6 ms | 182.6 KiB | 236.0 KiB | rows_restored 918, deleted_rows_back 102, deleted_files_back 2 |
| `reliability.restore_keeps_deletions` | small | without deletions | 85.4 ms | 1.10 (see facts) | 16.3 ms | 174.0 KiB | 288.0 KiB | rows_restored 918, deleted_rows_back 0, deleted_files_back 0 |
| `reliability.restore_keeps_deletions` | medium | restore all | 80.3 ms | reference | 23.6 ms | 892.1 KiB | 832.0 KiB | rows_restored 4590, deleted_rows_back 510, deleted_files_back 10 |
| `reliability.restore_keeps_deletions` | medium | without deletions | 106 ms | 1.32 (see facts) | 44.6 ms | 841.5 KiB | 1.8 MiB | rows_restored 4590, deleted_rows_back 0, deleted_files_back 0 |
| `reliability.restore_keeps_deletions` | large | restore all | 125 ms | reference | 63.1 ms | 3.7 MiB | 2.7 MiB | rows_restored 18360, deleted_rows_back 2040, deleted_files_back 40 |
| `reliability.restore_keeps_deletions` | large | without deletions | 198 ms | 1.58 (see facts) | 137 ms | 3.5 MiB | 6.6 MiB | rows_restored 18360, deleted_rows_back 0, deleted_files_back 0 |
| `reliability.restore_rehearsal` | small | finished and not empty | 107 us | reference | 108 us | 3.0 KiB | 56.0 KiB | damaged_backups 5, damage_noticed 0, good_backups_refused 0 |
| `reliability.restore_rehearsal` | small | restored and compared | 14 ms | 130.84 (see facts) | 14.1 ms | 275.4 KiB | 252.0 KiB | damaged_backups 5, damage_noticed 5, good_backups_refused 0 |
| `reliability.restore_rehearsal` | medium | finished and not empty | 106 us | reference | 106 us | 3.0 KiB | 0 B | damaged_backups 5, damage_noticed 0, good_backups_refused 0 |
| `reliability.restore_rehearsal` | medium | restored and compared | 119 ms | 1126.17 (see facts) | 118 ms | 306.1 KiB | 136.0 KiB | damaged_backups 5, damage_noticed 5, good_backups_refused 0 |
| `reliability.restore_rehearsal` | large | finished and not empty | 103 us | reference | 104 us | 3.0 KiB | 44.0 KiB | damaged_backups 5, damage_noticed 0, good_backups_refused 0 |
| `reliability.restore_rehearsal` | large | restored and compared | 683 ms | 6597.70 (see facts) | 679 ms | 462.3 KiB | 36.0 KiB | damaged_backups 5, damage_noticed 5, good_backups_refused 0 |
| `reliability.resumable_steps` | small | from the top | 3.26 ms | reference | 3.4 ms | 4.8 KiB | 108.0 KiB | steps_run 21 |
| `reliability.resumable_steps` | small | step log | 130 ms | 39.96 | 10.1 ms | 12.5 KiB | 1.2 MiB | steps_run 10 |
| `reliability.resumable_steps` | medium | from the top | 24.7 ms | reference | 24.7 ms | 6.4 KiB | 108.0 KiB | steps_run 31 |
| `reliability.resumable_steps` | medium | step log | 206 ms | 8.31 | 31.4 ms | 15.1 KiB | 1.1 MiB | steps_run 14 |
| `reliability.resumable_steps` | large | from the top | 58 ms | reference | 56.4 ms | 8.0 KiB | 120.0 KiB | steps_run 42 |
| `reliability.resumable_steps` | large | step log | 267 ms | 4.61 | 53.1 ms | 17.5 KiB | 1.2 MiB | steps_run 18 |
| `reliability.retry_by_failure_age` | small | repeat every failure | 579 us | reference | 578 us | 35.4 KiB | 168.0 KiB | attempts 1241, during_overload 398, simulated_s 2095.04 |
| `reliability.retry_by_failure_age` | small | repeat quick ones | 1.69 ms | 2.92 (see facts) | 1.69 ms | 36.0 KiB | 0 B | attempts 1042, during_overload 199, simulated_s 1080.14 |
| `reliability.retry_by_failure_age` | medium | repeat every failure | 5.74 ms | reference | 5.81 ms | 334.3 KiB | 320.0 KiB | attempts 12414, during_overload 3998, simulated_s 21039.8 |
| `reliability.retry_by_failure_age` | medium | repeat quick ones | 17.1 ms | 2.97 (see facts) | 17.2 ms | 335.3 KiB | 212.0 KiB | attempts 10415, during_overload 1999, simulated_s 10844.9 |
| `reliability.retry_by_failure_age` | large | repeat every failure | 28.8 ms | reference | 28.8 ms | 1.6 MiB | 1.4 MiB | attempts 62012, during_overload 19998, simulated_s 105232 |
| `reliability.retry_by_failure_age` | large | repeat quick ones | 84 ms | 2.92 (see facts) | 84 ms | 1.6 MiB | 1.6 MiB | attempts 52013, during_overload 9999, simulated_s 54236.7 |
| `reliability.retry_policy` | small | fixed pause | 222 us | reference | 223 us | 18.3 KiB | 56.0 KiB | calls 535, worst_tenth_of_a_second 100 |
| `reliability.retry_policy` | small | retry policy | 628 us | 2.82 (see facts) | 630 us | 21.9 KiB | 0 B | calls 472, worst_tenth_of_a_second 37 |
| `reliability.retry_policy` | medium | fixed pause | 2.33 ms | reference | 2.33 ms | 195.3 KiB | 244.0 KiB | calls 5637, worst_tenth_of_a_second 1000 |
| `reliability.retry_policy` | medium | retry policy | 6.24 ms | 2.68 (see facts) | 6.3 ms | 174.3 KiB | 132.0 KiB | calls 4720, worst_tenth_of_a_second 279 |
| `reliability.retry_policy` | large | fixed pause | 24.2 ms | reference | 24.3 ms | 2.0 MiB | 2.5 MiB | calls 57119, worst_tenth_of_a_second 10000 |
| `reliability.retry_policy` | large | retry policy | 64.1 ms | 2.65 (see facts) | 64.1 ms | 1.6 MiB | 1.9 MiB | calls 47082, worst_tenth_of_a_second 2853 |
| `reliability.room_check` | small | start and hope | 4.53 ms | reference | 2.93 ms | 4.2 KiB | 56.0 KiB | mib_written_for_nothing 2 |
| `reliability.room_check` | small | ask first | 2.88 ms | 0.63 | 1.98 ms | 5.8 KiB | 196.0 KiB | mib_written_for_nothing 0 |
| `reliability.room_check` | medium | start and hope | 11.7 ms | reference | 9.02 ms | 4.2 KiB | 72.0 KiB | mib_written_for_nothing 10.5 |
| `reliability.room_check` | medium | ask first | 5.54 ms | 0.47 | 4.01 ms | 6.7 KiB | 128.0 KiB | mib_written_for_nothing 0 |
| `reliability.room_check` | large | start and hope | 27 ms | reference | 21.3 ms | 4.4 KiB | 40.0 KiB | mib_written_for_nothing 15 |
| `reliability.room_check` | large | ask first | 19 ms | 0.70 | 13.7 ms | 7.5 KiB | 200.0 KiB | mib_written_for_nothing 0 |
| `reliability.schedule_slots` | small | sleep for the interval | 191 us | reference | 193 us | 4.9 KiB | 68.0 KiB | runs 6, slots 2, latest_start_s 900 |
| `reliability.schedule_slots` | small | claim a slot | 99.2 ms | 518.11 (see facts) | 11.6 ms | 7.2 KiB | 1.2 MiB | runs 2, slots 2, latest_start_s 0 |
| `reliability.schedule_slots` | medium | sleep for the interval | 226 us | reference | 228 us | 7.9 KiB | 140.0 KiB | runs 24, slots 8, latest_start_s 2700 |
| `reliability.schedule_slots` | medium | claim a slot | 312 ms | 1380.68 (see facts) | 36.2 ms | 8.3 KiB | 1.2 MiB | runs 8, slots 8, latest_start_s 0 |
| `reliability.schedule_slots` | large | sleep for the interval | 240 us | reference | 239 us | 10.0 KiB | 312.0 KiB | runs 36, slots 12, latest_start_s 2700 |
| `reliability.schedule_slots` | large | claim a slot | 393 ms | 1639.15 (see facts) | 51.2 ms | 8.8 KiB | 1.3 MiB | runs 12, slots 12, latest_start_s 0 |
| `reliability.settings_snapshot` | small | read the store | 1.87 ms | reference | 1.88 ms | 29.8 KiB | 64.0 KiB | store_reads 300 |
| `reliability.settings_snapshot` | small | snapshot | 91 us | 0.05 | 90.9 us | 11.6 KiB | 0 B | store_reads 2 |
| `reliability.settings_snapshot` | medium | read the store | 15.1 ms | reference | 15.1 ms | 144.1 KiB | 88.0 KiB | store_reads 2400 |
| `reliability.settings_snapshot` | medium | snapshot | 572 us | 0.04 | 574 us | 63.4 KiB | 0 B | store_reads 9 |
| `reliability.settings_snapshot` | large | read the store | 46.6 ms | reference | 46.7 ms | 421.3 KiB | 252.0 KiB | store_reads 7500 |
| `reliability.settings_snapshot` | large | snapshot | 1.71 ms | 0.04 | 1.71 ms | 188.4 KiB | 284.0 KiB | store_reads 26 |
| `reliability.size_prediction` | small | evaluate, then check | 1.78 ms | reference | 1.78 ms | 1.0 MiB | 864.0 KiB | refused 6 |
| `reliability.size_prediction` | small | predict the size | 689 us | 0.39 | 694 us | 31.5 KiB | 92.0 KiB | refused 6 |
| `reliability.size_prediction` | medium | evaluate, then check | 16.2 ms | reference | 16.2 ms | 3.4 MiB | 2.6 MiB | refused 6 |
| `reliability.size_prediction` | medium | predict the size | 2.27 ms | 0.14 | 2.27 ms | 36.3 KiB | 0 B | refused 6 |
| `reliability.size_prediction` | large | evaluate, then check | 112 ms | reference | 114 ms | 851.3 KiB | 480.0 KiB | refused 6 |
| `reliability.size_prediction` | large | predict the size | 11.3 ms | 0.10 | 11.3 ms | 60.3 KiB | 184.0 KiB | refused 6 |
| `reliability.stable_spread` | small | full hour | 217 us | reference | 219 us | 80.3 KiB | 0 B | most_in_one_second 1000 |
| `reliability.stable_spread` | small | spread | 1.73 ms | 7.96 (see facts) | 1.73 ms | 80.9 KiB | 72.0 KiB | most_in_one_second 4 |
| `reliability.stable_spread` | medium | full hour | 2.13 ms | reference | 2.13 ms | 791.9 KiB | 572.0 KiB | most_in_one_second 10000 |
| `reliability.stable_spread` | medium | spread | 17.2 ms | 8.09 (see facts) | 17.2 ms | 792.5 KiB | 620.0 KiB | most_in_one_second 10 |
| `reliability.stable_spread` | large | full hour | 11.1 ms | reference | 11.1 ms | 3.9 MiB | 3.7 MiB | most_in_one_second 50000 |
| `reliability.stable_spread` | large | spread | 86.9 ms | 7.84 (see facts) | 87.3 ms | 3.9 MiB | 3.8 MiB | most_in_one_second 31 |
| `reliability.stated_coverage` | small | zero or part | 585 us | reference | 603 us | 3.6 KiB | 64.0 KiB | wrong_without_saying 5, marked 0 |
| `reliability.stated_coverage` | small | stated coverage | 803 us | 1.37 (see facts) | 810 us | 5.8 KiB | 60.0 KiB | wrong_without_saying 0, marked 5 |
| `reliability.stated_coverage` | medium | zero or part | 2.59 ms | reference | 2.55 ms | 10.4 KiB | 0 B | wrong_without_saying 23, marked 0 |
| `reliability.stated_coverage` | medium | stated coverage | 3.35 ms | 1.30 (see facts) | 3.37 ms | 13.0 KiB | 0 B | wrong_without_saying 0, marked 23 |
| `reliability.stated_coverage` | large | zero or part | 10.6 ms | reference | 10.5 ms | 36.3 KiB | 0 B | wrong_without_saying 87, marked 0 |
| `reliability.stated_coverage` | large | stated coverage | 13.1 ms | 1.24 (see facts) | 13 ms | 40.2 KiB | 0 B | wrong_without_saying 0, marked 87 |
| `reliability.supervised_loops` | small | bare tasks | 1.55 ms | reference | 1.55 ms | 34.3 KiB | 440.0 KiB | items_handled 279 |
| `reliability.supervised_loops` | small | supervisor | 2.43 ms | 1.57 (see facts) | 2.43 ms | 47.2 KiB | 440.0 KiB | items_handled 459 |
| `reliability.supervised_loops` | medium | bare tasks | 15.8 ms | reference | 15.8 ms | 107.1 KiB | 572.0 KiB | items_handled 3854 |
| `reliability.supervised_loops` | medium | supervisor | 24 ms | 1.52 (see facts) | 24.2 ms | 164.8 KiB | 460.0 KiB | items_handled 5968 |
| `reliability.supervised_loops` | large | bare tasks | 56.9 ms | reference | 57.2 ms | 461.9 KiB | 756.0 KiB | items_handled 14628 |
| `reliability.supervised_loops` | large | supervisor | 91.6 ms | 1.61 (see facts) | 92.9 ms | 803.4 KiB | 948.0 KiB | items_handled 23939 |
| `reliability.template_copy` | small | initialise each time | 5.25 ms | reference | 4.92 ms | 12.2 KiB | 312.0 KiB | initialised 3 |
| `reliability.template_copy` | small | copy a template | 10.9 ms | 2.08 | 10.4 ms | 33.4 KiB | 448.0 KiB | initialised 1 |
| `reliability.template_copy` | medium | initialise each time | 23.2 ms | reference | 23 ms | 13.2 KiB | 252.0 KiB | initialised 5 |
| `reliability.template_copy` | medium | copy a template | 38.8 ms | 1.67 | 40.1 ms | 49.4 KiB | 560.0 KiB | initialised 1 |
| `reliability.template_copy` | large | initialise each time | 36.5 ms | reference | 36.2 ms | 14.7 KiB | 268.0 KiB | initialised 8 |
| `reliability.template_copy` | large | copy a template | 55.6 ms | 1.52 | 54.9 ms | 50.0 KiB | 496.0 KiB | initialised 1 |
| `reliability.unreferenced_sweep` | small | delete what is not named | 225 us | reference | 226 us | 65.0 KiB | 0 B | lost_objects 29, requests 396 |
| `reliability.unreferenced_sweep` | small | grace and a second look | 426 us | 1.89 (see facts) | 425 us | 81.5 KiB | 0 B | lost_objects 0, requests 741 |
| `reliability.unreferenced_sweep` | medium | delete what is not named | 7.58 ms | reference | 7.6 ms | 582.4 KiB | 336.0 KiB | lost_objects 280, requests 3956 |
| `reliability.unreferenced_sweep` | medium | grace and a second look | 10.6 ms | 1.41 (see facts) | 10.7 ms | 460.3 KiB | 60.0 KiB | lost_objects 0, requests 7381 |
| `reliability.unreferenced_sweep` | large | delete what is not named | 98 ms | reference | 98.5 ms | 2.4 MiB | 2.1 MiB | lost_objects 1189, requests 16003 |
| `reliability.unreferenced_sweep` | large | grace and a second look | 125 ms | 1.28 (see facts) | 127 ms | 2.0 MiB | 1.6 MiB | lost_objects 0, requests 29750 |
| `reliability.unusable_is_not_empty` | small | empty list | 3.27 ms | reference | 3.3 ms | 1.0 MiB | 420.0 KiB | looked_empty 38, known_unusable 0 |
| `reliability.unusable_is_not_empty` | small | explicit outcome | 3.51 ms | 1.07 (see facts) | 3.51 ms | 1.0 MiB | 696.0 KiB | looked_empty 38, known_unusable 17 |
| `reliability.unusable_is_not_empty` | medium | empty list | 16.7 ms | reference | 16.7 ms | 5.1 MiB | 5.2 MiB | looked_empty 191, known_unusable 0 |
| `reliability.unusable_is_not_empty` | medium | explicit outcome | 17.7 ms | 1.06 (see facts) | 17.7 ms | 5.2 MiB | 5.6 MiB | looked_empty 191, known_unusable 92 |
| `reliability.unusable_is_not_empty` | large | empty list | 87.8 ms | reference | 88.6 ms | 25.7 MiB | 27.9 MiB | looked_empty 926, known_unusable 0 |
| `reliability.unusable_is_not_empty` | large | explicit outcome | 94.1 ms | 1.07 (see facts) | 93.9 ms | 26.4 MiB | 28.5 MiB | looked_empty 926, known_unusable 484 |
| `reliability.usable_first` | small | one pipeline | 1.59 ms | reference | 1.6 ms | 6.1 KiB | 0 B | steps 20, mean_steps_until_readable 12 |
| `reliability.usable_first` | small | usable first | 2.66 ms | 1.67 (see facts) | 2.67 ms | 27.8 KiB | 1.1 MiB | steps 20, mean_steps_until_readable 3 |
| `reliability.usable_first` | medium | one pipeline | 24.9 ms | reference | 24.9 ms | 31.0 KiB | 232.0 KiB | steps 160, mean_steps_until_readable 82 |
| `reliability.usable_first` | medium | usable first | 31.4 ms | 1.26 (see facts) | 31.4 ms | 58.4 KiB | 1.2 MiB | steps 160, mean_steps_until_readable 20.5 |
| `reliability.usable_first` | large | one pipeline | 189 ms | reference | 196 ms | 152.2 KiB | 240.0 KiB | steps 800, mean_steps_until_readable 402 |
| `reliability.usable_first` | large | usable first | 226 ms | 1.19 (see facts) | 234 ms | 196.3 KiB | 1.6 MiB | steps 800, mean_steps_until_readable 100.5 |
| `reliability.warmup_before_ready` | small | ready at once | 1.66 ms | reference | 1.67 ms | 1.8 MiB | 1.0 MiB | entries_built_in_first_request 20000, entries_built_before_ready 0 |
| `reliability.warmup_before_ready` | small | warm up first | 2.08 ms | 1.25 (see facts) | 1.99 ms | 1.8 MiB | 1.5 MiB | entries_built_in_first_request 0, entries_built_before_ready 20000 |
| `reliability.warmup_before_ready` | medium | ready at once | 10.4 ms | reference | 10.5 ms | 12.8 MiB | 12.0 MiB | entries_built_in_first_request 100000, entries_built_before_ready 0 |
| `reliability.warmup_before_ready` | medium | warm up first | 10.6 ms | 1.02 (see facts) | 9.06 ms | 12.8 MiB | 12.0 MiB | entries_built_in_first_request 0, entries_built_before_ready 100000 |
| `reliability.warmup_before_ready` | large | ready at once | 56.6 ms | reference | 57.3 ms | 51.1 MiB | 50.4 MiB | entries_built_in_first_request 500000, entries_built_before_ready 0 |
| `reliability.warmup_before_ready` | large | warm up first | 57 ms | 1.01 (see facts) | 55.3 ms | 51.1 MiB | 50.7 MiB | entries_built_in_first_request 0, entries_built_before_ready 500000 |
| `reliability.write_behind` | small | write each event | 4.12 ms | reference | 1.73 ms | 18.6 KiB | 0 B | transactions 100 |
| `reliability.write_behind` | small | write behind | 395 us | 0.10 | 331 us | 10.9 KiB | 0 B | transactions 1 |
| `reliability.write_behind` | medium | write each event | 22.6 ms | reference | 9.04 ms | 38.3 KiB | 0 B | transactions 600 |
| `reliability.write_behind` | medium | write behind | 912 us | 0.04 | 817 us | 25.5 KiB | 72.0 KiB | transactions 1 |
| `reliability.write_behind` | large | write each event | 466 ms | reference | 57.3 ms | 63.5 KiB | 0 B | transactions 3000 |
| `reliability.write_behind` | large | write behind | 3.74 ms | 0.01 | 3.91 ms | 54.4 KiB | 144.0 KiB | transactions 1 |
| `serialization.abandon_larger` | small | finish every way | 18.9 ms | reference | 18.7 ms | 8.7 MiB | 2.6 MiB | winner 0, output_bytes 19671 |
| `serialization.abandon_larger` | small | abandon the larger | 19.2 ms | 1.01 | 18.8 ms | 8.7 MiB | 2.6 MiB | winner 0, output_bytes 19671 |
| `serialization.abandon_larger` | medium | finish every way | 230 ms | reference | 252 ms | 9.0 MiB | 3.3 MiB | winner 0, output_bytes 186347 |
| `serialization.abandon_larger` | medium | abandon the larger | 217 ms | 0.94 | 249 ms | 9.0 MiB | 3.4 MiB | winner 0, output_bytes 186347 |
| `serialization.abandon_larger` | large | finish every way | 930 ms | reference | 935 ms | 10.2 MiB | 0 B | winner 0, output_bytes 741286 |
| `serialization.abandon_larger` | large | abandon the larger | 1.1 s | 1.18 | 1.07 s | 10.2 MiB | 0 B | winner 0, output_bytes 741286 |
| `serialization.abandon_larger` | best_last | finish every way | 198 ms | reference | 204 ms | 9.1 MiB | 3.5 MiB | winner 3, output_bytes 186347 |
| `serialization.abandon_larger` | best_last | abandon the larger | 208 ms | 1.05 | 210 ms | 9.1 MiB | 3.4 MiB | winner 3, output_bytes 186347 |
| `serialization.abandon_larger` | far_repeats | finish every way | 55 ms | reference | 55 ms | 8.8 MiB | 4.5 MiB | winner 0, output_bytes 100788 |
| `serialization.abandon_larger` | far_repeats | abandon the larger | 28.8 ms | 0.52 | 29 ms | 8.8 MiB | 4.4 MiB | winner 0, output_bytes 100788 |
| `serialization.abandon_larger` | noise | finish every way | 98.6 ms | reference | 101 ms | 9.4 MiB | 4.1 MiB | winner 1, output_bytes 400080 |
| `serialization.abandon_larger` | noise | abandon the larger | 98.2 ms | 1.00 | 98.7 ms | 9.4 MiB | 4.1 MiB | winner 1, output_bytes 400080 |
| `serialization.ascii_shortcut` | small | all steps | 1.45 ms | reference | 1.45 ms | 179.1 KiB | 204.0 KiB | - |
| `serialization.ascii_shortcut` | small | ASCII short cut | 229 us | 0.16 | 231 us | 178.5 KiB | 224.0 KiB | - |
| `serialization.ascii_shortcut` | medium | all steps | 15.5 ms | reference | 15.6 ms | 1.8 MiB | 1.2 MiB | - |
| `serialization.ascii_shortcut` | medium | ASCII short cut | 3.4 ms | 0.22 | 3.39 ms | 1.8 MiB | 1.1 MiB | - |
| `serialization.ascii_shortcut` | large | all steps | 95.1 ms | reference | 95.7 ms | 10.5 MiB | 4.5 MiB | - |
| `serialization.ascii_shortcut` | large | ASCII short cut | 22.7 ms | 0.24 | 22.7 ms | 10.5 MiB | 4.4 MiB | - |
| `serialization.ascii_shortcut` | no ascii | all steps | 25 ms | reference | 25 ms | 2.2 MiB | 1.4 MiB | - |
| `serialization.ascii_shortcut` | no ascii | ASCII short cut | 19.1 ms | 0.77 | 19.1 ms | 2.2 MiB | 1.4 MiB | - |
| `serialization.bounded_dump` | small | write all, then cut | 1.02 ms | reference | 1.05 ms | 400.8 KiB | 36.0 KiB | - |
| `serialization.bounded_dump` | small | cut, then write | 207 us | 0.20 | 220 us | 35.9 KiB | 52.0 KiB | - |
| `serialization.bounded_dump` | medium | write all, then cut | 22.1 ms | reference | 22.4 ms | 6.4 MiB | 6.5 MiB | - |
| `serialization.bounded_dump` | medium | cut, then write | 156 us | 0.01 | 158 us | 35.9 KiB | 56.0 KiB | - |
| `serialization.bounded_dump` | large | write all, then cut | 151 ms | reference | 153 ms | 51.5 MiB | 55.0 MiB | - |
| `serialization.bounded_dump` | large | cut, then write | 120 us | 0.00 | 123 us | 35.9 KiB | 56.0 KiB | - |
| `serialization.bounded_dump` | fits | write all, then cut | 3.22 ms | reference | 3.28 ms | 340.3 KiB | 428.0 KiB | - |
| `serialization.bounded_dump` | fits | cut, then write | 5.33 ms | 1.66 | 5.36 ms | 340.4 KiB | 380.0 KiB | - |
| `serialization.bulk_replace` | small | translate | 414 us | reference | 416 us | 11.2 KiB | 76.0 KiB | - |
| `serialization.bulk_replace` | small | replace, or translate | 29.4 us | 0.07 | 29.5 us | 12.7 KiB | 136.0 KiB | - |
| `serialization.bulk_replace` | small | always replace | 26.4 us | 0.06 | 26.6 us | 12.1 KiB | 76.0 KiB | - |
| `serialization.bulk_replace` | medium | translate | 6.87 ms | reference | 6.95 ms | 207.7 KiB | 100.0 KiB | - |
| `serialization.bulk_replace` | medium | replace, or translate | 546 us | 0.08 | 548 us | 209.1 KiB | 436.0 KiB | - |
| `serialization.bulk_replace` | medium | always replace | 550 us | 0.08 | 567 us | 208.4 KiB | 460.0 KiB | - |
| `serialization.bulk_replace` | large | translate | 68.8 ms | reference | 69.1 ms | 3.4 MiB | 0 B | - |
| `serialization.bulk_replace` | large | replace, or translate | 6.77 ms | 0.10 | 6.8 ms | 4.6 MiB | 300.0 KiB | - |
| `serialization.bulk_replace` | large | always replace | 6.7 ms | 0.10 | 6.76 ms | 4.6 MiB | 0 B | - |
| `serialization.bulk_replace` | words | translate | 3.54 ms | reference | 3.55 ms | 529.5 KiB | 288.0 KiB | - |
| `serialization.bulk_replace` | words | replace, or translate | 3.34 ms | 0.94 | 3.39 ms | 335.7 KiB | 224.0 KiB | - |
| `serialization.bulk_replace` | words | always replace | 3.96 ms | 1.12 | 3.96 ms | 335.0 KiB | 228.0 KiB | - |
| `serialization.bulk_replace` | many letters | translate | 7.14 ms | reference | 7.14 ms | 1.1 MiB | 1.0 MiB | - |
| `serialization.bulk_replace` | many letters | replace, or translate | 7.2 ms | 1.01 | 7.2 ms | 1.1 MiB | 984.0 KiB | - |
| `serialization.bulk_replace` | many letters | always replace | 287 ms | 40.17 | 287 ms | 672.8 KiB | 584.0 KiB | - |
| `serialization.cheap_unit_bound` | small | count all | 5.07 ms | reference | 5.08 ms | 17.6 KiB | 0 B | exact_counts 100 |
| `serialization.cheap_unit_bound` | small | bound in bytes | 828 us | 0.16 | 829 us | 27.7 KiB | 0 B | exact_counts 12 |
| `serialization.cheap_unit_bound` | medium | count all | 47.9 ms | reference | 48 ms | 24.0 KiB | 108.0 KiB | exact_counts 1000 |
| `serialization.cheap_unit_bound` | medium | bound in bytes | 7.41 ms | 0.15 | 7.44 ms | 124.4 KiB | 132.0 KiB | exact_counts 106 |
| `serialization.cheap_unit_bound` | large | count all | 385 ms | reference | 391 ms | 85.2 KiB | 32.0 KiB | exact_counts 8000 |
| `serialization.cheap_unit_bound` | large | bound in bytes | 61.9 ms | 0.16 | 63.2 ms | 922.6 KiB | 856.0 KiB | exact_counts 869 |
| `serialization.deterministic_numbers` | small | mixed habits | 823 us | reference | 829 us | 127.6 KiB | 0 B | distinct_values 487, distinct_texts 1075, characters 31934 |
| `serialization.deterministic_numbers` | small | one contract | 1.07 ms | 1.30 (see facts) | 1.07 ms | 115.3 KiB | 0 B | distinct_values 487, distinct_texts 487, characters 19776 |
| `serialization.deterministic_numbers` | medium | mixed habits | 8.53 ms | reference | 8.53 ms | 1.3 MiB | 976.0 KiB | distinct_values 4500, distinct_texts 9951, characters 323042 |
| `serialization.deterministic_numbers` | medium | one contract | 11 ms | 1.29 (see facts) | 11 ms | 1.1 MiB | 840.0 KiB | distinct_values 4500, distinct_texts 4500, characters 197868 |
| `serialization.deterministic_numbers` | large | mixed habits | 91.1 ms | reference | 91.8 ms | 12.4 MiB | 11.6 MiB | distinct_values 39955, distinct_texts 86515, characters 3.22536e+06 |
| `serialization.deterministic_numbers` | large | one contract | 118 ms | 1.30 (see facts) | 119 ms | 11.3 MiB | 10.8 MiB | distinct_values 39955, distinct_texts 39956, characters 1.97896e+06 |
| `serialization.extract_field` | small | decode everything | 917 us | reference | 924 us | 224.4 KiB | 12.0 KiB | - |
| `serialization.extract_field` | small | decode one member | 353 us | 0.39 | 355 us | 128.5 KiB | 16.0 KiB | - |
| `serialization.extract_field` | medium | decode everything | 15 ms | reference | 15 ms | 3.4 MiB | 288.0 KiB | - |
| `serialization.extract_field` | medium | decode one member | 5.69 ms | 0.38 | 5.69 ms | 1.9 MiB | 96.0 KiB | - |
| `serialization.extract_field` | large | decode everything | 89.3 ms | reference | 89.4 ms | 20.4 MiB | 0 B | - |
| `serialization.extract_field` | large | decode one member | 32.8 ms | 0.37 | 33.2 ms | 11.4 MiB | 4.0 KiB | - |
| `serialization.extract_field` | text | decode everything | 3.25 ms | reference | 3.26 ms | 1.7 MiB | 160.0 KiB | - |
| `serialization.extract_field` | text | decode one member | 3.21 ms | 0.99 | 3.23 ms | 1.6 MiB | 0 B | - |
| `serialization.first_json_value` | small | every slice | 2.37 ms | reference | 2.41 ms | 43.4 KiB | 32.0 KiB | - |
| `serialization.first_json_value` | small | one decoding | 91.1 us | 0.04 | 91.5 us | 37.0 KiB | 8.0 KiB | - |
| `serialization.first_json_value` | medium | every slice | 29.4 ms | reference | 29.4 ms | 187.0 KiB | 56.0 KiB | - |
| `serialization.first_json_value` | medium | one decoding | 325 us | 0.01 | 325 us | 160.5 KiB | 96.0 KiB | - |
| `serialization.first_json_value` | large | every slice | 181 ms | reference | 182 ms | 455.9 KiB | 304.0 KiB | - |
| `serialization.first_json_value` | large | one decoding | 733 us | 0.00 | 734 us | 378.0 KiB | 188.0 KiB | - |
| `serialization.focused_excerpt` | small | the beginning | 7.11 us | reference | 7.1 us | 9.5 KiB | 0 B | wanted_words_seen 0.1, characters 3000 |
| `serialization.focused_excerpt` | small | around the words | 4.43 ms | 622.86 (see facts) | 4.47 ms | 75.7 KiB | 272.0 KiB | wanted_words_seen 1, characters 2869 |
| `serialization.focused_excerpt` | medium | the beginning | 28.2 us | reference | 28.3 us | 35.5 KiB | 24.0 KiB | wanted_words_seen 0, characters 12000 |
| `serialization.focused_excerpt` | medium | around the words | 61.1 ms | 2170.44 (see facts) | 61.2 ms | 307.3 KiB | 440.0 KiB | wanted_words_seen 1, characters 11446 |
| `serialization.focused_excerpt` | large | the beginning | 42.9 us | reference | 43.1 us | 53.0 KiB | 0 B | wanted_words_seen 0.006, characters 18000 |
| `serialization.focused_excerpt` | large | around the words | 225 ms | 5240.42 (see facts) | 226 ms | 729.7 KiB | 668.0 KiB | wanted_words_seen 1, characters 17185 |
| `serialization.head_with_continuation` | small | everything | 358 ns | reference | 361 ns | 384 B | 0 B | response_bytes 54257 |
| `serialization.head_with_continuation` | small | heads and handles | 58.8 us | 164.43 (see facts) | 59.1 us | 137.7 KiB | 0 B | response_bytes 7998 |
| `serialization.head_with_continuation` | medium | everything | 424 ns | reference | 424 ns | 704 B | 0 B | response_bytes 1.3762e+06 |
| `serialization.head_with_continuation` | medium | heads and handles | 3.25 ms | 7673.93 (see facts) | 3.31 ms | 2.6 MiB | 2.2 MiB | response_bytes 39976 |
| `serialization.head_with_continuation` | large | everything | 737 ns | reference | 759 ns | 1.9 KiB | 0 B | response_bytes 1.08778e+07 |
| `serialization.head_with_continuation` | large | heads and handles | 28 ms | 37964.20 (see facts) | 28.1 ms | 20.8 MiB | 20.4 MiB | response_bytes 149900 |
| `serialization.integer_format` | small | formatter | 1.03 ms | reference | 1.03 ms | 288.3 KiB | 124.0 KiB | - |
| `serialization.integer_format` | small | scaled integer | 2.16 ms | 2.10 | 2.17 ms | 288.5 KiB | 196.0 KiB | - |
| `serialization.integer_format` | medium | formatter | 11.2 ms | reference | 11.3 ms | 2.8 MiB | 3.3 MiB | - |
| `serialization.integer_format` | medium | scaled integer | 22.9 ms | 2.04 | 23 ms | 2.8 MiB | 3.4 MiB | - |
| `serialization.integer_format` | large | formatter | 118 ms | reference | 118 ms | 28.1 MiB | 34.0 MiB | - |
| `serialization.integer_format` | large | scaled integer | 234 ms | 1.98 | 235 ms | 28.1 MiB | 34.1 MiB | - |
| `serialization.pass_through` | small | always encode | 1.23 ms | reference | 1.23 ms | 121.0 KiB | 0 B | original_bytes_sent 0 |
| `serialization.pass_through` | small | forward if unchanged | 931 us | 0.76 | 933 us | 54.4 KiB | 68.0 KiB | original_bytes_sent 9 |
| `serialization.pass_through` | medium | always encode | 24.6 ms | reference | 24.9 ms | 2.0 MiB | 1.6 MiB | original_bytes_sent 0 |
| `serialization.pass_through` | medium | forward if unchanged | 18.1 ms | 0.74 | 18.2 ms | 547.8 KiB | 352.0 KiB | original_bytes_sent 18 |
| `serialization.pass_through` | large | always encode | 242 ms | reference | 243 ms | 18.6 MiB | 17.5 MiB | original_bytes_sent 0 |
| `serialization.pass_through` | large | forward if unchanged | 176 ms | 0.73 | 177 ms | 3.5 MiB | 920.0 KiB | original_bytes_sent 36 |
| `serialization.piecewise_dump` | small | all at once | 3.75 ms | reference | 3.84 ms | 1.1 MiB | 1.1 MiB | bytes 328507, largest_write 328507 |
| `serialization.piecewise_dump` | small | in pieces | 3.48 ms | 0.93 (see facts) | 3.46 ms | 234.5 KiB | 0 B | bytes 328507, largest_write 42365 |
| `serialization.piecewise_dump` | medium | all at once | 39.1 ms | reference | 39.6 ms | 10.3 MiB | 10.0 MiB | bytes 3.30428e+06, largest_write 3.30428e+06 |
| `serialization.piecewise_dump` | medium | in pieces | 35.7 ms | 0.91 (see facts) | 35.4 ms | 235.4 KiB | 156.0 KiB | bytes 3.30428e+06, largest_write 42643 |
| `serialization.piecewise_dump` | large | all at once | 234 ms | reference | 234 ms | 50.8 MiB | 51.5 MiB | bytes 1.65542e+07, largest_write 1.65542e+07 |
| `serialization.piecewise_dump` | large | in pieces | 170 ms | 0.73 (see facts) | 172 ms | 235.5 KiB | 224.0 KiB | bytes 1.65542e+07, largest_write 42668 |
| `serialization.prepared_parts` | small | serializer writes all | 1.14 ms | reference | 1.14 ms | 1.1 MiB | 792.0 KiB | - |
| `serialization.prepared_parts` | small | large members joined | 198 us | 0.17 | 200 us | 397.2 KiB | 132.0 KiB | - |
| `serialization.prepared_parts` | medium | serializer writes all | 34.3 ms | reference | 34.5 ms | 30.5 MiB | 29.9 MiB | - |
| `serialization.prepared_parts` | medium | large members joined | 5.81 ms | 0.17 | 5.79 ms | 10.2 MiB | 9.9 MiB | - |
| `serialization.prepared_parts` | large | serializer writes all | 197 ms | reference | 206 ms | 183.1 MiB | 180.7 MiB | - |
| `serialization.prepared_parts` | large | large members joined | 55.3 ms | 0.28 | 56 ms | 61.0 MiB | 60.7 MiB | - |
| `serialization.prepared_parts` | tiny | serializer writes all | 10.2 us | reference | 10.2 us | 6.6 KiB | 80.0 KiB | - |
| `serialization.prepared_parts` | tiny | large members joined | 14.4 us | 1.41 | 14.5 us | 9.3 KiB | 0 B | - |
| `serialization.prune_schema` | small | as generated | 1.1 ms | reference | 1.1 ms | 155.1 KiB | 0 B | bytes_per_request 6453 |
| `serialization.prune_schema` | small | pruned once | 640 us | 0.58 (see facts) | 643 us | 74.5 KiB | 108.0 KiB | bytes_per_request 2485 |
| `serialization.prune_schema` | medium | as generated | 6.43 ms | reference | 6.53 ms | 891.9 KiB | 564.0 KiB | bytes_per_request 37678 |
| `serialization.prune_schema` | medium | pruned once | 3.45 ms | 0.54 (see facts) | 3.47 ms | 386.8 KiB | 60.0 KiB | bytes_per_request 14720 |
| `serialization.prune_schema` | large | as generated | 41 ms | reference | 40.9 ms | 5.8 MiB | 5.7 MiB | bytes_per_request 252321 |
| `serialization.prune_schema` | large | pruned once | 23.1 ms | 0.56 (see facts) | 23.2 ms | 2.4 MiB | 2.6 MiB | bytes_per_request 97445 |
| `serialization.remembered_closer` | small | search at every opener | 19.8 ms | reference | 20 ms | 12.2 KiB | 160.0 KiB | - |
| `serialization.remembered_closer` | small | remember the closer | 5.38 ms | 0.27 | 5.32 ms | 2.8 KiB | 0 B | - |
| `serialization.remembered_closer` | medium | search at every opener | 268 ms | reference | 270 ms | 47.3 KiB | 0 B | - |
| `serialization.remembered_closer` | medium | remember the closer | 21.3 ms | 0.08 | 21.4 ms | 2.8 KiB | 0 B | - |
| `serialization.remembered_closer` | large | search at every opener | 2.91 s | reference | 2.91 s | 156.7 KiB | 112.0 KiB | - |
| `serialization.remembered_closer` | large | remember the closer | 66.3 ms | 0.02 | 66.4 ms | 2.8 KiB | 0 B | - |
| `serialization.remembered_closer` | closed | search at every opener | 20 ms | reference | 19.6 ms | 1.5 MiB | 1.3 MiB | - |
| `serialization.remembered_closer` | closed | remember the closer | 23.3 ms | 1.17 | 23 ms | 1.5 MiB | 1.3 MiB | - |
| `serialization.shrink_on_refusal` | small | send once | 132 us | reference | 132 us | 32.2 KiB | 196.0 KiB | requests 12, answered 7, sent 12, cut 0 |
| `serialization.shrink_on_refusal` | small | shrink on refusal | 248 us | 1.88 (see facts) | 249 us | 35.8 KiB | 136.0 KiB | requests 12, answered 12, sent 13, cut 6 |
| `serialization.shrink_on_refusal` | medium | send once | 1.28 ms | reference | 1.29 ms | 43.8 KiB | 164.0 KiB | requests 100, answered 51, sent 100, cut 0 |
| `serialization.shrink_on_refusal` | medium | shrink on refusal | 2.39 ms | 1.87 (see facts) | 2.39 ms | 52.6 KiB | 144.0 KiB | requests 100, answered 100, sent 104, cut 59 |
| `serialization.shrink_on_refusal` | large | send once | 6.7 ms | reference | 6.89 ms | 71.6 KiB | 20.0 KiB | requests 500, answered 288, sent 500, cut 0 |
| `serialization.shrink_on_refusal` | large | shrink on refusal | 12.2 ms | 1.82 (see facts) | 12.2 ms | 97.1 KiB | 172.0 KiB | requests 500, answered 500, sent 519, cut 281 |
| `serialization.shrink_while_parsing` | small | decode, then shrink | 8.1 ms | reference | 8.18 ms | 1.2 MiB | 0 B | - |
| `serialization.shrink_while_parsing` | small | shrink while parsing | 5.3 ms | 0.65 (see facts) | 5.29 ms | 482.7 KiB | 4.0 KiB | - |
| `serialization.shrink_while_parsing` | medium | decode, then shrink | 85.6 ms | reference | 86.4 ms | 12.7 MiB | 528.0 KiB | - |
| `serialization.shrink_while_parsing` | medium | shrink while parsing | 52.2 ms | 0.61 (see facts) | 52.7 ms | 4.7 MiB | 8.0 KiB | - |
| `serialization.shrink_while_parsing` | large | decode, then shrink | 343 ms | reference | 349 ms | 50.9 MiB | 3.1 MiB | - |
| `serialization.shrink_while_parsing` | large | shrink while parsing | 211 ms | 0.62 (see facts) | 211 ms | 18.9 MiB | 60.0 KiB | - |
| `serialization.shrink_while_parsing` | kept_whole | decode, then shrink | 15.9 ms | reference | 15.7 ms | 4.5 MiB | 472.0 KiB | - |
| `serialization.shrink_while_parsing` | kept_whole | shrink while parsing | 9.59 ms | 0.60 (see facts) | 9.6 ms | 4.5 MiB | 408.0 KiB | - |
| `serialization.size_switched_check` | small | whole | 943 us | reference | 948 us | 105.6 KiB | 60.0 KiB | - |
| `serialization.size_switched_check` | small | stream | 714 us | 0.76 | 723 us | 9.2 KiB | 0 B | - |
| `serialization.size_switched_check` | small | switched | 519 us | 0.55 | 522 us | 349.5 KiB | 32.0 KiB | - |
| `serialization.size_switched_check` | medium | whole | 15.2 ms | reference | 14.7 ms | 1.5 MiB | 1.1 MiB | - |
| `serialization.size_switched_check` | medium | stream | 11.3 ms | 0.74 | 11.3 ms | 9.3 KiB | 168.0 KiB | - |
| `serialization.size_switched_check` | medium | switched | 9.1 ms | 0.60 | 9.16 ms | 5.1 MiB | 2.8 MiB | - |
| `serialization.size_switched_check` | large | whole | 207 ms | reference | 206 ms | 20.5 MiB | 16.8 MiB | - |
| `serialization.size_switched_check` | large | stream | 145 ms | 0.70 | 145 ms | 9.3 KiB | 0 B | - |
| `serialization.size_switched_check` | large | switched | 143 ms | 0.69 | 143 ms | 9.3 KiB | 0 B | - |
| `serialization.skip_numbers` | small | json.loads | 916 us | reference | 919 us | 224.4 KiB | 88.0 KiB | - |
| `serialization.skip_numbers` | small | numbers left out | 433 us | 0.47 | 435 us | 129.2 KiB | 108.0 KiB | - |
| `serialization.skip_numbers` | medium | json.loads | 14.5 ms | reference | 14.6 ms | 3.4 MiB | 4.0 KiB | - |
| `serialization.skip_numbers` | medium | numbers left out | 6.64 ms | 0.46 | 6.73 ms | 1.9 MiB | 156.0 KiB | - |
| `serialization.skip_numbers` | large | json.loads | 89.9 ms | reference | 89.8 ms | 20.4 MiB | 156.0 KiB | - |
| `serialization.skip_numbers` | large | numbers left out | 40.3 ms | 0.45 | 40.2 ms | 11.4 MiB | 0 B | - |
| `serialization.skip_numbers` | text | json.loads | 3.34 ms | reference | 3.34 ms | 1.7 MiB | 0 B | - |
| `serialization.skip_numbers` | text | numbers left out | 3.39 ms | 1.02 | 3.39 ms | 1.6 MiB | 168.0 KiB | - |
| `serialization.splice_large_member` | small | json.loads | 1.09 ms | reference | 1.1 ms | 278.3 KiB | 68.0 KiB | bytes_of_samples 161880 |
| `serialization.splice_large_member` | small | json.loads, then array | 1.3 ms | 1.20 (see facts) | 1.32 ms | 278.3 KiB | 56.0 KiB | bytes_of_samples 40080 |
| `serialization.splice_large_member` | small | array in slices | 1.26 ms | 1.16 (see facts) | 1.26 ms | 220.9 KiB | 0 B | bytes_of_samples 40648 |
| `serialization.splice_large_member` | medium | json.loads | 21 ms | reference | 21.2 ms | 5.0 MiB | 0 B | bytes_of_samples 3.20098e+06 |
| `serialization.splice_large_member` | medium | json.loads, then array | 25.3 ms | 1.20 (see facts) | 25.3 ms | 5.0 MiB | 0 B | bytes_of_samples 800080 |
| `serialization.splice_large_member` | medium | array in slices | 24.3 ms | 1.16 (see facts) | 24.3 ms | 2.8 MiB | 4.0 KiB | bytes_of_samples 817536 |
| `serialization.splice_large_member` | large | json.loads | 220 ms | reference | 220 ms | 50.6 MiB | 0 B | bytes_of_samples 3.24487e+07 |
| `serialization.splice_large_member` | large | json.loads, then array | 263 ms | 1.20 (see facts) | 263 ms | 50.6 MiB | 168.0 KiB | bytes_of_samples 8.00008e+06 |
| `serialization.splice_large_member` | large | array in slices | 248 ms | 1.12 (see facts) | 249 ms | 27.6 MiB | 164.0 KiB | bytes_of_samples 8.20772e+06 |
| `serialization.split_units` | small | trust | 1.14 us | reference | 1.14 us | 1.6 KiB | 20.0 KiB | longest_part 41106, words_cut 0 |
| `serialization.split_units` | small | fixed slices | 7.28 us | 6.40 (see facts) | 7.29 us | 83.8 KiB | 60.0 KiB | longest_part 2000, words_cut 12 |
| `serialization.split_units` | small | structural borders | 73.7 us | 64.76 (see facts) | 73.7 us | 84.3 KiB | 176.0 KiB | longest_part 2000, words_cut 0 |
| `serialization.split_units` | medium | trust | 11.1 us | reference | 11.2 us | 14.2 KiB | 0 B | longest_part 837003, words_cut 0 |
| `serialization.split_units` | medium | fixed slices | 169 us | 15.15 (see facts) | 168 us | 1.7 MiB | 1.6 MiB | longest_part 2000, words_cut 291 |
| `serialization.split_units` | medium | structural borders | 1.57 ms | 141.56 (see facts) | 1.58 ms | 1.7 MiB | 1.6 MiB | longest_part 1996, words_cut 0 |
| `serialization.split_units` | large | trust | 186 us | reference | 187 us | 140.9 KiB | 104.0 KiB | longest_part 8.56437e+06, words_cut 0 |
| `serialization.split_units` | large | fixed slices | 3.06 ms | 16.40 (see facts) | 3.06 ms | 17.3 MiB | 17.0 MiB | longest_part 2000, words_cut 2936 |
| `serialization.split_units` | large | structural borders | 17.6 ms | 94.32 (see facts) | 18 ms | 17.4 MiB | 17.0 MiB | longest_part 2000, words_cut 0 |
| `serialization.tail_reader` | small | whole stream | 2.33 ms | reference | 2.33 ms | 2.1 MiB | 1.9 MiB | bytes_kept 652123 |
| `serialization.tail_reader` | small | bounded tail | 2.02 ms | 0.87 (see facts) | 2.02 ms | 13.8 KiB | 0 B | bytes_kept 4096 |
| `serialization.tail_reader` | medium | whole stream | 29.3 ms | reference | 29.6 ms | 20.7 MiB | 21.0 MiB | bytes_kept 6.52462e+06 |
| `serialization.tail_reader` | medium | bounded tail | 19.8 ms | 0.67 (see facts) | 20 ms | 14.3 KiB | 0 B | bytes_kept 4096 |
| `serialization.tail_reader` | large | whole stream | 234 ms | reference | 243 ms | 165.1 MiB | 168.1 MiB | bytes_kept 5.21996e+07 |
| `serialization.tail_reader` | large | bounded tail | 162 ms | 0.69 (see facts) | 162 ms | 13.8 KiB | 0 B | bytes_kept 4096 |
| `serialization.whole_items` | small | join, then cut | 424 us | reference | 422 us | 831.8 KiB | 592.0 KiB | broken 40, not_mentioned 351, urgent_whole_pct 70 |
| `serialization.whole_items` | small | whole items by priority | 2.64 ms | 6.23 (see facts) | 2.69 ms | 724.9 KiB | 508.0 KiB | broken 0, not_mentioned 0, urgent_whole_pct 99 |
| `serialization.whole_items` | medium | join, then cut | 7.5 ms | reference | 7.48 ms | 8.8 MiB | 8.7 MiB | broken 500, not_mentioned 4293, urgent_whole_pct 69 |
| `serialization.whole_items` | medium | whole items by priority | 34.8 ms | 4.64 (see facts) | 34.2 ms | 8.1 MiB | 8.0 MiB | broken 0, not_mentioned 0, urgent_whole_pct 98 |
| `serialization.whole_items` | large | join, then cut | 30 ms | reference | 30.6 ms | 43.3 MiB | 43.7 MiB | broken 2410, not_mentioned 19893, urgent_whole_pct 71 |
| `serialization.whole_items` | large | whole items by priority | 145 ms | 4.83 (see facts) | 145 ms | 40.1 MiB | 40.1 MiB | broken 0, not_mentioned 0, urgent_whole_pct 98 |
| `vectors.batch_parse` | small | one by one | 1.3 ms | reference | 1.31 ms | 108.3 KiB | 0 B | - |
| `vectors.batch_parse` | small | all together | 857 us | 0.66 | 862 us | 177.8 KiB | 76.0 KiB | - |
| `vectors.batch_parse` | medium | one by one | 49.9 ms | reference | 50 ms | 4.0 MiB | 108.0 KiB | - |
| `vectors.batch_parse` | medium | all together | 36.3 ms | 0.73 | 36.5 ms | 6.7 MiB | 2.7 MiB | - |
| `vectors.batch_parse` | large | one by one | 371 ms | reference | 375 ms | 31.9 MiB | 0 B | - |
| `vectors.batch_parse` | large | all together | 282 ms | 0.76 | 286 ms | 53.5 MiB | 21.7 MiB | - |
| `vectors.batch_parse` | short | one by one | 44.1 ms | reference | 44.1 ms | 3.2 MiB | 24.0 KiB | - |
| `vectors.batch_parse` | short | all together | 26.4 ms | 0.60 | 26.6 ms | 4.7 MiB | 1.4 MiB | - |
| `vectors.binary_rescore` | small | exact scan | 5.57 ms | reference | 5.59 ms | 19.7 KiB | 0 B | recall 1 |
| `vectors.binary_rescore` | small | signs, pool of 20 | 490 us | 0.09 | 490 us | 13.1 KiB | 0 B | recall 0.98 |
| `vectors.binary_rescore` | small | signs, pool of 100 | 1.84 ms | 0.33 | 1.85 ms | 33.5 KiB | 164.0 KiB | recall 1 |
| `vectors.binary_rescore` | medium | exact scan | 81.3 ms | reference | 81.5 ms | 103.7 KiB | 72.0 KiB | recall 1 |
| `vectors.binary_rescore` | medium | signs, pool of 20 | 1.74 ms | 0.02 | 1.74 ms | 36.3 KiB | 56.0 KiB | recall 0.38 |
| `vectors.binary_rescore` | medium | signs, pool of 100 | 4.32 ms | 0.05 | 4.34 ms | 58.0 KiB | 0 B | recall 0.9 |
| `vectors.binary_rescore` | large | exact scan | 421 ms | reference | 424 ms | 261.1 KiB | 0 B | recall 1 |
| `vectors.binary_rescore` | large | signs, pool of 20 | 4.29 ms | 0.01 | 4.3 ms | 76.7 KiB | 0 B | recall 0.2 |
| `vectors.binary_rescore` | large | signs, pool of 100 | 9.12 ms | 0.02 | 9.13 ms | 98.5 KiB | 0 B | recall 0.52 |
| `vectors.convert_kept_only` | small | convert all, cut | 1.14 ms | reference | 1.15 ms | 63.1 KiB | 92.0 KiB | - |
| `vectors.convert_kept_only` | small | convert the kept | 627 us | 0.55 | 629 us | 96.8 KiB | 0 B | - |
| `vectors.convert_kept_only` | medium | convert all, cut | 20.8 ms | reference | 21.5 ms | 461.3 KiB | 0 B | - |
| `vectors.convert_kept_only` | medium | convert the kept | 10.5 ms | 0.50 | 10.6 ms | 502.3 KiB | 0 B | - |
| `vectors.convert_kept_only` | large | convert all, cut | 165 ms | reference | 165 ms | 3.3 MiB | 0 B | - |
| `vectors.convert_kept_only` | large | convert the kept | 83.4 ms | 0.51 | 83.3 ms | 3.3 MiB | 4.0 KiB | - |
| `vectors.convert_kept_only` | all kept | convert all, cut | 23.9 ms | reference | 24.1 ms | 2.4 MiB | 180.0 KiB | - |
| `vectors.convert_kept_only` | all kept | convert the kept | 23.2 ms | 0.97 | 23.3 ms | 2.5 MiB | 8.0 KiB | - |
| `vectors.fused_pipeline` | small | step by step | 1.29 ms | reference | 1.3 ms | 167.5 KiB | 192.0 KiB | - |
| `vectors.fused_pipeline` | small | steps, placed by index | 1.31 ms | 1.01 | 1.3 ms | 167.4 KiB | 168.0 KiB | - |
| `vectors.fused_pipeline` | small | steps, one template | 1.04 ms | 0.80 | 1.04 ms | 156.3 KiB | 172.0 KiB | - |
| `vectors.fused_pipeline` | small | one pass | 891 us | 0.69 | 896 us | 113.3 KiB | 0 B | - |
| `vectors.fused_pipeline` | single | step by step | 636 us | reference | 635 us | 134.9 KiB | 52.0 KiB | - |
| `vectors.fused_pipeline` | single | steps, placed by index | 638 us | 1.00 | 639 us | 135.0 KiB | 108.0 KiB | - |
| `vectors.fused_pipeline` | single | steps, one template | 512 us | 0.80 | 514 us | 90.2 KiB | 52.0 KiB | - |
| `vectors.fused_pipeline` | single | one pass | 432 us | 0.68 | 443 us | 84.8 KiB | 84.0 KiB | - |
| `vectors.fused_pipeline` | medium | step by step | 30.8 ms | reference | 30.8 ms | 3.6 MiB | 1.3 MiB | - |
| `vectors.fused_pipeline` | medium | steps, placed by index | 30.9 ms | 1.00 | 31 ms | 3.6 MiB | 1.2 MiB | - |
| `vectors.fused_pipeline` | medium | steps, one template | 24.8 ms | 0.81 | 24.8 ms | 3.6 MiB | 1.1 MiB | - |
| `vectors.fused_pipeline` | medium | one pass | 20.9 ms | 0.68 | 21 ms | 2.6 MiB | 8.0 KiB | - |
| `vectors.fused_pipeline` | cut | step by step | 23.5 ms | reference | 23.5 ms | 3.4 MiB | 156.0 KiB | - |
| `vectors.fused_pipeline` | cut | steps, placed by index | 23.5 ms | 1.00 | 23.6 ms | 3.4 MiB | 0 B | - |
| `vectors.fused_pipeline` | cut | steps, one template | 21.3 ms | 0.91 | 21.5 ms | 3.4 MiB | 0 B | - |
| `vectors.fused_pipeline` | cut | one pass | 13.3 ms | 0.56 | 13.3 ms | 5.3 MiB | 1.7 MiB | - |
| `vectors.fused_pipeline` | large | step by step | 164 ms | reference | 164 ms | 18.8 MiB | 7.5 MiB | - |
| `vectors.fused_pipeline` | large | steps, placed by index | 164 ms | 1.00 | 165 ms | 18.8 MiB | 7.7 MiB | - |
| `vectors.fused_pipeline` | large | steps, one template | 130 ms | 0.79 | 132 ms | 18.7 MiB | 7.8 MiB | - |
| `vectors.fused_pipeline` | large | one pass | 112 ms | 0.68 | 112 ms | 13.7 MiB | 4.0 KiB | - |
| `vectors.half_precision_exact` | small | through text | 1.9 ms | reference | 1.92 ms | 57.4 KiB | 44.0 KiB | - |
| `vectors.half_precision_exact` | small | text imitated | 1.38 ms | 0.73 | 1.37 ms | 31.8 KiB | 112.0 KiB | - |
| `vectors.half_precision_exact` | small | rounded once | 173 us | 0.09 | 170 us | 15.7 KiB | 0 B | - |
| `vectors.half_precision_exact` | medium | through text | 47.5 ms | reference | 47.3 ms | 302.7 KiB | 4.0 KiB | - |
| `vectors.half_precision_exact` | medium | text imitated | 32.9 ms | 0.69 | 32.7 ms | 251.1 KiB | 120.0 KiB | - |
| `vectors.half_precision_exact` | medium | rounded once | 4.72 ms | 0.10 | 4.75 ms | 218.4 KiB | 40.0 KiB | - |
| `vectors.half_precision_exact` | large | through text | 348 ms | reference | 348 ms | 1.6 MiB | 1.5 MiB | - |
| `vectors.half_precision_exact` | large | text imitated | 253 ms | 0.73 | 255 ms | 1.6 MiB | 1.7 MiB | - |
| `vectors.half_precision_exact` | large | rounded once | 34.1 ms | 0.10 | 34.2 ms | 1.5 MiB | 1.3 MiB | - |
| `vectors.index_order` | small | sort and check | 1.57 ms | reference | 1.55 ms | 117.1 KiB | 40.0 KiB | - |
| `vectors.index_order` | small | placed by index | 650 us | 0.41 | 658 us | 39.4 KiB | 0 B | - |
| `vectors.index_order` | medium | sort and check | 29.8 ms | reference | 30.7 ms | 1.1 MiB | 1.1 MiB | - |
| `vectors.index_order` | medium | placed by index | 18.9 ms | 0.63 | 18.5 ms | 391.0 KiB | 284.0 KiB | - |
| `vectors.index_order` | large | sort and check | 256 ms | reference | 268 ms | 6.9 MiB | 6.6 MiB | - |
| `vectors.index_order` | large | placed by index | 144 ms | 0.56 | 145 ms | 2.3 MiB | 2.2 MiB | - |
| `vectors.index_order` | few | sort and check | 7.61 us | reference | 7.56 us | 720 B | 4.0 KiB | - |
| `vectors.index_order` | few | placed by index | 4.34 us | 0.57 | 4.43 us | 704 B | 0 B | - |
| `vectors.index_order` | in order | sort and check | 7.46 ms | reference | 7.67 ms | 781.5 KiB | 0 B | - |
| `vectors.index_order` | in order | placed by index | 5.22 ms | 0.70 | 5.24 ms | 391.0 KiB | 0 B | - |
| `vectors.normalize_batch` | small | loop | 334 us | reference | 334 us | 195.5 KiB | 112.0 KiB | - |
| `vectors.normalize_batch` | small | sum of a generator | 320 us | 0.96 | 322 us | 195.2 KiB | 212.0 KiB | - |
| `vectors.normalize_batch` | small | math.hypot | 210 us | 0.63 | 210 us | 195.3 KiB | 304.0 KiB | - |
| `vectors.normalize_batch` | medium | loop | 12.2 ms | reference | 12.2 ms | 6.4 MiB | 7.9 MiB | - |
| `vectors.normalize_batch` | medium | sum of a generator | 11.6 ms | 0.95 | 11.6 ms | 6.4 MiB | 7.8 MiB | - |
| `vectors.normalize_batch` | medium | math.hypot | 7.84 ms | 0.64 | 7.86 ms | 6.4 MiB | 7.8 MiB | - |
| `vectors.normalize_batch` | large | loop | 157 ms | reference | 158 ms | 71.0 MiB | 88.6 MiB | - |
| `vectors.normalize_batch` | large | sum of a generator | 149 ms | 0.95 | 150 ms | 71.0 MiB | 88.6 MiB | - |
| `vectors.normalize_batch` | large | math.hypot | 110 ms | 0.70 | 110 ms | 71.0 MiB | 88.6 MiB | - |
| `vectors.normalize_batch` | short | loop | 2.05 ms | reference | 2.07 ms | 861.5 KiB | 1020.0 KiB | - |
| `vectors.normalize_batch` | short | sum of a generator | 2.37 ms | 1.16 | 2.39 ms | 822.6 KiB | 856.0 KiB | - |
| `vectors.normalize_batch` | short | math.hypot | 1.9 ms | 0.93 | 1.91 ms | 822.5 KiB | 956.0 KiB | - |
| `vectors.numpy_normalize` | small | math.hypot, lists | 315 us | reference | 316 us | 258.2 KiB | 344.0 KiB | - |
| `vectors.numpy_normalize` | small | numpy, lists | 311 us | 0.99 | 313 us | 322.0 KiB | 16.8 MiB | - |
| `vectors.numpy_normalize` | small | numpy, arrays | 14.5 us | 0.05 | 14.4 us | 129.8 KiB | 0 B | - |
| `vectors.numpy_normalize` | medium | math.hypot, lists | 7.81 ms | reference | 8.03 ms | 6.4 MiB | 8.0 MiB | - |
| `vectors.numpy_normalize` | medium | numpy, lists | 8.74 ms | 1.12 | 8.95 ms | 7.8 MiB | 25.7 MiB | - |
| `vectors.numpy_normalize` | medium | numpy, arrays | 254 us | 0.03 | 256 us | 1.6 MiB | 1.5 MiB | - |
| `vectors.numpy_normalize` | large | math.hypot, lists | 128 ms | reference | 130 ms | 71.0 MiB | 88.7 MiB | - |
| `vectors.numpy_normalize` | large | numpy, lists | 128 ms | 1.00 | 128 ms | 88.0 MiB | 121.9 MiB | - |
| `vectors.numpy_normalize` | large | numpy, arrays | 3.36 ms | 0.03 | 3.47 ms | 17.6 MiB | 17.6 MiB | - |
| `vectors.numpy_normalize` | single | math.hypot, lists | 37.1 us | reference | 37.2 us | 32.9 KiB | 0 B | - |
| `vectors.numpy_normalize` | single | numpy, lists | 48.9 us | 1.32 | 48.6 us | 40.8 KiB | 16.7 MiB | - |
| `vectors.numpy_normalize` | single | numpy, arrays | 4.12 us | 0.11 | 4.16 us | 9.7 KiB | 292.0 KiB | - |
| `vectors.packed_transport` | small | JSON text | 3.28 ms | reference | 3.27 ms | 299.6 KiB | 128.0 KiB | payload_bytes 86364 |
| `vectors.packed_transport` | small | f8 | 223 us | 0.07 | 224 us | 165.5 KiB | 128.0 KiB | payload_bytes 32784 |
| `vectors.packed_transport` | small | f4 | 227 us | 0.07 | 226 us | 149.5 KiB | 100.0 KiB | payload_bytes 16400 |
| `vectors.packed_transport` | small | f4, Base64 | 279 us | 0.09 | 280 us | 170.8 KiB | 280.0 KiB | payload_bytes 21868 |
| `vectors.packed_transport` | small | f2 | 342 us | 0.10 | 348 us | 141.5 KiB | 20.0 KiB | payload_bytes 8208 |
| `vectors.packed_transport` | medium | JSON text | 83.8 ms | reference | 83.4 ms | 7.3 MiB | 7.6 MiB | payload_bytes 2.15895e+06 |
| `vectors.packed_transport` | medium | f8 | 5.63 ms | 0.07 | 5.61 ms | 3.9 MiB | 4.3 MiB | payload_bytes 819216 |
| `vectors.packed_transport` | medium | f4 | 5.66 ms | 0.07 | 5.67 ms | 3.5 MiB | 3.9 MiB | payload_bytes 409616 |
| `vectors.packed_transport` | medium | f4, Base64 | 6.98 ms | 0.08 | 6.97 ms | 4.1 MiB | 4.3 MiB | payload_bytes 546156 |
| `vectors.packed_transport` | medium | f2 | 8.88 ms | 0.11 | 8.82 ms | 3.3 MiB | 3.8 MiB | payload_bytes 204816 |
| `vectors.packed_transport` | large | JSON text | 741 ms | reference | 741 ms | 65.5 MiB | 72.3 MiB | payload_bytes 1.94352e+07 |
| `vectors.packed_transport` | large | f8 | 53.7 ms | 0.07 | 53.8 ms | 35.2 MiB | 42.0 MiB | payload_bytes 7.37282e+06 |
| `vectors.packed_transport` | large | f4 | 51 ms | 0.07 | 52.1 ms | 31.7 MiB | 38.7 MiB | payload_bytes 3.68642e+06 |
| `vectors.packed_transport` | large | f4, Base64 | 63.4 ms | 0.09 | 64.6 ms | 36.4 MiB | 43.2 MiB | payload_bytes 4.91522e+06 |
| `vectors.packed_transport` | large | f2 | 80.3 ms | 0.11 | 80.3 ms | 29.9 MiB | 37.1 MiB | payload_bytes 1.84322e+06 |
| `vectors.pass_stored_text` | small | read, write again | 2.14 ms | reference | 2.14 ms | 141.3 KiB | 32.0 KiB | - |
| `vectors.pass_stored_text` | small | check, pass on | 289 us | 0.14 | 290 us | 1.5 KiB | 156.0 KiB | - |
| `vectors.pass_stored_text` | medium | read, write again | 72.9 ms | reference | 72.7 ms | 2.2 MiB | 156.0 KiB | - |
| `vectors.pass_stored_text` | medium | check, pass on | 9.81 ms | 0.13 | 9.82 ms | 2.3 KiB | 8.0 KiB | - |
| `vectors.pass_stored_text` | large | read, write again | 535 ms | reference | 537 ms | 15.6 MiB | 0 B | - |
| `vectors.pass_stored_text` | large | check, pass on | 72.7 ms | 0.14 | 72.8 ms | 5.5 KiB | 4.0 KiB | - |
| `vectors.truncate` | small | cut last | 1.63 ms | reference | 1.64 ms | 165.4 KiB | 112.0 KiB | - |
| `vectors.truncate` | small | cut first | 319 us | 0.20 | 318 us | 132.9 KiB | 196.0 KiB | - |
| `vectors.truncate` | medium | cut last | 30.6 ms | reference | 30.7 ms | 2.4 MiB | 2.8 MiB | - |
| `vectors.truncate` | medium | cut first | 6.15 ms | 0.20 | 6.12 ms | 2.4 MiB | 2.8 MiB | - |
| `vectors.truncate` | large | cut last | 310 ms | reference | 311 ms | 24.3 MiB | 30.0 MiB | - |
| `vectors.truncate` | large | cut first | 67.2 ms | 0.22 | 67.5 ms | 24.2 MiB | 29.7 MiB | - |
| `vectors.vector_text` | small | one string each | 1.8 ms | reference | 1.8 ms | 108.6 KiB | 0 B | - |
| `vectors.vector_text` | small | one template | 916 us | 0.51 | 929 us | 64.1 KiB | 0 B | - |
| `vectors.vector_text` | medium | one string each | 59.7 ms | reference | 59.9 ms | 1.9 MiB | 1.8 MiB | - |
| `vectors.vector_text` | medium | one template | 30.8 ms | 0.52 | 31.1 ms | 1.9 MiB | 1.7 MiB | - |
| `vectors.vector_text` | large | one string each | 448 ms | reference | 448 ms | 14.1 MiB | 14.0 MiB | - |
| `vectors.vector_text` | large | one template | 229 ms | 0.51 | 229 ms | 14.0 MiB | 14.0 MiB | - |
| `vectors.vector_text` | exact | one string each | 87.3 ms | reference | 87.5 ms | 4.2 MiB | 4.2 MiB | - |
| `vectors.vector_text` | exact | one template | 83.2 ms | 0.95 | 83.7 ms | 4.1 MiB | 4.0 MiB | - |
| `vectors.vector_text` | short | one string each | 5.6 ms | reference | 5.6 ms | 385.5 KiB | 448.0 KiB | - |
| `vectors.vector_text` | short | one template | 4.69 ms | 0.84 | 4.69 ms | 385.8 KiB | 420.0 KiB | - |
