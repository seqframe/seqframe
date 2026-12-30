//! Execution capture (#671): what an execution really ran, for benchmarks.
//!
//! `_explain_pipeline()` (`ops::explain`) plans a table and executes nothing,
//! so it cannot say which plan a terminal ran, whether a direct reader
//! answered instead of a plan, or what an operator counted. While a capture
//! is active, every execution of this crate leaves its physical plan here,
//! and every direct reader says whether it ran, declined or was not asked.
//! When the capture ends, each operator's metrics are read from the plan
//! that was executed.
//!
//! Three rules hold for everything here:
//!
//! - **It observes and never chooses.** The functions below execute a plan
//!   the same way with and without a capture. Without one, an execution
//!   pays for a thread-local read.
//! - **A plan is described before it runs.** Its text and structure are
//!   taken when it is planned: a dynamic filter prints its current value, so
//!   afterwards they would depend on the data and the timing.
//! - **Unavailable is not zero.** An operator without metrics has `None`,
//!   and a metric nobody registered is absent. Both differ from a 0.
//!
//! A capture belongs to the thread that began it, so tests in parallel
//! threads do not see each other. Plans that are only made during an
//! execution, on the engine's own threads (a `sort`'s input), find it in
//! their session's config ([`inherit`]).
//!
//! An execution that calls DataFusion's `collect`, `count` or
//! `execute_stream` directly is invisible to a capture: use the functions
//! here. Private to `seqframe._testing.capture_execution`.

use std::cell::RefCell;
use std::collections::{BTreeMap, BTreeSet};
use std::sync::{Arc, Mutex, MutexGuard};

use datafusion::arrow::array::{Int64Array, RecordBatch};
use datafusion::common::config::ConfigOptions;
use datafusion::common::{internal_datafusion_err, Result};
use datafusion::dataframe::DataFrame;
use datafusion::datasource::physical_plan::FileScanConfig;
use datafusion::datasource::source::DataSourceExec;
use datafusion::execution::session_state::SessionState;
use datafusion::execution::{SendableRecordBatchStream, TaskContext};
use datafusion::functions_aggregate::expr_fn::count as count_expr;
use datafusion::logical_expr::utils::COUNT_STAR_EXPANSION;
use datafusion::logical_expr::Expr;
use datafusion::physical_expr::{LexOrdering, LexRequirement, OrderingRequirements};
use datafusion::physical_plan::aggregates::AggregateExec;
use datafusion::physical_plan::joins::{CrossJoinExec, HashJoinExec, NestedLoopJoinExec};
use datafusion::physical_plan::metrics::{Metric, MetricValue};
use datafusion::physical_plan::repartition::RepartitionExec;
use datafusion::physical_plan::sorts::sort::SortExec;
use datafusion::physical_plan::{displayable, ExecutionPlan, ExecutionPlanProperties};
use datafusion::prelude::SessionConfig;
use pyo3::exceptions::PyRuntimeError;
use pyo3::prelude::*;

use crate::error::SeqFrameError;
use crate::ops::tail::TailExec;

thread_local! {
    static ACTIVE: RefCell<Option<Arc<Capture>>> = const { RefCell::new(None) };
}

/// What one capture has seen so far.
pub(crate) struct Capture {
    /// `None` once the capture has ended. A stream read on after that can
    /// still plan the input of a sort, which nobody would collect.
    executed: Mutex<Option<Vec<Executed>>>,
    routes: Mutex<Vec<Route>>,
    /// The tasks of the direct reader under way, and the threads they ran on.
    workers: Mutex<(usize, BTreeSet<Option<usize>>)>,
}

impl Capture {
    fn new() -> Self {
        Capture {
            executed: Mutex::new(Some(Vec::new())),
            routes: Mutex::default(),
            workers: Mutex::default(),
        }
    }
}

/// A plan on its way to be executed, and what it looked like before.
struct Executed {
    site: &'static str,
    target_partitions: usize,
    batch_size: usize,
    options: BTreeMap<String, Option<String>>,
    text: String,
    nodes: Vec<(Node, Arc<dyn ExecutionPlan>)>,
}

