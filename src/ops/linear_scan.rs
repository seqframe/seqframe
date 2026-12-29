//! The boundary evaluator behind the parallel Parquet count of
//! `group_ordered(...).first().count()` (`parallel_scan`), and two helpers the
//! sequence operations share.
//!
//! It takes predicates like
//!   `(r.userid != r.userid.shift(1)) | (r.eventtime - r.eventtime.shift(1) > 1800)`
//! and computes them in one pass per batch, with no intermediate arrays
//! ([`fused_boundaries`]). [`has_fused_form`] says which ones; every other
//! predicate is counted by a DataFusion plan (`grouping::group_ordered_count_impl`),
//! which is also the reference this evaluator must agree with.

use crate::types::{LiteralValue, PyExpr};
use datafusion::arrow::array::{Array, ArrayRef, Int32Array, Int64Array, UInt32Array, UInt64Array};
use datafusion::arrow::datatypes::{DataType, Schema as ArrowSchema};
use datafusion::arrow::record_batch::RecordBatch;
use datafusion::logical_expr::SortExpr;
use std::collections::{HashMap, HashSet};

/// Extract all column names referenced in a PyExpr (including inside shift() calls).
pub(crate) fn extract_referenced_columns(expr: &PyExpr, cols: &mut HashSet<String>) {
    match expr {
        PyExpr::Column(name) => {
            cols.insert(name.clone());
        }
        PyExpr::Literal { .. } => {}
        PyExpr::BinOp { left, right, .. } => {
            extract_referenced_columns(left, cols);
            extract_referenced_columns(right, cols);
        }
        PyExpr::UnaryOp { operand, .. } => {
            extract_referenced_columns(operand, cols);
        }
        PyExpr::Call { on, args, .. } => {
            if let Some(on) = on {
                extract_referenced_columns(on, cols);
            }
            for arg in args {
                extract_referenced_columns(arg, cols);
            }
        }
        PyExpr::Window { expr, .. } => {
            extract_referenced_columns(expr, cols);
        }
        PyExpr::Alias { expr, .. } => {
            extract_referenced_columns(expr, cols);
        }
    }
}

/// Build DataFusion sort expressions from the table's `sort_specs`.
pub(crate) fn build_sort_exprs(sort_specs: &[crate::SortSpec]) -> Vec<SortExpr> {
    crate::metadata::sort_specs_to_df_sort_exprs(sort_specs)
}

/// Boundary flags for `batch` from a fused single-pass evaluation, or `None`
/// if `expr` has no fused form (the caller then counts through DataFusion).
///
/// Fused shapes, combined with `|` and `&`:
/// - `Column != Column.shift(1)` → `arr[i] != arr[i-1]`
/// - `(Column - Column.shift(1)) > Literal` → `arr[i] - arr[i-1] > threshold`
///
/// `prev` is the row just before `batch` in the sequence, as a one-row batch
/// with the same schema, or `None` when `batch` starts the sequence. Row 0
/// is compared against `prev`, so a sequence evaluated batch by batch gets
/// the same flags as the concatenated batch; with no `prev`, row 0 is a
/// boundary. A NULL on either side of a comparison is a boundary, as on the
/// DataFusion path, where a NULL predicate starts a new group. Because each
/// leaf maps NULL to `true` and `&`/`|` are monotone, combining the leaves
/// as plain `bool`s agrees with evaluating the predicate in SQL three-valued
/// logic and then counting NULL as a boundary.
pub(crate) fn fused_boundaries(
    expr: &PyExpr,
    batch: &RecordBatch,
    name_to_idx: &HashMap<String, usize>,
    prev: Option<&RecordBatch>,
) -> Option<Vec<bool>> {
    if batch.num_rows() == 0 {
        return Some(Vec::new());
    }
    let mut out = vec![false; batch.num_rows()];
    fuse_eval(expr, batch, name_to_idx, prev, &mut out).then_some(out)
}

