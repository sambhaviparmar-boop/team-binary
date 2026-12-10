# Final baseline verification

**PASS** for the bounded deterministic demonstration. Action Plan §10 policies remain frozen. B1's correctly costed lighterage fallback is exercised with a matching explicit transfer request; the demo exits before publishing on injected independent-oracle disagreement.

| Comparable development example | B0 | B1 | FreightIQ | Savings vs baseline |
|---|---:|---:|---:|---:|
| Deterministic synthetic case | USD 1,030,400 | USD 1,030,400 | USD 920,540 | USD 109,860 (10.6619%) |
| Synthetic historical 2025-07-01 | USD 229,281 | USD 229,281 | USD 229,281 | USD 0 |
| Synthetic historical 2025-08-01 | USD 218,346 | USD 218,346 | USD 218,346 | USD 0 |
| Synthetic historical 2025-09-01 | USD 223,134 | USD 223,134 | USD 223,899 | −USD 765 |

[Replay](market_replay_results.csv) totals are USD 670,761 per baseline and USD 671,526 for FreightIQ (cost-weighted realized savings **−0.114%** across comparable replay cases). Booking offsets were 0, 0 and 60 days. Spot and future realized inputs come from the same synthetic Panamax Paradip exact-date series, 9,000 DMT cargo and common USD 15,000 normal-condition operating cost. Oracle-verified stochastic expected costs are kept separate from realized cost. The replay does not claim independently held-out data or real market performance; it is a bounded booking comparison, not route/class collection-wide replay. Request construction uses only the origin spot and supported forecast distributions; results use the selected observation only afterward.

Do not combine the deterministic synthetic savings with replay outcomes into a single percentage. No real-world commercial or formal baseline savings claim is supported.

The known split is 2021–2023 training, January–June 2024 iteration selection,
July–December 2024 calibration, then calendar 2025 testing. The replay dates
are post-fit but from the previously inspected synthetic test period, not an
untouched independent validation period. No model was retrained.
