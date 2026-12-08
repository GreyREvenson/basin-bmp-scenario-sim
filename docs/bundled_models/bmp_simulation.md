# BMP simulation

[Repository overview](../../readme.md) | [Annual formulations](model_overview.md)

Both bundled formulations apply BMP responses to current parcel/pathway load
rates. Fixed-inventory evaluation uses the supplied placements and physical
designs. The native annual runner selects and designs each placement while
building its scenario. [Configuration and eligibility](input_output_reference.md#native-bmp-eligibility-and-selection)
describes those native choices.

## Response, treatment and failure

For current pathway load rate `L`, treated fraction `f` and sampled efficiency
`e`, the response is

```text
L_new = L_old × (1 - f × e)
```

Efficiency is signed, so negative values increase loading. Statistical mode
requires an efficiency for every active CPS/pollutant/pathway combination.
PLET requires correctly labeled `surface` efficiencies. Missing or unusable
correctly labeled `subsurface` efficiencies become zero and are logged.

Treated fractions follow the practice's physical geometry and contributing
area. In-field practices, grassed waterways and wetlands therefore need not
act on the same fraction of a parcel's load. Native
`deterministic_bmp_design_parameters: true` sets wetland area to 20% of the
host parcel with a 4:1 catchment-to-wetland ratio. Only the host contributes.
Grassed-waterway length is 25% of parcel perimeter and its treated area is
25% of parcel area. The default uses sampled designs.

Optional failure uses a placement-level draw. For example,
`bmp_fail_rate: 0.25` gives each placement a 25% failure probability, and
`bmp_fail_reduction: 0.25` makes a failed BMP retain 25% of its sampled
efficiency. The multiplier applies to all pathways for that placement.

## Serial stacking

Each BMP acts on the load remaining after previous BMPs. Two fully applied
50% reductions leave `100 × 0.5 × 0.5 = 25`, giving a 75% total reduction.
This interaction assumption must agree with how the efficiency inputs were
estimated. The model evaluates scientific response, costs and output changes
at each placement before proceeding to the next.

## Parcel connectivity and wetlands

The acyclic `parcel_down(pid, pid_down)` graph gives at most one immediate
recipient per source. Its reverse adjacency identifies the full upstream
catchment. This is whole-parcel connectivity, without split routing. See
[connectivity preparation](create_parcel_down.md) and the
[structural schema](input_output_reference.md#parcel-geopackage).

For sampled wetland designs, treatment starts with the host and proceeds
through every reachable upstream parcel by increasing graph distance, with
ascending PID order for ties. Each parcel contributes once. Traversal ends
when the treatment area is filled or the network is exhausted, preserving
partial treatment of the last parcel. The hydrologic universe includes
parcels excluded from random BMP placement. The native deterministic-design
option limits treatment to the host.

### BMP removal and outlet-delivered reductions

The per-BMP `removed_mass_{pollutant}_kg` sums signed changes across all affected
parcels before delivery. For a wetland this includes its host and selected
upstream parcels. Outlet trajectories instead account for each affected
parcel's own delivery factors and mapped outlets.

For parcel `p`, pollutant `k` and the annual timestep `Δt = 1 year`,

```text
ΔM[p,k] = (load_rate_before[p,k] - load_rate_after[p,k]) × area_ha[p] × Δt
ΔM_delivered[o,k] = Σ[p with (p,o) in parcel_outlets] ΔM[p,k] × D[p,o,k]
```

`D` is `sdr_f_to_s × sdr_s_to_o` for TSS and `ndr_f_to_s × ndr_s_to_o`
for other pollutants. Per-parcel changes must sum to the recorded BMP removal.
Computing changes from the current state at every placement avoids double
counting during serial stacking. Both removal and delivered change can be
negative when a practice increases loading.

Outlet trajectory `total` accumulates delivered change in kg per annual
timestep. `target` and `mean` divide it by the corresponding positive outlet
reference load and express the result as a percentage. Neither percentage
changes the underlying delivery calculation.

Wetland response is attributed to contributing parcels and then passed through
their delivery coefficients. This accounting does not explicitly simulate
transport into a wetland, treatment there and transport to an outlet. The graph
selects eligible contributing parcels and complements the delivery factors.

## Cost and stopping conditions

Each BMP can have several named `cost_component` rows. Every placement draws
from each component, scales it by the appropriate realized area, length or
project quantity, and sums the results into `cost_usd`. Feedlot-specific area
and length quantities use the AFO footprint or supplied practice dimensions.
See the [cost CSV schema](input_output_reference.md#bmp-efficiency-and-cost-csvs).

Native `bmp_sel_prob_via_costs` can use the sum of representative component
costs to influence selection probabilities. Explicit `bmp_sel` weights take
precedence. Native scenarios stop when `bmp_limit_n` or `bmp_limit_usd` is
reached, or when no selectable placement remains. The limit check is at the
start of an iteration. A placement that reaches or exceeds the cost threshold
is included, with no next placement. If both limits are configured, reaching
either stops the scenario.

The resulting reductions remain conditional on baseline loads, response
distributions, treatment geometry, failure, placement order and delivery
assumptions. They do not mechanistically resolve BMP biogeochemistry or
hydraulic behavior through time.