/// One execution, as `_end_execution_capture` returns it.
#[derive(IntoPyObject)]
pub(crate) struct Execution {
    /// Which call of this crate executed the plan.
    site: &'static str,
    target_partitions: usize,
    batch_size: usize,
    /// The session's options that differ from DataFusion's defaults.
    options: BTreeMap<String, Option<String>>,
    physical_plan: String,
    /// Root first, children left to right.
    nodes: Vec<Node>,
}

#[derive(Clone, Debug, IntoPyObject)]
pub(crate) struct Node {
    name: String,
    /// The index of the operator that reads this one; `None` at the root.
    parent: Option<usize>,
    /// Whether the parent holds it as a plan of its own instead of a child
    /// (`TailExec`), where no optimizer rule of the parent's plan reaches it.
    held: bool,
    display: String,
    partitions: usize,
    partitioning: String,
    output_ordering: Vec<SortKey>,
    /// For each child, what this operator asks of it and whether it keeps
    /// the child's order.
    required_ordering: Vec<Option<Requirement>>,
    required_distribution: Vec<String>,
    maintains_order: Vec<bool>,
    fetch: Option<usize>,
    /// What only some operators have, such as an aggregate's mode.
    details: BTreeMap<&'static str, String>,
    /// `None` when the operator reports no metrics at all.
    metrics: Option<Vec<Measured>>,
}

#[derive(Clone, Debug, IntoPyObject)]
pub(crate) struct SortKey {
    expr: String,
    /// `None` when a requirement leaves it open. An order never does.
    descending: Option<bool>,
    nulls_first: Option<bool>,
}

#[derive(Clone, Debug, IntoPyObject)]
pub(crate) struct Requirement {
    /// Whether the operator cannot work without it.
    hard: bool,
    alternatives: Vec<Vec<SortKey>>,
}

/// One metric of one partition, in its own unit.
#[derive(Clone, Debug, PartialEq, IntoPyObject)]
pub(crate) struct Measured {
    name: String,
    kind: &'static str,
    /// `None` for a metric of the whole operator.
    partition: Option<usize>,
    value: usize,
    /// What `value` is a part of (`ratio`), or the number kept beside the
    /// `value` pruned (`pruning`).
    other: Option<usize>,
}

/// What a direct reader did when a terminal could have used it.
#[derive(Clone, Debug, IntoPyObject)]
pub(crate) struct Route {
    route: &'static str,
    /// `ran`, `declined` (it was chosen and stepped aside), `not_eligible`
    /// (it was not chosen) or `failed`.
    outcome: &'static str,
    reason: Option<String>,
    /// The parts it cut the input into, the threads that took them, and the
    /// threads there were.
    tasks: Option<usize>,
    threads: Option<usize>,
    pool: Option<usize>,
}

/// What `_end_execution_capture` returns.
#[derive(IntoPyObject)]
pub(crate) struct Captured {
    engine: String,
    executions: Vec<Execution>,
    routes: Vec<Route>,
}

fn lock<T>(mutex: &Mutex<T>) -> MutexGuard<'_, T> {
    mutex.lock().unwrap_or_else(|e| e.into_inner())
}

fn active() -> Option<Arc<Capture>> {
    ACTIVE.with_borrow(Option::clone)
}

// --- Executing --------------------------------------------------------------

/// Plan `df` as its own `collect` does, and leave the plan with the capture.
pub(crate) async fn planned(
    df: DataFrame,
    site: &'static str,
) -> Result<(Arc<dyn ExecutionPlan>, Arc<TaskContext>)> {
    let capture = active();
    let df = match &capture {
        Some(capture) => {
            let (mut state, plan) = df.into_parts();
            state.config_mut().set_extension(Arc::clone(capture));
            DataFrame::new(state, plan)
        }
        None => df,
    };
    let context = Arc::new(df.task_ctx());
    let plan = df.create_physical_plan().await?;
    if let Some(capture) = capture {
        capture.record(site, &plan, context.session_config());
    }
    Ok((plan, context))
}