/// Whether [`fused_boundaries`] computes `expr`, on a table of `schema`, as
/// DataFusion does: `|` and `&` of its two leaf shapes, on the column types
/// where the two agree.
///
/// The evaluator reads every column as `i64` ([`coerce_to_i64`]). `!=` between
/// two values of one integer or timestamp type is the same there. A
/// difference is not: DataFusion subtracts `Int32` and `UInt32` in 32 bits,
/// wrapping, takes `UInt64` past `i64::MAX`, and gives timestamps a duration,
/// so only `Int64` columns are taken for it.
pub(crate) fn has_fused_form(expr: &PyExpr, schema: &ArrowSchema) -> bool {
    use DataType as T;
    let type_of = |name: &str| schema.field_with_name(name).ok().map(|f| f.data_type());
    match expr {
        PyExpr::BinOp { op, left, right } if op == "Or" || op == "And" => {
            has_fused_form(left, schema) && has_fused_form(right, schema)
        }
        PyExpr::BinOp { op, left, right } if op == "Ne" => {
            matches!(
                shifted_column(left, right).and_then(type_of),
                Some(T::Int64 | T::UInt64 | T::Int32 | T::UInt32 | T::Timestamp(..))
            )
        }
        PyExpr::BinOp { op, left, right } if op == "Gt" => match left.as_ref() {
            PyExpr::BinOp {
                op: sub_op,
                left: sub_left,
                right: sub_right,
            } => {
                sub_op == "Sub"
                    && shifted_column(sub_left, sub_right).and_then(type_of) == Some(&T::Int64)
                    && get_literal_i64(right).is_some()
            }
            _ => false,
        },
        _ => false,
    }
}

/// Recursively fuse-evaluate `expr` into `out` (one flag per row of `batch`).
/// Returns false if the expression can't be fused.
fn fuse_eval(
    expr: &PyExpr,
    batch: &RecordBatch,
    name_to_idx: &HashMap<String, usize>,
    prev: Option<&RecordBatch>,
    out: &mut [bool],
) -> bool {
    match expr {
        // Pattern: expr1 | expr2, expr1 & expr2
        PyExpr::BinOp { op, left, right } if op == "Or" || op == "And" => {
            let mut left_out = vec![false; out.len()];
            if !fuse_eval(left, batch, name_to_idx, prev, &mut left_out)
                || !fuse_eval(right, batch, name_to_idx, prev, out)
            {
                return false;
            }
            if op == "Or" {
                for (o, l) in out.iter_mut().zip(left_out) {
                    *o |= l;
                }
            } else {
                for (o, l) in out.iter_mut().zip(left_out) {
                    *o &= l;
                }
            }
            true
        }
        // Pattern: Column != Column.shift(1)
        PyExpr::BinOp { op, left, right } if op == "Ne" => match shifted_column(left, right) {
            Some(name) => {
                fuse_shifted_compare(name, batch, name_to_idx, prev, out, |cur, prev| cur != prev)
            }
            None => false,
        },
        // Pattern: (Column - Column.shift(1)) > Literal
        PyExpr::BinOp { op, left, right } if op == "Gt" => {
            let PyExpr::BinOp {
                op: sub_op,
                left: sub_left,
                right: sub_right,
            } = left.as_ref()
            else {
                return false;
            };
            match (
                sub_op == "Sub",
                shifted_column(sub_left, sub_right),
                get_literal_i64(right),
            ) {
                (true, Some(name), Some(threshold)) => {
                    fuse_shifted_compare(name, batch, name_to_idx, prev, out, |cur, prev| {
                        cur.wrapping_sub(prev) > threshold
                    })
                }
                _ => false,
            }
        }
        _ => false,
    }
}

/// The leaf both fused shapes share: `out[i] = differs(c[i], c[i-1])` over
/// column `name` coerced to i64, where `c[-1]` is `prev`'s row. Row 0 with
/// no `prev` is a boundary, and so is any row where either value is NULL.
/// Returns false if the column is missing or not i64-coercible.
fn fuse_shifted_compare(
    name: &str,
    batch: &RecordBatch,
    name_to_idx: &HashMap<String, usize>,
    prev: Option<&RecordBatch>,
    out: &mut [bool],
    differs: impl Fn(i64, i64) -> bool,
) -> bool {
    let Some(&idx) = name_to_idx.get(name) else {
        return false;
    };
    let Some(cur) = coerce_to_i64(batch.column(idx)) else {
        return false;
    };
    let vals = cur.values();

    out[0] = match prev {
        None => true,
        Some(prev) => {
            let Some(prev) = coerce_to_i64(prev.column(idx)) else {
                return false;
            };
            cur.is_null(0) || prev.is_null(0) || differs(vals[0], prev.value(0))
        }
    };

    if let Some(nb) = cur.nulls() {
        for i in 1..out.len() {
            out[i] = !nb.is_valid(i) || !nb.is_valid(i - 1) || differs(vals[i], vals[i - 1]);
        }
    } else {
        for i in 1..out.len() {
            out[i] = differs(vals[i], vals[i - 1]);
        }
    }
    true
}

