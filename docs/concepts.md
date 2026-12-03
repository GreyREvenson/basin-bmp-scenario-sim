# Concepts and experimental design

[Documentation index](index.md) | [Terminology reference](terminology.md)

## Purpose and scope

The original and intended application is watershed water-quality management. A planning study may ask which combinations of cover crops, nutrient management, grassed waterways and wetlands could achieve nitrogen, phosphorus or sediment load targets, given uncertain adoption, performance and cost. Uncertainty in future implementation and in predictions of collective watershed-scale response can be substantial. Informed planning requires examining plausible outcomes, the likelihood of meeting targets within available resources, and robustness to scientific assumptions. The framework makes uncertainty in individual implementations and their environmental responses explicit so stakeholders can investigate these questions. 

The same approach may apply to other environmental management problems when individual interventions can be described as physical inventories, and a suitable scientific evaluator can predict the outcomes of interest. For example, a model could evaluate peak discharge, recharge or habitat instead of nutrient export. The framework is intended to be model agnostic (i.e., not tied to any single environmental model) but this is not a claim that the framework supplies or may support every scientific model.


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

## Workflows

| Workflow | When to use it | What is produced |
|---|---|---|
| Generation only | Study implementation and costs or export inventories for another tool | Physical inventories |
| Decoupled independent evaluation | Scientific consequences do not determine the next placement; inventories are retained for reuse | Inventory ensemble and scientific responses |
| Streaming independent evaluation | Large experiments where the main interest is ensemble-level outcomes | Online statistics and optionally retained records |
| Coupled evaluation | Scientific responses influence the ongoing implementation transaction | Sequential annual scientific and implementation records |

The independent contract is not tied to pollutants or an annual timestep. A model may resolve much finer scales internally, then report agreed scalar metrics. The bundled annual formulations also have a native sequential workflow that interleaves placement with annual scientific responses. They evaluate fixed physical inventories through the [annual water-quality evaluator](bundled_models/independent_inventory.md), including compatible animal feeding operation configurations. Native annual replay records preserve model-specific response draws and remain distinct from physical inventories.

The primary study commands run and report all strategies sharing one scientific evaluation definition. A comparison across model formulations requires separate evaluations of retained inventories or separate studies, with compatible response metrics and documented scientific comparability.

## Uncertainty is a scientific interpretation

Separate **what** is uncertain (implementation, design, economic costs, environment, performance) from **why** it is uncertain (aleatory, epistemic, structural or mixed). For example, variability in actual treatment performance conditional on a known distribution is aleatory; uncertainty about its mean is epistemic; uncertainty about which response equation to use is structural. Future adoption may be mixed. A management strategy chosen by the analyst is a decision, not necessarily a random variable.

See the [uncertainty guide](uncertainty_experiments.md) for a detailed taxonomy, scientific references and sampling scopes. A probability distribution or a separate RNG stream does not itself establish the classification, independence, or causal attribution of uncertainty.

## Design an experiment before sampling

| Question | Physical inventory | Scientific assumptions |
|---|---|---|
| How variable is implementation? | Many realizations | Deterministic evaluator, fixed parameters |
| How uncertain are outcomes for a specific implementation? | One fixed inventory | Repeated scientific draws |
| How does uncertainty in a parameter affect outcomes? | Fixed or crossed inventories | Outer parameter sets, optionally repeated inner draws |
| Are conclusions robust to model structure? | Identical inventories | Separate model evaluations with compatible metrics |
| How do alternative strategies compare? | Ensembles from each strategy | Controlled scientific assumptions |

For a deterministic model, stochastic inventories alone induce variation in outcomes. A deterministic model with perturbed parameters or forcing introduces additional variation; a stochastic model can sample responses directly. Use an identical environmental draw in paired baseline/scenario predictions when estimating the effect of implementation. Equal random seeds across different models alone do not guarantee matched forcing.

Select the metric, unit, spatial location, temporal support, reference condition and desired direction before simulation. A target such as a reduction in annual nitrogen export at a watershed outlet is evaluated conditional on the supplied assumptions. The same reasoning applies to other objectives, such as increased annual recharge or reduced peak flow. Describe the relevant management trade-offs, validate the scientific model for the intended use, and assess Monte Carlo precision separately from environmental uncertainty.