/// `df.collect()`.
pub(crate) async fn collect(df: DataFrame, site: &'static str) -> Result<Vec<RecordBatch>> {
    let (plan, context) = planned(df, site).await?;
    datafusion::physical_plan::collect(plan, context).await
}

/// `df.collect_partitioned()`.
pub(crate) async fn collect_partitioned(
    df: DataFrame,
    site: &'static str,
) -> Result<Vec<Vec<RecordBatch>>> {
    let (plan, context) = planned(df, site).await?;
    datafusion::physical_plan::collect_partitioned(plan, context).await
}

/// `df.execute_stream()`.
pub(crate) async fn stream(df: DataFrame, site: &'static str) -> Result<SendableRecordBatchStream> {
    let (plan, context) = planned(df, site).await?;
    datafusion::physical_plan::execute_stream(plan, context)
}

/// `df.count()`, which plans and collects this aggregate.
pub(crate) async fn count(df: DataFrame, site: &'static str) -> Result<usize> {
    let rows = Expr::Literal(COUNT_STAR_EXPANSION, None);
    let batches = collect(df.aggregate(vec![], vec![count_expr(rows)])?, site).await?;
    batches
        .first()
        .and_then(|batch| batch.columns().first())
        .and_then(|column| column.as_any().downcast_ref::<Int64Array>())
        .and_then(|counts| counts.values().first())
        .map(|count| *count as usize)
        .ok_or_else(|| internal_datafusion_err!("a count returned no number"))
}

/// Hand the capture `from` belongs to, if any, to a session that plans on
/// its behalf later, maybe on another thread.
pub(crate) fn inherit(from: &SessionConfig, to: &mut SessionState) {
    if let Some(capture) = from.get_extension::<Capture>() {
        to.config_mut().set_extension(capture);
    }
}

/// Record a plan that `state`'s session executes itself.
pub(crate) fn record_inherited(
    state: &SessionState,
    site: &'static str,
    plan: &Arc<dyn ExecutionPlan>,
) {
    if let Some(capture) = state.config().get_extension::<Capture>() {
        capture.record(site, plan, state.config());
    }
}

// --- Direct readers ---------------------------------------------------------

/// Counts the parts a direct reader works on and the threads that take them.
/// Without a capture, marking one does nothing.
pub(crate) struct Workers(Option<Arc<Capture>>);

impl Workers {
    /// To be made on the thread that calls the reader.
    pub(crate) fn new() -> Self {
        Workers(active())
    }

    /// To be called by each part, on the thread that works on it.
    #[inline]
    pub(crate) fn mark(&self) {
        if let Some(capture) = &self.0 {
            capture.mark_worker();
        }
    }
}

impl Capture {
    /// Kept out of line, so that a reader's closure holds only the test for a
    /// capture and compiles as it would without one.
    #[cold]
    #[inline(never)]
    fn mark_worker(&self) {
        let mut workers = lock(&self.workers);
        workers.0 += 1;
        workers.1.insert(rayon::current_thread_index());
    }
}

/// Record what the direct reader `route` answered: `Ok(None)` is a decline.
pub(crate) fn answered<T>(route: &'static str, answer: &Result<Option<T>, SeqFrameError>) {
    let Some(capture) = active() else { return };
    let (tasks, threads) = std::mem::take(&mut *lock(&capture.workers));
    let (outcome, reason) = match answer {
        Ok(Some(_)) => ("ran", None),
        Ok(None) => (
            "declined",
            Some("the reader does not compute this input as the plan does".to_string()),
        ),
        Err(e) => ("failed", Some(e.to_string())),
    };
    lock(&capture.routes).push(Route {
        route,
        outcome,
        reason,
        tasks: Some(tasks),
        threads: Some(threads.len()),
        pool: Some(rayon::current_num_threads()),
    });
}