/// The column name if `right` is `shift(1)` of the same column `left` is,
/// with no keyword arguments: the evaluator reads the previous row of the
/// whole table, so it has no `partition_by`, and it does not check a
/// `default` against the column (decision D-c on #225).
fn shifted_column<'a>(left: &'a PyExpr, right: &PyExpr) -> Option<&'a str> {
    let PyExpr::Column(name) = left else {
        return None;
    };
    match right {
        PyExpr::Call {
            func,
            args,
            kwargs,
            on,
        } if func == "shift"
            && kwargs.is_empty()
            && matches!(args.as_slice(), [PyExpr::Literal(LiteralValue::Int64(1))]) =>
        {
            match on.as_deref() {
                Some(PyExpr::Column(shifted)) if shifted == name => Some(name.as_str()),
                _ => None,
            }
        }
        _ => None,
    }
}

/// An integer threshold for the fused evaluator: an `Int64`, or a `Float64`
/// that is a finite integer below 2^53 in magnitude (truncating -0.5 to 0
/// would change `diff > -0.5`, NaN/Inf have no integer meaning, and from 2^53
/// on the Float64 reference rounds the Int64 diff, so an exact i64
/// comparison would disagree with it). A string is not a number, so `> "1"`
/// has no fused form, and neither has a Decimal or a NULL threshold.
fn get_literal_i64(expr: &PyExpr) -> Option<i64> {
    match expr {
        PyExpr::Literal(LiteralValue::Int64(v)) => Some(*v),
        PyExpr::Literal(LiteralValue::Float64(f)) => {
            (f.is_finite() && f.fract() == 0.0 && f.abs() < 9_007_199_254_740_992.0)
                .then_some(*f as i64)
        }
        _ => None,
    }
}

