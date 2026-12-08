# Concepts and experimental design

[Documentation index](index.md) | [Terminology reference](terminology.md)

## Purpose and scope

Watershed-scale BMP effects depend on both the inventory of installed practices and the processes that determine their performance. Two inventories can treat the same area while intercepting different loads. Even with every placement fixed, loading and removal efficiency can vary. The framework represents these dimensions separately so a study can vary one, hold others fixed, or examine their interaction.

A scientific evaluator defines the response being measured. The bundled formulations predict annual pollutant loads. The same experimental design can be used for another scalar response, such as peak discharge or recharge, when a suitable evaluator and inputs are supplied.

## Scientific background

Across urban and agricultural watersheds, Lintern et al. identified placement, post-installation failure and response lags among the reasons water-quality improvements can be difficult to detect. In the Chesapeake Bay, Easton et al. distinguished the challenge of getting enough of the appropriate practices in place from the challenge of achieving the expected water-quality response. These questions motivate varying implementation and evaluating watershed response separately. [Lintern et al. (2020)](https://doi.org/10.1021/acs.est.9b07511) and [Easton et al. (2025)](https://doi.org/10.1111/1752-1688.70034).

A Chesapeake Bay Program Scientific and Technical Advisory Committee (STAC) workshop recommended identifying the processes that make BMP performance uncertain and characterizing the distribution of effectiveness so planners can weigh costs against the chance of meeting a load-reduction goal. The framework puts that recommendation into practice at watershed scale. Its use of alternative formulations also reflects the Intergovernmental Panel on Climate Change (IPCC) guidance to consider plausible sources of uncertainty, including competing explanations of how a system works. [Stephenson et al. (2018), pp. 7–9](https://www.chesapeakebay.net/files/documents/390_stephenson2018.pdf) and [Mastrandrea et al. (2010), points 6–7](https://www.ipcc.ch/site/assets/uploads/2010/07/uncertainty-guidance-note.pdf).

## Model formulations and parameterizations

A model formulation specifies the scientific equations, process representations
and assumptions used to calculate environmental predictions, such as the
statistical and PLET/RUSLE water-quality formulations. Its model structure
describes the represented processes, states, pathways and connections; structure
and formulation overlap in common scientific usage. A parameterization assigns
parameter values, distributions, dependencies and spatial variation. Forcing,
domain attributes, initial conditions and physical inventories are separate
input roles.

A parameter realization is one sampled parameter set. A scientific evaluation
executes the selected formulation for an inventory under that parameter set and
specified or sampled environmental conditions. Comparing compatible
formulations investigates structural uncertainty; perturbing coefficients
within one formulation investigates parameter uncertainty. Neither is the same
as variability in physical BMP implementation. See the [terminology reference](terminology.md#structure-formulation-and-parameterization)
and [study configuration](study_execution.md#configuration-roles-and-terminology).

## The experimental unit

An **implementation strategy** defines the landscape, eligible implementation sites and practices, their selection weights, physical design assumptions, and stopping constraints. An **inventory realization** (or physical BMP inventory) is one ordered collection of individual implementations drawn from that strategy. It includes host IDs, practice IDs, treatment fractions, physical designs and, if specified, realized costs. A **scientific evaluator** predicts numerical environmental responses given that inventory and its own inputs. An **ensemble** collects inventories and optionally their evaluated outcomes.

Parcels are identifier-addressable spatial units; they need not be legal cadastral parcels. Their original geometry and identifier mapping are maintained by the user. Treatment can extend beyond the host, for example to upstream contributing parcels. An inventory tracks implementations, not exact geospatial construction footprints. A parcel that cannot host a practice may still be affected by it.

The generator samples an implementation site, then an eligible practice at that site, without repeating a site/practice pair. Sites may be parcels or explicitly supplied, independently weighted sub-parcel features, such as facilities. Feature identity does not add a new hydrologic parcel. Weights are relative conditional selection weights, not independent adoption probabilities. The resulting joint implementation distribution depends on eligibility, constraints and selection order. It should be justified using the study's evidence and intended implementation strategy. See [sub-parcel implementation features](standalone_generation.md#sub-parcel-implementation-features).

The term **scenario** remains useful for a hypothetical management or environmental condition. It is also the existing response-schema name for the evaluated condition, paired with `baseline` and `change`. Use the more specific terms strategy, inventory, formulation and evaluation when identifying framework objects; a coupled replay record contains scientific draws in addition to physical implementation and is a different artifact from an inventory.

## Voluntary implementation and fixed plans

In a voluntary program, a technically suitable site becomes part of an implemented inventory only if the producer chooses the practice. A plan might place a wetland where it intercepts runoff from several fields. If that landowner declines and other producers adopt cover crops, the same watershed program can spend a similar amount and treat a different share of the nutrient load. An inventory ensemble lets planners explore how often the strategy still meets its target across such outcomes. Its usefulness depends on how well eligibility, selection weights, designs and budget rules reflect local conditions. Siting information can justify eligibility. Participation records and producer input can help justify which eligible placements to sample more often.

An optimizer selects a layout for a specified objective and set of constraints. An optimized layout is one possible inventory when its placements, designs and costs are attainable under the strategy. Even then, a finite sample may never reproduce it exactly. To find out what the plan would deliver if implemented in full, evaluate it directly as a fixed benchmark. Repeat the scientific evaluations for that inventory just as for each sampled inventory. These replicates quantify uncertainty in the plan's performance conditional on implementation.

The Agricultural Conservation Planning Framework (ACPF) identifies candidate sites for conservation practices. A planner can use those sites in two ways. To study voluntary uptake, use compatible sites and practices to define eligibility and sample inventories under explicit participation assumptions. To study a particular proposal, use the subset of sites and practices selected with producers, supply their designs and costs where known, and evaluate that inventory directly. This second route also accommodates an optimizer's selected layout. [ACPF key concepts](https://acpf4watersheds.org/the-framework) and [evaluating a planner-defined inventory](inventory_evaluation.md#evaluate-a-planner-defined-inventory).

## Workflows

| Workflow | When to use it | What is produced |
|---|---|---|
| Generation only | Study implementation and costs or export inventories for another tool | Physical inventories |
| Decoupled independent evaluation | Scientific consequences do not determine the next placement; inventories are retained for reuse | Inventory ensemble and scientific responses |
| Streaming independent evaluation | Large experiments where the main interest is ensemble-level outcomes | Online statistics and optionally retained records |
| Native annual execution | Interleave physical placement, scientific response and cost accounting with the bundled annual model | Sequential annual scientific and implementation records |

The independent contract is not tied to pollutants or an annual timestep. A model may resolve much finer scales internally, then report agreed scalar metrics. The bundled annual formulations also have a native sequential workflow that interleaves placement with annual scientific responses. They evaluate fixed physical inventories through the [annual water-quality evaluator](bundled_models/independent_inventory.md), including compatible animal feeding operation configurations. Native annual replay records preserve model-specific response draws and remain distinct from physical inventories.

The primary study commands run and report all strategies sharing one scientific evaluation definition. A comparison across model formulations requires separate evaluations of retained inventories or separate studies, with compatible response metrics and documented scientific comparability.

## Uncertainty is a scientific interpretation

Separate **what** is uncertain (implementation, design, economic costs, environment, performance) from **why** it is uncertain (aleatory, epistemic, structural or mixed). For example, variability in actual treatment performance conditional on a known distribution is aleatory; uncertainty about its mean is epistemic; uncertainty about which response equation to use is structural. Future adoption may be mixed. A management strategy chosen by the analyst is a decision, not necessarily a random variable.

See the [uncertainty guide](uncertainty_experiments.md) for a detailed taxonomy, scientific references and sampling scopes. A probability distribution or a separate RNG stream does not itself establish the classification, independence, or causal attribution of uncertainty.

## Design an experiment before sampling

![A cover-crop strategy and a mixed-practice strategy each produce three inventories. Every inventory passes through both model formulations and their respective parameter sets and replicate sets.](figures/framework-overview.svg)

*Figure 1. Experimental design for a hypothetical watershed.* The maps show possible locations for cover crops, wetlands and grassed waterways. Each strategy generates its own three physical inventories. Both formulations then evaluate all six inventories. In this example the statistical load model uses two parameter sets and four response replicates per set, and PLET/RUSLE uses four sets and two replicates per set. Each inventory yields (2 × 4) + (4 × 2) = 16 evaluations, for 96 in total. These counts are choices for the illustration. Either formulation can be studied with a different allocation of sets and replicates.

Within a formulation, parameter sets are shared across inventories. A set might specify a probability of BMP failure. For a fixed inventory and set, each replicate can draw which installed practices fail and how much pollution reaches them. Repeating a deterministic evaluation with all inputs fixed gives the same result. The [ensemble analysis figure](ensemble_analysis.md#reading-the-ensemble-analysis-figure) follows these same six inventories through to their modeled outcomes.

| Question | Physical inventory | Scientific assumptions |
|---|---|---|
| How variable is implementation? | Many realizations | Deterministic evaluator, fixed parameters |
| How uncertain are outcomes for a specific implementation? | One fixed inventory | Repeated scientific draws |
| How does uncertainty in a parameter affect outcomes? | Fixed or crossed inventories | Outer parameter sets, optionally repeated inner draws |
| Are conclusions robust to model structure? | Identical inventories | Separate model evaluations with compatible metrics |
| How do alternative strategies compare? | Ensembles from each strategy | Controlled scientific assumptions |

For a deterministic model, stochastic inventories alone induce variation in outcomes. A deterministic model with perturbed parameters or forcing introduces additional variation; a stochastic model can sample responses directly. Use an identical environmental draw in paired baseline/scenario predictions when estimating the effect of implementation. Equal random seeds across different models alone do not guarantee matched forcing.

Select the metric, unit, spatial location, temporal support, reference condition and desired direction before simulation. A target such as a reduction in annual nitrogen export at a watershed outlet is evaluated conditional on the supplied assumptions. The same reasoning applies to other objectives, such as increased annual recharge or reduced peak flow. Describe the relevant management trade-offs, validate the scientific model for the intended use, and assess Monte Carlo precision separately from environmental uncertainty.