/// Record that the direct reader `route` was not chosen, and why.
pub(crate) fn not_eligible(route: &'static str, reason: &str) {
    if let Some(capture) = active() {
        lock(&capture.routes).push(Route {
            route,
            outcome: "not_eligible",
            reason: Some(reason.to_string()),
            tasks: None,
            threads: None,
            pool: None,
        });
    }
}

// --- Describing a plan ------------------------------------------------------

impl Capture {
    fn record(&self, site: &'static str, plan: &Arc<dyn ExecutionPlan>, config: &SessionConfig) {
        let executed = Executed {
            site,
            target_partitions: config.target_partitions(),
            batch_size: config.batch_size(),
            options: changed_options(config.options()),
            text: displayable(plan.as_ref()).indent(true).to_string(),
            nodes: describe(plan),
        };
        if let Some(seen) = lock(&self.executed).as_mut() {
            seen.push(executed);
        }
    }

    /// Everything seen, with the metrics as they are now.
    fn finish(&self) -> Captured {
        let executions = lock(&self.executed)
            .take()
            .into_iter()
            .flatten()
            .map(|executed| Execution {
                site: executed.site,
                target_partitions: executed.target_partitions,
                batch_size: executed.batch_size,
                options: executed.options,
                physical_plan: executed.text,
                nodes: executed
                    .nodes
                    .into_iter()
                    .map(|(node, plan)| Node {
                        metrics: plan
                            .metrics()
                            .map(|set| set.iter().filter_map(|m| measured(m)).collect()),
                        ..node
                    })
                    .collect(),
            })
            .collect();
        Captured {
            engine: format!("datafusion {}", datafusion::DATAFUSION_VERSION),
            executions,
            routes: std::mem::take(&mut *lock(&self.routes)),
        }
    }
}

fn changed_options(options: &ConfigOptions) -> BTreeMap<String, Option<String>> {
    let defaults: BTreeMap<String, Option<String>> = ConfigOptions::default()
        .entries()
        .into_iter()
        .map(|entry| (entry.key, entry.value))
        .collect();
    options
        .entries()
        .into_iter()
        .filter(|entry| defaults.get(&entry.key) != Some(&entry.value))
        .map(|entry| (entry.key, entry.value))
        .collect()
}

/// The operators of `plan`, root first, each with the plan it describes.
fn describe(plan: &Arc<dyn ExecutionPlan>) -> Vec<(Node, Arc<dyn ExecutionPlan>)> {
    type Nodes = Vec<(Node, Arc<dyn ExecutionPlan>)>;
    fn walk(plan: &Arc<dyn ExecutionPlan>, parent: Option<usize>, held: bool, out: &mut Nodes) {
        let index = out.len();
        out.push((node(plan, parent, held), Arc::clone(plan)));
        for child in plan.children() {
            walk(child, Some(index), false, out);
        }
        // As in `ops::explain`: a tail's input is planned inside it, and can
        // hold another tail.
        if let Some(tail) = plan.downcast_ref::<TailExec>() {
            crate::stack::guarded(|| walk(tail.input(), Some(index), true, out));
        }
    }
    let mut out = Vec::new();
    walk(plan, None, false, &mut out);
    out
}

fn node(plan: &Arc<dyn ExecutionPlan>, parent: Option<usize>, held: bool) -> Node {
    let display = match plan.downcast_ref::<TailExec>() {
        // Its own text repeats the whole plan it holds.
        Some(tail) => format!("TailExec: n={}", tail.n()),
        None => displayable(plan.as_ref()).one_line().to_string(),
    };
    Node {
        name: plan.name().to_string(),
        parent,
        held,
        display: display.trim_end().to_string(),
        partitions: plan.output_partitioning().partition_count(),
        partitioning: plan.output_partitioning().to_string(),
        output_ordering: plan.output_ordering().map(sort_keys).unwrap_or_default(),
        required_ordering: plan
            .required_input_ordering()
            .into_iter()
            .map(|required| required.map(requirement))
            .collect(),
        required_distribution: plan
            .input_distribution_requirements()
            .into_per_child()
            .iter()
            .map(|distribution| distribution.to_string())
            .collect(),
        maintains_order: plan.maintains_input_order(),
        fetch: plan.fetch(),
        details: details(plan.as_ref()),
        metrics: None,
    }
}

