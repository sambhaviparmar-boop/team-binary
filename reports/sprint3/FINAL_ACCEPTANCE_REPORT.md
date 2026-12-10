# Final Sprint 3 acceptance evidence

**Historical fixture regression: 9 PASS, S2 BLOCKED. Full original business scenarios: partial. Formal operational acceptance: 10 NOT RUN.** The original [Action Plan §9](../../docs/sprint3/references/FreightIQ_Sprint3_Action_Plan.pdf#page=11), [EPAM review](../../docs/sprint3/references/02_Team_Binary_FreightIQ_Review.md), and [frozen Phase 8 fixture](../../tests/sprint3/fixtures/acceptance/phase8_s1_s10.toml) govern this assessment. The [historical output](scenario_acceptance.json) is preserved. The [fresh runner](closure_acceptance/scenario_acceptance.json) reports actual execution depth; a passing pytest case is not proof that every stage ran.

| Case and goal | Current run and decision evidence | Physical / temporal / oracle coverage | Full synthetic scope |
|---|---|---|---|
| S1 Haldia neap, wait vs lighterage | Historical precomputed example selected lighterage. New independent-date-labelled synthetic physical comparison: Panamax Haldia later-tide direct, USD 729,178 vs lighterage USD 736,938.29; shortfall 2,571.43 WMT; post-transfer draft 7.8 m; book-now not a separate optimization dimension here. | Complete legs, tide timing, transfer and cost checked by SCIP and oracle; later 8.2 m tide is synthetic. | PASS for bounded new comparison; not operational. |
| S2 Haldia-region Capesize parcel | Synthetic direct Capesize rejected; no selected alternative or cost. | Actual hard dimensions; no complete transshipment candidate set, forecast, deadline or oracle result for S2. | BLOCKED |
| S3 Paradip mechanized/manual | Panamax coking coal accepted by synthetic mechanized berth; manual control rejected. No costed selection. | Compatibility enforced; distinct actual berth demurrage schedules neither supplied nor compared. | PARTIAL |
| S4 Visakhapatnam oversize | Panamax direct wins over physically rejected Capesize; selection fixture books immediately, no later options. | Physical rejection, deterministic cost, SCIP and oracle; deadline not modelled in this fixture. | PASS for the physical/selection objective |
| S5 Paradip 15% congestion over five days | Historical USD 345 precomputed objective; supplemental forecast/booking and cost reconstruction uses severe six-day wait at 15%, with USD 1,500 expected demurrage under its expressly synthetic laytime and rate. | Scenario generation, priced counted time, solver/oracle and delivery check in supplement; no alternative port. | PARTIAL |
| S6 Q90 spike with falling median | Horizon availability checked; supplemental solver can select delay using genuine supported 30/60 distributions. | Not a frozen, validated spike case with probability-of-drop and expected saving against identical constraints. | PARTIAL |
| S7 tight laycan | Forecast-driven delayed option rejected by schedule propagation; immediate booking selected in supplemental tight delivery model. | Neither separate check alone is a full combined laycan-and-delivery run. | PARTIAL |
| S8 ~40,000 t parcel | Supramax direct at Paradip selected; cost engine and oracle agree. | Does not isolate a contract deadfreight term; cost/physical comparison only. | PARTIAL |
| S9 three-day cyclone closure | Historical USD 480 precomputed expected cost; added three days to severe scenario in supplemental costed solve raises expected cost. | Scenario recomputation, deadline check and oracle; supplement does not reproduce original port closure schedule. | PARTIAL |
| S10 no feasible plan | No vessel/cost selected for Haldia; capacity and dimensions reject candidates. | SCIP and oracle now agree despite missing tide inputs; no joined physical-and-laycan example. | PARTIAL |

Where no solver-selected cost, actual booking decision, or independent deadline check was captured, none is asserted. Synthetic evidence does not resolve operational data or approved voyage assumptions.

Current operational ownership: port/terminal agents supply current allowable
dimensions and tides; marine/chartering counterparts supply voyage, vessel and
laytime parameters; the mentor approves expected business outcomes. Internal
QA owns the remaining supported synthetic scenario expansions and cannot
substitute them for external approval.