/// Coerce an array to Int64Array (for arithmetic operations).
fn coerce_to_i64(arr: &ArrayRef) -> Option<Int64Array> {
    match arr.data_type() {
        DataType::Int64 => arr.as_any().downcast_ref::<Int64Array>().cloned(),
        DataType::UInt64 => {
            let src = arr.as_any().downcast_ref::<UInt64Array>()?;
            Some(Int64Array::from_iter(
                src.iter().map(|v| v.map(|x| x as i64)),
            ))
        }
        DataType::Int32 => {
            let src = arr.as_any().downcast_ref::<Int32Array>()?;
            Some(Int64Array::from_iter(
                src.iter().map(|v| v.map(|x| x as i64)),
            ))
        }
        DataType::UInt32 => {
            let src = arr.as_any().downcast_ref::<UInt32Array>()?;
            Some(Int64Array::from_iter(
                src.iter().map(|v| v.map(|x| x as i64)),
            ))
        }
        DataType::Timestamp(unit, _) => {
            use datafusion::arrow::array::AsArray;
            use datafusion::arrow::datatypes::{
                TimeUnit, TimestampMicrosecondType, TimestampMillisecondType,
                TimestampNanosecondType, TimestampSecondType,
            };
            // Every unit stores i64. The typed array's values and NULLs are
            // its own slice's, whatever the offset into the shared buffer.
            let values = match unit {
                TimeUnit::Second => arr.as_primitive::<TimestampSecondType>().values(),
                TimeUnit::Millisecond => arr.as_primitive::<TimestampMillisecondType>().values(),
                TimeUnit::Microsecond => arr.as_primitive::<TimestampMicrosecondType>().values(),
                TimeUnit::Nanosecond => arr.as_primitive::<TimestampNanosecondType>().values(),
            };
            Some(Int64Array::new(values.clone(), arr.nulls().cloned()))
        }
        _ => None,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use datafusion::arrow::datatypes::Field;
    use std::sync::Arc;

    // ── Fused evaluator: batch-split consistency (issue #157) ──────────────

    fn col(name: &str) -> PyExpr {
        PyExpr::Column(name.to_string())
    }

    fn lit(value: LiteralValue) -> PyExpr {
        PyExpr::Literal(value)
    }

    fn binop(op: &str, left: PyExpr, right: PyExpr) -> PyExpr {
        PyExpr::BinOp {
            op: op.to_string(),
            left: Box::new(left),
            right: Box::new(right),
        }
    }

    fn shift1(name: &str) -> PyExpr {
        PyExpr::Call {
            func: "shift".to_string(),
            args: vec![lit(LiteralValue::Int64(1))],
            kwargs: HashMap::new(),
            on: Some(Box::new(col(name))),
        }
    }

    /// `c.shift(1, key=value)`
    fn shift_with(name: &str, key: &str, value: PyExpr) -> PyExpr {
        PyExpr::Call {
            func: "shift".to_string(),
            args: vec![lit(LiteralValue::Int64(1))],
            kwargs: HashMap::from([(key.to_string(), value)]),
            on: Some(Box::new(col(name))),
        }
    }

    /// `c != c.shift(1)`
    fn changes(name: &str) -> PyExpr {
        binop("Ne", col(name), shift1(name))
    }

    /// `(c - c.shift(1)) > threshold`
    fn gap_over(name: &str, threshold: i64) -> PyExpr {
        binop(
            "Gt",
            binop("Sub", col(name), shift1(name)),
            lit(LiteralValue::Int64(threshold)),
        )
    }

    /// Every fused shape and combination the R2 kernel accepts.
    fn fusable_predicates() -> Vec<PyExpr> {
        vec![
            changes("u"),
            gap_over("t", 4),
            gap_over("ts", 50),
            binop("Or", changes("u"), gap_over("t", 4)),
            binop("And", changes("u"), gap_over("ts", 50)),
            binop(
                "Or",
                binop("And", changes("u"), gap_over("t", 4)),
                changes("t"),
            ),
        ]
    }

    /// Int64 `u`, Int32 `t` and microsecond-timestamp `ts`, so every
    /// i64 coercion in `coerce_to_i64` meets a batch cut. With `nulls`, NULLs
    /// sit next to each other, at the first and last row, and on both sides
    /// of every cut position the tests try. A NULL slot keeps a value that
    /// would NOT start a group, so an evaluator that ignored the validity
    /// bitmap (here or in the previous row) gets a different answer.
    fn boundary_batch(nulls: bool) -> RecordBatch {
        use datafusion::arrow::array::{Int32Array, TimestampMicrosecondArray};
        use datafusion::arrow::buffer::NullBuffer;
        use datafusion::arrow::datatypes::TimeUnit;

        let validity = |null_rows: &[usize]| {
            nulls.then(|| NullBuffer::from_iter((0..12).map(|i| !null_rows.contains(&i))))
        };
        let u = Int64Array::new(
            vec![1, 1, 1, 1, 2, 2, 3, 3, 3, 3, 4, 4].into(),
            validity(&[2, 5, 6]),
        );
        let t = Int32Array::new(
            vec![0, 5, 6, 7, 8, 21, 30, 31, 32, 33, 41, 50].into(),
            validity(&[0, 3, 8]),
        );
        let ts = TimestampMicrosecondArray::new(
            vec![0, 100, 120, 200, 210, 230, 310, 320, 400, 401, 402, 900].into(),
            validity(&[4, 11]),
        );

        let schema = Arc::new(ArrowSchema::new(vec![
            Field::new("u", DataType::Int64, true),
            Field::new("t", DataType::Int32, true),
            Field::new("ts", DataType::Timestamp(TimeUnit::Microsecond, None), true),
        ]));
        RecordBatch::try_new(schema, vec![Arc::new(u), Arc::new(t), Arc::new(ts)])
            .expect("valid boundary batch")
    }

    fn name_index(batch: &RecordBatch) -> HashMap<String, usize> {
        batch
            .schema()
            .fields()
            .iter()
            .enumerate()
            .map(|(i, f)| (f.name().clone(), i))
            .collect()
    }

    /// Flags for `batch` evaluated as consecutive pieces starting at each of
    /// `cuts`, each piece seeing the previous piece's last row as `prev`.
    fn flags_in_pieces(expr: &PyExpr, batch: &RecordBatch, cuts: &[usize]) -> Vec<bool> {
        let idx = name_index(batch);
        let mut starts = vec![0];
        starts.extend_from_slice(cuts);
        starts.push(batch.num_rows());
        let mut flags = Vec::new();
        let mut prev: Option<RecordBatch> = None;
        for w in starts.windows(2) {
            let piece = batch.slice(w[0], w[1] - w[0]);
            flags.extend(
                fused_boundaries(expr, &piece, &idx, prev.as_ref()).expect("fusable predicate"),
            );
            prev = Some(piece.slice(piece.num_rows() - 1, 1));
        }
        flags
    }

    /// Pins the NULL semantics the split tests below rely on, so they cannot
    /// pass by agreeing on a wrong answer: a NULL on either side of the
    /// comparison starts a group, as on the DataFusion path.
    #[test]
    fn fused_flags_mark_nulls_as_boundaries() {
        let batch = boundary_batch(true);
        let flags = fused_boundaries(&changes("u"), &batch, &name_index(&batch), None)
            .expect("fusable predicate");
        // u = [1, 1, ∅, 1, 2, ∅, ∅, 3, 3, 3, 4, 4]; the NULL-free variant
        // [1, 1, 1, 1, 2, 2, 3, 3, ...] would flag only rows 0, 4, 6 and 10.
        let expected = [
            true, false, true, true, true, true, true, true, false, false, true, false,
        ];
        assert_eq!(flags, expected);
    }

    /// Splitting a batch anywhere and carrying the previous row across the
    /// cut gives the same flags as evaluating it whole. This is the
    /// streaming-vs-batch consistency the parallel Parquet count relies on.
    #[test]
    fn fused_flags_do_not_depend_on_batch_cuts() {
        for nulls in [false, true] {
            let batch = boundary_batch(nulls);
            let n = batch.num_rows();
            for expr in fusable_predicates() {
                let whole = flags_in_pieces(&expr, &batch, &[]);
                for cut in 1..n {
                    assert_eq!(
                        flags_in_pieces(&expr, &batch, &[cut]),
                        whole,
                        "cut at {cut}, nulls={nulls}, expr={expr:?}"
                    );
                }
                let every_row: Vec<usize> = (1..n).collect();
                assert_eq!(
                    flags_in_pieces(&expr, &batch, &every_row),
                    whole,
                    "one-row pieces, nulls={nulls}, expr={expr:?}"
                );
            }
        }
    }

    /// Every predicate eligibility takes from the schema alone is one the
    /// evaluator takes, so the count does not open the file to find out.
    #[test]
    fn eligible_predicates_evaluate() {
        let batch = boundary_batch(false);
        let idx = name_index(&batch);
        for expr in [
            changes("u"),
            changes("t"),
            changes("ts"),
            gap_over("u", 4),
            binop("Or", changes("ts"), gap_over("u", 4)),
        ] {
            assert!(has_fused_form(&expr, &batch.schema()), "expr={expr:?}");
            assert!(
                fused_boundaries(&expr, &batch, &idx, None).is_some(),
                "expr={expr:?}"
            );
        }
    }

    /// Shapes outside the fused set are declined, with or without a previous
    /// row, so the caller falls back instead of getting a guessed answer.
    #[test]
    fn fused_evaluator_declines_unsupported_shapes() {
        let mut batch = boundary_batch(false);
        let idx_cols = batch.num_columns();
        let strings = datafusion::arrow::array::StringArray::from(vec!["a"; batch.num_rows()]);
        let mut fields: Vec<Field> = batch
            .schema()
            .fields()
            .iter()
            .map(|f| (**f).clone())
            .collect();
        fields.push(Field::new("s", DataType::Utf8, false));
        let mut columns = batch.columns().to_vec();
        columns.push(Arc::new(strings));
        batch = RecordBatch::try_new(Arc::new(ArrowSchema::new(fields)), columns)
            .expect("batch with a string column");
        assert_eq!(batch.num_columns(), idx_cols + 1);
        let idx = name_index(&batch);
        let prev = batch.slice(0, 1);

        let unsupported = [
            binop("Ne", shift1("u"), col("u")), // swapped operands
            binop("Ne", col("u"), shift1("t")), // different columns
            changes("s"),                       // not i64-coercible
            binop(
                "Gt",
                binop("Sub", col("t"), shift1("t")),
                lit(LiteralValue::Float64(1.5)),
            ),
            binop(
                "Ge",
                binop("Sub", col("t"), shift1("t")),
                lit(LiteralValue::Int64(4)),
            ),
            binop("Gt", col("u"), lit(LiteralValue::Float64(2.0))), // not a gap
            binop("Or", changes("u"), changes("s")),                // one leaf unsupported
        ];
        for expr in unsupported {
            assert!(!has_fused_form(&expr, &batch.schema()), "expr={expr:?}");
            assert_eq!(
                fused_boundaries(&expr, &batch, &idx, None),
                None,
                "expr={expr:?}"
            );
            assert_eq!(
                fused_boundaries(&expr, &batch, &idx, Some(&prev)),
                None,
                "expr={expr:?}"
            );
        }
    }

    /// The kernel takes a predicate only where it computes what DataFusion
    /// computes on the column types at hand.
    #[test]
    fn eligibility_follows_the_column_types() {
        use datafusion::arrow::datatypes::TimeUnit;
        let float = |v| lit(LiteralValue::Float64(v));
        let gap = |c: &str, threshold| binop("Gt", binop("Sub", col(c), shift1(c)), threshold);
        let decimal = lit(LiteralValue::Decimal128 {
            value: 2,
            precision: 2,
            scale: 0,
        });
        let types = [
            ("i64", DataType::Int64),
            ("i32", DataType::Int32),
            ("u32", DataType::UInt32),
            ("u64", DataType::UInt64),
            ("f64", DataType::Float64),
            ("ts", DataType::Timestamp(TimeUnit::Second, None)),
            ("s", DataType::Utf8),
            ("b", DataType::Boolean),
            ("d", DataType::Date32),
        ];
        let schema = ArrowSchema::new(
            types
                .iter()
                .map(|(name, t)| Field::new(*name, t.clone(), true))
                .collect::<Vec<_>>(),
        );
        let table: Vec<(PyExpr, bool)> = vec![
            // A column against its previous value.
            (changes("i64"), true),
            (changes("i32"), true),
            (changes("u32"), true),
            (changes("u64"), true),
            (changes("ts"), true),
            (changes("f64"), false),
            (changes("s"), false),
            (changes("b"), false),
            (changes("d"), false),
            (changes("missing"), false),
            // A difference: only what DataFusion computes in Int64.
            (gap_over("i64", 4), true),
            (gap_over("i32", 4), false),
            (gap_over("u32", 4), false),
            (gap_over("u64", 4), false),
            (gap_over("ts", 1800), false),
            // Thresholds: integers, and floats that are integral below 2^53.
            (gap("i64", float(2.0)), true),
            (gap("i64", float(1.5)), false),
            (gap("i64", float(9_007_199_254_740_992.0)), false),
            (gap("i64", float(f64::NAN)), false),
            (gap("i64", lit(LiteralValue::String("1".into()))), false),
            (gap("i64", lit(LiteralValue::Null)), false),
            (gap("i64", decimal), false),
            // One leaf outside the set declines the whole predicate.
            (binop("Or", changes("i64"), gap("i64", float(2.0))), true),
            (binop("Or", changes("i64"), gap_over("ts", 1800)), false),
            (
                binop(
                    "Or",
                    changes("i64"),
                    binop("Gt", col("i64"), lit(LiteralValue::Int64(3))),
                ),
                false,
            ),
            // A shift with keyword arguments, or by another distance.
            (
                binop(
                    "Ne",
                    col("i64"),
                    shift_with("i64", "default", lit(LiteralValue::Int64(7))),
                ),
                false,
            ),
            (
                binop(
                    "Ne",
                    col("i64"),
                    shift_with("i64", "partition_by", lit(LiteralValue::String("s".into()))),
                ),
                false,
            ),
            (
                binop(
                    "Ne",
                    col("i64"),
                    PyExpr::Call {
                        func: "shift".to_string(),
                        args: vec![lit(LiteralValue::Int64(2))],
                        kwargs: HashMap::new(),
                        on: Some(Box::new(col("i64"))),
                    },
                ),
                false,
            ),
        ];
        for (expr, eligible) in table {
            assert_eq!(has_fused_form(&expr, &schema), eligible, "{expr:?}");
        }
    }
}