fn details(plan: &dyn ExecutionPlan) -> BTreeMap<&'static str, String> {
    let mut details = BTreeMap::new();
    if let Some(aggregate) = plan.downcast_ref::<AggregateExec>() {
        details.insert("mode", format!("{:?}", aggregate.mode()));
        let clustering = format!("{:?}", aggregate.group_clustering_mode());
        details.insert("group_clustering_mode", clustering);
        if let Some(limit) = aggregate.limit_options() {
            details.insert("limit", limit.limit().to_string());
        }
    } else if let Some(sort) = plan.downcast_ref::<SortExec>() {
        let preserves = sort.preserve_partitioning().to_string();
        details.insert("preserve_partitioning", preserves);
    } else if let Some(exchange) = plan.downcast_ref::<RepartitionExec>() {
        details.insert("preserve_order", exchange.preserve_order().to_string());
    } else if let Some(join) = plan.downcast_ref::<HashJoinExec>() {
        details.insert("join_type", join.join_type().to_string());
        details.insert("partition_mode", format!("{:?}", join.partition_mode()));
        details.insert("build_side", "left".to_string());
    } else if plan.is::<NestedLoopJoinExec>() || plan.is::<CrossJoinExec>() {
        details.insert("build_side", "left".to_string());
    } else if let Some(scan) = plan.downcast_ref::<DataSourceExec>() {
        if let Some(files) = scan.data_source().downcast_ref::<FileScanConfig>() {
            details.insert("file_groups", files.file_groups.len().to_string());
            let ranges = files.file_groups.iter().map(|group| group.len());
            details.insert("file_ranges", ranges.sum::<usize>().to_string());
            details.insert("preserve_order", files.preserve_order.to_string());
        }
    }
    details
}

fn sort_keys(ordering: &LexOrdering) -> Vec<SortKey> {
    ordering
        .iter()
        .map(|key| SortKey {
            expr: key.expr.to_string(),
            descending: Some(key.options.descending),
            nulls_first: Some(key.options.nulls_first),
        })
        .collect()
}

fn requirement(required: OrderingRequirements) -> Requirement {
    let keys = |alternative: LexRequirement| {
        alternative
            .iter()
            .map(|key| SortKey {
                expr: key.expr.to_string(),
                descending: key.options.map(|options| options.descending),
                nulls_first: key.options.map(|options| options.nulls_first),
            })
            .collect()
    };
    let hard = matches!(required, OrderingRequirements::Hard(_));
    let (alternatives, _) = required.into_alternatives();
    Requirement {
        hard,
        alternatives: alternatives.into_iter().map(keys).collect(),
    }
}

/// A metric as plain numbers; `None` for the wall-clock timestamps, which
/// say when a benchmark ran and not what it did.
fn measured(metric: &Metric) -> Option<Measured> {
    let value = metric.value();
    let (kind, number, other) = match value {
        MetricValue::StartTimestamp(_) | MetricValue::EndTimestamp(_) => return None,
        MetricValue::ElapsedCompute(_) | MetricValue::Time { .. } => {
            ("time_ns", value.as_usize(), None)
        }
        MetricValue::CurrentMemoryUsage(_)
        | MetricValue::Gauge { .. }
        | MetricValue::PeakMemoryUsage { .. } => ("gauge", value.as_usize(), None),
        MetricValue::PruningMetrics {
            pruning_metrics, ..
        } => (
            "pruning",
            pruning_metrics.pruned(),
            Some(pruning_metrics.matched()),
        ),
        MetricValue::Ratio { ratio_metrics, .. } => {
            ("ratio", ratio_metrics.part(), Some(ratio_metrics.total()))
        }
        MetricValue::Custom { .. } => ("custom", value.as_usize(), None),
        _ => ("count", value.as_usize(), None),
    };
    Some(Measured {
        name: value.name().to_string(),
        kind,
        partition: metric.partition(),
        value: number,
        other,
    })
}

