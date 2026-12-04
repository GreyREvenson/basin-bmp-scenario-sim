"""Select metric values and interpret the targets and objectives defined for them."""


def _validate_selector(metrics_by_name, metric, location, quantity):
    if metric not in metrics_by_name or location not in metrics_by_name[metric].location_ids:
        raise ValueError("Target metric or location is not declared")
    quantities = ("scenario", "baseline", "change") if metrics_by_name[metric].paired_baseline else ("scenario",)
    if quantity not in quantities:
        raise ValueError("Target quantity is not declared")


def parse_targets(rows, metrics):
    """Validate named inclusive thresholds against explicitly declared metrics."""
    from basin_bmp_sim.common.validation import fields, finite, text

    if not isinstance(rows, list):
        raise ValueError("targets must be a list")
    declared = {metric.name: metric for metric in metrics}
    seen, targets = set(), []
    for row in rows:
        fields(row, {"name", "metric", "location", "quantity", "operator", "threshold"}, set(), "target")
        name, metric, location, quantity, operator = (
            text(row[key], key) for key in ("name", "metric", "location", "quantity", "operator")
        )
        if name in seen:
            raise ValueError("Duplicate target name")
        _validate_selector(declared, metric, location, quantity)
        if operator not in ("<=", ">="):
            raise ValueError("Target operator must be <= or >=")
        seen.add(name)
        targets.append(dict(row, threshold=finite(row["threshold"], "threshold")))
    return targets


def validate_objective(spec, metrics, *, effectiveness=False):
    """Validate a metric, location, quantity and preferred direction."""
    from basin_bmp_sim.common.validation import fields, text

    fields(spec, {"metric", "location", "quantity", "direction"}, set(), "objective")
    if spec["direction"] not in ("increase", "decrease"):
        raise ValueError("Objective direction must be increase or decrease")
    declared = {metric.name: metric for metric in metrics}
    metric, location, quantity = (text(spec[key], key) for key in ("metric", "location", "quantity"))
    _validate_selector(declared, metric, location, quantity)
    if effectiveness and quantity != "change":
        raise ValueError("Cost effectiveness requires paired change")
    return spec


def metric_value(row, spec):
    """Read the selected quantity from a single evaluation record."""
    return row["values"][spec["metric"]][spec["location"]][spec["quantity"]]


def target_attained(value, spec):
    """Test the declared inclusive threshold for a selected metric value."""
    return value <= spec["threshold"] if spec["operator"] == "<=" else value >= spec["threshold"]


def signed_benefit(value, spec):
    """Orient a value so that larger values favor the objective's direction."""
    return (1 if spec["direction"] == "increase" else -1) * value
