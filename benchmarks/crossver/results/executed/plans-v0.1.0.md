# Plans of `main` against `v0.1.0`

- Base `main`: commit `857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`, wheel `35b5c04252e1376b`; run `6612ae6bcbc0c964`, diagnostics `4dc79d622bc48fbf`
- Candidate `v0.1.0`: commit `7c268b64e9f0307d2b22257211ba2db4a405fa1f`, wheel `a14d47ce7b4eda2a`; run `6612ae6bcbc0c964`, diagnostics `4dc79d622bc48fbf`

Advisory. A changed plan is not a regression, and an unchanged one does not explain a ratio away.

| Lane | Workload | Status | Compared | Changes |
|---|---|---|---|---|
| equivalent | filter_project | same plan | text |  |
| equivalent | window_lag | same plan | text |  |
| equivalent | group_sum | same plan | text |  |
| equivalent | sort_tail | plan changed | text | +1 GlobalLimitExec; +1 SortExec; +1 SortPreservingMergeExec; +1 StreamingTableExec; -1 CooperativeExec; -1 TailExec |
| equivalent | session_count | unavailable |  |  |
| equivalent | pattern_count | unavailable |  |  |
| equivalent | filter_project_10k | same plan | text |  |
| equivalent | window_lag_10k | same plan | text |  |
| equivalent | group_sum_10k | same plan | text |  |
| equivalent | sort_tail_10k | plan changed | text | +1 GlobalLimitExec; +1 SortExec; +1 SortPreservingMergeExec; +1 StreamingTableExec; -1 CooperativeExec; -1 TailExec |
| equivalent | session_count_10k | unavailable |  |  |
| equivalent | pattern_count_10k | unavailable |  |  |
| defaults | filter_project | same plan | text |  |
| defaults | window_lag | same plan | text |  |
| defaults | group_sum | same plan | text |  |
| defaults | sort_tail | plan changed | text | +1 GlobalLimitExec; +1 SortExec; +1 SortPreservingMergeExec; +1 StreamingTableExec; -1 CooperativeExec; -1 TailExec |
| defaults | session_count | unavailable |  |  |
| defaults | pattern_count | unavailable |  |  |
| defaults | filter_project_10k | same plan | text |  |
| defaults | window_lag_10k | same plan | text |  |
| defaults | group_sum_10k | same plan | text |  |
| defaults | sort_tail_10k | plan changed | text | +1 GlobalLimitExec; +1 SortExec; +1 SortPreservingMergeExec; +1 StreamingTableExec; -1 CooperativeExec; -1 TailExec |
| defaults | session_count_10k | unavailable |  |  |
| defaults | pattern_count_10k | unavailable |  |  |

- equivalent `filter_project`, equivalent `window_lag`, equivalent `group_sum`, equivalent `sort_tail`, equivalent `filter_project_10k`, equivalent `window_lag_10k`, equivalent `group_sum_10k`, equivalent `sort_tail_10k`, defaults `filter_project`, defaults `window_lag`, defaults `group_sum`, defaults `sort_tail`, defaults `filter_project_10k`, defaults `window_lag_10k`, defaults `group_sum_10k`, defaults `sort_tail_10k`: only the text of the plans was compared: a build cannot say what it executed
- equivalent `session_count`, equivalent `pattern_count`, equivalent `session_count_10k`, equivalent `pattern_count_10k`, defaults `session_count`, defaults `pattern_count`, defaults `session_count_10k`, defaults `pattern_count_10k`: base: a scalar plans and runs inside its call, and the build has no execution capture
- equivalent `session_count`, equivalent `pattern_count`, equivalent `session_count_10k`, equivalent `pattern_count_10k`, defaults `session_count`, defaults `pattern_count`, defaults `session_count_10k`, defaults `pattern_count_10k`: candidate: a scalar plans and runs inside its call, and the build has no execution capture

## sort_tail, equivalent

```diff
--- base
+++ candidate
@@ -2,3 +2,5 @@
   StableOrderExec: [value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST]
-    CooperativeExec
-      TailExec: n=5, input=[ProjectionExec: expr=[id@0 as id, value@1 as value] <- StableOrderExec: [value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST] <- SortPreservingMergeExec: [value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST] <- SortExec: expr=[value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST], preserve_partitioning=[true] <- StreamingTableExec: partition_sizes=4, projection=[id, value, __package_position_0]]
+    GlobalLimitExec: skip=999995, fetch=5
+      SortPreservingMergeExec: [value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST], fetch=1000000
+        SortExec: TopK(fetch=1000000), expr=[value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST], preserve_partitioning=[true]
+          StreamingTableExec: partition_sizes=4, projection=[id, value, __package_position_0]
```

## sort_tail_10k, equivalent

```diff
--- base
+++ candidate
@@ -2,3 +2,5 @@
   StableOrderExec: [value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST]
-    CooperativeExec
-      TailExec: n=5, input=[ProjectionExec: expr=[id@0 as id, value@1 as value] <- StableOrderExec: [value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST] <- SortPreservingMergeExec: [value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST] <- SortExec: expr=[value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST], preserve_partitioning=[true] <- StreamingTableExec: partition_sizes=4, projection=[id, value, __package_position_0]]
+    GlobalLimitExec: skip=9995, fetch=5
+      SortPreservingMergeExec: [value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST], fetch=10000
+        SortExec: TopK(fetch=10000), expr=[value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST], preserve_partitioning=[true]
+          StreamingTableExec: partition_sizes=4, projection=[id, value, __package_position_0]
```

## sort_tail, defaults

```diff
--- base
+++ candidate
@@ -2,3 +2,5 @@
   StableOrderExec: [value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST]
-    CooperativeExec
-      TailExec: n=5, input=[ProjectionExec: expr=[id@0 as id, value@1 as value] <- StableOrderExec: [value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST] <- SortPreservingMergeExec: [value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST] <- SortExec: expr=[value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST], preserve_partitioning=[true] <- StreamingTableExec: partition_sizes=8, projection=[id, value, __package_position_0]]
+    GlobalLimitExec: skip=999995, fetch=5
+      SortPreservingMergeExec: [value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST], fetch=1000000
+        SortExec: TopK(fetch=1000000), expr=[value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST], preserve_partitioning=[true]
+          StreamingTableExec: partition_sizes=8, projection=[id, value, __package_position_0]
```

## sort_tail_10k, defaults

```diff
--- base
+++ candidate
@@ -2,3 +2,5 @@
   StableOrderExec: [value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST]
-    CooperativeExec
-      TailExec: n=5, input=[ProjectionExec: expr=[id@0 as id, value@1 as value] <- StableOrderExec: [value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST] <- SortPreservingMergeExec: [value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST] <- SortExec: expr=[value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST], preserve_partitioning=[true] <- StreamingTableExec: partition_sizes=8, projection=[id, value, __package_position_0]]
+    GlobalLimitExec: skip=9995, fetch=5
+      SortPreservingMergeExec: [value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST], fetch=10000
+        SortExec: TopK(fetch=10000), expr=[value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST], preserve_partitioning=[true]
+          StreamingTableExec: partition_sizes=8, projection=[id, value, __package_position_0]
```
