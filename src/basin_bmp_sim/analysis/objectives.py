"""Select recorded metric values and evaluate validated targets and objectives."""


def metric_value(row, spec):
    """Read the selected quantity from a single evaluation record.

    Parameters
    ----------
    row : dict
        One verified scientific evaluation or strategy-summary record.
    spec : dict
        Validated metric/location selector with its target or favorable-
        direction settings.

    Returns
    -------
    float
        Selected scientific response in its declared units.
    """
    return row["values"][spec["metric"]][spec["location"]][spec["quantity"]]


def target_attained(value, spec):
    """Test the declared inclusive threshold for a selected metric value.

    Parameters
    ----------
    value : float
        Selected finite scientific response or online observation.
    spec : dict
        Validated metric/location selector with its target or favorable-
        direction settings.

    Returns
    -------
    bool
        Whether the response satisfies the inclusive configured threshold.
    """
    return value <= spec["threshold"] if spec["operator"] == "<=" else value >= spec["threshold"]


def signed_benefit(value, spec):
    """Orient a value so that larger values favor the objective's direction.

    Parameters
    ----------
    value : float
        Selected finite scientific response or online observation.
    spec : dict
        Validated metric/location selector with its target or favorable-
        direction settings.

    Returns
    -------
    float
        Response oriented so positive changes favor the configured
        direction.
    """
    return (1 if spec["direction"] == "increase" else -1) * value