// --- The private functions of the module ------------------------------------

/// Start a capture on this thread.
#[pyfunction]
pub(crate) fn _begin_execution_capture() -> PyResult<()> {
    ACTIVE.with_borrow_mut(|active| {
        if active.is_some() {
            return Err(PyRuntimeError::new_err(
                "this thread already captures its executions",
            ));
        }
        *active = Some(Arc::new(Capture::new()));
        Ok(())
    })
}

/// End this thread's capture and return what it saw. Read a stream to its
/// end first: the metrics are those of this moment.
#[pyfunction]
pub(crate) fn _end_execution_capture() -> PyResult<Captured> {
    let capture = ACTIVE
        .with_borrow_mut(Option::take)
        .ok_or_else(|| PyRuntimeError::new_err("this thread captures no executions"))?;
    // Dropping a plan recurses through the expressions it holds.
    Ok(crate::stack::guarded(move || capture.finish()))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::engine::{create_session_context, RUNTIME};
    use datafusion::arrow::datatypes::{DataType, Field, Schema};
    use datafusion::prelude::{col, lit};

    fn numbers() -> DataFrame {
        let schema = Arc::new(Schema::new(vec![Field::new("x", DataType::Int64, false)]));
        let x = Arc::new(Int64Array::from(vec![3, 1, 2]));
        let batch = RecordBatch::try_new(schema, vec![x]).expect("batch");
        create_session_context().read_batch(batch).expect("table")
    }

    fn captured<T>(run: impl FnOnce() -> T) -> (T, Captured) {
        _begin_execution_capture().expect("begins");
        let result = run();
        (result, _end_execution_capture().expect("ends"))
    }

    #[test]
    fn the_functions_return_what_dataframes_own_do() {
        let none = || numbers().filter(col("x").gt(lit(9))).expect("filter");
        for (df, rows) in [(numbers(), 3), (none(), 0)] {
            assert_eq!(RUNTIME.block_on(df.clone().count()).expect("count"), rows);
            let ours = || RUNTIME.block_on(count(df.clone(), "t")).expect("count");
            assert_eq!(ours(), rows);
            let (with_capture, seen) = captured(ours);
            assert_eq!(with_capture, rows);
            assert_eq!(seen.executions.len(), 1);
        }
        let ours = RUNTIME.block_on(collect(numbers(), "t")).expect("collect");
        assert_eq!(
            ours,
            RUNTIME.block_on(numbers().collect()).expect("collect")
        );
    }

    #[test]
    fn a_capture_holds_the_executed_plan_and_its_counts() {
        let sorted = numbers()
            .sort(vec![col("x").sort(false, true)])
            .and_then(|df| df.limit(0, Some(2)))
            .expect("plan");
        let (rows, seen) = captured(|| RUNTIME.block_on(collect(sorted, "t")).expect("collect"));
        assert_eq!(rows.iter().map(RecordBatch::num_rows).sum::<usize>(), 2);
        let nodes = &seen.executions[0].nodes;
        // A sort with a fetch calls itself `SortExec(TopK)`.
        let is_sort = |n: &&Node| n.name.starts_with("SortExec");
        let sort = nodes.iter().find(is_sort).expect("a sort");
        assert_eq!(sort.fetch, Some(2));
        assert_eq!(sort.output_ordering[0].descending, Some(true));
        assert_eq!(sort.output_ordering[0].nulls_first, Some(true));
        let metrics = sort.metrics.as_ref().expect("metrics");
        let out: usize = metrics
            .iter()
            .filter(|m| m.name == "output_rows")
            .map(|m| m.value)
            .sum();
        assert_eq!(out, 2);
        // The root first, and every other operator under one that came before.
        assert!(nodes.iter().enumerate().all(|(i, n)| match n.parent {
            None => i == 0,
            Some(parent) => parent < i,
        }));
    }
}
